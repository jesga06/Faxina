# SPDX-License-Identifier: MIT
"""Usado no GitHub, dentro de um Arch limpo: lista, remove, restaura, limpa e atualiza com o pacman de verdade."""

import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.dont_write_bytecode = True
CACHE = "/var/cache/pacman/pkg"
obra = tempfile.mkdtemp()
os.chmod(obra, 0o755)
os.environ["HOME"] = os.path.join(obra, "casa")
os.makedirs(os.environ["HOME"])
# Sem uma sessão aberta não há quem peça a senha. O teste já roda como administrador.
with open(f"{obra}/pkexec", "w", encoding="utf-8") as arq:
    arq.write('#!/bin/sh\nexec "$@"\n')
os.chmod(f"{obra}/pkexec", 0o755)
os.environ["PATH"] = obra + ":" + os.environ["PATH"]

from faxina import arch, atualizacoes, backups, espaco, fontes, limpeza, repositorios, verificacao  # noqa: E402


def rodar(*args):
    r = subprocess.run(args, capture_output=True, text=True, check=False)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        r.check_returncode()
    return r.stdout


def montar(nome, versao, pede="", atalho=False):
    pasta = f"{obra}/{nome}-{versao}"
    os.makedirs(pasta)
    corpo = ":"
    if atalho:
        with open(f"{pasta}/atalho", "w", encoding="utf-8") as arq:
            arq.write(f"[Desktop Entry]\nType=Application\nName=Programa {nome}\nExec=true\n")
        corpo = f'install -Dm 644 "$startdir/atalho" "$pkgdir/usr/share/applications/{nome}.desktop"'
    with open(f"{pasta}/PKGBUILD", "w", encoding="utf-8") as arq:
        arq.write(f"pkgname={nome}\npkgver={versao}\npkgrel=1\narch=(any)\ndepends=({pede})\noptions=(!debug)\npackage() {{ {corpo}; }}\n")
    rodar("chown", "-R", "nobody", pasta)
    subprocess.run(["runuser", "-u", "nobody", "--", "env", f"HOME={pasta}", f"PKGDEST={pasta}", "PKGEXT=.pkg.tar.zst", "makepkg", "-d", "--noconfirm"],
                   cwd=pasta, check=True, capture_output=True)
    return f"{pasta}/{nome}-{versao}-1-any.pkg.tar.zst"


def app(nome):
    return next((a for a in fontes.listar_tudo()[0] if a.id == nome), None)


def passo(frase):
    print("--", frase, flush=True)


def listas_do_sistema():
    pasta = "/var/lib/pacman/sync"
    return {c: os.stat(f"{pasta}/{c}").st_mtime_ns for c in os.listdir(pasta)}


assert fontes.base_arch() and not fontes.base_debian() and not fontes.base_fedora()

passo("listar")
rodar("pacman", "-S", "--noconfirm", "--needed", "galculator", "mousepad")
da_aur, lista = montar("da-aur", "1.0", atalho=True), montar("teste-meta", "1.0", "galculator mousepad")
rodar("pacman", "-U", "--noconfirm", da_aur, lista)
rodar("pacman", "-D", "--asdeps", "galculator", "mousepad")
apps, erros = fontes.listar_tudo()
print([(a.id, a.nome, a.escopo, fontes.tamanho_legivel(a.tamanho), fontes.data_legivel(a.instalado_em)) for a in apps])
assert not erros and app("galculator").tamanho > 10**5 and app("galculator").instalado_em > 10**9
assert app("da-aur").escopo == "aur" and app("galculator").escopo == ""
assert app("da-aur").nome == "Programa da-aur"

passo("prever: sai a lista do sistema, e o que ela trazia não vira sobra")
previa = fontes.prever(app("galculator"))
print(previa)
assert previa.outros == ["teste-meta"] and previa.manter == ["mousepad"] and not previa.bloqueio
recusa = fontes.prever(fontes.App(fontes.PACMAN, "glibc", "glibc")).bloqueio
print("glibc:", recusa)
assert "essenciais" in recusa
print("sem ser administrador:", rodar("runuser", "-u", "nobody", "--", "pacman", "-Rc", "--print", "--print-format", "%n", "--", "galculator").split())

passo("backup, remover e restaurar, com o arquivo que o pacman guardou")
g = app("galculator")
shutil.copy2(lista, CACHE)
b = backups.criar(g, previa.outros)
print(sorted(os.listdir(b.pasta)), b.versao, b.dados["automaticos"])
fontes.remover(g, esperados=previa.outros)
assert not app("galculator") and "teste-meta" not in arch.instalados()
assert not arch.instalados()["mousepad"].automatico
assert "mousepad" not in {p.nome for p in arch.sobras()}
backups.restaurar(b)
assert app("galculator") and "teste-meta" in arch.instalados() and arch.instalados()["galculator"].automatico

passo("backup do que não está mais guardado: vem do arquivo histórico do Arch, com assinatura")
rodar("pacman", "-R", "--noconfirm", "teste-meta")
for c in os.listdir(CACHE):
    if c.startswith("mousepad-"):
        os.unlink(f"{CACHE}/{c}")
m = app("mousepad")
b = backups.criar(m)
print(sorted(os.listdir(b.pasta)))
assert any(n.endswith(".sig") for n in os.listdir(b.pasta))
fontes.remover(m, esperados=[])
backups.restaurar(b)
assert app("mousepad")

passo("backup de um da AUR: sem o arquivo recusa, com o do yay acha")
try:
    backups.criar(app("da-aur"))
    raise SystemExit("deveria recusar")
except fontes.Falha as e:
    print(e)
os.makedirs(os.path.expanduser("~/.cache/yay/da-aur"))
shutil.copy2(da_aur, os.path.expanduser("~/.cache/yay/da-aur"))
b = backups.criar(app("da-aur"))
fontes.remover(app("da-aur"), esperados=[])
backups.restaurar(b)
assert app("da-aur").escopo == "aur"

passo("limpeza")
rodar("pacman", "-U", "--noconfirm", "--asdeps", montar("peca-solta", "1.0"))
shutil.copy2(montar("peca-solta", "0.5"), CACHE)  # versão que não está em uso
soltos, velhos = limpeza.itens("sobras"), limpeza.itens("pacotes")
print("sobras:", [(i.nome, i.detalhe) for i in soltos])
print("pacotes velhos:", len(velhos), [(i.nome, i.detalhe) for i in velhos][:6])
assert "peca-solta" in {i.nome for i in soltos}
assert arch.instalados()["galculator"].automatico and "galculator" not in {i.nome for i in soltos}, "tem ícone no menu"
assert ("peca-solta", "Versão 0.5-1") in {(i.nome, i.detalhe) for i in velhos}


def guardados():
    return {arch.FIM_DE_PACOTE.sub("", c) for c in os.listdir(CACHE) if not c.endswith(".sig")}


saem = {i.nome for i in soltos}
devem_ficar = guardados() & {arch.nome_do_arquivo(p) for p in arch.instalados().values() if p.nome not in saem}
limpeza.limpar({"sobras": soltos, "pacotes": velhos})
assert "peca-solta" not in arch.instalados() and app("galculator")
assert devem_ficar <= guardados(), devem_ficar - guardados()
assert not {c for c in arch.baixados_velhos() if arch.partes_do_arquivo(c)[0] not in saem}, arch.baixados_velhos()

passo("instalador já usado")
nova = montar("da-aur", "2.0", atalho=True)
assert espaco.pacote_instalado(da_aur) and not espaco.pacote_instalado(nova)

passo("atualizar")
certo = arch.instalados()["galculator"].versao
rodar("pacman", "-U", "--noconfirm", montar("galculator", "0.1", atalho=True))
antes = listas_do_sistema()
busca = atualizacoes.procurar(fontes.listar_tudo()[0])
print([(i.id, i.nome, i.de, i.para, i.tamanho) for i in busca.itens], busca.erros)
assert not busca.erros and time.time() - busca.quando < 60, busca.quando
item = next(i for i in busca.itens if i.id == "galculator")
assert (item.de, item.para) == ("0.1-1", certo) and item.tamanho >= 0 and item.aplicativo
assert antes == listas_do_sistema(), "a busca mexeu na lista do sistema"
vivo, andou = atualizacoes.rodar_vivo, []


def espiar(comando, ler):
    def ver(linha):
        era = ler(linha)
        print("   ", "*" if era else " ", linha.rstrip())
        return era
    return vivo(comando, ver)


atualizacoes.rodar_vivo = espiar
atualizacoes.instalar(busca.itens, lambda parte, frase: andou.append((round(parte, 2), frase)))
print(andou)
assert arch.instalados()["galculator"].versao == certo and any("Instalando" in f for _, f in andou)
assert not atualizacoes.procurar().itens

passo("repositórios")
print([(r.nome, r.ativo, r.oficial, r.endereco) for r in repositorios.listar()], [(r.nome, r.detalhe) for r in repositorios.listar_agrupado()])
with open(arch.CONFIGURACAO, "a", encoding="utf-8") as arq:
    arq.write("\n[de-fora]\nSigLevel = Optional TrustAll\nServer = https://exemplo.invalid/$arch\n")


def de_fora():
    return next(r for r in repositorios.listar() if r.nome == "de-fora")


assert de_fora().ativo and not de_fora().oficial
for ligar in (False, True, False):
    repositorios.alternar(de_fora(), ligar)
    assert ("de-fora" in rodar("pacman-conf", "--repo-list").split()) == ligar == de_fora().ativo

print("reiniciar?", verificacao.reinicio())
rodar("pacman", "-R", "--noconfirm", "galculator", "mousepad", "da-aur")
shutil.rmtree(obra, ignore_errors=True)
print("Tudo certo no Arch")
