# SPDX-License-Identifier: MIT
"""Pastas deixadas por programas que já saíram do computador. Não depende do GTK.

Só entra o que dá para provar: ou a pasta é de um Flatpak ou Snap que não está instalado, ou o sistema anotou que
o programa daquele nome foi removido e nada que ficou usa o mesmo nome. Na dúvida, a pasta não aparece.
"""

import glob
import gzip
import os
import re
import shutil
import sqlite3
import tempfile
import time
from dataclasses import dataclass, field

from . import config, espaco, fontes, historico, limpeza, sobras
from .fontes import FLATPAK, SNAP, rodar

SISTEMA = "sistema"
DIA = 86400

# O que se perde de mais valioso, por palavras do nome. A primeira que servir vale.
VALIOSOS = [
    ({"keepass", "keepassxc", "bitwarden", "secrets", "passwords", "authenticator", "1password", "electrum", "exodus", "wallet", "bitcoin", "monero",
      "ledger", "sparrow"}, "Pode ter senhas ou carteiras que só existem aqui"),
    ({"firefox", "chrome", "chromium", "brave", "librewolf", "zen", "vivaldi", "opera", "edge", "waterfox", "epiphany", "falkon"},
     "Pode ter favoritos, senhas e histórico"),
    ({"thunderbird", "betterbird", "evolution", "geary", "mailspring", "kmail"}, "Pode ter e-mails e contas"),
    ({"signal", "telegram", "whatsapp", "zapzap", "element", "fractal", "dino", "pidgin"}, "Pode ter conversas"),
    ({"steam", "heroic", "heroicgameslauncher", "lutris", "bottles", "minecraft", "prismlauncher", "retroarch", "dolphin", "pcsx2", "rpcs3", "ryujinx",
      "ppsspp", "wine", "playonlinux"}, "Pode ter jogos e partidas salvas"),
    ({"obsidian", "joplin", "zotero", "anki", "calibre", "gnucash", "homebank", "logseq", "standardnotes"}, "Pode ter coisas que você criou nele"),
]
# Nomes que não dizem qual é o programa: org.telegram.desktop é o Telegram.
VAGOS = {"desktop", "app", "client", "gui", "application", "main", "linux", "stable", "launcher", "browser"}


@dataclass
class Orfa:
    tipo: str
    id: str
    nome: str
    pastas: list
    tamanho: int
    mexido: float = 0.0  # a última vez que algo mudou lá dentro
    removido: float = 0.0  # 0 quando não dá para saber
    alerta: str = ""
    tipos: list = field(default_factory=list)  # "Configurações", "Dados", "Cache"


def casa(*partes):
    return os.path.join(os.path.expanduser("~"), *partes)


def nome_bonito(ident):
    partes = [p for p in ident.split(".") if p]
    while len(partes) > 1 and partes[-1].casefold() in VAGOS:
        partes.pop()
    nome = partes[-1] if partes else ident
    nome = re.sub(r"[-_]+", " ", nome).strip() or ident
    return nome[0].upper() + nome[1:]


def alerta(ident):
    palavras = set(re.split(r"[^a-z0-9]+", ident.casefold()))
    return next((frase for nomes, frase in VALIOSOS if nomes & palavras), "")


def ultima_mudanca(caminho):
    """A data mais nova entre os arquivos. Pastas não contam: abrir ou copiar já muda a data delas."""
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None or limpeza._e_remoto_em(caminho, montagens):
        return 0.0
    novo = 0.0
    try:
        if not os.path.isdir(caminho):
            return os.lstat(caminho).st_mtime
        for pasta, subpastas, arquivos in os.walk(caminho):
            subpastas[:] = [s for s in subpastas if not limpeza._e_remoto_em(os.path.join(pasta, s), montagens)]
            arquivos = [a for a in arquivos if not limpeza._e_remoto_em(os.path.join(pasta, a), montagens)]
            for n in arquivos:
                try:
                    novo = max(novo, os.lstat(os.path.join(pasta, n)).st_mtime)
                except OSError:
                    pass
        return novo or os.lstat(caminho).st_mtime
    except OSError:
        return 0.0


def serve(caminho, protegidas):
    return (not limpeza.e_remoto(caminho) and not limpeza.tem_montagem(caminho)
            and os.path.isdir(caminho) and not os.path.islink(caminho)
            and not limpeza.e_protegido(caminho, protegidas))


# ---------- Flatpak e Snap: cada programa tem a sua pasta ----------

def flatpaks_instalados():
    """Tudo o que o Flatpak tem, inclusive as peças. None quando ele não respondeu: aí nada pode ser chamado de sobra."""
    if not shutil.which("flatpak"):
        # Dá para tirar só o comando, e no NixOS basta mudar a configuração. Os programas ficam no disco e voltam com ele.
        return {os.path.basename(c) for base in ("/var/lib/flatpak", casa(".local/share/flatpak")) for c in glob.glob(glob.escape(base) + "/app/*")}
    r = rodar(["flatpak", "list", "--columns=application"])
    return {x.strip() for x in r.stdout.splitlines() if x.strip()} if r.returncode == 0 else None


def snaps_instalados(tomada="/run/snapd.socket", guardados="/var/lib/snapd/snaps"):
    if not shutil.which("snap"):
        return set()
    if not os.path.exists(tomada):  # com o serviço parado, o comando espera um tempão e não responde
        try:
            return {n.rsplit("_", 1)[0] for n in os.listdir(guardados) if n.endswith(".snap")}
        except FileNotFoundError:
            return set()
        except OSError:
            return None
    r = rodar(["snap", "list", "--all"])
    if r.returncode != 0:
        return None
    return {x.split()[0] for x in r.stdout.splitlines()[1:] if x.split()}


def de_flatpak(protegidas, tem):
    if tem is None:
        return []
    achadas = []
    for c in limpeza.dentro(casa(".var", "app")):
        ident = os.path.basename(c)
        if ident not in tem and re.fullmatch(r"[A-Za-z_][\w-]*(\.[\w-]+){2,}", ident) and serve(c, protegidas):
            achadas.append(Orfa(FLATPAK, ident, nome_bonito(ident), [c], limpeza.ocupado(c), ultima_mudanca(c), 0.0, alerta(ident)))
    return achadas


def de_snap(protegidas, tem):
    if tem is None:
        return []
    achadas = []
    for c in limpeza.dentro(casa("snap")):
        nome = os.path.basename(c)
        # Só o que tem a cara das pastas do Snap: "common", ou uma por revisão.
        if nome in tem or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", nome) or not serve(c, protegidas):
            continue
        filhos = {os.path.basename(x) for x in limpeza.dentro(c)}
        if filhos and all(f in ("common", "current") or re.fullmatch(r"x?\d+", f) for f in filhos):
            achadas.append(Orfa(SNAP, nome, nome_bonito(nome), [c], limpeza.ocupado(c), ultima_mudanca(c), 0.0, alerta(nome)))
    return achadas


# ---------- programas do sistema: só com a anotação de que saíram ----------

def _linhas(caminho):
    try:
        with (gzip.open if caminho.endswith(".gz") else open)(caminho, "rt", encoding="utf-8", errors="replace") as arq:
            yield from arq
    except (OSError, EOFError):
        return


def _quando(texto, formato):
    try:
        return time.mktime(time.strptime(texto, formato))
    except (ValueError, OverflowError):
        return 0.0


def removidos_deb(padrao="/var/log/dpkg.log*"):
    achados = {}
    for arq in glob.glob(padrao):
        for linha in _linhas(arq):
            if m := re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (?:remove|purge) ([^\s:]+)", linha):
                achados[m[2]] = max(achados.get(m[2], 0.0), _quando(m[1], "%Y-%m-%d %H:%M:%S"))
    # Os que saíram há mais tempo do que os registros guardam: o dpkg ainda lembra deles pelas configurações em /etc.
    for linha in rodar(["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${Package}\n"]).stdout.splitlines():
        estado, _, nome = linha.partition("\t")
        if estado[1:2] == "c" and nome:
            achados.setdefault(nome, fontes.data_instalacao_deb(nome))
    return achados


def removidos_pacman(arquivo="/var/log/pacman.log"):
    achados = {}
    for linha in _linhas(arquivo):
        if m := re.match(r"\[(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d)[^\]]*\] \[ALPM\] removed (\S+) \(", linha):
            achados[m[3]] = _quando(f"{m[1]} {m[2]}", "%Y-%m-%d %H:%M")
    return achados


def removidos_dnf(arquivo="/usr/lib/sysimage/libdnf5/transaction_history.sqlite"):
    if not os.path.isfile(arquivo):
        return {}
    with tempfile.TemporaryDirectory() as t:
        copia = os.path.join(t, "h.sqlite")  # o banco só abre em uma pasta em que dê para escrever
        try:
            for fim in ("", "-wal"):
                if os.path.isfile(arquivo + fim):
                    shutil.copyfile(arquivo + fim, copia + fim)
            banco = sqlite3.connect(copia)
            try:
                return {n: float(q or 0) for n, q in banco.execute(
                    "SELECT p.name, max(t.dt_begin) FROM trans_item i JOIN trans t ON t.id = i.trans_id JOIN rpm r ON r.item_id = i.item_id "
                    "JOIN pkg_name p ON p.id = r.name_id JOIN trans_item_action a ON a.id = i.action_id WHERE a.name = 'Remove' GROUP BY p.name")}
            finally:
                banco.close()
        except (OSError, sqlite3.Error):
            return {}


def removidos_faxina():
    """AppImage e o que foi instalado à mão não têm registro no sistema, só no histórico do Faxina."""
    achados = {}
    for e in historico.ler():
        if e.tipo == historico.REMOCAO and e.titulo.startswith("Removeu "):
            nome = e.titulo.removeprefix("Removeu ").strip()
            if re.fullmatch(r"[\w.+ -]+", nome):
                achados[nome] = max(achados.get(nome, 0.0), e.quando)
    return achados


def do_gerenciador():
    """(removidos, instalados), ou None se não deu para saber o que está instalado."""
    if fontes.base_arch():
        r, removidos = rodar(["pacman", "-Qq"]), removidos_pacman
    elif fontes.base_debian():
        r, removidos = rodar(["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${Package}\n"]), removidos_deb
    elif fontes.base_fedora():
        r, removidos = rodar(["rpm", "-qa", "--qf", "%{NAME}\n"]), removidos_dnf
    else:
        return None
    nomes = set()
    for linha in r.stdout.splitlines():
        estado, tem, nome = linha.partition("\t")
        if not tem:
            nomes.add(linha.strip())
        elif estado[1:2] not in ("c", "n"):
            nomes.add(nome)
    return (removidos(), nomes - {""}) if r.returncode == 0 and nomes else None


def ainda_usado(nome, pacotes, de_apps):
    """Algo que ficou no computador tem o mesmo nome? Uma peça do programa já basta para deixar a pasta quieta."""
    if nome in de_apps or any(p == nome or p.startswith(nome + "-") for p in pacotes):
        return True
    onde = ":".join((os.environ.get("PATH", ""), casa(".local/bin"), casa("bin"), "/usr/local/bin:/usr/bin:/bin:/usr/games:/snap/bin"))
    return shutil.which(nome, path=onde) is not None or bool(glob.glob(f"/opt/{glob.escape(nome)}*"))


def do_sistema(protegidas, apps, erros, flats, snaps):
    sabe = do_gerenciador()
    if sabe is None or erros or flats is None or snaps is None:
        return []
    removidos, pacotes = sabe
    pacotes = {p.casefold() for p in pacotes}
    de_apps = {n for a in apps for n in (*sobras.nomes(a), a.nome.casefold())} | {s.casefold() for s in snaps}
    de_apps |= {p.casefold() for f in flats for p in f.split(".")} | fontes.nomes_do_nix()
    candidatos = {}
    for origem in (removidos, removidos_faxina()):
        for nome, quando in origem.items():
            n = nome.casefold().removesuffix("-stable")
            if len(n) >= 3 and n not in sobras.GENERICOS and "/" not in n and not n.startswith((".", "lib", "faxina")):
                candidatos[n] = max(candidatos.get(n, 0.0), quando)
    pastas = {}

    def juntar(nome, tipo, caminho):
        if nome in candidatos and serve(caminho, protegidas) and caminho not in [c for _, c in pastas.get(nome, [])]:
            pastas.setdefault(nome, []).append((tipo, caminho))

    for onde, tipo in ((".config", sobras.CONFIGURACOES), (".local/share", sobras.DADOS), (".local/state", sobras.DADOS), (".cache", sobras.CACHE)):
        for c in limpeza.dentro(casa(onde)):
            juntar(os.path.basename(c).casefold(), tipo, c)
    for c in limpeza.dentro(casa()):
        if os.path.basename(c).startswith("."):
            juntar(os.path.basename(c)[1:].casefold(), sobras.DADOS, c)
    for nome, lugares in sobras.CONHECIDAS.items():
        for caminho, tipo in lugares:
            juntar(nome, tipo, casa(caminho))
    achadas = []
    for nome, lugares in pastas.items():
        if ainda_usado(nome, pacotes, de_apps):
            continue
        caminhos, saiu = [c for _, c in lugares], candidatos[nome]
        mexido = max(map(ultima_mudanca, caminhos))
        # Mudou depois da remoção: alguém ainda usa, talvez um programa que o Faxina não conhece.
        if not saiu or mexido > saiu + DIA:
            continue
        achadas.append(Orfa(SISTEMA, nome, nome_bonito(nome), caminhos, sum(map(limpeza.ocupado, caminhos)), mexido, saiu, alerta(nome),
                            list(dict.fromkeys(t for t, _ in lugares))))
    return achadas


def procurar():
    protegidas = [*limpeza.sempre_protegidas(), *config.protegidas()]
    apps, erros = fontes.listar_tudo()
    flats, snaps = flatpaks_instalados(), snaps_instalados()
    achadas = de_flatpak(protegidas, flats) + de_snap(protegidas, snaps) + do_sistema(protegidas, apps, erros, flats, snaps)
    return sorted(achadas, key=lambda o: (-o.tamanho, o.nome.casefold()))


def tirar(escolhidas):
    """Manda para a lixeira, depois de conferir tudo de novo. Devolve (saíram, voltas, ficaram)."""
    agora = {(o.tipo, o.id): set(o.pastas) for o in procurar()}
    sairam, voltas, ficaram = [], [], []
    for o in escolhidas:
        for c in o.pastas:
            if limpeza.e_remoto(c):
                ficaram.append(f"{limpeza.curto(c)}: está em uma pasta remota ou na nuvem. O Faxina não apaga arquivos remotos.")
                continue
            if os.path.isdir(c) and not os.path.islink(c) and limpeza.tem_montagem(c):
                ficaram.append(f"{limpeza.curto(c)}: contém outro disco ou pasta montada dentro dela.")
                continue
            if c not in agora.get((o.tipo, o.id), ()):
                ficaram.append(f"{limpeza.curto(c)}: mudou desde a lista. Pode ser que o programa tenha voltado.")
                continue
            try:
                volta = espaco.para_lixeira(c)
            except fontes.Falha as e:
                ficaram.append(f"{limpeza.curto(c)}: {e}")
                continue
            sairam.append(c)
            if volta:
                voltas.append(volta)
    return sairam, voltas, ficaram
