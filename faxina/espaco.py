# SPDX-License-Identifier: MIT
"""Mostra o que ocupa o disco. Só lê, exceto por mandar um arquivo escolhido para a lixeira."""

import hashlib
import os
import re
import shutil
import stat
import time
from dataclasses import dataclass, field
from urllib.parse import unquote

from . import arch, config, limpeza
from .fontes import Falha, e_appimage, resumo_erro, rodar

GRANDE = 100 * 10**6
ANTIGO = 180 * 86400
CATEGORIAS = [("VIDEOS", "Vídeos"), ("PICTURES", "Imagens"), ("MUSIC", "Músicas"), ("DOWNLOAD", "Downloads")]


@dataclass
class Arquivo:
    caminho: str
    tamanho: int
    detalhe: str
    original: str = ""  # se for uma cópia idêntica, a que fica
    instalado: bool = False  # instalador de um programa que já está aqui


@dataclass
class Retrato:
    total: int = 0
    livre: int = 0
    partes: list = field(default_factory=list)  # (nome, bytes)
    pastas: list = field(default_factory=list)  # (nome, caminho, bytes)
    grandes: list = field(default_factory=list)
    esquecidos: list = field(default_factory=list)


def casa():
    return os.path.expanduser("~")


def pastas_do_usuario(padrao=None):
    """Vídeos, Downloads etc., nos nomes que o sistema usa."""
    padrao = padrao or {"VIDEOS": "Vídeos", "PICTURES": "Imagens", "MUSIC": "Músicas", "DOWNLOAD": "Downloads"}
    achadas = {k: os.path.join(casa(), v) for k, v in padrao.items()}
    arquivo = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(casa(), ".config"), "user-dirs.dirs")
    try:
        with open(arquivo, encoding="utf-8") as arq:
            for m in re.finditer(r'^XDG_(\w+)_DIR="([^"]+)"', arq.read(), re.M):
                if m[1] in achadas:
                    achadas[m[1]] = m[2].replace("$HOME", casa())
    except OSError:
        pass
    return achadas


def percorrer(pasta, aparelho, vistos, grandes=None, montagens=None, *, pular=(), parar=None):
    """Soma o espaço de uma pasta, sem seguir links nem entrar em outros discos ou remotos."""
    pasta = os.path.normpath(pasta)
    pular_norm = {os.path.normpath(p) for p in pular} if pular else ()
    if montagens is None:
        montagens = limpeza._ler_montagens_ou_none()
    if montagens is None or limpeza._e_remoto_em(pasta, montagens):
        return 0
    total, fila = 0, [pasta]
    while fila:
        if parar and parar():
            raise InterruptedError
        try:
            entradas = list(os.scandir(fila.pop()))
        except OSError:
            continue
        for e in entradas:
            if pular_norm and os.path.normpath(e.path) in pular_norm:
                continue
            try:
                s = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if s.st_dev != aparelho:
                continue
            eh_pasta = stat.S_ISDIR(s.st_mode)
            if eh_pasta and limpeza._e_remoto_em(e.path, montagens):
                continue
            if s.st_nlink > 1 and not eh_pasta:
                if s.st_ino in vistos:
                    continue
                vistos.add(s.st_ino)
            tamanho = s.st_blocks * 512
            total += tamanho
            if eh_pasta:
                fila.append(e.path)
            elif grandes is not None and stat.S_ISREG(s.st_mode) and tamanho >= GRANDE:
                grandes.append((e.path, tamanho))
    return total


@dataclass(frozen=True)
class Disco:
    pasta: str
    aparelho: int
    leitura: bool
    total: int
    usado: int
    livre: int


def discos():
    """Consulta a capacidade sem percorrer arquivos. Montagens do mesmo volume compartilham espaço."""
    achados, vistos = [], set()
    m_remotos = limpeza._ler_montagens_ou_none()
    if m_remotos is None:
        return []
    for origem, pasta, leitura in sorted(limpeza.montagens(), key=lambda m: (len(m[1]), m[1])):
        if not limpeza.disco_local(origem, pasta) or origem in vistos or limpeza._e_remoto_em(pasta, m_remotos):
            continue
        try:
            aparelho = os.stat(pasta).st_dev
            uso = shutil.disk_usage(pasta)
        except OSError:
            continue
        vistos.add(origem)
        achados.append(Disco(pasta, aparelho, leitura, uso.total, uso.used, uso.free))
    return achados


def analisar_disco(disco, parar=None):
    """Só leitura. Não mistura o resultado com a análise da pasta pessoal."""
    base = os.path.normpath(disco.pasta)
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None or limpeza._e_remoto_em(base, montagens):
        raise OSError
    montadas = {os.path.normpath(p) for _, p, _ in limpeza.montagens()}
    if base not in montadas or os.stat(base).st_dev != disco.aparelho:
        raise OSError
    vistos, grandes = set(), []
    r = Retrato(disco.total, disco.livre)
    with os.scandir(base) as entradas:
        for e in entradas:
            if parar and parar():
                raise InterruptedError
            if e.path in montadas or e.is_symlink() or e.name.startswith("."):
                continue
            try:
                s = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if s.st_dev != disco.aparelho:
                continue
            if stat.S_ISDIR(s.st_mode):
                if limpeza._e_remoto_em(e.path, montagens):
                    continue
                n = percorrer(e.path, disco.aparelho, vistos, grandes, montagens, pular=montadas, parar=parar)
                r.pastas.append((e.name, e.path, n))
            elif stat.S_ISREG(s.st_mode) and s.st_blocks * 512 >= GRANDE and s.st_ino not in vistos:
                vistos.add(s.st_ino)
                grandes.append((e.path, s.st_blocks * 512))
    if os.stat(base).st_dev != disco.aparelho or base not in {os.path.normpath(p) for _, p, _ in limpeza.montagens()}:
        raise OSError
    r.pastas.sort(key=lambda p: -p[2])
    r.grandes = [Arquivo(c, t, os.path.dirname(c)) for c, t in sorted(grandes, key=lambda g: -g[1])[:100]]
    return r


def ha_quanto(segundos):
    meses = int(segundos // (30 * 86400))
    if meses >= 24:
        return f"há {meses // 12} anos"
    return f"há {meses} meses" if meses > 1 else "há 1 mês" if meses else "há poucos dias"


def resumo_do_arquivo(caminho, limite=None):
    h = hashlib.sha256()
    with open(caminho, "rb") as arq:
        while pedaco := arq.read(min(limite or 2**20, 2**20)):
            h.update(pedaco)
            if limite:
                break
    return h.digest()


def repetidos(arquivos):
    """{cópia: original} entre arquivos de conteúdo idêntico. Fica o de nome mais curto."""
    por_tamanho, achados = {}, {}
    for caminho, bytes_ in arquivos:
        if bytes_ >= 10**6:
            por_tamanho.setdefault(bytes_, []).append(caminho)
    for grupo in por_tamanho.values():
        if len(grupo) < 2:
            continue
        # Compara o começo antes de ler tudo.
        for limite in (2**20, None):
            iguais = {}
            for c in grupo:
                try:
                    iguais.setdefault(resumo_do_arquivo(c, limite), []).append(c)
                except OSError:
                    pass
            grupo = [c for g in iguais.values() if len(g) > 1 for c in g]
        for g in iguais.values():
            original, *copias = sorted(g, key=lambda c: (len(os.path.basename(c)), c))
            achados.update({c: original for c in copias})
    return achados


def deb_instalado(caminho):
    """Só vale se a versão instalada for a mesma ou mais nova: o arquivo pode ser justamente a atualização."""
    r = rodar(["/usr/bin/dpkg-deb", "-f", caminho, "Package", "Version"])
    campos = dict(x.split(": ", 1) for x in r.stdout.splitlines() if ": " in x)
    pacote, versao = campos.get("Package", ""), campos.get("Version", "")
    if r.returncode != 0 or not re.fullmatch(r"[a-z0-9][a-z0-9.+-]+", pacote):
        return False
    r = rodar(["dpkg-query", "-W", "-f=${db:Status-Status} ${Version}\n", pacote])
    tem = [x.split()[1] for x in r.stdout.splitlines() if x.startswith("installed ")]
    return r.returncode == 0 and any(rodar(["dpkg", "--compare-versions", v, "ge", versao]).returncode == 0 for v in tem)


def _comparar_segmento_rpm(a, b):
    """Compara versões RPM sem epoch seguindo as regras de rpmvercmp (~, ^, números e letras)."""
    i, j, na, nb = 0, 0, len(a), len(b)
    while i < na or j < nb:
        while i < na and not a[i].isalnum() and a[i] not in "~^":
            i += 1
        while j < nb and not b[j].isalnum() and b[j] not in "~^":
            j += 1
        if (i < na and a[i] == "~") or (j < nb and b[j] == "~"):
            if i >= na or a[i] != "~":
                return 1
            if j >= nb or b[j] != "~":
                return -1
            i += 1
            j += 1
            continue
        if (i < na and a[i] == "^") or (j < nb and b[j] == "^"):
            if i >= na:
                return -1
            if j >= nb:
                return 1
            if a[i] != "^":
                return 1
            if b[j] != "^":
                return -1
            i += 1
            j += 1
            continue
        if i >= na or j >= nb:
            break
        eh_num = a[i].isdigit()
        si, sj = i, j
        while i < na and a[i].isalnum() and a[i].isdigit() == eh_num:
            i += 1
        while j < nb and b[j].isalnum() and b[j].isdigit() == eh_num:
            j += 1
        pa, pb = a[si:i], b[sj:j]
        if not pb:
            return 1 if eh_num else -1
        if eh_num:
            pa, pb = pa.lstrip("0") or "0", pb.lstrip("0") or "0"
            if len(pa) != len(pb):
                return 1 if len(pa) > len(pb) else -1
        if pa != pb:
            return 1 if pa > pb else -1
    if i >= na and j >= nb:
        return 0
    return 1 if i < na else -1


def comparar_evr(a, b):
    """Devolve -1, 0 ou 1 comparando duas strings [epoch:]versao[-release] do RPM."""
    def separar(evr):
        epoch, resto = evr.split(":", 1) if ":" in evr else ("0", evr)
        versao, rel = resto.rsplit("-", 1) if "-" in resto else (resto, "")
        return (int(epoch) if epoch.isdigit() else 0), versao, rel
    ea, va, ra = separar(a)
    eb, vb, rb = separar(b)
    if ea != eb:
        return 1 if ea > eb else -1
    cmp_v = _comparar_segmento_rpm(va, vb)
    if cmp_v != 0:
        return cmp_v
    return _comparar_segmento_rpm(ra, rb) if (ra or rb) else 0


def rpm_instalado(caminho):
    """Só vale se o pacote já estiver instalado na mesma versão ou mais nova."""
    r = rodar(["rpm", "-qp", "--qf", "%{NAME}\t%{EVR}\n", "--", caminho])
    campos = r.stdout.strip().split("\t")
    if r.returncode != 0 or len(campos) < 2 or not campos[0]:
        return False
    pacote, evr = campos[0], campos[1]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", pacote):
        return False
    inst = rodar(["rpm", "-q", "--qf", "%{EVR}\n", "--", pacote])
    if inst.returncode != 0:
        return False
    versoes = [x.strip() for x in inst.stdout.splitlines() if x.strip()]
    if evr in versoes:
        return True
    if shutil.which("rpmdev-vercmp") and not any(x.startswith("-") for x in (evr, *versoes)):
        return any(rodar(["rpmdev-vercmp", "--", v, evr]).returncode in (0, 11) for v in versoes)
    return any(comparar_evr(v, evr) >= 0 for v in versoes)


def pacote_instalado(caminho):
    """É o instalador de um programa que já está aqui, na mesma versão ou em uma mais nova?"""
    nome = caminho.lower()
    if nome.endswith(".deb"):
        return deb_instalado(caminho)
    if nome.endswith(".rpm"):
        return rpm_instalado(caminho)
    return bool(arch.FIM_DE_PACOTE.search(nome)) and arch.ja_instalado(caminho)


def esquecidos(pasta, agora=None):
    """Itens de Downloads que provavelmente não fazem mais falta."""
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None or limpeza._e_remoto_em(pasta, montagens):
        return []
    agora, arquivos = agora or time.time(), []
    for raiz, subpastas, nomes in os.walk(pasta):
        subpastas[:] = [s for s in subpastas
                        if not s.startswith(".")
                        and raiz.count(os.sep) - pasta.count(os.sep) < 2
                        and not limpeza._e_remoto_em(os.path.join(raiz, s), montagens)]
        for n in nomes:
            c = os.path.join(raiz, n)
            if limpeza._e_remoto_em(c, montagens):
                continue
            try:
                s = os.lstat(c)
            except OSError:
                continue
            if not os.path.islink(c) and not n.startswith("."):
                arquivos.append((c, s.st_size, max(s.st_mtime, s.st_ctime)))
    copias, achados = repetidos([(c, t) for c, t, _ in arquivos]), []
    for c, t, quando in arquivos:
        if c in copias:
            achados.append(Arquivo(c, t, f"Cópia idêntica de {os.path.basename(copias[c])}", copias[c]))
        elif pacote_instalado(c):
            achados.append(Arquivo(c, t, "O programa já está instalado", instalado=True))
        elif agora - quando > ANTIGO and t >= 10**6 and not e_appimage(c):
            achados.append(Arquivo(c, t, "Baixado " + ha_quanto(agora - quando)))
    return sorted(achados, key=lambda a: -a.tamanho)


def retratar():
    base = casa()
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None or limpeza._e_remoto_em(base, montagens):
        raise Falha("Não foi possível verificar as montagens do sistema ou a pasta pessoal é remota.")
    aparelho, vistos, grandes = os.stat(base).st_dev, set(), []
    disco = shutil.disk_usage(base)
    r = Retrato(disco.used + disco.free, disco.free)
    especiais = {v: k for k, v in pastas_do_usuario().items()
                 if not limpeza._e_remoto_em(v, montagens) and os.path.realpath(v) != os.path.realpath(base)}
    por_categoria, ocultas, soma = dict.fromkeys(dict(CATEGORIAS), 0), 0, 0
    for e in os.scandir(base):
        if limpeza._e_remoto_em(e.path, montagens):
            continue
        oculta = e.name.startswith(".") or e.name == "snap"  # dados de programas: apagar por aqui quebraria algo
        if e.is_dir(follow_symlinks=False):
            tamanho = percorrer(e.path, aparelho, vistos, None if oculta else grandes, montagens)
        else:
            try:
                tamanho = e.stat(follow_symlinks=False).st_blocks * 512
            except OSError:
                continue
            if tamanho >= GRANDE and not oculta and e.is_file(follow_symlinks=False):
                grandes.append((e.path, tamanho))
        soma += tamanho
        if oculta:
            ocultas += tamanho
        elif e.is_dir(follow_symlinks=False):
            r.pastas.append((e.name, e.path, tamanho))
        if e.path in especiais:
            por_categoria[especiais[e.path]] += tamanho
    if ocultas:
        r.pastas.append(("Dados dos programas", "", ocultas))
    r.pastas.sort(key=lambda p: -p[2])
    r.partes = [(nome, por_categoria[k]) for k, nome in CATEGORIAS]
    r.partes.append(("Outros arquivos seus", max(0, soma - sum(por_categoria.values()))))
    r.partes.append(("Sistema e aplicativos", max(0, disco.used - soma)))
    protegidas = config.protegidas()
    r.grandes = [Arquivo(c, t, limpeza.curto(os.path.dirname(c))) for c, t in sorted(grandes, key=lambda g: -g[1])
                 if not e_appimage(c) and not limpeza.e_protegido(c, protegidas)][:100]
    downloads = pastas_do_usuario()["DOWNLOAD"]
    if not limpeza._e_remoto_em(downloads, montagens) and os.path.isdir(downloads) and os.path.realpath(downloads) != os.path.realpath(base):
        r.esquecidos = [a for a in esquecidos(downloads) if not limpeza.e_protegido(a.caminho, protegidas)][:100]
    return r


# ----- lixeira -----

def anotados_na_lixeira():
    try:
        return set(os.listdir(os.path.join(limpeza.pasta_lixeira(), "info")))
    except OSError:
        return set()


def de_onde(nome):
    """O lugar em que o arquivo estava, segundo a anotação da lixeira."""
    try:
        with open(os.path.join(limpeza.pasta_lixeira(), "info", nome), encoding="utf-8") as arq:
            return next((unquote(x[5:].rstrip("\n")) for x in arq if x.startswith("Path=")), "")
    except (OSError, ValueError):
        return ""


def desfazer(volta):
    """Traz o arquivo de volta para onde estava. `volta` é o que `para_lixeira` devolveu."""
    nome, caminho = volta
    if limpeza.e_remoto(caminho):
        raise Falha("Este arquivo está em uma pasta remota ou na nuvem. O Faxina não mexe em arquivos remotos.")
    guardado = os.path.join(limpeza.pasta_lixeira(), "files", nome.removesuffix(".trashinfo"))
    info_path = os.path.join(limpeza.pasta_lixeira(), "info", nome)
    if limpeza.e_remoto(guardado) or limpeza.e_remoto(info_path):
        raise Falha("A lixeira está em uma pasta remota ou na nuvem. O Faxina não mexe em arquivos remotos.")
    if de_onde(nome) != caminho or not os.path.lexists(guardado):
        raise Falha("Ele não está mais na lixeira.")
    if os.path.lexists(caminho):
        raise Falha("Já existe outro arquivo com o mesmo nome naquela pasta. O seu continua na lixeira.")
    try:
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        os.rename(guardado, caminho)
        os.unlink(info_path)
    except OSError as e:
        raise Falha("Não deu para trazer de volta por aqui. Abra a lixeira e restaure por lá.") from e


def para_lixeira(caminho):
    """Devolve o que `desfazer` precisa, ou None se só der para restaurar pela lixeira."""
    if limpeza.e_remoto(caminho):
        raise Falha("Este arquivo está em uma pasta remota ou na nuvem. O Faxina não apaga arquivos remotos.")
    if not (os.path.realpath(os.path.dirname(caminho)) + os.sep).startswith(os.path.realpath(casa()) + os.sep):
        raise Falha("Só dá para apagar arquivos da sua pasta pessoal.")
    if os.path.isdir(caminho) and not os.path.islink(caminho) and limpeza.tem_montagem(caminho):
        raise Falha("Há outro disco ou pasta montada aqui dentro. O Faxina não apaga pastas montadas.")
    if limpeza.e_protegido(caminho, config.protegidas()):
        raise Falha("Este arquivo está em uma pasta protegida nas Preferências.")
    antes = anotados_na_lixeira()
    r = rodar(["gio", "trash", "--", caminho], tempo=600)
    if os.path.lexists(caminho):
        raise Falha(resumo_erro(r))
    return next(((n, caminho) for n in anotados_na_lixeira() - antes if de_onde(n) == caminho), None)
