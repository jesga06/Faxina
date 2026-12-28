# SPDX-License-Identifier: MIT
"""O mapa do disco: o que tem em cada pasta, o que pode sair e as travas para apagar. Não depende do GTK.

A regra de ouro é: na dúvida, nunca "pode apagar". E `tirar` confere tudo de novo, sem confiar na tela.
"""

import json
import os
import stat
import time
from dataclasses import dataclass, field

from . import arch, config, espaco, limpeza, nix, repetidos
from .fontes import Falha, e_appimage

PODE, CONFIRA, NAO = "pode", "confira", "nao"
MAXIMO = 11  # blocos no mapa; o resto vira um só
SEUS, SISTEMA = "Outros arquivos seus", "Sistema e aplicativos"
O_QUE_E = {"video": "É um vídeo seu.", "foto": "É uma foto sua.", "musica": "É uma música sua.", "documento": "É um documento seu."}
POR_FINAL = {
    ("iso", "img"): "É a cópia de um disco, dessas que instalam um sistema. Veja se você ainda usa.",
    ("zip", "rar", "7z", "tar", "gz", "xz", "bz2", "zst", "tgz"): "É um pacote com outros arquivos dentro. Veja se você já tirou o que precisava.",
    ("deb", "rpm"): "É o instalador de um programa que você não tem, ou tem em outra versão.",
    ("vdi", "vmdk", "qcow2", "vhd", "vhdx"): "É o disco de uma máquina virtual. Apagar leva junto tudo o que está dentro dela.",
    ("kdbx", "gpg", "pgp", "asc", "key", "pem"): "Parece guardar senhas ou chaves. Sem ele, você pode perder o acesso a alguma coisa.",
}


@dataclass
class Certeza:
    """Por que este arquivo pode sair, e como ele estava quando isso foi conferido."""
    motivo: str
    original: str = ""  # a cópia que fica
    marcas: dict = field(default_factory=dict)  # caminho: marca()


@dataclass
class Item:
    nome: str
    caminho: str = ""
    tamanho: int = 0
    pasta: bool = False
    aviso: str = NAO
    motivo: str = ""
    quando: float = 0.0
    destino: str = ""  # tela do Faxina que cuida disto
    marca: tuple = ()


def marca(caminho):
    s = os.lstat(caminho)
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


# ----- o que cada coisa é -----

def reservado(caminho):
    """Pastas ocultas e a do Snap guardam contas e configurações dos programas."""
    casa = espaco.casa()
    if not caminho.startswith(casa + os.sep):
        return True
    partes = os.path.relpath(caminho, casa).split(os.sep)
    return partes[0] == "snap" or any(p.startswith(".") for p in partes)


def avaliar(caminho, pasta, certezas=None, protegidas=()):
    """(aviso, motivo, tela que cuida disto)."""
    if reservado(caminho):
        return NAO, "Guarda contas, configurações ou dados de um programa. Apagar por aqui pode fazer ele parar de funcionar.", ""
    tem_protegida_dentro = pasta and any(os.path.abspath(p).startswith(caminho + os.sep) for p in protegidas)
    if limpeza.e_protegido(caminho, protegidas) and not tem_protegida_dentro:
        return NAO, "Você protegeu esta pasta nas Preferências do Faxina.", ""
    if pasta:
        return CONFIRA, "É uma pasta sua. Entre nela para ver e escolher arquivo por arquivo.", ""
    if e_appimage(caminho):
        return NAO, "É um programa, e ele roda direto deste arquivo. Para tirar, use a tela Aplicativos, que faz backup antes.", "apps"
    if certeza := (certezas or {}).get(caminho):
        return PODE, certeza.motivo, ""
    final = "deb" if arch.FIM_DE_PACOTE.search(caminho) else caminho.rsplit(".", 1)[-1].lower()
    for finais, frase in POR_FINAL.items():
        if final in finais:
            return CONFIRA, frase, ""
    return CONFIRA, O_QUE_E.get(repetidos.tipo(caminho), "É um arquivo seu.") + " Só você sabe se ainda quer.", ""


def pessoal(caminho):
    """Vídeos, Imagens, Documentos... Fora delas, um arquivo igual a outro pode ser peça de um jogo ou de um projeto."""
    casa = os.path.realpath(espaco.casa())
    pastas = espaco.pastas_do_usuario({"VIDEOS": "Vídeos", "PICTURES": "Imagens", "MUSIC": "Músicas", "DOWNLOAD": "Downloads",
                                       "DOCUMENTS": "Documentos", "DESKTOP": "Área de trabalho"}).values()
    return any(os.path.realpath(p) != casa and caminho.startswith(p + os.sep) for p in pastas)


def certeza_de_copia(caminho, original, tamanho, quando=()):
    """None se houver qualquer dúvida. `quando` são as datas dos dois na hora em que o conteúdo foi comparado."""
    if not repetidos.tipo(caminho) or not pessoal(caminho) or reservado(caminho):
        return None
    try:
        marcas = {c: marca(c) for c in (caminho, original)}
    except OSError:
        return None
    if any(m[2] != tamanho for m in marcas.values()) or marcas[caminho][:2] == marcas[original][:2]:
        return None
    if any(abs(m[3] / 1e9 - q) > 1 for m, q in zip(marcas.values(), quando)):
        return None
    pasta = os.path.dirname(original)
    onde = "na mesma pasta" if os.path.dirname(caminho) == pasta else f"em {limpeza.curto(pasta)}"
    return Certeza(f"É igualzinho a “{os.path.basename(original)}”, que continua {onde}.", original, marcas)


def certezas_do_retrato(retrato):
    """O que a leitura do disco já conferiu em Downloads."""
    achadas = {}
    for a in retrato.esquecidos:
        if a.original:
            if c := certeza_de_copia(a.caminho, a.original, a.tamanho):
                achadas[a.caminho] = c
        elif a.instalado:
            try:
                achadas[a.caminho] = Certeza("É o instalador de um programa que você já tem. Se precisar de novo, é só baixar.", "", {a.caminho: marca(a.caminho)})
            except OSError:
                pass
    return achadas


def certezas_dos_repetidos(grupos):
    achadas = {}
    for g in grupos:
        fica, *copias = g.copias
        for c in copias:
            if certeza := certeza_de_copia(c.caminho, fica.caminho, g.tamanho, (c.quando, fica.quando)):
                achadas[c.caminho] = certeza
    return achadas


def somar_certezas(antes, dos_repetidos):
    """Junta as duas buscas sem deixar que uma marque como sobra justamente o arquivo que a outra mandou ficar."""
    falados = set(dos_repetidos) | {c.original for c in dos_repetidos.values()}
    return {k: c for k, c in antes.items() if k not in falados and c.original not in falados} | dos_repetidos


def sem_ele(certezas, caminho):
    """Tira do que pode sair o arquivo apagado e tudo o que só podia sair porque ele ficava."""
    return {k: c for k, c in certezas.items() if caminho not in (k, c.original)}


def pode_sair(certezas):
    """Os itens de "O que pode sair", do maior para o menor, sem o que mudou desde a busca."""
    itens = []
    for caminho, c in certezas.items():
        try:
            if all(marca(x) == m for x, m in c.marcas.items()) and avaliar(caminho, False, certezas, config.protegidas())[0] == PODE:
                itens.append(Item(os.path.basename(caminho), caminho, c.marcas[caminho][2], False, PODE, c.motivo, c.marcas[caminho][3] / 1e9, "", c.marcas[caminho]))
        except OSError:
            continue
    return sorted(itens, key=lambda i: -i.tamanho)


# ----- o que tem dentro -----

def juntar(itens):
    """Os maiores primeiro, e os pequenos somados em um bloco só."""
    itens = sorted((i for i in itens if i.tamanho > 0), key=lambda i: -i.tamanho)
    minimo = sum(i.tamanho for i in itens) / 150
    grandes = [i for n, i in enumerate(itens) if n < MAXIMO and (i.tamanho >= minimo or i.aviso == PODE)]
    if len(itens) - len(grandes) < 2:
        return itens
    resto = [i for i in itens if i not in grandes]
    pasta = os.path.dirname(resto[0].caminho)
    return [*grandes, Item("Itens menores", pasta, sum(i.tamanho for i in resto), True, CONFIRA,
                           f"São {len(resto)} itens pequenos somados. Abra a pasta para ver um por um.")]


def olhar(pasta, certezas=None, pular=()):
    """Um item para cada coisa que está direto em `pasta`."""
    aparelho, vistos, itens, protegidas = os.stat(espaco.casa()).st_dev, set(), [], config.protegidas()
    ocultos = 0
    for e in os.scandir(pasta):
        try:
            s = e.stat(follow_symlinks=False)
            e_pasta = e.is_dir(follow_symlinks=False)
            if s.st_dev != aparelho or os.path.realpath(e.path) in pular or not (e_pasta or stat.S_ISREG(s.st_mode)):
                continue
            tamanho = s.st_blocks * 512 + (espaco.percorrer(e.path, aparelho, vistos) if e_pasta else 0)
        except OSError:
            continue
        if reservado(e.path):
            ocultos += tamanho
            continue
        aviso, motivo, destino = avaliar(e.path, e_pasta, certezas, protegidas)
        itens.append(Item(e.name, e.path, tamanho, e_pasta, aviso, motivo, s.st_mtime, destino, () if e_pasta else (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)))
    itens = juntar(itens)
    if ocultos:
        itens.append(Item("Dados dos programas", "", ocultos, True, NAO, "Aqui ficam as contas, as senhas e as configurações dos seus programas. O que dá "
                          "para limpar com segurança aparece na tela Limpeza.", destino="limpeza"))
    return sorted(itens, key=lambda i: -i.tamanho)


def olhar_sistema(total):
    """Só para mostrar: nada aqui pode ser apagado pelo Faxina."""
    aparelho, vistos, itens = os.stat(espaco.casa()).st_dev, set(), []
    apps = "Apagar por aqui quebraria os programas. Para tirar um deles, use a tela Aplicativos, que faz backup antes."
    for nome, caminhos, motivo, destino in (
            ("Memória de reserva", ("/swapfile", "/swap.img", "/swap"), "O computador usa este espaço quando a memória enche.", ""),
            ("Aplicativos Flatpak", ("/var/lib/flatpak",), apps, "apps"),
            ("Aplicativos Snap", ("/var/lib/snapd",), apps, "apps"),
            ("Programas instalados à parte", ("/opt",), apps, "apps"),
            ("Sistema e programas", ("/usr", "/boot"), "É o próprio Linux e as peças que os programas usam. Sem isso, o computador não liga.", "apps")):
        soma = 0
        for c in caminhos:
            try:
                s = os.lstat(c)
            except OSError:
                continue
            if s.st_dev == aparelho:
                soma += espaco.percorrer(c, aparelho, vistos) if stat.S_ISDIR(s.st_mode) else s.st_blocks * 512
        if soma:
            itens.append(Item(nome, "", soma, True, NAO, motivo, destino=destino))
    if (resto := total - sum(i.tamanho for i in itens)) > 0 and os.path.isdir(nix.LOJA):
        # Medir a loja leva minutos, e o número só mudaria de nome. Quem sabe o que pode sair dela é o próprio Nix.
        itens.append(Item("Nix e outras partes do sistema", "", resto, True, NAO, "A maior parte costuma ser a loja do Nix, em /nix/store, onde ficam os programas e as versões "
                          "anteriores do sistema. Apagar algo de lá à mão quebra os programas."))
    elif resto > 0:
        itens.append(Item("Outras partes do sistema", "", resto, True, NAO, "Registros, bancos de dados e arquivos que o sistema mantém sozinho. O que dá para "
                          "limpar com segurança aparece na tela Limpeza.", destino="limpeza"))
    return sorted((i for i in itens if i.tamanho >= 10**6), key=lambda i: -i.tamanho)


def abrir_parte(nome, bytes_, certezas=None):
    """O que tem em uma das partes do disco: Vídeos, Sistema e aplicativos..."""
    if nome == SISTEMA:
        return olhar_sistema(bytes_)
    especiais = espaco.pastas_do_usuario()
    if nome == SEUS:
        casa = os.path.realpath(espaco.casa())
        return olhar(espaco.casa(), certezas, {os.path.realpath(c) for c in especiais.values()} - {casa})
    return olhar(caminho_da_parte(nome), certezas)


def caminho_da_parte(nome):
    chave = next((k for k, n in espaco.CATEGORIAS if n == nome), None)
    return espaco.pastas_do_usuario()[chave] if chave else espaco.casa() if nome == SEUS else ""


# ----- lixeira, com as travas -----

def conferir(caminho, certeza=None, marca_vista=()):
    """Levanta Falha se este arquivo não puder sair, ou se não for mais o mesmo que a pessoa viu."""
    aviso, motivo, _ = avaliar(caminho, False, protegidas=config.protegidas())
    if aviso == NAO:
        raise Falha(motivo)
    try:
        agora = marca(caminho)
        comum = stat.S_ISREG(os.lstat(caminho).st_mode)
    except OSError as e:
        raise Falha("O arquivo não está mais lá.") from e
    if not comum:
        raise Falha("O Faxina só apaga arquivo por arquivo, nunca uma pasta inteira.")
    if marca_vista and tuple(marca_vista) != agora:
        raise Falha("O arquivo mudou depois que você abriu esta tela. Olhe de novo antes de apagar.")
    if not certeza:
        return
    for c, antes in certeza.marcas.items():
        try:
            igual = marca(c) == tuple(antes)
        except OSError:
            igual = False
        if not igual:
            raise Falha("O arquivo mudou depois da busca, então ficou no lugar." if c == caminho
                        else "A outra cópia mudou ou não está mais lá, então esta ficou no lugar.")
    if not certeza.original and not espaco.pacote_instalado(caminho):
        raise Falha("O programa deste instalador não está mais no computador, então ele ficou no lugar.")


def tirar(caminho, certeza=None, marca_vista=()):
    """Confere tudo de novo e manda para a lixeira. Devolve o que `espaco.desfazer` precisa."""
    conferir(caminho, certeza, marca_vista)
    return espaco.para_lixeira(caminho)


# ----- o último resultado, para a tela não abrir vazia -----

def arquivo():
    return os.path.join(limpeza.pasta_cache(), "faxina", "espaco.json")


def guardar(retrato):
    """Só os totais. Nenhum nome de arquivo é guardado."""
    try:
        os.makedirs(os.path.dirname(arquivo()), mode=0o700, exist_ok=True)
        with open(arquivo() + ".novo", "w", encoding="utf-8") as arq:
            json.dump({"quando": int(time.time()), "total": retrato.total, "livre": retrato.livre, "partes": retrato.partes}, arq, ensure_ascii=False)
        os.replace(arquivo() + ".novo", arquivo())
    except OSError:
        pass


def lembrar():
    """(retrato, quando) da última vez, ou None."""
    try:
        with open(arquivo(), encoding="utf-8") as arq:
            d = json.load(arq)
        nomes = {n for _, n in espaco.CATEGORIAS} | {SEUS, SISTEMA}
        partes = [(n, int(b)) for n, b in d["partes"] if n in nomes and b >= 0]
        if not partes or not 0 <= d["livre"] <= d["total"] or not d["total"]:
            return None
        return espaco.Retrato(int(d["total"]), int(d["livre"]), partes), float(d["quando"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


# ----- desenho -----

def repartir(tamanhos, largura, altura):
    """Retângulos (x, y, largura, altura) o mais quadrados possível, na mesma ordem dos tamanhos (do maior para o menor)."""
    soma = sum(tamanhos)
    if soma <= 0 or largura <= 0 or altura <= 0:
        return [(0, 0, 0, 0)] * len(tamanhos)
    areas = [t * largura * altura / soma for t in tamanhos]
    x, y, w, h, i, saida = 0.0, 0.0, float(largura), float(altura), 0, []

    def pior(fila, lado):
        s = sum(fila)
        return max(max(lado * lado * a / (s * s), s * s / (lado * lado * a)) if a > 0 else float("inf") for a in fila)
    while i < len(areas):
        lado, fila = max(1e-6, min(w, h)), [areas[i]]
        i += 1
        while i < len(areas) and pior([*fila, areas[i]], lado) <= pior(fila, lado):
            fila.append(areas[i])
            i += 1
        grossura, anda = sum(fila) / lado, 0.0
        for a in fila:
            comprido = a / grossura if grossura else 0
            saida.append((x, y + anda, grossura, comprido) if w >= h else (x + anda, y, comprido, grossura))
            anda += comprido
        if w >= h:
            x, w = x + grossura, w - grossura
        else:
            y, h = y + grossura, h - grossura
    return saida
