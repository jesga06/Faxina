# SPDX-License-Identifier: MIT
"""Encontra o que um aplicativo deixou na pasta pessoal. Não depende do GTK.

Só valem nomes idênticos aos do aplicativo: "code" não encontra "opencode".
"""

import glob
import os
import re
from dataclasses import dataclass

from . import config, limpeza
from .fontes import APPIMAGE, LOCAL, SISTEMA, nomes_do_nix, rodar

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
    de_outros = nomes_do_nix()
    for outro in instalados:
        if (outro.tipo, outro.id) != (app.tipo, app.id):
            de_outros |= nomes(outro)
    meus = nomes(app) - de_outros
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None:
        return []
    achados = {}

    def juntar(caminho, tipo, ativo=False):
        if limpeza._e_remoto_em(caminho, montagens):
            return
        if os.path.lexists(caminho) and caminho not in achados:
            achados[caminho] = Sobra(tipo, caminho, limpeza.ocupado(caminho), ativo)

    for pasta, tipo in ((".config", CONFIGURACOES), (".local/share", DADOS), (".local/state", DADOS), (".cache", CACHE)):
        base_p = casa(pasta)
        if limpeza._e_remoto_em(base_p, montagens):
            continue
        for c in limpeza.dentro(base_p):
            if os.path.basename(c).casefold() in meus:
                juntar(c, tipo)
    home_p = casa()
    if not limpeza._e_remoto_em(home_p, montagens):
        for c in limpeza.dentro(home_p):
            nome = os.path.basename(c)
            if nome.startswith(".") and nome[1:].casefold() in meus:
                juntar(c, DADOS)
    for n in meus:
        for caminho, tipo in CONHECIDAS.get(n, []):
            juntar(casa(caminho), tipo)

    protegidas = [*limpeza.sempre_protegidas(), *config.protegidas()]
    arquivos = [app.id, *app.atalhos] if app.tipo not in SISTEMA else []
    svc_dir = casa(".config/systemd/user")
    if not limpeza._e_remoto_em(svc_dir, montagens):
        for c in glob.glob(os.path.join(svc_dir, "*.service")):
            if limpeza._e_remoto_em(c, montagens):
                continue
            unidade = os.path.basename(c)
            if unidade.removesuffix(".service").casefold() in meus or executa(c, arquivos):
                juntar(c, SERVICO, rodar(["systemctl", "--user", "is-enabled", "--", unidade]).stdout.strip() == "enabled")
    auto_dir = casa(".config/autostart")
    if not limpeza._e_remoto_em(auto_dir, montagens):
        for c in glob.glob(os.path.join(auto_dir, "*.desktop")):
            if limpeza._e_remoto_em(c, montagens):
                continue
            if os.path.basename(c).removesuffix(".desktop").casefold() in meus or executa(c, arquivos):
                juntar(c, INICIO)

    removidos = set(arquivos)
    livres = [s for s in achados.values() if s.caminho not in removidos and not limpeza.e_protegido(s.caminho, protegidas)]
    ordem = [CONFIGURACOES, DADOS, CACHE, SERVICO, INICIO]
    return sorted(livres, key=lambda s: (ordem.index(s.tipo), s.caminho))


def remover(escolhidas):
    """Manda para a lixeira. Devolve os caminhos que não saíram."""
    protegidas = [*limpeza.sempre_protegidas(), *config.protegidas()]
    ficaram, mexeu = [], False
    for s in escolhidas:
        if limpeza.e_remoto(s.caminho) or limpeza.tem_montagem(s.caminho) or limpeza.e_protegido(s.caminho, protegidas):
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
