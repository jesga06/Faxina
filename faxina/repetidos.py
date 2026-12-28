# SPDX-License-Identifier: MIT
"""Acha fotos, vídeos, músicas e documentos iguais nas pastas da pessoa. Não depende do GTK."""

import hashlib
import os
from dataclasses import dataclass, field

from . import config, espaco, limpeza
from .fontes import Falha

MINIMO = 200_000
# Só arquivos pessoais: apagar uma cópia de outra coisa pode quebrar um programa.
FOTOS = {"jpg", "jpeg", "png", "heic", "heif", "webp", "gif", "tif", "tiff", "bmp", "raw", "cr2", "nef", "arw", "dng"}
VIDEOS = {"mp4", "mkv", "mov", "avi", "webm", "m4v", "3gp", "mpg", "mpeg", "wmv"}
MUSICAS = {"mp3", "flac", "ogg", "opus", "m4a", "wav", "wma", "aac"}
DOCUMENTOS = {"pdf", "doc", "docx", "odt", "xls", "xlsx", "ods", "ppt", "pptx", "odp", "epub", "zip", "rar", "7z", "iso"}
PULAR = {"snap", "node_modules", "__pycache__"}


@dataclass
class Copia:
    caminho: str
    quando: float


@dataclass
class Grupo:
    tamanho: int
    copias: list = field(default_factory=list)  # a primeira é a que sugerimos manter

    @property
    def sobra(self):
        return self.tamanho * (len(self.copias) - 1)


def tipo(caminho):
    fim = caminho.rsplit(".", 1)[-1].lower()
    return "foto" if fim in FOTOS else "video" if fim in VIDEOS else "musica" if fim in MUSICAS else "documento" if fim in DOCUMENTOS else ""


def candidatos(base, protegidas=()):
    """(caminho, tamanho, data), sem pastas ocultas, projetos de programação, links nem outros discos."""
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None or limpeza._e_remoto_em(base, montagens):
        return []
    aparelho, vistos, fila, achados = os.stat(base).st_dev, set(), [base], []
    while fila:
        try:
            entradas = list(os.scandir(fila.pop()))
        except OSError:
            continue
        if any(e.name == ".git" for e in entradas):
            continue
        for e in entradas:
            if e.name.startswith(".") or e.name in PULAR or limpeza._e_remoto_em(e.path, montagens):
                continue
            try:
                s = e.stat(follow_symlinks=False)
                pasta, comum = e.is_dir(follow_symlinks=False), e.is_file(follow_symlinks=False)
            except OSError:
                continue
            if s.st_dev != aparelho or (protegidas and limpeza.e_protegido(e.path, protegidas) and not pasta):
                continue
            if pasta:
                fila.append(e.path)
            elif comum and s.st_size >= MINIMO and tipo(e.name) and s.st_ino not in vistos:
                vistos.add(s.st_ino)  # o mesmo arquivo com dois nomes não ocupa espaço a mais
                achados.append((e.path, s.st_size, s.st_mtime))
    return achados


def resumo(caminho, inteiro, parar=lambda: False):
    h = hashlib.sha256()
    with open(caminho, "rb") as arq:
        if not inteiro:
            h.update(arq.read(65536))
            arq.seek(-65536, os.SEEK_END)
            h.update(arq.read(65536))
            return h.digest()
        while pedaco := arq.read(2**20):
            if parar():
                raise InterruptedError
            h.update(pedaco)
    return h.digest()


def separar(grupo, inteiro, parar, andou=lambda n: None):
    iguais = {}
    for c in grupo:
        try:
            iguais.setdefault(resumo(c[0], inteiro, parar), []).append(c)
        except InterruptedError:
            raise
        except OSError:
            pass
        andou(c[1])
    return [g for g in iguais.values() if len(g) > 1]


def preferida(copia):
    """Mantém a de fora de Downloads, com nome sem cara de cópia, e a mais antiga."""
    caminho, _, quando = copia
    nome = os.path.basename(caminho).lower()
    baixada = caminho.startswith(espaco.pastas_do_usuario()["DOWNLOAD"] + os.sep)
    parece_copia = any(x in nome for x in ("cópia", "copia", "copy", "(1)", "(2)", "(3)"))
    return baixada, parece_copia, quando, len(nome), caminho


def procurar(base=None, andar=lambda f: None, parar=lambda: False):
    """Compara o conteúdo inteiro, não o nome. `andar` recebe de 0 a 1."""
    por_tamanho = {}
    for c in candidatos(base or espaco.casa(), config.protegidas()):
        por_tamanho.setdefault(c[1], []).append(c)
    suspeitos = []
    for grupo in por_tamanho.values():
        if parar():
            return []
        if len(grupo) > 1:
            suspeitos += separar(grupo, False, parar)
    total, feito, achados = sum(c[1] for g in suspeitos for c in g) or 1, 0, []

    def andou(n):
        nonlocal feito
        feito += n
        andar(feito / total)
    try:
        for grupo in suspeitos:
            for iguais in separar(grupo, True, parar, andou):
                achados.append(Grupo(iguais[0][1], [Copia(c, q) for c, _, q in sorted(iguais, key=preferida)]))
    except InterruptedError:
        return []
    return sorted(achados, key=lambda g: -g.sobra)


def apagar(escolhas, voltas=None):
    """`escolhas` é [(grupo, [caminhos])]. Confere de novo antes e nunca apaga a última cópia.

    Devolve (apagados, [mensagens do que ficou]). Em `voltas` entra o que dá para desfazer.
    """
    apagados, ficaram = [], []
    for grupo, caminhos in escolhas:
        restam = [c.caminho for c in grupo.copias if c.caminho not in caminhos]
        modelo = None
        for c in restam:
            if limpeza.e_remoto(c):
                continue
            try:
                modelo = resumo(c, True)
                break
            except OSError:
                continue
        for c in caminhos:
            nome = os.path.basename(c)
            try:
                if limpeza.e_remoto(c):
                    raise Falha("está em uma pasta remota ou na nuvem")
                if modelo is None:
                    raise Falha("a outra cópia não está mais lá")
                if resumo(c, True) != modelo:
                    raise Falha("o arquivo mudou depois da busca")
                volta = espaco.para_lixeira(c)
                if voltas is not None and volta:
                    voltas.append(volta)
                apagados.append(c)
            except FileNotFoundError:
                continue
            except (OSError, Falha) as e:
                ficaram.append(f"{nome}: {e}")
    return apagados, ficaram


def miniatura(caminho):
    """Miniatura já feita pelo gerenciador de arquivos, se houver."""
    from urllib.parse import quote
    nome = hashlib.md5(("file://" + quote(caminho, safe="/!$&'()*+,;=:@~")).encode(), usedforsecurity=False).hexdigest() + ".png"
    for tamanho in ("normal", "large", "x-large"):
        c = os.path.join(limpeza.pasta_cache(), "thumbnails", tamanho, nome)
        if os.path.isfile(c):
            return c
    return ""
