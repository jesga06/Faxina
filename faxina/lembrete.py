# SPDX-License-Identifier: MIT
"""Lembrete opcional de limpeza. Só avisa: quem apaga é sempre a pessoa. Não depende do GTK."""

import os
import re
import shutil
import subprocess
import sys

from . import appimage, limpeza, nix
from .fontes import Falha, resumo_erro, rodar, tamanho_legivel

ID = "local.faxina.Faxina"
UNIDADE = "faxina-lembrete"
VEZES = {"semana": "weekly", "mes": "monthly"}
MINIMO = 10**9
RAIZ = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def pasta():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "systemd", "user")


def programa():
    if arquivo := appimage.caminho():
        return [arquivo]  # a pasta de dentro do AppImage muda a cada abertura
    if RAIZ == "/usr/share/faxina":
        return ["/usr/bin/faxina"]
    if nix.base() or nix.da_loja(RAIZ):
        # O endereço na loja muda a cada atualização. Serve o do perfil, se a pessoa instalou; aberto por `nix run`, não há um.
        instalado = shutil.which("faxina") or ""
        return [] if not instalado or instalado.startswith(nix.LOJA) else [instalado]
    return ["/usr/bin/python3", os.path.join(RAIZ, "faxina.py")]


def frequencia():
    """'nunca', 'semana' ou 'mes'."""
    try:
        with open(os.path.join(pasta(), UNIDADE + ".timer"), encoding="utf-8") as arq:
            m = re.search(r"^OnCalendar=(\w+)$", arq.read(), re.M)
    except OSError:
        return "nunca"
    return next((k for k, v in VEZES.items() if m and v == m[1]), "nunca")


def escapar(parte):
    return '"' + parte.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def unidades(vez):
    alvo = programa()
    return {
        # KillMode=process: o Faxina aberto pelo aviso continua depois que o lembrete termina.
        ".service": f"[Unit]\nDescription=Lembrete de limpeza do Faxina\nConditionPathExists={alvo[-1].replace('%', '%%')}\n\n"
                    f"[Service]\nType=oneshot\nNice=19\nKillMode=process\nExecStart={' '.join(map(escapar, alvo))} --lembrete\n",
        ".timer": f"[Unit]\nDescription=Lembrete de limpeza do Faxina\n\n[Timer]\nOnCalendar={VEZES[vez]}\nPersistent=true\n"
                  "RandomizedDelaySec=20min\n\n[Install]\nWantedBy=timers.target\n",
    }


def _systemctl(*args):
    r = rodar(["systemctl", "--user", *args], tempo=30)
    if r.returncode != 0:
        raise Falha(resumo_erro(r))


def definir(vez):
    if vez not in VEZES:
        if os.path.exists(os.path.join(pasta(), UNIDADE + ".timer")):
            rodar(["systemctl", "--user", "disable", "--now", UNIDADE + ".timer"], tempo=30)
            for fim in (".timer", ".service"):
                if os.path.exists(c := os.path.join(pasta(), UNIDADE + fim)):
                    os.unlink(c)
            rodar(["systemctl", "--user", "daemon-reload"], tempo=30)
        return
    if not programa():
        raise Falha("Para ter o lembrete, instale o Faxina no seu sistema. Aberto direto pelo Nix, ele não tem um endereço fixo.")
    os.makedirs(pasta(), exist_ok=True)
    for fim, conteudo in unidades(vez).items():
        with open(os.path.join(pasta(), UNIDADE + fim), "w", encoding="utf-8") as arq:
            arq.write(conteudo)
    try:
        _systemctl("daemon-reload")
        _systemctl("enable", UNIDADE + ".timer")
        _systemctl("restart", UNIDADE + ".timer")
    except Falha:
        definir("nunca")
        raise


# ---------- o que roda na hora marcada ----------

def quanto():
    """Só o que a Limpeza já traz marcado."""
    return sum(i.tamanho for c in limpeza.categorias() if c.marcada for i in limpeza.itens(c.id))


def avisar(soma, espera=2 * 3600):
    """Mostra a notificação e espera um clique. Devolve True se a pessoa quis ver."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    nome, caminho = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
    onibus, laco, estado = Gio.bus_get_sync(Gio.BusType.SESSION), GLib.MainLoop(), {"id": None, "ver": False}

    def ao_sinal(_o, _de, _caminho, _interface, sinal, dados):
        valores = dados.unpack()
        if valores[0] != estado["id"]:
            return
        if sinal == "ActionInvoked":
            estado["ver"] = True
            laco.quit()
        elif sinal == "NotificationClosed":
            # O clique e o fechamento chegam quase juntos.
            GLib.timeout_add(300, laco.quit)
    onibus.signal_subscribe(nome, nome, None, caminho, None, Gio.DBusSignalFlags.NONE, ao_sinal)
    r = onibus.call_sync(nome, caminho, nome, "Notify", GLib.Variant("(susssasa{sv}i)", (
        "Faxina", 0, ID, f"Dá para liberar {tamanho_legivel(soma)}", "Nada é apagado sem você ver antes.",
        ["default", "Ver", "ver", "Ver o que é"], {"desktop-entry": GLib.Variant("s", ID)}, -1)),
        None, Gio.DBusCallFlags.NONE, 10000, None)
    estado["id"] = r.unpack()[0]
    GLib.timeout_add_seconds(espera, laco.quit)
    laco.run()
    return estado["ver"]


def principal():
    soma = quanto()
    print(f"Faxina: {tamanho_legivel(soma) or '0 MB'} para limpar")
    if soma >= MINIMO and avisar(soma):
        subprocess.Popen([*programa(), "--limpeza"], start_new_session=True)
    return 0


def disponivel():
    return bool(shutil.which("systemctl") and programa())


if __name__ == "__main__":
    sys.exit(principal())
