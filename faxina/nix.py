# SPDX-License-Identifier: MIT
"""O que muda no NixOS, onde os programas vêm de uma configuração e moram em /nix/store. Não depende do GTK."""

import functools
import glob
import os
import re

LOJA = "/nix/store"
PERFIS = "/nix/var/nix/profiles"
PROGRAMAS = "/run/current-system/sw"


@functools.lru_cache(maxsize=1)
def base():
    """É o NixOS? Ter o Nix não basta: ele também se instala no Ubuntu, no Fedora e no Arch, e lá quem manda é o sistema."""
    if os.path.exists("/etc/NIXOS"):
        return True
    try:
        with open("/etc/os-release", encoding="utf-8", errors="replace") as arq:
            return bool(re.search(r'^ID="?nixos"?$', arq.read(), re.M))
    except OSError:
        return False


def da_loja(caminho):
    """Está em /nix/store, direto ou por um atalho? Lá é só leitura, e quem troca é a configuração."""
    return os.path.realpath(caminho).startswith(LOJA + "/")


def aqui(roteiro):
    """O mesmo roteiro com senha, com os programas onde o NixOS guarda. Lá, /usr/bin não tem quase nada."""
    return f"PATH={PROGRAMAS}/bin\n" + roteiro.replace("/usr/bin/", PROGRAMAS + "/bin/") if base() else roteiro


def perfis():
    """Onde aparecem os programas da configuração do sistema, do Home Manager e do `nix profile`."""
    casa = os.path.expanduser("~")
    return [PROGRAMAS, *glob.glob("/etc/profiles/per-user/*"), casa + "/.nix-profile", casa + "/.local/state/nix/profile", PERFIS + "/default"]


def falta_reiniciar(ligado="/run/booted-system", proximo=PERFIS + "/system"):
    """O computador ligou com um kernel, e o próximo início já usa outro?"""
    for peca in ("kernel", "initrd", "kernel-modules"):
        antes, depois = os.path.join(ligado, peca), os.path.join(proximo, peca)
        if os.path.exists(antes) and os.path.exists(depois) and os.path.realpath(antes) != os.path.realpath(depois):
            return True
    return False


def abre_appimage(registros="/proc/sys/fs/binfmt_misc"):
    """No NixOS, um AppImage só abre se a pessoa ligou isso na configuração."""
    return bool(glob.glob(registros + "/*[aA]pp[iI]mage*"))


def sem_endereco(texto, achar):
    """Troca /nix/store/…/bin/programa por programa nas linhas que abrem um atalho: o endereço muda a cada atualização."""
    return re.sub(r"^((?:Try)?Exec=)" + LOJA + r"/[^/\s]+/bin/([^\s/]+)", lambda m: m[1] + m[2] if achar(m[2]) else m[0], texto, flags=re.M)
