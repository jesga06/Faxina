# SPDX-License-Identifier: MIT
"""Usado no GitHub: publica uma versão 99.0.0 de mentira neste computador e faz o Faxina instalado se atualizar para ela.
Uso: testar-atualizacao.py deb|rpm|pacman|appimage"""

import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

forma, obra = sys.argv[1], tempfile.mkdtemp()
try:
    os.chmod(obra, 0o755)
    AQUI = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    sys.path.insert(0, "/usr/share/faxina" if forma in ("deb", "rpm", "pacman") else AQUI)
    sys.dont_write_bytecode = True
    from faxina import VERSAO, novaversao  # noqa: E402


    def rodar(*args):
        return subprocess.run(args, check=True, capture_output=True, text=True).stdout


    # O que está em dist/, com outro número.
    nome = novaversao.ARQUIVOS[forma]
    novo = os.path.join(obra, nome)
    if forma == "deb":
        rodar("dpkg-deb", "-R", f"{AQUI}/dist/{nome}", f"{obra}/raiz")
        for arquivo in ("DEBIAN/control", "usr/share/faxina/faxina/__init__.py"):
            with open(f"{obra}/raiz/{arquivo}", encoding="utf-8") as arq:
                texto = arq.read()
            with open(f"{obra}/raiz/{arquivo}", "w", encoding="utf-8") as arq:
                arq.write(re.sub(rf'(?m)^(Version: |VERSAO = "){re.escape(VERSAO)}', r"\g<1>99.0.0", texto))
        rodar("dpkg-deb", "--root-owner-group", "--build", f"{obra}/raiz", novo)
        # Sem uma sessão aberta não há quem peça a senha. O teste já roda como administrador.
        with open(f"{obra}/pkexec", "w", encoding="utf-8") as arq:
            arq.write('#!/bin/sh\nexec "$@"\n')
        os.chmod(f"{obra}/pkexec", 0o755)
        os.environ["PATH"] = obra + ":" + os.environ["PATH"]
    elif forma == "rpm":
        raiz = f"{obra}/faxina-99.0.0"
        os.makedirs(raiz)
        cpio = subprocess.Popen(["rpm2cpio", f"{AQUI}/dist/{nome}"], stdout=subprocess.PIPE)
        subprocess.run(["cpio", "-idmu"], stdin=cpio.stdout, cwd=raiz, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if cpio.wait() != 0:
            raise subprocess.CalledProcessError(cpio.returncode, ["rpm2cpio", f"{AQUI}/dist/{nome}"])
        init = f"{raiz}/usr/share/faxina/faxina/__init__.py"
        with open(init, encoding="utf-8") as arq:
            texto = arq.read()
        with open(init, "w", encoding="utf-8") as arq:
            arq.write(re.sub(rf'(?m)^VERSAO = "{re.escape(VERSAO)}"', 'VERSAO = "99.0.0"', texto))
        top = f"{obra}/rpmbuild"
        for p in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS", "tmp"):
            os.makedirs(f"{top}/{p}")
        rodar("tar", "-czf", f"{top}/SOURCES/faxina-99.0.0.tar.gz", "-C", obra, "faxina-99.0.0")
        with open(f"{top}/SPECS/faxina.spec", "w", encoding="utf-8") as arq:
            arq.write(
                "Name: faxina\nVersion: 99.0.0\nRelease: 1\nSummary: Faxina\nLicense: MIT\nBuildArch: noarch\n"
                "Source0: %{name}-%{version}.tar.gz\n%description\nFaxina\n"
                "%prep\n%setup -q -n faxina-%{version}\n%install\ncp -a usr %{buildroot}/\n"
                "%postun\nif [ \"${1:-}\" = 0 ]; then\n  rm -rf /usr/share/faxina/__pycache__ /usr/share/faxina/faxina/__pycache__\n"
                "  rmdir /usr/share/faxina/faxina /usr/share/faxina 2>/dev/null || true\nfi\n"
                "%files\n/usr/bin/faxina\n/usr/share/faxina\n/usr/share/applications/local.faxina.Faxina.desktop\n"
                "/usr/share/metainfo/local.faxina.Faxina.metainfo.xml\n/usr/share/icons/hicolor/*/apps/local.faxina.Faxina.*\n/usr/share/doc/faxina\n"
            )
        rodar("rpmbuild", "--define", f"_topdir {top}", "--define", f"_tmppath {top}/tmp", "-bb", f"{top}/SPECS/faxina.spec")
        pronto = [f"{r}/{n}" for r, _, ns in os.walk(f"{top}/RPMS") for n in ns if n.endswith(".rpm")][0]
        rodar("cp", pronto, novo)
        with open(f"{obra}/pkexec", "w", encoding="utf-8") as arq:
            arq.write('#!/bin/sh\nexec "$@"\n')
        os.chmod(f"{obra}/pkexec", 0o755)
        os.environ["PATH"] = obra + ":" + os.environ["PATH"]
    elif forma == "pacman":
        raiz = f"{obra}/raiz"
        os.makedirs(raiz)
        rodar("tar", "-xf", f"{AQUI}/dist/{nome}", "-C", raiz, "usr")
        init = f"{raiz}/usr/share/faxina/faxina/__init__.py"
        with open(init, encoding="utf-8") as arq:
            texto = arq.read()
        with open(init, "w", encoding="utf-8") as arq:
            arq.write(re.sub(rf'(?m)^VERSAO = "{re.escape(VERSAO)}"', 'VERSAO = "99.0.0"', texto))
        with open(f"{obra}/PKGBUILD", "w", encoding="utf-8") as arq:
            arq.write('pkgname=faxina\npkgver=99.0.0\npkgrel=1\narch=(any)\noptions=(!strip !debug)\ninstall=faxina.install\npackage() { cp -a "$startdir/raiz/usr" "$pkgdir/"; }\n')
        with open(f"{obra}/faxina.install", "w", encoding="utf-8") as arq:
            arq.write("post_remove() {\n  rm -rf /usr/share/faxina\n}\n")
        rodar("chown", "-R", "nobody", obra)
        subprocess.run(["runuser", "-u", "nobody", "--", "env", f"HOME={obra}", f"PKGDEST={obra}", "PKGEXT=.pkg.tar.zst", "makepkg", "-d", "--noconfirm"],
                       cwd=obra, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        rodar("cp", f"{obra}/faxina-99.0.0-1-any.pkg.tar.zst", novo)
        with open(f"{obra}/pkexec", "w", encoding="utf-8") as arq:
            arq.write('#!/bin/sh\nexec "$@"\n')
        os.chmod(f"{obra}/pkexec", 0o755)
        os.environ["PATH"] = obra + ":" + os.environ["PATH"]
    else:
        atual = f"{obra}/Meu Faxina.AppImage"
        rodar("cp", f"{AQUI}/dist/{nome}", atual)
        rodar("cp", f"{AQUI}/dist/{nome}", novo)
        with open(novo, "ab") as arq:
            arq.write(b"99.0.0")  # sobra no fim não atrapalha, e deixa a soma diferente
        os.environ.update(FAXINA_APPIMAGE="1", APPIMAGE=atual)
    with open(novo, "rb") as arq:
        conteudo = arq.read()


    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            corpo = conteudo if self.path != "/api" else json.dumps({"tag_name": "v99.0.0", "assets": [
                {"name": nome, "size": len(conteudo), "digest": "sha256:" + hashlib.sha256(conteudo).hexdigest(), "browser_download_url": f"{onde}/{nome}"}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *_):
            pass


    site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    onde = f"http://127.0.0.1:{site.server_port}"
    threading.Thread(target=site.serve_forever, daemon=True).start()
    novaversao.API, novaversao.ORIGEM = onde + "/api", onde + "/"

    assert novaversao.forma() == forma, novaversao.forma()
    assert novaversao.atualizar() == "99.0.0"
    comando, ambiente = novaversao.reabertura()
    if forma == "appimage":
        with open(atual, "rb") as arq:
            assert arq.read() == conteudo
        ambiente["APPIMAGE_EXTRACT_AND_RUN"] = "1"  # aqui não dá para montar AppImages
    saida = subprocess.run([*comando, "--versao"], env=ambiente, check=True, capture_output=True, text=True).stdout.strip()
    assert saida == ("Faxina 99.0.0" if forma in ("deb", "rpm", "pacman") else f"Faxina {VERSAO}"), saida
    print(f"Do {VERSAO} para o 99.0.0 ({forma}): atualizou e abriu")
finally:
    shutil.rmtree(obra, ignore_errors=True)
