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
TOPO_SHADERS = tuple({p.split("/", 1)[0] for p in CACHE_SHADERS if "/" not in p})


def _casa(*partes):
    return os.path.join(os.path.expanduser("~"), *partes)


def _pasta_cache():
    return os.environ.get("XDG_CACHE_HOME") or _casa(".cache")


def _raizes_steam():
    candidatas = [
        _casa(".local", "share", "Steam"),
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


def _pastas_heronite():
    padrao = os.path.join(_pasta_cache(), "heronite")
    candidatas = [padrao]
    extra = os.environ.get("HERONITE_DATA_DIR", "").strip()
    if extra:
        candidatas.append(os.path.join(extra, ".heronite", "cache"))
    vistas, achadas = set(), []
    for c in candidatas:
        if os.path.isdir(c) and not os.path.islink(c):
            real = os.path.realpath(c)
            if real not in vistas:
                vistas.add(real)
                achadas.append(real)
    return achadas


def _pastas_launchers():
    return {
        "Heroic": [
            _casa(".config", "heroic"),
            _casa(".var", "app", "com.heroicgameslauncher.hgl", "config", "heroic"),
        ],
        "Lutris": [
            os.path.join(_pasta_cache(), "lutris"),
            _casa(".var", "app", "net.lutris.Lutris", "cache", "lutris"),
            _casa(".local", "share", "lutris", "logs"),
        ],
        "Bottles": [
            _casa(".var", "app", "com.usebottles.bottles", "cache"),
            _casa(".local", "share", "bottles", "temp"),
        ],
        "Prism Launcher": [
            _casa(".local", "share", "PrismLauncher", "cache"),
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


def ler_bibliotecas_steam(steam_root):
    """Lê todas as bibliotecas em libraryfolders.vdf.

    Devolve None quando o arquivo existe mas não pode ser lido ou alguma biblioteca não está acessível
    (fail closed para nunca tratar jogos de outro disco como removidos).
    """
    vdf = os.path.join(steam_root, "steamapps", "libraryfolders.vdf")
    if not os.path.exists(vdf):
        padrao = os.path.join(steam_root, "steamapps")
        return [steam_root] if os.path.isdir(padrao) else None
    try:
        with open(vdf, encoding="utf-8", errors="replace") as arq:
            texto = arq.read()
    except OSError:
        return None
    caminhos = [c.replace("\\\\", "\\").replace('\\"', '"') for c in re.findall(r'"path"\s*"([^"]+)"', texto)]
    if not caminhos:
        return None
    vistas, validas = set(), []
    for base in [steam_root, *caminhos]:
        if not os.path.isdir(os.path.join(base, "steamapps")):
            return None  # uma biblioteca ausente ou desmontada impede afirmar que um prefixo é órfão
        real = os.path.realpath(base)
        if real not in vistas:
            vistas.add(real)
            validas.append(real)
    return validas


def appids_instalados(bibliotecas):
    """Conjunto de AppIDs presentes em appmanifest_*.acf nas bibliotecas válidas."""
    instalados = set()
    for lib in bibliotecas:
        for arq_nome in glob.glob(os.path.join(lib, "steamapps", "appmanifest_*.acf")):
            try:
                with open(arq_nome, encoding="utf-8", errors="replace") as arq:
                    conteudo = arq.read()
            except OSError:
                return None
            m = re.search(r'"appid"\s*"(\d+)"', conteudo)
            if m:
                instalados.add(m[1])
    return instalados


def _seguro(caminho, protegidas):
    return (
        os.path.exists(caminho)
        and not os.path.islink(caminho)
        and not os.path.ismount(caminho)
        and not limpeza.tem_montagem(caminho)
        and not limpeza.e_protegido(caminho, protegidas)
    )


def _juntar_subpastas(achados, launcher, base, subpastas, descricao, protegidas, aviso_uso=""):
    for rel in subpastas:
        alvo = os.path.join(base, rel)
        if not _seguro(alvo, protegidas):
            continue
        tam = limpeza.ocupado(alvo)
        if tam <= 0:
            continue
        detalhe = f"{descricao}. {aviso_uso}".strip() if aviso_uso else descricao
        achados.append(limpeza.Item(f"{launcher}: {rel}", detalhe, tam, [alvo], limpeza.curto(alvo)))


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
            ("config/htmlcache", "appcache/httpcache", "depotcache", "logs", "dumps"),
            "Cache ou registros da Steam (recriável)",
            protegidas,
            steam_ativo,
        )
        shaders = os.path.join(steam, "steamapps", "shadercache")
        if os.path.isdir(shaders) and not os.path.islink(shaders):
            for entry in limpeza.dentro(shaders):
                if _seguro(entry, protegidas):
                    tam = limpeza.ocupado(entry)
                    if tam > 0:
                        nome = os.path.basename(entry)
                        detalhe = f"Cache de shaders da Steam (recriável). {steam_ativo}".strip()
                        achados.append(limpeza.Item(f"Steam: shader {nome}", detalhe, tam, [entry], limpeza.curto(entry)))

    heroic_ativo = "Feche o Heroic antes." if limpeza.rodando(("heroic",)) else ""
    for base in _pastas_launchers()["Heroic"]:
        if os.path.isdir(base):
            _juntar_subpastas(
                achados,
                "Heroic",
                base,
                ("Cache", "Code Cache", "GPUCache", "DawnCache", "images-cache", "logs", "Crashpad/reports"),
                "Cache ou registros do Heroic (recriável)",
                protegidas,
                heroic_ativo,
            )

    lutris_ativo = "Feche o Lutris antes." if limpeza.rodando(("lutris",)) else ""
    for base in _pastas_launchers()["Lutris"]:
        if not os.path.isdir(base) or os.path.islink(base):
            continue
        for entry in limpeza.dentro(base):
            if _seguro(entry, protegidas):
                tam = limpeza.ocupado(entry)
                if tam > 0:
                    nome = os.path.basename(entry)
                    detalhe = f"Cache ou registros do Lutris (recriável). {lutris_ativo}".strip()
                    achados.append(limpeza.Item(f"Lutris: {nome}", detalhe, tam, [entry], limpeza.curto(entry)))

    heronite_ativo = "Feche o Heronite antes." if limpeza.rodando(("heronite",)) else ""
    for base in _pastas_heronite():
        for entry in limpeza.dentro(base):
            if _seguro(entry, protegidas):
                tam = limpeza.ocupado(entry)
                if tam > 0:
                    nome = os.path.basename(entry)
                    detalhe = f"Cache do Heronite (recriável). {heronite_ativo}".strip()
                    achados.append(limpeza.Item(f"Heronite: {nome}", detalhe, tam, [entry], limpeza.curto(entry)))

    for nome_extra in ("Bottles", "Prism Launcher"):
        for base in _pastas_launchers()[nome_extra]:
            if os.path.isdir(base) and _seguro(base, protegidas):
                for entry in limpeza.dentro(base):
                    if _seguro(entry, protegidas):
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
        if _seguro(alvo, protegidas):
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
            if not os.path.isdir(compat) or os.path.islink(compat):
                continue
            for entry in limpeza.dentro(compat):
                nome = os.path.basename(entry)
                if not nome.isdigit():
                    continue
                if int(nome) >= APPID_NAO_STEAM or nome in instalados:
                    continue
                real = os.path.realpath(entry)
                if real in vistas or not _seguro(entry, protegidas):
                    continue
                vistas.add(real)
                tam = limpeza.ocupado(entry)
                detalhe = "Prefixo Wine/Proton sem jogo instalado. Pode conter saves. Vai para a lixeira."
                if steam_ativo:
                    detalhe += f" {steam_ativo}"
                achados.append(limpeza.Item(f"Steam: prefixo {nome}", detalhe, tam, [entry], limpeza.curto(entry)))
    return achados
