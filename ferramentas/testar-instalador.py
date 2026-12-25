# SPDX-License-Identifier: MIT
"""Usado no GitHub, em cada sistema: monta pacotes pequenos e instala com o Faxina, com o gerenciador de verdade.
Uso: testar-instalador.py deb|rpm|pacman"""

import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

forma, obra = sys.argv[1], tempfile.mkdtemp()
AQUI = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, AQUI)
sys.dont_write_bytecode = True
os.chmod(obra, 0o755)
os.environ["HOME"] = f"{obra}/casa"
os.makedirs(f"{obra}/casa/Downloads")
# Sem uma sessão aberta não há quem peça a senha. O teste já roda como administrador.
with open(f"{obra}/pkexec", "w", encoding="utf-8") as arq:
    arq.write('#!/bin/sh\nexec "$@"\n')
os.chmod(f"{obra}/pkexec", 0o755)
os.environ["PATH"] = obra + ":" + os.environ["PATH"]

from faxina import fontes, instalador  # noqa: E402

ATALHO = "[Desktop Entry]\nType=Application\nName=Hello\nName[pt_BR]=Olá {0}\nExec=true\n"


def escrever(caminho, conteudo):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arq:
        arq.write(conteudo)


def rodar(*args, pasta=None):
    r = subprocess.run(args, capture_output=True, text=True, cwd=pasta, check=False)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        r.check_returncode()


def montar(nome, versao, pede="", briga=""):
    pasta = tempfile.mkdtemp(dir=obra)
    os.chmod(pasta, 0o755)
    escrever(f"{pasta}/atalho", ATALHO.format(nome))
    destino = f"{pasta}/raiz/usr/share/applications/{nome}.desktop"
    if forma == "deb":
        escrever(destino, ATALHO.format(nome))
        escrever(f"{pasta}/raiz/DEBIAN/control", f"Package: {nome}\nVersion: {versao}\nArchitecture: all\nMaintainer: a <a@b>\nInstalled-Size: 9\nHomepage: https://exemplo.org\n"
                 + (f"Depends: {pede}\n" if pede else "") + (f"Conflicts: {briga}\n" if briga else "") + "Description: Teste\n")
        rodar("dpkg-deb", "--root-owner-group", "-b", f"{pasta}/raiz", f"{pasta}/{nome}.deb")
        return f"{pasta}/{nome}.deb"
    if forma == "rpm":
        escrever(f"{pasta}/a.spec", f"Name: {nome}\nVersion: {versao}\nRelease: 1\nSummary: Teste\nLicense: MIT\nURL: https://exemplo.org\nBuildArch: noarch\n"
                 + (f"Requires: {pede}\n" if pede else "") + (f"Conflicts: {briga}\n" if briga else "")
                 + f"%description\nTeste\n%install\ninstall -Dm 644 {pasta}/atalho %{{buildroot}}/usr/share/applications/{nome}.desktop\n%files\n/usr/share/applications/{nome}.desktop\n")
        rodar("rpmbuild", "--define", f"_topdir {pasta}/top", "-bb", f"{pasta}/a.spec")
        return f"{pasta}/top/RPMS/noarch/{nome}-{versao}-1.noarch.rpm"
    escrever(f"{pasta}/PKGBUILD", f"pkgname={nome}\npkgver={versao}\npkgrel=1\npkgdesc=Teste\nurl=https://exemplo.org\narch=(any)\ndepends=({pede})\nconflicts=({briga})\noptions=(!debug)\n"
             f'package() {{ install -Dm 644 "$startdir/atalho" "$pkgdir/usr/share/applications/{nome}.desktop"; }}\n')
    rodar("chown", "-R", "nobody", pasta)
    rodar("runuser", "-u", "nobody", "--", "env", f"HOME={pasta}", f"PKGDEST={pasta}", "PKGEXT=.pkg.tar.zst", "makepkg", "-d", "--noconfirm", pasta=pasta)
    return f"{pasta}/{nome}-{versao}-1-any.pkg.tar.zst"


def passo(frase):
    print("--", frase, flush=True)


def ver(caminho):
    a = instalador.olhar(caminho)
    plano = instalador.simular(a)
    print("  ", a.nome, a.versao, "|", plano)
    return a, plano


passo("instalar, com nome de arquivo complicado")
baixado = f"{obra}/casa/Downloads/teste um (1) $x" + instalador.FINAIS[forma if forma != "pacman" else fontes.PACMAN]
shutil.copy(montar("faxina-teste", "1.0"), baixado)
print("  ", instalador.em_downloads())
assert instalador.em_downloads()[0][2] == instalador.VER
a, plano = ver(baixado)
assert a.site == "https://exemplo.org" and not a.impede and not plano.bloqueio and plano.entram == ["faxina-teste"], (a, plano)
assert forma == "rpm" or a.nome == "Olá faxina-teste", a.nome
app = instalador.instalar(a, plano)
assert app and app.nome == "Olá faxina-teste" and app.id == "faxina-teste", app
assert instalador.em_downloads()[0][2] == instalador.JA_TEM

passo("a mesma de novo, uma mais velha e uma mais nova")
assert "mesma versão" in ver(baixado)[1].bloqueio
assert "mais nova" in ver(montar("faxina-teste", "0.9"))[1].bloqueio
a, plano = ver(montar("faxina-teste", "2.0"))
assert plano.mudam == ["faxina-teste"] and plano.atual and not plano.saem and not plano.bloqueio
instalador.instalar(a, plano)
assert instalador.versao_instalada(a) == a.versao

passo("dentro de um .zip")
com_zip = f"{obra}/casa/Downloads/varios.zip"
dentro = montar("faxina-zip", "1.0")
with zipfile.ZipFile(com_zip, "w") as z:
    z.write(dentro, "pasta/" + os.path.basename(dentro))
itens, _ = instalador.olhar_dentro(com_zip)
a = instalador.tirar_de_dentro(com_zip, itens[0])
assert instalador.instalar(a, instalador.simular(a)).id == "faxina-zip"

passo("falta uma peça que não existe")
bloqueio = ver(montar("faxina-falta", "1.0", pede="peca-que-nao-existe"))[1].bloqueio
print("  ", bloqueio)
assert "peças que o seu sistema não tem" in bloqueio

passo("briga com um que já existe")
a, plano = ver(montar("faxina-briga", "1.0", briga="faxina-zip"))
if forma == "deb":  # o apt sabe tirar o outro, e a pessoa vê e confirma antes
    assert plano.saem == ["faxina-zip"] and not plano.bloqueio
    instalador.instalar(a, plano)
    assert not instalador.versao_instalada(instalador.Arquivo("", fontes.DEB, "", "faxina-zip"))
else:
    assert plano.bloqueio

passo("trocado depois de conferido")
trocado = montar("faxina-troca", "1.0")
a, plano = ver(trocado)
with open(trocado, "ab") as arq:
    arq.write(b"x")
try:
    instalador.instalar(a, plano)
    raise SystemExit("deveria recusar")
except fontes.Falha as e:
    print("  ", e)
r = subprocess.run(["/bin/sh", "-c", instalador.INSTALAR[a.tipo], "faxina", trocado, a.soma], capture_output=True, text=True, check=False)
assert r.returncode == 3, r  # e a parte que roda com senha também confere

passo("AppImage de verdade")
appimage = f"{AQUI}/dist/Faxina.AppImage"
if os.path.isfile(appimage):
    baixado = f"{obra}/casa/Downloads/Faxina novo.AppImage"
    shutil.copy(appimage, baixado)
    a, plano = ver(baixado)
    app = instalador.instalar(a, plano)
    print("  ", app)
    assert app.nome == "Faxina" and not os.path.exists(baixado) and os.access(app.id, os.X_OK)
    assert len(app.atalhos) == 2 and os.path.getsize(app.atalhos[1]) > 100, app.atalhos

for tipo in (fontes.FLATPAK, fontes.SNAP):
    nome, pacote, _ = instalador.APOIO[tipo]
    passo(f"pôr o {nome}")
    if motivo := instalador.sem_apoio(tipo):
        print("  ", motivo)
        assert (tipo, forma) == (fontes.SNAP, "pacman") or os.path.exists(instalador.BLOQUEIO_DO_MINT)
        continue
    if not instalador.tem_apoio(tipo):
        assert instalador.falta_apoio(instalador.Arquivo("", tipo, ""))
        vem, saem = instalador.o_que_vem_com_o_apoio(tipo)
        print("  ", len(vem), vem[:8], saem)
        assert pacote in vem and not saem
        instalador.por_apoio(tipo)
    assert instalador.tem_apoio(tipo)

for nome in ("faxina-teste", "faxina-zip", "faxina-briga"):
    tirar = {"deb": ["dpkg", "-P"], "rpm": ["rpm", "-e"], "pacman": ["pacman", "-R", "--noconfirm"]}[forma]
    subprocess.run([*tirar, nome], capture_output=True, check=False)
shutil.rmtree(obra, ignore_errors=True)
print("Instalador certo:", forma)
