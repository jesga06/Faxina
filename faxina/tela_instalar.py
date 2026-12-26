# SPDX-License-Identifier: MIT
"""Instalar um arquivo, dentro de Aplicativos. Nada é instalado sem passar pela tela de conferência."""

import glob
import os
import subprocess

from . import espaco, fontes, historico, instalador
from .base import Adw, Gdk, Gio, GLib, Gtk, Pango, coluna, em_segundo_plano, esc, lista, pagina, texto
from .limpeza import curto

TITULO = "Instalar um arquivo"
MOSTRAR = 12  # nomes por linha na conferência


def tamanho(n):
    return fontes.tamanho_legivel(n) or "0 MB"


def nomes(itens):
    return ", ".join(itens[:MOSTRAR]) + (f" e mais {len(itens) - MOSTRAR}" if len(itens) > MOSTRAR else "")


def icone(nome, classe, lado=26):
    return Gtk.Image(icon_name=f"ph-{nome}-symbolic", pixel_size=lado, css_classes=[classe])


def botao(rotulo, classe, fazer, **props):
    b = Gtk.Button(label=rotulo, css_classes=[classe], valign=Gtk.Align.CENTER, **props)
    b.connect("clicked", lambda *_: fazer())
    return b


def linha(titulo, detalhe, imagem=None, fim=None):
    x = Adw.ActionRow(title=esc(titulo), subtitle=esc(detalhe), subtitle_selectable=False)
    if imagem:
        x.add_prefix(imagem)
    if fim:
        x.add_suffix(fim)
    return x


class Instalar(Adw.Bin):
    __gtype_name__ = "FaxinaInstalar"

    def __init__(self, janela, ao_sair):
        super().__init__()
        self.janela, self.ao_sair = janela, ao_sair
        self.pedido, self.original = 0, ""

    def montar(self, corpo, titulo=TITULO, voltar=None, de_onde="Voltar"):
        self.set_child(pagina(corpo, 716))
        self.janela.subtela(titulo, de_onde if voltar else "Aplicativos", voltar or self.ao_sair)

    # ----- 1. escolher -----

    def comecar(self):
        self.pedido += 1
        pedido = self.pedido
        tudo = coluna(18)
        topo = coluna(6, margin_top=4)
        topo.append(texto(TITULO, "titulo-medio", wrap=True, justify=Gtk.Justification.CENTER))
        topo.append(texto("Baixou um programa e não sabe o que fazer com ele? O Faxina descobre o que é e mostra tudo antes de instalar.", "apoio",
                          wrap=True, justify=Gtk.Justification.CENTER))
        tudo.append(topo)
        zona = coluna(12, css_classes=["zona"])
        zona.append(icone("package", "info", 64))
        zona.append(texto("Arraste o arquivo para cá", "chamada", wrap=True, justify=Gtk.Justification.CENTER))
        zona.append(botao("Escolher arquivo", "principal", self.escolher, halign=Gtk.Align.CENTER))
        zona.append(texto(".deb, .rpm, pacote do Arch, AppImage, Flatpak, Snap, ou um .zip com um deles dentro", "apoio", "menor", wrap=True,
                          justify=Gtk.Justification.CENTER))
        solta = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        solta.connect("drop", self.ao_soltar)
        zona.add_controller(solta)
        tudo.append(zona)
        achados = coluna(10, visible=False)
        achados.append(texto("Encontrados em Downloads", "secao", xalign=0))
        corpo = lista()
        achados.append(corpo)
        tudo.append(achados)
        self.montar(tudo)

        def pronto(itens, erro):
            if erro:
                self.janela.anotar(erro)
            if pedido != self.pedido:
                return
            for caminho, frase, estado in itens or []:
                nome = {instalador.VER: "package", instalador.POR_QUE: "x", instalador.JA_TEM: "check-circle-fill"}[estado]
                classe = {instalador.VER: "info", instalador.POR_QUE: "apoio", instalador.JA_TEM: "bom"}[estado]
                rotulo = {instalador.VER: "Ver", instalador.POR_QUE: "Por quê?", instalador.JA_TEM: "Ver"}[estado]
                fim = botao(rotulo, "principal" if estado == instalador.VER else "acao", lambda c=caminho: self.abrir(c))
                fim.update_property([Gtk.AccessibleProperty.LABEL], [f"{rotulo} {os.path.basename(caminho)}"])
                corpo.append(linha(os.path.basename(caminho), frase, icone(nome, classe), fim))
            achados.set_visible(bool(itens))
        em_segundo_plano(instalador.em_downloads, pronto)

    def ao_soltar(self, _alvo, valor, _x, _y):
        caminhos = [c for c in (a.get_path() for a in valor.get_files()) if c]
        if not caminhos or self.janela.ocupado:
            return False
        if len(caminhos) > 1:
            self.janela.avisar("Um arquivo de cada vez")
        self.abrir(caminhos[0])
        return True

    def escolher(self):
        if self.janela.ocupado:
            return

        def pronto(janelinha, resultado):
            try:
                escolhido = janelinha.open_finish(resultado)
            except GLib.Error:
                return  # fechou sem escolher
            if escolhido and escolhido.get_path():
                self.abrir(escolhido.get_path())
        pasta = espaco.pastas_do_usuario()["DOWNLOAD"]
        janelinha = Gtk.FileDialog(title="Escolha o arquivo do programa", initial_folder=Gio.File.new_for_path(pasta if os.path.isdir(pasta) else espaco.casa()))
        janelinha.open(self.janela, None, pronto)

    # ----- 2. descobrir o que é -----

    def esperar(self, frase):
        tudo = coluna(18, margin_top=90)
        tudo.append(Gtk.Spinner(spinning=True, width_request=40, height_request=40, halign=Gtk.Align.CENTER))
        tudo.append(texto(frase, "chamada", wrap=True, justify=Gtk.Justification.CENTER))
        self.montar(tudo, voltar=self.comecar)

    def abrir(self, caminho):
        """Ponto de entrada: arquivo escolhido, arrastado ou aberto com dois cliques."""
        if self.janela.ocupado:
            return
        self.original = caminho
        self.pedido += 1
        pedido = self.pedido
        self.esperar("Descobrindo o que é…")

        def descobrir():
            a = instalador.olhar(caminho)
            if a.tipo == instalador.COMPACTADO:
                return (a, *instalador.olhar_dentro(a.caminho), None)
            return a, [], "", instalador.simular(a) if a.tipo in instalador.INSTALAVEIS else None

        def pronto(resultado, erro):
            if pedido != self.pedido:
                return
            if erro:
                self.explicar("Não deu para ler este arquivo", str(erro))
                return
            a, dentro, motivo, plano = resultado
            if motivo:
                self.explicar(*instalador.NAO_DA[motivo])
            elif dentro and not any(d.serve for d in dentro) and dentro[0].tipo in instalador.APOIO:
                self.tirar(a.caminho, dentro[0])
            elif dentro and not any(d.serve for d in dentro):
                self.explicar("O instalador é de outro sistema", self.outro_sistema(dentro))
            elif len(dentro) == 1:
                self.tirar(a.caminho, dentro[0])
            elif dentro:
                self.qual_deles(a, dentro)
            elif a.tipo not in instalador.INSTALAVEIS:
                self.explicar(*instalador.NAO_DA[a.tipo])
            else:
                self.conferir(a, plano)
        em_segundo_plano(descobrir, pronto)

    @staticmethod
    def outro_sistema(dentro):
        tipo = dentro[0].tipo
        return f"O que veio dentro foi feito para {instalador.DE_QUEM[tipo]}. No seu computador, instalar à força poderia quebrar o sistema."

    def qual_deles(self, a, dentro):
        tudo = coluna(18)
        tudo.append(self.cabeca("stack", os.path.basename(a.caminho), f"{tamanho(a.tamanho)}, em {curto(os.path.dirname(a.caminho))}"))
        frase = coluna(2)
        frase.append(texto(f"Achei {len(dentro)} instaladores aí dentro", "secao", xalign=0))
        frase.append(texto("Já deixei marcado o melhor para o seu computador.", "apoio", xalign=0, wrap=True))
        tudo.append(frase)
        corpo, primeiro, escolhas = lista(), None, []
        for d in dentro[:30]:
            marca = Gtk.CheckButton(valign=Gtk.Align.CENTER, sensitive=d.serve)
            if primeiro:
                marca.set_group(primeiro)
            else:
                primeiro = marca
                marca.set_active(True)
            x = linha(os.path.basename(d.nome), instalador.O_QUE_E[d.tipo], marca)
            if d is dentro[0]:
                x.add_suffix(texto("Recomendado", "etiqueta", valign=Gtk.Align.CENTER))
            elif not d.serve:
                x.add_suffix(texto("Não serve aqui", "apoio", "menor"))
                x.set_sensitive(False)
            x.add_suffix(texto(tamanho(d.tamanho), "apoio", "numero"))
            x.set_activatable_widget(marca)
            corpo.append(x)
            escolhas.append((d, marca))
        tudo.append(corpo)
        tudo.append(self.botoes("Continuar", lambda: self.tirar(a.caminho, next(d for d, m in escolhas if m.get_active()), lambda: self.qual_deles(a, dentro))))
        tudo.append(texto("Na próxima tela você confere tudo antes de instalar.", "apoio", "menor", wrap=True, justify=Gtk.Justification.CENTER))
        self.montar(tudo, voltar=self.comecar)

    def tirar(self, caminho, item, voltar=None):
        self.pedido += 1
        pedido = self.pedido
        self.esperar("Abrindo o arquivo…")

        def abrir():
            a = instalador.tirar_de_dentro(caminho, item)
            return a, instalador.simular(a) if a.tipo in instalador.INSTALAVEIS else None

        def pronto(resultado, erro):
            if pedido != self.pedido:
                return
            if erro:
                self.explicar("Não deu para ler este arquivo", str(erro))
            elif resultado[1] is None:
                self.explicar(*instalador.NAO_DA.get(resultado[0].tipo, instalador.NAO_DA[instalador.OUTRO]))
            else:
                self.conferir(*resultado, voltar)
        em_segundo_plano(abrir, pronto)

    # ----- 3. conferir -----

    @staticmethod
    def cabeca(nome, titulo, detalhe):
        caixa = Gtk.Box(spacing=18)
        caixa.append(icone(nome, "info", 56))
        escrita = coluna(3, valign=Gtk.Align.CENTER, hexpand=True)
        escrita.append(texto(titulo, "titulo-medio", xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR))
        escrita.append(texto(detalhe, "apoio", xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR))
        caixa.append(escrita)
        return caixa

    def botoes(self, rotulo, fazer, classe="principal"):
        fila = Gtk.Box(spacing=12, halign=Gtk.Align.END)
        fila.append(botao("Cancelar", "adicionar", self.comecar))
        self.avancar = botao(rotulo, classe, fazer)
        fila.append(self.avancar)
        return fila

    def conferir(self, a, plano, voltar=None):
        if instalador.falta_apoio(a):
            self.oferecer_apoio(a)
            return
        if a.impede:
            self.explicar("Este arquivo é de outro sistema" if a.tipo in instalador.DE_QUEM else "Este arquivo não serve aqui", a.impede)
            return
        if plano.bloqueio:
            self.explicar("Você já tem este programa" if plano.atual else "Não dá para instalar este arquivo", plano.bloqueio, ajuda=not plano.atual)
            return
        guardar = a.tipo == instalador.APPIMAGE
        tudo = coluna(18)
        versao = f"Versão {a.versao} · " if a.versao else ""
        tudo.append(self.cabeca("package", a.nome, versao + os.path.basename(a.caminho)))
        olhado = lista()
        if a.tipo == instalador.SNAP:
            olhado.append(linha("Não se atualiza sozinho", "Snap instalado por arquivo fica parado nesta versão. O da loja se atualiza", icone("info", "info")))
        olhado.prepend(linha("Serve neste computador", instalador.O_QUE_E[a.tipo], icone("check-circle-fill", "bom")))
        if plano.atual:
            olhado.append(linha("Você já tem este programa", f"Ele vai da versão {plano.atual} para a {a.versao}", icone("arrows-clockwise", "info")))
        elif guardar and plano.mudam:
            olhado.append(linha("Você já tem um arquivo com este nome", "O novo vai entrar no lugar dele", icone("arrows-clockwise", "info")))
        if plano.saem:
            quantos = "Vai sair 1 programa" if len(plano.saem) == 1 else f"Vão sair {len(plano.saem)} programas"
            olhado.append(linha(quantos, nomes(plano.saem) + ". Não dá para instalar sem tirar", icone("warning-fill", "remover")))
        else:
            olhado.append(linha("Nada vai sair", "Nenhum programa seu será removido", icone("check-circle-fill", "bom")))
        junto = [n for n in plano.entram if n != a.pacote] if a.tipo in fontes.SISTEMA else []
        mudam = [n for n in plano.mudam if n != a.pacote] if a.tipo in fontes.SISTEMA else []
        if junto:
            olhado.append(linha("Vem junto 1 peça" if len(junto) == 1 else f"Vêm junto {len(junto)} peças", nomes(junto) + ". O programa precisa para funcionar", icone("plus", "info")))
        if mudam:
            olhado.append(linha("1 peça vai ser atualizada" if len(mudam) == 1 else f"{len(mudam)} peças vão ser atualizadas", nomes(mudam), icone("arrows-clockwise", "info")))
        if a.tipo == instalador.FLATPAK:
            olhado.append(linha("Pode baixar mais coisas", "O Flatpak traz sozinho o que o programa precisa", icone("plus", "info")))
        if a.solto:
            flat = a.tipo == instalador.FLATPAK
            olhado.append(linha("Pede acesso aos seus arquivos" if flat else "Pede acesso a todo o computador",
                                f"A maioria dos {'Flatpaks' if flat else 'Snaps'} fica isolada do resto. Este, não", icone("warning-fill", "atencao")))
        if a.loja:
            olhado.append(linha(f"Vem do {a.loja}", "É uma loja conhecida, e o próprio Flatpak confere a assinatura", icone("check-circle-fill", "bom")))
        elif a.assinado:
            olhado.append(linha("Assinatura conferida", "Ele foi assinado por alguém em quem o seu sistema já confia", icone("check-circle-fill", "bom")))
        else:
            olhado.append(linha("Não dá para confirmar quem fez", "Só continue se você baixou do site oficial do programa", icone("warning-fill", "atencao")))
        tudo.append(olhado)

        dados = lista()
        ocupa = tamanho(a.ocupa) + (", sem contar o que vem junto" if junto else "") if a.ocupa else ""
        for nome, valor in (("Para que serve", a.descricao), ("Espaço no disco", ocupa), ("Site", a.site), ("Onde vai ficar", curto(instalador.lugar_do_appimage(a)) if guardar else ""),
                            ("Veio dentro de", os.path.basename(a.veio_de))):
            if valor:
                x = Adw.ActionRow(title=nome, css_classes=["property"])
                x.set_subtitle(esc(valor))
                dados.append(x)
        if dados.get_row_at_index(0):
            tudo.append(dados)
        if plano.saem:
            certeza = Gtk.CheckButton(label=f"Entendi que {nomes(plano.saem)} vai sair do computador" if len(plano.saem) == 1 else "Entendi que esses programas vão sair do computador")
            tudo.append(certeza)
        fila = self.botoes("Guardar e pôr no menu" if guardar else "Instalar", lambda: self.instalar(a, plano), "perigo" if plano.saem else "principal")
        if plano.saem:
            self.avancar.set_sensitive(False)
            certeza.connect("toggled", lambda c, b=self.avancar: b.set_sensitive(c.get_active()))
        tudo.append(fila)
        tudo.append(texto(("Não precisa de senha." if a.veio_de else "Não precisa de senha. O arquivo sai de onde está e vai para essa pasta.") if guardar else "O sistema pode pedir a sua senha.", "apoio", "menor", wrap=True,
                          justify=Gtk.Justification.CENTER))
        self.montar(tudo, "Conferir antes de instalar", voltar or self.comecar)

    # ----- falta uma peça do sistema: Flatpak ou Snap -----

    def oferecer_apoio(self, a):
        peca = instalador.APOIO[a.tipo][0]
        sobre = "um tipo de programa que funciona em qualquer Linux" if a.tipo == instalador.FLATPAK else "um tipo de programa criado pelo pessoal do Ubuntu"
        tudo = coluna(18, margin_top=24)
        cartao = coluna(12, css_classes=["cartao", "cartao-folgado"])
        cartao.append(icone("package", "info", 64))
        cartao.append(texto(f"Falta só o {peca}", "titulo-medio", wrap=True, justify=Gtk.Justification.CENTER))
        cartao.append(texto(f"{a.nome} é um {peca}, {sobre}. O seu computador ainda não tem a peça que abre esses programas. "
                            "O Faxina pode instalar para você e depois continuar daqui.", "apoio", wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=60))
        cartao.append(botao(f"Instalar o {peca}", "principal", lambda: self.pedir_apoio(a), halign=Gtk.Align.CENTER, margin_top=6))
        tudo.append(cartao)
        opcoes = lista()
        opcoes.append(linha("Vem do seu próprio sistema", "É o pacote oficial, o mesmo que você instalaria pelo terminal", icone("check-circle-fill", "bom")))
        opcoes.append(linha("Prefere não instalar?", f"No site do programa, procure por {instalador.procure_por()}", icone("download-simple", "info")))
        tudo.append(opcoes)
        self.montar(tudo, voltar=self.comecar)

    def pedir_apoio(self, a):
        if self.janela.ocupado:
            return
        peca, pacote, _ = instalador.APOIO[a.tipo]
        self.janela.esperar(True)

        def pronto(resultado, erro):
            self.janela.esperar(False)
            if erro:
                self.janela.anotar(erro)
            entram, saem = resultado or ([], [])
            if saem:  # não deveria acontecer: a peça vem do próprio sistema
                self.explicar(f"O {peca} não pode ser instalado agora", f"Para entrar, ele tiraria {nomes(saem)}. Atualize o sistema na tela Atualizações e tente de novo.", ajuda=False)
                return
            junto = [n for n in entram if n != pacote]
            corpo = "Ele vem do seu próprio sistema, e nenhum programa seu sai."
            if junto:
                corpo += ("\n\nVem junto 1 peça: " if len(junto) == 1 else f"\n\nVêm junto {len(junto)} peças: ") + nomes(junto) + "."
            self.janela.perguntar(f"Instalar o {peca}?", corpo, "Instalar", lambda: self.por_apoio(a), perigo=False)
        em_segundo_plano(lambda: instalador.o_que_vem_com_o_apoio(a.tipo), pronto)

    def por_apoio(self, a):
        peca = instalador.APOIO[a.tipo][0]
        self.mostrar_andamento(f"Instalando o {peca}…")
        self.janela.trabalhar(True)

        def pronto(_resultado, erro):
            self.janela.trabalhar(False)
            if isinstance(erro, fontes.Cancelado):
                self.oferecer_apoio(a)
                self.janela.avisar("Nada foi instalado: a senha não foi confirmada")
            elif erro:
                self.janela.registrar(historico.FALHA, f"Não instalou o {peca}", str(erro))
                self.explicar(f"O {peca} não foi instalado", str(erro), ajuda=False)
            else:
                self.janela.registrar(historico.INSTALACAO, f"Instalou o {peca}", "Para abrir programas desse tipo")
                self.janela.avisar(f"{peca} instalado")
                self.abrir(self.original)
        em_segundo_plano(lambda: instalador.por_apoio(a.tipo), pronto)

    # ----- 4. por que não -----

    def explicar(self, titulo, corpo, ajuda=True):
        tudo = coluna(18, margin_top=24)
        cartao = coluna(12, css_classes=["cartao", "cartao-folgado"])
        cartao.append(icone("package", "atencao", 64))
        cartao.append(texto(titulo, "titulo-medio", wrap=True, justify=Gtk.Justification.CENTER))
        cartao.append(texto(corpo, "apoio", wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=60))
        tudo.append(cartao)
        opcoes = lista()
        if ajuda:
            opcoes.append(linha("Baixar o arquivo certo", f"No site do programa, procure por {instalador.procure_por()}", icone("download-simple", "info")))
        if self.original and os.path.isfile(self.original):
            opcoes.append(linha("Mandar este arquivo para a lixeira", f"{os.path.basename(self.original)}, {tamanho(os.path.getsize(self.original))}", icone("trash", "apoio"),
                                botao("Mandar", "acao", self.jogar_fora)))
        opcoes.append(linha("Tentar com outro arquivo", "Volta para o começo", icone("folder-open", "apoio"), botao("Voltar", "acao", self.comecar)))
        tudo.append(opcoes)
        self.montar(tudo, voltar=self.comecar)

    def jogar_fora(self):
        """Usa a mesma confirmação, as mesmas travas e o mesmo Desfazer da tela Espaço."""
        self.janela.telas["espaco"].pedir_para_tirar(self.original, self.comecar)

    # ----- 5. instalar -----

    def mostrar_andamento(self, frase):
        """Sem botão de voltar: parar no meio deixaria a instalação pela metade."""
        self.pedido += 1
        tudo = coluna(18, margin_top=90)
        tudo.append(Gtk.Spinner(spinning=True, width_request=40, height_request=40, halign=Gtk.Align.CENTER))
        tudo.append(texto(frase, "chamada", wrap=True, justify=Gtk.Justification.CENTER))
        tudo.append(texto("Pode levar alguns minutos. Não desligue o computador.", "apoio", wrap=True, justify=Gtk.Justification.CENTER))
        self.set_child(pagina(tudo, 716))
        self.janela.subtela(TITULO, "", None)
        self.janela.volta.set_visible(False)

    def instalar(self, a, plano):
        if self.janela.ocupado:
            return
        self.mostrar_andamento(f"Instalando {a.nome}…")
        self.janela.trabalhar(True)

        def pronto(app, erro):
            self.janela.trabalhar(False)
            if isinstance(erro, fontes.Cancelado):
                self.conferir(a, plano)
                self.janela.avisar("Nada foi instalado: a senha não foi confirmada")
                return
            if erro:
                self.janela.registrar(historico.FALHA, f"Não instalou {a.nome}", str(erro))
                self.explicar("A instalação não terminou", str(erro), ajuda=False)
                return
            detalhe = " · ".join(x for x in (a.versao, os.path.basename(self.original or a.caminho)) if x)
            self.janela.registrar(historico.INSTALACAO, f"{'Atualizou' if plano.atual else 'Instalou'} {a.nome}", detalhe, plano.entram)
            self.janela.notificar(f"{a.nome} está pronto", "A instalação terminou.")
            self.terminar(a, app)
            self.janela.recarregar()
        em_segundo_plano(lambda: instalador.instalar(a, plano), pronto)

    def terminar(self, a, app):
        tudo = coluna(14, margin_top=40)
        nome = app.nome if app else a.nome
        imagem = Gtk.Image(pixel_size=96)
        if app and app.icone.startswith("/") and os.path.isfile(app.icone):
            imagem.set_from_file(app.icone)
        elif app and app.icone and Gtk.IconTheme.get_for_display(self.get_display()).has_icon(app.icone):
            imagem.set_from_icon_name(app.icone)
        else:
            imagem = icone("check-circle-fill", "bom", 80)
        tudo.append(imagem)
        tudo.append(texto(f"{nome} instalado", "titulo-medio", wrap=True, justify=Gtk.Justification.CENTER))
        no_menu = "Ele já está no menu de aplicativos."
        if app and app.tipo in instalador.APOIO and not instalador.menu_ve(app.tipo):
            no_menu = "Ele aparece no menu quando você sair da conta e entrar de novo. Isso só acontece com o primeiro programa desse tipo."
        tudo.append(texto(no_menu if app else "Ele não tem ícone no menu. Alguns programas só trabalham por trás ou pelo terminal.", "apoio",
                          wrap=True, justify=Gtk.Justification.CENTER))
        if app and (atalho := self.atalho(app)):
            tudo.append(botao("Abrir agora", "principal", lambda: self.lancar(atalho), halign=Gtk.Align.CENTER))
        opcoes = lista(margin_top=14)
        if self.original and os.path.isfile(self.original) and os.path.realpath(self.original) != (app.id if app else ""):
            opcoes.append(linha("Não precisa mais do arquivo que você baixou", f"{os.path.basename(self.original)}, {tamanho(os.path.getsize(self.original))}, em "
                                f"{curto(os.path.dirname(self.original))}", icone("trash", "apoio"), botao("Mandar para a lixeira", "acao", self.jogar_fora)))
        opcoes.append(linha("Mudou de ideia?", "Para tirar, procure por ele em Aplicativos. O backup já vem marcado", icone("clock-counter-clockwise", "apoio"),
                            botao("Ver Aplicativos", "acao", self.ao_sair)))
        tudo.append(opcoes)
        self.montar(tudo)

    @staticmethod
    def atalho(app):
        """O .desktop do programa que acabou de chegar."""
        if app.tipo == fontes.APPIMAGE:
            return next((c for c in app.atalhos if c.endswith(".desktop")), "")
        if app.tipo == fontes.SNAP:
            return next(iter(sorted(glob.glob(f"/var/lib/snapd/desktop/applications/{app.id}_*.desktop"), key=len)), "")
        for nome in app.nomes or [app.id]:
            for pasta in ("/usr/share/applications", "/var/lib/flatpak/exports/share/applications", os.path.expanduser("~/.local/share/flatpak/exports/share/applications")):
                if os.path.isfile(f"{pasta}/{nome}.desktop"):
                    return f"{pasta}/{nome}.desktop"
        return ""

    def lancar(self, atalho):
        # O sistema abre: assim o programa não fica preso ao Faxina nem ao ambiente dele.
        try:
            subprocess.Popen(["gio", "launch", atalho], cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError:
            self.janela.mostrar_erro("Não deu para abrir", "Procure por ele no menu de aplicativos.")
