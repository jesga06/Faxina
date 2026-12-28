# SPDX-License-Identifier: MIT
"""Lê os processos do usuário em /proc, agrupados por aplicativo. Não depende do GTK."""

import glob
import os
import re
import shlex
import signal
import time
from dataclasses import dataclass, field

from . import nix
from .fontes import aparece_no_menu, ler_desktop

# Encerrar um destes derruba a sessão, o som ou o próprio Faxina.
PROTEGIDOS = {
    "systemd", "(sd-pam)", "dbus-daemon", "dbus-broker", "dbus-broker-launch", "gnome-shell", "gnome-session",
    "gnome-session-binary", "gnome-session-ctl", "gdm-wayland-session", "gdm-x-session", "Xorg", "Xwayland", "mutter",
    "mutter-x11-frames", "pipewire", "pipewire-pulse", "wireplumber", "pulseaudio", "gnome-keyring-daemon", "ssh-agent",
    "polkit-gnome-authentication-agent-1", "at-spi-bus-launcher", "at-spi2-registryd", "dconf-service", "gjs",
    "gjs-console", "pkexec", "sudo", "apt-get", "dpkg", "dnf", "dnf5", "rpm", "pacman", "makepkg", "yay", "paru", "packagekitd", "snap", "flatpak", "bwrap", "xdg-dbus-proxy",
    "gcr-ssh-agent", "p11-kit-remote", "p11-kit-server", "touchegg",
    # Mint, KDE, XFCE, MATE, LXQt e Budgie.
    "cinnamon", "cinnamon-launcher", "nemo-desktop", "muffin", "plasmashell", "kded5", "kded6", "ksmserver", "startplasma-x11", "startplasma-wayland",
    "wrapper-1.0", "wrapper-2.0", "thunar-volman", "tumblerd", "nm-applet", "blueman-applet", "gpg-agent", "gsettings-helper", "crashhelper",
    "xfwm4", "xfdesktop", "xfsettingsd", "xfconfd", "Thunar", "marco", "caja", "openbox", "budgie-wm", "budgie-panel", "budgie-daemon",
    # Hyprland e parecidos, comuns no Arch e no NixOS. O start-hyprland abre a sessão, e o hyprpolkitagent pede as senhas.
    # Fechar o nixos-rebuild no meio deixaria a troca pela metade.
    # O xsession é quem abre a sessão gráfica no NixOS.
    "xsession", "xsession-wrapper", "Hyprland", "start-hyprland", "hyprpolkitagent", "sway", "niri", "river", "greetd", "nix", "nixos-rebuild", "home-manager",
}
PREFIXOS_PROTEGIDOS = ("gnome-shell-", "gsd-", "gvfs", "ibus", "xdg-", "goa-", "evolution-", "tracker-", "zorin-", "flatpak-",
                       "cinnamon-", "csd-", "kwin_", "org_kde_powerdevil", "polkit-", "glycin-", "xfce4-", "mate-", "lxqt-")
PAGINA = os.sysconf("SC_PAGE_SIZE")
PULSOS = os.sysconf("SC_CLK_TCK")


@dataclass
class Grupo:
    chave: str
    nome: str
    icone: str = ""
    pids: list = field(default_factory=list)  # (pid, início)
    memoria: int = 0
    pulsos: dict = field(default_factory=dict)
    cpu: float = 0.0


def interpretar_stat(texto):
    """(nome, estado, pulsos de CPU, início). O nome pode ter espaços e parênteses."""
    nome = texto[texto.index("(") + 1:texto.rindex(")")]
    c = texto[texto.rindex(")") + 2:].split()
    return nome, c[0], int(c[11]) + int(c[12]), int(c[19])


def app_do_cgroup(texto):
    """Descobre o atalho que abriu o processo, pelo nome do escopo do systemd."""
    ultimo = texto.strip().rsplit("/", 1)[-1]
    m = re.match(r"app-(?:flatpak-|gnome-|dbus-[^-]*-)?(.+?)(?:-\d+)?\.scope$", ultimo)
    if m:
        return re.sub(r"\\x([0-9a-f]{2})", lambda x: chr(int(x[1], 16)), m[1])
    m = re.match(r"app-(.+)@autostart\.service$", ultimo)
    if m:
        return re.sub(r"\\x([0-9a-f]{2})", lambda x: chr(int(x[1], 16)), m[1])
    m = re.match(r"snap\.([^.]+)\.([^.-]+)", ultimo)
    return f"{m[1]}_{m[2]}" if m else ""


def _ler(caminho):
    with open(caminho, encoding="utf-8", errors="replace") as arq:
        return arq.read()


def protegido(nome):
    return nome in PROTEGIDOS or nome.startswith(PREFIXOS_PROTEGIDOS)


def pastas_de_atalhos():
    casa = os.path.expanduser("~/.local/share")
    do_nix = os.environ.get("XDG_DATA_DIRS", "").split(":") if nix.base() else []
    return [p + "/applications" for p in (casa, casa + "/flatpak/exports/share", "/var/lib/flatpak/exports/share",
                                          "/var/lib/snapd/desktop", "/usr/local/share", "/usr/share", *filter(None, do_nix))]


def sem_embrulho(nome):
    """O Nix embrulha os programas: `.firefox-wrapped` é o Firefox. Um arquivo solto na loja traz o código dela na frente."""
    nome = re.sub(r"^[0-9a-z]{32}-(?=.)", "", nome)
    m = re.fullmatch(r"\.(.+)-wrapped_*", nome)
    return m[1] if m else nome


def nome_do_processo(comm):
    """O nome que o sistema dá vem cortado em 15 letras: `.firefox-wrappe` também é o Firefox."""
    m = re.fullmatch(r"\.(.+?)(-(w(r(a(p(p(ed?)?)?)?)?)?)?)?", comm) if len(comm) == 15 else None
    return m[1] if m else sem_embrulho(comm)


# Programas que só abrem outros: o nome deles não identifica o aplicativo.
LANCADORES = re.compile(r"(env|sh|bash|flatpak|snap|gapplication|gtk-launch|pkexec|sudo|python|perl|node|java|xdg-open)[\d.]*$")


def executavel(comando):
    """Nome do programa na linha Exec, pulando `env VAR=valor`."""
    try:
        partes = shlex.split(comando)
    except ValueError:
        return ""
    while partes and (os.path.basename(partes[0]) == "env" or re.match(r"[A-Za-z_]\w*=", partes[0])):
        partes.pop(0)
    nome = os.path.basename(partes[0]) if partes else ""
    return "" if LANCADORES.match(nome) else nome


class Catalogo:
    """Liga um processo ao atalho do menu, para mostrar o nome e o ícone que a pessoa conhece."""

    def __init__(self, pastas=None):
        self.por_id, self.por_exec, self.por_final = {}, {}, {}
        for pasta in pastas_de_atalhos() if pastas is None else pastas:
            for caminho in sorted(glob.glob(pasta + "/*.desktop"), key=lambda c: (len(c), c)):
                ident = os.path.basename(caminho).removesuffix(".desktop")
                if ident in self.por_id:
                    continue
                d = ler_desktop(caminho)
                if d.get("Type") != "Application" or not d.get("Name"):
                    continue
                self.por_id[ident] = d
                # Atalhos escondidos costumam ser telas auxiliares do mesmo programa.
                if aparece_no_menu(d):
                    if nome := executavel(d.get("Exec", "")):
                        self.por_exec.setdefault(nome, ident)
                    if "." in ident:
                        self.por_final.setdefault(ident.rsplit(".", 1)[-1].lower(), ident)

    def achar(self, ident, nome):
        if ident in self.por_id:
            return ident
        for n in (nome, nome.removesuffix("-server"), nome.removesuffix(".bin")):
            if n in self.por_exec:
                return self.por_exec[n]
        return self.por_final.get(nome.lower(), "")


class Leitor:
    def __init__(self, raiz="/proc", catalogo=None):
        self.raiz = raiz
        self.antes, self.hora = {}, 0.0
        self.catalogo = catalogo
        self.nucleos = os.cpu_count() or 1

    def nome_de(self, pid, comm):
        """O nome em stat é cortado em 15 letras; o do executável é completo."""
        try:
            partes = [p for p in _ler(f"{self.raiz}/{pid}/cmdline").split("\0") if p]
        except OSError:
            partes = []
        if not partes:
            return comm
        nome = os.path.basename(partes[0].split(" ")[0]) or comm
        if re.match(r"(python|node|perl|bash|sh)[\d.]*$", nome) and len(partes) > 1 and not partes[1].startswith("-"):
            return sem_embrulho(os.path.basename(partes[1])) or nome
        return sem_embrulho(nome)

    @staticmethod
    def flatpak(base):
        try:
            m = re.search(r"^name=(\S+)", _ler(base + "/root/.flatpak-info"), re.M)
            return m[1] if m else ""
        except OSError:
            return ""

    def ler(self):
        self.catalogo = self.catalogo or Catalogo()
        agora, meu = time.monotonic(), os.getuid()
        passou = max(0.1, agora - self.hora)
        grupos, pulsos = {}, {}
        for pid in filter(str.isdigit, os.listdir(self.raiz)):
            base = f"{self.raiz}/{pid}"
            try:
                if int(pid) == os.getpid() or os.stat(base).st_uid != meu:
                    continue
                comm, estado, gasto, inicio = interpretar_stat(_ler(base + "/stat"))
                if estado in "ZX":
                    continue
                statm = _ler(base + "/statm").split()
                ident = app_do_cgroup(_ler(base + "/cgroup"))
            except (OSError, ValueError, IndexError):
                continue  # terminou durante a leitura
            nome = self.nome_de(pid, comm)
            if protegido(comm) or protegido(nome):
                continue
            achado = self.catalogo.achar(self.flatpak(base) or ident, nome)
            d = self.catalogo.por_id.get(achado, {})
            chave = achado or nome
            g = grupos.setdefault(chave, Grupo(chave, d.get("Name") or nome, d.get("Icon", "") or nome))
            g.pids.append((int(pid), inicio))
            g.memoria += max(0, int(statm[1]) - int(statm[2])) * PAGINA
            pulsos[pid, inicio] = gasto
            if (pid, inicio) in self.antes:
                g.cpu += (gasto - self.antes[pid, inicio]) / PULSOS / passou / self.nucleos
        self.antes, self.hora = pulsos, agora
        return list(grupos.values())


def vivos(pids, raiz="/proc"):
    """Confere também a hora de início: o número pode ter sido reaproveitado por outro processo."""
    achados = []
    for pid, inicio in pids:
        try:
            _, estado, _, i = interpretar_stat(_ler(f"{raiz}/{pid}/stat"))
            if i == inicio and estado not in "ZX":
                achados.append((pid, inicio))
        except (OSError, ValueError, IndexError):
            pass
    return achados


def encerrar(pids, forcar=False, espera=4.0):
    """Pede para fechar e devolve os que continuam abertos depois da espera."""
    for pid, _ in vivos(pids):
        try:
            os.kill(pid, signal.SIGKILL if forcar else signal.SIGTERM)
        except ProcessLookupError:
            pass
    limite = time.monotonic() + espera
    while (restam := vivos(pids)) and time.monotonic() < limite:
        time.sleep(0.1)
    return restam
