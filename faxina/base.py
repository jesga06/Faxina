# SPDX-License-Identifier: MIT
"""Peças de interface usadas por várias telas."""

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gsk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402, F401

# Cores do mockup, para os temas claro e escuro.
ESCURO = {"janela": "#222226", "lateral": "#2e2e32", "cartao": "#333337", "botao": "#3f3f44", "dialogo": "#36363a",
          "texto": "#ffffff", "apoio": "#b9b9c0", "destaque": "#78aeed", "ativo": "#45454a", "linha": "#3f3f44", "trilho": "#82828a", "bom": "#33d17a", "atencao": "#ffb04d", "remover": "#ff8a80"}
CLARO = {"janela": "#fafafb", "lateral": "#ebebed", "cartao": "#ffffff", "botao": "#e4e4e7", "dialogo": "#fafafb",
         "texto": "#2b2b30", "apoio": "#5e5c64", "destaque": "#1a5fb4", "ativo": "#d9d9dd", "linha": "#ebebed", "trilho": "#82828b", "bom": "#17703c", "atencao": "#944600", "remover": "#c01c28"}


# Cor do ícone de cada seção no menu: (tema escuro, tema claro).
SECOES = {
    "visao": ("#78aeed", "#1c71d8"), "limpeza": ("#f8c555", "#946200"), "espaco": ("#c9a0e8", "#8a3fb8"),
    "atualizacoes": ("#57d98f", "#1f7a45"), "privacidade": ("#4fd1c5", "#0f766e"), "apps": ("#f08cc0", "#b8327a"),
    "inicio": ("#ff9f43", "#b35000"), "processos": ("#ff8a80", "#c0302b"), "servicos": ("#a9bdd1", "#4a6078"),
    "repositorios": ("#dcae80", "#85562a"), "computador": ("#8fc7ff", "#1a62a8"), "historico": ("#b5d66b", "#527500"), "triturador": ("#ff7a70", "#b3261e"),
}


def css(escuro):
    c = ESCURO if escuro else CLARO
    cores = "\n".join(f".faxina .cor-{k} {{ color: {v[0 if escuro else 1]}; }}" for k, v in SECOES.items())
    return cores + f"""
@define-color accent_bg_color #1c71d8;
@define-color accent_fg_color #ffffff;
@define-color accent_color {c['destaque']};
@define-color window_bg_color {c['janela']};
@define-color window_fg_color {c['texto']};
@define-color view_bg_color {c['janela']};
@define-color view_fg_color {c['texto']};
@define-color headerbar_bg_color {c['janela']};
@define-color headerbar_fg_color {c['texto']};
@define-color sidebar_bg_color {c['lateral']};
@define-color sidebar_fg_color {c['texto']};
@define-color card_bg_color {c['cartao']};
@define-color card_fg_color {c['texto']};
@define-color dialog_bg_color {c['dialogo']};
@define-color dialog_fg_color {c['texto']};
.faxina .marca {{ font-weight: 700; margin-left: 8px; }}
.faxina .menu-lateral {{ background: transparent; padding: 0 10px; }}
.faxina .menu-lateral row {{ min-height: 44px; border-radius: 9px; margin: 2px 0; padding: 0 12px; }}
.faxina .menu-lateral row:selected {{ background: {c['ativo']}; color: {c['texto']}; font-weight: 600; }}
.faxina .cartao {{ background: {c['cartao']}; border-radius: 14px; padding: 16px; }}
.faxina .boxed-list {{ border-radius: 14px; background: {c['cartao']}; }}
.faxina .boxed-list > row {{ background: {c['cartao']}; color: {c['texto']}; opacity: 1; border-color: {c['linha']}; }}
.faxina .boxed-list > row.activatable:hover {{ background: {c['botao']}; }}
.faxina .boxed-list > row image {{ opacity: 1; }}
.faxina .boxed-list > row .title {{ color: {c['texto']}; opacity: 1; }}
.faxina .boxed-list > row .subtitle {{ color: {c['apoio']}; opacity: 1; }}
.faxina switch {{ background: {c['trilho']}; }}
.faxina switch:checked {{ background: #1c71d8; }}
.faxina switch > slider, .faxina switch:checked > slider {{ background: #ffffff; }}
.faxina checkbutton > check {{ background: {c['janela']}; border: 1px solid {c['trilho']}; box-shadow: none; }}
.faxina checkbutton > check:checked, .faxina checkbutton > check:indeterminate {{ background: #1c71d8; border-color: #1c71d8; color: #ffffff; }}
.faxina .apoio {{ color: {c['apoio']}; }}
.faxina .menor {{ font-size: 0.87em; }}
.faxina .secao {{ font-weight: 700; }}
.faxina .chamada {{ font-size: 1.27em; font-weight: 700; }}
.faxina .bom {{ color: {c['bom']}; }}
.faxina .atencao {{ color: {c['atencao']}; }}
.faxina .info {{ color: {c['destaque']}; }}
.faxina .grande {{ font-size: 44px; font-weight: 800; }}
.faxina .acao {{ border-radius: 9px; min-height: 40px; padding: 0 16px; font-weight: 600; background: {c['botao']}; }}
.faxina .redonda {{ border-radius: 999px; }}
.faxina .menu-lateral row.cabeca {{ color: {c['apoio']}; font-weight: 600; margin-top: 10px; }}
.faxina .vassoura {{ color: {c['destaque']}; }}
.faxina .total {{ font-size: 50px; font-weight: 800; }}
.faxina .uso-disco trough, .faxina .uso-disco progress {{ min-height: 9px; border-radius: 5px; }}
.faxina .uso-disco trough {{ background: alpha({c['texto']}, 0.12); }}
.faxina .uso-disco progress {{ background: {c['destaque']}; }}
.faxina .numero {{ font-feature-settings: "tnum"; }}
.faxina .forte {{ font-weight: 700; }}
.faxina .principal {{ background: #1c71d8; color: #ffffff; font-weight: 600; border-radius: 9px; padding: 10px 18px; }}
.faxina .principal.redondo {{ border-radius: 999px; font-weight: 700; padding: 13px 36px; }}
.faxina entry {{ background: {c['botao']}; color: {c['texto']}; caret-color: {c['texto']}; border-color: transparent; box-shadow: none; outline: 2px solid transparent; outline-offset: -2px; }}
.faxina entry:focus-within {{ outline-color: #1c71d8; }}
.faxina entry > text {{ color: {c['texto']}; }}
.faxina entry > text > placeholder, .faxina entry > image {{ color: {c['apoio']}; opacity: 1; }}
.faxina .busca {{ min-height: 44px; border-radius: 10px; }}
.faxina headerbar, .faxina headerbar button {{ color: {c['texto']}; }}
.faxina button.flat, .faxina .acao, .faxina .adicionar, .faxina .filtro {{ color: {c['texto']}; }}
.faxina button.flat.destructive {{ color: {c['remover']}; }}
.faxina button.flat.suggested {{ color: {c['destaque']}; }}
.faxina popover > contents, .faxina popover > arrow {{ background: {c['dialogo']}; color: {c['texto']}; }}
.faxina popover modelbutton {{ color: {c['texto']}; }}
.faxina popover modelbutton:hover {{ background: {c['botao']}; }}
.faxina floating-sheet > sheet, .faxina bottom-sheet > sheet {{ background: {c['dialogo']}; color: {c['texto']}; }}
.faxina row.expander list.nested {{ background: {c['cartao']}; }}
.faxina row.expander list.nested > row {{ background: {c['cartao']}; color: {c['texto']}; border-color: {c['linha']}; }}
.faxina row.expander image.expander-row-arrow {{ color: {c['apoio']}; opacity: 1; }}
.faxina .filtro {{ border-radius: 999px; min-height: 36px; padding: 0 16px; font-weight: 600; background: {c['botao']}; }}
.faxina .filtro:checked {{ background: #1c71d8; color: #ffffff; }}
.faxina .perigo {{ border-radius: 10px; min-height: 44px; padding: 0 18px; font-weight: 600; background: #c01c28; color: #ffffff; }}
.faxina .zona {{ background: {c['cartao']}; border: 2px dashed {c['trilho']}; border-radius: 16px; padding: 16px 24px 28px; }}
.faxina .zona:drop(active) {{ border-color: {c['destaque']}; background: {c['botao']}; box-shadow: none; }}
.faxina .tamanho-grande {{ font-size: 1.9em; font-weight: 800; }}
.faxina .remover {{ color: {c['remover']}; }}
.faxina .bloco {{ padding: 0; margin: 0; border: none; min-width: 0; min-height: 0; border-radius: 10px; box-shadow: none; background-image: none; outline: 3px solid transparent; outline-offset: -3px; }}
.faxina .bloco:hover {{ filter: brightness(1.06); }}
.faxina .bloco:focus-visible, .faxina .bloco.escolhido {{ outline-color: {c['texto']}; }}
.faxina .amostra {{ border-radius: 4px; color: #1c1c1f; }}
.faxina .amostra image {{ color: #1c1c1f; }}
.faxina .aviso-pode {{ background-color: #7fd6a4; }}
.faxina .aviso-confira {{ background-color: #ead9a4; }}
.faxina .aviso-nao {{ background-color: #e8a39d; }}
.faxina .parte-film-strip {{ background-color: #62a0ea; }}
.faxina .parte-image {{ background-color: #f08cc0; }}
.faxina .parte-music-notes {{ background-color: #33d17a; }}
.faxina .parte-download-simple {{ background-color: #ff9f43; }}
.faxina .parte-folder {{ background-color: #a6a6ae; }}
.faxina .parte-hard-drive {{ background-color: #c9a0e8; }}
.faxina .informacao > button {{ border-radius: 999px; min-width: 32px; min-height: 32px; padding: 0; background: {c['botao']}; color: {c['texto']}; }}
.faxina .titulo-medio {{ font-size: 1.75em; font-weight: 800; }}
.faxina .cartao-folgado {{ padding: 32px 28px; }}
.faxina .adicionar {{ border-radius: 10px; min-height: 44px; padding: 0 18px; font-weight: 600; background: {c['botao']}; }}
.faxina .tabela-apps {{ background: transparent; }}
.faxina .tabela-apps > row {{ padding: 0; background: {c['cartao']}; color: {c['texto']}; opacity: 1; border-top: 1px solid {c['linha']}; }}
.faxina .tabela-apps > row image {{ opacity: 1; }}
.faxina .tabela-apps > row .title {{ color: {c['texto']}; opacity: 1; }}
.faxina .tabela-apps > row .subtitle {{ color: {c['apoio']}; opacity: 1; }}
.faxina .cabeca-tabela {{ background: {c['cartao']}; padding: 6px 12px 6px 16px; }}
.faxina .linha-app {{ padding: 2px 12px 2px 16px; }}
.faxina .linha-app .subtitle {{ font-size: 0.82em; }}
.faxina .etiqueta {{ background: alpha({c['bom']}, .16); color: {c['bom']}; border-radius: 999px; padding: 0 8px; font-size: 0.78em; font-weight: 700; }}
.faxina button.flat.coluna-cabeca {{ min-height: 28px; padding: 2px 8px; margin: 0 -8px; border-radius: 6px; font-size: 0.87em; font-weight: 700; color: {c['apoio']}; background: transparent; }}
.faxina button.flat.coluna-cabeca:hover {{ background: {c['botao']}; color: {c['texto']}; }}
.faxina button.flat.coluna-cabeca.ativa {{ color: {c['destaque']}; }}
"""


def esc(texto):
    return GLib.markup_escape_text(texto)


def texto(conteudo="", *classes, **props):
    return Gtk.Label(label=conteudo, css_classes=list(classes), **props)


def coluna(espaco=0, **props):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=espaco, **props)


def lista(**props):
    return Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"], valign=Gtk.Align.START, **props)


def pagina(conteudo, largura):
    """Conteúdo rolável e centralizado, com as margens do mockup."""
    conteudo.set_margin_top(12)
    conteudo.set_margin_bottom(32)
    conteudo.set_margin_start(24)
    conteudo.set_margin_end(24)
    return Gtk.ScrolledWindow(child=Adw.Clamp(child=conteudo, maximum_size=largura, tightening_threshold=largura),
                              hscrollbar_policy=Gtk.PolicyType.NEVER)


def linhas(caixa):
    i = 0
    while (linha := caixa.get_row_at_index(i)) is not None:
        yield linha
        i += 1


def em_segundo_plano(tarefa, pronto):
    """Roda `tarefa` fora da interface e entrega (resultado, erro) de volta a ela."""
    def fio():
        try:
            resultado, erro = tarefa(), None
        except Exception as e:  # noqa: BLE001
            resultado, erro = None, e

        def entregar():
            pronto(resultado, erro)
            return GLib.SOURCE_REMOVE
        GLib.idle_add(entregar)
    threading.Thread(target=fio, daemon=True).start()


class Barra(Gtk.Widget):
    """Barra arredondada dividida em partes: [(cor, fração)]. Sem cor, usa o tom de fundo."""

    __gtype_name__ = "FaxinaBarra"

    def __init__(self, altura, vao, partes=(), largura=0):
        super().__init__(hexpand=not largura, valign=Gtk.Align.CENTER)
        self.altura, self.vao, self.largura = altura, vao, largura
        self.definir(partes)

    def definir(self, partes):
        self.partes = []
        for cor, fracao in partes:
            tinta = None
            if cor:
                tinta = Gdk.RGBA()
                tinta.parse(cor)
            self.partes.append((tinta, max(0.0, fracao)))
        self.queue_draw()

    def do_measure(self, orientacao, _outro):
        n = (self.largura or 60) if orientacao == Gtk.Orientation.HORIZONTAL else self.altura
        return n, n, -1, -1

    def do_snapshot(self, tela):
        largura, soma = self.get_width(), sum(f for _, f in self.partes)
        if not soma or largura <= 0:
            return
        fundo = Gdk.RGBA()
        fundo.parse((ESCURO if Adw.StyleManager.get_default().get_dark() else CLARO)["botao"])
        borda = Gsk.RoundedRect()
        borda.init_from_rect(Graphene.Rect().init(0, 0, largura, self.altura), min(self.altura / 2, 8))
        tela.push_rounded_clip(borda)
        visiveis = [(c, f) for c, f in self.partes if f > 0]
        util, x = max(1, largura - self.vao * (len(visiveis) - 1)), 0.0
        for cor, fracao in visiveis:
            w = util * fracao / soma
            tela.append_color(cor or fundo, Graphene.Rect().init(x, 0, w, self.altura))
            x += w + self.vao
        tela.pop()
