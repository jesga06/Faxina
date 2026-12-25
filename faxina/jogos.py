# SPDX-License-Identifier: MIT
"""Encontra caches recriáveis e prefixos órfãos de jogos no Linux. Não depende do GTK."""

import glob
import os
import re

from . import config, limpeza

APPID_NAO_STEAM = 2**31
# Caches de shader tratados aqui ficam fora de limpeza.itens("cache") para evitar contagem dupla.
CACHE_SHADERS = (
    "mesa_shader_cache",
    "mesa_shader_cache_db",
    "radv_builtin_shaders",
    "vulkan_shader_cache",
    "nvidia/GLCache",
    "AMD/VkCache",
)
TOPO_SHADERS = tuple(dict.fromkeys(p.split("/", 1)[0] for p in CACHE_SHADERS))
SHADERS_DIRETOS = {p for p in CACHE_SHADERS if "/" not in p}
SHADERS_ANINHADOS = {}
for _p in CACHE_SHADERS:
    if "/" in _p:
        _pai, _filho = _p.split("/", 1)
        SHADERS_ANINHADOS.setdefault(_pai, []).append(_filho)

LUTRIS_CACHE_PERMITIDOS = ("banners", "coverart", "shaders", "logs", "cache")


def _casa(*partes):
    return os.path.join(os.path.expanduser("~"), *partes)


def _pasta_cache():
    return os.environ.get("XDG_CACHE_HOME") or _casa(".cache")


def _pasta_config():
    return os.environ.get("XDG_CONFIG_HOME") or _casa(".config")


def _pasta_dados():
    return os.environ.get("XDG_DATA_HOME") or _casa(".local", "share")


def _sem_symlink_no_caminho(caminho, raiz=None):
    """Verdadeiro se nenhum componente de `raiz` até `caminho` (inclusive) for symlink."""
    alvo = os.path.abspath(caminho)
    if raiz is None:
        return not os.path.islink(alvo)
    base = os.path.abspath(raiz)
    try:
        rel = os.path.relpath(alvo, base)
    except ValueError:
        return False
    if rel == ".." or rel.startswith(".." + os.sep):
        return False
    atual = base
    if os.path.islink(atual):
        return False
    if rel == ".":
        return True
    for parte in rel.split(os.sep):
        atual = os.path.join(atual, parte)
        if os.path.islink(atual):
            return False
    return True


def _raiz_usuario(caminho):
    alvo = os.path.abspath(caminho)
    for raiz in (_pasta_cache(), _pasta_config(), _pasta_dados(), _casa()):
        base = os.path.abspath(raiz)
        if alvo == base or alvo.startswith(base + os.sep):
            return base
    return alvo


def e_cache_jogo(caminho):
    """Verdadeiro se `caminho` é um cache de jogo/shader tratado aqui (só no topo de XDG_CACHE_HOME)."""
    cache_home = os.path.abspath(_pasta_cache())
    alvo = os.path.abspath(caminho)
    if os.path.dirname(alvo) == cache_home:
        return os.path.basename(alvo) in (*SHADERS_DIRETOS, "heronite", "lutris")
    aninhados = {os.path.normpath(os.path.join(cache_home, p)) for p in CACHE_SHADERS if "/" in p}
    return alvo in aninhados


def _raizes_steam():
    candidatas = [
        os.path.join(_pasta_dados(), "Steam"),
        _casa(".steam", "steam"),
        _casa(".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam"),
    ]
    vistas, achadas = set(), []
    for c in candidatas:
        if os.path.isdir(c):
            real = os.path.realpath(c)
            if real not in vistas:
                vistas.add(real)
                achadas.append(real)
    return achadas


def _pastas_heronite_com_raiz():
    cache_home = _pasta_cache()
    candidatas = [(os.path.join(cache_home, "heronite"), cache_home)]
    extra = os.environ.get("HERONITE_DATA_DIR", "").strip()
    if extra and os.path.isabs(extra):
        candidatas.append((os.path.join(extra, ".heronite", "cache"), extra))
    vistas, achadas = set(), []
    for c, raiz in candidatas:
        if _sem_symlink_no_caminho(c, raiz) and os.path.isdir(c):
            real = os.path.realpath(c)
            if real not in vistas:
                vistas.add(real)
                achadas.append((c, raiz))
    return achadas


def _pastas_heronite():
    return [c for c, _ in _pastas_heronite_com_raiz()]


def _pastas_launchers():
    return {
        "Heroic": [
            os.path.join(_pasta_config(), "heroic"),
            _casa(".var", "app", "com.heroicgameslauncher.hgl", "config", "heroic"),
        ],
        "Lutris": [
            os.path.join(_pasta_cache(), "lutris"),
            _casa(".var", "app", "net.lutris.Lutris", "cache", "lutris"),
            os.path.join(_pasta_dados(), "lutris", "logs"),
        ],
        "Bottles": [
            _casa(".var", "app", "com.usebottles.bottles", "cache"),
            os.path.join(_pasta_dados(), "bottles", "temp"),
        ],
        "Prism Launcher": [
            os.path.join(_pasta_dados(), "PrismLauncher", "cache"),
            _casa(".var", "app", "org.prismlauncher.PrismLauncher", "data", "PrismLauncher", "cache"),
        ],
    }


def detectado():
    """Verdadeiro quando há ao menos um launcher ou cache de jogo presente."""
    if _raizes_steam() or _pastas_heronite():
        return True
    for pastas in _pastas_launchers().values():
        if any(os.path.isdir(p) for p in pastas):
            return True
    cache = _pasta_cache()
    return any(os.path.exists(os.path.join(cache, p)) for p in CACHE_SHADERS)


def _sem_comentarios_vdf(texto):
    """Remove comentários // fora de strings entre aspas."""
    return re.sub(
        r'"(?:\\.|[^"\\])*"|//[^\n]*',
        lambda m: m[0] if m[0].startswith('"') else "",
        texto,
    )


def _desescapar_vdf(valor):
    return re.sub(r'\\(["\\])', r"\1", valor)


def ler_bibliotecas_steam(steam_root):
    """Lê todas as bibliotecas em libraryfolders.vdf.

    Devolve None quando o arquivo existe mas não pode ser lido ou alguma biblioteca não está acessível
    (fail closed para nunca tratar jogos de outro disco como removidos).
    """
    vdf = os.path.join(steam_root, "steamapps", "libraryfolders.vdf")
    if not os.path.lexists(vdf):
        padrao = os.path.join(steam_root, "steamapps")
        if not _sem_symlink_no_caminho(padrao, steam_root) or not os.path.isdir(padrao):
            return None
        return [steam_root]
    if not _sem_symlink_no_caminho(vdf, steam_root):
        return None
    try:
        with open(vdf, encoding="utf-8", errors="replace") as arq:
            texto = arq.read()
    except OSError:
        return None
    texto_limpo = _sem_comentarios_vdf(texto)
    caminhos = [
        _desescapar_vdf(m)
        for m in re.findall(r'"path"\s*"((?:\\.|[^"\\])*)"', texto_limpo, re.IGNORECASE)
    ]
    if not caminhos:
        return None
    vistas, validas = set(), []
    for base in [steam_root, *caminhos]:
        if not base or not os.path.isabs(base):
            return None
        steamapps = os.path.join(base, "steamapps")
        if not _sem_symlink_no_caminho(steamapps, base) or not os.path.isdir(steamapps):
            return None  # uma biblioteca ausente ou desmontada impede afirmar que um prefixo é órfão
        real = os.path.realpath(base)
        if real not in vistas:
            vistas.add(real)
            validas.append(real)
    return validas


def appids_instalados(bibliotecas):
    """Conjunto de AppIDs normalizados presentes em appmanifest_*.acf nas bibliotecas válidas."""
    instalados = set()
    for lib in bibliotecas:
        steamapps = os.path.join(lib, "steamapps")
        if not _sem_symlink_no_caminho(steamapps, lib):
            return None
        for arq_nome in glob.glob(os.path.join(steamapps, "appmanifest_*.acf")):
            if not _sem_symlink_no_caminho(arq_nome, lib):
                return None
            try:
                with open(arq_nome, encoding="utf-8", errors="replace") as arq:
                    conteudo = arq.read()
            except OSError:
                return None
            m = re.search(r'"appid"\s*"(\d+)"', conteudo, re.IGNORECASE)
            if not m:
                return None  # manifesto vazio/corrompido: fail closed
            instalados.add(str(int(m[1])))
    return instalados


def _seguro(caminho, protegidas, raiz=None):
    return (
        _sem_symlink_no_caminho(caminho, raiz)
        and os.path.exists(caminho)
        and not os.path.islink(caminho)
        and not os.path.ismount(caminho)
        and not limpeza.tem_montagem(caminho)
        and not limpeza.e_protegido(caminho, protegidas)
    )


def _juntar_subpastas(achados, launcher, base, subpastas, descricao, protegidas, aviso_uso="", processos=(), raiz=None):
    raiz_check = raiz if raiz is not None else _raiz_usuario(base)
    dados = ("processos", processos) if processos else ()
    for rel in subpastas:
        alvo = os.path.join(base, rel)
        if not _seguro(alvo, protegidas, raiz_check):
            continue
        tam = limpeza.ocupado(alvo)
        if tam <= 0:
            continue
        detalhe = f"{descricao}. {aviso_uso}".strip() if aviso_uso else descricao
        achados.append(limpeza.Item(f"{launcher}: {rel}", detalhe, tam, [alvo], limpeza.curto(alvo), dados=dados))


def itens_cache():
    """Caches recriáveis e logs de launchers e shaders de GPU."""
    achados = []
    protegidas = [*limpeza.sempre_protegidas(), *config.protegidas()]

    steam_ativo = "Feche a Steam antes." if limpeza.rodando(("steam",)) else ""
    for steam in _raizes_steam():
        _juntar_subpastas(
            achados,
            "Steam",
            steam,
            ("config/htmlcache", "appcache/httpcache", "logs", "dumps"),
            "Cache ou registros da Steam (recriável)",
            protegidas,
            steam_ativo,
            ("steam",),
            steam,
        )
        shaders = os.path.join(steam, "steamapps", "shadercache")
        if _sem_symlink_no_caminho(shaders, steam) and os.path.isdir(shaders):
            for entry in limpeza.dentro(shaders):
                if _seguro(entry, protegidas, steam):
                    tam = limpeza.ocupado(entry)
                    if tam > 0:
                        nome = os.path.basename(entry)
                        detalhe = f"Cache de shaders da Steam (recriável). {steam_ativo}".strip()
                        achados.append(
                            limpeza.Item(
                                f"Steam: shader {nome}",
                                detalhe,
                                tam,
                                [entry],
                                limpeza.curto(entry),
                                dados=("processos", ("steam",)),
                            )
                        )

    heroic_ativo = "Feche o Heroic antes." if limpeza.rodando(("heroic",)) else ""
    for base in _pastas_launchers()["Heroic"]:
        raiz = _raiz_usuario(base)
        if _sem_symlink_no_caminho(base, raiz) and os.path.isdir(base):
            _juntar_subpastas(
                achados,
                "Heroic",
                base,
                ("Cache", "Code Cache", "GPUCache", "DawnCache", "images-cache", "logs", "Crashpad/reports"),
                "Cache ou registros do Heroic (recriável)",
                protegidas,
                heroic_ativo,
                ("heroic",),
                raiz,
            )

    lutris_ativo = "Feche o Lutris antes." if limpeza.rodando(("lutris",)) else ""
    lutris_bases = _pastas_launchers()["Lutris"]
    for base in lutris_bases:
        raiz = _raiz_usuario(base)
        if not _sem_symlink_no_caminho(base, raiz) or not os.path.isdir(base):
            continue
        if os.path.basename(base) == "logs":
            for entry in limpeza.dentro(base):
                if _seguro(entry, protegidas, raiz):
                    tam = limpeza.ocupado(entry)
                    if tam > 0:
                        nome = os.path.basename(entry)
                        detalhe = f"Cache ou registros do Lutris (recriável). {lutris_ativo}".strip()
                        achados.append(
                            limpeza.Item(
                                f"Lutris: {nome}",
                                detalhe,
                                tam,
                                [entry],
                                limpeza.curto(entry),
                                dados=("processos", ("lutris",)),
                            )
                        )
        else:
            _juntar_subpastas(
                achados,
                "Lutris",
                base,
                LUTRIS_CACHE_PERMITIDOS,
                "Cache ou registros do Lutris (recriável)",
                protegidas,
                lutris_ativo,
                ("lutris",),
                raiz,
            )

    heronite_ativo = "Feche o Heronite antes." if limpeza.rodando(("heronite",)) else ""
    for base, raiz in _pastas_heronite_com_raiz():
        for entry in limpeza.dentro(base):
            if _seguro(entry, protegidas, raiz):
                tam = limpeza.ocupado(entry)
                if tam > 0:
                    nome = os.path.basename(entry)
                    detalhe = f"Cache do Heronite (recriável). {heronite_ativo}".strip()
                    achados.append(
                        limpeza.Item(
                            f"Heronite: {nome}",
                            detalhe,
                            tam,
                            [entry],
                            limpeza.curto(entry),
                            dados=("processos", ("heronite",)),
                        )
                    )

    for nome_extra in ("Bottles", "Prism Launcher"):
        for base in _pastas_launchers()[nome_extra]:
            raiz = _raiz_usuario(base)
            if os.path.isdir(base) and _seguro(base, protegidas, raiz):
                for entry in limpeza.dentro(base):
                    if _seguro(entry, protegidas, raiz):
                        tam = limpeza.ocupado(entry)
                        if tam > 0:
                            achados.append(
                                limpeza.Item(
                                    f"{nome_extra}: {os.path.basename(entry)}",
                                    f"Cache do {nome_extra} (recriável)",
                                    tam,
                                    [entry],
                                    limpeza.curto(entry),
                                )
                            )

    cache_home = _pasta_cache()
    for rel in CACHE_SHADERS:
        alvo = os.path.join(cache_home, rel)
        if _seguro(alvo, protegidas, cache_home):
            tam = limpeza.ocupado(alvo)
            if tam > 0:
                achados.append(
                    limpeza.Item(
                        f"Shaders GPU: {rel}",
                        "Cache de compilação de shaders (recriável)",
                        tam,
                        [alvo],
                        limpeza.curto(alvo),
                    )
                )

    return achados


def itens_prefixos_orfaos():
    """Prefixos Wine/Proton da Steam sem appmanifest correspondente. Sempre enviados à Lixeira."""
    achados = []
    vistas = set()
    protegidas = [*limpeza.sempre_protegidas(), *config.protegidas()]
    steam_ativo = "Feche a Steam antes." if limpeza.rodando(("steam",)) else ""

    for steam in _raizes_steam():
        bibliotecas = ler_bibliotecas_steam(steam)
        if not bibliotecas:
            continue
        instalados = appids_instalados(bibliotecas)
        if instalados is None:
            continue
        for lib in bibliotecas:
            compat = os.path.join(lib, "steamapps", "compatdata")
            if not _sem_symlink_no_caminho(compat, lib) or not os.path.isdir(compat):
                continue
            for entry in limpeza.dentro(compat):
                nome = os.path.basename(entry)
                if not nome.isdigit():
                    continue
                numero = int(nome)
                if numero == 0 or numero >= APPID_NAO_STEAM:
                    continue
                appid = str(numero)
                if appid in instalados:
                    continue
                if not _seguro(entry, protegidas, lib) or not os.path.isdir(entry):
                    continue
                real = os.path.realpath(entry)
                if real in vistas:
                    continue
                tam = limpeza.ocupado(entry)
                if tam <= 0:
                    continue
                vistas.add(real)
                detalhe = "Prefixo Wine/Proton sem jogo instalado. Pode conter saves. Vai para a lixeira."
                if steam_ativo:
                    detalhe += f" {steam_ativo}"
                achados.append(
                    limpeza.Item(
                        f"Steam: prefixo {appid}",
                        detalhe,
                        tam,
                        [entry],
                        limpeza.curto(entry),
                        dados=("processos", ("steam",)),
                    )
                )
    return achados
