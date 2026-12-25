# SPDX-License-Identifier: MIT
"""Encontra o que um aplicativo deixou na pasta pessoal. Não depende do GTK.

Só valem nomes idênticos aos do aplicativo: "code" não encontra "opencode".
"""

import glob
import os
import re
import shutil
import time
from dataclasses import dataclass

from . import arch, config, fontes, limpeza
from .fontes import APPIMAGE, LOCAL, SISTEMA, rodar

CONFIGURACOES, DADOS, CACHE, SERVICO, INICIO = "Configurações", "Dados", "Cache", "Serviço", "Inicialização"

# Pastas de uso geral, ou nomes comuns demais para dizer de quem são.
GENERICOS = {
    "app", "apps", "application", "applications", "autostart", "backgrounds", "bash", "bin", "cache", "calendar", "config",
    "data", "dbus-1", "dconf", "desktop", "electron", "env", "evolution", "flatpak", "fontconfig", "fonts", "gio", "glib-2.0",
    "gnome", "gnome-shell", "gnupg", "goa-1.0", "gtk-2.0", "gtk-3.0", "gtk-4.0", "gvfs-metadata", "ibus", "icons", "java",
    "keyrings", "local", "main", "menus", "mime", "monitors", "mozilla", "nautilus", "node", "pki", "pulse", "python",
    "python3", "run", "session", "snap", "sounds", "ssh", "ssl", "start", "system", "systemd", "themes", "thumbnails",
    "trash", "user", "var", "wayland", "xdg", "xorg", "zorin",
}

# Pastas que não têm o nome do programa.
CONHECIDAS = {
    "brave-browser": [(".config/BraveSoftware/Brave-Browser", CONFIGURACOES), (".cache/BraveSoftware/Brave-Browser", CACHE)],
    "code": [(".vscode", DADOS)],
    "firefox": [(".mozilla/firefox", DADOS), (".config/mozilla/firefox", DADOS), (".cache/mozilla/firefox", CACHE)],
    "thunderbird": [(".thunderbird", DADOS)],
}


@dataclass
class Sobra:
    tipo: str
    caminho: str
    tamanho: int
    ativo: bool = False  # serviço que inicia sozinho


def casa(*partes):
    return os.path.join(os.path.expanduser("~"), *partes)


def nomes(app):
    """Nomes exatos pelos quais o aplicativo pode ser reconhecido."""
    achados = set()
    for nome in app.nomes:
        nome = nome.casefold()
        for n in (nome, nome.removesuffix("-stable")):
            if len(n) >= 3 and n not in GENERICOS and "/" not in n:
                achados.add(n)
    return achados


def executa(caminho, arquivos):
    """O serviço ou atalho chama um dos arquivos que serão removidos?"""
    try:
        with open(caminho, encoding="utf-8", errors="replace") as arq:
            linhas = [x.split("=", 1)[1] for x in arq if re.match(r"\s*Exec(Start)?\s*=", x)]
    except OSError:
        return False
    return any(re.search(r"(^|[\s\"'=@-])" + re.escape(a) + r"($|[\s\"'])", x.strip()) for x in linhas for a in arquivos)


def procurar(app, instalados=()):
    """Sobras prováveis. Nomes usados também por outro aplicativo instalado são descartados."""
    if app.tipo not in (*SISTEMA, APPIMAGE, LOCAL):
        return []  # Flatpak e Snap têm pasta própria, tratada na remoção
    de_outros = set()
    for outro in instalados:
        if (outro.tipo, outro.id) != (app.tipo, app.id):
            de_outros |= nomes(outro)
    meus = nomes(app) - de_outros
    achados = {}

    def juntar(caminho, tipo, ativo=False):
        if os.path.lexists(caminho) and caminho not in achados:
            achados[caminho] = Sobra(tipo, caminho, limpeza.ocupado(caminho), ativo)

    for pasta, tipo in ((".config", CONFIGURACOES), (".local/share", DADOS), (".local/state", DADOS), (".cache", CACHE)):
        for c in limpeza.dentro(casa(pasta)):
            if os.path.basename(c).casefold() in meus:
                juntar(c, tipo)
    for c in limpeza.dentro(casa()):
        nome = os.path.basename(c)
        if nome.startswith(".") and nome[1:].casefold() in meus:
            juntar(c, DADOS)
    for n in meus:
        for caminho, tipo in CONHECIDAS.get(n, []):
            juntar(casa(caminho), tipo)

    arquivos = [app.id, *app.atalhos] if app.tipo not in SISTEMA else []
    for c in glob.glob(casa(".config/systemd/user/*.service")):
        unidade = os.path.basename(c)
        if unidade.removesuffix(".service").casefold() in meus or executa(c, arquivos):
            juntar(c, SERVICO, rodar(["systemctl", "--user", "is-enabled", "--", unidade]).stdout.strip() == "enabled")
    for c in glob.glob(casa(".config/autostart/*.desktop")):
        if os.path.basename(c).removesuffix(".desktop").casefold() in meus or executa(c, arquivos):
            juntar(c, INICIO)

    protegidas = [*limpeza.sempre_protegidas(), *config.protegidas()]
    removidos = set(arquivos)
    livres = [s for s in achados.values() if s.caminho not in removidos and not limpeza.e_protegido(s.caminho, protegidas)]
    ordem = [CONFIGURACOES, DADOS, CACHE, SERVICO, INICIO]
    return sorted(livres, key=lambda s: (ordem.index(s.tipo), s.caminho))


def remover(escolhidas):
    """Manda para a lixeira. Devolve os caminhos que não saíram."""
    protegidas = [*limpeza.sempre_protegidas(), *config.protegidas()]
    ficaram, mexeu = [], False
    for s in escolhidas:
        if limpeza.e_protegido(s.caminho, protegidas):
            ficaram.append(s.caminho)
            continue
        if s.tipo == SERVICO:
            mexeu = True
            rodar(["systemctl", "--user", "disable", "--now", "--", os.path.basename(s.caminho)])
        rodar(["gio", "trash", "--", s.caminho], tempo=600)
        if os.path.lexists(s.caminho):
            ficaram.append(s.caminho)
    if mexeu:
        rodar(["systemctl", "--user", "daemon-reload"])
    return ficaram


# ---------- varredura de dados órfãos de aplicativos já removidos ----------

EXTRAS_ORFAOS = {
    "amd", "cargo", "cinnamon", "code", "chromium", "dconf", "faxina", "fontconfig", "git", "go", "go-build",
    "google-chrome", "gradle", "heronite", "heroic", "jetbrains", "kde", "localsearch", "lutris", "lxqt", "m2",
    "mate", "mesa_shader_cache", "mesa_shader_cache_db", "npm", "nvidia", "pip", "pipewire", "plasma",
    "radv_builtin_shaders", "rustup", "steam", "tracker3", "uv", "vscode", "wireplumber", "xfce4",
    "breeze", "kded5", "kded6", "kconf_update", "session", "vulkan", "gstreamer-1.0", "mesa",
    "recently-used.xbel", "trash", "flatpak", "snap", "user-dirs.dirs", "user-dirs.locale",
}


@dataclass
class Orfao:
    caminho: str
    tipo: str
    tamanho: int
    confianca: str  # "exata" ou "heuristica"
    detalhe: str


def _executaveis_path():
    nomes_bin = set()
    dirs = os.environ.get("PATH", "").split(os.pathsep) + [casa(".local", "bin"), casa("bin")]
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        try:
            for nome in os.listdir(d):
                nomes_bin.add(nome.casefold())
        except OSError:
            continue
    return nomes_bin


def _pacotes_sistema():
    """Conjunto de nomes de pacotes instalados (lowercase), ou None em caso de erro (fail closed)."""
    if fontes.base_arch():
        try:
            return {n.casefold() for n in arch.instalados()}
        except Exception:  # noqa: BLE001
            return None
    if fontes.base_fedora() and not fontes.base_debian():
        r = rodar(["rpm", "-qa", "--qf", "%{NAME}\n"])
        if r.returncode != 0:
            return None
        return {linha.strip().casefold() for linha in r.stdout.splitlines() if linha.strip()}
    if fontes.base_debian():
        r = rodar(["dpkg-query", "-W", "-f=${binary:Package}\n"])
        if r.returncode != 0:
            return None
        nomes_pac = set()
        for linha in r.stdout.splitlines():
            p = linha.strip().casefold()
            if p:
                nomes_pac.add(p)
                nomes_pac.add(p.split(":", 1)[0])
        return nomes_pac
    return None


def _flatpaks_instalados():
    """(apps_ids, todos_ids) ou None se flatpak não existir ou falhar."""
    if not shutil.which("flatpak"):
        return None
    r_apps = rodar(["flatpak", "list", "--app", "--columns=application"])
    r_todos = rodar(["flatpak", "list", "--columns=application"])
    if r_apps.returncode != 0 or r_todos.returncode != 0:
        return None
    apps = {x.strip() for x in r_apps.stdout.splitlines() if x.strip()}
    todos = {x.strip() for x in r_todos.stdout.splitlines() if x.strip()}
    return apps, todos


def _snaps_instalados():
    """Conjunto de nomes de snaps instalados ou None se snap não existir ou falhar."""
    if not shutil.which("snap"):
        return None
    r = rodar(["snap", "list"])
    if r.returncode != 0:
        return None
    return {linha.split()[0] for linha in r.stdout.splitlines()[1:] if linha.split()}


def _seguro_orfao(caminho, protegidas):
    return (
        os.path.isdir(caminho)
        and not os.path.islink(caminho)
        and not os.path.ismount(caminho)
        and not limpeza.tem_montagem(caminho)
        and not limpeza.e_protegido(caminho, protegidas)
    )


def orfaos(dias_minimos=7, agora=None):
    """Lista pastas provavelmente deixadas por aplicativos já desinstalados.

    Separa certeza alta (Flatpak/Snap exato) de heurística conservadora.
    Todos os itens encontrados devem ser enviados à Lixeira.
    """
    agora = time.time() if agora is None else agora
    limite_mtime = agora - dias_minimos * 86400
    protegidas = [*limpeza.sempre_protegidas(), *config.protegidas()]
    achados = []
    vistas = set()

    # 1. Certeza alta: ~/.var/app/<id> e ~/snap/<nome>
    fp = _flatpaks_instalados()
    if fp is not None:
        fp_apps, fp_todos = fp
        for pasta in limpeza.dentro(casa(".var", "app")):
            app_id = os.path.basename(pasta)
            if app_id in fp_apps or not _seguro_orfao(pasta, protegidas):
                continue
            vistas.add(os.path.realpath(pasta))
            achados.append(Orfao(
                pasta, DADOS, limpeza.ocupado(pasta), "exata",
                "Flatpak não está mais instalado (certeza alta). Vai para a lixeira.",
            ))
    else:
        fp_todos = set()

    snaps = _snaps_instalados()
    if snaps is not None:
        for pasta in limpeza.dentro(casa("snap")):
            nome_snap = os.path.basename(pasta)
            if nome_snap in snaps or not _seguro_orfao(pasta, protegidas):
                continue
            vistas.add(os.path.realpath(pasta))
            achados.append(Orfao(
                pasta, DADOS, limpeza.ocupado(pasta), "exata",
                "Snap não está mais instalado (certeza alta). Vai para a lixeira.",
            ))

    # 2. Heurística conservadora (fail closed se apps ou pacotes falharem)
    pacotes = _pacotes_sistema()
    if pacotes is None:
        return achados
    apps, erros = fontes.listar_tudo()
    if erros:
        return achados

    conhecidos = (
        GENERICOS
        | EXTRAS_ORFAOS
        | {n.casefold() for n in (*limpeza.MODELOS, *limpeza.NAO_VOLTAM)}
        | pacotes
        | {x.casefold() for x in fp_todos}
        | {x.casefold() for x in (snaps or ())}
        | _executaveis_path()
    )
    for app in apps:
        conhecidos |= nomes(app)
        if app.id:
            conhecidos.add(os.path.basename(app.id).casefold())
            conhecidos.add(app.id.split(":")[0].casefold())

    cache_home = limpeza.pasta_cache()
    raizes = (
        (casa(".config"), CONFIGURACOES),
        (casa(".local", "share"), DADOS),
        (casa(".local", "state"), DADOS),
        (cache_home, CACHE),
    )
    for base, tipo in raizes:
        for pasta in limpeza.dentro(base):
            nome_p = os.path.basename(pasta)
            if nome_p.startswith(".") or len(nome_p) < 3:
                continue
            if nome_p.casefold() in conhecidos or not _seguro_orfao(pasta, protegidas):
                continue
            real = os.path.realpath(pasta)
            if real in vistas:
                continue
            try:
                if os.lstat(pasta).st_mtime >= limite_mtime:
                    continue
            except OSError:
                continue
            vistas.add(real)
            achados.append(Orfao(
                pasta, tipo, limpeza.ocupado(pasta), "heuristica",
                f"{tipo} sem aplicativo correspondente encontrado. Confira antes de marcar. Vai para a lixeira.",
            ))

    return achados
