# SPDX-License-Identifier: MIT
"""Usado no GitHub, em cada sistema: remove um pacote com o gerenciador de verdade e confere se o Faxina acha a pasta que ficou.
Uso: testar-orfas.py deb|rpm|pacman"""

import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.dont_write_bytecode = True
CASA = os.environ["HOME"] = tempfile.mkdtemp()

from faxina import orfas  # noqa: E402

POR, TIRAR = {"deb": (["apt-get", "install", "-y"], ["apt-get", "remove", "-y"]), "rpm": (["dnf5", "install", "-y"], ["dnf5", "remove", "-y"]),
              "pacman": (["pacman", "-S", "--noconfirm"], ["pacman", "-R", "--noconfirm"])}[sys.argv[1]]


def rodar(comando):
    r = subprocess.run([*comando, "figlet"], capture_output=True, text=True, check=False)
    if r.returncode:
        sys.exit(r.stdout[-2000:] + r.stderr[-2000:])


def pasta(caminho):
    os.makedirs(f"{CASA}/{caminho}")
    with open(f"{CASA}/{caminho}/a", "w", encoding="utf-8") as arq:
        arq.write("x" * 9000)


def achadas():
    return {o.id: o for o in orfas.procurar()}


for c in (".config/figlet", ".cache/figlet", ".config/bash", ".config/nunca-existiu", ".var/app/org.exemplo.Saiu/config"):
    pasta(c)
rodar(POR)
assert set(achadas()) == {"org.exemplo.Saiu"}, achadas()
rodar(TIRAR)
tem = achadas()
assert set(tem) == {"figlet", "org.exemplo.Saiu"}, tem
assert len(tem["figlet"].pastas) == 2 and abs(tem["figlet"].removido - time.time()) < 2 * orfas.DIA, tem
rodar(POR)
assert "figlet" not in achadas(), "o programa voltou, e a pasta ainda aparecia como sobra"
print("Sobras certas:", sys.argv[1])
