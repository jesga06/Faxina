# SPDX-License-Identifier: MIT
"""O que muda no Arch e nos derivados dele: o pacman, a AUR e o jeito de atualizar. Não depende do GTK."""

import functools
import glob
import os
import re
import shutil
from dataclasses import dataclass, field
from urllib.parse import quote

from . import fontes

CACHES_AUR = {"yay": "*", "paru": "clone/*", "pikaur": "pkg", "pamac": "*"}
ARQUIVO_MORTO = "https://archive.archlinux.org/packages"
NOME = re.compile(r"[A-Za-z0-9@_+][A-Za-z0-9@._+-]*")
DONO = re.compile(r"^(/.+) is owned by (\S+) \S+$", re.M)
FIM_DE_PACOTE = re.compile(r"\.pkg\.tar(\.\w+)?$")

# Textos fixos: o que muda entra sempre como argumento, nunca dentro do texto.
# $1 é o pacote. O resto são peças que uma lista do sistema trazia: viram escolha da pessoa, para não passarem por sobra depois.
REMOVER = """trap '' PIPE; p=$1; shift
[ $# = 0 ] || /usr/bin/pacman -D --asexplicit --noconfirm -- "$@" >/dev/null || exit 1
exec /usr/bin/pacman -Rc --noconfirm -- "$p"
"""
# $1 são os pacotes que tinham vindo como peça de outro, o resto são os arquivos.
INSTALAR = """trap '' PIPE; autos=$1; shift
/usr/bin/pacman -U --noconfirm -- "$@" || exit 1
[ -z "$autos" ] || /usr/bin/pacman -D --asdeps --noconfirm $autos >/dev/null
"""
# No Arch não existe atualizar só uma parte: ou vai tudo, ou os programas param de se entender. As chaves vêm antes,
# senão um computador parado há meses recusa os pacotes novos.
ATUALIZAR = ("echo faxina:baixar; { /usr/bin/pacman -Sy --needed --noconfirm archlinux-keyring || /usr/bin/pacman -Sy; } "
             "&& /usr/bin/pacman -Su --noconfirm || r=1")
# O que tem ícone no menu fica: mesmo que tenha vindo com outro, a pessoa pode estar usando.
TIRAR_SOBRAS = 'a=$(/usr/bin/pacman -Qoq /usr/share/applications/*.desktop 2>/dev/null); o=$(/usr/bin/pacman -Qdtq | /usr/bin/grep -vxF -e "$a"); [ -z "$o" ] || /usr/bin/pacman -Rs --noconfirm -- $o || r=1'


@dataclass
class Pacote:
    nome: str
    versao: str
    arquitetura: str = ""
    tamanho: int = 0
    quando: float = 0.0
    automatico: bool = False  # veio como peça de outro
    pede: list = field(default_factory=list)


def banco_do_pacman():
    r = fontes.rodar(["pacman-conf", "DBPath"])
    pasta = r.stdout.rstrip("\n")
    return pasta if not r.returncode and os.path.isabs(pasta) and "\n" not in pasta else ""


@functools.lru_cache(maxsize=1)
def base():
    """Olha o pacote que todo Arch tem, porque dá para instalar o pacman no Debian e o apt no Arch."""
    banco = banco_do_pacman() if shutil.which("pacman") else ""
    return bool(banco and glob.glob(f"{glob.escape(banco)}/local/filesystem-[0-9]*/desc"))


def interpretar_desc(texto):
    campos, atual = {}, None
    for linha in texto.splitlines():
        if re.fullmatch(r"%[A-Z0-9]+%", linha):
            atual = campos.setdefault(linha.strip("%"), [])
        elif linha and atual is not None:
            atual.append(linha)
    return campos


def instalados(banco=None):
    """{nome: Pacote}, lido direto do registro do pacman."""
    achados = {}
    if banco is None:
        raiz = banco_do_pacman()
        if not raiz:
            return {}
        banco = os.path.join(raiz, "local")
    for caminho in glob.glob(f"{glob.escape(banco)}/*/desc"):
        try:
            with open(caminho, encoding="utf-8", errors="replace") as arq:
                c = interpretar_desc(arq.read())
            nome = c["NAME"][0]

            def numero(chave, c=c):
                valor = (c.get(chave) or ["0"])[0]
                return int(valor) if valor.isdigit() else 0
            achados[nome] = Pacote(nome, c["VERSION"][0], (c.get("ARCH") or [""])[0], numero("SIZE"), float(numero("INSTALLDATE")),
                                   numero("REASON") == 1, [re.split(r"[<>=]", x, maxsplit=1)[0] for x in c.get("DEPENDS", [])])
        except (OSError, KeyError, IndexError):
            continue
    return achados


def nomes(saida):
    """Só aceita nome de pacote, um por linha. Os avisos do pacman ficam de fora."""
    return [x for x in dict.fromkeys(x.strip() for x in saida.splitlines()) if NOME.fullmatch(x)]


def listar(pasta="/usr/share/applications"):
    arquivos = {c: fontes.ler_desktop(c) for c in glob.glob(os.path.join(pasta, "*.desktop"))}
    arquivos = {c: d for c, d in arquivos.items() if fontes.aparece_no_menu(d)}
    if not arquivos:
        return []
    donos = dict(DONO.findall(fontes.rodar(["pacman", "-Qo", "--", *arquivos]).stdout))
    todos, de_fora, apps = instalados(), set(nomes(fontes.rodar(["pacman", "-Qmq"]).stdout)), {}
    # Um pacote pode trazer vários atalhos: fica o de nome de arquivo mais curto.
    for caminho in sorted(donos, key=lambda c: (len(c), c)):
        pacote = donos[caminho]
        if caminho not in arquivos or pacote not in todos:
            continue
        if pacote in apps:
            apps[pacote].nomes += fontes.nomes_do_atalho(caminho, arquivos[caminho])
        elif not fontes.protegido(pacote):
            d, p = arquivos[caminho], todos[pacote]
            apps[pacote] = fontes.App(fontes.PACMAN, pacote, d["Name"], p.tamanho, d.get("Icon", ""), "aur" if pacote in de_fora else "",
                                      nomes=[pacote, *fontes.nomes_do_atalho(caminho, d)], instalado_em=p.quando)
    return list(apps.values())


# ----- remover -----

def lista_do_sistema(pacote):
    """plasma-meta e parecidos não têm nada dentro: só pedem outros pacotes."""
    return pacote.nome.endswith(("-meta", "-desktop-settings")) or pacote.tamanho == 0


def prever(app):
    """O que mais sairia junto. Não altera nada nem pede senha."""
    todos = instalados()
    if app.id not in todos:
        return fontes.Previa(bloqueio="Este aplicativo já não está instalado.")
    if fontes.protegido(app.id):
        return fontes.Previa(bloqueio=f"A remoção levaria junto partes essenciais do sistema: {app.id}.")
    r = fontes.rodar(["pacman", "-Rc", "--print", "--print-format", "%n", "--", app.id])
    saem = [n for n in nomes(r.stdout) if n in todos]
    if r.returncode != 0 or app.id not in saem:
        return fontes.Previa(bloqueio="O sistema não conseguiu preparar a remoção. " + fontes.resumo_erro(r))
    if ruins := [p for p in saem if fontes.protegido(p)]:
        return fontes.Previa(bloqueio=f"A remoção levaria junto partes essenciais do sistema: {', '.join(ruins[:4])}.")
    listas = [todos[n] for n in saem if n != app.id and lista_do_sistema(todos[n])]
    manter = sorted({x for p in listas for x in p.pede if x in todos and todos[x].automatico} - set(saem))
    return fontes.Previa(outros=[n for n in saem if n != app.id], manter=manter)


def sobras():
    """[Pacote] que entraram como peça de outro e ninguém usa mais, com as peças deles."""
    atalhos = glob.glob("/usr/share/applications/*.desktop")
    com_icone = set(nomes(fontes.rodar(["pacman", "-Qoq", "--", *atalhos]).stdout)) if atalhos else set()
    orfaos = [n for n in nomes(fontes.rodar(["pacman", "-Qdtq"]).stdout) if n not in com_icone]
    if not orfaos:
        return []
    r = fontes.rodar(["pacman", "-Rs", "--print", "--print-format", "%n", "--", *orfaos])
    if r.returncode != 0:
        raise fontes.Falha("Não deu para conferir os pacotes que sobraram. " + fontes.resumo_erro(r))
    todos = instalados()
    saem = [todos[n] for n in nomes(r.stdout) if n in todos]
    return [] if any(fontes.protegido(p.nome) for p in saem) else saem


# ----- pacotes guardados -----

def nome_do_arquivo(p):
    return f"{p.nome}-{p.versao}-{p.arquitetura}"


def partes_do_arquivo(caminho):
    """(nome, versão) de um arquivo do pacman, ou None."""
    base_ = FIM_DE_PACOTE.sub("", os.path.basename(caminho))
    partes = base_.rsplit("-", 3)
    return (partes[0], f"{partes[1]}-{partes[2]}") if len(partes) == 4 and base_ != os.path.basename(caminho) else None


def pastas_do_pacman():
    """O pacman lê os Include e devolve cada CacheDir na ordem de busca."""
    r = fontes.rodar(["pacman-conf", "CacheDir"])
    pastas = r.stdout.splitlines()
    if r.returncode or not all(map(os.path.isabs, pastas)):
        return []
    return list(dict.fromkeys(map(os.path.normpath, pastas)))


def metodos_de_limpeza():
    r = fontes.rodar(["pacman-conf", "CleanMethod"])
    return set(r.stdout.split()) if not r.returncode else set()


def baixados_velhos():
    """Instaladores de versões que não estão mais em uso. O da versão atual fica: é ele que permite o backup."""
    metodos = metodos_de_limpeza()
    # KeepCurrent sozinho pode remover a própria versão instalada.
    if "KeepInstalled" not in metodos or metodos - {"KeepInstalled", "KeepCurrent"}:
        return []
    em_uso = {(p.nome, p.versao) for p in instalados().values()}
    if not em_uso:
        return []
    if "KeepCurrent" in metodos:
        r = fontes.rodar(["pacman", "-Sl"])
        if r.returncode or r.stderr or not r.stdout.strip():
            return []
        for linha in r.stdout.splitlines():
            campos = linha.split()
            if len(campos) < 3:
                return []
            em_uso.add((campos[1], campos[2]))
    achados = []
    for pasta in pastas_do_pacman():
        try:
            nomes = os.listdir(pasta)
        except OSError:
            return []  # O pacman limpa todas as pastas. Não ofereça uma revisão incompleta.
        achados.extend(os.path.join(pasta, n) for n in nomes if ".pkg.tar" in n and not n.startswith(".")
                       and not n.endswith((".sig", ".part")) and partes_do_arquivo(n) not in em_uso)
    return achados


def achar_guardado(p, pastas_pacman):
    """O arquivo do pacote já está no computador? Os da AUR ficam na pasta de quem os montou."""
    nome = glob.escape(nome_do_arquivo(p))
    pastas = [glob.escape(pasta) for pasta in pastas_pacman]
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    pastas.extend(os.path.join(glob.escape(cache), pasta, sub) for pasta, sub in CACHES_AUR.items())
    for pasta in pastas:
        for c in sorted(glob.glob(f"{pasta}/{nome}.pkg.tar*")):
            if FIM_DE_PACOTE.search(c) and not c.endswith((".sig", ".part")) and os.path.isfile(c) and not os.path.islink(c):
                return c
    return ""


def baixar(endereco, destino, limite=4 * 10**9):
    import urllib.request
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "Faxina"})
    with urllib.request.urlopen(pedido, timeout=60) as resposta, open(destino, "wb") as arq:
        lido = 0
        while pedaco := resposta.read(2**20):
            lido += len(pedaco)
            if lido > limite:
                raise OSError("grande demais")
            arq.write(pedaco)


def buscar_no_arquivo_morto(p, pasta):
    """O Arch guarda toda versão que já publicou. Vem com a assinatura, que o pacman confere ao restaurar."""
    for fim in (".pkg.tar.zst", ".pkg.tar.xz"):
        nome = nome_do_arquivo(p) + fim
        endereco = f"{ARQUIVO_MORTO}/{p.nome[0].lower()}/{quote(p.nome)}/{quote(nome)}"
        destino = os.path.join(pasta, nome)
        try:
            baixar(endereco + ".sig", destino + ".sig", 10**6)  # pequena: já diz se a versão existe
            baixar(endereco, destino)
            return destino
        except (OSError, ValueError):
            for c in (destino, destino + ".sig"):
                if os.path.exists(c):
                    os.unlink(c)
    return ""


def guardar(app, outros, pasta):
    """Põe em `pasta` o instalador de cada pacote que vai sair, na mesma versão."""
    todos = instalados()
    faltam, saem = [], [todos[n] for n in (app.id, *outros) if n in todos]
    if app.id not in todos:
        raise fontes.Falha("Este aplicativo já não está instalado.")
    pastas = pastas_do_pacman()
    for p in saem:
        if "/" in nome_do_arquivo(p):
            faltam.append(p.nome)
        elif achado := achar_guardado(p, pastas):
            shutil.copy2(achado, pasta)
            if os.path.isfile(achado + ".sig"):
                shutil.copy2(achado + ".sig", pasta)
        elif not buscar_no_arquivo_morto(p, pasta):
            faltam.append(p.nome)
    if faltam:
        raise fontes.Falha("Não achei uma cópia de: " + ", ".join(faltam[:5])
                           + ". Confira a internet. Os da AUR só dão para guardar se o yay ou o paru ainda tiver o arquivo que montou.")
    return {"versao": todos[app.id].versao, "automaticos": [p.nome for p in saem if p.automatico]}


def ja_instalado(caminho):
    """O arquivo é de um pacote que está aqui, na mesma versão ou em uma mais nova?"""
    r = fontes.rodar(["pacman", "-Qp", "--", caminho])
    partes = r.stdout.split()
    if r.returncode != 0 or len(partes) != 2 or partes[0] not in (todos := instalados()):
        return False
    r = fontes.rodar(["vercmp", todos[partes[0]].versao, partes[1]])
    return r.returncode == 0 and r.stdout.strip() in ("0", "1")


# ----- atualizações -----

def pasta_das_novidades():
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "faxina", "pacman")


def interpretar_novidades(saida, tamanhos=""):
    """[(nome, de, para, bytes)] do `checkupdates`. `tamanhos` é nome, TAB e quanto falta baixar."""
    pesos = {n: int(t) for n, _, t in (x.partition("\t") for x in tamanhos.splitlines()) if t.isdigit()}
    return [(m[1], m[2], m[3], pesos.get(m[1], 0)) for m in re.finditer(r"^(\S+) (\S+) -> (\S+)$", saida, re.M)]


def novidades():
    """Usa uma lista separada. Baixar a lista do sistema sem atualizar em seguida é o que quebra um Arch."""
    if not shutil.which("checkupdates"):
        r = fontes.rodar(["pacman", "-Qu"])
        return interpretar_novidades(r.stdout) if r.returncode in (0, 1) else []
    lugar = pasta_das_novidades()
    os.makedirs(os.path.dirname(lugar), mode=0o700, exist_ok=True)
    r = fontes.rodar(["env", f"CHECKUPDATES_DB={lugar}", "checkupdates", "--nocolor"], tempo=180)
    if r.returncode in (0, 2):
        anotar_busca()
    if r.returncode == 2:  # nada novo
        return []
    if r.returncode != 0:
        raise fontes.Falha(fontes.resumo_erro(r))
    pesos = fontes.rodar(["pacman", "-Sup", "--dbpath", lugar, "--print-format", "%n\t%s"], tempo=60).stdout
    return interpretar_novidades(r.stdout, pesos)


def anotar_busca():
    """A data dos arquivos da lista é a do servidor, e não a de quando a pessoa procurou."""
    try:
        with open(pasta_das_novidades() + ".quando", "w", encoding="utf-8"):
            pass
        os.utime(pasta_das_novidades() + ".quando")
    except OSError:
        pass


def ultima_busca():
    try:
        return os.stat(pasta_das_novidades() + ".quando").st_mtime
    except OSError:
        banco = banco_do_pacman()
        return max((os.stat(c).st_mtime for c in glob.glob(f"{glob.escape(banco)}/sync/*.db")), default=0.0) if banco else 0.0


def falta_reiniciar(modulos="/usr/lib/modules"):
    """Atualizar o kernel apaga os módulos do que está em uso: até reiniciar, pendrive e Wi-Fi podem não funcionar."""
    try:
        return bool(os.listdir(modulos)) and not os.path.isdir(os.path.join(modulos, os.uname().release))
    except OSError:
        return False


# ----- repositórios -----

CONFIGURACAO = "/etc/pacman.conf"
OFICIAIS = {"core", "extra", "community", "multilib", "core-testing", "extra-testing", "multilib-testing", "core-staging", "extra-staging", "multilib-staging",
            "testing", "staging", "kde-unstable", "gnome-unstable", "endeavouros", "garuda", "eos", "holo", "jupiter", "manjaro", "biglinux-stable"}
SECAO = re.compile(r"^(?P<fora>#\s*)?\[(?P<nome>[A-Za-z0-9@._+-]+)\]\s*$")
AJUSTE = re.compile(r"^(?P<fora>#\s*)?(?:Server|CacheServer|Include|SigLevel|Usage)\s*=\s*(?P<valor>.*)$")


def secoes(texto):
    """[(nome, ativo, [linhas da seção], endereço)] do pacman.conf, inclusive as desligadas com #."""
    linhas, achadas = texto.splitlines(), []
    for i, linha in enumerate(linhas):
        m = SECAO.match(linha)
        if not m or m["nome"] == "options":
            continue
        minhas, endereco, fora = [i], "", bool(m["fora"])
        for j in range(i + 1, len(linhas)):
            a = AJUSTE.match(linhas[j])
            if not a:
                if SECAO.match(linhas[j]) or not linhas[j].strip():
                    break
                continue
            if bool(a["fora"]) == fora:
                minhas.append(j)
                if not linhas[j].lstrip("# ").startswith(("SigLevel", "Usage")):
                    endereco = endereco or a["valor"].strip()
        if endereco.startswith("/") or re.match(r"(https?|ftp|rsync)://", endereco):  # os exemplos do arquivo não contam
            achadas.append((m["nome"], not fora, minhas, endereco))
    return achadas


def oficial(nome):
    return nome in OFICIAIS or nome.startswith("cachyos")


def alternar_secao(texto, posicao, ligar):
    linhas = texto.splitlines(keepends=True)
    for i in secoes(texto)[posicao][2]:
        linhas[i] = re.sub(r"^#\s*", "", linhas[i]) if ligar else "#" + linhas[i]
    return "".join(linhas)
