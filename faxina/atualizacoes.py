# SPDX-License-Identifier: MIT
"""Procura e instala atualizações do apt, do dnf5, do pacman, do Flatpak e do Snap. Não depende do GTK."""

import glob
import os
import re
import shutil
from dataclasses import dataclass, field

from . import arch, fontes
from .fontes import DEB, FLATPAK, PACMAN, RPM, SNAP, Cancelado, Falha, resumo_erro, rodar, rodar_vivo, tamanho_em_bytes

# `upgrade` nunca remove pacotes; o que exigiria remoção fica de fora.
APT = ["apt-get", "-o", "Debug::NoLocking=1", "upgrade", "--with-new-pkgs"]

# Textos fixos: nada lido do sistema entra no que roda como administrador.
ATUALIZAR = {
    DEB: ("echo faxina:baixar; export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1; "
          "/usr/bin/apt-get -o DPkg::Lock::Timeout=120 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold -o APT::Status-Fd=1 "
          "upgrade --with-new-pkgs -y || r=1"),
    RPM: "echo faxina:baixar; /usr/bin/dnf5 upgrade -y || r=1",
    PACMAN: arch.ATUALIZAR,
    SNAP: "echo faxina:snap; /usr/bin/snap refresh || r=1",
}


@dataclass
class Atualizacao:
    tipo: str
    id: str
    nome: str
    de: str
    para: str
    tamanho: int = 0
    seguranca: bool = False
    aplicativo: bool = False
    icone: str = ""


@dataclass
class Busca:
    itens: list = field(default_factory=list)
    erros: list = field(default_factory=list)
    quando: float = 0.0

    @property
    def baixar(self):
        return sum(i.tamanho for i in self.itens)


def interpretar_apt(simulacao, enderecos=""):
    tamanhos = {}
    for m in re.finditer(r"^'[^']*' (\S+)_\S+?_\w+\.deb (\d+) ", enderecos, re.M):
        tamanhos[m[1]] = int(m[2])
    achados = []
    for m in re.finditer(r"^Inst (\S+) (?:\[([^\]]*)\] )?\((\S+) ([^)]*)\)", simulacao, re.M):
        nome = m[1].split(":")[0]
        achados.append(Atualizacao(DEB, m[1], nome, m[2] or "", m[3], tamanhos.get(nome, 0), "-security" in m[4]))
    return achados


def interpretar_dnf(saida):
    """Lê a saída de `dnf5 check-upgrade`."""
    arqs = r"(?:x86_64|i686|i386|noarch|aarch64|armv7hl|ppc64le|s390x|riscv64|src)"
    cabecalho = re.compile(rf"^[A-Za-z0-9][A-Za-z0-9._+-]*\.{arqs}$")
    achados, dentro, viu_item = [], False, False
    linhas = saida.splitlines()
    i = 0
    while i < len(linhas):
        linha = linhas[i]
        limpa = linha.strip()
        if limpa == "Upgrades":
            dentro, viu_item = True, False
            i += 1
            continue
        if dentro:
            if not limpa:
                if viu_item:
                    break
                i += 1
                continue
            if limpa.startswith(("Obsoleting packages", "Transaction Summary", "Security")) or (limpa.endswith(":") and not linha.startswith(" ")):
                break
            partes = limpa.split()
            if len(partes) == 1 and cabecalho.match(partes[0]) and i + 1 < len(linhas):
                prox = linhas[i + 1].strip().split()
                if len(prox) >= 2:
                    partes = [partes[0], *prox]
                    i += 1
            if len(partes) >= 3 and cabecalho.match(partes[0]):
                nome, arq = partes[0].rsplit(".", 1)
                achados.append(Atualizacao(RPM, f"{nome}:{arq}", nome, "", partes[1]))
                viu_item = True
        i += 1
    return achados


def interpretar_flatpak(saida, instalados):
    """`instalados` é {id: (nome, versão)} dos aplicativos; o resto são partes comuns."""
    achados, vistos = [], set()
    for linha in saida.splitlines():
        c = (linha.split("\t") + ["", "", ""])[:4]
        if not c[0] or c[0] in vistos:
            continue
        vistos.add(c[0])
        nome, versao = instalados.get(c[0], ("", ""))
        achados.append(Atualizacao(FLATPAK, c[0], nome or c[1] or c[0], versao, c[2], tamanho_em_bytes(c[3]),
                                   aplicativo=c[0] in instalados, icone=c[0]))
    return achados


def interpretar_snap(saida):
    linhas = saida.splitlines()
    if not linhas or not linhas[0].startswith("Name"):
        return []
    achados = []
    for linha in linhas[1:]:
        c = linha.split()
        if len(c) >= 4:
            achados.append(Atualizacao(SNAP, c[0], c[0], "", c[1], tamanho_em_bytes(c[3]), aplicativo=True))
    return achados


def procurar(apps=()):
    """`apps` são os aplicativos já listados, para mostrar nome e ícone conhecidos."""
    b = Busca(quando=ultima_busca())
    if fontes.base_debian():
        r = rodar([APT[0], "-s", *APT[1:]], tempo=120)
        if r.returncode == 0:
            b.itens += interpretar_apt(r.stdout, rodar([APT[0], "--print-uris", "-y", *APT[1:]], tempo=120).stdout)
        else:
            b.erros.append("apt: " + resumo_erro(r))
    if fontes.base_fedora():
        r = rodar(["dnf5", "check-upgrade"], tempo=120)
        if r.returncode == 100:
            b.itens += interpretar_dnf(r.stdout)
        elif r.returncode != 0:
            b.erros.append("dnf5: " + resumo_erro(r))
    if fontes.base_arch():
        try:
            b.itens += [Atualizacao(PACMAN, nome, nome, de, para, peso) for nome, de, para, peso in arch.novidades()]
            b.quando = arch.ultima_busca()
        except (Falha, OSError) as e:
            b.erros.append(f"pacman: {e}")
    if shutil.which("flatpak"):
        instalados = {}
        for linha in rodar(["flatpak", "list", "--app", "--columns=application,name,version"]).stdout.splitlines():
            c = (linha.split("\t") + ["", ""])[:3]
            instalados[c[0]] = (c[1], c[2])
        r = rodar(["flatpak", "remote-ls", "--updates", "--columns=application,name,version,download-size"], tempo=120)
        if r.returncode == 0:
            b.itens += interpretar_flatpak(r.stdout, instalados)
        else:
            b.erros.append("Flatpak: " + resumo_erro(r))
    if shutil.which("snap"):
        r = rodar(["snap", "refresh", "--list"], tempo=120)
        if r.returncode == 0:
            b.itens += interpretar_snap(r.stdout)
        else:
            b.erros.append("Snap: " + resumo_erro(r))
    conhecidos = {(a.tipo, a.id.split(":")[0]): a for a in apps}
    for i in b.itens:
        if a := conhecidos.get((i.tipo, i.id.split(":")[0])):
            i.nome, i.icone, i.aplicativo = a.nome, a.icone, True
    b.itens.sort(key=lambda i: (not i.aplicativo, i.nome.casefold()))
    return b


def ultima_busca():
    """Quando o sistema baixou a lista de novidades pela última vez."""
    def horas(caminhos):
        for c in caminhos:
            try:
                yield os.stat(c).st_mtime
            except OSError:
                pass
    if fontes.base_debian():
        # Vale o primeiro que existir: os outros também mudam quando se instala um programa.
        return next(horas(("/var/lib/apt/periodic/update-success-stamp", "/var/cache/apt/pkgcache.bin", "/var/lib/apt/lists")), 0.0)
    if fontes.base_arch():
        return arch.ultima_busca()
    return max(horas(["/var/cache/libdnf5", *glob.glob("/var/cache/libdnf5/*")]), default=0.0)


def buscar_de_novo():
    if fontes.base_arch():
        if not shutil.which("checkupdates"):
            raise Falha("Para procurar novidades sem mexer no sistema, falta o pacman-contrib. Abra o Terminal e rode: sudo pacman -S pacman-contrib")
        return  # a própria busca já baixa a lista, sem senha
    if fontes.base_nixos():
        return  # só o Flatpak se atualiza por aqui, e a busca dele também não pede senha
    partes = []
    if fontes.base_debian():
        partes.append("/usr/bin/apt-get -o DPkg::Lock::Timeout=60 update")
    if fontes.base_fedora():
        partes.append("/usr/bin/dnf5 makecache --refresh")
    if len(partes) == 1:
        cmd = ["pkexec", *partes[0].split()]
    elif len(partes) > 1:
        cmd = ["pkexec", "/bin/sh", "-c", "set -e; " + "; ".join(partes)]
    else:
        cmd = ["pkexec", "/usr/bin/apt-get", "-o", "DPkg::Lock::Timeout=60", "update"]
    r = rodar(cmd, tempo=None)
    if r.returncode == 126:
        raise Cancelado()
    if r.returncode != 0:
        raise Falha("Não deu para buscar as novidades. " + resumo_erro(r))


def comando(tipos):
    partes = [ATUALIZAR[t] for t in ATUALIZAR if t in tipos]
    # Sem o trap, fechar o Faxina à força derrubaria o apt no meio da instalação.
    return ["pkexec", "/bin/sh", "-c", "trap '' PIPE; r=0; " + "; ".join(partes) + "; exit $r"] if partes else []


class Andamento:
    """Transforma o que o apt e o Flatpak escrevem em uma fração de 0 a 1 e uma frase."""

    PESOS = {"baixar": 2, "instalar": 3, "snap": 1, "flatpak": 2}

    def __init__(self, itens):
        tipos = {i.tipo for i in itens}
        sistema = bool(tipos & set(fontes.SISTEMA))
        self.pacotes = max(1, sum(i.tipo == PACMAN for i in itens))
        self.baixados = self.partes = 0
        self.fases = [f for f in self.PESOS if (sistema if f in ("baixar", "instalar") else f in tipos)]
        self.nomes = {i.id.split(":")[0]: i.nome for i in itens}
        self.flatpaks = max(1, sum(i.tipo == FLATPAK for i in itens))
        self.fracao, self.frase, self.vistos, self.atual = 0.0, "Preparando", 0, ""

    def ir(self, fase, parte, frase):
        self.frase, self.atual = frase, fase
        if fase in self.fases:
            antes = sum(self.PESOS[f] for f in self.fases[:self.fases.index(fase)])
            total = sum(self.PESOS[f] for f in self.fases)
            # Nunca anda para trás, e só chega a 100% quando tudo termina.
            self.fracao = max(self.fracao, min(0.99, (antes + self.PESOS[fase] * min(1.0, parte)) / total))

    def ler(self, linha):
        """Devolve True se a linha era de andamento."""
        if m := re.search(r"\b(dl|pm)status:(.+?):(\d+(?:[.,]\d+)?):(.*)", linha):
            parte = float(m[3].replace(",", ".")) / 100
            if m[1] == "dl":
                n = re.search(r"file (\d+) of (\d+)", m[4])
                self.ir("baixar", parte, f"Baixando {n[1]} de {n[2]}" if n else "Baixando")
            else:
                pacote = m[2].split(":")[0]
                nome = self.nomes.get(pacote)
                self.ir("instalar", parte, f"Instalando {nome}" if nome else "Instalando")
            return True
        if m := re.match(r"faxina:(\w+)", linha):
            self.ir(m[1], 0, "Atualizando os Snaps. Esta parte pode ficar parada por alguns minutos" if m[1] == "snap" else "Preparando")
            return True
        if m := re.match(r"\[\s*(\d{1,9})/(\d{1,9})\]\s+(Downloading|Upgrading|Installing|Replacing|Removing)\s+(\S+)", linha):
            parte = int(m[1]) / max(1, int(m[2]))
            pacote = m[4].rsplit("-", 2)[0]
            nome = self.nomes.get(pacote, pacote)
            if m[3] == "Downloading":
                self.ir("baixar", parte, f"Baixando {m[1]} de {m[2]}")
            else:
                self.ir("instalar", parte, f"Instalando {nome}")
            return True
        if m := re.match(r"\[\s*(\d{1,9})/(\d{1,9})\]\s+\S+.*\s(\d{1,3})%\s*\|", linha):
            parte = (max(0, int(m[1]) - 1) + min(100, int(m[3])) / 100) / max(1, int(m[2]))
            self.ir("baixar", parte, f"Baixando {m[1]} de {m[2]}")
            return True
        if self.atual in ("baixar", "instalar") and (m := re.match(r"\s*(\S+)-[^-\s]+-[^-\s]+-[^-\s]+ downloading\.\.\.", linha)):
            self.baixados += 1
            self.ir("baixar", self.baixados / self.pacotes, f"Baixando {min(self.baixados, self.pacotes)} de {self.pacotes}")
            return True
        if m := re.match(r"(?:\(\s*(\d{1,9})/(\d{1,9})\)\s*)?(upgrading|installing|reinstalling|downgrading|removing) (\S+?)\.\.\.", linha):
            self.vistos += 1
            parte = int(m[1]) / max(1, int(m[2])) if m[1] else self.vistos / self.pacotes
            self.ir("instalar", min(parte, 0.95), f"Instalando {self.nomes.get(m[4], m[4])}")
            return True
        if self.atual == "flatpak" and (m := re.match(r"(?:Installing|Updating) (?:(?:app|runtime)/)?([\w.-]+)", linha)):
            self.ir("flatpak", self.partes / self.flatpaks, f"Atualizando {self.nomes.get(m[1], 'partes comuns dos Flatpaks')}")
            self.partes += 1
        return False


def instalar(itens, ao_andar=lambda fracao, frase: None):
    """`ao_andar` é chamado fora da interface."""
    tipos, falhas, a = {i.tipo for i in itens}, [], Andamento(itens)

    def ler(linha):
        antes = (a.fracao, a.frase)
        era = a.ler(linha)
        if (a.fracao, a.frase) != antes:
            ao_andar(a.fracao, a.frase)
        return era
    if c := comando(tipos):
        r = rodar_vivo(c, ler)
        if r.returncode == 126:
            raise Cancelado()
        if r.returncode == 127:  # é sempre do pkexec, antes de rodar: o roteiro só sai com 0 ou 1
            raise Falha(resumo_erro(r) + " Nada foi atualizado.")
        if r.returncode != 0:
            falhas.append(resumo_erro(r))
    if FLATPAK in tipos:
        a.ir("flatpak", 0, "Atualizando os Flatpaks")
        ao_andar(a.fracao, a.frase)
        r = rodar_vivo(["flatpak", "update", "-y", "--noninteractive"], ler)
        if r.returncode != 0:
            falhas.append(resumo_erro(r))
    if falhas:
        raise Falha("Nem tudo foi atualizado. " + " ".join(falhas))
