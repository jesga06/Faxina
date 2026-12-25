# SPDX-License-Identifier: MIT
"""Mede e apaga arquivos que o sistema ou os aplicativos recriam. Não depende do GTK."""

import glob
import os
import platform
import re
import shlex
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from urllib.parse import unquote

from . import arch, config, fontes
from .fontes import Cancelado, Falha, ler_desktop, resumo_erro, rodar


@dataclass(frozen=True)
class Categoria:
    id: str
    icone: str
    nome: str
    descricao: str
    marcada: bool
    raiz: bool
    grupo: str


GRUPOS = ("Arquivos", "Sistema", "Rastros")
CATEGORIAS = [
    Categoria("lixeira", "ph-trash-symbolic", "Lixeira", "Arquivos que você já apagou", True, False, "Arquivos"),
    Categoria("externa", "ph-usb-symbolic", "Lixeira de pendrives e HDs externos",
              "O que você apagou neles e continua ocupando espaço", False, False, "Arquivos"),
    Categoria("miniaturas", "ph-image-symbolic", "Miniaturas", "Recriadas ao abrir as pastas de novo", True, False, "Arquivos"),
    Categoria("cache", "ph-stack-symbolic", "Cache de aplicativos",
              "Inclui os Flatpaks. Alguns apps podem abrir mais devagar na primeira vez", False, False, "Arquivos"),
    Categoria("pacotes", "ph-package-symbolic", "Pacotes baixados", "Instaladores que o sistema já usou", True, True, "Sistema"),
    Categoria("sobras", "ph-puzzle-piece-symbolic", "Pacotes que sobraram",
              "Vieram junto com programas que não usam mais eles", False, True, "Sistema"),
    Categoria("configs_deb", "ph-package-symbolic", "Configurações de pacotes removidos",
              "Restos de programas .deb que já foram desinstalados", False, True, "Sistema"),
    Categoria("flatpak_sobras", "ph-puzzle-piece-symbolic", "Runtimes Flatpak sem uso",
              "Bibliotecas antigas que nenhum aplicativo instalado usa mais", False, False, "Sistema"),
    Categoria("snaps", "ph-clock-counter-clockwise-symbolic", "Versões antigas de Snap",
              "Guardadas para voltar atrás depois de uma atualização", False, True, "Sistema"),
    Categoria("falhas", "ph-bug-symbolic", "Relatórios de falha", "Só servem para enviar aos desenvolvedores", False, True, "Sistema"),
    Categoria("registros", "ph-file-text-symbolic", "Registros antigos",
              "Com mais de 7 dias, úteis para investigar erros", False, True, "Sistema"),
    Categoria("recentes", "ph-clock-symbolic", "Documentos recentes", "Limpa só a lista. Os documentos ficam onde estão", False, False, "Rastros"),
    Categoria("programas", "ph-play-circle-symbolic", "Recentes dos programas",
              "VLC, LibreOffice, mpv e Editor de Texto. Feche os programas antes", False, False, "Rastros"),
    Categoria("terminal", "ph-terminal-window-symbolic", "Histórico do terminal", "Comandos que você já digitou", False, False, "Rastros"),
    Categoria("atalhos", "ph-link-break-symbolic", "Atalhos quebrados",
              "Itens do menu que abrem programas que não existem mais", False, False, "Rastros"),
]

# Downloads grandes que ficam em ~/.cache, mas não são recriados sozinhos.
MODELOS = ("huggingface", "torch", "whisper", "ollama", "lm-studio", "gpt4all", "kagglehub")
# O rclone guarda aqui arquivos que ainda não subiram para a nuvem; o Playwright, navegadores que não voltam sozinhos.
NAO_VOLTAM = ("rclone", "ms-playwright")
# Em uso pela sessão, com categoria própria, ou índice de busca de arquivos, que leva horas para ser refeito.
CACHE_MANTIDO = ("thumbnails", "tracker", "localsearch", "keyring", "ibus", "gvfs", "dconf")

# Textos fixos. Argumentos validados (revisões de Snap e pacotes .deb) entram sempre fora do texto.
COMANDOS_RAIZ = {
    "sobras": "/usr/bin/apt-get -o DPkg::Lock::Timeout=30 autoremove -y || r=1",
    "snaps": 'while [ $# -ge 2 ] && [ "$1" != "--" ]; do /usr/bin/snap remove "$1" --revision="$2" || r=1; shift 2; done; [ "${1:-}" = "--" ] && shift',
    "configs_deb": '[ $# -eq 0 ] || /usr/bin/dpkg --purge -- "$@" || r=1',
    "pacotes": "/usr/bin/apt-get -o DPkg::Lock::Timeout=30 clean || r=1",
    "falhas": "/usr/bin/find /var/crash -xdev -mindepth 1 -maxdepth 1 -type f -delete || r=1",
    "registros": "/usr/bin/journalctl --vacuum-time=7d || r=1",
}
NOME_DEB = re.compile(r"^[a-z0-9][a-z0-9+.-]*(?::[a-z0-9]+(?:-[a-z0-9]+)*)?$")
NOME_SNAP = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
REV_SNAP = re.compile(r"^x?\d+$")
REF_FLATPAK = re.compile(r"^[A-Za-z0-9._-]+$")
MARCAS_FIXADO = ("are pinned", "is pinned", "estão fixados", "é fixado", "flatpak-pin")
COMANDOS_RAIZ_ARCH = {
    "sobras": arch.TIRAR_SOBRAS,
    "pacotes": "/usr/bin/pacman -Sc --noconfirm || r=1",
    "falhas": "/usr/bin/find /var/lib/systemd/coredump -xdev -mindepth 1 -maxdepth 1 -type f -delete || r=1",
}
COMANDOS_RAIZ_FEDORA = {
    "sobras": "/usr/bin/dnf5 autoremove -y || r=1",
    "pacotes": "/usr/bin/dnf5 clean packages || r=1",
    "falhas": "/usr/bin/find /var/lib/systemd/coredump -xdev -mindepth 1 -maxdepth 1 -type f -delete || r=1",
}


RAIZ = {c.id for c in CATEGORIAS if c.raiz}


def casa(*partes):
    return os.path.join(os.path.expanduser("~"), *partes)


def pasta_cache():
    return os.environ.get("XDG_CACHE_HOME") or casa(".cache")


def pasta_dados():
    return os.environ.get("XDG_DATA_HOME") or casa(".local", "share")


def pasta_lixeira():
    return os.path.join(pasta_dados(), "Trash")


def ocupado(caminho):
    """Espaço em disco de um arquivo ou pasta, sem seguir links."""
    try:
        total = os.lstat(caminho).st_blocks * 512
    except OSError:
        return 0
    if os.path.isdir(caminho) and not os.path.islink(caminho):
        for pasta, subpastas, arquivos in os.walk(caminho):
            for nome in subpastas + arquivos:
                try:
                    total += os.lstat(os.path.join(pasta, nome)).st_blocks * 512
                except OSError:
                    pass
    return total


def dentro(pasta):
    try:
        return [os.path.join(pasta, n) for n in os.listdir(pasta)]
    except OSError:
        return []


def alvos(cat):
    """Caminhos que a categoria inclui."""
    if cat == "lixeira":
        return [c for sub in ("files", "info", "expunged") for c in dentro(os.path.join(pasta_lixeira(), sub))]
    if cat == "pacotes":
        if fontes.base_arch():
            return arch.baixados_velhos()
        if fontes.base_fedora() and not fontes.base_debian():
            return glob.glob("/var/cache/libdnf5/*/packages/*.rpm")
        return glob.glob("/var/cache/apt/archives/*.deb") + glob.glob("/var/cache/apt/archives/partial/*.deb")
    if cat == "miniaturas":
        return dentro(os.path.join(pasta_cache(), "thumbnails"))
    if cat == "falhas":
        pasta = "/var/lib/systemd/coredump" if fontes.base_arch() or (fontes.base_fedora() and not fontes.base_debian()) else "/var/crash"
        return [c for c in dentro(pasta) if os.path.isfile(c) and not os.path.islink(c)]
    if cat == "registros":
        limite = time.time() - 7 * 86400
        achados = []
        for c in glob.glob("/var/log/journal/*/*@*.journal*"):
            try:
                if os.stat(c).st_mtime < limite:
                    achados.append(c)
            except OSError:
                pass
        return achados
    if cat == "cache":
        return [c for c in dentro(pasta_cache()) if mantivel(c)]
    raise ValueError(cat)


def mantivel(caminho):
    return not os.path.basename(caminho).startswith(CACHE_MANTIDO) and not os.path.ismount(caminho)


# ---------- pastas protegidas ----------

def sempre_protegidas():
    return [os.path.join(pasta_cache(), n) for n in (*MODELOS, *NAO_VOLTAM)]


def e_protegido(caminho, pastas):
    """Vale para o que está dentro da pasta protegida e para o que a contém."""
    alvo = {os.path.abspath(caminho), os.path.realpath(caminho)}
    for pasta in pastas:
        for p in {os.path.abspath(pasta), os.path.realpath(pasta)}:
            if any(a == p or a.startswith(p + os.sep) or p.startswith(a + os.sep) for a in alvo):
                return True
    return False


# ---------- pacotes, snaps e atalhos ----------

def perigosos(saida, nucleo):
    """Nomes que impedem a limpeza automática. Kernels antigos podem sair, o que está em uso não."""
    achados = []
    for linha in saida.splitlines():
        nome, essencial, prot, prioridade = (linha.split("\t") + [""] * 4)[:4]
        curto_ = nome.split(":")[0]
        if "yes" in (essencial, prot) or prioridade == "required" or curto_ in fontes.PROTEGIDOS \
                or curto_.startswith("grub-") or curto_.endswith(nucleo):
            achados.append(nome)
    return achados


def sobras_dnf(levantar=False):
    """{pacote: (versão, bytes)} que o dnf5 removeria por não serem mais usados."""
    if not shutil.which("dnf5"):
        return {}
    r = rodar(["dnf5", "--cacheonly", "autoremove", "--assumeno"])
    texto = (r.stdout or "") + "\n" + (r.stderr or "")
    abortado = r.returncode == 1 and "Operation aborted by the user" in texto
    if r.returncode != 0 and not abortado:
        if levantar:
            raise Falha("Não deu para conferir os pacotes órfãos. " + resumo_erro(r))
        return {}
    nomes = fontes.interpretar_simulacao_dnf(texto)
    if not nomes:
        return {}
    r = rodar(["rpm", "-q", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{SIZE}\n", "--", *nomes])
    if r.returncode != 0:
        if levantar:
            raise Falha("Não deu para conferir os pacotes órfãos. " + resumo_erro(r))
        return {}
    nucleo = platform.release()
    achados = {}
    for linha in r.stdout.splitlines():
        c = linha.split("\t")
        if len(c) < 3:
            continue
        nome, versao, bytes_ = c[0], c[1], c[2]
        if nome in fontes.PROTEGIDOS or nome.startswith("grub2-") or (nome.startswith("kernel-") and versao in nucleo):
            return {}
        tam = int(bytes_) if bytes_.isdigit() else 0
        if nome in achados:
            achados[nome] = (achados[nome][0], achados[nome][1] + tam)
        else:
            achados[nome] = (versao, tam)
    return achados


def sobras(levantar=False):
    """{pacote: (versão, bytes)} que o gerenciador removeria por não serem mais usados."""
    if fontes.base_arch():
        try:
            return {p.nome: (p.versao, p.tamanho) for p in arch.sobras()}
        except Falha:
            if levantar:
                raise
            return {}
    if fontes.base_fedora() and not fontes.base_debian():
        return sobras_dnf(levantar=levantar)
    if not shutil.which("apt-get"):
        return {}
    r = rodar(["apt-get", "-s", "autoremove"])
    nomes = fontes.interpretar_simulacao(r.stdout) if r.returncode == 0 else []
    if not nomes:
        return {}
    r = rodar(["dpkg-query", "-W", "-f=${binary:Package}\t${Essential}\t${Protected}\t${Priority}\t${Version}\t${Installed-Size}\n", *nomes])
    if r.returncode != 0 or perigosos(r.stdout, platform.release()):
        return {}
    achados = {}
    for linha in r.stdout.splitlines():
        c = linha.split("\t")
        achados[c[0]] = (c[4], int(c[5]) * 1024 if c[5].isdigit() else 0)
    return achados


def interpretar_snaps(saida):
    """(nome, versão, revisão) das versões desativadas em `snap list --all`."""
    achados = []
    for linha in saida.splitlines()[1:]:
        c = linha.split()
        if len(c) >= 6 and "disabled" in c[-1].split(",") and NOME_SNAP.fullmatch(c[0]) \
                and REV_SNAP.fullmatch(c[2]):
            achados.append((c[0], c[1], c[2]))
    return achados


def disponivel(cat_id):
    """Indica se a categoria se aplica ao sistema e ferramentas presentes."""
    if cat_id == "configs_deb":
        return fontes.base_debian() and not fontes.base_arch()
    if cat_id == "snaps":
        return bool(shutil.which("snap"))
    if cat_id == "flatpak_sobras":
        return bool(shutil.which("flatpak"))
    return True


def configs_deb(levantar=False):
    """{pacote: versão} em estado `rc` (removido com arquivos de configuração)."""
    if not (fontes.base_debian() and not fontes.base_arch()):
        return {}
    if not shutil.which("dpkg-query"):
        return {}
    r = rodar(["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${binary:Package}\t${Version}\n"])
    if r.returncode != 0:
        if levantar:
            raise Falha("Não deu para conferir as configurações residuais. " + resumo_erro(r))
        return {}
    achados = {}
    for linha in r.stdout.splitlines():
        partes = linha.split("\t")
        if len(partes) >= 3 and len(partes[0]) >= 2 and partes[0][:2] == "rc" \
                and (len(partes[0]) == 2 or partes[0][2] == " ") and NOME_DEB.fullmatch(partes[1]):
            achados[partes[1]] = partes[2]
    return achados


def _rodar_recusando(args, tempo=30):
    """Executa uma simulação interativa respondendo sempre 'n'."""
    env = dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="")
    try:
        return subprocess.run(args, input="n\n" * 5, capture_output=True, text=True, errors="replace", env=env, timeout=tempo, check=False)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "")
    except (FileNotFoundError, PermissionError):
        return subprocess.CompletedProcess(args, 127, "", "")


def interpretar_flatpak_nao_usados(saida):
    """Lê [(id, branch)] da listagem de `flatpak uninstall --unused`, ignorando fixados."""
    achados = []
    for linha in saida.splitlines():
        baixa = linha.casefold()
        if any(marca in baixa for marca in MARCAS_FIXADO):
            break
        m = re.match(r"^\s*\d+\.\s+(\S+)\s+(\S+)\s+r(?:\s|$)", linha)
        if m and REF_FLATPAK.fullmatch(m[1]) and REF_FLATPAK.fullmatch(m[2]):
            achados.append((m[1], m[2]))
    return list(dict.fromkeys(achados))


def flatpak_sobras(levantar=False):
    """Lista [(id, branch, nome, bytes, escopo)] de runtimes Flatpak sem uso."""
    if not shutil.which("flatpak"):
        return []
    tamanhos = {}
    r_lista = rodar(["flatpak", "list", "--runtime", "--columns=ref,name,size,installation"])
    if r_lista.returncode == 0:
        for linha in r_lista.stdout.splitlines():
            p = linha.split("\t")
            if len(p) >= 4 and "/" in p[0]:
                ref = p[0].removeprefix("runtime/")
                ref_partes = ref.split("/")
                if len(ref_partes) < 2:
                    continue
                ident, branch = ref_partes[0], ref_partes[-1]
                esc_ = p[3].strip()
                if esc_ not in ("user", "system"):
                    continue
                chave = (ident, branch, esc_)
                tam = fontes.tamanho_em_bytes(p[2])
                if chave in tamanhos:
                    tamanhos[chave] = (tamanhos[chave][0], tamanhos[chave][1] + tam)
                else:
                    tamanhos[chave] = (p[1] or ident, tam)
    achados = []
    for esc_ in ("user", "system"):
        r = _rodar_recusando(["flatpak", "uninstall", "--unused", f"--{esc_}"])
        nao_usados = interpretar_flatpak_nao_usados(r.stdout)
        if r.returncode != 0 and not (r.returncode == 1 and nao_usados) and "Nothing unused" not in (r.stdout + r.stderr):
            if levantar:
                raise Falha("Não deu para conferir os runtimes Flatpak. " + resumo_erro(r))
            continue
        for ident, branch in nao_usados:
            nome, tam = tamanhos.get((ident, branch, esc_), (ident, 0))
            achados.append((ident, branch, nome, tam, esc_))
    return achados


def snaps_antigos():
    return interpretar_snaps(rodar(["snap", "list", "--all"]).stdout) if shutil.which("snap") else []


def quebrado(d):
    """Só afirma que está quebrado quando o programa não existe mesmo."""
    if d.get("Type") != "Application" or not d.get("Exec"):
        return False
    try:
        partes = shlex.split(d["Exec"])
    except ValueError:
        return False
    while partes and (os.path.basename(partes[0]) == "env" or re.match(r"[A-Za-z_]\w*=", partes[0])):
        partes.pop(0)
    if not partes or partes[0].startswith("-"):
        return False
    programa = partes[0]
    if programa.startswith(("/media/", "/mnt/", "/run/media/")):
        return False  # pode estar em um disco desconectado
    if programa.startswith("/"):
        return not os.path.exists(programa)
    caminhos = [os.environ.get("PATH", ""), casa(".local/bin"), casa("bin"), "/usr/local/bin:/usr/bin:/bin:/usr/games:/snap/bin"]
    return "/" not in programa and shutil.which(programa, path=":".join(caminhos)) is None


def documentos_recentes(arquivo):
    """Nome e pasta de cada documento da lista de recentes."""
    try:
        marcas = ET.parse(arquivo).getroot().iter("bookmark")
    except (OSError, ET.ParseError):
        return []
    achados = []
    for m in marcas:
        caminho = unquote(m.get("href", "")).removeprefix("file://")
        achados.append((os.path.basename(caminho.rstrip("/")) or caminho, curto(os.path.dirname(caminho))))
    return achados


@dataclass
class Item:
    nome: str
    detalhe: str
    tamanho: int
    caminhos: list = field(default_factory=list)

    onde: str = ""  # quando não é o próprio caminho
    dados: tuple = ()

    @property
    def local(self):
        return self.onde or (curto(self.caminhos[0]) if self.caminhos else "")


def curto(caminho):
    inicio = casa()
    return "~" + caminho[len(inicio):] if caminho.startswith(inicio + os.sep) or caminho == inicio else caminho


def dia(caminho):
    try:
        return time.strftime("%d/%m/%Y", time.localtime(os.lstat(caminho).st_mtime))
    except OSError:
        return ""


def origem_na_lixeira(info):
    """Caminho original de um arquivo da lixeira."""
    try:
        with open(info, encoding="utf-8", errors="replace") as arq:
            for linha in arq:
                if linha.startswith("Path="):
                    return unquote(linha[5:].rstrip("\n"))
    except OSError:
        pass
    return ""


# ---------- lixeira de outros discos ----------

def discos_externos(montados="/proc/self/mounts"):
    """Onde pendrives e outros discos da pessoa estão montados, se der para escrever neles."""
    achados = []
    try:
        with open(montados, encoding="utf-8", errors="replace") as arq:
            linhas = arq.read().splitlines()
    except OSError:
        return []
    for linha in linhas:
        c = linha.split(" ")
        if len(c) < 4:
            continue
        ponto = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), c[1])  # espaços vêm como \040
        if ponto.startswith(("/media/", "/run/media/", "/mnt/")) and c[0].startswith("/dev/") and "ro" not in c[3].split(","):
            achados.append(ponto)
    return sorted(set(achados))


def lixeiras_externas():
    """[(pasta da lixeira, raiz do disco)]. Só as da própria pessoa."""
    eu, achadas = os.getuid(), []
    for topo in discos_externos():
        for base in (f"{topo}/.Trash-{eu}", f"{topo}/.Trash/{eu}"):
            if os.path.isdir(base) and not os.path.islink(base) and not os.path.islink(os.path.dirname(base)):
                achadas.append((base, topo))
    return achadas


def itens_da_lixeira(base, topo=""):
    achados, usados = [], set()
    for c in dentro(os.path.join(base, "files")):
        info = os.path.join(base, "info", os.path.basename(c) + ".trashinfo")
        usados.add(info)
        origem = origem_na_lixeira(info)
        if origem and not origem.startswith("/"):
            origem = os.path.join(topo, origem)  # em outro disco, o caminho é relativo a ele
        achados.append(Item(os.path.basename(origem) or os.path.basename(c),
                            f"Estava em {curto(os.path.dirname(origem))}" if origem else "Origem desconhecida",
                            ocupado(c), [c, info]))
    soltos = [c for sub in ("info", "expunged") for c in dentro(os.path.join(base, sub)) if c not in usados]
    if soltos:
        achados.append(Item("Restos da lixeira", "Anotações de arquivos que já não existem", sum(map(ocupado, soltos)), soltos,
                            curto(base)))
    return achados


# ---------- recentes guardados dentro de cada programa ----------

def _tirar_vlc(texto):
    """Esvazia só a parte [RecentsMRL] das preferências do VLC."""
    return re.sub(r"(?ms)^\[RecentsMRL\]\n.*?(?=^\[|\Z)", "", texto)


def _tirar_libreoffice(texto):
    return re.sub(r'(?s)<item oor:path="/org\.openoffice\.Office\.Histories/(?:(?!</item>).)*</item>\n?', "", texto)


# (programa, nomes do processo, função, arquivos)
EDITAVEIS = [
    ("VLC", ("vlc",), _tirar_vlc, (".config/vlc/vlc-qt-interface.conf", ".var/app/org.videolan.VLC/config/vlc/vlc-qt-interface.conf",
                                   "snap/vlc/current/.config/vlc/vlc-qt-interface.conf")),
    ("LibreOffice", ("soffice.bin",), _tirar_libreoffice, (".config/libreoffice/*/user/registrymodifications.xcu",
                                                           ".var/app/org.libreoffice.LibreOffice/config/libreoffice/*/user/registrymodifications.xcu",
                                                           "snap/libreoffice/current/.config/libreoffice/*/user/registrymodifications.xcu")),
]
APAGAVEIS = [
    ("mpv", "Onde parou cada vídeo", (".local/state/mpv/watch_later/*", ".config/mpv/watch_later/*", ".var/app/io.mpv.Mpv/config/mpv/watch_later/*",
                                      ".var/app/io.github.celluloid_player.Celluloid/config/celluloid/watch_later/*")),
    ("Editor de Texto", "Só a lista. Os textos ficam", (".local/share/gnome-text-editor/recently-used.xbel",
                                                        ".var/app/org.gnome.TextEditor/data/gnome-text-editor/recently-used.xbel")),
]


def _ler(caminho):
    with open(caminho, encoding="utf-8", newline="") as arq:
        return arq.read()


def itens_dos_programas():
    achados = []
    for nome, _, tirar, padroes in EDITAVEIS:
        for c in (c for p in padroes for c in glob.glob(casa(p))):
            try:
                texto = _ler(c)
            except (OSError, UnicodeError):
                continue
            if sobra := len(texto.encode()) - len(tirar(texto).encode()):
                achados.append(Item(nome, "Só a lista de recentes. O resto das preferências fica", sobra, [c], dados=("editar", nome)))
    for nome, detalhe, padroes in APAGAVEIS:
        if cs := [c for p in padroes for c in glob.glob(casa(p)) if os.path.isfile(c)]:
            achados.append(Item(nome, detalhe, sum(map(ocupado, cs)), cs, curto(os.path.dirname(cs[0]) if len(cs) > 1 else cs[0])))
    return achados


def rodando(nomes, raiz="/proc"):
    for pid in filter(str.isdigit, os.listdir(raiz)):
        try:
            with open(f"{raiz}/{pid}/comm", encoding="utf-8", errors="replace") as arq:
                if arq.read().strip() in nomes:
                    return True
        except OSError:
            continue
    return False


def editar(nome, caminho):
    """Tira os recentes de dentro das preferências do programa. Aberto, ele gravaria tudo de volta."""
    _, processos, tirar, _ = next(e for e in EDITAVEIS if e[0] == nome)
    if rodando(processos) or os.path.islink(caminho):
        return False
    novo = caminho + ".faxina"
    try:
        texto = tirar(_ler(caminho))
        with open(novo, "w", encoding="utf-8", newline="") as arq:
            arq.write(texto)
        shutil.copymode(caminho, novo)
        os.replace(novo, caminho)
    except (OSError, UnicodeError):
        apagar(novo)
        return False
    return True


HISTORICOS = [(".bash_history", "Terminal (bash)"), (".zsh_history", "Terminal (zsh)"), (".local/share/fish/fish_history", "Terminal (fish)"),
              (".python_history", "Python"), (".node_repl_history", "Node"), (".sqlite_history", "SQLite"), (".lesshst", "Buscas no less")]


def itens(cat):
    """O que será apagado, item por item, do maior para o menor."""
    achados = []
    if cat == "sobras":
        achados = [Item(n, f"Versão {v}", t) for n, (v, t) in sobras().items()]
    elif cat == "configs_deb":
        achados = [Item(n, f"Versão {v}", 0, onde="/var/lib/dpkg/info") for n, v in configs_deb().items()]
    elif cat == "flatpak_sobras":
        for ident, branch, nome, tam, esc_ in flatpak_sobras():
            detalhe = f"Ramo {branch} ({'usuário' if esc_ == 'user' else 'sistema'})"
            achados.append(Item(nome, detalhe, tam, onde=ident, dados=(esc_, ident, branch)))
    elif cat == "snaps":
        for nome, versao, rev in snaps_antigos():
            c = f"/var/lib/snapd/snaps/{nome}_{rev}.snap"
            achados.append(Item(nome, f"Versão {versao}, revisão {rev}", ocupado(c), onde=c, dados=(nome, rev)))
    elif cat == "recentes":
        lista = os.path.join(pasta_dados(), "recently-used.xbel")
        docs = documentos_recentes(lista)
        if docs:
            achados = [Item("Lista de documentos recentes", "Só a lista é apagada", ocupado(lista), [lista])]
            achados += [Item(n, "Sai da lista, o arquivo continua", 0, onde=p) for n, p in docs]
    elif cat == "atalhos":
        for c in glob.glob(os.path.join(pasta_dados(), "applications", "*.desktop")):
            d = ler_desktop(c)
            if quebrado(d):
                achados.append(Item(d.get("Name") or os.path.basename(c), "Abria: " + d["Exec"], ocupado(c), [c]))
    elif cat == "lixeira":
        achados = itens_da_lixeira(pasta_lixeira())
    elif cat == "externa":
        achados = [i for base, topo in lixeiras_externas() for i in itens_da_lixeira(base, topo)]
    elif cat == "programas":
        achados = itens_dos_programas()
    elif cat == "terminal":
        achados = [Item(nome, "Terminais abertos podem gravar de novo ao fechar" if "Terminal" in nome else "", ocupado(casa(c)), [casa(c)])
                   for c, nome in HISTORICOS if os.path.isfile(casa(c)) and os.path.getsize(casa(c))]
    else:
        for c in alvos(cat):
            nome, detalhe = os.path.basename(c), ""
            if cat == "pacotes":
                if partes := arch.partes_do_arquivo(c):
                    nome, detalhe = partes[0], f"Versão {partes[1]}"
                elif nome.endswith(".rpm"):
                    base = re.sub(r"\.(?:x86_64|i686|i386|noarch|aarch64|armv7hl|ppc64le|s390x|riscv64|src)$", "", nome.removesuffix(".rpm"))
                    partes = base.rsplit("-", 2)
                    nome, detalhe = partes[0], f"Versão {'-'.join(partes[1:])}" if len(partes) == 3 else detalhe
                else:
                    partes = unquote(nome).removesuffix(".deb").split("_")
                    nome, detalhe = partes[0], f"Versão {partes[1]}" if len(partes) > 1 else detalhe
            elif cat in ("falhas", "registros"):
                detalhe = f"De {dia(c)}"
            achados.append(Item(nome, detalhe, ocupado(c), [c]))
        if cat == "cache":
            for pasta in glob.glob(casa(".var/app/*/cache")):
                # tmp está em uso enquanto o aplicativo está aberto.
                partes = [c for c in dentro(pasta) if mantivel(c) and os.path.basename(c) not in ("tmp", *MODELOS)]
                if partes:
                    achados.append(Item(pasta.split(os.sep)[-2], "Cache do Flatpak", sum(map(ocupado, partes)), partes, curto(pasta)))
    pastas = [*sempre_protegidas(), *config.protegidas()]
    if cat not in RAIZ:
        achados = [i for i in achados if not any(e_protegido(c, pastas) for c in i.caminhos)]
    return sorted(achados, key=lambda i: (-i.tamanho, i.nome.casefold()))


def tem_montagem(pasta, montados="/proc/self/mounts"):
    """Um pendrive ou uma nuvem montada dentro da pasta seria esvaziada junto com ela."""
    real = os.path.realpath(pasta)
    try:
        with open(montados, encoding="utf-8", errors="replace") as arq:
            pontos = [re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), x.split(" ")[1]) for x in arq if x.count(" ") > 2]
    except OSError:
        return False
    return any(p == real or p.startswith(real + os.sep) for p in pontos)


def _destravar(topo):
    """Pastas somente leitura, como as do Go, só saem depois de liberadas. Nada fora de `topo` muda."""
    def liberar(_funcao, caminho, _erro):
        for p in (os.path.dirname(caminho), caminho):
            if (p == topo or p.startswith(topo + os.sep)) and os.path.isdir(p) and not os.path.islink(p):
                try:
                    os.chmod(p, 0o700)
                except OSError:
                    pass
    return liberar


def apagar(caminho):
    """Apaga um item sem seguir links. Devolve False se sobrou algo."""
    try:
        if os.path.isdir(caminho) and not os.path.islink(caminho):
            if tem_montagem(caminho):
                return False
            shutil.rmtree(caminho, onexc=_destravar(caminho))
            if os.path.lexists(caminho):
                shutil.rmtree(caminho, ignore_errors=True)
        else:
            os.unlink(caminho)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return not os.path.lexists(caminho)


def medir_com_contagens():
    tamanhos, contagens = {}, {}
    for c in CATEGORIAS:
        if not disponivel(c.id):
            tamanhos[c.id] = 0
            contagens[c.id] = 0
            continue
        achados = itens(c.id)
        tamanhos[c.id] = sum(i.tamanho for i in achados)
        contagens[c.id] = len(achados)
    return tamanhos, contagens


def medir():
    return medir_com_contagens()[0]


def comando_raiz(ids, snaps=(), configs=()):
    """Junta o que precisa de senha em um pedido só."""
    fedora = fontes.base_fedora() and not fontes.base_debian()
    tabela = {**COMANDOS_RAIZ, **(COMANDOS_RAIZ_ARCH if fontes.base_arch() else COMANDOS_RAIZ_FEDORA if fedora else {})}
    if fedora or fontes.base_arch():
        tabela.pop("configs_deb", None)
    snaps_validos = [
        (par[0], par[1]) for par in snaps
        if isinstance(par, (tuple, list)) and len(par) == 2
        and isinstance(par[0], str) and isinstance(par[1], str)
        and NOME_SNAP.fullmatch(par[0]) and REV_SNAP.fullmatch(par[1])
    ] if "snaps" in ids and "snaps" in tabela else []
    configs_validos = [
        p for p in configs if isinstance(p, str) and NOME_DEB.fullmatch(p)
    ] if "configs_deb" in ids and "configs_deb" in tabela else []
    ativas = set(ids)
    if not snaps_validos:
        ativas.discard("snaps")
    if not configs_validos:
        ativas.discard("configs_deb")
    partes = [tabela[i] for i in COMANDOS_RAIZ if i in ativas and i in tabela]
    argumentos = []
    if "snaps" in ativas and "snaps" in tabela:
        argumentos += [x for par in snaps_validos for x in par]
    if "configs_deb" in ativas and "configs_deb" in tabela:
        if "snaps" in ativas and "snaps" in tabela:
            argumentos.append("--")
        argumentos += configs_validos
    preparo = "trap '' PIPE; r=0; " if fedora or fontes.base_arch() else "trap '' PIPE; export DEBIAN_FRONTEND=noninteractive; r=0; "
    return ["pkexec", "/bin/sh", "-c", preparo + "; ".join(partes) + "; exit $r", "faxina", *argumentos] if partes else []


def limpar(escolhidos):
    """Recebe {categoria: itens mostrados na revisão}. Devolve quantos não puderam ser apagados."""
    pastas = [*sempre_protegidas(), *config.protegidas()]
    if "sobras" in escolhidos and set(sobras(levantar=True)) - {i.nome for i in escolhidos["sobras"]}:
        raise Falha("A lista de pacotes mudou desde a revisão. Tente de novo.")
    nomes_configs = [i.nome for i in escolhidos.get("configs_deb", [])]
    if "configs_deb" in escolhidos:
        if not nomes_configs or any(not NOME_DEB.fullmatch(n) for n in nomes_configs):
            raise Falha("A lista de configurações residuais é inválida. Tente de novo.")
        atuais_configs = set(configs_deb(levantar=True))
        if atuais_configs - set(nomes_configs):
            raise Falha("A lista de configurações residuais mudou desde a revisão. Tente de novo.")
        nomes_configs = [n for n in nomes_configs if n in atuais_configs]
    flatpak_escopos = {}
    if "flatpak_sobras" in escolhidos:
        for i in escolhidos.get("flatpak_sobras", []):
            if len(i.dados) != 3 or i.dados[0] not in ("user", "system") \
                    or not isinstance(i.dados[1], str) or not isinstance(i.dados[2], str) \
                    or not REF_FLATPAK.fullmatch(i.dados[1]) or not REF_FLATPAK.fullmatch(i.dados[2]):
                raise Falha("A lista de runtimes Flatpak é inválida. Tente de novo.")
            flatpak_escopos.setdefault(i.dados[0], set()).add((i.dados[1], i.dados[2]))
        if flatpak_escopos:
            atuais_fp = {}
            for ident, branch, _nome, _tam, esc_ in flatpak_sobras(levantar=True):
                if esc_ in ("user", "system"):
                    atuais_fp.setdefault(esc_, set()).add((ident, branch))
            for esc_, esperados_esc in list(flatpak_escopos.items()):
                atuais_esc = atuais_fp.get(esc_, set())
                if atuais_esc - esperados_esc:
                    raise Falha("A lista de runtimes Flatpak mudou desde a revisão. Tente de novo.")
                if not (esperados_esc & atuais_esc):
                    del flatpak_escopos[esc_]
    # A senha vem primeiro: se for cancelada, nada é apagado.
    falha = ""
    restaram = 0
    comando = comando_raiz(set(escolhidos), [i.dados for i in escolhidos.get("snaps", [])], nomes_configs)
    if comando:
        r = rodar(comando, tempo=None)
        if r.returncode == 126:
            raise Cancelado()
        if r.returncode != 0:
            falha = resumo_erro(r)  # o resto da limpeza não depende disto
    if "system" in flatpak_escopos:
        r = rodar(["flatpak", "uninstall", "--unused", "-y", "--noninteractive", "--system"], tempo=None)
        if r.returncode == 126:
            raise Cancelado()
        if r.returncode != 0:
            falha = falha or resumo_erro(r)
            restaram += sum(1 for i in escolhidos.get("flatpak_sobras", []) if i.dados and i.dados[0] == "system")
    for cat in CATEGORIAS:
        if not cat.raiz:
            if cat.id == "flatpak_sobras":
                if "user" in flatpak_escopos:
                    r = rodar(["flatpak", "uninstall", "--unused", "-y", "--noninteractive", "--user"], tempo=None)
                    if r.returncode != 0:
                        falha = falha or resumo_erro(r)
                        restaram += sum(1 for i in escolhidos.get(cat.id, []) if i.dados and i.dados[0] == "user")
                continue
            # Só o que a pessoa viu: o que chegou depois à lixeira fica.
            for item in escolhidos.get(cat.id, []):
                if item.dados[:1] == ("editar",):
                    restaram += e_protegido(item.caminhos[0], pastas) or not editar(item.dados[1], item.caminhos[0])
                    continue
                saiu = (not e_protegido(c, pastas) and apagar(c) for c in item.caminhos)
                # Na lixeira, a anotação de onde o arquivo estava só sai se ele saiu.
                restaram += not all(saiu if cat.id in ("lixeira", "externa") and item.nome != "Restos da lixeira" else list(saiu))
    if falha:
        raise Falha("Os itens do sistema não foram todos limpos. " + falha)
    return restaram
