# SPDX-License-Identifier: MIT
"""Tela Histórico: o que o Faxina fez, com um caminho de volta quando existe."""

import time

from . import backups, historico
from .base import Adw, Gio, GLib, Gtk, coluna, em_segundo_plano, esc, lista, pagina, texto

ICONES = {
    historico.LIMPEZA: ("ph-broom-symbolic", "cor-limpeza"), historico.REMOCAO: ("ph-trash-symbolic", "cor-apps"),
    historico.RESTAURACAO: ("ph-arrow-counter-clockwise-symbolic", "bom"), historico.ATUALIZACAO: ("ph-arrows-clockwise-symbolic", "cor-atualizacoes"),
    historico.LIXEIRA: ("ph-trash-symbolic", "cor-espaco"), historico.PRIVACIDADE: ("ph-shield-check-symbolic", "cor-privacidade"),
    historico.AJUSTE: ("ph-gear-six-symbolic", "cor-servicos"), historico.FALHA: ("ph-warning-fill-symbolic", "atencao"),
    historico.INSTALACAO: ("ph-download-simple-symbolic", "cor-apps"),
}


class Historico(Adw.Bin):
    __gtype_name__ = "FaxinaHistorico"

    def __init__(self, janela):
        super().__init__()
        self.janela, self.lendo = janela, False
        tudo = coluna(22)
        tudo.append(texto("O que o Faxina fez neste computador. Só você vê isto.", "apoio", wrap=True, xalign=0))
        self.corpo = coluna(22)
        tudo.append(self.corpo)
        self.estado = texto("Carregando…", "apoio", margin_top=28, wrap=True, justify=Gtk.Justification.CENTER)
        tudo.append(self.estado)
        self.botao = Gtk.Button(label="Apagar histórico", css_classes=["adicionar"], halign=Gtk.Align.CENTER, visible=False)
        self.botao.connect("clicked", lambda *_: self.pedir_para_apagar())
        tudo.append(self.botao)
        self.set_child(pagina(tudo, 636))
        self.connect("map", lambda *_: self.carregar())

    @staticmethod
    def ler():
        guardados = backups.listar()
        return historico.listar(guardados), guardados

    def carregar(self):
        if not self.lendo:
            self.lendo = True
            em_segundo_plano(self.ler, self.mostrar)

    def mostrar(self, resultado, erro):
        self.lendo = False
        while filho := self.corpo.get_first_child():
            self.corpo.remove(filho)
        if erro:
            self.janela.anotar(erro)
            self.estado.set_label("Não deu para ler o histórico.")
            self.estado.set_visible(True)
            return
        entradas, guardados = resultado
        copias = {b.pasta.rsplit("/", 1)[-1]: b for b in guardados}
        for dia, do_dia in historico.por_dia(entradas):
            secao, corpo = coluna(10), lista()
            secao.append(texto(dia, "secao", xalign=0))
            for e in do_dia:
                corpo.append(self.criar(e, copias.get(e.backup)))
            secao.append(corpo)
            self.corpo.append(secao)
        self.estado.set_label("Nada por aqui ainda. Quando você limpar, atualizar ou remover algo, aparece nesta tela.")
        self.estado.set_visible(not entradas)
        self.botao.set_visible(bool(entradas))

    def criar(self, e, copia):
        icone, cor = ICONES.get(e.tipo, ("ph-info-symbolic", "info"))
        hora = time.strftime("%H:%M", time.localtime(e.quando))
        detalhe = f"{hora} · {e.detalhe}" if e.detalhe else hora
        linha = (Adw.ExpanderRow if e.itens else Adw.ActionRow)(title=esc(e.titulo), subtitle=esc(detalhe))
        linha.add_prefix(Gtk.Image(icon_name=icone, pixel_size=22, css_classes=[cor]))
        for item in e.itens[:200]:
            linha.add_row(Adw.ActionRow(title=esc(item)))
        if e.estado == "restaurado":
            linha.add_suffix(texto("Restaurado", "apoio"))
        elif e.estado == "guardado" and copia:
            voltar = Gtk.Button(label="Restaurar", css_classes=["acao"], valign=Gtk.Align.CENTER)
            voltar.connect("clicked", lambda *_: self.restaurar(copia))
            linha.add_suffix(voltar)
        elif e.tipo == historico.LIXEIRA:
            abrir = Gtk.Button(label="Abrir lixeira", css_classes=["acao"], valign=Gtk.Align.CENTER)
            abrir.connect("clicked", lambda *_: self.abrir_lixeira())
            linha.add_suffix(abrir)
        return linha

    def restaurar(self, copia):
        self.janela.perguntar(f"Restaurar {copia.app.nome}?", "Ele volta a ser instalado a partir do backup. Depois disso, o backup é apagado.", "Restaurar",
                              lambda: self.janela.telas["apps"].restaurar(copia), perigo=False)

    def abrir_lixeira(self):
        try:
            Gio.AppInfo.launch_default_for_uri("trash:///", None)
        except GLib.Error as e:
            self.janela.mostrar_erro("Não deu para abrir a lixeira", e.message)

    def pedir_para_apagar(self):
        self.janela.perguntar("Apagar o histórico?", "Some só esta lista. Os backups continuam guardados, e as remoções que têm backup "
                              "continuam aparecendo aqui.", "Apagar", self.apagar)

    def apagar(self):
        try:
            historico.apagar()
        except OSError as e:
            self.janela.mostrar_erro("Não deu para apagar o histórico", str(e))
        self.carregar()
