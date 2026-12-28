# SPDX-License-Identifier: MIT
"""Tira uma foto de cada tela, nos dois temas, para divulgação. Não altera nada no computador."""

import os
import re
import sys
import traceback
import unicodedata

from . import demonstracao, fontes, limpeza, novaversao, telas_sistema
from .base import Gdk, GLib, Graphene, Gsk, Gtk
from .janela import ID, MENU, RAIZ, Aplicativo, avancado
from .tela_lentidao import Lentidao
from .telas import aplicar_tema

FUNDO = {"escuro": "#4a6fa5", "claro": "#bcd0ea"}
ESCALA, MARGEM = 2, 56
CANTO = 15  # a curva da janela na libadwaita


def nome_de_arquivo(n, titulo):
    limpo = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()
    return f"{n:02d}-" + re.sub(r"[^a-z0-9]+", "-", limpo).strip("-") + ".png"


def fotografar(janela, caminho, cor):
    """Janela com sombra sobre um fundo liso, no dobro do tamanho. Devolve False se ainda não foi desenhada."""
    largura, altura = janela.get_width(), janela.get_height()
    dentro = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(janela).snapshot(dentro, largura, altura)
    no = dentro.to_node()
    if no is None:
        return False
    fundo, sombra = Gdk.RGBA(), Gdk.RGBA()
    fundo.parse(cor)
    sombra.parse("rgba(0, 0, 0, 0.45)")
    total_l, total_a = largura + 2 * MARGEM, altura + 2 * MARGEM
    tela = Gtk.Snapshot()
    tela.scale(ESCALA, ESCALA)
    tela.append_color(fundo, Graphene.Rect().init(0, 0, total_l, total_a))
    contorno = Gsk.RoundedRect()
    # Mais curvo que a janela, para a sombra continuar por baixo dela e não sobrar uma fresta no canto.
    contorno.init_from_rect(Graphene.Rect().init(MARGEM, MARGEM, largura, altura), CANTO + 9)
    tela.append_outset_shadow(contorno, sombra, 0, 10, 0, 32)
    tela.translate(Graphene.Point().init(MARGEM, MARGEM))
    # A janela traz a própria sombra, que apareceria como uma pontinha fora da curva.
    recorte = Gsk.RoundedRect()
    recorte.init_from_rect(Graphene.Rect().init(0, 0, largura, altura), CANTO)
    tela.push_rounded_clip(recorte)
    tela.append_node(no)
    tela.pop()
    area = Graphene.Rect().init(0, 0, total_l * ESCALA, total_a * ESCALA)
    return janela.get_native().get_renderer().render_texture(tela.to_node(), area).save_to_png(caminho)


class Fotografo:
    def __init__(self, app, reais):
        self.app, self.reais, self.feitas, self.tentativas, self.terminou = app, reais, 0, 0, False
        self.passos = self.roteiro()
        self.atual = None

    def comecar(self, *_):
        self.janela = self.app.get_active_window()
        self.janela.set_can_target(False)
        GLib.timeout_add(1000, self.passo)

    def roteiro(self):
        """Cada passo prepara a tela e diz (tema, chave, arquivo)."""
        secoes = [(c, n) for c, _, n in MENU + avancado()]
        for tema in ("escuro", "claro"):
            aplicar_tema(tema)
            for n, (chave, titulo) in enumerate(secoes, 1):
                if chave == "visao":
                    self.janela.mostrar_avancado(False)
                self.janela.abrir(chave)
                yield tema, chave, nome_de_arquivo(n, titulo)
            if self.reais:
                continue  # a revisão mostraria nomes de arquivos da pessoa
            self.janela.mostrar_avancado(False)
            self.janela.abrir("limpeza")
            t = self.janela.telas
            t["limpeza"].revisar([(c, limpeza.itens(c.id)) for c in limpeza.categorias() if c.marcada], None, limpeza.cache_que_fica())
            yield tema, "dialogo", nome_de_arquivo(len(secoes) + 1, "Revisão antes de apagar")
            self.fechar_dialogo()
            t["limpeza"].abrir_orfas()
            yield tema, "limpeza", nome_de_arquivo(len(secoes) + 21, "Sobras de programas removidos")
            for _, caixa in t["limpeza"].orfas.caixas[:2]:
                caixa.set_active(True)
            t["limpeza"].orfas.pedir()
            yield tema, "dialogo", nome_de_arquivo(len(secoes) + 22, "Mandar as sobras para a lixeira")
            self.fechar_dialogo()
            t["limpeza"].ao_inicio()
            self.janela.abrir("apps")
            vlc = next(a for a in demonstracao.APPS if a.id == "vlc")
            t["apps"].confirmar(vlc, fontes.Previa(), demonstracao.SOBRAS, None)
            yield tema, "dialogo", nome_de_arquivo(len(secoes) + 2, "Remover com backup")
            self.fechar_dialogo()
            t["apps"].abrir_instalar()
            yield tema, "apps", nome_de_arquivo(len(secoes) + 19, "Instalar um arquivo")
            t["apps"].instalar.conferir(*demonstracao.para_instalar())
            yield tema, "apps", nome_de_arquivo(len(secoes) + 20, "Conferir antes de instalar")
            t["apps"].ao_inicio()
            self.janela.abrir("visao")
            Lentidao(self.janela).mostrar(demonstracao.lentidao_exemplo(), None)
            yield tema, "dialogo", nome_de_arquivo(len(secoes) + 3, "Por que está lento")
            self.fechar_dialogo()
            self.janela.abrir("espaco")
            self.filtrar_espaco("Repetidos")
            repetidos = t["espaco"].repetidos
            repetidos.mostrar(demonstracao.grupos_repetidos(), None)
            repetidos.lista.get_row_at_index(0).set_expanded(True)
            repetidos.marcar_copias()
            yield tema, "espaco", nome_de_arquivo(len(secoes) + 4, "Arquivos repetidos")
            self.filtrar_espaco("Mapa")
            t["espaco"].entrar("Vídeos", 48 * demonstracao.GB)
            GLib.timeout_add(400, lambda: t["espaco"].escolher(2))
            yield tema, "espaco", nome_de_arquivo(len(secoes) + 17, "Dentro de Vídeos")
            t["espaco"].abrir_sair()
            t["espaco"].sair_caixas[1][1].set_active(True)
            yield tema, "espaco", nome_de_arquivo(len(secoes) + 18, "O que pode sair")
            t["espaco"].ao_inicio()
            self.janela.abrir("atualizacoes")
            a = t["atualizacoes"]
            minha, a.versao.versao = a.versao.versao, "9.0.0"
            novaversao.forma = lambda: novaversao.DEB
            a.versao.mostrar()
            yield tema, "atualizacoes", nome_de_arquivo(len(secoes) + 16, "Versão nova do Faxina")
            a.versao.versao = minha
            a.versao.mostrar()
            for peca, sim in ((a.botao, False), (a.de_novo, False), (a.andando, True)):
                peca.set_visible(sim)
            a.frase.set_label("Não desligue o computador. Pode levar vários minutos.")
            a.mostrar_andamento(0.64, "Instalando Firefox")
            yield tema, "atualizacoes", nome_de_arquivo(len(secoes) + 5, "Atualizando")
            self.janela.abrir("limpeza")
            limpar = t["limpeza"]
            limpar.varrer([(c, []) for c in limpeza.categorias() if c.marcada])
            limpar.vassoura.congelar(1.7)
            yield tema, "limpeza", nome_de_arquivo(len(secoes) + 8, "Fazendo a faxina")
            limpar.vassoura.parar()
            limpar.pilha.set_visible_child_name("lista")
            self.janela.abrir("triturador")
            tri = t["triturador"]
            tri.trabalhando(True)
            tri.mostrar_andamento(0.58)
            tri.maquina.congelar(0.62)
            yield tema, "triturador", nome_de_arquivo(len(secoes) + 7, "Triturando")
            tri.maquina.parar()
            tri.trabalhando(False)
            self.janela.abrir("privacidade")
            t["privacidade"].abrir_sites()
            yield tema, "dialogo", nome_de_arquivo(len(secoes) + 6, "Sites que continuam conectados")
            self.fechar_dialogo()
            t["privacidade"].abrir_aba("dados")
            yield tema, "privacidade", nome_de_arquivo(len(secoes) + 11, "Antes de postar inicio")
            demonstracao.dados_escondidos(t["privacidade"])
            yield tema, "privacidade", nome_de_arquivo(len(secoes) + 9, "Antes de postar")
            t["privacidade"].abrir_aba("uso")
            t["privacidade"].uso.abertos.add("firefox")
            t["privacidade"].uso.atual = None
            t["privacidade"].uso.carregar()
            yield tema, "privacidade", nome_de_arquivo(len(secoes) + 10, "Câmera e microfone")
            t["privacidade"].dados.recomecar()
            t["privacidade"].abrir_aba("navegadores")
            a.andando.set_visible(False)
            a.de_novo.set_visible(True)
            a.mostrar()

    def filtrar_espaco(self, nome):
        """Aperta o filtro como a pessoa faria, para ele aparecer marcado na foto."""
        fila = self.janela.telas["espaco"].filtros.get_child()
        fila = fila.get_child() if isinstance(fila, Gtk.Viewport) else fila
        botao = fila.get_first_child()
        while botao:
            if botao.get_label() == nome:
                botao.set_active(True)
            botao = botao.get_next_sibling()

    def fechar_dialogo(self):
        if dialogo := self.janela.get_visible_dialog():
            dialogo.force_close()

    def pronta(self, chave):
        t = self.janela.telas
        if any(getattr(x, "lendo", False) or getattr(x, "carregando", False) for x in (t.get(chave), t["limpeza"].orfas, t["atualizacoes"], t["apps"]) if x):
            return False
        return bool(t["limpeza"].tamanhos)

    def passo(self):
        try:
            if not self.janela.get_mapped():
                raise RuntimeError("A janela foi fechada antes de terminar.")
            if self.atual is None:
                self.atual = next(self.passos)
                return GLib.SOURCE_CONTINUE
            tema, chave, arquivo = self.atual
            pasta = os.path.join(os.environ.get("FAXINA_FOTOS") or os.path.join(RAIZ, "fotos"), tema)
            os.makedirs(pasta, exist_ok=True)
            if not self.pronta(chave) or not fotografar(self.janela, os.path.join(pasta, arquivo), FUNDO[tema]):
                self.tentativas += 1
                if self.tentativas > 90:
                    raise RuntimeError(f"A tela de {arquivo} não ficou pronta a tempo.")
                return GLib.SOURCE_CONTINUE
            self.tentativas, self.atual = 0, None
            self.feitas += 1
            print(f"{tema}/{arquivo}")
            self.atual = next(self.passos, None)
            if self.atual:
                return GLib.SOURCE_CONTINUE
            self.terminou = True
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        self.app.quit()
        return GLib.SOURCE_REMOVE


def principal():
    reais = "--reais" in sys.argv
    if not reais:
        demonstracao.ativar(telas_sistema)
    app = Aplicativo()
    app.set_application_id(ID + "Fotos")  # não se mistura com um Faxina já aberto
    fotografo = Fotografo(app, reais)
    app.connect_after("activate", fotografo.comecar)
    codigo = app.run([sys.argv[0]])
    print(f"{fotografo.feitas} fotos")
    return 0 if fotografo.terminou and not codigo else 1


if __name__ == "__main__":
    sys.exit(principal())
