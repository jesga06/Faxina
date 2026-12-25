# SPDX-License-Identifier: MIT
"""Aba Repetidos, dentro de Espaço."""

import os
import threading
import time

from . import historico, repetidos
from .base import Adw, Barra, Gio, GLib, Gtk, em_segundo_plano, esc, lista, texto
from .limpeza import curto
from .telas import tamanho

ICONES = {"foto": "ph-image-symbolic", "video": "ph-film-strip-symbolic", "musica": "ph-music-notes-symbolic", "documento": "ph-file-text-symbolic"}
MAXIMO = 60  # grupos na tela por vez


class Repetidos(Gtk.Box):
    __gtype_name__ = "FaxinaRepetidos"

    def __init__(self, janela):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.janela, self.lendo, self.grupos, self.caixas = janela, False, [], []
        self.parar = threading.Event()
        self.frase = texto("Procura fotos, vídeos, músicas e documentos iguais nas suas pastas. Compara o conteúdo, não só o nome, e pode "
                           "levar alguns minutos.", "apoio", wrap=True, justify=Gtk.Justification.CENTER, margin_top=8)
        self.append(self.frase)
        self.barra = Barra(10, 0)
        self.barra.set_visible(False)
        self.append(self.barra)
        self.botao = Gtk.Button(label="Procurar repetidos", css_classes=["principal", "redondo"], halign=Gtk.Align.CENTER)
        self.botao.connect("clicked", lambda *_: self.procurar())
        self.append(self.botao)
        self.acoes = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER, visible=False)
        self.marcar = Gtk.Button(label="Marcar as cópias", css_classes=["adicionar"])
        self.marcar.connect("clicked", lambda *_: self.marcar_copias())
        self.apagar = Gtk.Button(label="Mandar para a lixeira", css_classes=["perigo"], sensitive=False)
        self.apagar.connect("clicked", lambda *_: self.pedir())
        self.acoes.append(self.marcar)
        self.acoes.append(self.apagar)
        self.append(self.acoes)
        self.lista = lista(visible=False)
        self.append(self.lista)

    # ----- busca -----

    def procurar(self):
        if self.lendo:
            self.parar.set()
            self.botao.set_sensitive(False)
            return
        self.lendo = True
        self.parar.clear()
        self.botao.set_label("Parar")
        self.frase.set_label("Procurando arquivos do mesmo tamanho…")
        self.barra.set_visible(True)
        self.andar(0)
        self.lista.set_visible(False)
        self.acoes.set_visible(False)
        ultimo = [0.0]

        def andou(fracao):
            if time.monotonic() - ultimo[0] > 0.2:  # não enche a fila da interface
                ultimo[0] = time.monotonic()
                GLib.idle_add(self.andar, fracao)
        em_segundo_plano(lambda: repetidos.procurar(andar=andou, parar=self.parar.is_set), self.mostrar)

    def andar(self, fracao):
        if self.lendo:
            self.barra.definir([("#1c71d8", fracao), (None, 1 - fracao)])
            if fracao:
                self.frase.set_label(f"Comparando o conteúdo… {fracao * 100:.0f}%")
        return GLib.SOURCE_REMOVE

    def mostrar(self, grupos, erro):
        self.lendo = False
        self.barra.set_visible(False)
        self.botao.set_sensitive(True)
        self.botao.set_label("Procurar de novo")
        self.lista.remove_all()
        self.grupos, self.caixas = grupos or [], []
        if erro:
            self.janela.anotar(erro)
            self.frase.set_label("Não deu para terminar a busca. Tente de novo.")
        elif self.parar.is_set():
            self.frase.set_label("Busca interrompida.")
        elif not self.grupos:
            self.frase.set_label("Nenhum arquivo repetido. Muito bem!")
        else:
            sobra, n = sum(g.sobra for g in self.grupos), len(self.grupos)
            mais = f" Mostrando os {MAXIMO} maiores." if n > MAXIMO else ""
            self.frase.set_label((f"{n} arquivos têm cópias" if n > 1 else "1 arquivo tem cópias") + f", que ocupam {tamanho(sobra)} a mais.{mais}")
        for g in self.grupos[:MAXIMO]:
            self.lista.append(self.criar(g))
        self.lista.set_visible(bool(self.grupos))
        self.acoes.set_visible(bool(self.grupos))
        self.somar()

    def criar(self, g):
        primeira = g.copias[0].caminho
        linha = Adw.ExpanderRow(title=esc(os.path.basename(primeira)), subtitle=f"{len(g.copias)} iguais, de {tamanho(g.tamanho)} cada")
        mini = repetidos.miniatura(primeira)
        imagem = Gtk.Image(pixel_size=44 if mini else 24)
        if mini:
            imagem.set_from_file(mini)
        else:
            imagem.set_from_icon_name(ICONES.get(repetidos.tipo(primeira), "ph-file-text-symbolic"))
        linha.add_prefix(imagem)
        linha.add_suffix(texto(tamanho(g.sobra), "forte", "numero", tooltip_text="O que as cópias ocupam a mais"))
        for n, copia in enumerate(g.copias):
            quando = time.strftime("%d/%m/%Y", time.localtime(copia.quando))
            sub = Adw.ActionRow(title=esc(curto(os.path.dirname(copia.caminho))),
                                subtitle=esc(f"{os.path.basename(copia.caminho)} · {quando}" + (" · Sugestão para manter" if n == 0 else "")))
            abrir = Gtk.Button(icon_name="ph-folder-open-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"], tooltip_text="Abrir a pasta")
            abrir.connect("clicked", self.abrir, copia.caminho)
            caixa = Gtk.CheckButton(valign=Gtk.Align.CENTER, tooltip_text="Mandar esta cópia para a lixeira")
            sub.add_suffix(abrir)
            sub.add_suffix(caixa)
            sub.set_activatable_widget(caixa)
            linha.add_row(sub)
            self.caixas.append((g, copia, caixa))
            caixa.connect("toggled", self.ao_marcar, g)
        return linha

    def abrir(self, _botao, caminho):
        Gtk.FileLauncher(file=Gio.File.new_for_path(caminho)).open_containing_folder(self.janela, None, None)

    def esquecer(self, caminhos):
        """Tira da lista o que foi apagado, aqui ou em outra aba."""
        if self.lendo or not any(c.caminho in caminhos for g in self.grupos for c in g.copias):
            return
        for g in self.grupos:
            g.copias = [c for c in g.copias if c.caminho not in caminhos]
        self.mostrar([g for g in self.grupos if len(g.copias) > 1], None)

    # ----- escolha -----

    def ao_marcar(self, caixa, grupo):
        """Uma cópia sempre fica."""
        if caixa.get_active() and all(c.get_active() for g, _, c in self.caixas if g is grupo):
            caixa.set_active(False)
            self.janela.avisar("Uma das cópias precisa ficar")
            return
        self.somar()

    def marcar_copias(self):
        for g, copia, caixa in self.caixas:
            if copia is g.copias[0]:
                caixa.set_active(False)
        for g, copia, caixa in self.caixas:
            if copia is not g.copias[0]:
                caixa.set_active(True)

    def escolhidas(self):
        return [(g, copia) for g, copia, caixa in self.caixas if caixa.get_active()]

    def somar(self):
        soma = sum(g.tamanho for g, _ in self.escolhidas())
        self.apagar.set_sensitive(bool(soma))
        self.apagar.set_label(f"Mandar {tamanho(soma)} para a lixeira" if soma else "Mandar para a lixeira")

    def pedir(self):
        escolhidas = self.escolhidas()
        if not escolhidas or self.janela.ocupado:
            return
        n = len(escolhidas)
        self.janela.perguntar("Mandar as cópias para a lixeira?", ("1 arquivo vai" if n == 1 else f"{n} arquivos vão")
                              + " para a lixeira. De cada um fica pelo menos uma cópia, e dá para trazer de volta pela lixeira.",
                              "Mandar para a lixeira", lambda: self.mandar(escolhidas))

    def mandar(self, escolhidas):
        self.janela.trabalhar(True)
        por_grupo, voltas = {}, []
        for g, copia in escolhidas:
            por_grupo.setdefault(id(g), (g, []))[1].append(copia.caminho)

        def pronto(resultado, erro):
            self.janela.trabalhar(False)
            if erro:
                self.janela.mostrar_erro("Não deu para terminar", str(erro))
                return
            apagados, ficaram = resultado
            foram = set(apagados)
            soma = sum(g.tamanho for g, copia in escolhidas if copia.caminho in foram)
            if apagados:
                n = "1 cópia" if len(apagados) == 1 else f"{len(apagados)} cópias"
                self.janela.avisar(f"{n} na lixeira", "Desfazer" if len(voltas) == len(apagados) else "",
                                   lambda: self.janela.telas["espaco"].desfazer(voltas))
                self.janela.registrar(historico.LIXEIRA, f"Mandou {n} para a lixeira", f"{tamanho(soma)} em arquivos repetidos",
                                      [curto(c) for c in apagados])
            if ficaram:
                self.janela.mostrar_erro("Alguns arquivos ficaram", "\n".join(ficaram[:10]))
            self.janela.telas["espaco"].depois_de_mudar(foram)
        em_segundo_plano(lambda: repetidos.apagar(list(por_grupo.values()), voltas), pronto)
