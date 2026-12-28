# SPDX-License-Identifier: MIT
"""Reconhece o arquivo que a pessoa baixou, mostra o que ele faria e instala. Não depende do GTK.

Reconhecer pelo conteúdo e nunca pelo nome é o que impede instalar uma coisa achando que é outra.
Entre a conferência e a instalação o arquivo é comparado de novo, já em uma pasta que só o administrador altera.
"""

import configparser
import fnmatch
import glob
import hashlib
import os
import re
import shutil
import stat
import struct
import subprocess
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass, field

from . import appimage, arch, espaco, fontes, nix, orfas
from .fontes import APPIMAGE, DEB, FLATPAK, PACMAN, RPM, SNAP, Cancelado, Falha, resumo_erro, rodar

COMPACTADO, WINDOWS, ROTEIRO, CODIGO, PRONTO, FECHADO, OUTRO = (
    "compactado", "windows", "roteiro", "codigo", "pronto", "fechado", "outro")
INSTALAVEIS = (DEB, RPM, PACMAN, APPIMAGE, FLATPAK, SNAP)
O_QUE_E = {DEB: "Pacote do Ubuntu, Zorin, Mint e Debian", RPM: "Pacote do Fedora e parecidos", PACMAN: "Pacote do Arch",
           APPIMAGE: "AppImage. Funciona em qualquer Linux", FLATPAK: "Flatpak. Funciona em qualquer Linux",
           SNAP: "Snap"}
DE_QUEM = {DEB: "Ubuntu, Zorin, Mint e Debian", RPM: "Fedora e parecidos", PACMAN: "Arch e derivados"}
FINAIS = {DEB: ".deb", RPM: ".rpm", PACMAN: ".pkg.tar.zst"}
# Por que não dá para instalar cada um: (título, explicação).
NAO_DA = {
    WINDOWS: ("Este programa é do Windows", "Arquivos .exe e .msi não funcionam no Linux. Procure no site do programa a versão para Linux."),
    ROTEIRO: ("Este arquivo é uma lista de comandos", "Ele pode fazer qualquer coisa no computador, e não dá para mostrar antes o que ele vai mudar. "
              "Por segurança, o Faxina não roda. Procure no site do programa um pacote para o seu sistema."),
    CODIGO: ("Aqui dentro está o código do programa", "É a receita, e não o programa pronto: alguém ainda precisa montar. Procure no site do programa um pacote para o seu sistema."),
    PRONTO: ("Este programa não precisa ser instalado", "Ele já vem pronto. Extraia para uma pasta sua, abra essa pasta e siga o arquivo LEIAME ou README, se houver."),
    FECHADO: ("Não dá para olhar dentro deste arquivo", "Ele tem senha, está com defeito ou usa um formato que o seu sistema não abre. "
              "Extraia com o gerenciador de arquivos e traga o que estava dentro."),
    OUTRO: ("Não achei nada para instalar aqui", "Este arquivo não é um programa que o Faxina conhece."),
}
LIMITE = 8 * 10**9
COMPACTADOS = (".zip", ".tar", ".tgz", ".tbz2", ".txz", ".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst", ".7z", ".rar")

# Textos fixos: $1 é o arquivo, $2 a soma conferida. O pacote é copiado para uma pasta só do administrador e conferido
# lá, para ninguém trocá-lo depois que a pessoa viu.
GUARDAR = """trap '' PIPE; umask 022; d=$(mktemp -d -p /var/tmp) || exit 1; trap 'rm -rf "$d"' EXIT; chmod 755 "$d"
head -c 8000000000 -- "$1" > "$d/%s" || exit 1
echo "$2  $d/%s" | sha256sum -c --status || exit 3
"""


def _roteiro(nome, comando):
    return GUARDAR % (nome, nome) + comando + "\n"


INSTALAR = {
    DEB: _roteiro("pacote.deb", 'DEBIAN_FRONTEND=noninteractive /usr/bin/apt-get -o DPkg::Lock::Timeout=60 install -y --no-remove -- "$d/pacote.deb"'),
    RPM: _roteiro("pacote.rpm", '/usr/bin/dnf5 install -y -- "$d/pacote.rpm"'),
    PACMAN: _roteiro("pacote.pkg.tar.zst", '/usr/bin/pacman -U --noconfirm -- "$d/pacote.pkg.tar.zst"'),
}
# Só usado quando a pessoa viu na tela o que vai sair.
INSTALAR[SNAP] = _roteiro("pacote.snap", 'timeout 120 /usr/bin/snap wait system seed.loaded; /usr/bin/snap install --dangerous "$d/pacote.snap"')
INSTALAR_SOLTO = INSTALAR[SNAP].replace("--dangerous", "--dangerous --classic")
INSTALAR_FLATPAK = _roteiro("programa.flatpak", '/usr/bin/flatpak install -y --noninteractive --system --bundle "$d/programa.flatpak"')
INSTALAR_FLATPAKREF = _roteiro("programa.flatpakref", '/usr/bin/flatpak install -y --noninteractive --system --from "$d/programa.flatpakref"')
INSTALAR_TIRANDO = INSTALAR[DEB].replace(" --no-remove", "")


@dataclass
class Arquivo:
    caminho: str
    tipo: str
    nome: str
    pacote: str = ""
    versao: str = ""
    descricao: str = ""
    site: str = ""
    maquina: str = ""
    tamanho: int = 0
    ocupa: int = 0  # depois de instalado
    impede: str = ""  # por que não serve neste computador
    veio_de: str = ""  # o .zip de onde saiu
    soma: str = ""
    briga: list = field(default_factory=list)  # pacman: com o que ele não convive
    assinado: bool = False
    loja: str = ""  # quando o arquivo só aponta para uma loja conhecida
    solto: bool = False  # snap sem o isolamento de costume
    pasta: object = None  # pasta temporária, apagada quando ninguém mais usa


@dataclass
class Dentro:
    nome: str
    tipo: str
    tamanho: int
    serve: bool = False


@dataclass
class Plano:
    entram: list = field(default_factory=list)
    mudam: list = field(default_factory=list)  # já existem e vão para outra versão
    saem: list = field(default_factory=list)
    atual: str = ""  # versão que a pessoa já tem
    bloqueio: str = ""


# ----- o que é este arquivo -----

def _comeco(caminho, n=512):
    with open(caminho, "rb") as arq:
        return arq.read(n)


def identificar(caminho):
    """Olha o conteúdo. O nome só desempata o que por dentro é igual."""
    cabeca, nome = _comeco(caminho), os.path.basename(caminho).lower()
    if cabeca.startswith(b"!<arch>\n") and b"debian-binary" in cabeca[:80]:
        return DEB
    if cabeca.startswith(b"\xed\xab\xee\xdb"):
        return RPM
    if fontes.e_appimage(caminho):
        return APPIMAGE
    if cabeca.startswith(b"MZ") or (cabeca.startswith(b"\xd0\xcf\x11\xe0") and nome.endswith(".msi")):
        return WINDOWS
    if cabeca.startswith(b"flatpak") or re.match(rb"\s*\[Flatpak (Ref|Repo)\]", cabeca):
        return FLATPAK
    if cabeca.startswith(b"hsqs") and nome.endswith(".snap"):
        return SNAP
    if arch.partes_do_arquivo(caminho) or arch.FIM_DE_PACOTE.search(nome):
        return PACMAN if cabeca[:4] in (b"\x28\xb5\x2f\xfd", b"\xfd7zX") or cabeca[:2] in (b"\x1f\x8b", b"BZ") or cabeca[257:262] == b"ustar" else OUTRO
    if cabeca.startswith((b"PK\x03\x04", b"PK\x05\x06", b"\x1f\x8b", b"BZh", b"\xfd7zXZ", b"\x28\xb5\x2f\xfd", b"7z\xbc\xaf\x27\x1c", b"Rar!")) or cabeca[257:262] == b"ustar":
        return COMPACTADO
    if cabeca.startswith(b"#!") or nome.endswith((".run", ".sh", ".bash", ".install")):
        return ROTEIRO
    return OUTRO


def pelo_nome(nome):
    n = nome.lower()
    for tipo, finais in ((DEB, (".deb",)), (RPM, (".rpm",)), (APPIMAGE, (".appimage",)), (FLATPAK, (".flatpak", ".flatpakref")), (SNAP, (".snap",))):
        if n.endswith(finais):
            return tipo
    return PACMAN if arch.FIM_DE_PACOTE.search(n) else ""


def do_sistema():
    return PACMAN if fontes.base_arch() else DEB if fontes.base_debian() else RPM if fontes.base_fedora() else ""


def tem_appimage():
    return not fontes.base_nixos() or nix.abre_appimage()


def serve_aqui(tipo):
    return (tipo == APPIMAGE and tem_appimage()) or tipo == do_sistema() or (tipo in APOIO and tem_apoio(tipo))


def maquina_do_elf(caminho):
    cabeca = _comeco(caminho, 20)
    return {0x3E: "x86_64", 0xB7: "aarch64", 0x03: "i686", 0x28: "armv7"}.get(struct.unpack("<H", cabeca[18:20])[0], "outra") if len(cabeca) == 20 else "outra"


def mesma_maquina(maquina, esta=None):
    esta = esta or os.uname().machine
    iguais = {"x86_64": {"x86_64", "amd64"}, "aarch64": {"aarch64", "arm64"}}.get(esta, {esta})
    return maquina in iguais | {"all", "any", "noarch", ""}


def procure_por():
    """Que arquivo a pessoa deve baixar para este sistema."""
    final = FINAIS.get(do_sistema(), "")
    nomes = [x for x in (final, "AppImage" if tem_appimage() else "", "Flatpak" if tem_apoio(FLATPAK) else "") if x]
    if not nomes:
        return "um jeito de instalar no NixOS"
    return ", ".join(nomes[:-1]) + (" ou " if len(nomes) > 1 else "") + nomes[-1]


def somar(caminho):
    with open(caminho, "rb") as arq:
        return hashlib.file_digest(arq, "sha256").hexdigest()


# ----- ler cada tipo -----

def _nome_bonito(caminho):
    nome = re.sub(r"\.(appimage|flatpak|flatpakref|snap)$", "", os.path.basename(caminho), flags=re.I)
    return re.sub(r"[-_.](x86_64|amd64|aarch64|arm64|linux)\b", "", nome, flags=re.I) or os.path.basename(caminho)


# O caminho inteiro porque o Mint pode ter outro dpkg-deb na frente, que se perde com espaços no nome.
def _ler_deb(a):
    r = rodar(["/usr/bin/dpkg-deb", "-f", a.caminho, "Package", "Version", "Architecture", "Installed-Size", "Homepage", "Description"])
    if r.returncode != 0:
        raise Falha("O arquivo está incompleto ou com defeito. Baixe de novo.")
    c = dict(x.split(": ", 1) for x in r.stdout.splitlines() if ": " in x and not x.startswith(" "))
    a.pacote, a.versao, a.maquina, a.site, a.descricao = (c.get(k, "") for k in ("Package", "Version", "Architecture", "Homepage", "Description"))
    a.ocupa = int(c["Installed-Size"]) * 1024 if c.get("Installed-Size", "").isdigit() else 0
    if not re.fullmatch(r"[a-z0-9][a-z0-9.+-]+", a.pacote):
        raise Falha("Este arquivo não diz que programa ele é. Baixe de novo do site oficial.")


def _ler_rpm(a):
    r = rodar(["rpm", "-qp", "--qf", "%{NAME}\t%{EVR}\t%{ARCH}\t%{SIZE}\t%{URL}\t%{SUMMARY}\n", "--", a.caminho])
    c = r.stdout.strip("\n").split("\t")
    if r.returncode != 0 or len(c) != 6 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", c[0]):
        raise Falha("O arquivo está incompleto ou com defeito. Baixe de novo.")
    a.pacote, a.versao, a.maquina, ocupa, a.site, a.descricao = ["" if x == "(none)" else x for x in c]
    a.ocupa = int(ocupa) if ocupa.isdigit() else 0
    # Sem a chave de quem assinou, o rpm diz NOKEY: aí não dá para confirmar nada.
    r = rodar(["rpm", "-K", "--", a.caminho])
    a.assinado = r.returncode == 0 and "signatures OK" in r.stdout


def _ler_pacman(a):
    r = rodar(["pacman", "-Qip", "--", a.caminho])
    c = dict((x.strip() for x in linha.split(" : ", 1)) for linha in r.stdout.splitlines() if " : " in linha)
    if r.returncode != 0 or not arch.NOME.fullmatch(c.get("Name", "")):
        raise Falha("O arquivo está incompleto ou com defeito. Baixe de novo.")
    a.pacote, a.versao, a.maquina, a.site, a.descricao = (c.get(k, "") for k in ("Name", "Version", "Architecture", "URL", "Description"))
    a.ocupa = fontes.tamanho_em_bytes(c.get("Installed Size", ""))
    a.briga = [x for x in c.get("Conflicts With", "").split() if arch.NOME.match(x)]


def _ler_flatpakref(a):
    ini = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        ini.read_string(_comeco(a.caminho, 100_000).decode("utf-8", "replace"))
        ref = ini["Flatpak Ref"]
    except (configparser.Error, KeyError) as e:
        raise Falha("Este arquivo só ensina o Flatpak onde procurar programas. Ele não instala nenhum.") from e
    if not re.fullmatch(r"[A-Za-z_][\w-]*(\.[\w-]+)+", ref.get("Name", "")):
        raise Falha("Este arquivo não diz que programa ele é.")
    titulo = re.sub(r"\s+from\s+\S+$", "", ref.get("Title", ""), flags=re.I)
    if titulo in ("", ref["Name"]):
        titulo = ref["Name"].rsplit(".", 1)[-1]  # com.github.fulano.Foliate vira Foliate
    if re.match(r"https://(dl\.)?flathub\.org/", ref.get("Url", "")):
        a.loja = "Flathub"
    a.pacote, a.nome, a.descricao, a.site = ref["Name"], titulo, ref.get("Comment", ""), ref.get("Homepage", "")


def _ler_flatpak(a):
    """O começo do arquivo diz quem ele é e o que pede. Se um dia o formato mudar, fica o nome do arquivo mesmo."""
    comeco = _comeco(a.caminho, 65536)
    if not (m := re.search(rb"\0app/([A-Za-z_][\w-]*(?:\.[\w-]+){2,})/(\w+)/[\w.-]+\0", comeco)):
        return
    a.pacote, a.maquina = m[1].decode(), m[2].decode()
    a.nome = orfas.nome_bonito(a.pacote)
    pede = re.search(rb"\[Application\]\n[^\0]*", comeco)
    pede = pede[0].decode("utf-8", "replace") if pede else ""
    pastas = re.search(r"^filesystems=(.*)$", pede, re.M)
    # "host" e "home" abrem os arquivos da pessoa. Quem fala com o org.freedesktop.Flatpak roda comandos fora do isolamento.
    a.solto = bool({"host", "home"} & {p.split(":")[0] for p in (pastas[1] if pastas else "").split(";") if p.split(":")[-1] != "ro"}
                   or re.search(r"^org\.freedesktop\.Flatpak=(talk|own)$", pede, re.M))


def _ler_snap(a):
    r = rodar(["snap", "info", "--verbose", "--", a.caminho])
    c = dict((x.strip() for x in linha.split(":", 1)) for linha in r.stdout.splitlines() if re.match(r"(name|summary|version|  confinement):", linha))
    if r.returncode != 0 or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", c.get("name", "")):
        raise Falha("O arquivo está incompleto ou com defeito. Baixe de novo.")
    a.pacote = a.nome = c["name"]
    a.versao, a.descricao = (c.get("version", "").split() or [""])[0], c.get("summary", "").strip("'\"")
    a.solto = c.get("confinement") != "strict"


def atalho_de_dentro(a):
    """O .desktop que vem no pacote, para mostrar o nome que a pessoa vai ver no menu."""
    if a.tipo == DEB:
        with tempfile.TemporaryFile() as saida:
            subprocess.run(["/usr/bin/dpkg-deb", "--fsys-tarfile", a.caminho], stdout=saida, stderr=subprocess.DEVNULL, check=False, timeout=300)
            saida.seek(0)
            with tarfile.open(fileobj=saida) as tar:
                for m in tar:
                    if m.isfile() and m.size < 200_000 and fnmatch.fnmatch(m.name.removeprefix("./"), "usr/share/applications/*.desktop"):
                        yield tar.extractfile(m).read()
    elif a.tipo == PACMAN and shutil.which("bsdtar"):
        r = rodar(["bsdtar", "-tf", a.caminho], tempo=300)
        for nome in r.stdout.splitlines():
            if re.fullmatch(r"usr/share/applications/[\w.+ -]+\.desktop", nome):
                yield rodar(["bsdtar", "-xOf", a.caminho, nome], tempo=300).stdout.encode()


def _nome_no_menu(a):
    try:
        for conteudo in atalho_de_dentro(a):
            with tempfile.NamedTemporaryFile(suffix=".desktop") as t:
                t.write(conteudo)
                t.flush()
                d = fontes.ler_desktop(t.name)
            if fontes.aparece_no_menu(d):
                return d["Name"]
    except Exception:  # noqa: BLE001 - é só para ficar mais bonito
        pass
    return ""


def olhar(caminho, veio_de="", pasta=None):
    """Tudo o que dá para dizer do arquivo sem instalar nem rodar nada dele."""
    caminho = os.path.realpath(caminho)
    try:
        s = os.stat(caminho)
        if not stat.S_ISREG(s.st_mode):
            raise Falha("Escolha um arquivo, e não uma pasta.")
        tipo = identificar(caminho)
    except OSError as e:
        raise Falha("Não deu para abrir o arquivo. Veja se ele continua no lugar.") from e
    a = Arquivo(caminho, tipo, _nome_bonito(caminho), tamanho=s.st_size, veio_de=veio_de, pasta=pasta)
    if tipo not in INSTALAVEIS:
        return a
    if tipo in APOIO and not tem_apoio(tipo):
        if tipo == FLATPAK and _comeco(caminho, 7) != b"flatpak":
            _ler_flatpakref(a)  # o nome já ajuda a pessoa a saber o que é
        a.impede = sem_apoio(tipo) or f"Este programa é um {APOIO[tipo][0]}, e o seu computador ainda não tem o {APOIO[tipo][0]} instalado."
        return a
    if tipo == APPIMAGE and not tem_appimage():
        a.impede = "No NixOS, um AppImage só abre depois de ligar programs.appimage na configuração do sistema, com enable e binfmt. Veja antes se o programa está no nixpkgs."
        return a
    if not serve_aqui(tipo):
        a.impede = f"Ele foi feito para {DE_QUEM[tipo]}. No seu computador, instalar à força poderia quebrar o sistema."
        return a
    if s.st_size > LIMITE:
        raise Falha("Este arquivo é grande demais para o Faxina instalar.")
    if tipo == FLATPAK:
        if _comeco(caminho, 7) != b"flatpak":
            _ler_flatpakref(a)
        else:
            _ler_flatpak(a)
    elif tipo == SNAP:
        _ler_snap(a)
    elif tipo == APPIMAGE:
        a.maquina, a.ocupa = maquina_do_elf(caminho), s.st_size
    else:
        {DEB: _ler_deb, RPM: _ler_rpm, PACMAN: _ler_pacman}[tipo](a)
        a.nome = _nome_no_menu(a) or a.pacote
    if not mesma_maquina(a.maquina):
        a.impede = f"Ele foi feito para outro tipo de processador ({a.maquina}). O seu é {os.uname().machine}."
        return a
    a.soma = somar(caminho)
    return a


# ----- dentro do .zip -----

def _precisa_de_ajuda(caminho):
    return _comeco(caminho, 6).startswith((b"7z\xbc\xaf\x27\x1c", b"Rar!", b"\x28\xb5\x2f\xfd"))


def listar_dentro(caminho):
    """[(nome, tamanho)] dos arquivos de dentro."""
    try:
        if zipfile.is_zipfile(caminho):
            with zipfile.ZipFile(caminho) as z:
                return [(i.filename, i.file_size) for i in z.infolist() if not i.is_dir()]
        if _precisa_de_ajuda(caminho):
            r = rodar(["bsdtar", "-tvf", caminho], tempo=300)
            if r.returncode != 0:
                raise Falha(FECHADO)
            linhas = [x.split(None, 8) for x in r.stdout.splitlines()]
            return [(c[8], int(c[4])) for c in linhas if len(c) == 9 and c[0].startswith("-") and c[4].isdigit()]
        with tarfile.open(caminho) as tar:
            return [(m.name, m.size) for m in tar if m.isfile()]
    except (OSError, tarfile.TarError, zipfile.BadZipFile, EOFError, NotImplementedError) as e:
        raise Falha(FECHADO) from e


def olhar_dentro(caminho):
    """(o que dá para instalar, tipo que explica quando não há nada)."""
    try:
        nomes = listar_dentro(caminho)
    except Falha:
        return [], FECHADO
    achados = [Dentro(n, pelo_nome(n), t, serve_aqui(pelo_nome(n))) for n, t in nomes if pelo_nome(n) and not os.path.basename(n).startswith("._")]
    # O do sistema primeiro, depois os que servem em qualquer um.
    achados.sort(key=lambda d: (not d.serve, d.tipo != do_sistema(), d.tipo != FLATPAK, d.nome.lower()))
    if achados:
        return achados, ""
    curtos = {os.path.basename(n).lower() for n, _ in nomes}
    if curtos & {"configure", "cmakelists.txt", "meson.build", "makefile", "setup.py", "pyproject.toml", "cargo.toml", "go.mod", "pkgbuild", "package.json"}:
        return [], CODIGO
    if any(n.endswith((".exe", ".msi")) for n in curtos):
        return [], WINDOWS
    if any(n.endswith((".so", ".sh", ".desktop")) for n in curtos) or any("/bin/" in "/" + n.lower() for n, _ in nomes):
        return [], PRONTO
    return [], OUTRO


def tirar_de_dentro(caminho, item):
    """Extrai só o escolhido, para uma pasta particular e com um nome nosso: o de dentro do .zip pode mentir o caminho."""
    if item.tamanho > LIMITE:
        raise Falha("Este arquivo é grande demais para o Faxina instalar.")
    base = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "faxina")
    os.makedirs(base, mode=0o700, exist_ok=True)
    if shutil.disk_usage(base).free < item.tamanho * 1.2 + 200 * 10**6:
        raise Falha("Falta espaço no disco para abrir este arquivo.")
    pasta = tempfile.TemporaryDirectory(prefix="instalar-", dir=base)
    nome = re.sub(r"[^\w.+@:-]", "_", os.path.basename(item.nome)).lstrip(".-") or "pacote"
    destino = os.path.join(pasta.name, nome)

    def copiar(origem):
        lido = 0
        with open(destino, "wb") as arq:
            while pedaco := origem.read(2**20):
                lido += len(pedaco)
                if lido > item.tamanho:  # o tamanho anunciado era mentira
                    raise Falha("Este arquivo está com defeito.")
                arq.write(pedaco)
        if lido != item.tamanho:
            raise Falha("Este arquivo está incompleto. Baixe de novo.")
    try:
        if zipfile.is_zipfile(caminho):
            with zipfile.ZipFile(caminho) as z, z.open(item.nome) as origem:
                copiar(origem)
        elif _precisa_de_ajuda(caminho):
            seguro = re.sub(r"([\\*?\[\]])", r"\\\1", item.nome)
            with subprocess.Popen(["bsdtar", "-xOf", caminho, "--", seguro], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
                copiar(p.stdout)
        else:
            with tarfile.open(caminho) as tar:
                copiar(tar.extractfile(tar.getmember(item.nome)))
    except (OSError, KeyError, RuntimeError, AttributeError, tarfile.TarError, zipfile.BadZipFile, EOFError) as e:
        raise Falha("Não deu para abrir. O arquivo tem senha ou está com defeito.") from e
    return olhar(destino, veio_de=caminho, pasta=pasta)


# ----- simular -----

def versao_instalada(a):
    if a.tipo == DEB:
        r = rodar(["dpkg-query", "-W", "-f=${db:Status-Status} ${Version}\n", a.pacote])
        return next((x.split()[1] for x in r.stdout.splitlines() if x.startswith("installed ")), "")
    if a.tipo == RPM:
        r = rodar(["rpm", "-q", "--qf", "%{EVR}\n", "--", a.pacote])
        return r.stdout.splitlines()[0].strip() if r.returncode == 0 and r.stdout.strip() else ""
    if a.tipo == PACMAN:
        p = arch.instalados().get(a.pacote)
        return p.versao if p else ""
    if a.tipo == SNAP:
        linhas = rodar(["snap", "list", a.pacote]).stdout.splitlines()
        return linhas[1].split()[1] if len(linhas) > 1 and len(linhas[1].split()) > 2 else ""
    return ""


def comparar(a, atual):
    """-1, 0 ou 1: a do arquivo é mais velha, igual ou mais nova que a instalada."""
    if a.versao == atual:
        return 0
    if a.tipo == DEB:
        return 1 if rodar(["dpkg", "--compare-versions", a.versao, "gt", atual]).returncode == 0 else -1
    if a.tipo == PACMAN:
        return {"1": 1, "0": 0}.get(rodar(["vercmp", a.versao, atual]).stdout.strip(), -1)
    return espaco.comparar_evr(a.versao, atual)


def interpretar_apt(saida):
    """(entram, mudam, saem) do `apt-get -s install`."""
    entram, mudam = [], []
    for m in re.finditer(r"^Inst (\S+) (\[[^\]]*\] )?\(", saida, re.M):
        (mudam if m[2] else entram).append(m[1].split(":")[0])
    return entram, mudam, [x.split(":")[0] for x in fontes.interpretar_simulacao(saida)]


def interpretar_dnf(saida):
    entram, mudam, saem, atual = [], [], [], None
    secoes = {"Installing": entram, "Upgrading": mudam, "Reinstalling": mudam, "Downgrading": mudam, "Removing": saem}
    for linha in saida.splitlines():
        if linha and not linha.startswith(" "):
            atual = secoes.get(linha.split(" ")[0].rstrip(":")) if linha.endswith(":") else None
        elif atual is not None and linha.strip():
            nome = linha.split()[0]
            if nome == "replacing":  # a versão antiga do mesmo pacote, ou um que sai de vez
                nome = linha.split()[1]
                if nome not in mudam and nome not in entram:
                    saem.append(nome)
            else:
                atual.append(nome)
    return entram, mudam, list(dict.fromkeys(saem))


def simular(a):
    """Pergunta ao gerenciador do sistema o que aconteceria. Não altera nada nem pede senha."""
    if a.impede:
        return Plano(bloqueio=a.impede)
    if a.tipo == APPIMAGE:
        destino = lugar_do_appimage(a)
        if os.path.realpath(destino) == a.caminho:  # já está no lugar: só falta o menu
            return Plano(entram=[a.nome])
        if os.path.exists(destino) and somar(destino) == a.soma:
            return Plano(atual=a.versao or "a mesma", bloqueio="Você já tem este AppImage guardado, igualzinho.")
        return Plano(mudam=[a.nome] if os.path.exists(destino) else [], entram=[] if os.path.exists(destino) else [a.nome])
    if a.tipo == FLATPAK:
        if a.pacote and rodar(["flatpak", "info", "--", a.pacote]).returncode == 0:
            if not a.loja and _comeco(a.caminho, 7) == b"flatpak":
                return Plano(mudam=[a.nome])  # fora de uma loja, baixar o arquivo novo é o jeito de atualizar
            return Plano(bloqueio="Este programa já está instalado. Para atualizar, use a tela Atualizações.")
        return Plano(entram=[a.pacote or a.nome])
    atual = versao_instalada(a)
    if a.tipo == SNAP:  # as versões de Snap são texto livre: só dá para saber se é a mesma
        if atual == a.versao:
            return Plano(atual=atual, bloqueio="Você já tem este programa, nesta mesma versão.")
        return Plano(mudam=[a.pacote], atual=atual) if atual else Plano(entram=[a.pacote])
    if atual:
        ordem = comparar(a, atual)
        if ordem == 0:
            return Plano(atual=atual, bloqueio="Você já tem este programa, nesta mesma versão.")
        if ordem < 0:
            return Plano(atual=atual, bloqueio=f"Você já tem uma versão mais nova, a {atual}. Instalar esta seria andar para trás.")
    with tempfile.TemporaryDirectory(prefix="faxina-") as pasta:  # o nome original pode ter espaços e sinais que confundem o apt
        elo = os.path.join(pasta, "pacote" + {DEB: ".deb", RPM: ".rpm", PACMAN: ".pkg.tar.zst"}[a.tipo])
        os.symlink(a.caminho, elo)
        if a.tipo == DEB:
            r = rodar(["apt-get", "-s", "install", "--", elo], tempo=120)
            entram, mudam, saem = interpretar_apt(r.stdout)
            certo = r.returncode == 0
        elif a.tipo == RPM:
            r = rodar(["dnf5", "install", "--assumeno", "--", elo], tempo=180)
            texto = r.stdout + "\n" + r.stderr
            entram, mudam, saem = interpretar_dnf(texto)
            certo = r.returncode == 0 or "Operation aborted by the user" in texto
        else:
            r = rodar(["pacman", "-U", "--print", "--print-format", "%n", "--", elo], tempo=120)
            tem, certo = arch.instalados(), r.returncode == 0
            nomes = arch.nomes(r.stdout)
            entram, mudam, saem = [n for n in nomes if n not in tem], [n for n in nomes if n in tem], []
    plano = Plano(entram, mudam, saem, atual)
    if not certo or a.pacote not in entram + mudam:
        plano.bloqueio = motivo_da_falha(r.stdout + "\n" + r.stderr, r)
    elif a.briga and not atual and (brigam := set(a.briga) - set(rodar(["pacman", "-T", "--", *a.briga]).stdout.split())):
        # O pacman só descobre a briga na hora de instalar. O -T devolve o que NÃO está no sistema.
        plano.bloqueio = f"Ele não convive com um programa que você já tem ({', '.join(sorted(brigam)[:4])}). Para instalar, remova o outro antes, em Aplicativos."
    elif ruins := [p for p in saem if fontes.protegido(p)]:
        plano.bloqueio = f"Instalar este arquivo tiraria partes essenciais do sistema: {', '.join(ruins[:4])}."
    return plano


def motivo_da_falha(texto, r):
    if re.search(r"unmet dependencies|not installable|nothing provides|could not satisfy dependencies|unable to satisfy|target not found", texto, re.I):
        return "Ele precisa de peças que o seu sistema não tem. O arquivo deve ser para uma versão mais nova ou mais antiga do sistema."
    if re.search(r"conflict", texto, re.I):
        return "Ele briga com um programa que você já tem. Para instalar, seria preciso remover o outro antes."
    return "O sistema não aceitou este arquivo. " + resumo_erro(r)


# ----- instalar -----

def instalar(a, plano):
    """Instala o que a pessoa viu. Se algo mudou desde então, para. Devolve o App, ou None se ele não tem ícone no menu."""
    if a.tipo not in INSTALAVEIS or a.impede or plano.bloqueio:
        raise Falha(plano.bloqueio or a.impede or "Este arquivo não pode ser instalado.")
    if not os.path.isfile(a.caminho) or somar(a.caminho) != a.soma:
        raise Falha("O arquivo mudou depois que você conferiu, então não foi instalado. Escolha de novo.")
    agora = simular(a)
    if agora.bloqueio:
        raise Falha(agora.bloqueio)
    if set(agora.saem) - set(plano.saem) or set(agora.entram) - set(plano.entram) - set(plano.mudam):
        raise Falha("O que seria instalado mudou desde que você conferiu. Escolha o arquivo de novo para ver a lista certa.")
    if a.tipo == APPIMAGE:
        return guardar_appimage(a)
    if a.tipo == FLATPAK:
        return instalar_flatpak(a)
    roteiro = INSTALAR_SOLTO if a.tipo == SNAP and a.solto else INSTALAR_TIRANDO if a.tipo == DEB and agora.saem else INSTALAR[a.tipo]
    r = rodar(["pkexec", "/bin/sh", "-c", roteiro, "faxina", a.caminho, a.soma], tempo=None)
    if r.returncode == 126:
        raise Cancelado()
    if r.returncode == 3:
        raise Falha("O arquivo mudou no meio do caminho, então não foi instalado.")
    if r.returncode != 0:
        raise Falha(resumo_erro(r))
    if versao_instalada(a) != a.versao:
        raise Falha("A instalação terminou, mas o programa não apareceu no sistema.")
    if a.tipo == SNAP:
        return next((x for x in fontes.listar_snap() if x.id == a.pacote), None)
    return next((x for x in fontes.listar_sistema() if x.id.split(":")[0] == a.pacote), None)


# Peças que alguns programas pedem: (nome, programa, {sistema: comando}). Textos fixos.
# No Arch não há -y: baixar a lista sem atualizar o resto quebraria o sistema.
_APT = ("trap '' PIPE; export DEBIAN_FRONTEND=noninteractive; /usr/bin/apt-get -o DPkg::Lock::Timeout=60 update || true; "
        "/usr/bin/apt-get -o DPkg::Lock::Timeout=60 install -y --no-remove ")
# O serviço do Snap precisa estar de pé antes do primeiro programa. Sem ele, o próximo passo explica.
_LIGAR_SNAP = " || exit 1; /usr/bin/systemctl enable --now snapd.socket; [ -e /snap ] || ln -s /var/lib/snapd/snap /snap; timeout 120 /usr/bin/snap wait system seed.loaded; exit 0"
APOIO = {
    FLATPAK: ("Flatpak", "flatpak", {DEB: _APT + "flatpak", RPM: "trap '' PIPE; /usr/bin/dnf5 install -y flatpak",
                                     PACMAN: "trap '' PIPE; /usr/bin/pacman -S --needed --noconfirm flatpak"}),
    SNAP: ("Snap", "snapd", {DEB: _APT + "snapd" + _LIGAR_SNAP.replace(" [ -e /snap ] || ln -s /var/lib/snapd/snap /snap;", ""),
                             RPM: "trap '' PIPE; /usr/bin/dnf5 install -y snapd" + _LIGAR_SNAP}),
}
BLOQUEIO_DO_MINT = "/etc/apt/preferences.d/nosnap.pref"


def tem_apoio(tipo):
    return bool(shutil.which({FLATPAK: "flatpak", SNAP: "snap"}[tipo]))


def sem_apoio(tipo):
    """Por que o Faxina não oferece instalar a peça neste sistema, ou vazio se oferece."""
    if fontes.base_nixos():
        return ("No NixOS, o Flatpak se liga na configuração do sistema, com services.flatpak.enable = true." if tipo == FLATPAK
                else "Este programa é um Snap, e o NixOS não tem o Snap. Procure o programa no nixpkgs ou como Flatpak.")
    if tipo == SNAP and do_sistema() == PACMAN:
        return "Este programa é um Snap, e o Arch não traz o Snap nos repositórios oficiais. Procure o programa como AppImage, Flatpak ou na AUR."
    if tipo == SNAP and os.path.exists(BLOQUEIO_DO_MINT):
        return "Este programa é um Snap, e o Linux Mint bloqueia o Snap de propósito. O Faxina respeita essa escolha do sistema. Procure o programa como Flatpak, que já vem pronto no Mint."
    return ""


def falta_apoio(a):
    """Dá para resolver instalando uma peça do próprio sistema?"""
    return a.tipo in APOIO and not tem_apoio(a.tipo) and do_sistema() in APOIO[a.tipo][2] and not sem_apoio(a.tipo)


def o_que_vem_com_o_apoio(tipo):
    """(entram, saem) no sistema. Não altera nada."""
    pacote = APOIO[tipo][1]
    if do_sistema() == DEB:
        entram, _, saem = interpretar_apt(rodar(["apt-get", "-s", "install", pacote], tempo=120).stdout)
    elif do_sistema() == RPM:
        r = rodar(["dnf5", "install", "--assumeno", pacote], tempo=180)
        entram, _, saem = interpretar_dnf(r.stdout + "\n" + r.stderr)
    else:
        entram, saem = arch.nomes(rodar(["pacman", "-S", "--print", "--print-format", "%n", pacote], tempo=120).stdout), []
    return entram, saem


def por_apoio(tipo):
    nome = APOIO[tipo][0]
    if sem_apoio(tipo):
        raise Falha(sem_apoio(tipo))
    r = rodar(["pkexec", "/bin/sh", "-c", APOIO[tipo][2][do_sistema()]], tempo=None)
    if r.returncode == 126:
        raise Cancelado()
    if r.returncode != 0:
        if do_sistema() == PACMAN and re.search(r"404|failed retrieving file", r.stdout + r.stderr):
            raise Falha("A lista de programas do sistema está velha. Atualize tudo na tela Atualizações e tente de novo.")
        raise Falha(resumo_erro(r))
    if not tem_apoio(tipo):
        raise Falha(f"A instalação terminou, mas o {nome} não apareceu no sistema.")


def menu_ve(tipo):
    """O menu só passa a olhar a pasta dos Flatpaks e dos Snaps quando a pessoa entra na conta de novo."""
    pasta = {FLATPAK: "flatpak/exports/share", SNAP: "snapd/desktop"}[tipo]
    return any(pasta in p for p in os.environ.get("XDG_DATA_DIRS", "").split(":"))


def instalar_flatpak(a):
    antes = {x.id for x in fontes.listar_flatpak()}
    solto = _comeco(a.caminho, 7) == b"flatpak"
    r = None if solto else rodar(["flatpak", "install", "-y", "--noninteractive", "--from", a.caminho], tempo=None)
    # Sem ninguém no terminal, o Flatpak nunca pede a senha: ele só recusa. Então quem pede é o Faxina.
    if solto or (r.returncode != 0 and "not allowed for user" in r.stderr):
        r = rodar(["pkexec", "/bin/sh", "-c", nix.aqui(INSTALAR_FLATPAK if solto else INSTALAR_FLATPAKREF), "faxina", a.caminho, a.soma], tempo=None)
        if r.returncode == 126:
            raise Cancelado()
        if r.returncode == 3:
            raise Falha("O arquivo mudou no meio do caminho, então não foi instalado.")
    if r.returncode != 0:
        if "already installed" in r.stderr:
            raise Falha("Você já tem este programa, e esta não é uma versão nova dele. Nada mudou.")
        raise Falha(resumo_erro(r))
    achados = [x for x in fontes.listar_flatpak() if x.id == a.pacote or x.id not in antes]
    if not achados:
        raise Falha("A instalação terminou, mas o programa não apareceu.")
    return achados[0]


# ----- AppImage: guardar no lugar certo e pôr no menu -----

def lugar_do_appimage(a):
    # Sinais como $ e % confundem o menu de vários sistemas.
    nome = re.sub(r"[^\w .+()-]", "_", os.path.basename(a.caminho)).lstrip(".- ") or "programa"
    return os.path.join(os.path.expanduser("~/AppImages"), nome if nome.lower().endswith(".appimage") else nome + ".AppImage")


def _de_dentro_do_appimage(programa, pasta):
    """O atalho e o ícone que vêm nele. Quem extrai é o próprio AppImage, por isso só depois do sim da pessoa."""
    def tirar(*moldes):
        for m in moldes:
            rodar([programa, "--appimage-extract", m], tempo=60, pasta=pasta)
    raiz = os.path.join(pasta, "squashfs-root")
    tirar("*.desktop")
    atalhos = sorted(glob.glob(glob.escape(raiz) + "/*.desktop") + glob.glob(glob.escape(raiz) + "/usr/share/applications/*.desktop"), key=len)
    d = next((x for x in map(fontes.ler_desktop, atalhos) if x.get("Name")), {})
    icone = os.path.basename(d.get("Icon", ""))
    if not re.fullmatch(r"[\w.+@ -]+", icone):
        return d, ""
    tirar(f"{icone}.svg", f"{icone}.png", ".DirIcon", f"usr/share/icons/hicolor/*/apps/{icone}.*", f"usr/share/pixmaps/{icone}.*")
    achados = [c for c in glob.glob(glob.escape(raiz) + "/**/*", recursive=True) + [raiz + "/.DirIcon"]
               if os.path.isfile(c) and os.path.realpath(c).startswith(os.path.realpath(raiz) + os.sep)
               and (c.endswith((f"/{icone}.svg", f"/{icone}.png")) or c.endswith(".DirIcon")) and 0 < os.path.getsize(c) < 5 * 10**6]
    achados.sort(key=lambda c: (not c.endswith(".svg"), -os.path.getsize(c)))
    return d, achados[0] if achados else ""


def pasta_dos_icones():
    return appimage.da_conta("faxina", "icones")


def guardar_appimage(a):
    destino = lugar_do_appimage(a)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    if shutil.disk_usage(os.path.dirname(destino)).free < a.tamanho * 1.1 + 100 * 10**6:
        raise Falha("Falta espaço no disco.")
    novo, no_lugar = destino + ".novo", os.path.realpath(destino) == a.caminho
    try:
        shutil.copyfile(a.caminho, novo)
        if somar(novo) != a.soma:
            raise Falha("O arquivo mudou no meio do caminho, então não foi guardado.")
        os.chmod(novo, 0o755)
        os.replace(novo, destino)
    except OSError as e:
        raise Falha(f"Não deu para guardar em {os.path.dirname(destino)}.") from e
    finally:
        if os.path.exists(novo):
            os.unlink(novo)
    with tempfile.TemporaryDirectory(prefix="faxina-") as pasta:
        d, icone = _de_dentro_do_appimage(destino, pasta)
        apelido = "faxina-" + re.sub(r"[^A-Za-z0-9]+", "-", os.path.basename(destino).removesuffix(".AppImage")).strip("-").lower()
        guardado = ""
        if icone:
            final = ".svg" if _comeco(icone, 1) == b"<" else ".png"
            guardado = os.path.join(pasta_dos_icones(), apelido + final)
            os.makedirs(pasta_dos_icones(), exist_ok=True)
            shutil.copyfile(icone, guardado)
    limpo = {k: re.sub(r"[\r\n]", " ", v) for k, v in d.items()}
    linhas = ["[Desktop Entry]", "Type=Application", f"Name={limpo.get('Name') or a.nome}", appimage.linha_exec(destino) + (" %U" if "%" in d.get("Exec", "") else ""),
              f"Icon={guardado or 'application-x-executable'}", *(f"{k}={limpo[k]}" for k in ("Comment", "Categories", "StartupWMClass", "MimeType", "Terminal") if limpo.get(k))]
    atalho = appimage.da_conta("applications", apelido + ".desktop")
    os.makedirs(os.path.dirname(atalho), exist_ok=True)
    with open(atalho + ".novo", "w", encoding="utf-8") as arq:
        arq.write("\n".join(linhas) + "\n")
    os.replace(atalho + ".novo", atalho)
    # Mudou de pasta: deixar dois iguais confundiria. O que veio de um .zip continua dentro dele.
    if not no_lugar and not a.veio_de and somar(a.caminho) == somar(destino):
        try:
            os.unlink(a.caminho)
        except OSError:
            pass
    return next((x for x in fontes.listar_appimage() if x.id == os.path.realpath(destino)), None)


# ----- o que já está em Downloads -----

VER, POR_QUE, JA_TEM = "ver", "por que", "ja tem"


def em_downloads(maximo=8):
    """[(caminho, frase, estado)], do mais novo para o mais velho. Rápido: não lê pacotes inteiros."""
    pasta = espaco.pastas_do_usuario()["DOWNLOAD"]
    if os.path.realpath(pasta) == os.path.realpath(espaco.casa()):
        return []
    try:
        entradas = [e for e in os.scandir(pasta) if e.is_file(follow_symlinks=False) and not e.name.startswith(".")]
    except OSError:
        return []
    achados = []
    for e in sorted(entradas, key=lambda e: -e.stat().st_mtime):
        if len(achados) >= maximo:
            break
        try:
            if e.name.lower().endswith(".zip") and e.stat().st_size < 4 * 10**9:
                dentro, _ = olhar_dentro(e.path)
                if dentro:
                    servem = sum(d.serve for d in dentro)
                    frase = "Tem um instalador dentro" if servem == 1 else f"Tem {servem} instaladores dentro" if servem else "O instalador de dentro é de outro sistema"
                    achados.append((e.path, frase, VER if servem else POR_QUE))
                continue
            tipo = identificar(e.path) if pelo_nome(e.name) else ""
        except (OSError, ValueError):
            continue
        if tipo not in INSTALAVEIS:
            continue
        if tipo in DE_QUEM and not serve_aqui(tipo):
            achados.append((e.path, f"Feito para {DE_QUEM[tipo]}. Não serve neste computador", POR_QUE))
        elif tipo in DE_QUEM and espaco.pacote_instalado(e.path):
            achados.append((e.path, "Você já instalou este", JA_TEM))
        else:
            achados.append((e.path, O_QUE_E[tipo], VER))
    return achados
