# SPDX-License-Identifier: MIT
"""Dados escondidos em fotos e documentos: mostra o que há e faz uma cópia sem eles. Não depende do GTK.

O original nunca é alterado. A imagem não é recomprimida: só os blocos de dados saem, e a qualidade é a mesma.
"""

import io
import json
import os
import re
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field

from . import appimage, fontes
from .fontes import Falha

LUGAR, PESSOA, APARELHO, QUANDO, OUTROS = "lugar", "pessoa", "aparelho", "quando", "outros"
FOTOS = (".jpg", ".jpeg", ".png", ".webp")
OFFICE = (".docx", ".xlsx", ".pptx")
ODF = (".odt", ".ods", ".odp", ".odg")
SABE = (*FOTOS, ".pdf", *OFFICE, *ODF)
MAIOR = 500 * 2**20


@dataclass
class Olhada:
    caminho: str
    achados: list = field(default_factory=list)  # (tipo, nome, valor)
    avisos: list = field(default_factory=list)  # o que continua mesmo na cópia limpa
    erro: str = ""


# ----- Exif, usado em todas as fotos -----

TAMANHOS = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
CAMPOS = {0x010F: (APARELHO, "Marca do aparelho"), 0x0110: (APARELHO, "Modelo do celular ou câmera"), 0x0131: (OUTROS, "Programa usado"), 0x0132: (QUANDO, "Alterada em"),
          0x013B: (PESSOA, "Nome de quem fez"), 0x8298: (PESSOA, "Direitos"), 0x010E: (OUTROS, "Descrição"), 0x9003: (QUANDO, "Tirada em"),
          0xA430: (PESSOA, "Nome do dono do aparelho"), 0xA431: (APARELHO, "Número de série"), 0xA434: (APARELHO, "Lente"),
          0xA435: (APARELHO, "Número de série da lente"), 0x9C9D: (PESSOA, "Nome de quem fez"), 0x9286: (OUTROS, "Comentário")}


class Exif:
    """Leitor pequeno de Exif. Dados quebrados viram "não achei", nunca um erro."""

    def __init__(self, dados):
        self.d = dados
        self.e = {b"II": "<", b"MM": ">"}.get(dados[:2], "")
        self.campos, self.gps, self.orientacao, self.miniatura = {}, {}, 1, False
        if not self.e or len(dados) < 8:
            return
        primeiro = self.num("I", 4)
        ifd0, proximo = self.pasta(primeiro)
        self.miniatura = bool(proximo)
        self.campos = dict(ifd0)
        for apontador, destino in ((0x8769, self.campos), (0x8825, self.gps)):
            if isinstance(ifd0.get(apontador), int):
                destino.update(self.pasta(ifd0[apontador])[0])
        o = ifd0.get(0x0112)
        self.orientacao = o if isinstance(o, int) and 1 <= o <= 8 else 1

    def num(self, formato, onde):
        try:
            return struct.unpack_from(self.e + formato, self.d, onde)[0]
        except struct.error:
            return 0

    def pasta(self, onde):
        achados = {}
        if not 0 < onde < len(self.d) - 2:
            return achados, 0
        n = min(self.num("H", onde), 512)
        for i in range(n):
            p = onde + 2 + 12 * i
            marca, tipo, quantos = self.num("H", p), self.num("H", p + 2), self.num("I", p + 4)
            total = TAMANHOS.get(tipo, 0) * quantos
            if not total or total > len(self.d):
                continue
            q = p + 8 if total <= 4 else self.num("I", p + 8)
            bruto = self.d[q:q + total]
            if len(bruto) < total:
                continue
            if tipo in (2, 7, 1):
                achados[marca] = bruto
            elif tipo in (3, 4):
                v = struct.unpack(self.e + ("H" if tipo == 3 else "I") * quantos, bruto)
                achados[marca] = v[0] if quantos == 1 else v
            elif tipo == 5:
                v = struct.unpack(self.e + "II" * quantos, bruto)
                achados[marca] = [a / b if b else 0 for a, b in zip(v[::2], v[1::2])]
        return achados, self.num("I", onde + 2 + 12 * n)

    @staticmethod
    def escrito(marca, v):
        if not isinstance(v, bytes):
            return ""
        if 0x9C9B <= marca <= 0x9C9F:
            t = v.decode("utf-16-le", "ignore")
        elif marca == 0x9286:
            t = v[8:].decode("utf-8", "ignore")
        else:
            t = v.decode("utf-8", "replace")
        t = "".join(c for c in t.split("\0")[0] if c.isprintable()).strip()
        return "" if set(t) <= set("0: -") else t[:200]

    def lugar(self):
        def graus(marca, sinal, negativo):
            v = self.gps.get(marca)
            if not isinstance(v, list) or len(v) != 3:
                return None
            g = v[0] + v[1] / 60 + v[2] / 3600
            return -g if self.gps.get(sinal, b"")[:1] == negativo else g
        la, lo = graus(2, 1, b"S"), graus(4, 3, b"W")
        return f"{la:.5f}, {lo:.5f}" if la is not None and lo is not None and (la or lo) else ""

    def achados(self):
        lista, vistos = [], set()
        if lugar := self.lugar():
            lista.append((LUGAR, "Lugar da foto", lugar))
        elif len(self.gps) > 1:
            lista.append((LUGAR, "Dados de GPS", ""))
        for marca, (tipo, nome) in CAMPOS.items():
            valor = self.escrito(marca, self.campos.get(marca))
            if tipo == QUANDO and (m := re.match(r"(\d{4}):(\d\d):(\d\d) (\d\d:\d\d)", valor)):
                valor = f"{m[3]}/{m[2]}/{m[1]} às {m[4]}"
            if valor and (nome, valor) not in vistos:
                vistos.add((nome, valor))
                lista.append((tipo, nome, valor))
        if self.miniatura:
            lista.append((OUTROS, "Versão pequena da foto", "Pode mostrar o que você cortou ao editar"))
        return lista


def so_orientacao(o):
    """Exif mínimo: sem ele, uma foto tirada com o celular em pé apareceria deitada."""
    return b"II*\0\x08\0\0\0\x01\0" + struct.pack("<HHIHH", 0x0112, 3, 1, o, 0) + b"\0\0\0\0"


def do_exif(dados):
    dados = dados.removeprefix(b"Exif\0\0")
    x = Exif(dados)
    achados = x.achados()
    if not achados and dados.rstrip(b"\0") != so_orientacao(x.orientacao).rstrip(b"\0"):
        achados.append((OUTROS, "Dados da câmera", "Ajustes usados na foto"))
    return x.orientacao, achados


def do_xmp(dados):
    t = dados.decode("utf-8", "ignore")
    achados = []
    if re.search(r"exif:GPSL|GPSLatitude", t):
        achados.append((LUGAR, "Dados de GPS", "Gravados por um editor"))
    if m := re.search(r"<dc:creator[^>]*>.*?<rdf:li[^>]*>([^<]{1,120})", t, re.S):
        achados.append((PESSOA, "Nome de quem fez", m[1].strip()))
    if m := re.search(r"CreatorTool(?:=\"|>)([^\"<]{1,120})", t):
        achados.append((OUTROS, "Programa usado", m[1]))
    return achados or [(OUTROS, "Dados de editor", "Histórico e ajustes de um programa de fotos")]


def sem_iguais(achados):
    return list(dict.fromkeys(achados))


# ----- cada formato devolve (achados, bytes limpos) -----

QUEBRADO = "O arquivo parece estar danificado."


def jpeg(d):
    if d[:2] != b"\xff\xd8":
        raise Falha(QUEBRADO)
    saida, achados, orientacao, p = [], [], 1, 2
    while True:
        while d[p:p + 2] == b"\xff\xff":  # preenchimento permitido entre os blocos
            p += 1
        if p + 2 > len(d) or d[p] != 0xFF:
            raise Falha(QUEBRADO)
        m = d[p + 1]
        if m == 0xD9:
            saida.append(b"\xff\xd9")
            p += 2
            break
        if m == 0x01 or 0xD0 <= m <= 0xD7:
            p += 2
            continue
        if p + 4 > len(d):
            raise Falha(QUEBRADO)
        n = struct.unpack_from(">H", d, p + 2)[0]
        bloco, corpo = d[p:p + 2 + n], d[p + 4:p + 2 + n]
        if n < 2 or len(bloco) < n + 2:
            raise Falha(QUEBRADO)
        p += 2 + n
        if m == 0xDA:  # daqui até o próximo bloco vêm os pontos da imagem
            fim = p
            while True:
                fim = d.find(b"\xff", fim)
                if fim < 0 or fim + 1 >= len(d):
                    raise Falha(QUEBRADO)
                if d[fim + 1] == 0 or 0xD0 <= d[fim + 1] <= 0xD7:
                    fim += 2
                elif d[fim + 1] == 0xFF:
                    fim += 1
                else:
                    break
            saida.append(bloco + d[p:fim])
            p = fim
        elif m == 0xE1 and corpo.startswith(b"Exif\0"):
            o, novos = do_exif(corpo)
            orientacao = o if o != 1 else orientacao
            achados += novos
        elif m == 0xE1:
            achados += do_xmp(corpo)
        elif m == 0xFE:
            t = "".join(c for c in corpo.decode("utf-8", "replace") if c.isprintable()).strip()
            achados.append((OUTROS, "Comentário", t[:200]))
        elif m == 0xED:
            achados.append((OUTROS, "Dados de editor", "Legenda, autor ou palavras-chave"))
        elif m == 0xE0 or m == 0xEE or (m == 0xE2 and corpo.startswith(b"ICC_PROFILE\0")):
            saida.append(bloco)  # não falam da pessoa, e sem eles a cor pode mudar
        elif 0xE1 <= m <= 0xEF:
            achados.append((OUTROS, "Selo de origem" if m == 0xEB else "Dados do aparelho", ""))
        else:
            saida.append(bloco)
    if len(d) - p > 16 and d[p:].strip(b"\0"):
        achados.append((OUTROS, "Conteúdo depois da foto", "Alguns celulares guardam aqui um vídeo curto ou outra imagem"))
    exif = b""
    if orientacao != 1:
        corpo = b"Exif\0\0" + so_orientacao(orientacao)
        exif = b"\xff\xe1" + struct.pack(">H", len(corpo) + 2) + corpo
    # O bloco JFIF, quando existe, precisa continuar em primeiro.
    primeiro = saida[:1] if saida and saida[0][1] == 0xE0 else []
    return achados, b"".join([b"\xff\xd8", *primeiro, exif, *saida[len(primeiro):]])


PNG_FICAM = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"cICP", b"mDCV", b"cLLI", b"sBIT", b"bKGD", b"pHYs",
             b"hIST", b"sPLT", b"acTL", b"fcTL", b"fdAT"}


def png(d):
    import zlib
    if d[:8] != b"\x89PNG\r\n\x1a\n":
        raise Falha(QUEBRADO)
    saida, achados, p, nome = [d[:8]], [], 8, b""
    while nome != b"IEND":
        if p + 12 > len(d):
            raise Falha(QUEBRADO)
        n, nome = struct.unpack_from(">I", d, p)[0], d[p + 4:p + 8]
        corpo = d[p + 8:p + 8 + n]
        if len(d) < p + 12 + n:
            raise Falha(QUEBRADO)
        if nome in PNG_FICAM:
            saida.append(d[p:p + 12 + n])
        elif nome == b"eXIf":
            o, novos = do_exif(corpo)
            achados += novos
            if o != 1:
                minimo = b"eXIf" + so_orientacao(o)
                saida.append(struct.pack(">I", len(minimo) - 4) + minimo + struct.pack(">I", zlib.crc32(minimo)))
        elif nome in (b"tEXt", b"zTXt", b"iTXt"):
            chave, _, resto = corpo.partition(b"\0")
            chave = chave.decode("latin-1", "replace")[:60]
            if chave == "XML:com.adobe.xmp":
                achados += do_xmp(resto)
            else:
                nomes = {"Author": (PESSOA, "Nome de quem fez"), "Software": (OUTROS, "Programa usado"), "Creation Time": (QUANDO, "Criada em"),
                         "Comment": (OUTROS, "Comentário"), "Description": (OUTROS, "Descrição"), "Title": (OUTROS, "Título")}
                tipo, titulo = nomes.get(chave, (OUTROS, f"Texto “{chave}”"))
                valor = resto.decode("utf-8", "replace") if nome == b"tEXt" else ""
                achados.append((tipo, titulo, "".join(c for c in valor if c.isprintable())[:200]))
        elif nome == b"tIME" and n == 7:
            a, *r = struct.unpack(">H5B", corpo)
            achados.append((QUANDO, "Alterada em", f"{r[1]:02}/{r[0]:02}/{a} às {r[2]:02}:{r[3]:02}"))
        else:
            achados.append((OUTROS, "Selo de origem" if nome == b"caBX" else "Dados extras", ""))
        p += 12 + n
    if d[p:].strip(b"\0"):
        achados.append((OUTROS, "Conteúdo depois da imagem", ""))
    return achados, b"".join(saida)


def webp(d):
    if d[:4] != b"RIFF" or d[8:12] != b"WEBP":
        raise Falha(QUEBRADO)
    fim, blocos, achados, orientacao, p = min(len(d), 8 + struct.unpack_from("<I", d, 4)[0]), [], [], 1, 12
    while p + 8 <= fim:
        nome, n = d[p:p + 4], struct.unpack_from("<I", d, p + 4)[0]
        corpo = d[p + 8:p + 8 + n]
        if len(corpo) < n:
            raise Falha(QUEBRADO)
        if nome == b"EXIF":
            orientacao, novos = do_exif(corpo)
            achados += novos
        elif nome == b"XMP ":
            achados += do_xmp(corpo)
        elif nome in (b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ANIM", b"ANMF", b"ICCP"):
            blocos.append([nome, corpo])
        else:
            achados.append((OUTROS, "Dados extras", ""))
        p += 8 + n + n % 2
    if not blocos:
        raise Falha(QUEBRADO)
    if blocos[0][0] == b"VP8X":
        marcas = blocos[0][1][0] & ~0x0C | (0x08 if orientacao != 1 else 0)
        blocos[0][1] = bytes([marcas]) + blocos[0][1][1:]
        if orientacao != 1:
            blocos.append([b"EXIF", so_orientacao(orientacao)])
    corpo = b"WEBP" + b"".join(n + struct.pack("<I", len(c)) + c + b"\0" * (len(c) % 2) for n, c in blocos)
    return achados, b"RIFF" + struct.pack("<I", len(corpo)) + corpo


FOTO = {".jpg": jpeg, ".jpeg": jpeg, ".png": png, ".webp": webp}


# ----- documentos do Office e do LibreOffice: um zip com fichas em XML -----

NOMES_OFFICE = {"creator": (PESSOA, "Nome de quem fez"), "lastModifiedBy": (PESSOA, "Última pessoa que alterou"), "created": (QUANDO, "Criado em"),
                "modified": (QUANDO, "Alterado em"), "title": (OUTROS, "Título"), "subject": (OUTROS, "Assunto"), "keywords": (OUTROS, "Palavras-chave"),
                "description": (OUTROS, "Comentário"), "Company": (PESSOA, "Empresa"), "Manager": (PESSOA, "Gerente"), "Template": (OUTROS, "Modelo usado"),
                "Application": (OUTROS, "Programa usado"), "TotalTime": (OUTROS, "Minutos de edição"), "lastPrinted": (QUANDO, "Impresso em")}
NOMES_ODF = {"initial-creator": (PESSOA, "Nome de quem fez"), "creator": (PESSOA, "Última pessoa que alterou"), "printed-by": (PESSOA, "Quem imprimiu"),
             "creation-date": (QUANDO, "Criado em"), "date": (QUANDO, "Alterado em"), "generator": (OUTROS, "Programa usado"), "title": (OUTROS, "Título"),
             "subject": (OUTROS, "Assunto"), "description": (OUTROS, "Comentário"), "keyword": (OUTROS, "Palavra-chave"),
             "editing-duration": (OUTROS, "Tempo de edição"), "user-defined": (OUTROS, "Campo criado por alguém")}
CABECA = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
VAZIOS = {
    "docProps/core.xml": CABECA + b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"/>',
    "docProps/app.xml": CABECA + b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"/>',
    "docProps/custom.xml": CABECA + b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"/>',
    "meta.xml": CABECA + b'<office:document-meta xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" office:version="1.3"><office:meta/></office:document-meta>',
}


def da_ficha(dados, nomes):
    """Lê a ficha do documento. Uma ficha estranha ainda conta como um achado."""
    if b"<!DOCTYPE" in dados[:4096] or b"<!ENTITY" in dados[:4096]:
        return [(OUTROS, "Ficha do documento", "")]
    try:
        raiz = ET.fromstring(dados)
    except ET.ParseError:
        return [(OUTROS, "Ficha do documento", "")]
    achados = []
    for no in raiz.iter():
        nome, valor = no.tag.rsplit("}", 1)[-1], (no.text or "").strip()
        if nome in nomes and valor and valor != "0":
            tipo, titulo = nomes[nome]
            if m := re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)", valor):
                valor = f"{m[3]}/{m[2]}/{m[1]} às {m[4]}"
            achados.append((tipo, titulo, valor[:200]))
    return achados


def impressora(dados):
    """O LibreOffice guarda o nome da impressora nos ajustes do documento."""
    padrao = rb'(<config:config-item config:name="Printer(?:Name|Setup)"[^>]*>)([^<]+)(</config:config-item>)'
    nomes = [m[2] for m in re.finditer(padrao, dados) if b'"PrinterName"' in m[1]]
    return [n.decode("utf-8", "replace") for n in nomes], re.sub(padrao, rb"\1\3", dados)


def documento(d, odf):
    achados, avisos, saida = [], [], io.BytesIO()
    try:
        with zipfile.ZipFile(io.BytesIO(d)) as velho, zipfile.ZipFile(saida, "w") as novo:
            nomes = velho.namelist()
            if sum(i.file_size for i in velho.infolist()) > 4 * MAIOR:
                raise Falha("O documento é grande demais.")
            if odf and b"encryption-data" in velho.read("META-INF/manifest.xml"):
                raise Falha("O documento tem senha. Abra, salve uma cópia sem senha e tente com ela.")
            if any(n.startswith(("_xmlsignatures/", "META-INF/documentsignatures")) for n in nomes):
                raise Falha("O documento tem assinatura digital, e limpar os dados anularia a assinatura.")
            for info in velho.infolist():
                conteudo, nome = velho.read(info), info.filename
                if nome in VAZIOS and (nome == "meta.xml") == odf:
                    achados += da_ficha(conteudo, NOMES_ODF if odf else NOMES_OFFICE)
                    if nome == "docProps/custom.xml" and b"<property" in conteudo:
                        achados.append((OUTROS, "Campos criados por alguém", ""))
                    conteudo = VAZIOS[nome]
                elif odf and nome == "settings.xml":
                    impressoras, conteudo = impressora(conteudo)
                    achados += [(APARELHO, "Impressora", i) for i in impressoras]
                elif (ext := os.path.splitext(nome)[1].lower()) in FOTO:
                    try:
                        dentro, conteudo = FOTO[ext](conteudo)
                        achados += [(t, f"{n} (em uma imagem do documento)", v) for t, n, v in dentro if t != OUTROS]
                    except Falha:
                        avisos.append("Uma das imagens do documento não pôde ser limpa.")
                elif nome.endswith((".xml", ".xml.rels")):
                    if re.search(rb"<w:(?:ins|del|comment) |<(?:office:annotation|text:tracked-changes)[ >]|<p:cmAuthor |<authors>", conteudo):
                        avisos.append("Há comentários ou alterações marcadas, que mostram o nome de quem fez.")
                limpo = zipfile.ZipInfo(nome)  # sem a hora em que cada parte foi salva
                limpo.compress_type, limpo.external_attr = info.compress_type, info.external_attr
                novo.writestr(limpo, conteudo)
    except (zipfile.BadZipFile, KeyError, RuntimeError, NotImplementedError, EOFError) as e:
        raise Falha("O documento está danificado ou tem senha.") from e
    return achados, sem_iguais(avisos), saida.getvalue()


# ----- PDF, com a ajuda do qpdf -----

NOMES_PDF = {"/Author": (PESSOA, "Nome de quem fez"), "/Creator": (OUTROS, "Programa que criou"), "/Producer": (OUTROS, "Programa que gerou o PDF"),
             "/Title": (OUTROS, "Título"), "/Subject": (OUTROS, "Assunto"), "/Keywords": (OUTROS, "Palavras-chave"),
             "/CreationDate": (QUANDO, "Criado em"), "/ModDate": (QUANDO, "Alterado em"), "/Company": (PESSOA, "Empresa")}
SAEM_DO_PDF = {"/Metadata", "/PieceInfo", "/LastModified"}


def qpdf(*args):
    programa, env = appimage.programa("qpdf")
    try:
        r = subprocess.run([programa, "--warning-exit-0", *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False)
    except FileNotFoundError as e:
        if fontes.base_nixos():
            raise Falha("Para PDF, falta o programa qpdf. Acrescente qpdf aos programas da sua configuração.") from e
        dica = "sudo pacman -S qpdf" if fontes.base_arch() else "sudo dnf5 install qpdf" if fontes.base_fedora() else "sudo apt install qpdf"
        raise Falha(f"Para PDF, falta o programa qpdf. Instale com: {dica}") from e
    except subprocess.TimeoutExpired as e:
        raise Falha("O PDF demorou demais para ser lido.") from e
    if r.returncode:
        if b"password" in r.stderr.lower():
            raise Falha("O PDF tem senha.")
        raise Falha("O PDF está danificado ou usa algo que o Faxina não conhece.")
    return r.stdout


def valor_pdf(v):
    if not isinstance(v, str):
        return ""
    if v.startswith("b:"):
        return ""
    v = v.removeprefix("u:")
    if m := re.match(r"D:(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)", v):
        return f"{m[3]}/{m[2]}/{m[1]} às {m[4]}:{m[5]}"
    return "".join(c for c in v if c.isprintable()).strip()[:200]


def pdf(caminho, destino=None):
    """(achados, avisos). Com `destino`, grava também o PDF sem a ficha."""
    estrutura = json.loads(qpdf("--json=2", "--json-key=qpdf", "--json-stream-data=none", caminho))
    objetos = estrutura["qpdf"][1]
    trailer = objetos["trailer"]["value"]
    achados, avisos, mudam = [], [], {}

    def dicionario(o):
        d = o.get("value") if "value" in o else o.get("stream", {}).get("dict")
        return d if isinstance(d, dict) else {}
    info = trailer.get("/Info")
    ficha = info if isinstance(info, dict) else dicionario(objetos.get(f"obj:{info}", {}))
    for chave, v in ficha.items():
        tipo, nome = NOMES_PDF.get(chave, (OUTROS, chave.strip("/")))
        if valor := valor_pdf(v):
            achados.append((tipo, nome, valor))

    def limpar(v):
        if isinstance(v, dict):
            return {k: limpar(x) for k, x in v.items() if k not in SAEM_DO_PDF}
        return [limpar(x) for x in v] if isinstance(v, list) else v
    xmp = False
    for nome, o in objetos.items():
        d = dicionario(o)
        if nome == "trailer":
            continue
        if d.get("/Type") == "/Sig" or "/ByteRange" in d:
            raise Falha("O PDF tem assinatura digital, e limpar os dados anularia a assinatura.")
        if d.get("/Type") == "/Annot" and valor_pdf(d.get("/T")) and d.get("/Subtype") not in ("/Widget", "/Link"):
            avisos.append("Há comentários no PDF, que mostram o nome de quem fez.")
        if "/EmbeddedFiles" in d or d.get("/Type") == "/Filespec":
            avisos.append("Há arquivos anexados ao PDF, e eles não são limpos.")
        if "value" in o:
            novo = limpar(o["value"])
            if novo != o["value"]:
                mudam[nome] = {"value": novo}
        elif d:
            novo = limpar(d)
            if novo != d:
                mudam[nome] = {"stream": {"dict": novo}}
        xmp |= any(k in json.dumps(d) for k in ('"/Metadata"', '"/PieceInfo"')) if nome in mudam else False
    raiz = dicionario(objetos.get(f"obj:{trailer.get('/Root')}", {}))
    if m := re.fullmatch(r"(\d+) (\d+) R", str(raiz.get("/Metadata", ""))):
        achados += [a for a in do_xmp(qpdf(f"--show-object={m[1]},{m[2]}", "--filtered-stream-data", caminho)) if a[2] and a[1] != "Dados de editor"]
    if xmp and not achados:
        achados.append((OUTROS, "Ficha do documento", "Autor, datas e programa, em outro formato"))
    if destino:
        novo_trailer = {k: v for k, v in trailer.items() if k not in ("/Info", "/DocChecksum")}
        mudam["trailer"] = {"value": novo_trailer}
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as receita:
            json.dump({"version": 2, "parameters": {"decodelevel": "none"}, "qpdf": [estrutura["qpdf"][0], mudam]}, receita)
            receita.flush()
            qpdf(caminho, f"--update-from-json={receita.name}", destino)
        qpdf("--check", destino)
    return achados, sem_iguais(avisos)


# ----- o que as telas usam -----

def formato(caminho):
    return os.path.splitext(caminho)[1].lower()


def ler(caminho):
    if not os.path.isfile(caminho):
        raise Falha("Não é um arquivo comum.")
    if os.path.getsize(caminho) > MAIOR:
        raise Falha("O arquivo é grande demais (mais de 500 MB).")
    with open(caminho, "rb") as arq:
        return arq.read()


def tratar(caminho):
    """(achados, avisos, conteúdo limpo). O PDF volta sem conteúdo: quem grava é o qpdf."""
    ext = formato(caminho)
    if ext not in SABE:
        raise Falha("O Faxina ainda não sabe limpar este tipo de arquivo.")
    d = ler(caminho)
    if ext == ".pdf":
        achados, avisos = pdf(caminho)
        return sem_iguais(achados), avisos, None
    if ext in FOTO:
        achados, limpo = FOTO[ext](d)
        return sem_iguais(achados), [], limpo
    achados, avisos, limpo = documento(d, ext in ODF)
    return sem_iguais(achados), avisos, limpo


def olhar(caminho):
    from . import limpeza
    if limpeza.e_remoto(caminho):
        return Olhada(caminho, erro="Este arquivo está em uma pasta remota ou na nuvem.")
    try:
        achados, avisos, _ = tratar(caminho)
        ordem = [LUGAR, PESSOA, APARELHO, QUANDO, OUTROS]
        return Olhada(caminho, sorted(achados, key=lambda a: ordem.index(a[0])), avisos)
    except Falha as e:
        return Olhada(caminho, erro=str(e))
    except OSError as e:
        return Olhada(caminho, erro=e.strerror or str(e))
    except (ValueError, KeyError, TypeError, IndexError, struct.error, MemoryError):
        return Olhada(caminho, erro=QUEBRADO)


def expandir(caminhos, limite=300):
    """Uma pasta vira os arquivos que estão direto nela. Devolve (arquivos, quantos ficaram de fora)."""
    from . import limpeza
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None:
        return [], 0
    arquivos, fora = [], 0
    for c in caminhos:
        if limpeza._e_remoto_em(c, montagens):
            continue
        if os.path.isdir(c):
            dentro = sorted(e.path for e in os.scandir(c)
                            if not e.name.startswith(".")
                            and not limpeza._e_remoto_em(e.path, montagens)
                            and e.is_file(follow_symlinks=False))
            sabe = [x for x in dentro if formato(x) in SABE]
            fora += len(dentro) - len(sabe)
            arquivos += sabe
        else:
            arquivos.append(c)
    arquivos = list(dict.fromkeys(os.path.realpath(a) for a in arquivos))
    return arquivos[:limite], fora + max(0, len(arquivos) - limite)


def nome_livre(caminho):
    base, ext = os.path.splitext(caminho)
    for n in range(1, 1000):
        candidato = f"{base} (sem dados{'' if n == 1 else f' {n}'}){ext}"
        if not os.path.lexists(candidato):
            return candidato
    raise Falha("Já há cópias limpas demais deste arquivo na pasta.")


def limpar(caminho):
    """Cria a cópia ao lado do original, confere e devolve o caminho dela."""
    from . import limpeza
    if limpeza.e_remoto(caminho):
        raise Falha("Este arquivo está em uma pasta remota ou na nuvem. O Faxina não mexe em arquivos remotos.")
    _, _, limpo = tratar(caminho)
    destino = nome_livre(caminho)
    # Só aparece na pasta depois de pronta e conferida.
    fd, provisorio = tempfile.mkstemp(prefix=".faxina-", suffix=formato(caminho), dir=os.path.dirname(caminho))
    os.close(fd)
    try:
        if limpo is None:
            pdf(caminho, provisorio)
        else:
            with open(provisorio, "wb") as arq:
                arq.write(limpo)
        sobrou = olhar(provisorio)
        if sobrou.erro or sobrou.achados:
            raise Falha("A cópia ainda tinha dados escondidos, então foi descartada.")
        os.chmod(provisorio, 0o644 & os.stat(caminho).st_mode | 0o600)
        if os.path.lexists(destino):
            destino = nome_livre(caminho)
        os.replace(provisorio, destino)
        return destino
    finally:
        if os.path.lexists(provisorio):
            os.unlink(provisorio)

