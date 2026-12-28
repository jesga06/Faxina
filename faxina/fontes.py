# SPDX-License-Identifier: MIT
"""Encontra e remove aplicativos do apt, do dnf5, do pacman, Flatpak, Snap e AppImage. Não depende do GTK."""

import collections
import functools
import gettext
import glob
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import unicodedata
from dataclasses import dataclass, field

from . import arch, nix

DEB, RPM, PACMAN, FLATPAK, SNAP, APPIMAGE, LOCAL = "deb", "rpm", "pacman", "flatpak", "snap", "appimage", "local"
SISTEMA = (DEB, RPM, PACMAN)

# Sem estes pacotes o sistema deixa de abrir a área de trabalho, conectar ou se atualizar.
PROTEGIDOS = {
    "apt", "dpkg", "dnf", "dnf5", "rpm", "yum", "libdnf5", "systemd", "sudo", "pkexec", "polkit", "polkitd",
    "dbus", "dbus-broker", "bash", "snapd", "NetworkManager", "network-manager", "selinux-policy",
    "selinux-policy-targeted", "fedora-release", "fedora-release-common", "fedora-repos", "glibc", "coreutils",
    "gnome-shell", "gnome-session", "gnome-session-bin", "gnome-settings-daemon", "gnome-control-center",
    "gdm", "gdm3", "lightdm", "mutter", "nautilus", "xorg", "xserver-xorg-core", "xwayland",
    "python3", "python3-gi", "python3-gobject", "libgtk-4-1", "gtk4", "libadwaita-1-0", "libadwaita",
    # Outras áreas de trabalho: Mint, KDE, XFCE, MATE, LXQt e Budgie.
    "cinnamon", "cinnamon-session", "cinnamon-control-center", "cinnamon-settings-daemon", "muffin", "nemo", "mintsystem",
    "plasma-desktop", "plasma-workspace", "kwin-x11", "kwin-wayland", "systemsettings", "dolphin", "sddm",
    "plasma-login-manager", "polkit-kde-agent-1", "polkit-kde",
    "xfce4-session", "xfce4-panel", "xfce4-settings", "xfwm4", "xfdesktop4", "xfdesktop", "thunar",
    "mate-session-manager", "mate-panel", "mate-control-center", "mate-settings-daemon", "marco", "caja",
    "lxqt-session", "lxqt-panel", "pcmanfm-qt", "budgie-desktop", "budgie-core", "budgie-control-center",
    # Arch: sem o kernel, o gerador da inicialização ou as chaves, o computador não liga ou não se atualiza mais.
    "base", "filesystem", "pacman", "archlinux-keyring", "pacman-mirrorlist", "linux", "linux-lts", "linux-zen", "linux-hardened", "linux-rt",
    "linux-cachyos", "linux-firmware", "mkinitcpio", "dracut", "booster", "systemd-libs", "util-linux", "networkmanager", "iwd", "grub", "limine",
    "refind", "efibootmgr", "python", "python-gobject", "gtk3", "mesa", "xorg-server", "xorg-xwayland", "wayland", "kwin", "aurorae",
    "hyprland", "sway", "niri", "river", "i3-wm", "cosmic-session", "cosmic-comp", "greetd", "ly", "lightdm-gtk-greeter",
}
# O que a pessoa perde ao remover cada ferramenta que vem com o sistema.
FERRAMENTAS = {
    "update-manager": "O sistema para de avisar quando há atualizações, inclusive as de segurança.",
    "mintupdate": "O sistema para de avisar quando há atualizações, inclusive as de segurança.",
    "gnome-software": "Some a loja de aplicativos deste computador.",
    "mintinstall": "Some a loja de aplicativos deste computador.",
    "plasma-discover": "Some a loja de aplicativos deste computador.",
    "gnome-terminal": "Some o terminal. Se for o único, fica difícil consertar o computador se algo der errado.",
    "konsole": "Some o terminal. Se for o único, fica difícil consertar o computador se algo der errado.",
    "xfce4-terminal": "Some o terminal. Se for o único, fica difícil consertar o computador se algo der errado.",
    "mate-terminal": "Some o terminal. Se for o único, fica difícil consertar o computador se algo der errado.",
    "ptyxis": "Some o terminal. Se for o único, fica difícil consertar o computador se algo der errado.",
    "software-properties-gtk": "Some a janela que escolhe de onde vêm os programas e instala drivers, como o da placa de vídeo.",
    "network-manager-gnome": "Somem as configurações avançadas de rede e, em alguns sistemas, o ícone do Wi-Fi.",
    "yelp": "O botão Ajuda dos programas para de abrir.",
    "gnome-startup-applications": "Some a janela que escolhe o que abre junto com o computador. A tela Inicialização do Faxina continua.",
    "gnome-disk-utility": "Some o programa que formata pendrives e mostra a saúde dos discos.",
    "gnome-system-monitor": "Some o programa que mostra o que está pesando e fecha o que travou.",
    "gnome-logs": "Some a janela que ajuda a descobrir por que algo deu errado.",
    "gnome-power-manager": "Somem os gráficos da bateria. A bateria continua funcionando igual.",
    "gnome-language-selector": "Some a janela que instala idiomas e corretores de texto.",
    "language-selector-gnome": "Some a janela que instala idiomas e corretores de texto.",
    "system-config-printer": "Some a janela que adiciona impressoras e mostra por que uma não imprime.",
    "seahorse": "Some a janela que mostra as senhas guardadas. Elas continuam salvas.",
    "zorin-os-upgrader": "Some o programa que leva este computador para a próxima versão do Zorin OS.",
    "zorin-appearance": "Some a janela que muda as cores, o tema e a posição da barra e do menu.",
    "pamac-gtk": "Some a loja de aplicativos deste computador.",
    "pamac-aur": "Some a loja de aplicativos deste computador.",
    "nm-connection-editor": "Somem as configurações avançadas de rede e, em alguns sistemas, o ícone do Wi-Fi.",
    "network-manager-applet": "Somem as configurações avançadas de rede e, em alguns sistemas, o ícone do Wi-Fi.",
    "xfce4-power-manager": "O computador para de avisar que a bateria está acabando, e o brilho e a economia de energia deixam de se ajustar sozinhos.",
    "xfce4-notifyd": "Os avisos que aparecem no canto da tela param de aparecer.",
    "xfce4-screensaver": "A tela pode parar de se bloquear sozinha. Quem passar pelo computador consegue usar.",
    "xfce4-appfinder": "Some a janela que procura e abre programas. O menu continua.",
    "xfce4-taskmanager": "Some o programa que mostra o que está pesando e fecha o que travou.",
    "thunar-volman": "Pendrives, câmeras e celulares param de abrir sozinhos quando você conecta.",
    "pavucontrol": "Some a janela que escolhe a caixa de som e o microfone. O som continua funcionando.",
    "gnome-tweaks": "Some a janela de ajustes extras de aparência. O que você já ajustou continua.",
}
PREFIXOS_SISTEMA = ("zorin-", "ubuntu-desktop", "ubuntu-standard", "ubuntu-minimal", "gnome-core", "mint-meta-", "cinnamon-desktop", "kde-plasma-desktop",
                    "kubuntu-desktop", "xubuntu-desktop", "task-", "fedora-release-", "fedora-workstation-", "fedora-kde-")
PREFIXOS_PROTEGIDOS = ("linux-image-", "linux-modules-", "kernel-core", "kernel-modules", "grub-", "grub2-")


class Cancelado(Exception):
    """A pessoa fechou a janela de senha."""


class Falha(Exception):
    """A remoção não deu certo; a mensagem pode ser mostrada na tela."""


NAO_SUPORTADO = ("O Faxina é feito para Ubuntu, Debian e derivados (como Zorin e Mint), Fedora com DNF5, Arch e derivados, ou NixOS. "
                 "Neste sistema, ele não conseguiria ver nem atualizar os programas direito, então prefere não abrir.")
SO_DEBIAN = NAO_SUPORTADO
ATOMICO = ("Este é um sistema atômico, como o Bazzite e o Silverblue. Nele, a parte principal fica protegida e os programas são "
           "instalados e removidos de outro jeito. O Faxina ainda não sabe trabalhar assim, então prefere não abrir.")
MARCA_ATOMICO = "/run/ostree-booted"  # o próprio sistema cria ao ligar


def base_arch():
    return arch.base()


def base_nixos():
    return nix.base()


# No NixOS dá para instalar o apt e o dnf5 como programas comuns, e eles não mandam em nada.
def base_debian():
    return not base_arch() and not base_nixos() and bool(shutil.which("apt-get") and shutil.which("dpkg-query"))


def base_fedora():
    return not base_arch() and not base_nixos() and bool(shutil.which("dnf5") and shutil.which("rpm"))


def atomico():
    """Bazzite, Silverblue e parecidos: têm dnf5 e rpm, mas a base do sistema é só de leitura."""
    return os.path.exists(MARCA_ATOMICO)


def suportado():
    return not atomico() and (base_debian() or base_fedora() or base_arch() or base_nixos())


def motivo_da_recusa():
    return ATOMICO if atomico() else NAO_SUPORTADO


@dataclass
class App:
    tipo: str
    id: str
    nome: str
    tamanho: int = 0
    icone: str = ""
    escopo: str = ""  # flatpak: "user" ou "system"; pacman: "aur" se não veio dos repositórios
    atalhos: list = field(default_factory=list)  # outros arquivos que saem junto (AppImage e instalados à mão)
    nomes: list = field(default_factory=list)  # nomes exatos que ajudam a achar as sobras
    instalado_em: float = 0.0  # segundos desde 1970; muda também a cada atualização. 0 quando não dá para saber
    novo_desde: float = 0.0  # quando o Faxina viu pela primeira vez, se faz pouco tempo


@dataclass
class Previa:
    outros: list = field(default_factory=list)
    bloqueio: str = ""
    de_fabrica: bool = False  # veio com o sistema
    manter: list = field(default_factory=list)  # pacman: peças que não podem passar por sobra depois


def rodar(args, tempo=60, pasta=None):
    env = dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="")
    try:
        return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors="replace", env=env, timeout=tempo, cwd=pasta)
    except (FileNotFoundError, PermissionError):
        return subprocess.CompletedProcess(args, 127, "", f"{args[0]} não está instalado")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", f"{args[0]} demorou demais para responder")


def rodar_vivo(args, ao_ler):
    """Como `rodar`, mas entrega cada linha assim que ela sai."""
    env, ultimas = dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE=""), collections.deque(maxlen=40)
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as erros:
        try:
            p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=erros, text=True, errors="replace", env=env)
        except (FileNotFoundError, PermissionError):
            return subprocess.CompletedProcess(args, 127, "", f"{args[0]} não está instalado")
        with p.stdout:
            for linha in p.stdout:
                if not ao_ler(linha):
                    ultimas.append(linha)
        codigo = p.wait()
        erros.seek(0)
        return subprocess.CompletedProcess(args, codigo, "".join(ultimas), erros.read()[-8000:])


@functools.lru_cache(maxsize=None)
def catalogo(dominio):
    for pasta in ("/usr/share/locale-langpack", "/usr/share/locale"):
        try:
            return gettext.translation(dominio, pasta, languages=["pt_BR", "pt"])
        except (OSError, UnicodeError, ValueError):
            continue
    return None


def traduzir(dominio, texto):
    """No Ubuntu e no Zorin, a tradução de muitos atalhos fica nos pacotes de idioma."""
    cat = catalogo(dominio) if dominio and texto else None
    return cat.gettext(texto) if cat else texto


def ler_desktop(caminho):
    """Lê o grupo [Desktop Entry], preferindo os textos em português."""
    dados, dentro = {}, False
    try:
        with open(caminho, encoding="utf-8", errors="replace") as arq:
            for linha in arq:
                linha = linha.strip()
                if linha.startswith("["):
                    dentro = linha == "[Desktop Entry]"
                elif dentro and "=" in linha and not linha.startswith("#"):
                    chave, valor = linha.split("=", 1)
                    dados[chave.strip()] = valor.strip()
    except OSError:
        return {}
    dominio = dados.get("X-Ubuntu-Gettext-Domain") or dados.get("X-GNOME-Gettext-Domain") or ""
    for chave in ("Name", "Comment"):
        original = dados.get(chave, "")
        dados[chave] = dados.get(chave + "[pt_BR]") or dados.get(chave + "[pt]") or traduzir(dominio, original)
    return dados


def aparece_no_menu(d):
    if d.get("Type") != "Application" or not d.get("Name"):
        return False
    if "true" in (d.get("NoDisplay", "").lower(), d.get("Hidden", "").lower()):
        return False
    xdg = [x.strip() for x in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if x.strip()]
    ambientes = set(xdg) if xdg else {"GNOME", "zorin", "Zorin"}
    so_em = {x.strip() for x in d.get("OnlyShowIn", "").split(";") if x.strip()}
    if so_em and not (ambientes & so_em):
        return False
    nao_em = {x.strip() for x in d.get("NotShowIn", "").split(";") if x.strip()}
    if nao_em and (ambientes & nao_em):
        return False
    return True


def tamanho_em_bytes(texto):
    m = re.search(r"([\d.,]+)\s*([kKMGT]?)(?:i?B|bytes)", texto.replace("\u00a0", " "))
    if not m:
        return 0
    try:
        return int(float(m[1].replace(",", ".")) * 1000 ** " KMGT".index(m[2].upper() or " "))
    except ValueError:
        return 0


def tamanho_legivel(n):
    if n <= 0:
        return ""
    for unidade, divisor in (("GB", 10**9), ("MB", 10**6)):
        if n >= divisor:
            v = n / divisor
            return (f"{v:.1f}" if unidade == "GB" else f"{v:.0f}").replace(".", ",") + " " + unidade
    return f"{max(1, round(n / 1000))} KB"


def data_legivel(ts):
    if not ts or ts <= 0:
        return ""
    try:
        return time.strftime("%d/%m/%Y", time.localtime(ts))
    except (OSError, OverflowError, ValueError):
        return ""


def data_instalacao_arquivo(caminho):
    try:
        return float(os.path.getmtime(caminho))
    except OSError:
        return 0.0


def data_instalacao_deb(pacote, base="/var/lib/dpkg/info"):
    candidatos = [os.path.join(base, f"{pacote}.list")]
    curto = pacote.split(":")[0]
    if curto != pacote:
        candidatos.append(os.path.join(base, f"{curto}.list"))
    for caminho in candidatos:
        ts = data_instalacao_arquivo(caminho)
        if ts > 0:
            return ts
    return 0.0


def data_instalacao_flatpak(app_id, escopo):
    if escopo == "user":
        base = os.environ.get("FLATPAK_USER_DIR") or os.path.expanduser("~/.local/share/flatpak")
    elif escopo == "system":
        base = os.environ.get("FLATPAK_SYSTEM_DIR") or "/var/lib/flatpak"
    else:
        return 0.0
    return data_instalacao_arquivo(os.path.join(base, "app", app_id))


def sem_acento(nome):
    """Para Câmera ficar perto de Calendário, e não depois do Z."""
    return "".join(c for c in unicodedata.normalize("NFD", nome.casefold()) if not unicodedata.combining(c))


def chave_ordenacao(app, criterio="nome", reverso=False):
    nome = sem_acento(app.nome)
    if criterio == "tamanho":
        return (app.tamanho if reverso else -app.tamanho, nome)
    if criterio == "data":
        if app.instalado_em <= 0:
            return (True, 0.0, nome)
        return (False, app.instalado_em if reverso else -app.instalado_em, nome)
    return (nome,)


def comparar_apps(a, b, criterio="nome", reverso=False):
    x = chave_ordenacao(a, criterio, reverso)
    y = chave_ordenacao(b, criterio, reverso)
    cmp = (x > y) - (x < y)
    return -cmp if (criterio == "nome" and reverso) else cmp


def ordenar_apps(apps, criterio="nome", reverso=False):
    if criterio == "nome":
        return sorted(apps, key=lambda a: sem_acento(a.nome), reverse=reverso)
    return sorted(apps, key=lambda a: chave_ordenacao(a, criterio, reverso))


def protegido(pacote):
    nome = pacote.split(":")[0]
    return nome in PROTEGIDOS or nome.startswith(PREFIXOS_PROTEGIDOS)


def nomes_do_atalho(caminho, d):
    """Nome do arquivo .desktop, do programa e da janela."""
    try:
        partes = shlex.split(d.get("Exec", ""))
    except ValueError:
        partes = []
    while partes and (os.path.basename(partes[0]) == "env" or re.match(r"[A-Za-z_]\w*=", partes[0])):
        partes.pop(0)
    programa = os.path.basename(partes[0]) if partes else ""
    if os.path.splitext(programa)[1].lower() == ".appimage" or re.match(r"(python|bash|sh|perl|node|java)[\d.]*$", programa):
        programa = ""
    return [n for n in (os.path.basename(caminho).removesuffix(".desktop"), programa, d.get("StartupWMClass", "")) if n]


def nomes_do_nix():
    """Os programas que vieram do Nix não entram na lista de aplicativos, mas usam as próprias pastas como qualquer outro."""
    achados = set()
    for perfil in nix.perfis():
        achados.update(map(os.path.basename, glob.glob(perfil + "/bin/*")))
        for caminho in glob.glob(perfil + "/share/applications/*.desktop"):
            achados.update(nomes_do_atalho(caminho, ler_desktop(caminho)))
    return {x for n in map(str.casefold, achados) for x in (n, n.removesuffix("-stable"))}


# ---------- listas ----------

def interpretar_donos(saida):
    """Lê o resultado de `dpkg-query -S`: {caminho: pacote}."""
    donos = {}
    for linha in saida.splitlines():
        if linha.startswith("diversion ") or ": " not in linha:
            continue
        pacotes, caminho = linha.split(": ", 1)
        donos[caminho] = pacotes.split(", ")[0]
    return donos


def listar_deb(pasta="/usr/share/applications"):
    arquivos = {c: ler_desktop(c) for c in glob.glob(os.path.join(pasta, "*.desktop"))}
    arquivos = {c: d for c, d in arquivos.items() if aparece_no_menu(d)}
    if not arquivos or not shutil.which("dpkg-query"):
        return []
    donos = interpretar_donos(rodar(["dpkg-query", "-S", *arquivos]).stdout)
    apps = {}
    # Um pacote pode trazer vários atalhos: fica o de nome de arquivo mais curto.
    for caminho in sorted(donos, key=lambda c: (len(c), c)):
        pacote = donos[caminho]
        if caminho in arquivos and pacote in apps:
            apps[pacote].nomes += nomes_do_atalho(caminho, arquivos[caminho])
        if caminho in arquivos and pacote not in apps and not protegido(pacote):
            d = arquivos[caminho]
            apps[pacote] = App(DEB, pacote, d["Name"], icone=d.get("Icon", ""),
                               nomes=[pacote.split(":")[0], *nomes_do_atalho(caminho, d)],
                               instalado_em=data_instalacao_deb(pacote))
    if apps:
        r = rodar(["dpkg-query", "-W", "-f=${binary:Package}\t${Package}\t${Installed-Size}\n", *apps])
        for linha in r.stdout.splitlines():
            completo, curto, kib = (linha.split("\t") + ["", ""])[:3]
            app = apps.get(completo) or apps.get(curto)
            if app and kib.isdigit():
                app.tamanho = int(kib) * 1024
    return list(apps.values())


def interpretar_donos_rpm(caminhos, saida):
    """Lê donos de `rpm -qf`: {caminho: pacote}. Aceita registro exato (\\x1f/\\x1e), TAB ou linha a linha alinhada."""
    desejados = set(caminhos)
    donos = {}
    if "\x1f" in saida:
        for registro in saida.split("\x1e"):
            caminho, sep, pacote = registro.partition("\x1f")
            pacote = pacote.strip()
            if sep and caminho in desejados and pacote and caminho not in donos:
                donos[caminho] = pacote
        return donos
    linhas = saida.splitlines()
    if any("\t" in linha for linha in linhas):
        for linha in linhas:
            caminho, sep, pacote = linha.partition("\t")
            pacote = pacote.strip()
            if sep and caminho in desejados and pacote and caminho not in donos:
                donos[caminho] = pacote
        return donos
    if len(linhas) != len(caminhos) or any("\n" in c for c in caminhos):
        return {}
    for caminho, linha in zip(caminhos, linhas):
        pacote = linha.strip()
        if pacote and "is not owned by any package" not in pacote:
            donos[caminho] = pacote
    return donos


def listar_rpm(pasta="/usr/share/applications"):
    arquivos = {c: ler_desktop(c) for c in glob.glob(os.path.join(pasta, "*.desktop"))}
    arquivos = {c: d for c, d in arquivos.items() if aparece_no_menu(d)}
    if not arquivos or not shutil.which("rpm"):
        return []
    lista_caminhos = list(arquivos)
    donos = interpretar_donos_rpm(
        lista_caminhos,
        rodar(["rpm", "-qf", "--qf", "[%{FILENAMES}\x1f%{=NAME}\x1e]", "--", *lista_caminhos]).stdout,
    )
    apps = {}
    for caminho in sorted(donos, key=lambda c: (len(c), c)):
        pacote = donos[caminho]
        if caminho in arquivos and pacote in apps:
            apps[pacote].nomes += nomes_do_atalho(caminho, arquivos[caminho])
        if caminho in arquivos and pacote not in apps and not protegido(pacote):
            d = arquivos[caminho]
            apps[pacote] = App(RPM, pacote, d["Name"], icone=d.get("Icon", ""),
                               nomes=[pacote, *nomes_do_atalho(caminho, d)])
    if apps:
        r = rodar(["rpm", "-q", "--qf", "%{NAME}\t%{SIZE}\t%{INSTALLTIME}\n", "--", *apps])
        for linha in r.stdout.splitlines():
            nome, bytes_, instalado = (linha.split("\t") + ["", ""])[:3]
            if nome in apps:
                if bytes_.isdigit():
                    apps[nome].tamanho = int(bytes_)
                if instalado.isdigit():
                    apps[nome].instalado_em = max(apps[nome].instalado_em, float(int(instalado)))
    return list(apps.values())


def listar_sistema(pasta="/usr/share/applications"):
    return (listar_deb(pasta) if base_debian() else []) + (listar_rpm(pasta) if base_fedora() else []) + (arch.listar(pasta) if base_arch() else [])


def interpretar_flatpak(saida):
    apps = []
    for linha in saida.splitlines():
        p = linha.split("\t")
        if len(p) >= 4 and p[0]:
            escopo = "user" if p[3].strip() == "user" else p[3].strip()
            apps.append(App(FLATPAK, p[0], p[1] or p[0], tamanho_em_bytes(p[2]), p[0], escopo,
                            instalado_em=data_instalacao_flatpak(p[0], escopo)))
    return apps


def listar_flatpak():
    if not shutil.which("flatpak"):
        return []
    return interpretar_flatpak(
        rodar(["flatpak", "list", "--app", "--columns=application,name,size,installation"]).stdout)


def interpretar_snap(saida, base="/var/lib/snapd"):
    apps = []
    for linha in saida.splitlines()[1:]:
        p = linha.split()
        if len(p) < 4:
            continue
        nome, revisao = p[0], p[2]
        # Só os que têm atalho no menu; bases e temas ficam de fora.
        for caminho in sorted(glob.glob(f"{base}/desktop/applications/{nome}_*.desktop"), key=len):
            d = ler_desktop(caminho)
            if aparece_no_menu(d):
                snap_arq = f"{base}/snaps/{nome}_{revisao}.snap"
                try:
                    tamanho = os.path.getsize(snap_arq)
                except OSError:
                    tamanho = 0
                apps.append(App(SNAP, nome, d["Name"], tamanho, d.get("Icon", ""),
                                instalado_em=data_instalacao_arquivo(snap_arq)))
                break
    return apps


def snap_responde(tomada="/run/snapd.socket"):
    """Com o serviço do Snap parado, o comando espera quase um minuto para dizer que não deu."""
    return bool(shutil.which("snap")) and os.path.exists(tomada)


def listar_snap():
    return interpretar_snap(rodar(["snap", "list"]).stdout) if snap_responde() else []


def e_appimage(caminho):
    try:
        with open(caminho, "rb") as arq:
            cabeca = arq.read(11)
    except OSError:
        return False
    return cabeca[:4] == b"\x7fELF" and cabeca[8:11] in (b"AI\x01", b"AI\x02")


def pastas_appimage():
    casa = os.path.expanduser("~")
    nomes = ("AppImages", "Applications", "Aplicativos", "Downloads", ".local/bin", "Área de trabalho", "Desktop")
    return [os.path.join(casa, n) for n in nomes]


def listar_appimage(pastas=None, atalhos=None):
    pastas = pastas_appimage() if pastas is None else pastas
    atalhos = os.path.expanduser("~/.local/share/applications") if atalhos is None else atalhos
    por_alvo = {}
    for caminho in glob.glob(os.path.join(atalhos, "*.desktop")):
        d = ler_desktop(caminho)
        try:
            partes = shlex.split(d.get("Exec", ""))
        except ValueError:
            continue
        for parte in partes:
            if parte.startswith("/"):
                por_alvo.setdefault(os.path.realpath(parte), []).append((caminho, d))
    apps, vistos = [], set()
    for pasta in pastas:
        for caminho in sorted(glob.glob(os.path.join(pasta, "*")) + glob.glob(os.path.join(pasta, "*", "*"))):
            real = os.path.realpath(caminho)
            if real in vistos or not os.path.isfile(real) or not e_appimage(real):
                continue
            vistos.add(real)
            ligados = por_alvo.get(real, [])
            nome = re.sub(r"\.appimage$", "", os.path.basename(real), flags=re.I)
            nome = re.sub(r"[-_.](x86_64|amd64|aarch64|arm64)$", "", nome, flags=re.I)
            icone = ""
            if ligados:
                nome, icone = ligados[0][1]["Name"] or nome, ligados[0][1].get("Icon", "")
            # O ícone que o Faxina guardou ao instalar sai junto.
            nosso = [icone] if os.path.dirname(icone).endswith("/faxina/icones") and os.path.isfile(icone) else []
            apps.append(App(APPIMAGE, real, nome, os.path.getsize(real), icone, atalhos=[c for c, _ in ligados] + nosso,
                            nomes=[nome, *(n for c, d in ligados for n in nomes_do_atalho(c, d))],
                            instalado_em=data_instalacao_arquivo(real)))
    return apps


def listar_local(atalhos=None):
    """Programas instalados à mão, com atalho na conta da pessoa."""
    casa = os.path.expanduser("~")
    atalhos = os.path.join(casa, ".local/share/applications") if atalhos is None else atalhos
    apps = []
    for caminho in sorted(glob.glob(os.path.join(atalhos, "*.desktop"))):
        d = ler_desktop(caminho)
        if os.path.basename(caminho) == "local.faxina.Faxina.desktop" or not aparece_no_menu(d) or nix.da_loja(caminho):
            continue  # o que veio do Home Manager volta sozinho, e sai pela configuração
        try:
            partes = shlex.split(d.get("Exec", ""))
        except ValueError:
            continue
        # Só interessa o que chama um arquivo da própria conta, direto ou por um interpretador.
        programa = next((p for p in partes if p.startswith(casa + "/") and os.path.isfile(p)), "")
        if not programa and partes and "/" not in partes[0]:
            c = os.path.join(casa, ".local/bin", partes[0])
            programa = c if os.path.isfile(c) and not shutil.which(partes[0], path="/usr/local/bin:/usr/bin:/bin") else ""
        if not programa or e_appimage(programa):
            continue
        junto = []
        # Fora destas pastas pode ser um projeto da pessoa: sai só o atalho.
        if os.path.dirname(programa) in (os.path.join(casa, ".local/bin"), os.path.join(casa, "bin")):
            junto.append(programa)
        icone = d.get("Icon", "")
        if icone and "/" not in icone:
            junto += glob.glob(os.path.join(casa, ".local/share/icons/*/*/apps", glob.escape(icone) + ".*"))
        tamanho = sum(os.path.getsize(c) for c in (caminho, *junto))
        apps.append(App(LOCAL, caminho, d["Name"], tamanho, icone, atalhos=junto, nomes=nomes_do_atalho(caminho, d),
                        instalado_em=data_instalacao_arquivo(caminho)))
    return apps


def listar_tudo():
    """Devolve (aplicativos, erros). Uma fonte com problema não derruba as outras."""
    apps, erros = [], []
    fontes_ativas = []
    if base_debian():
        fontes_ativas.append((".deb", listar_deb))
    if base_fedora():
        fontes_ativas.append((".rpm", listar_rpm))
    if base_arch():
        fontes_ativas.append(("pacman", arch.listar))
    fontes_ativas += [("Flatpak", listar_flatpak), ("Snap", listar_snap),
                      ("AppImage", listar_appimage), ("Locais", listar_local)]
    for nome, funcao in fontes_ativas:
        try:
            apps += funcao()
        except Exception as e:  # noqa: BLE001
            erros.append(f"{nome}: {e}")
    return ordenar_apps(apps), erros


# ---------- remoção ----------

def interpretar_simulacao(saida):
    return re.findall(r"^Remv (\S+)", saida, flags=re.M)


def interpretar_simulacao_dnf(saida):
    """Lê os pacotes listados nas seções de remoção do DNF5."""
    secoes = (
        "Removing:",
        "Removing unused dependencies:",
        "Removing dependent packages:",
        "Removing groups:",
        "Removing environmental groups:",
    )
    nomes, dentro = [], False
    for linha in saida.splitlines():
        if linha.strip() in secoes and not linha.startswith(" "):
            dentro = True
            continue
        if dentro:
            if not linha.startswith(" "):
                dentro = False
                continue
            partes = linha.split()
            if partes:
                nomes.append(partes[0])
    return list(dict.fromkeys(nomes))


def essenciais(saida):
    achados = []
    for linha in saida.splitlines():
        nome, essencial, prot, prioridade = (linha.split("\t") + [""] * 4)[:4]
        if essencial == "yes" or prot == "yes" or prioridade == "required" or protegido(nome):
            achados.append(nome)
    return achados


def prever(app):
    """Antes de remover um pacote do sistema, pergunta ao gerenciador o que mais sairia junto. Não altera nada."""
    if app.tipo == PACMAN:
        return arch.prever(app)
    if app.tipo == RPM:
        r = rodar(["dnf5", "remove", "--assumeno", "--", app.id])
        texto = (r.stdout or "") + "\n" + (r.stderr or "")
        abortado = r.returncode == 1 and "Operation aborted by the user" in texto
        if r.returncode != 0 and not abortado:
            return Previa(bloqueio="O sistema não conseguiu preparar a remoção. " + resumo_erro(r))
        saem = interpretar_simulacao_dnf(texto)
        if not saem:
            return Previa(bloqueio="Este aplicativo já não está instalado.")
        ruins = [p for p in saem if protegido(p)]
        if ruins:
            return Previa(bloqueio="A remoção levaria junto partes essenciais do sistema"
                                   f": {', '.join(ruins[:4])}.")
        return Previa(outros=[p for p in saem if p != app.id])
    if app.tipo != DEB:
        return Previa()
    r = rodar(["apt-get", "-s", "remove", "--", app.id])
    if r.returncode != 0:
        return Previa(bloqueio="O sistema não conseguiu preparar a remoção. " + resumo_erro(r))
    saem = interpretar_simulacao(r.stdout)
    if not saem:
        return Previa(bloqueio="Este aplicativo já não está instalado.")
    r = rodar(["dpkg-query", "-W", "-f=${binary:Package}\t${Essential}\t${Protected}\t${Priority}\n", *saem])
    ruins = essenciais(r.stdout)
    if ruins or r.returncode != 0:
        return Previa(bloqueio="A remoção levaria junto partes essenciais do sistema"
                               + (f": {', '.join(ruins[:4])}." if ruins else "."))
    r = rodar(["dpkg-query", "-W", "-f=${binary:Package}\t${Depends}, ${Recommends}\n"])
    return Previa(outros=[p for p in saem if p.split(":")[0] != app.id.split(":")[0]],
                  de_fabrica=app.id.split(":")[0] in vieram_com_o_sistema(r.stdout))


def vieram_com_o_sistema(texto):
    """Nomes que os pacotes-lista da distribuição pedem, como o zorin-os-desktop."""
    nomes = set()
    for linha in texto.splitlines():
        pacote, _, pedidos = linha.partition("\t")
        if pacote.startswith(PREFIXOS_SISTEMA):
            nomes |= {re.split(r"[ :(]", p.strip(), maxsplit=1)[0] for p in re.split(r"[,|]", pedidos)}
    return nomes - {""}


def consequencias(app, outros=()):
    """O que deixa de funcionar, em frases simples. Vazio para um programa comum."""
    if app.tipo not in SISTEMA:
        return []
    eu, *resto = [p.split(":")[0] for p in (app.id, *outros)]
    frases = [FERRAMENTAS[n] for n in (eu, *resto) if n in FERRAMENTAS]
    if eu.startswith(PREFIXOS_SISTEMA) and not frases:
        frases.append("Ele faz parte do próprio sistema. Alguma configuração ou parte da aparência pode parar de funcionar.")
    if lista := next((n for n in resto if n.startswith(PREFIXOS_SISTEMA)), ""):
        frases.append(f"Sai junto o {lista}, que mantém o sistema completo. Nas próximas atualizações grandes, peças novas podem não chegar.")
    return list(dict.fromkeys(frases))


# Textos fixos: $1 é o pacote. Se o Faxina sumir no meio, a remoção continua até o fim em vez de parar pela metade.
REMOVER_DEB = """trap '' PIPE; export DEBIAN_FRONTEND=noninteractive
exec /usr/bin/apt-get -o DPkg::Lock::Timeout=30 remove -y -- "$1"
"""
REMOVER_RPM = """trap '' PIPE
exec /usr/bin/dnf5 remove -y -- "$1"
"""


def comando(app, apagar_dados=False, manter=()):
    if app.tipo == PACMAN:
        return ["pkexec", "/bin/sh", "-c", arch.REMOVER, "faxina", app.id, *manter]
    if app.tipo == DEB:
        return ["pkexec", "/bin/sh", "-c", REMOVER_DEB, "faxina", app.id]
    if app.tipo == RPM:
        return ["pkexec", "/bin/sh", "-c", REMOVER_RPM, "faxina", app.id]
    if app.tipo == FLATPAK:
        escopo = f"--{app.escopo}" if app.escopo in ("user", "system") else f"--installation={app.escopo}"
        return ["flatpak", "uninstall", "-y", "--noninteractive", escopo,
                *(["--delete-data"] if apagar_dados else []), app.id]
    if app.tipo == SNAP:
        return ["pkexec", shutil.which("snap") or "/usr/bin/snap", "remove",
                *(["--purge"] if apagar_dados else []), app.id]
    return ["gio", "trash", "--", app.id, *app.atalhos]


def ainda_instalado(app):
    if app.tipo == DEB:
        r = rodar(["dpkg-query", "-W", "-f=${db:Status-Status}", app.id])
        return r.returncode == 0 and r.stdout.strip() == "installed"
    if app.tipo == RPM:
        return rodar(["rpm", "-q", "--", app.id]).returncode == 0
    if app.tipo == PACMAN:
        return app.id in arch.instalados()
    if app.tipo == FLATPAK:
        escopo = f"--{app.escopo}" if app.escopo in ("user", "system") else f"--installation={app.escopo}"
        return rodar(["flatpak", "info", escopo, app.id]).returncode == 0
    if app.tipo == SNAP:
        return rodar(["snap", "list", app.id]).returncode == 0
    return os.path.exists(app.id)


# Os avisos mais comuns do apt, do dnf5, do pacman, do flatpak, do snap e do pkexec, do mais específico para o mais geral.
CONHECIDOS = [
    # Sem ninguém para mostrar a janela, o pkexec tenta o terminal. Aberto pelo menu, o Faxina não tem um.
    (r"textual authentication agent|local authentication agent|No authentication agent", "O sistema não abriu a janela da senha. Sair da conta e entrar de novo costuma resolver."),
    (r"Not authorized|authentication failed|incorrect password", "A senha não foi aceita."),
    (r"must be setuid root", "O NixOS não deixou pedir a senha. Ligue security.polkit.enablePkexecWrapper na configuração do sistema, refaça e tente de novo."),
    (r"Could not get lock|unable to lock database|Unable to acquire the dpkg|Waiting for process with pid|is another process using it|has .+ change in progress",
     "Outro programa está instalando ou atualizando algo agora. Espere ele terminar e tente de novo."),
    (r"dpkg was interrupted", "Uma instalação antiga ficou pela metade. Abra o Terminal e rode: sudo dpkg --configure -a"),
    (r"enough free space|No space left on device|not enough free disk space|Partition \S+ too full|not enough disk space|needs \d+MB more space", "Falta espaço no disco."),
    (r"Unmet dependencies|held broken packages|unmet dependencies", "Há pacotes com problema neste sistema. Abra o Terminal e rode: sudo apt --fix-broken install"),
    (r"\(PGP signature\)|signature from .+ is (unknown trust|marginal trust|invalid)|keyring is not writable|could not be looked up remotely",
     "As chaves que conferem os pacotes estão velhas ou incompletas. Abra o Terminal e rode: sudo pacman -Sy archlinux-keyring && sudo pacman -Su"),
    (r"exists in filesystem", "Um arquivo que não veio de nenhum pacote está no lugar de outro que precisava entrar. As notícias em archlinux.org costumam explicar o que fazer."),
    (r"breaks dependency|could not satisfy dependencies", "Um programa instalado, em geral da AUR, ainda precisa da versão antiga de uma peça. Atualize esse programa primeiro."),
    (r"broken dependencies", "Há pacotes com problema neste sistema. Abra o Terminal e rode: sudo dnf5 distro-sync"),
    (r"NO_PUBKEY|is not signed|signatures couldn't be verified|GPG check failed|Public key for .* is not installed",
     "Um dos repositórios não pôde ser confirmado como verdadeiro. Veja em Avançado, Repositórios."),
    (r"Temporary failure resolving|Could not resolve|Could not connect|Failed to fetch|Failed to download|failed retrieving file|failed to synchronize all databases|Cannot fetch updates|Connection timed out|Network is unreachable",
     "Não deu para baixar. Confira a internet e tente de novo."),
]


def resumo_erro(r):
    ditos = "\n".join(x for x in (r.stderr or r.stdout).splitlines() if not x.startswith("W: "))
    for padrao, frase in CONHECIDOS:
        if re.search(padrao, ditos):
            return frase
    linhas = [x.strip() for x in (r.stderr or r.stdout).splitlines() if x.strip()]
    return linhas[-1][:300] if linhas else f"Código de saída {r.returncode}."


def remover(app, apagar_dados=False, esperados=None):
    """Remove e confere o resultado. `esperados` é a lista que a pessoa viu na confirmação."""
    agora = None
    if app.tipo in SISTEMA:
        agora = prever(app)
        if agora.bloqueio:
            raise Falha(agora.bloqueio)
        if set(agora.outros) - set(esperados or []):
            raise Falha("Os pacotes mudaram desde a confirmação. Tente de novo.")
    r = rodar(comando(app, apagar_dados, agora.manter if agora else ()), tempo=None)
    if app.tipo in (*SISTEMA, SNAP) and r.returncode == 126:
        raise Cancelado()
    if r.returncode != 0:
        raise Falha(resumo_erro(r))
    if ainda_instalado(app):
        raise Falha("O comando terminou, mas o aplicativo continua instalado.")
