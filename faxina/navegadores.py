# SPDX-License-Identifier: MIT
"""Histórico, cookies e formulários dos navegadores. Não depende do GTK.

Favoritos, senhas, cartões, endereços e abas abertas nunca são tocados.
"""

import glob
import json
import os
import re
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

from . import config, limpeza, processos
from .fontes import Falha

HISTORICO, COOKIES, FORMULARIOS = "historico", "cookies", "formularios"
TIPOS = (HISTORICO, COOKIES, FORMULARIOS)

# (nome, ícones, nomes dos processos, pastas a partir da pasta pessoal)
MOZILLA = [
    ("Firefox", ("firefox",), ("firefox", "firefox-bin", "firefox-esr"),
     (".mozilla/firefox", ".config/mozilla/firefox", "snap/firefox/common/.mozilla/firefox",
      ".var/app/org.mozilla.firefox/.mozilla/firefox", ".var/app/org.mozilla.firefox/config/mozilla/firefox")),
    ("LibreWolf", ("librewolf",), ("librewolf",), (".librewolf", ".config/librewolf/librewolf", ".var/app/io.gitlab.librewolf-community/.librewolf")),
    ("Zen", ("zen-browser", "zen"), ("zen", "zen-bin", "zen-beta", "zen-twilight"), (".zen", ".config/zen", ".var/app/app.zen_browser.zen/.zen")),
    ("Waterfox", ("waterfox",), ("waterfox", "waterfox-bin"), (".waterfox", ".var/app/net.waterfox.waterfox/.waterfox")),
]
CHROMIUM = [
    ("Google Chrome", ("google-chrome",), ("chrome", "google-chrome"),
     (".config/google-chrome", ".var/app/com.google.Chrome/config/google-chrome")),
    ("Brave", ("brave-browser",), ("brave", "brave-browser"),
     (".config/BraveSoftware/Brave-Browser", ".var/app/com.brave.Browser/config/BraveSoftware/Brave-Browser")),
    ("Chromium", ("chromium",), ("chromium", "chromium-browser", "chrome"),
     (".config/chromium", "snap/chromium/common/chromium", ".var/app/org.chromium.Chromium/config/chromium")),
    ("Microsoft Edge", ("microsoft-edge",), ("msedge", "microsoft-edge"),
     (".config/microsoft-edge", ".var/app/com.microsoft.Edge/config/microsoft-edge")),
    ("Vivaldi", ("vivaldi",), ("vivaldi", "vivaldi-bin"), (".config/vivaldi", ".var/app/com.vivaldi.Vivaldi/config/vivaldi")),
    ("Opera", ("opera",), ("opera",), (".config/opera", ".var/app/com.opera.Opera/config/opera")),
]


@dataclass
class Navegador:
    nome: str
    icones: tuple
    mozilla: bool
    base: str
    perfis: list
    processos: tuple


def perfis(base, mozilla):
    if mozilla:
        return sorted(p for p in glob.glob(base + "/*") + glob.glob(base + "/Profiles/*")
                      if any(os.path.isfile(f"{p}/{n}") for n in ("places.sqlite", "cookies.sqlite")))
    candidatos = [base, base + "/Default", *glob.glob(base + "/Profile *")]
    return sorted(p for p in candidatos if os.path.isfile(p + "/History") or os.path.isfile(p + "/Web Data"))


def listar():
    achados = []
    for familia, mozilla in ((MOZILLA, True), (CHROMIUM, False)):
        for nome, icones, processos, pastas in familia:
            for pasta in pastas:
                base = os.path.join(os.path.expanduser("~"), pasta)
                if os.path.isdir(base) and (ps := perfis(base, mozilla)):
                    origem = " (Flatpak)" if pasta.startswith(".var/") else " (Snap)" if pasta.startswith("snap/") else ""
                    achados.append(Navegador(nome + origem, (*icones, pasta.split("/")[2] if origem == " (Flatpak)" else icones[0]),
                                             mozilla, base, ps, processos))
    return achados


# ---------- onde está cada coisa ----------

def com_auxiliares(caminho):
    return [c for c in (caminho, caminho + "-journal", caminho + "-wal", caminho + "-shm") if os.path.lexists(c)]


def banco(nav, perfil, tipo):
    """Arquivo principal de cada tipo."""
    if nav.mozilla:
        nome = {HISTORICO: "places.sqlite", COOKIES: "cookies.sqlite", FORMULARIOS: "formhistory.sqlite"}[tipo]
    elif tipo == COOKIES:
        nome = "Network/Cookies" if os.path.isfile(perfil + "/Network/Cookies") else "Cookies"
    else:
        nome = {HISTORICO: "History", FORMULARIOS: "Web Data"}[tipo]
    return f"{perfil}/{nome}"


def donos(nav, raiz="/proc"):
    """[(pid, início)] dos processos que estão usando os dados do navegador."""
    arquivos = set()
    for perfil in nav.perfis:
        for tipo in TIPOS:
            try:
                s = os.stat(banco(nav, perfil, tipo))
                arquivos.add((s.st_dev, s.st_ino))
            except OSError:
                pass
    com_arquivo, por_nome = [], {}
    for pid in filter(str.isdigit, os.listdir(raiz)):
        base = f"{raiz}/{pid}"
        try:
            if os.stat(base).st_uid != os.getuid() or int(pid) == os.getpid():
                continue
            with open(base + "/stat", encoding="utf-8", errors="replace") as arq:
                texto = arq.read()
            comm, estado, _, inicio = processos.interpretar_stat(texto)
            if estado in "ZX":
                continue  # já terminou, só falta o sistema recolher
            if processos.nome_do_processo(comm) in nav.processos:
                por_nome[int(pid)] = (inicio, int(texto[texto.rindex(")") + 2:].split()[1]))
            # Compara o arquivo em si: no Flatpak, o caminho visto de dentro é outro.
            for fd in os.listdir(base + "/fd"):
                try:
                    s = os.stat(f"{base}/fd/{fd}")
                except OSError:
                    continue
                if (s.st_dev, s.st_ino) in arquivos:
                    com_arquivo.append((int(pid), inicio))
                    break
        except (OSError, ValueError, IndexError):
            continue
    # Sem arquivo aberto, vale o processo principal, e não as abas que ele criou.
    return com_arquivo or [(p, ini) for p, (ini, pai) in por_nome.items() if pai not in por_nome]


def aberto(nav):
    return bool(donos(nav))


def fechar(nav):
    """Pede para o navegador fechar, como ao encerrar a sessão. Devolve se ele fechou."""
    processos.encerrar(donos(nav), espera=10)
    limite = time.monotonic() + 5
    while (em_uso := aberto(nav)) and time.monotonic() < limite:
        time.sleep(0.3)
    return not em_uso


# ---------- leitura ----------

CONSULTAS = {
    (True, HISTORICO): "select url from moz_places where last_visit_date is not null or visit_count > 0",
    (True, COOKIES): "select host from moz_cookies",
    (True, FORMULARIOS): "select fieldname from moz_formhistory",
    (False, HISTORICO): "select url from urls",
    (False, COOKIES): "select host_key from cookies",
    (False, FORMULARIOS): "select name from autofill",
}


def site(valor, tipo):
    if tipo == HISTORICO:
        try:
            valor = urlsplit(valor).hostname or valor.split(":", 1)[0]
        except ValueError:
            return "Outros"
    if tipo == FORMULARIOS:
        return f"Campo “{valor}”" if valor else "Campo sem nome"
    return valor.lstrip(".").removeprefix("www.") or "Outros"


SEGUNDO_NIVEL = {"com", "org", "net", "gov", "edu", "co", "ac", "mil", "jus", "leg", "mp", "blog", "art", "eco", "app", "dev", "inf", "ind", "adv", "or", "ne", "go"}


def dominio(host):
    """google.com para accounts.google.com, e uol.com.br para www.uol.com.br."""
    host = host.strip().strip(".").lower()
    partes = host.split(".")
    if ":" in host or len(partes) < 3 or re.fullmatch(r"[\d.]+", host):
        return host
    n = 3 if len(partes[-1]) == 2 and partes[-2] in SEGUNDO_NIVEL else 2
    return ".".join(partes[-n:])


def sites_com_cookies(navs):
    """[(domínio, visitas)], dos mais visitados para os menos."""
    visitas, com_cookie = Counter(), set()
    for nav in navs:
        com_cookie.update(dominio(s) for s, _ in detalhes(nav, COOKIES))
        for s, n in detalhes(nav, HISTORICO):
            visitas[dominio(s)] += n
    return sorted(((s, visitas[s]) for s in com_cookie if s and s != "outros"), key=lambda x: (-x[1], x[0]))


def detalhes(nav, tipo, mantidos=()):
    """[(site ou campo, quantidade)], do maior para o menor. Só leitura. Os cookies de `mantidos` ficam de fora."""
    soma = Counter()
    for perfil in nav.perfis:
        caminho = banco(nav, perfil, tipo)
        if not os.path.isfile(caminho):
            continue
        try:
            con = sqlite3.connect(f"file:{quote(caminho)}?mode=ro&immutable=1", uri=True)
            try:
                soma.update(site(v or "", tipo) for (v,) in con.execute(CONSULTAS[nav.mozilla, tipo]))
            finally:
                con.close()
        except sqlite3.Error:
            continue  # formato desconhecido: aparece como vazio e não é oferecido
    if tipo == COOKIES and mantidos:
        soma = Counter({s: n for s, n in soma.items() if dominio(s) not in mantidos})
    return sorted(soma.items(), key=lambda x: (-x[1], x[0]))


def contar(nav, mantidos=()):
    return {t: sum(n for _, n in detalhes(nav, t, mantidos)) for t in TIPOS}


# ---------- limpeza ----------

def tabelas(con):
    return {n for (n,) in con.execute("select name from sqlite_master where type = 'table'")}


def colunas(con, tabela):
    return {c[1] for c in con.execute(f"pragma table_info({tabela})")}


def executar(caminho, fazer):
    """Altera um banco em uma transação só: ou tudo muda, ou nada."""
    con = sqlite3.connect(caminho, timeout=2, isolation_level=None)
    try:
        con.execute("pragma secure_delete = on")
        con.execute("pragma foreign_keys = on")
        con.execute("begin exclusive")
        try:
            fazer(con)
            con.execute("commit")
        except BaseException:
            con.execute("rollback")
            raise
        try:
            con.execute("vacuum")
        except sqlite3.Error:
            pass  # só compacta
    finally:
        con.close()


def historico_mozilla(con):
    """O Firefox guarda histórico e favoritos juntos: sai só o que não é favorito."""
    t = tabelas(con)
    if not {"moz_places", "moz_bookmarks", "moz_historyvisits"} <= t:
        raise Falha("Esta versão do navegador usa um formato que o Faxina não conhece.")
    con.execute("delete from moz_historyvisits")
    if "moz_inputhistory" in t:
        con.execute("delete from moz_inputhistory")
    manter = "select fk from moz_bookmarks where fk is not null"
    if "moz_keywords" in t:
        manter += " union select place_id from moz_keywords where place_id is not null"
    if "moz_annos" in t:
        con.execute(f"delete from moz_annos where place_id not in ({manter})")
    con.execute(f"delete from moz_places where id not in ({manter})")
    ajustes = ["visit_count = 0", "last_visit_date = null", "frecency = -1"]
    if "recalc_frecency" in colunas(con, "moz_places"):
        ajustes.append("recalc_frecency = 1")
    con.execute("update moz_places set " + ", ".join(ajustes))
    if "moz_origins" in t and "origin_id" in colunas(con, "moz_places"):
        con.execute("delete from moz_origins where id not in (select origin_id from moz_places where origin_id is not null)")


def maquina(endereco):
    try:
        return urlsplit(endereco).hostname or ""
    except ValueError:
        return ""


def favoritos_chromium(perfil):
    """Endereços guardados nos favoritos, que mantêm o ícone. None se o arquivo não puder ser lido."""
    achados = set()

    def andar(no):
        if isinstance(no, dict):
            if isinstance(no.get("url"), str):
                achados.add(no["url"])
            for v in no.values():
                andar(v)
        elif isinstance(no, list):
            for v in no:
                andar(v)
    for nome in ("Bookmarks", "AccountBookmarks"):
        try:
            with open(f"{perfil}/{nome}", encoding="utf-8") as arq:
                andar(json.load(arq).get("roots"))
        except FileNotFoundError:
            continue
        except (OSError, ValueError, AttributeError):
            return None
    return achados


def favoritos_mozilla(perfil):
    con = sqlite3.connect(f"file:{quote(perfil)}/places.sqlite?mode=ro", uri=True)
    try:
        return {u for (u,) in con.execute("select p.url from moz_places p join moz_bookmarks b on b.fk = p.id") if u}
    finally:
        con.close()


def icones_dos_sites(mozilla, manter):
    """Os ícones guardam o endereço de cada página visitada. Ficam só os dos favoritos."""
    maquinas = {maquina(u) for u in manter}

    def fazer(con):
        t = tabelas(con)
        if mozilla and {"moz_pages_w_icons", "moz_icons_to_pages", "moz_icons"} <= t:
            for i, url in con.execute("select id, page_url from moz_pages_w_icons").fetchall():
                if url not in manter:
                    con.execute("delete from moz_icons_to_pages where page_id = ?", (i,))
                    con.execute("delete from moz_pages_w_icons where id = ?", (i,))
            for i, url in con.execute("select id, icon_url from moz_icons where id not in (select icon_id from moz_icons_to_pages)").fetchall():
                if maquina(url or "") not in maquinas:
                    con.execute("delete from moz_icons where id = ?", (i,))
        elif not mozilla and {"icon_mapping", "favicons", "favicon_bitmaps"} <= t:
            for i, url in con.execute("select id, page_url from icon_mapping").fetchall():
                if url not in manter:
                    con.execute("delete from icon_mapping where id = ?", (i,))
            con.execute("delete from favicons where id not in (select icon_id from icon_mapping)")
            con.execute("delete from favicon_bitmaps where icon_id not in (select id from favicons)")
        else:
            raise Falha("O histórico saiu, mas os ícones dos sites ficaram: esta versão do navegador usa um formato que o Faxina não conhece.")
    return fazer


def limpar_icones(nav, perfil):
    caminho = f"{perfil}/{'favicons.sqlite' if nav.mozilla else 'Favicons'}"
    if os.path.isfile(caminho):
        manter = favoritos_mozilla(perfil) if nav.mozilla else favoritos_chromium(perfil)
        if manter is None:
            raise Falha("O histórico saiu, mas os ícones dos sites ficaram: não consegui ler os favoritos para preservar os deles.")
        executar(caminho, icones_dos_sites(nav.mozilla, manter))


def formularios_chromium(con):
    if "autofill" not in tabelas(con):
        raise Falha("Esta versão do navegador usa um formato que o Faxina não conhece.")
    con.execute("delete from autofill")


def cookies_menos(mozilla, mantidos):
    """Apaga os cookies linha por linha, menos os dos sites escolhidos."""
    tabela, coluna = ("moz_cookies", "host") if mozilla else ("cookies", "host_key")

    def fazer(con):
        if tabela not in tabelas(con) or coluna not in colunas(con, tabela):
            raise Falha("Esta versão do navegador usa um formato que o Faxina não conhece.")
        for (host,) in con.execute(f"select distinct {coluna} from {tabela}").fetchall():
            if dominio(host or "") not in mantidos:
                con.execute(f"delete from {tabela} where {coluna} is ?", (host,))
    return fazer


def limpar(nav, tipos, mantidos=None):
    """`mantidos` são os sites que a revisão mostrou como mantidos."""
    mantidos = config.cookies_mantidos() if mantidos is None else mantidos
    if aberto(nav):
        raise Falha(f"O {nav.nome} está aberto. Feche e tente de novo.")
    protegidas = config.protegidas()
    if any(limpeza.e_protegido(p, protegidas) for p in nav.perfis):
        raise Falha(f"Os dados do {nav.nome} estão em uma pasta protegida nas Preferências.")
    for perfil in nav.perfis:
        for tipo in tipos:
            caminho = banco(nav, perfil, tipo)
            if not os.path.isfile(caminho):
                continue
            try:
                if nav.mozilla and tipo == HISTORICO:
                    executar(caminho, historico_mozilla)
                elif not nav.mozilla and tipo == FORMULARIOS:
                    # O mesmo arquivo guarda cartões e endereços, então não pode ser apagado.
                    executar(caminho, formularios_chromium)
                elif tipo == COOKIES and mantidos:
                    executar(caminho, cookies_menos(nav.mozilla, mantidos))
                else:
                    # Arquivos só desse tipo de dado: o navegador cria outros vazios.
                    extras = ["Visited Links", "Top Sites", "Shortcuts", "Network Action Predictor", "DIPS"] if tipo == HISTORICO else []
                    for c in [caminho, *(f"{perfil}/{n}" for n in extras)]:
                        if not all([limpeza.apagar(x) for x in com_auxiliares(c)]):
                            raise Falha(f"Não consegui apagar {limpeza.curto(c)}.")
                if tipo == HISTORICO:
                    limpar_icones(nav, perfil)
            except sqlite3.Error as e:
                raise Falha(f"O {nav.nome} não deixou alterar os dados: {e}") from e
