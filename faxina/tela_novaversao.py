# SPDX-License-Identifier: MIT
"""A parte de Atualizações que cuida do próprio Faxina."""

import threading
import time

from . import VERSAO, appimage, config, fontes, historico, novaversao, verificacao
from .base import Adw, GLib, Gtk, em_segundo_plano, esc, lista, texto


class NovaVersao(Gtk.Box):
    __gtype_name__ = "FaxinaNovaVersao"

    def __init__(self, janela, ao_mudar):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        # ao_mudar(True) quando há o que instalar, para esta parte subir na tela.
        self.janela, self.ao_mudar = janela, ao_mudar
        self.lendo = self.baixando = self.trocada = self.chamada = False
        self.parar = threading.Event()
        self.versao, self.quando = novaversao.lembrada()
        self.append(texto("O próprio Faxina", "secao", xalign=0))
        corpo = lista()
        self.linha = Adw.ActionRow()
        self.linha.add_prefix(Gtk.Image(icon_name="ph-broom-symbolic", pixel_size=24, css_classes=["info"]))
        self.mudou = Gtk.Button(label="O que mudou", css_classes=["flat", "suggested"], valign=Gtk.Align.CENTER, visible=False)
        self.mudou.connect("clicked", lambda *_: self.abrir_pagina())
        self.linha.add_suffix(self.mudou)
        self.botao = Gtk.Button(valign=Gtk.Align.CENTER)
        self.botao.connect("clicked", lambda *_: self.agir())
        self.linha.add_suffix(self.botao)
        corpo.append(self.linha)
        self.chave = Adw.SwitchRow(title="Procurar sozinho", subtitle="Quando você abre o Faxina, no máximo uma vez por hora. Ele só avisa, e quem decide instalar é você.",
                                   active=novaversao.sozinho())
        self.chave.connect("notify::active", self.guardar)
        corpo.append(self.chave)
        if appimage.caminho():
            self.menu = Adw.SwitchRow(title="Mostrar no menu de aplicativos", subtitle="Cria um atalho para este arquivo. Se mudar ele de pasta, ligue de novo.",
                                      active=appimage.no_menu())
            self.menu.connect("notify::active", self.trocar_atalho)
            corpo.append(self.menu)
        self.append(corpo)
        self.mostrar()

    def ha_nova(self):
        return novaversao.mais_nova(self.versao)

    def mostrar(self, aviso=""):
        nova = self.ha_nova() and not self.trocada
        self.mudou.set_visible(nova and not self.baixando)
        self.botao.set_sensitive(not self.lendo)
        self.botao.set_css_classes(["principal"] if (nova or self.trocada) and not self.baixando else ["acao"])
        if self.trocada:
            titulo, frase, botao = f"Faxina {self.versao} instalado", "Feche e abra de novo para começar a usar", "Abrir de novo"
        elif nova:
            como, botao = {novaversao.PASTA: ("Este abre de uma pasta, então a troca é pela página do projeto.", "Baixar"),
                           novaversao.NIX: ("Este veio do Nix, então quem troca é ele: atualize por onde você instalou.", "Ver")}.get(
                               novaversao.forma(), ("Suas preferências e seus backups continuam.", "Atualizar"))
            titulo, frase = f"Saiu o Faxina {self.versao}", f"Você usa o {VERSAO}. {como}"
        else:
            titulo, botao = f"Faxina {VERSAO}", "Procurar versão nova"
            frase = time.strftime("Nenhuma versão nova até %d/%m às %H:%M", time.localtime(self.quando)) if self.quando else "Veja se já saiu uma versão mais nova"
        if self.lendo:
            frase, botao = "Procurando no GitHub…", "Procurando…"
        self.linha.set_title(esc(titulo))
        self.linha.set_subtitle(esc(aviso or frase))
        self.botao.set_label(botao)
        self.ao_mudar(nova or self.trocada or self.chamada)
        self.janela.telas["visao"].receber("versao", verificacao.de_versao(self.versao) if nova else None)

    def agir(self):
        if self.baixando:
            self.parar.set()
            self.botao.set_sensitive(False)
        elif self.trocada:
            self.reabrir()
        elif not self.ha_nova():
            self.procurar()
        elif novaversao.forma() in (novaversao.PASTA, novaversao.NIX):
            self.abrir_pagina()
        else:
            self.confirmar()

    # ----- procurar -----

    def ao_abrir(self):
        if novaversao.esta_na_hora():
            self.procurar(calado=True)

    def chamar(self):
        """Veio do menu: sobe para o alto da tela e já procura."""
        self.chamada = True
        self.mostrar()
        if not self.trocada:
            self.procurar()

    def procurar(self, calado=False):
        if self.lendo or self.baixando:
            return
        self.lendo = True
        self.mostrar()

        def buscar():
            achado = novaversao.procurar()
            novaversao.lembrar(achado)
            return achado

        def pronto(achado, erro):
            self.lendo = False
            if erro:
                self.janela.anotar(erro)
            else:
                self.versao, self.quando = achado.versao, time.time()
            self.mostrar("" if calado or not erro else str(erro))
        em_segundo_plano(buscar, pronto)

    def guardar(self, *_):
        try:
            config.mudar(procurar_versao=self.chave.get_active())
        except (OSError, ValueError) as e:
            self.janela.mostrar_erro("Não deu para guardar a escolha", str(e))

    def trocar_atalho(self, *_):
        try:
            appimage.por_no_menu() if self.menu.get_active() else appimage.tirar_do_menu()
        except OSError as e:
            self.janela.mostrar_erro("Não deu para mudar o atalho", str(e))

    def abrir_pagina(self):
        Gtk.UriLauncher(uri=novaversao.PAGINA).launch(self.janela, None, None)

    # ----- trocar -----

    def confirmar(self):
        if self.janela.ocupado:
            return
        como = "O sistema vai pedir a sua senha para instalar." if novaversao.forma() in (novaversao.DEB, novaversao.RPM, novaversao.PACMAN) else "O arquivo novo entra no lugar do antigo, com o mesmo nome."
        self.janela.perguntar(f"Atualizar para o Faxina {self.versao}?", f"Ele é baixado da página do projeto e conferido antes de instalar. {como}",
                              "Atualizar", self.atualizar, perigo=False)

    def mostrar_andamento(self, parte):
        if self.baixando:
            self.linha.set_subtitle("Instalando…" if parte is None else "Cancelando…" if self.parar.is_set() else f"Baixando… {parte * 100:.0f}%")
            if parte is None:
                self.botao.set_sensitive(False)
        return GLib.SOURCE_REMOVE

    def atualizar(self):
        self.parar.clear()
        self.baixando = True
        self.janela.trabalhar(True)
        self.janela.telas["atualizacoes"].set_sensitive(True)  # para dar para cancelar
        self.mostrar("Baixando…")
        self.botao.set_label("Cancelar")
        visto = [-1]

        def andar(parte):
            inteiro = None if parte is None else int(parte * 100)
            if inteiro != visto[0]:
                visto[0] = inteiro
                GLib.idle_add(self.mostrar_andamento, parte)

        def pronto(versao, erro):
            self.baixando = False
            self.janela.trabalhar(False)
            if not erro:
                self.versao, self.trocada = versao, True
                self.janela.registrar(historico.ATUALIZACAO, "Atualizou o Faxina", f"Da versão {VERSAO} para a {versao}")
            self.mostrar()
            if isinstance(erro, fontes.Cancelado):
                self.janela.avisar("Nada foi instalado")
            elif erro:
                self.janela.mostrar_erro("O Faxina não foi atualizado", str(erro))
            else:
                self.janela.notificar(f"Faxina {versao} instalado", "Abra de novo para começar a usar.")
                self.janela.perguntar(f"Faxina {versao} instalado", "Feche e abra de novo para começar a usar.", "Abrir de novo", self.reabrir, perigo=False, recusar="Depois")
        em_segundo_plano(lambda: novaversao.atualizar(andar, self.parar.is_set), pronto)

    def reabrir(self):
        if self.janela.ocupado:
            self.janela.avisar("Espere terminar antes de fechar")
            return
        app = self.janela.get_application()
        app.reabrir = True
        app.quit()
