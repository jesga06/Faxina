# SPDX-License-Identifier: MIT
"""Espaço: o mapa do disco, o que pode sair e as listas de arquivos.

Nada sai daqui sem a janela de confirmação, e quem decide se pode é o mapa.py, não esta tela.
"""

import datetime
import os
import threading
import time

from . import espaco, historico, limpeza, mapa, repetidos
from .base import Adw, Barra, Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango, coluna, em_segundo_plano, esc, lista, pagina, texto
from .tela_repetidos import Repetidos
from .telas import pilulas, tamanho

CORES = {"Vídeos": "#62a0ea", "Imagens": "#f08cc0", "Músicas": "#33d17a", "Downloads": "#ff9f43",
         mapa.SEUS: "#a6a6ae", mapa.SISTEMA: "#c9a0e8"}
ICONES = {"Vídeos": "film-strip", "Imagens": "image", "Músicas": "music-notes", "Downloads": "download-simple", mapa.SEUS: "folder", mapa.SISTEMA: "hard-drive"}
# aviso: (nome, cor do bloco, ícone, cor do ícone na etiqueta, classe do texto, explicação)
AVISOS = {
    mapa.PODE: ("Pode apagar", "#7fd6a4", "check-circle-fill", "#33d17a", "bom",
                "O Faxina conferiu: é uma cópia idêntica ou o instalador de um programa que você já tem. Não vai fazer falta."),
    mapa.CONFIRA: ("Confira antes", "#ead9a4", "eye-fill", "#ffb04d", "atencao",
                   "É um arquivo seu, e não tem nada de errado com ele. Só você sabe se ainda quer."),
    mapa.NAO: ("Não mexa", "#e8a39d", "lock-fill", "#ff8a80", "remover",
               "O computador ou os programas precisam dele. Está travado, então não dá para apagar sem querer."),
}
TINTA = "#1c1c1f"  # os blocos são claros nos dois temas
NOMES_NA_PERGUNTA = 6


def cor(codigo):
    c = Gdk.RGBA()
    c.parse(codigo)
    return c


def visto(quando):
    dia, hoje = datetime.datetime.fromtimestamp(quando), datetime.date.today()
    distancia = (hoje - dia.date()).days
    return f"Visto {'hoje' if distancia == 0 else 'ontem' if distancia == 1 else dia.strftime('em %d/%m')} às {dia:%H:%M}"


class Rosto(Gtk.Widget):
    """O que aparece em um bloco. Mostra só o que cabe, por isso é desenhado em vez de montado com rótulos."""

    __gtype_name__ = "FaxinaRosto"

    def __init__(self, nome, valor, icone="", aviso=""):
        super().__init__(hexpand=True, vexpand=True, overflow=Gtk.Overflow.HIDDEN)
        self.nome, self.valor, self.icone, self.aviso = nome, valor, icone, aviso

    def do_measure(self, _orientacao, _outro):
        return 0, 0, -1, -1

    def escrever(self, tela, conteudo, x, y, largura, tinta, escala, peso, quebra=1):
        """Desenha terminando em `y` se `quebra` for negativo (de baixo para cima). Devolve a altura."""
        escrita = self.create_pango_layout(conteudo)
        fonte = self.get_pango_context().get_font_description().copy()
        (fonte.set_absolute_size if fonte.get_size_is_absolute() else fonte.set_size)(int(fonte.get_size() * escala))
        fonte.set_weight(peso)
        escrita.set_font_description(fonte)
        sem_hifen = Pango.AttrList()
        sem_hifen.insert(Pango.attr_insert_hyphens_new(False))
        escrita.set_attributes(sem_hifen)
        if largura:
            escrita.set_width(int(largura * Pango.SCALE))
            escrita.set_ellipsize(Pango.EllipsizeMode.END)
            escrita.set_wrap(Pango.WrapMode.WORD_CHAR)
            escrita.set_height(-abs(quebra))
        w, h = escrita.get_pixel_size()
        if tela:
            tela.save()
            tela.translate(Graphene.Point().init(x, y - h if quebra < 0 else y))
            tela.append_layout(escrita, tinta)
            tela.restore()
        return w, h

    def desenhar_icone(self, tela, nome, x, y, lado, tinta):
        desenho = Gtk.IconTheme.get_for_display(self.get_display()).lookup_icon(
            f"ph-{nome}-symbolic", None, lado, self.get_scale_factor(), Gtk.TextDirection.NONE, Gtk.IconLookupFlags.FORCE_SYMBOLIC)
        tela.save()
        tela.translate(Graphene.Point().init(x, y))
        desenho.snapshot_symbolic(tela, lado, lado, [tinta])
        tela.restore()

    def do_snapshot(self, tela):
        w, h, tinta = self.get_width(), self.get_height(), cor(TINTA)
        margem = 14 if min(w, h) >= 110 else 9
        util = w - 2 * margem
        if util < 22 or h < 26:
            return
        grande = w >= 190 and h >= 200
        chao = h - margem
        _, altura_valor = self.escrever(None, self.valor, 0, 0, 0, tinta, 1.9 if grande else 1.0, Pango.Weight.HEAVY if grande else Pango.Weight.BOLD)
        largura_valor = self.escrever(None, self.valor, 0, 0, 0, tinta, 1.9 if grande else 1.0, Pango.Weight.HEAVY if grande else Pango.Weight.BOLD)[0]
        topo = margem
        # A etiqueta vem primeiro: é ela que diz o que fazer, e não pode sumir para dar lugar ao nome.
        if self.aviso:
            nome, _, icone, tom, _, _ = AVISOS[self.aviso]
            lw, lh = self.escrever(None, nome, 0, 0, 0, tinta, 0.85, Pango.Weight.BOLD)
            if lw + 34 <= util and h >= 2 * margem + lh + 8 + altura_valor:
                forma = Gsk.RoundedRect()
                forma.init_from_rect(Graphene.Rect().init(margem - 3, margem - 3, lw + 36, lh + 8), (lh + 8) / 2)
                tela.push_rounded_clip(forma)
                tela.append_color(cor(TINTA), Graphene.Rect().init(margem - 3, margem - 3, lw + 36, lh + 8))
                tela.pop()
                self.desenhar_icone(tela, icone, margem + 4, margem + 1 + (lh - 16) / 2, 16, cor(tom))
                self.escrever(tela, nome, margem + 25, margem + 1, 0, cor("#ffffff"), 0.85, Pango.Weight.BOLD)
                topo = margem + lh + 10
            else:
                self.desenhar_icone(tela, icone, margem, margem, 16, tinta)
                topo = margem + 20
        elif self.icone and h >= 80:
            self.desenhar_icone(tela, self.icone, margem, margem, 24 if min(w, h) >= 110 else 18, tinta)
            topo = margem + 28
        if largura_valor <= util and chao - altura_valor >= topo:
            self.escrever(tela, self.valor, margem, chao, 0, tinta, 1.9 if grande else 1.0, Pango.Weight.HEAVY if grande else Pango.Weight.BOLD, -1)
            chao -= altura_valor + 1
        maior = max(self.escrever(None, p, 0, 0, 0, tinta, 0.95, Pango.Weight.MEDIUM)[0] for p in self.nome.split() or [""])
        for linhas_ in (2, 1) if maior <= util else (1,):  # não parte uma palavra no meio
            _, altura = self.escrever(None, self.nome, 0, 0, util, tinta, 0.95, Pango.Weight.MEDIUM, linhas_)
            if util >= 40 and chao - altura >= topo:
                self.escrever(tela, self.nome, margem, chao, util, tinta, 0.95, Pango.Weight.MEDIUM, -linhas_)
                break


class Mapa(Gtk.Widget):
    """Blocos que ocupam a tela na proporção do disco. Cada um é um botão, então funciona com teclado e leitor de tela."""

    __gtype_name__ = "FaxinaMapa"
    VAO = 6

    def __init__(self, altura):
        super().__init__(hexpand=True, valign=Gtk.Align.START)
        self.altura, self.blocos = altura, []

    def definir(self, blocos):
        """[(nome, bytes, classe, ícone, aviso, ao_clicar)], do maior para o menor."""
        self.limpar()
        # Em um disco quase vazio, o sistema engole a tela. Ninguém pode ficar pequeno demais para ler e clicar.
        minimo = sum(b[1] for b in blocos) * (0.14 if len(blocos) <= 3 else 0.06 if len(blocos) <= 6 else 0.03)
        for nome, bytes_, classe, icone, aviso, ao_clicar in blocos:
            valor = tamanho(bytes_)
            fala = ", ".join(x for x in (nome, valor, AVISOS[aviso][0] if aviso else "") if x)
            b = Gtk.Button(child=Rosto(nome, valor, icone, aviso), css_classes=["bloco", classe], tooltip_text=fala)
            b.update_property([Gtk.AccessibleProperty.LABEL], [fala])
            b.connect("clicked", self.ao_apertar, ao_clicar)
            b.set_parent(self)
            self.blocos.append((b, max(bytes_, minimo)))
        self.queue_resize()

    def ao_apertar(self, botao, ao_clicar):
        ao_clicar()

    def marcar(self, n):
        for i, (b, _) in enumerate(self.blocos):
            (b.add_css_class if i == n else b.remove_css_class)("escolhido")

    def limpar(self):
        for b, _ in self.blocos:
            b.unparent()
        self.blocos = []

    def do_dispose(self):
        self.limpar()

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.CONSTANT_SIZE

    def do_measure(self, orientacao, _outro):
        return (200, 560, -1, -1) if orientacao == Gtk.Orientation.HORIZONTAL else (self.altura, self.altura, -1, -1)

    def do_size_allocate(self, largura, altura, _base):
        meio = self.VAO / 2
        caixas = mapa.repartir([n for _, n in self.blocos], largura + self.VAO, altura + self.VAO)
        for (b, _), (x, y, w, h) in zip(self.blocos, caixas):
            r = Gdk.Rectangle()
            r.x, r.y = round(x), round(y)
            r.width, r.height = max(1, round(x + w) - r.x - int(2 * meio)), max(1, round(y + h) - r.y - int(2 * meio))
            b.measure(Gtk.Orientation.HORIZONTAL, -1)
            b.size_allocate(r, -1)

    def do_snapshot(self, tela):
        for b, _ in self.blocos:
            self.snapshot_child(b, tela)


def quadrado(aviso, lado=14, com_icone=False):
    nome, _, icone, *_ = AVISOS[aviso]
    caixa = Gtk.Box(css_classes=["amostra", f"aviso-{aviso}"], valign=Gtk.Align.START if com_icone else Gtk.Align.CENTER, width_request=lado, height_request=lado, hexpand=False)
    if com_icone:
        caixa.append(Gtk.Image(icon_name=f"ph-{icone}-symbolic", pixel_size=20, hexpand=True))
    return caixa


def explicacao_das_cores():
    """O balão do botão de informação."""
    tudo = coluna(16, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16, width_request=290)
    tudo.append(texto("O que as cores querem dizer", "chamada", xalign=0, wrap=True))
    for aviso, (nome, *_, frase) in AVISOS.items():
        linha = Gtk.Box(spacing=14)
        linha.append(quadrado(aviso, 40, True))
        escrita = coluna(2, hexpand=True)
        escrita.append(texto(nome, "forte", xalign=0))
        escrita.append(texto(frase, "apoio", xalign=0, wrap=True, max_width_chars=36))
        linha.append(escrita)
        tudo.append(linha)
    tudo.append(Gtk.Separator())
    tudo.append(texto("Pode clicar à vontade: olhar não apaga nada. O que você tirar vai para a lixeira, e dá para voltar atrás.",
                      "apoio", xalign=0, wrap=True, max_width_chars=42))
    return Gtk.Popover(child=tudo)


class Painel(Gtk.Box):
    """O que é o bloco escolhido, por que tem aquela cor e o que dá para fazer com ele."""

    __gtype_name__ = "FaxinaPainel"

    def __init__(self, dono):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, css_classes=["cartao"], width_request=264)
        self.dono = dono

    def limpar(self):
        while filho := self.get_first_child():
            self.remove(filho)

    def dica(self, frase):
        self.limpar()
        self.append(texto(frase, "apoio", wrap=True, xalign=0, width_chars=24, max_width_chars=24))

    def mostrar(self, i):
        self.limpar()

        def escrever(conteudo, *classes):
            t = texto(conteudo, *classes, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, width_chars=18, max_width_chars=26)
            self.append(t)
            return t
        escrever(i.nome, "chamada")
        if i.caminho:
            escrever(limpeza.curto(i.caminho if i.nome == "Itens menores" else os.path.dirname(i.caminho)), "apoio")
        self.append(texto(tamanho(i.tamanho), "tamanho-grande", "numero", xalign=0))
        self.append(Gtk.Separator(margin_top=4, margin_bottom=4))
        nome, _, icone, _, classe, _ = AVISOS[i.aviso]
        etiqueta = Gtk.Box(spacing=8, css_classes=[classe])
        etiqueta.append(Gtk.Image(icon_name=f"ph-{icone}-symbolic", pixel_size=20))
        etiqueta.append(texto(nome, "forte"))
        self.append(etiqueta)
        escrever(i.motivo)
        if i.quando and not i.pasta:
            escrever(f"Mexido {espaco.ha_quanto(max(0, time.time() - i.quando))}", "apoio", "menor")
        self.append(Gtk.Box(vexpand=True))
        if i.pasta and i.caminho and i.nome != "Itens menores" and i.aviso != mapa.NAO:
            self.botao("Ver o que tem dentro", "ph-magnifying-glass-symbolic", "principal", lambda: self.dono.entrar(i.nome, i.tamanho, i.caminho))
        if i.caminho:
            self.botao("Abrir a pasta", "ph-folder-open-symbolic", "adicionar", lambda: self.dono.abrir(i.caminho, not i.pasta))
        if i.destino:
            self.botao({"apps": "Ir para Aplicativos", "limpeza": "Ir para a Limpeza"}[i.destino], "ph-caret-left-symbolic", "adicionar",
                       lambda: self.dono.janela.abrir(i.destino), virar=True)
        if i.caminho and not i.pasta and i.aviso != mapa.NAO:
            self.botao("Mandar para a lixeira", "ph-trash-symbolic", "principal", lambda: self.dono.pedir([i]))

    def botao(self, rotulo, icone, classe, fazer, virar=False):
        caixa = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        if not virar:
            caixa.append(Gtk.Image(icon_name=icone, pixel_size=18))
        caixa.append(texto(rotulo))
        b = Gtk.Button(child=caixa, css_classes=[classe])
        b.connect("clicked", lambda *_: fazer())
        self.append(b)


def resumo_disco(disco, *, margem=0):
    caixa = Gtk.Box(spacing=16, margin_top=margem, margin_bottom=margem, margin_start=margem, margin_end=margem)
    caixa.append(Gtk.Image(icon_name="ph-hard-drive-symbolic", pixel_size=32, css_classes=["cor-espaco"]))
    dados = coluna(6, hexpand=True)
    cabeca = Gtk.Box(spacing=10)
    cabeca.append(texto(os.path.basename(disco.pasta), "chamada", xalign=0, hexpand=True,
                        ellipsize=Pango.EllipsizeMode.MIDDLE))
    cabeca.append(texto(f"{tamanho(disco.livre)} livres", "forte", "numero"))
    dados.append(cabeca)
    caminho = disco.pasta + (" · Somente leitura" if disco.leitura else "")
    dados.append(texto(caminho, "apoio", "menor", xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE))
    fracao = disco.usado / disco.total if disco.total else 0
    dados.append(Gtk.ProgressBar(fraction=fracao, css_classes=["uso-disco"]))
    dados.append(texto(f"{tamanho(disco.usado)} usados de {tamanho(disco.total)}", "apoio", "numero", xalign=0))
    caixa.append(dados)
    return caixa


class Espaco(Adw.Bin):
    __gtype_name__ = "FaxinaEspaco"

    def __init__(self, janela):
        super().__init__()
        self.janela, self.lendo, self.retrato, self.quando, self.aba = janela, False, None, 0, "mapa"
        self.certezas, self.trilha, self.itens, self.pedido = {}, [], [], 0
        self.parar_busca, self.buscando, self.buscou = threading.Event(), False, False
        self.pilha = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120, vhomogeneous=False)
        self.pilha.add_named(self.montar_inicio(), "inicio")
        self.pilha.add_named(self.montar_dentro(), "dentro")
        self.pilha.add_named(self.montar_sair(), "sair")
        self.parar_disco = threading.Event()
        self.discos = coluna(16)
        self.pilha.add_named(pagina(self.discos, 850), "discos")
        self.set_child(self.pilha)
        self.connect("map", lambda *_: self.ao_abrir())
        self.connect("unmap", lambda *_: self.parar_busca.set())
        self.connect("unmap", lambda *_: self.parar_disco.set())

    # ----- montagem -----

    def montar_inicio(self):
        tudo = coluna(16)
        cartao = coluna(14, css_classes=["cartao"])
        topo = Gtk.Box(spacing=12)
        self.titulo = texto("Calculando…", "chamada", xalign=0, wrap=True, hexpand=True)
        self.idade = texto("", "apoio", "menor", xalign=1, wrap=True, justify=Gtk.Justification.RIGHT)
        topo.append(self.titulo)
        topo.append(self.idade)
        outros = Gtk.Button(label="Outros discos", valign=Gtk.Align.CENTER)
        outros.connect("clicked", lambda *_: self.ver_discos())
        topo.append(outros)
        cartao.append(topo)
        self.barra = Barra(14, 3)
        cartao.append(self.barra)
        self.legenda = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=16, row_spacing=6, max_children_per_line=3,
                                   min_children_per_line=1, homogeneous=False)
        cartao.append(self.legenda)
        tudo.append(cartao)

        self.sobra = Gtk.Box(spacing=16, css_classes=["cartao"], visible=False)
        self.sobra.append(Gtk.Image(icon_name="ph-check-circle-fill-symbolic", pixel_size=28, css_classes=["bom"]))
        escrita = coluna(2, hexpand=True, valign=Gtk.Align.CENTER)
        self.sobra_titulo = texto("", "forte", xalign=0, wrap=True)
        self.sobra_frase = texto("", "apoio", xalign=0, wrap=True)
        escrita.append(self.sobra_titulo)
        escrita.append(self.sobra_frase)
        self.sobra.append(escrita)
        ver = Gtk.Button(label="Ver o que é", css_classes=["principal"], valign=Gtk.Align.CENTER)
        ver.connect("clicked", lambda *_: self.abrir_sair())
        self.sobra.append(ver)
        tudo.append(self.sobra)

        self.filtros = pilulas([("Mapa", "mapa"), ("Arquivos grandes", "grandes"), ("Pastas", "pastas"), ("Esquecidos em Downloads", "esquecidos"),
                                ("Repetidos", "repetidos")], self.trocar)
        tudo.append(self.filtros)
        self.mapa = Mapa(390)
        self.mapa.set_visible(False)
        tudo.append(self.mapa)
        self.repetidos = Repetidos(self.janela)
        self.repetidos.set_visible(False)
        tudo.append(self.repetidos)
        self.lista = lista(visible=False)
        self.estado = texto("Olhando as suas pastas…", "apoio", margin_top=20, wrap=True, justify=Gtk.Justification.CENTER)
        tudo.append(self.lista)
        tudo.append(self.estado)
        self.rodape = texto("", "apoio", "menor", wrap=True, justify=Gtk.Justification.CENTER)
        tudo.append(self.rodape)
        return pagina(tudo, 850)

    def ver_discos(self, disco=None):
        self.parar_disco.set()
        self.parar_disco = parar = threading.Event()
        self.pilha.set_visible_child_name("discos")
        if disco:
            self.janela.subtela(disco.pasta, "Outros discos", self.ver_discos)
        else:
            self.janela.subtela("Outros discos", "Espaço", self.ao_inicio)
        while filho := self.discos.get_first_child():
            self.discos.remove(filho)
        if disco:
            resumo = resumo_disco(disco)
            resumo.add_css_class("cartao")
            self.discos.append(resumo)
        aviso = Gtk.Box(spacing=10)
        giro = Gtk.Spinner(spinning=True)
        aviso.append(giro)
        estado = texto("Analisando pastas…" if disco else "Procurando discos…", "apoio", xalign=0, wrap=True)
        aviso.append(estado)
        self.discos.append(aviso)

        def pronto(resultado, erro):
            if parar.is_set():
                return
            giro.set_spinning(False)
            giro.set_visible(False)
            if erro:
                estado.set_label("Não deu para ler o disco. Confira se ele ainda está conectado e se você tem acesso.")
            elif disco:
                self.discos.remove(aviso)
                self.mostrar_disco(resultado)
                self.discos.append(texto("Só para consulta. A análise ignora pastas sem acesso, itens ocultos na raiz e outros discos.",
                                         "apoio", "menor", xalign=0, wrap=True))
            elif resultado:
                estado.set_label("Escolha um disco para ver quais pastas e arquivos ocupam mais espaço.")
                discos = lista()
                self.discos.append(discos)
                for d in resultado:
                    conteudo = resumo_disco(d, margem=16)
                    conteudo.append(Gtk.Image(icon_name="go-next-symbolic", css_classes=["apoio"]))
                    linha = Gtk.ListBoxRow(child=conteudo, selectable=False)
                    linha.update_property([Gtk.AccessibleProperty.LABEL], [f"Analisar {d.pasta}, {tamanho(d.livre)} livres"])
                    discos.append(linha)
                discos.connect("row-activated", lambda _, linha: self.ver_discos(resultado[linha.get_index()]))
            else:
                estado.set_label("Nenhum outro disco disponível. Depois de conectar um disco, abra esta tela de novo.")

        em_segundo_plano(lambda: espaco.analisar_disco(disco, parar.is_set) if disco else espaco.discos(), pronto)

    def mostrar_disco(self, r):
        pastas = [(nome, c, n) for nome, c, n in r.pastas if n]
        if pastas:
            self.discos.append(texto("Maiores pastas", "chamada", xalign=0))
            categorias = list(CORES)
            blocos = []
            linhas = lista()
            for i, (nome, c, n) in enumerate(pastas[:30]):
                linha = self.criar(nome, "", n, c, None)
                if i < 8:
                    categoria = categorias[i % len(categorias)]
                    cor = CORES[categoria]
                    linha.add_prefix(Barra(12, 0, [(cor, 1)], 12))
                    estilo = ICONES[categoria]
                    blocos.append((nome, n, f"parte-{estilo}", "folder", "", lambda c=c: self.abrir(c, False)))
                linhas.append(linha)
            painel = Mapa(164)
            painel.definir(blocos)
            self.discos.append(painel)
            self.discos.append(linhas)
        self.discos.append(texto("Arquivos grandes", "chamada", xalign=0))
        if not r.grandes:
            self.discos.append(texto("Nenhum arquivo com mais de 100 MB nas pastas analisadas.", "apoio", xalign=0, wrap=True))
            return
        linhas = lista()
        for a in r.grandes:
            linhas.append(self.criar(os.path.basename(a.caminho), a.detalhe, a.tamanho, os.path.dirname(a.caminho), None))
        self.discos.append(linhas)

    def montar_dentro(self):
        tudo = coluna(16)
        topo = Gtk.Box(spacing=12)
        self.dentro_titulo = texto("", "chamada", xalign=0, wrap=True, hexpand=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
        topo.append(self.dentro_titulo)
        legenda = Gtk.Box(spacing=16)
        for aviso in AVISOS:
            item = Gtk.Box(spacing=7)
            item.append(quadrado(aviso))
            item.append(texto(AVISOS[aviso][0], "apoio"))
            legenda.append(item)
        self.info = Gtk.MenuButton(icon_name="ph-info-symbolic", popover=explicacao_das_cores(), css_classes=["informacao"], valign=Gtk.Align.CENTER,
                                   tooltip_text="O que as cores querem dizer")
        legenda.append(self.info)
        topo.append(legenda)
        tudo.append(topo)
        corpo = Gtk.Box(spacing=16, vexpand=False)
        self.dentro_mapa = Mapa(520)
        self.dentro_estado = texto("", "apoio", hexpand=True, wrap=True, justify=Gtk.Justification.CENTER, margin_top=60, margin_bottom=60)
        corpo.append(self.dentro_mapa)
        corpo.append(self.dentro_estado)
        self.painel = Painel(self)
        corpo.append(self.painel)
        tudo.append(corpo)
        # Sem largura para os dois lado a lado, a explicação vai para baixo do mapa.
        self.dentro_corpo, self.dentro_rolagem = corpo, pagina(tudo, 850)
        caixa = Adw.BreakpointBin(width_request=300, height_request=200, child=self.dentro_rolagem)
        estreita = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640px"))
        estreita.add_setter(corpo, "orientation", Gtk.Orientation.VERTICAL)
        estreita.add_setter(topo, "orientation", Gtk.Orientation.VERTICAL)
        estreita.add_setter(self.dentro_mapa, "height-request", 400)
        caixa.add_breakpoint(estreita)
        return caixa

    def montar_sair(self):
        tudo = coluna(16)
        topo = coluna(2)
        self.sair_titulo = texto("", "chamada", xalign=0, wrap=True)
        topo.append(self.sair_titulo)
        self.sair_frase = texto("", "apoio", xalign=0, wrap=True)
        topo.append(self.sair_frase)
        tudo.append(topo)
        self.sair_lista = lista()
        tudo.append(self.sair_lista)
        self.sair_botao = Gtk.Button(label="Nada marcado", css_classes=["principal"], halign=Gtk.Align.END, sensitive=False)
        self.sair_botao.connect("clicked", lambda *_: self.pedir(self.marcados()))
        tudo.append(self.sair_botao)
        outro = Gtk.Box(spacing=16, css_classes=["cartao"])
        outro.append(Gtk.Image(icon_name="ph-broom-duotone-symbolic", pixel_size=28, css_classes=["cor-limpeza"]))
        escrita = coluna(2, hexpand=True, valign=Gtk.Align.CENTER)
        escrita.append(texto("Arquivos temporários", "forte", xalign=0, wrap=True))
        escrita.append(texto("Esses saem pela tela Limpeza", "apoio", xalign=0, wrap=True))
        outro.append(escrita)
        ir = Gtk.Button(label="Abrir a Limpeza", css_classes=["adicionar"], valign=Gtk.Align.CENTER)
        ir.connect("clicked", lambda *_: self.janela.abrir("limpeza"))
        outro.append(ir)
        tudo.append(outro)
        self.sair_caixas = []
        return pagina(tudo, 850)

    # ----- leitura -----

    def ao_abrir(self):
        if not self.retrato and (lembrado := mapa.lembrar()):
            self.retrato, quando = lembrado
            self.idade.set_label(visto(quando) + ". Atualizando…")
            self.mostrar()
        if not self.quando or time.monotonic() - self.quando > 120:
            self.carregar()
        elif not self.buscou:
            self.buscar_copias()

    def carregar(self):
        if self.lendo:
            return
        self.lendo = True

        def pronto(resultado, erro):
            self.lendo = False
            if erro:
                self.janela.anotar(erro)
                if self.retrato:
                    self.idade.set_label("Não deu para atualizar agora")
                    return
                self.titulo.set_label("Não deu para calcular")
                self.estado.set_label("Tente de novo daqui a pouco.")
                return
            self.retrato, achadas = resultado
            self.quando = time.monotonic()
            self.idade.set_label("")
            self.certezas = mapa.somar_certezas(achadas, {k: c for k, c in self.certezas.items() if c.original} if self.buscou else {})
            self.mostrar()
            if self.get_mapped() and not self.buscou:
                self.buscar_copias()

        def ler():
            retrato = espaco.retratar()
            mapa.guardar(retrato)
            return retrato, mapa.certezas_do_retrato(retrato)
        em_segundo_plano(ler, pronto)

    def buscar_copias(self):
        """Depois do mapa pronto, compara os arquivos para saber quais são cópias. Para se a pessoa sair da tela."""
        if self.buscando or not self.quando:
            return
        self.buscando = True
        self.parar_busca = parar = threading.Event()

        def pronto(resultado, erro):
            self.buscando = False
            if erro or parar.is_set():
                if erro:
                    self.janela.anotar(erro)
                self.mostrar_sobra()
                return
            self.buscou = True
            grupos, achadas = resultado
            self.receber_copias(grupos, achadas)

        def procurar():
            grupos = repetidos.procurar(parar=parar.is_set)
            return grupos, mapa.certezas_dos_repetidos(grupos)
        self.mostrar_sobra()
        em_segundo_plano(procurar, pronto)

    def receber_copias(self, grupos, achadas):
        if not self.repetidos.lendo and not self.repetidos.grupos:
            self.repetidos.mostrar(grupos, None)
        self.certezas = mapa.somar_certezas(self.certezas, achadas)
        self.mostrar_sobra()
        if self.pilha.get_visible_child_name() == "dentro" and achadas:
            self.reler()

    # ----- início -----

    def trocar(self, aba):
        self.aba = aba
        self.mostrar_lista()

    def mostrar(self):
        r = self.retrato
        self.titulo.set_label(f"{tamanho(r.total - r.livre)} usados, {tamanho(r.livre)} livres")
        partes = sorted(((nome, n) for nome, n in r.partes if n >= 10**6), key=lambda p: -p[1])
        self.barra.definir([(CORES[nome], n / r.total) for nome, n in partes] + [(None, r.livre / r.total)])
        self.legenda.remove_all()
        for nome, n in partes:
            item = Gtk.Box(spacing=8)
            item.append(Barra(12, 0, [(CORES[nome], 1)], 12))
            item.append(texto(nome))
            item.append(texto(tamanho(n), "apoio", "numero"))
            self.legenda.append(Gtk.FlowBoxChild(child=item, focusable=False))
        self.mapa.definir([(nome, n, f"parte-{ICONES[nome]}", ICONES[nome], "", lambda nome=nome, n=n: self.entrar(nome, n)) for nome, n in partes])
        self.mostrar_sobra()
        self.mostrar_lista()

    def mostrar_sobra(self):
        itens = mapa.pode_sair(self.certezas)
        self.sobra.set_visible(bool(itens))
        if itens:
            self.sobra_titulo.set_label(f"{tamanho(sum(i.tamanho for i in itens))} podem sair sem fazer falta")
            self.sobra_frase.set_label("Cópias idênticas e instaladores de programas que você já tem" + (". Ainda procurando…" if self.buscando else ""))

    def mostrar_lista(self):
        no_mapa, nos_repetidos = self.aba == "mapa", self.aba == "repetidos"
        self.legenda.set_visible(not no_mapa)
        self.mapa.set_visible(no_mapa and bool(self.retrato))
        self.repetidos.set_visible(nos_repetidos)
        self.rodape.set_label("Quanto maior o bloco, mais espaço ele ocupa. Clique em um para ver o que tem dentro." if no_mapa
                              else "O que você apagar daqui vai para a lixeira. O espaço volta quando ela for esvaziada.")
        self.rodape.set_visible(not no_mapa or bool(self.retrato))
        if no_mapa or nos_repetidos:
            self.lista.set_visible(False)
            self.estado.set_visible(no_mapa and not self.retrato)
            return
        if not self.quando:  # o resultado lembrado tem só os totais
            self.lista.set_visible(False)
            self.estado.set_label("Olhando as suas pastas…")
            self.estado.set_visible(True)
            return
        self.lista.remove_all()
        if self.aba == "pastas":
            for nome, caminho, n in self.retrato.pastas:
                self.lista.append(self.criar(nome, limpeza.curto(caminho) if caminho else "Configurações e arquivos internos. Não mexa por aqui", n, caminho, None))
        else:
            for a in getattr(self.retrato, self.aba):
                self.lista.append(self.criar(os.path.basename(a.caminho), a.detalhe, a.tamanho, a.caminho, a))
        vazio = self.lista.get_row_at_index(0) is None
        self.lista.set_visible(not vazio)
        self.estado.set_visible(vazio)
        self.estado.set_label("Nenhum arquivo com mais de 100 MB nas suas pastas." if self.aba == "grandes"
                              else "Nada esquecido em Downloads. Muito bem!")

    def criar(self, nome, detalhe, n, caminho, arquivo):
        linha = Adw.ActionRow(title=esc(nome), subtitle=esc(detalhe))
        linha.add_suffix(texto(tamanho(n), "forte", "numero"))
        if caminho:
            abrir = Gtk.Button(icon_name="ph-folder-open-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"], tooltip_text="Abrir a pasta")
            abrir.connect("clicked", lambda *_: self.abrir(caminho, arquivo is not None))
            linha.add_suffix(abrir)
        if arquivo:
            apagar = Gtk.Button(icon_name="ph-trash-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                                tooltip_text="Mandar para a lixeira")
            apagar.connect("clicked", lambda *_: self.pedir([mapa.Item(nome, caminho, n)]))
            linha.add_suffix(apagar)
        return linha

    def abrir(self, caminho, dentro):
        janelinha = Gtk.FileLauncher(file=Gio.File.new_for_path(caminho))
        (janelinha.open_containing_folder if dentro else janelinha.launch)(self.janela, None, None)

    # ----- entrar e voltar -----

    def ao_inicio(self):
        self.parar_disco.set()
        self.trilha = []
        self.pilha.set_visible_child_name("inicio")
        self.janela.subtela(None)

    def voltar(self):
        self.trilha = self.trilha[:-1]
        if self.trilha:
            self.reler()
        else:
            self.ao_inicio()

    def entrar(self, nome, bytes_, caminho=""):
        self.trilha.append((nome, bytes_, caminho))
        self.reler()

    def reler(self):
        """Mostra o último lugar da trilha."""
        nome, bytes_, caminho = self.trilha[-1]
        self.pilha.set_visible_child_name("dentro")
        self.janela.subtela(nome, self.trilha[-2][0] if len(self.trilha) > 1 else "Espaço", self.voltar)
        self.dentro_titulo.set_label(f"{tamanho(bytes_)} em {nome}")
        self.dentro_mapa.set_visible(False)
        self.dentro_estado.set_label("Olhando…")
        self.dentro_estado.set_visible(True)
        self.painel.dica("Clique em um bloco para saber o que é, onde está e se dá para apagar.")
        self.pedido += 1
        pedido, certezas = self.pedido, dict(self.certezas)

        def pronto(itens, erro):
            if pedido != self.pedido:
                return  # a pessoa já foi para outro lugar
            if erro:
                self.janela.anotar(erro)
            self.itens = itens or []
            self.dentro_estado.set_label("Não deu para olhar esta pasta." if erro else "Não tem nada aqui.")
            self.dentro_estado.set_visible(not self.itens)
            self.dentro_mapa.set_visible(bool(self.itens))
            if self.itens:
                soma = sum(i.tamanho for i in self.itens)
                self.trilha[-1] = (nome, soma, caminho)
                self.dentro_titulo.set_label(f"{tamanho(soma)} em {nome}")
            self.dentro_mapa.definir([(i.nome, i.tamanho, f"aviso-{i.aviso}", "", i.aviso, lambda n=n: self.escolher(n)) for n, i in enumerate(self.itens)])
        em_segundo_plano(lambda: mapa.olhar(caminho, certezas) if caminho else mapa.abrir_parte(nome, bytes_, certezas), pronto)

    def escolher(self, n):
        self.dentro_mapa.marcar(n)
        self.painel.mostrar(self.itens[n])
        if self.dentro_corpo.get_orientation() == Gtk.Orientation.VERTICAL:
            GLib.timeout_add(60, self.descer_ate_o_painel)  # espera o painel ganhar o tamanho novo

    def descer_ate_o_painel(self):
        achou, lugar = self.painel.compute_bounds(self.dentro_rolagem)
        if achou:
            sobra = lugar.get_y() + lugar.get_height() + 16 - self.dentro_rolagem.get_height()
            ajuste = self.dentro_rolagem.get_vadjustment()
            if sobra > 0:
                ajuste.set_value(ajuste.get_value() + min(sobra, lugar.get_y() - 12))
        return GLib.SOURCE_REMOVE

    def abrir_sair(self):
        self.trilha = []
        self.pilha.set_visible_child_name("sair")
        self.janela.subtela("O que pode sair", "Espaço", self.ao_inicio)
        self.mostrar_sair()

    def mostrar_sair(self):
        itens = mapa.pode_sair(self.certezas)
        self.sair_titulo.set_label(f"{tamanho(sum(i.tamanho for i in itens))} podem sair sem fazer falta" if itens else "Nada mais para tirar por aqui")
        self.sair_frase.set_label("Marque o que você quer tirar. Tudo vai para a lixeira, e dá para desfazer." if itens else "Muito bem!")
        self.sair_lista.remove_all()
        self.sair_caixas = []
        for i in itens:
            linha = Adw.ActionRow(title=esc(i.nome), subtitle=esc(f"{i.motivo}\n{limpeza.curto(os.path.dirname(i.caminho))}"))
            caixa = Gtk.CheckButton(valign=Gtk.Align.CENTER, tooltip_text=f"Marcar {i.nome}")
            caixa.connect("toggled", lambda *_: self.somar())
            linha.add_prefix(caixa)
            linha.set_activatable_widget(caixa)
            linha.add_suffix(texto(tamanho(i.tamanho), "forte", "numero"))
            abrir = Gtk.Button(icon_name="ph-folder-open-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"], tooltip_text="Abrir a pasta")
            abrir.connect("clicked", lambda _b, c=i.caminho: self.abrir(c, True))
            linha.add_suffix(abrir)
            self.sair_lista.append(linha)
            self.sair_caixas.append((i, caixa))
        self.sair_lista.set_visible(bool(itens))
        self.sair_botao.set_visible(bool(itens))
        self.somar()

    def marcados(self):
        return [i for i, caixa in self.sair_caixas if caixa.get_active()]

    def somar(self):
        soma = sum(i.tamanho for i in self.marcados())
        self.sair_botao.set_sensitive(bool(soma))
        self.sair_botao.set_label(f"Mandar {tamanho(soma)} para a lixeira" if soma else "Nada marcado")

    # ----- apagar, sempre com confirmação -----

    def pedir(self, itens, depois=None):
        if not itens or self.janela.ocupado:
            return
        if len(itens) == 1:
            i = itens[0]
            titulo = "Mandar para a lixeira?"
            corpo = f"{i.nome}\n{tamanho(i.tamanho)}, em {limpeza.curto(os.path.dirname(i.caminho))}\n\nDá para trazer de volta pela lixeira."
        else:
            titulo = f"Mandar {len(itens)} arquivos para a lixeira?"
            nomes = [f"{i.nome} ({tamanho(i.tamanho)})" for i in itens[:NOMES_NA_PERGUNTA]]
            if (faltam := len(itens) - len(nomes)) > 0:
                nomes.append(f"e mais {faltam}")
            corpo = "\n".join(nomes) + f"\n\nSão {tamanho(sum(i.tamanho for i in itens))}. Dá para trazer de volta pela lixeira."
        self.janela.perguntar(titulo, corpo, "Mandar para a lixeira", lambda: self.apagar(itens, depois))

    def pedir_para_tirar(self, caminho, depois):
        """Para as outras telas: a mesma pergunta e as mesmas travas."""
        try:
            item = mapa.Item(os.path.basename(caminho), caminho, os.path.getsize(caminho), marca=mapa.marca(caminho))
        except OSError:
            return
        self.pedir([item], depois)

    def apagar(self, itens, depois=None):
        self.janela.esperar(True)
        certezas = dict(self.certezas)

        def tirar():
            foram, voltas, ficaram = [], [], []
            for i in itens:
                try:
                    volta = mapa.tirar(i.caminho, certezas.get(i.caminho) if i.aviso == mapa.PODE else None, i.marca)
                except Exception as e:  # noqa: BLE001
                    ficaram.append((i, e))
                    continue
                foram.append(i)
                if volta:
                    voltas.append(volta)
            return foram, voltas, ficaram

        def pronto(resultado, erro):
            self.janela.esperar(False)
            foram, voltas, ficaram = resultado or ([], [], [(i, erro) for i in itens])
            if ficaram:
                corpo = str(ficaram[0][1]) if len(itens) == 1 else "\n".join(f"{i.nome}: {e}" for i, e in ficaram[:10])
                self.janela.mostrar_erro("O arquivo não foi apagado" if len(itens) == 1 else "Alguns arquivos ficaram", corpo)
            if foram:
                self.registrar(foram, voltas)
                if depois:
                    depois()
            self.depois_de_mudar({i.caminho for i in foram})
        em_segundo_plano(tirar, pronto)

    def registrar(self, foram, voltas):
        soma = tamanho(sum(i.tamanho for i in foram))
        if len(foram) == 1:
            nome = foram[0].nome
            self.janela.registrar(historico.LIXEIRA, f"Mandou {nome} para a lixeira", f"{soma} · Estava em {limpeza.curto(os.path.dirname(foram[0].caminho))}")
        else:
            nome = f"{len(foram)} arquivos"
            self.janela.registrar(historico.LIXEIRA, f"Mandou {nome} para a lixeira", soma, [limpeza.curto(i.caminho) for i in foram])
        frase = f"{nome} {'foi' if len(foram) == 1 else 'foram'} para a lixeira"
        self.janela.avisar(frase, "Desfazer" if len(voltas) == len(foram) else "", lambda: self.desfazer(voltas))

    def desfazer(self, voltas, coisa="arquivo", depois=None):
        if self.janela.ocupado:
            return
        self.janela.esperar(True)

        def trazer():
            voltaram, ficaram = [], []
            for v in voltas:
                nome = os.path.basename(v[1])
                try:
                    espaco.desfazer(v)
                    voltaram.append(nome)
                except Exception as e:  # noqa: BLE001
                    ficaram.append(f"{nome}: {e}")
            return voltaram, ficaram

        def pronto(resultado, erro):
            self.janela.esperar(False)
            voltaram, ficaram = resultado or ([], [str(erro)])
            if voltaram:
                quem = voltaram[0] if len(voltaram) == 1 else f"{len(voltaram)} {coisa}s"
                self.janela.avisar(f"{quem} {'voltou' if len(voltaram) == 1 else 'voltaram'} para o lugar")
                self.janela.registrar(historico.LIXEIRA, f"Trouxe {quem} de volta da lixeira")
            if ficaram:
                self.janela.mostrar_erro("Não deu para trazer de volta", "\n".join(ficaram[:10]))
            self.buscou = False  # o que voltou pode ser cópia de novo
            self.depois_de_mudar(set())
            if depois:
                depois()
        em_segundo_plano(trazer, pronto)

    def depois_de_mudar(self, foram):
        """Acerta tudo o que está na tela depois de apagar ou de trazer de volta."""
        for c in foram:
            self.certezas = mapa.sem_ele(self.certezas, c)
        self.repetidos.esquecer(foram)
        if self.retrato:
            for grupo in (self.retrato.grandes, self.retrato.esquecidos):
                grupo[:] = [x for x in grupo if x.caminho not in foram]
        self.mostrar_sobra()
        self.mostrar_lista()
        onde = self.pilha.get_visible_child_name()
        if onde == "dentro" and self.trilha:
            self.reler()
        elif onde == "sair":
            self.mostrar_sair()
        self.janela.telas["limpeza"].carregar()
        self.carregar()
