# SPDX-License-Identifier: MIT
"""Procura, baixa, confere e instala a versão nova do próprio Faxina. Não depende do GTK."""

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass

from . import VERSAO, appimage, arch, config, fontes, nix
from .fontes import Cancelado, Falha, resumo_erro, rodar

API = "https://api.github.com/repos/bezkyn/Faxina/releases/latest"
PAGINA = "https://github.com/bezkyn/Faxina/releases/latest"
ORIGEM = "https://github.com/bezkyn/Faxina/releases/download/"
DEB, RPM, PACMAN, APPIMAGE, NIX, PASTA = "deb", "rpm", "pacman", "appimage", "nix", "pasta"
ARQUIVOS = {DEB: "faxina.deb", RPM: "faxina.rpm", PACMAN: "faxina.pkg.tar.zst", APPIMAGE: "Faxina.AppImage"}
LIMITE = 300 * 10**6
RAIZ = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
# O pacote é copiado para uma pasta só do administrador e conferido lá, para ninguém trocá-lo depois da conferência.
INSTALAR = """trap '' PIPE; umask 022; d=$(mktemp -d) || exit 1; trap 'rm -rf "$d"' EXIT; chmod 755 "$d"
head -c 300000000 -- "$1" > "$d/faxina.deb" || exit 1
echo "$2  $d/faxina.deb" | sha256sum -c --status || exit 3
[ "$(dpkg-deb -f "$d/faxina.deb" Package)" = faxina ] || exit 3
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-remove -o DPkg::Lock::Timeout=60 "$d/faxina.deb"
"""
INSTALAR_RPM = """trap '' PIPE; umask 022; d=$(mktemp -d) || exit 1; trap 'rm -rf "$d"' EXIT; chmod 755 "$d"
head -c 300000000 -- "$1" > "$d/faxina.rpm" || exit 1
echo "$2  $d/faxina.rpm" | sha256sum -c --status || exit 3
[ "$(rpm -qp --qf '%{NAME}' "$d/faxina.rpm")" = faxina ] || exit 3
/usr/bin/dnf5 install -y -- "$d/faxina.rpm"
"""
INSTALAR_PACMAN = """trap '' PIPE; umask 022; d=$(mktemp -d) || exit 1; trap 'rm -rf "$d"' EXIT; chmod 755 "$d"
head -c 300000000 -- "$1" > "$d/faxina.pkg.tar.zst" || exit 1
echo "$2  $d/faxina.pkg.tar.zst" | sha256sum -c --status || exit 3
[ "$(pacman -Qp -- "$d/faxina.pkg.tar.zst" | cut -d' ' -f1)" = faxina ] || exit 3
/usr/bin/pacman -U --noconfirm -- "$d/faxina.pkg.tar.zst"
"""


@dataclass
class Lancamento:
    versao: str
    arquivos: dict  # nome: (endereço, sha256, tamanho)


def numero(versao):
    """(0, 13, 0) para 'v0.13.0'; vazio para o que não for uma versão."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", versao or "")
    return tuple(int(x) for x in m.groups()) if m else ()


def mais_nova(versao):
    return numero(versao) > numero(VERSAO)


def forma():
    """Como este Faxina foi instalado. Rodando de uma pasta, quem troca os arquivos é a pessoa."""
    if appimage.caminho():
        return APPIMAGE
    if RAIZ == "/usr/share/faxina":
        return PACMAN if fontes.base_arch() else DEB if fontes.base_debian() else RPM
    return NIX if nix.da_loja(RAIZ) else PASTA


def sou_eu(app):
    """`app`, da lista de aplicativos, é este Faxina que está aberto?"""
    f = forma()
    return (f == DEB and (app.tipo, app.id.split(":")[0]) == ("deb", "faxina")) or \
        (f in (RPM, PACMAN) and (app.tipo, app.id) == (f, "faxina")) or \
        (f == APPIMAGE and app.tipo == "appimage" and app.id == os.path.realpath(appimage.caminho()))


def abrir(endereco):
    # Só quem procura uma versão precisa disto, e carregar demora.
    import urllib.error
    import urllib.request
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "Faxina"})
    try:
        return urllib.request.urlopen(pedido, timeout=30)
    except urllib.error.HTTPError as e:
        e.close()
        if e.code in (403, 429):
            raise Falha("O GitHub pediu para esperar um pouco. Tente de novo daqui a uma hora.") from e
        raise Falha(f"O GitHub não respondeu como esperado (código {e.code}). Tente de novo mais tarde.") from e
    except OSError as e:
        raise Falha("Não deu para falar com o GitHub. Confira a internet e tente de novo.") from e


def interpretar(dados):
    """Só aceita arquivos do próprio projeto e com a soma de conferência."""
    versao = dados.get("tag_name", "")
    if not numero(versao):
        raise ValueError
    arquivos = {}
    for a in dados.get("assets", []):
        soma = re.fullmatch(r"sha256:([0-9a-f]{64})", a.get("digest") or "")
        if soma and a["browser_download_url"].startswith(ORIGEM) and 0 < a["size"] <= LIMITE:
            arquivos[a["name"]] = (a["browser_download_url"], soma[1], a["size"])
    return Lancamento(versao.removeprefix("v"), arquivos)


def procurar():
    """O último lançamento, seja ele mais novo ou não."""
    try:
        with abrir(API) as resposta:
            return interpretar(json.loads(resposta.read(2_000_000)))
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise Falha("Não deu para entender a resposta do GitHub. Tente de novo mais tarde.") from e
    except OSError as e:
        raise Falha("A internet caiu no meio da busca. Tente de novo.") from e


# ----- busca sozinha -----

def sozinho():
    """Procurar ao abrir? Na dúvida, não usa a internet."""
    try:
        return config.ler().get("procurar_versao", True) is True
    except (OSError, ValueError):
        return False


def lembrada():
    """(versão, quando) da última busca."""
    try:
        d = config.ler()
    except (OSError, ValueError):
        return "", 0.0
    versao, quando = d.get("versao_vista"), d.get("versao_quando")
    return versao if isinstance(versao, str) and numero(versao) else "", float(quando) if type(quando) in (int, float) else 0.0


def lembrar(lancamento):
    config.mudar(versao_vista=lancamento.versao, versao_quando=int(time.time()))


def esta_na_hora():
    return sozinho() and not 0 <= time.time() - lembrada()[1] < 3600


# ----- troca -----

def baixar(lancamento, nome, destino, ao_andar=lambda parte: None, parar=lambda: False):
    """Baixa para `destino`, já aberto, e confere a soma."""
    if nome not in lancamento.arquivos:
        raise Falha("Esta versão ainda não tem o arquivo para baixar. Tente de novo daqui a alguns minutos.")
    endereco, soma, total = lancamento.arquivos[nome]
    conta, lido = hashlib.sha256(), 0
    with abrir(endereco) as resposta:
        while True:
            if parar():
                raise Cancelado()
            try:
                pedaco = resposta.read(256 * 1024)
            except Exception as e:  # noqa: BLE001 - http.client tem erros que não são OSError
                raise Falha("A internet caiu no meio do caminho. Nada mudou, é só tentar de novo.") from e
            if not pedaco:
                break
            lido += len(pedaco)
            if lido > total:
                break
            conta.update(pedaco)
            destino.write(pedaco)
            ao_andar(lido / total)
    destino.flush()
    os.fsync(destino.fileno())
    if lido != total or conta.hexdigest() != soma:
        raise Falha("O arquivo chegou incompleto ou diferente do publicado, então não foi usado. Nada mudou, é só tentar de novo.")
    return soma


def versao_do_pacote():
    if forma() == PACMAN:
        p = arch.instalados().get("faxina")
        return p.versao.rsplit("-", 1)[0] if p else ""
    cmd = ["rpm", "-q", "--qf", "%{VERSION}", "faxina"] if forma() == RPM else ["dpkg-query", "-W", "-f=${Version}", "faxina"]
    r = rodar(cmd)
    return r.stdout.strip() if r.returncode == 0 else ""


def _trocar_pacote(lancamento, tipo, script, ao_andar, parar):
    nome = ARQUIVOS[tipo]
    with tempfile.TemporaryDirectory(prefix="faxina-") as pasta:
        caminho = os.path.join(pasta, nome)
        with open(caminho, "wb") as arq:
            soma = baixar(lancamento, nome, arq, ao_andar, parar)
        ao_andar(None)
        r = rodar(["pkexec", "/bin/sh", "-c", script, "faxina", caminho, soma], tempo=None)
    if r.returncode == 126:
        raise Cancelado()
    if r.returncode == 3:
        raise Falha("O pacote mudou depois de baixado, então não foi instalado.")
    if r.returncode != 0:
        raise Falha(resumo_erro(r))
    if versao_do_pacote() != lancamento.versao:
        raise Falha("A instalação terminou, mas a versão continua a mesma.")


def trocar_deb(lancamento, ao_andar, parar):
    _trocar_pacote(lancamento, DEB, INSTALAR, ao_andar, parar)


def trocar_rpm(lancamento, ao_andar, parar):
    _trocar_pacote(lancamento, RPM, INSTALAR_RPM, ao_andar, parar)


def trocar_pacman(lancamento, ao_andar, parar):
    _trocar_pacote(lancamento, PACMAN, INSTALAR_PACMAN, ao_andar, parar)


def trocar_appimage(lancamento, ao_andar, parar):
    """O arquivo novo toma o lugar do antigo de uma vez só, com o mesmo nome. O que está aberto continua funcionando."""
    atual = os.path.realpath(appimage.caminho())
    pasta = os.path.dirname(atual)
    try:
        antes = os.stat(atual)
        descritor, novo = tempfile.mkstemp(prefix=".faxina-", dir=pasta)
    except OSError as e:
        raise Falha(f"Não dá para gravar em {pasta}. Mude o Faxina para a sua pasta pessoal e abra de lá.") from e
    try:
        with os.fdopen(descritor, "wb") as arq:
            baixar(lancamento, ARQUIVOS[APPIMAGE], arq, ao_andar, parar)
        ao_andar(None)
        os.chmod(novo, (antes.st_mode & 0o777) | 0o100)
        os.replace(novo, atual)
    except OSError as e:
        raise Falha("Não deu para gravar a versão nova. Veja se há espaço no disco. O Faxina que você tem continua no lugar.") from e
    finally:
        if os.path.exists(novo):
            os.unlink(novo)


def atualizar(ao_andar=lambda parte: None, parar=lambda: False):
    """Devolve a versão instalada. `ao_andar` recebe de 0 a 1, e None quando não dá mais para cancelar."""
    lancamento = procurar()  # de novo, para instalar o que está publicado agora
    if not mais_nova(lancamento.versao):
        raise Falha("Você já tem a versão mais nova.")
    if forma() in (NIX, PASTA):
        raise Falha("Esta cópia do Faxina não se troca sozinha. Atualize por onde você instalou.")
    {DEB: trocar_deb, RPM: trocar_rpm, PACMAN: trocar_pacman, APPIMAGE: trocar_appimage}[forma()](lancamento, ao_andar, parar)
    return lancamento.versao


def reabertura():
    """(comando, ambiente) para abrir o Faxina que acabou de chegar."""
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("FAXINA_")}
    arquivo = appimage.caminho()
    if not arquivo:
        return [shutil.which("faxina") or "/usr/bin/faxina"], ambiente
    extraido = "appimage_extracted" in ambiente.get("APPDIR", "")
    for nome in ("APPIMAGE", "APPDIR", "ARGV0", "OWD"):
        ambiente.pop(nome, None)
    if extraido:  # este computador não monta AppImages: abre do mesmo jeito que antes
        ambiente["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    return [arquivo], ambiente
