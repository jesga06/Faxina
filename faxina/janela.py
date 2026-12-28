# SPDX-License-Identifier: MIT
"""Janela principal: menu lateral à esquerda, tela escolhida à direita."""

import glob
import os
import subprocess
import sys
import traceback

from gi.repository import Gio

from . import CONTRIBUIDORES, IDEALIZADOR, VERSAO, config, demonstracao, fontes, historico, limpeza, novaversao, repetidos, verificacao
from .base import Adw, Gdk, GLib, Graphene, Gtk, Pango, css, esc, linhas, texto
from .telas import Aplicativos, Inicializacao, Limpeza, Preferencias, aplicar_tema
from .tela_espaco import Espaco
from .tela_historico import Historico
from .tela_lentidao import Lentidao
from .telas_inicio import Atualizacoes, Computador, VisaoGeral
from .tela_privacidade import Privacidade
from .tela_triturador import Triturador
from .telas_sistema import Processos, Repositorios, Servicos

ID = "local.faxina.Faxina"
RAIZ = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TELAS = os.environ.get("FAXINA_TELAS") or os.path.join(RAIZ, "telas")  # imagens do teste automático
MENU = [("visao", "gauge", "Visão geral"), ("limpeza", "broom", "Limpeza"), ("espaco", "chart-pie-slice", "Espaço"),
        ("atualizacoes", "arrows-clockwise", "Atualizações"), ("privacidade", "shield-check", "Privacidade"),
        ("triturador", "scissors", "Triturador"), ("apps", "squares-four", "Aplicativos"), ("inicio", "rocket-launch", "Inicialização"),
        ("historico", "clock-counter-clockwise", "Histórico")]
AVANCADO = [("processos", "pulse", "Processos"), ("servicos", "gear-six", "Serviços"), ("repositorios", "package", "Repositórios"),
            ("computador", "desktop", "Este computador")]


def avancado():
    """As telas avançadas que servem neste sistema. No NixOS, a origem dos programas é a configuração."""
    return [item for item in AVANCADO if item[0] != "repositorios" or not fontes.base_nixos()]


DISCORD = "https://discord.com/invite/9AKK9VEHWb"


class Janela(Adw.ApplicationWindow):
    __gtype_name__ = "FaxinaJanela"

    def __init__(self, app):
        super().__init__(application=app, title="Faxina", default_width=1080, default_height=760)
        # Acrescenta a classe; passar css_classes apagaria as que dão fundo, sombra e cantos à janela.
        self.add_css_class("faxina")
        self.set_size_request(360, 480)
        self.ocupado = False  # preparando ou alterando algo
        self.alterando = False  # apagando ou removendo: não pode fechar
        self.acordado = 0  # pedido para o computador não dormir
        self.connect("close-request", self.ao_fechar)

        self.avisos = Adw.ToastOverlay()
        self.dividida = Adw.NavigationSplitView(min_sidebar_width=236, max_sidebar_width=236)
        self.avisos.set_child(self.dividida)
        self.set_content(self.avisos)

        # Lado esquerdo
        lado = Adw.ToolbarView()
        barra = Adw.HeaderBar(show_title=False)
        barra.pack_start(texto("Faxina", "marca"))
        opcoes = Gio.Menu()
        opcoes.append("Atualizar", "app.atualizar")
        opcoes.append("Preferências", "app.preferencias")
        opcoes.append("Procurar versão nova", "app.versao")
        opcoes.append("Conversar no Discord", "app.discord")
        opcoes.append("Sobre o Faxina", "app.sobre")
        barra.pack_end(Gtk.MenuButton(icon_name="ph-list-symbolic", menu_model=opcoes, tooltip_text="Menu principal"))
        lado.add_top_bar(barra)
        self.menu = Gtk.ListBox(css_classes=["menu-lateral"], selection_mode=Gtk.SelectionMode.BROWSE)
        self.avancadas = []
        for item in MENU:
            self.menu.append(self.criar_item(*item))
        self.cabeca = self.criar_cabeca()
        self.menu.append(self.cabeca)
        for item in avancado():
            linha = self.criar_item(*item)
            linha.set_visible(False)
            self.avancadas.append(linha)
            self.menu.append(linha)
        self.menu.connect("row-selected", self.ao_escolher)
        self.menu.connect("row-activated", self.ao_ativar)
        lado.set_content(Gtk.ScrolledWindow(child=self.menu, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.dividida.set_sidebar(Adw.NavigationPage(child=lado, title="Faxina"))

        # Lado direito
        direita = Adw.ToolbarView()
        topo = Adw.HeaderBar()
        self.titulo = Adw.WindowTitle(title="Visão geral")
        topo.set_title_widget(self.titulo)
        self.volta = Gtk.Button(visible=False, css_classes=["flat"])
        nome = Gtk.Box(spacing=6)
        nome.append(Gtk.Image(icon_name="ph-caret-left-symbolic", pixel_size=16))
        self.volta_nome = texto("", ellipsize=Pango.EllipsizeMode.END, max_width_chars=14)
        nome.append(self.volta_nome)
        self.volta.set_child(nome)
        self.volta.connect("clicked", lambda *_: self.voltar())
        topo.pack_start(self.volta)
        self.girando = Gtk.Spinner()
        topo.pack_start(self.girando)
        direita.add_top_bar(topo)
        self.pilha = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        self.pilha.set_hhomogeneous(False)  # senão a tela mais larga alarga todas
        self.telas = {}
        for chave, classe in (("visao", VisaoGeral), ("limpeza", Limpeza), ("espaco", Espaco), ("atualizacoes", Atualizacoes),
                              ("privacidade", Privacidade), ("apps", Aplicativos), ("inicio", Inicializacao), ("processos", Processos),
                              ("servicos", Servicos), ("repositorios", Repositorios), ("computador", Computador), ("historico", Historico), ("triturador", Triturador)):
            self.telas[chave] = classe(self)
        for chave, tela in self.telas.items():
            self.pilha.add_named(tela, chave)
        direita.set_content(self.pilha)
        self.conteudo = Adw.NavigationPage(child=direita, title="Visão geral")
        self.dividida.set_content(self.conteudo)

        # Janela estreita: o menu vira uma tela própria e os cartões ficam empilhados.
        estreita = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 760px"))
        estreita.connect("apply", lambda *_: self.estreitar(True))
        estreita.connect("unapply", lambda *_: self.estreitar(False))
        self.add_breakpoint(estreita)
        # Só um desses vale por vez, e o último ganha: o menor também precisa estreitar.
        apertada = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 540px"))
        apertada.connect("apply", lambda *_: (self.estreitar(True), self.telas["apps"].apertar(True)))
        apertada.connect("unapply", lambda *_: (self.estreitar(False), self.telas["apps"].apertar(False)))
        self.add_breakpoint(apertada)

        self.menu.select_row(self.menu.get_row_at_index(0))
        self.recarregar()
        self.telas["visao"].verificar()
        if not getattr(app, "autoteste", False):
            self.telas["atualizacoes"].versao.ao_abrir()

    def criar_item(self, chave, icone, nome):
        caixa = Gtk.Box(spacing=12)
        imagem = Gtk.Image(icon_name=f"ph-{icone}-duotone-symbolic", pixel_size=20, css_classes=[f"cor-{chave}"])
        caixa.append(imagem)
        caixa.append(texto(nome))
        linha = Gtk.ListBoxRow(child=caixa)
        linha.chave, linha.nome, linha.icone, linha.imagem = chave, nome, icone, imagem
        return linha

    def criar_cabeca(self):
        caixa = Gtk.Box(spacing=12)
        caixa.append(texto("Avançado", hexpand=True, xalign=0))
        self.seta = Gtk.Image(icon_name="ph-caret-down-symbolic", pixel_size=16)
        caixa.append(self.seta)
        linha = Gtk.ListBoxRow(child=caixa, selectable=False, css_classes=["cabeca", "activatable"])
        linha.chave = ""
        return linha

    def mostrar_avancado(self, sim):
        self.seta.set_from_icon_name("ph-caret-up-symbolic" if sim else "ph-caret-down-symbolic")
        for linha in self.avancadas:
            linha.set_visible(sim)

    def ao_ativar(self, _menu, linha):
        if linha is self.cabeca:
            self.mostrar_avancado(not self.avancadas[0].get_visible())
        else:
            if linha.chave in ("espaco", "apps", "limpeza") and not self.alterando:
                self.telas[linha.chave].ao_inicio()
            self.dividida.set_show_content(True)

    def estreitar(self, sim):
        self.dividida.set_collapsed(sim)
        self.telas["visao"].estreitar(sim)

    def ao_escolher(self, _menu, escolhida):
        if escolhida is None:
            return
        for linha in linhas(self.menu):
            if linha is self.cabeca:
                continue
            linha.imagem.set_from_icon_name(f"ph-{linha.icone}{'-fill' if linha is escolhida else '-duotone'}-symbolic")
        if escolhida.chave != "espaco" or self.telas["espaco"].trilha:
            self.telas["espaco"].ao_inicio()
        if not self.alterando:
            self.telas["apps"].ao_inicio()
            self.telas["limpeza"].ao_inicio()
        self.pilha.set_visible_child_name(escolhida.chave)
        self.titulo.set_title(escolhida.nome)
        self.conteudo.set_title(escolhida.nome)

    def subtela(self, nome, de_onde="", voltar=None):
        """Troca o título e mostra o botão de voltar. Sem nome, desfaz."""
        self.volta.set_visible(bool(nome))
        self.volta_nome.set_label(de_onde)
        self.volta.set_tooltip_text(f"Voltar para {de_onde}" if nome else "")
        self.voltar = voltar or (lambda: None)
        escolhida = self.menu.get_selected_row()
        self.titulo.set_title(nome or (escolhida.nome if escolhida else ""))

    def abrir(self, chave):
        for linha in linhas(self.menu):
            if linha.chave == chave:
                if linha in self.avancadas:
                    self.mostrar_avancado(True)
                self.menu.select_row(linha)
        self.dividida.set_show_content(True)

    def recarregar(self):
        if not self.ocupado:
            for chave, tela in self.telas.items():
                # As outras carregam ao serem abertas.
                if chave in ("limpeza", "apps", "inicio") or (chave in ("espaco", "privacidade", "processos", "servicos", "repositorios", "historico") and tela.get_mapped()):
                    tela.carregar()

    # ----- estado e mensagens -----

    def esperar(self, sim):
        self.ocupado = sim
        self.girando.set_spinning(sim)
        for chave in ("limpeza", "espaco", "atualizacoes", "privacidade", "apps", "processos", "servicos", "repositorios", "historico", "triturador"):
            self.telas[chave].set_sensitive(not sim)

    def trabalhar(self, sim):
        self.alterando = sim
        # O notebook não dorme nem encerra a sessão com o apt no meio do caminho.
        app = self.get_application()
        if sim and app and not self.acordado:
            self.acordado = app.inhibit(self, Gtk.ApplicationInhibitFlags.SUSPEND | Gtk.ApplicationInhibitFlags.LOGOUT, "O Faxina está terminando uma tarefa")
        elif not sim and self.acordado:
            app.uninhibit(self.acordado)
            self.acordado = 0
        self.esperar(sim)

    def ao_fechar(self, *_):
        """Fechar no meio poderia interromper a instalação pela metade."""
        if self.alterando:
            # Na frente do aviso da própria tarefa, que só sai quando ela termina.
            self.avisar("Espere terminar antes de fechar", na_frente=True)
        return self.alterando

    def avisar(self, mensagem, acao="", fazer=None, fica=False, na_frente=False):
        """Com `fica`, o aviso não some sozinho: quem chamou o tira com `dismiss()` quando a tarefa termina."""
        aviso = Adw.Toast(title=esc(mensagem))
        if fica:
            # Frase comprida, que na janela estreita seria cortada. A altura do aviso sai da largura que o texto pede, não da que ele recebe.
            aviso.set_custom_title(texto(mensagem, "heading", wrap=True, max_width_chars=34, xalign=0, margin_top=8, margin_bottom=8))
            aviso.set_timeout(0)
        if na_frente:
            aviso.set_priority(Adw.ToastPriority.HIGH)
        if acao:
            aviso.set_button_label(acao)
            aviso.set_timeout(12)  # tempo de ler e decidir
            aviso.connect("button-clicked", lambda *_: fazer())
        self.avisos.add_toast(aviso)
        return aviso

    def registrar(self, tipo, titulo, detalhe="", itens=(), backup=""):
        """Guarda no histórico o que acabou de ser feito."""
        if erro := historico.registrar(tipo, titulo, detalhe, itens, backup):
            self.anotar(erro)
        if self.telas["historico"].get_mapped():
            self.telas["historico"].carregar()

    def notificar(self, titulo, corpo):
        """Avisa pelo sistema quando a pessoa está em outra janela."""
        if not self.is_active():
            aviso = Gio.Notification.new(titulo)
            aviso.set_body(corpo)
            self.get_application().send_notification("faxina", aviso)

    @staticmethod
    def anotar(erro):
        print(f"Faxina: {erro}", file=sys.stderr)

    def mostrar_erro(self, titulo, corpo, depois=None):
        dialogo = Adw.AlertDialog(heading=titulo, body=corpo)
        dialogo.add_response("ok", "Entendi")
        if depois:
            dialogo.connect("response", lambda *_: depois())
        dialogo.present(self)

    def perguntar(self, titulo, corpo, acao, fazer, extra=None, desistir=None, perigo=True, recusar="Cancelar", trava=None):
        dialogo = Adw.AlertDialog(heading=titulo, body=corpo)
        if extra:
            dialogo.set_extra_child(extra)
        dialogo.add_response("cancelar", recusar)
        dialogo.add_response("fazer", acao)
        dialogo.set_response_appearance("fazer", Adw.ResponseAppearance.DESTRUCTIVE if perigo else Adw.ResponseAppearance.SUGGESTED)
        dialogo.set_default_response("cancelar")
        if trava:  # só libera o botão depois de marcar a caixa
            dialogo.set_response_enabled("fazer", False)
            trava.connect("toggled", lambda c: dialogo.set_response_enabled("fazer", c.get_active()))
        dialogo.set_close_response("cancelar")
        dialogo.connect("response", lambda _d, r: fazer() if r == "fazer" else desistir() if desistir else None)
        dialogo.present(self)


class Aplicativo(Adw.Application):
    __gtype_name__ = "FaxinaAplicativo"

    def __init__(self, autoteste=False, inicial=""):
        super().__init__(application_id=ID + ("Teste" if autoteste else ""), flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.autoteste, self.inicial = autoteste, inicial
        self.falhou = self.terminou = False
        self.reabrir = False  # acabou de se atualizar

    def do_startup(self):
        Adw.Application.do_startup(self)
        tela = Gdk.Display.get_default()
        # Os ícones ficam na memória. Lidos do disco, sumiriam se os arquivos do Faxina saíssem do lugar com ele aberto.
        with open(os.path.join(RAIZ, "dados", "icones.gresource"), "rb") as arq:
            Gio.resources_register(Gio.Resource.new_from_data(GLib.Bytes.new(arq.read())))
        Gtk.IconTheme.get_for_display(tela).add_resource_path("/local/faxina/icones")
        self.estilo = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(tela, self.estilo, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        aplicar_tema(config.tema())
        tema = Adw.StyleManager.get_default()
        tema.connect("notify::dark", self.pintar)
        self.pintar(tema)
        for nome, acao, teclas in (("sobre", self.ao_sobre, []), ("preferencias", self.ao_preferencias, ["<Control>comma"]), ("sair", self.ao_sair, ["<Control>q"]),
                                   ("atualizar", self.ao_atualizar, ["F5", "<Control>r"]), ("limpeza", self.ao_limpeza, []), ("versao", self.ao_versao, []),
                                   ("discord", self.ao_discord, [])):
            a = Gio.SimpleAction.new(nome, None)
            a.connect("activate", acao)
            self.add_action(a)
            self.set_accels_for_action(f"app.{nome}", teclas)

    def pintar(self, tema, *_):
        self.estilo.load_from_string(css(tema.get_dark()))

    def recusar(self):
        """Fora das famílias suportadas, metade das telas mostraria informação errada."""
        janela = Adw.ApplicationWindow(application=self, title="Faxina", default_width=520, default_height=420)
        janela.add_css_class("faxina")
        tela = Adw.ToolbarView()
        tela.add_top_bar(Adw.HeaderBar())
        tela.set_content(Adw.StatusPage(icon_name="ph-info-symbolic", title="Este sistema não é compatível", description=esc(fontes.motivo_da_recusa())))
        janela.set_content(tela)
        janela.present()
        self.falhou = True

    def do_activate(self):
        if not fontes.suportado():
            self.recusar()
            return
        janela = self.get_active_window() or Janela(self)
        janela.present()
        if self.inicial:
            janela.abrir(self.inicial)
            self.inicial = ""
        if self.autoteste:
            self.passos, self.atual = iter([m[0] for m in MENU + avancado()]), None
            for antiga in glob.glob(os.path.join(TELAS, "*.png")):
                os.unlink(antiga)
            self.voltas = self.tentativas = 0
            # Cliques durante o teste trocariam a tela na hora da foto.
            janela.set_can_target(False)
            aviso = Adw.Toast(title="Teste automático: espere a janela fechar sozinha", timeout=0)
            janela.avisos.add_toast(aviso)
            GLib.timeout_add(1500, self.passo, janela)

    def do_open(self, arquivos, _n, _dica):
        """Dois cliques em um pacote, ou `faxina arquivo.deb`."""
        self.do_activate()
        caminho = arquivos[0].get_path() if arquivos else ""
        if caminho and not self.falhou and (janela := self.get_active_window()):
            janela.abrir("apps")
            janela.telas["apps"].abrir_instalar(caminho)

    def passo(self, janela):
        """Um erro no teste precisa encerrar o programa, e não deixar a janela aberta esperando."""
        try:
            if janela.get_mapped():
                return self.conferir(janela)
            print("A janela foi fechada antes de o teste terminar.")
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        self.falhou = True
        self.quit()
        return GLib.SOURCE_REMOVE

    def conferir(self, janela):
        """Usado pelo instalar.sh: passa pelas telas, guarda uma imagem de cada em telas/ e fecha."""
        apps = janela.telas["apps"]
        self.voltas += 1
        if (apps.carregando or not janela.telas["limpeza"].tamanhos) and self.voltas < 40:
            return GLib.SOURCE_CONTINUE
        if self.voltas < 1000:
            self.voltas = 1000
            contagem = {}
            for linha in linhas(apps.lista):
                contagem[linha.app.tipo] = contagem.get(linha.app.tipo, 0) + 1
            print("Aplicativos encontrados:", contagem)
            print("Inicialização:", len(janela.telas["inicio"].itens))
            self.falhou = (not contagem and not fontes.base_nixos()) or not janela.telas["limpeza"].tamanhos
        else:
            tela = janela.telas.get(self.atual)
            if (tela and getattr(tela, "lendo", False) and self.tentativas < 25) or not self.fotografar(janela, self.atual):
                # A tela ainda não foi desenhada: tenta de novo daqui a pouco.
                self.tentativas += 1
                if self.tentativas > 40:
                    raise RuntimeError(f"A tela {self.atual} não apareceu a tempo da foto.")
                return GLib.SOURCE_CONTINUE
            self.tentativas = 0
            if self.atual == "atualizacoes" and tela.busca:
                print("Atualizações:", len(tela.busca.itens), "erros:", tela.busca.erros)
            if self.atual in ("processos", "servicos", "repositorios"):
                print(f"{self.atual}:", len(list(linhas(janela.telas[self.atual].lista))))
        proximo = next(self.passos, None)
        if proximo is None and self.atual == "revisao":
            self.atual = "preferencias"
            self.abertos.append(Preferencias(janela).dialogo)
            return GLib.SOURCE_CONTINUE
        if proximo is None and self.atual == "preferencias":
            self.atual = "lentidao"
            exame = Lentidao(janela)
            self.abertos.append(exame.dialogo)
            exame.mostrar([verificacao.Resultado("x", verificacao.ATENCAO, "Exemplo", "Só para o teste", "Ver", "processos")], None)
            return GLib.SOURCE_CONTINUE
        if proximo is None and self.atual == "lentidao":
            # Um grupo inventado confere a aparência dos repetidos sem ler os arquivos da pessoa.
            for dialogo in reversed(self.abertos):
                if dialogo is not None:
                    dialogo.force_close()
            self.atual = "instalar"
            janela.abrir("apps")
            janela.telas["apps"].abrir_instalar()
            return GLib.SOURCE_CONTINUE
        if proximo is None and self.atual == "instalar":
            self.atual = "dentro"
            janela.telas["apps"].instalar.explicar("Exemplo", "Só para o teste")
            janela.abrir("espaco")
            janela.telas["espaco"].entrar("Outros arquivos seus", 0)
            return GLib.SOURCE_CONTINUE
        if proximo is None and self.atual == "dentro":
            self.atual = "repetidos"
            janela.telas["espaco"].abrir_sair()
            janela.telas["espaco"].ao_inicio()
            janela.telas["espaco"].trocar("repetidos")
            janela.telas["espaco"].repetidos.mostrar(
                [repetidos.Grupo(3 * 10**6, [repetidos.Copia("/exemplo/a.jpg", 0), repetidos.Copia("/exemplo/b.jpg", 0)])], None)
            return GLib.SOURCE_CONTINUE
        if proximo is None and self.atual == "repetidos":
            self.atual = "dados"
            janela.abrir("privacidade")
            demonstracao.dados_escondidos(janela.telas["privacidade"])
            return GLib.SOURCE_CONTINUE
        if proximo is None and self.atual == "dados":
            self.atual = "uso"
            janela.telas["privacidade"].abrir_aba("uso")
            return GLib.SOURCE_CONTINUE
        if proximo is None and self.atual != "uso":
            # Abre a revisão da limpeza só para conferir a aparência; não apaga nada.
            janela.abrir("limpeza")
            self.atual = "revisao"
            limpar = janela.telas["limpeza"]
            dialogo = limpar.revisar([(c, limpeza.itens(c.id)) for c in limpeza.categorias()], None)
            self.abertos = [dialogo] if dialogo is not None else []
            return GLib.SOURCE_CONTINUE
        if proximo is None:
            with open("/proc/self/status", encoding="utf-8") as arq:
                memoria = next(int(x.split()[1]) for x in arq if x.startswith("VmRSS"))
            print(f"Memória do Faxina no fim do teste: {memoria // 1024} MB")
            self.terminou = True
            self.quit()
            return GLib.SOURCE_REMOVE
        self.atual = proximo
        janela.abrir(proximo)
        return GLib.SOURCE_CONTINUE

    @staticmethod
    def fotografar(janela, nome):
        pintura = Gtk.WidgetPaintable.new(janela)
        largura, altura = janela.get_width(), janela.get_height()
        tela = Gtk.Snapshot()
        pintura.snapshot(tela, largura, altura)
        no = tela.to_node()
        if no is None:
            return False
        area = Graphene.Rect().init(0, 0, largura, altura)
        pasta = TELAS
        os.makedirs(pasta, exist_ok=True)
        janela.get_native().get_renderer().render_texture(no, area).save_to_png(os.path.join(pasta, nome + ".png"))
        return True

    def ao_atualizar(self, *_):
        if janela := self.get_active_window():
            janela.recarregar()
            janela.telas["visao"].verificar()

    def ao_limpeza(self, *_):
        """Usada pelo lembrete quando o Faxina já está aberto."""
        if janela := self.get_active_window():
            janela.abrir("limpeza")

    def ao_versao(self, *_):
        if janela := self.get_active_window():
            janela.abrir("atualizacoes")
            janela.telas["atualizacoes"].versao.chamar()

    def ao_preferencias(self, *_):
        if janela := self.get_active_window():
            Preferencias(janela)

    def ao_sair(self, *_):
        if janela := self.get_active_window():
            janela.close()

    def ao_discord(self, *_):
        Gtk.UriLauncher(uri=DISCORD).launch(self.get_active_window(), None, None)

    def ao_sobre(self, *_):
        sobre = Adw.AboutDialog(
            application_name="Faxina", application_icon=ID, version=VERSAO,
            comments="Cuida do computador: limpeza, espaço, atualizações, aplicativos e privacidade.\n\n"
                     "Inspirado no Stacer, no CCleaner e no PrivaZer. Ícones Phosphor (MIT).",
            license_type=Gtk.License.MIT_X11,
            website="https://github.com/bezkyn/Faxina", issue_url="https://github.com/bezkyn/Faxina/issues",
            developer_name=IDEALIZADOR, copyright=f"© 2026 {IDEALIZADOR}",
        )
        sobre.add_link("Conversar no Discord", DISCORD)
        sobre.add_credit_section("Idealizado por", [f"@{IDEALIZADOR} https://github.com/{IDEALIZADOR}"])
        sobre.add_credit_section("Contribuíram", [f"@{quem} ({o_que}) https://github.com/{quem}" for quem, o_que in CONTRIBUIDORES])
        sobre.present(self.get_active_window())


def principal():
    if "--autoteste" in sys.argv:
        falhas = []
        anterior = sys.excepthook
        sys.excepthook = lambda *a: (falhas.append(a), anterior(*a))
        app = Aplicativo(autoteste=True)
        codigo = app.run([sys.argv[0]])
        return 1 if codigo or falhas or app.falhou or not app.terminou else 0
    pediu_limpeza = "--limpeza" in sys.argv
    app = Aplicativo(inicial="limpeza" if pediu_limpeza else "")
    if pediu_limpeza:
        app.register(None)
        if app.get_is_remote():
            app.activate()
            app.activate_action("limpeza", None)
            app.get_dbus_connection().flush_sync(None)
            return 0
    codigo = app.run([a for a in sys.argv if a != "--limpeza"])
    if app.reabrir:
        comando, ambiente = novaversao.reabertura()
        subprocess.Popen(comando, env=ambiente, cwd="/", stdin=subprocess.DEVNULL, start_new_session=True)
    return codigo
