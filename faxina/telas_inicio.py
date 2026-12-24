# SPDX-License-Identifier: MIT
"""Visão geral, Espaço, Atualizações e Este computador."""

import os
import shutil
import subprocess
import time

from . import atualizacoes, espaco, fontes, historico, limpeza, sistema, verificacao
from .base import Adw, Barra, Gio, GLib, Gtk, coluna, em_segundo_plano, esc, linhas, lista, pagina, texto
from .tela_lentidao import Lentidao
from .tela_novaversao import NovaVersao
from .tela_repetidos import Repetidos
from .telas import icone_app, pilulas, tamanho

ICONES = {verificacao.BOM: ("ph-check-circle-fill-symbolic", "bom"), verificacao.ATENCAO: ("ph-warning-fill-symbolic", "atencao"),
          verificacao.INFO: ("ph-info-symbolic", "info"), verificacao.ESPERA: ("ph-info-symbolic", "apoio")}
ORDEM = {verificacao.ATENCAO: 0, verificacao.ESPERA: 1, verificacao.INFO: 2, verificacao.BOM: 3}
CORES = {"Vídeos": "#62a0ea", "Imagens": "#f08cc0", "Músicas": "#33d17a", "Downloads": "#ff9f43",
         "Outros arquivos seus": "#9a9aa2", "Sistema e aplicativos": "#c9a0e8"}


def reiniciar(janela):
    if shutil.which("gnome-session-quit"):
        # A própria janela do sistema confirma e avisa sobre programas abertos.
        subprocess.Popen(["gnome-session-quit", "--reboot"], start_new_session=True)
    else:
        janela.perguntar("Reiniciar agora?", "Salve o que estiver fazendo antes.", "Reiniciar",
                         lambda: subprocess.Popen(["systemctl", "reboot"], start_new_session=True))


class VisaoGeral(Adw.Bin):
    __gtype_name__ = "FaxinaVisaoGeral"

    def __init__(self, janela):
        super().__init__()
        self.janela, self.medidor = janela, sistema.Medidor()
        self.lendo, self.achados = False, {}
        tudo = coluna(18)

        self.topo = Gtk.Box(spacing=16, css_classes=["cartao"])
        self.coracao = Gtk.Image(icon_name="ph-heartbeat-duotone-symbolic", pixel_size=44, css_classes=["info"])
        self.topo.append(self.coracao)
        meio = coluna(2, hexpand=True, valign=Gtk.Align.CENTER)
        self.titulo = texto("Verificando…", "chamada", xalign=0, wrap=True)
        self.frase = texto("Leva só alguns segundos", "apoio", xalign=0, wrap=True)
        meio.append(self.titulo)
        meio.append(self.frase)
        self.topo.append(meio)
        self.botao = Gtk.Button(label="Verificar de novo", css_classes=["principal"], valign=Gtk.Align.CENTER)
        self.botao.connect("clicked", lambda *_: self.verificar(True))
        self.topo.append(self.botao)
        tudo.append(self.topo)

        self.lista = lista()
        tudo.append(self.lista)

        self.barras = Gtk.Box(spacing=14, homogeneous=True)
        self.cpu = self.criar_barra("ph-cpu-symbolic", "Processador", "#33d17a")
        self.memoria = self.criar_barra("ph-memory-symbolic", "Memória", "#ff9f43")
        self.disco = self.criar_barra("ph-hard-drive-symbolic", "Disco", "#62a0ea")
        tudo.append(self.barras)

        lento = lista()
        linha = Adw.ActionRow(title="O computador está lento?", subtitle="Veja o que está pesando agora")
        linha.add_prefix(Gtk.Image(icon_name="ph-hourglass-medium-symbolic", pixel_size=24, css_classes=["info"]))
        porque = Gtk.Button(label="Descobrir por quê", css_classes=["acao"], valign=Gtk.Align.CENTER)
        porque.connect("clicked", lambda *_: Lentidao(self.janela).examinar())
        linha.add_suffix(porque)
        lento.append(linha)
        tudo.append(lento)
        self.set_child(pagina(tudo, 756))
        self.medir()
        GLib.timeout_add_seconds(2, self.medir)

    def criar_barra(self, icone, nome, cor):
        cartao = coluna(10, css_classes=["cartao"])
        cima = Gtk.Box(spacing=8)
        cima.append(Gtk.Image(icon_name=icone, pixel_size=18))
        cima.append(texto(nome, "secao", hexpand=True, xalign=0))
        valor = texto("", "forte", "numero")
        cima.append(valor)
        cartao.append(cima)
        barra = Barra(8, 0)
        cartao.append(barra)
        self.barras.append(cartao)

        def definir(parte):
            valor.set_label(f"{parte * 100:.0f}%")
            barra.definir([(cor, parte), (None, 1 - parte)])
        return definir

    def medir(self):
        if self.medidor.lido and not self.janela.is_active():
            return GLib.SOURCE_CONTINUE
        d = self.medidor.medir()
        self.medidor.lido = True
        self.cpu(d["cpu"])
        self.memoria(sistema.porcento(*d["memoria"]))
        self.disco(sistema.porcento(*d["disco"]))
        if "computador" in self.janela.telas:
            self.janela.telas["computador"].mostrar(d)
        return GLib.SOURCE_CONTINUE

    # ----- verificação -----

    def verificar(self, tudo=False):
        """Mostra primeiro o que é rápido; atualizações e limpeza chegam depois."""
        if self.lendo:
            return
        self.lendo = True
        self.botao.set_sensitive(False)
        self.titulo.set_label("Verificando…")
        self.frase.set_label("Leva só alguns segundos")
        self.achados["atualizacoes"] = verificacao.Resultado("atualizacoes", verificacao.ESPERA, "Procurando atualizações…", "Pode levar um pouco")

        def pronto(resultados, erro):
            self.lendo = False
            self.botao.set_sensitive(True)
            if erro:
                self.janela.anotar(erro)
                self.titulo.set_label("Não deu para verificar")
                self.frase.set_label("Tente de novo daqui a pouco")
                return
            for nome in ("reinicio", "espaco", "disco", "memoria"):
                self.achados.pop(nome, None)
            self.achados.update({r.id: r for r in resultados})
            self.mostrar()
        em_segundo_plano(verificacao.rapidas, pronto)
        self.janela.telas["atualizacoes"].carregar()
        if tudo:
            self.janela.telas["limpeza"].carregar()

    def receber(self, nome, resultado):
        self.achados.pop(nome, None)
        if resultado:
            self.achados[nome] = resultado
        if not self.lendo:
            self.mostrar()

    def mostrar(self):
        resultados = sorted(self.achados.values(), key=lambda r: ORDEM[r.estado])
        esperando = any(r.estado == verificacao.ESPERA for r in resultados)
        titulo, frase = verificacao.resumir(resultados)
        atencao = any(r.estado == verificacao.ATENCAO for r in resultados)
        if esperando and not atencao:
            titulo, frase = "Verificando…", "Falta ver as atualizações"
        self.titulo.set_label(titulo)
        self.frase.set_label(frase)
        self.coracao.set_css_classes(["atencao" if atencao else "info" if esperando else "bom"])
        self.lista.remove_all()
        for r in resultados:
            icone, cor = ICONES[r.estado]
            linha = Adw.ActionRow(title=esc(r.titulo), subtitle=esc(r.detalhe))
            linha.add_prefix(Gtk.Image(icon_name=icone, pixel_size=24, css_classes=[cor]))
            if r.acao:
                botao = Gtk.Button(label=r.acao, css_classes=["acao"], valign=Gtk.Align.CENTER)
                botao.connect("clicked", self.agir, r.destino)
                linha.add_suffix(botao)
            self.lista.append(linha)

    def agir(self, _botao, destino):
        if destino == "reiniciar":
            reiniciar(self.janela)
        else:
            self.janela.abrir(destino)

    def mostrar_limpeza(self, tamanhos):
        self.receber("limpeza", verificacao.de_limpeza(sum(tamanhos[c.id] for c in limpeza.CATEGORIAS if c.marcada)))

    def estreitar(self, sim):
        direcao = Gtk.Orientation.VERTICAL if sim else Gtk.Orientation.HORIZONTAL
        self.topo.set_orientation(direcao)
        self.barras.set_orientation(direcao)
        self.barras.set_homogeneous(not sim)


class Computador(Adw.Bin):
    __gtype_name__ = "FaxinaComputador"

    def __init__(self, janela):
        super().__init__()
        tudo = coluna(24)
        m = janela.telas["visao"].medidor
        nucleos = "1 núcleo" if m.nucleos == 1 else f"{m.nucleos} núcleos"
        este = self.criar_secao(tudo, "Este computador")
        self.criar_info(este, "Sistema", m.sistema)
        self.criar_info(este, "Processador", f"{m.nome_cpu}, {nucleos}")
        self.memoria = self.criar_info(este, "Memória", "")
        self.disco = self.criar_info(este, "Disco", "")
        self.criar_info(este, "Kernel", "Linux " + m.kernel)
        self.ligado = self.criar_info(este, "Ligado há", "")
        rede = self.criar_secao(tudo, "Rede")
        self.recebendo = self.criar_rede(rede, "ph-arrow-down-symbolic", "Recebendo")
        self.enviando = self.criar_rede(rede, "ph-arrow-up-symbolic", "Enviando")
        self.set_child(pagina(tudo, 636))

    def criar_secao(self, tudo, nome):
        secao, corpo = coluna(10), lista()
        secao.append(texto(nome, "secao", xalign=0))
        secao.append(corpo)
        tudo.append(secao)
        return corpo

    def criar_info(self, corpo, nome, conteudo):
        caixa = Gtk.Box(spacing=12, margin_top=11, margin_bottom=11, margin_start=16, margin_end=16)
        caixa.append(texto(nome, "apoio"))
        valor = texto(conteudo, "numero", hexpand=True, xalign=1, wrap=True, justify=Gtk.Justification.RIGHT)
        caixa.append(valor)
        corpo.append(Gtk.ListBoxRow(child=caixa, activatable=False))
        return valor

    def criar_rede(self, corpo, icone, nome):
        linha = Adw.ActionRow(title=nome, activatable=False)
        linha.add_prefix(Gtk.Image(icon_name=icone, pixel_size=20))
        valor = texto("", "forte", "numero")
        linha.add_suffix(valor)
        corpo.append(linha)

        def definir(por_segundo, total):
            valor.set_label((fontes.tamanho_legivel(por_segundo) or "0 KB") + "/s")
            linha.set_subtitle(f"{tamanho(total)} desde que ligou")
        return definir

    def mostrar(self, d):
        def gb(n):
            return f"{n / 1024 ** 3:.1f}".replace(".", ",")
        self.memoria.set_label(f"{gb(d['memoria'][0])} de {gb(d['memoria'][1])} GB em uso")
        self.disco.set_label(f"{tamanho(d['disco'][0])} de {tamanho(d['disco'][1])} em uso")
        self.ligado.set_label(d["ligado"])
        self.recebendo(d["recebendo"], d["recebido"])
        self.enviando(d["enviando"], d["enviado"])


class Espaco(Adw.Bin):
    __gtype_name__ = "FaxinaEspaco"

    def __init__(self, janela):
        super().__init__()
        self.janela, self.lendo, self.retrato, self.quando, self.aba = janela, False, None, 0, "grandes"
        tudo = coluna(20)
        cartao = coluna(14, css_classes=["cartao"])
        self.titulo = texto("Calculando…", "chamada", xalign=0, wrap=True)
        cartao.append(self.titulo)
        self.barra = Barra(26, 3)
        cartao.append(self.barra)
        self.legenda = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=16, row_spacing=6, max_children_per_line=3,
                                   min_children_per_line=1, homogeneous=False)
        cartao.append(self.legenda)
        tudo.append(cartao)
        self.filtros = pilulas([("Arquivos grandes", "grandes"), ("Pastas", "pastas"), ("Esquecidos em Downloads", "esquecidos"),
                             ("Repetidos", "repetidos")], self.trocar)
        tudo.append(self.filtros)
        self.repetidos = Repetidos(janela)
        self.repetidos.set_visible(False)
        tudo.append(self.repetidos)
        self.lista = lista()
        self.estado = texto("Olhando as suas pastas…", "apoio", margin_top=20, wrap=True, justify=Gtk.Justification.CENTER)
        tudo.append(self.lista)
        tudo.append(self.estado)
        tudo.append(texto("O que você apagar daqui vai para a lixeira. O espaço volta quando ela for esvaziada.", "apoio", "menor",
                          wrap=True, justify=Gtk.Justification.CENTER))
        self.set_child(pagina(tudo, 716))
        self.lista.set_visible(False)
        self.connect("map", lambda *_: self.carregar() if not self.retrato or time.monotonic() - self.quando > 120 else None)

    def trocar(self, aba):
        self.aba = aba
        self.mostrar_lista()

    def carregar(self):
        if self.lendo:
            return
        self.lendo = True

        def pronto(retrato, erro):
            self.lendo = False
            if erro:
                self.janela.anotar(erro)
                self.titulo.set_label("Não deu para calcular")
                self.estado.set_label("Tente de novo daqui a pouco.")
                return
            self.retrato, self.quando = retrato, time.monotonic()
            self.mostrar()
        em_segundo_plano(espaco.retratar, pronto)

    def mostrar(self):
        r = self.retrato
        self.titulo.set_label(f"{tamanho(r.total - r.livre)} usados, {tamanho(r.livre)} livres")
        partes = [(nome, n) for nome, n in r.partes if n >= 10**6]
        self.barra.definir([(CORES[nome], n / r.total) for nome, n in partes] + [(None, r.livre / r.total)])
        self.legenda.remove_all()
        for nome, n in partes:
            item = Gtk.Box(spacing=8)
            item.append(Barra(12, 0, [(CORES[nome], 1)], 12))
            item.append(texto(nome))
            item.append(texto(tamanho(n), "apoio", "numero"))
            self.legenda.append(Gtk.FlowBoxChild(child=item, focusable=False))
        self.mostrar_lista()

    def mostrar_lista(self):
        nos_repetidos = self.aba == "repetidos"
        self.repetidos.set_visible(nos_repetidos)
        if nos_repetidos:
            self.lista.set_visible(False)
            self.estado.set_visible(False)
            return
        if not self.retrato:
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
            apagar.connect("clicked", lambda *_: self.pedir(arquivo))
            linha.add_suffix(apagar)
        return linha

    def abrir(self, caminho, dentro):
        janelinha = Gtk.FileLauncher(file=Gio.File.new_for_path(caminho))
        (janelinha.open_containing_folder if dentro else janelinha.launch)(self.janela, None, None)

    def pedir(self, a):
        self.janela.perguntar("Mandar para a lixeira?", f"{limpeza.curto(a.caminho)}\n{tamanho(a.tamanho)}", "Mandar para a lixeira",
                              lambda: self.apagar(a))

    def apagar(self, a):
        self.janela.esperar(True)

        def pronto(_resultado, erro):
            self.janela.esperar(False)
            if erro:
                self.janela.mostrar_erro("O arquivo não foi apagado", str(erro))
                return
            for grupo in (self.retrato.grandes, self.retrato.esquecidos):
                grupo[:] = [x for x in grupo if x.caminho != a.caminho]
            self.mostrar_lista()
            self.janela.avisar(f"{os.path.basename(a.caminho)} foi para a lixeira")
            self.janela.registrar(historico.LIXEIRA, f"Mandou {os.path.basename(a.caminho)} para a lixeira",
                                  f"{tamanho(a.tamanho)} · Estava em {limpeza.curto(os.path.dirname(a.caminho))}")
            self.janela.telas["limpeza"].carregar()
        em_segundo_plano(lambda: espaco.para_lixeira(a.caminho), pronto)


class Atualizacoes(Adw.Bin):
    __gtype_name__ = "FaxinaAtualizacoes"

    def __init__(self, janela):
        super().__init__()
        self.janela, self.lendo, self.busca, self.versao = janela, False, None, None
        tudo = coluna(20)
        topo = coluna(8, margin_top=8)
        self.titulo = texto("Procurando…", "grande", wrap=True, justify=Gtk.Justification.CENTER)
        self.frase = texto("Pode levar um pouco", "apoio", wrap=True, justify=Gtk.Justification.CENTER)
        topo.append(self.titulo)
        topo.append(self.frase)
        self.andando = coluna(10, margin_top=10, visible=False)
        self.barra = Barra(12, 0)
        self.passo = texto("", "apoio", wrap=True, justify=Gtk.Justification.CENTER)
        self.andando.append(self.barra)
        self.andando.append(self.passo)
        topo.append(self.andando)
        botoes = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER, margin_top=10)
        self.botao = Gtk.Button(label="Atualizar tudo", css_classes=["principal", "redondo"], visible=False)
        self.botao.connect("clicked", lambda *_: self.confirmar())
        self.de_novo = Gtk.Button(label="Buscar novidades", css_classes=["adicionar", "redonda"], sensitive=False)
        self.de_novo.connect("clicked", lambda *_: self.buscar())
        botoes.append(self.botao)
        botoes.append(self.de_novo)
        topo.append(botoes)
        tudo.append(topo)
        self.corpo = coluna(20)
        tudo.append(self.corpo)
        self.versao = NovaVersao(janela, lambda nova: tudo.reorder_child_after(self.versao, topo if nova else self.corpo) if self.versao else None)
        tudo.append(self.versao)
        self.versao.mostrar()
        self.set_child(pagina(tudo, 636))

    def carregar(self):
        if self.lendo:
            return
        self.lendo = True
        apps = [x.app for x in linhas(self.janela.telas["apps"].lista)]

        def pronto(busca, erro):
            self.lendo = False
            self.de_novo.set_sensitive(True)
            if erro:
                self.janela.anotar(erro)
                busca = atualizacoes.Busca(erros=[str(erro)])
            for e in busca.erros:
                self.janela.anotar(e)
            self.busca = busca
            self.mostrar()
            self.janela.telas["visao"].receber("atualizacoes", verificacao.de_atualizacoes(busca))
        em_segundo_plano(lambda: atualizacoes.procurar(apps or fontes.listar_sistema()), pronto)

    def mostrar(self):
        b = self.busca
        while filho := self.corpo.get_first_child():
            self.corpo.remove(filho)
        n = len(b.itens)
        self.botao.set_visible(bool(n))
        quando = time.strftime("Última busca em %d/%m às %H:%M.", time.localtime(b.quando)) if b.quando else ""
        if not n:
            self.titulo.set_label("Não deu para ver tudo" if b.erros else "Tudo atualizado")
            self.frase.set_label("Confira a internet e tente de novo." if b.erros else quando)
            return
        self.titulo.set_label("1 atualização" if n == 1 else f"{n} atualizações")
        baixar = f"Vai baixar cerca de {tamanho(b.baixar)}. " if b.baixar else ""
        self.frase.set_label(f"{baixar}Você pode continuar usando o computador. {quando}")
        seguras = [i for i in b.itens if i.seguranca]
        if seguras:
            linha = Adw.ActionRow(title="1 correção de segurança" if len(seguras) == 1 else f"{len(seguras)} correções de segurança",
                                  subtitle="Recomendadas: " + esc(", ".join(i.nome for i in seguras[:6]) + (" e outras" if len(seguras) > 6 else "")))
            linha.add_prefix(Gtk.Image(icon_name="ph-shield-warning-fill-symbolic", pixel_size=24, css_classes=["atencao"]))
            linha.add_suffix(texto(tamanho(sum(i.tamanho for i in seguras)), "apoio", "numero"))
            self.criar_secao("Segurança", [linha])
        apps = [i for i in b.itens if i.aplicativo and not i.seguranca]
        if apps:
            self.criar_secao("Aplicativos", [self.criar(i) for i in apps])
        resto = [i for i in b.itens if not i.aplicativo and not i.seguranca]
        if resto:
            grupo = Adw.ExpanderRow(title="1 parte do sistema" if len(resto) == 1 else f"{len(resto)} partes do sistema",
                                    subtitle="Peças que os programas usam por dentro")
            grupo.add_prefix(Gtk.Image(icon_name="ph-package-symbolic", pixel_size=24))
            for i in resto[:200]:
                grupo.add_row(self.criar(i, False))
            self.criar_secao("Sistema", [grupo])

    def criar_secao(self, nome, conteudo):
        secao, corpo = coluna(10), lista()
        secao.append(texto(nome, "secao", xalign=0))
        for linha in conteudo:
            corpo.append(linha)
        secao.append(corpo)
        self.corpo.append(secao)

    def criar(self, i, com_icone=True):
        if i.de and i.para and i.de != i.para:
            versao = f"Da versão {i.de} para a {i.para}"
        else:
            versao = f"Versão {i.para}" if i.para else "Correções internas"
        linha = Adw.ActionRow(title=esc(i.nome), subtitle=esc(versao))
        if com_icone:
            linha.add_prefix(icone_app(self, i.icone, 32))
        linha.add_suffix(texto(fontes.tamanho_legivel(i.tamanho), "apoio", "numero"))
        return linha

    def confirmar(self):
        if self.janela.ocupado or not self.busca:
            return
        self.janela.perguntar("Atualizar tudo?", "Pode levar vários minutos. Não desligue o computador até terminar. Programas abertos usam "
                              "a versão nova depois que você fechar e abrir de novo.", "Atualizar", self.instalar, perigo=False)

    def mostrar_andamento(self, fracao, frase):
        self.titulo.set_label(f"Atualizando… {fracao * 100:.0f}%")
        self.barra.definir([("#1c71d8", fracao), (None, 1 - fracao)])
        self.passo.set_label(frase)
        return GLib.SOURCE_REMOVE

    def instalar(self):
        itens = list(self.busca.itens)
        self.janela.trabalhar(True)
        self.set_sensitive(True)  # não há o que clicar aqui, e apagada a barra ficaria difícil de ler
        self.botao.set_visible(False)
        self.de_novo.set_visible(False)
        self.andando.set_visible(True)
        self.mostrar_andamento(0, "Preparando")
        self.frase.set_label("Não desligue o computador. Pode levar vários minutos.")

        def pronto(_resultado, erro):
            self.janela.trabalhar(False)
            self.andando.set_visible(False)
            self.de_novo.set_visible(True)
            n = "1 item" if len(itens) == 1 else f"{len(itens)} itens"
            if erro and not isinstance(erro, fontes.Cancelado):
                self.janela.registrar(historico.FALHA, "Uma atualização não terminou", str(erro))
                self.janela.notificar("A atualização não terminou", "Abra o Faxina para ver o motivo.")
            elif not erro:
                self.janela.registrar(historico.ATUALIZACAO, f"Atualizou {n}", "", [
                    f"{i.nome}: {i.de} → {i.para}" if i.de and i.para and i.de != i.para else i.nome for i in itens])
                self.janela.notificar("Tudo atualizado", f"{n} com a versão nova.")
            if isinstance(erro, fontes.Cancelado):
                self.janela.avisar("Nada foi atualizado")
            elif erro:
                self.janela.mostrar_erro("A atualização não terminou", str(erro))
            else:
                self.janela.avisar("Atualizações instaladas")
            self.janela.recarregar()
            self.janela.telas["visao"].verificar()
        em_segundo_plano(lambda: atualizacoes.instalar(itens, lambda f, t: GLib.idle_add(self.mostrar_andamento, f, t)), pronto)

    def buscar(self):
        if self.janela.ocupado or self.lendo:
            return
        self.janela.trabalhar(True)
        self.titulo.set_label("Procurando…")

        def pronto(_resultado, erro):
            self.janela.trabalhar(False)
            if isinstance(erro, fontes.Cancelado):
                self.janela.avisar("Busca cancelada")
            elif erro:
                self.janela.mostrar_erro("A busca não terminou", str(erro))
            self.carregar()
        em_segundo_plano(atualizacoes.buscar_de_novo, pronto)
