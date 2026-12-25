# SPDX-License-Identifier: MIT
"""Cuidados para rodar de dentro de um AppImage. Fora dele, não faz nada.

O AppImage aponta variáveis de ambiente para as bibliotecas que vêm com ele. O Faxina já as leu ao
abrir, e os programas que ele chama (apt, flatpak, gio) precisam usar as do sistema.
"""

import os

DO_INICIO = ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH", "PYTHONNOUSERSITE", "PYTHONDONTWRITEBYTECODE", "ARGV0")
DEPOIS_DO_GTK = ("GI_TYPELIB_PATH", "GDK_PIXBUF_MODULE_FILE", "XDG_DATA_DIRS")


def caminho():
    """O arquivo .AppImage que está rodando, ou vazio."""
    return os.environ.get("APPIMAGE", "") if os.environ.get("FAXINA_APPIMAGE") else ""


def devolver(nomes):
    if not os.environ.get("FAXINA_APPIMAGE"):
        return
    for nome in nomes:
        antigo = os.environ.pop("FAXINA_ANTES_" + nome, "")
        if antigo:
            os.environ[nome] = antigo
        else:
            os.environ.pop(nome, None)


def antes():
    devolver(DO_INICIO)


def depois():
    """Chamado com o GTK já carregado."""
    if not os.environ.get("FAXINA_APPIMAGE"):
        return
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    # Os dois são lidos uma vez só e ficam guardados.
    GLib.get_system_data_dirs()
    GdkPixbuf.Pixbuf.get_formats()
    devolver(DEPOIS_DO_GTK)


def programa(nome):
    """(caminho, ambiente) de um programa que vem dentro do AppImage. Fora dele, é o do sistema."""
    usr = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../.."))
    dentro = os.path.join(usr, "bin", nome)
    if caminho() and os.path.isfile(dentro):
        return dentro, dict(os.environ, LC_ALL="C.UTF-8", LD_LIBRARY_PATH=os.path.join(usr, "lib"))
    return nome, dict(os.environ, LC_ALL="C.UTF-8")


# ----- atalho no menu, que o AppImage não cria sozinho -----

NOME = "local.faxina.Faxina"
DADOS = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "dados")


def da_conta(*partes):
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), *partes)


def linha_exec(programa=""):
    """Como a especificação dos atalhos pede: aspas, e barra dobrada por ser um texto dentro de outro."""
    c = programa or caminho()
    for especial in ("\\", '"', "`", "$"):
        c = c.replace(especial, "\\" + especial)
    return 'Exec="' + c.replace("%", "%%").replace("\\", "\\\\") + '"'


def no_menu():
    try:
        with open(da_conta("applications", NOME + ".desktop"), encoding="utf-8") as arq:
            return linha_exec() in arq.read().splitlines()
    except (OSError, ValueError):
        return False


def icones():
    """(de onde, para onde) de cada tamanho do ícone."""
    pares = [(os.path.join(DADOS, NOME + ".svg"), da_conta("icons/hicolor/scalable/apps", NOME + ".svg"))]
    pasta = os.path.join(DADOS, "icone")
    return pares + [(os.path.join(pasta, t, NOME + ".png"), da_conta("icons/hicolor", t, "apps", NOME + ".png")) for t in sorted(os.listdir(pasta))]


def por_no_menu():
    for origem, destino in icones():
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(origem, "rb") as de, open(destino, "wb") as para:
            para.write(de.read())
    atalho = da_conta("applications", NOME + ".desktop")
    os.makedirs(os.path.dirname(atalho), exist_ok=True)
    with open(atalho + ".novo", "w", encoding="utf-8") as arq:
        arq.write("[Desktop Entry]\nType=Application\nName=Faxina\nComment=Limpar o sistema e remover aplicativos\n"
                  f"{linha_exec()}\nIcon={NOME}\nCategories=System;Utility;\nKeywords=desinstalar;remover;aplicativos;\n")
    os.replace(atalho + ".novo", atalho)


def tirar_do_menu():
    if not no_menu():
        return  # é de outro Faxina
    for arq in (da_conta("applications", NOME + ".desktop"), *(destino for _, destino in icones())):
        if os.path.exists(arq):
            os.unlink(arq)
