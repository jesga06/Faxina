# SPDX-License-Identifier: MIT
"""Sobras de programas removidos, dentro de Limpeza. Tudo vem desmarcado, e o que sai vai para a lixeira."""

from . import fontes, historico, orfas
from .base import Adw, Gio, Gtk, coluna, em_segundo_plano, esc, lista, pagina, texto
from .limpeza import curto

GRUPOS = ((fontes.FLATPAK, "Flatpak"), (fontes.SNAP, "Snap"), (orfas.SISTEMA, "Outros programas"))


def tamanho(n):
    return fontes.tamanho_legivel(n) or "0 MB"


class Orfas(Adw.Bin):
    __gtype_name__ = "FaxinaOrfas"

    def __init__(self, janela, ao_sair):
        super().__init__()
        self.janela, self.ao_sair = janela, ao_sair
        self.lendo, self.pedido, self.caixas = False, 0, []

    def carregar(self):
        self.pedido += 1
        pedido, self.lendo = self.pedido, True
        espera = coluna(14, valign=Gtk.Align.CENTER, vexpand=True)
        espera.append(Gtk.Spinner(spinning=True, width_request=32, height_request=32))
        espera.append(texto("Comparando as pastas com o que está instalado…", "apoio", wrap=True, justify=Gtk.Justification.CENTER))
        self.set_child(espera)

        def pronto(achadas, erro):
            if pedido == self.pedido:
                self.mostrar(achadas, erro)
        em_segundo_plano(orfas.procurar, pronto)

    def mostrar(self, achadas, erro=None):
        self.lendo, self.caixas = False, []
        self.janela.telas["limpeza"].contar_orfas(achadas or [], erro)
        tudo = coluna(20)
        if erro or not achadas:
            tudo.set_margin_top(24)
            cartao = coluna(12, css_classes=["cartao", "cartao-folgado"])
            cartao.append(Gtk.Image(icon_name="ph-warning-fill-symbolic" if erro else "ph-check-circle-fill-symbolic", pixel_size=56,
                                    css_classes=["atencao" if erro else "bom"]))
            cartao.append(texto("Não deu para procurar" if erro else "Nenhuma sobra por aqui", "titulo-medio", wrap=True, justify=Gtk.Justification.CENTER))
            cartao.append(texto(str(erro) if erro else "Nenhum programa removido deixou pasta para trás, até onde o Faxina consegue ter certeza.",
                                "apoio", wrap=True, justify=Gtk.Justification.CENTER))
            tudo.append(cartao)
            self.set_child(pagina(tudo, 716))
            return

        topo = coluna(6, margin_top=4)
        topo.append(texto(tamanho(sum(o.tamanho for o in achadas)), "total", "numero"))
        topo.append(texto("O programa saiu, mas a pasta dele ficou, com as configurações e os dados. Se você não vai instalar de novo, pode tirar.",
                          "apoio", wrap=True, justify=Gtk.Justification.CENTER))
        tudo.append(topo)
        for tipo, nome in GRUPOS:
            if do_grupo := [o for o in achadas if o.tipo == tipo]:
                secao, corpo = coluna(10), lista()
                secao.append(texto(nome, "secao", xalign=0))
                for o in do_grupo:
                    corpo.append(self.criar(o))
                secao.append(corpo)
                tudo.append(secao)
        tudo.append(texto("Só aparece aqui o que o Faxina tem certeza de que sobrou. Na dúvida, ele deixa a pasta quieta.", "apoio", "menor",
                          wrap=True, justify=Gtk.Justification.CENTER))

        fora = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        rolagem = pagina(tudo, 716)
        rolagem.set_vexpand(True)
        fora.append(rolagem)
        pe = coluna(0, margin_top=12, margin_bottom=16, margin_start=24, margin_end=24)
        self.botao = Gtk.Button(css_classes=["perigo"], halign=Gtk.Align.CENTER)
        self.botao.connect("clicked", lambda *_: self.pedir())
        pe.append(self.botao)
        fora.append(pe)
        self.somar()
        self.set_child(fora)

    def criar(self, o):
        partes = []
        if o.tipos:
            partes.append(", ".join(o.tipos))
        if o.removido:
            partes.append(f"Removido em {fontes.data_legivel(o.removido)}")
        elif o.mexido:
            partes.append(f"Mexido pela última vez em {fontes.data_legivel(o.mexido)}")
        frases = [o.alerta] if o.alerta else []
        linha = Adw.ActionRow(title=esc(o.nome), subtitle=esc("\n".join([*frases, " · ".join(partes), *map(curto, o.pastas)])))
        linha.add_prefix(Gtk.Image(icon_name="ph-warning-fill-symbolic" if o.alerta else "ph-folder-symbolic", pixel_size=24,
                                   css_classes=["atencao" if o.alerta else "apoio"], tooltip_text=o.alerta or None))
        ver = Gtk.Button(icon_name="ph-folder-open-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"], tooltip_text="Abrir a pasta e olhar antes")
        ver.connect("clicked", lambda *_: Gtk.FileLauncher(file=Gio.File.new_for_path(o.pastas[0])).launch(self.janela, None, None))
        caixa = Gtk.CheckButton(valign=Gtk.Align.CENTER, tooltip_text="Mandar para a lixeira")
        caixa.connect("toggled", lambda *_: self.somar())
        linha.add_suffix(texto(tamanho(o.tamanho), "apoio", "numero"))
        linha.add_suffix(ver)
        linha.add_suffix(caixa)
        linha.set_activatable_widget(caixa)
        self.caixas.append((o, caixa))
        return linha

    def escolhidas(self):
        return [o for o, caixa in self.caixas if caixa.get_active()]

    def somar(self):
        soma = sum(o.tamanho for o in self.escolhidas())
        self.botao.set_sensitive(bool(self.escolhidas()))
        self.botao.set_label(f"Mandar {tamanho(soma)} para a lixeira" if self.escolhidas() else "Marque o que quer tirar")

    def pedir(self):
        escolhidas = self.escolhidas()
        if not escolhidas or self.janela.ocupado:
            return
        extra, trava = coluna(12), None
        corpo = lista()
        for o in escolhidas[:8]:
            corpo.append(Adw.ActionRow(title=esc(o.nome), subtitle=esc("\n".join(map(curto, o.pastas)))))
        if len(escolhidas) > 8:
            corpo.append(Adw.ActionRow(title=f"E mais {len(escolhidas) - 8}"))
        extra.append(corpo)
        if valiosas := [o for o in escolhidas if o.alerta]:
            quadro = coluna(8, css_classes=["cartao"])
            topo = Gtk.Box(spacing=8)
            topo.append(Gtk.Image(icon_name="ph-warning-fill-symbolic", pixel_size=20, css_classes=["atencao"]))
            topo.append(texto("Olhe com calma", "secao", xalign=0, wrap=True))
            quadro.append(topo)
            for o in valiosas[:5]:
                quadro.append(texto(f"{o.nome}: {o.alerta[0].lower()}{o.alerta[1:]}.", xalign=0, wrap=True))
            if len(valiosas) > 5:
                quadro.append(texto(f"E mais {len(valiosas) - 5} parecidos.", "apoio", xalign=0, wrap=True))
            extra.append(quadro)
            trava = Gtk.CheckButton(label="Entendi, não preciso mais disso")
            extra.append(trava)
        self.janela.perguntar("Mandar para a lixeira?" if len(escolhidas) > 1 else f"Tirar o que sobrou de {escolhidas[0].nome}?",
                              "Dá para trazer de volta enquanto estiver na lixeira. O espaço só é liberado quando você esvaziar.",
                              "Mandar para a lixeira", lambda: self.tirar(escolhidas), extra, trava=trava)

    def tirar(self, escolhidas):
        self.janela.trabalhar(True)

        def pronto(resultado, erro):
            self.janela.trabalhar(False)
            if erro:
                self.janela.mostrar_erro("Não deu para terminar", str(erro))
                self.carregar()
                return
            sairam, voltas, ficaram = resultado
            if sairam:
                foram = [o for o in escolhidas if set(o.pastas) & set(sairam)]
                quem = f"Sobras de {foram[0].nome}" if len(foram) == 1 else f"Sobras de {len(foram)} programas"
                self.janela.avisar(f"{quem} na lixeira", "Desfazer" if len(voltas) == len(sairam) else "", lambda: self.desfazer(voltas))
                self.janela.registrar(historico.LIXEIRA, f"Mandou para a lixeira {quem[0].lower()}{quem[1:]}",
                                      tamanho(sum(o.tamanho for o in foram)), [curto(c) for c in sairam])
            if ficaram:
                self.janela.mostrar_erro("Algumas pastas ficaram", "\n".join(ficaram[:10]))
            self.janela.telas["limpeza"].carregar()  # a lixeira cresceu
            self.carregar()
        em_segundo_plano(lambda: orfas.tirar(escolhidas), pronto)

    def desfazer(self, voltas):
        self.janela.telas["espaco"].desfazer(voltas, "pasta", self.ao_voltar)

    def ao_voltar(self):
        self.janela.telas["limpeza"].carregar()
        if self.get_mapped():
            self.carregar()
