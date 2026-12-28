# SPDX-License-Identifier: MIT
"""Limpeza, Aplicativos, Inicialização e Preferências."""

import os
import time

from . import arch, backups, config, fontes, historico, inicio, lembrete, limpeza, novaversao, orfas, sobras, vassoura, vistos
from .animacao import Animacao
from .base import Adw, Gio, GLib, Gtk, Pango, coluna, em_segundo_plano, esc, linhas, lista, pagina, texto
from .tela_instalar import Instalar
from .tela_orfas import Orfas

ROTULOS = {fontes.DEB: "Sistema (.deb)", fontes.RPM: "Sistema (.rpm)", fontes.PACMAN: "Sistema (pacman)", fontes.FLATPAK: "Flatpak", fontes.SNAP: "Snap",
           fontes.APPIMAGE: "AppImage", fontes.LOCAL: "Instalado à mão"}
FILTROS = [("Todos", None), ("Sistema", fontes.SISTEMA), ("Flatpak", fontes.FLATPAK),
           ("Snap", fontes.SNAP), ("AppImage", fontes.APPIMAGE), ("Locais", fontes.LOCAL)]
ORDENS = [("Aplicativo", "nome"), ("Atualizado", "data"), ("Tamanho", "tamanho")]


def tamanho(n):
    return fontes.tamanho_legivel(n) or "0 MB"


def pilulas(opcoes, ao_trocar, atual=None):
    """Fileira de filtros em que só um fica marcado."""
    caixa, primeiro = Gtk.Box(spacing=8), None
    atual = opcoes[0][1] if atual is None else atual
    for nome, valor in opcoes:
        b = Gtk.ToggleButton(label=nome, css_classes=["filtro"])
        if primeiro:
            b.set_group(primeiro)
        b.set_active(valor == atual)
        b.connect("toggled", lambda botao, v: ao_trocar(v) if botao.get_active() else None, valor)
        primeiro = primeiro or b
        caixa.append(b)
    return Gtk.ScrolledWindow(child=caixa, vscrollbar_policy=Gtk.PolicyType.NEVER, hscrollbar_policy=Gtk.PolicyType.EXTERNAL)


def icone_app(widget, icone, lado):
    imagem = Gtk.Image(pixel_size=lado, margin_top=6, margin_bottom=6)
    if icone.startswith("/") and os.path.isfile(icone):
        imagem.set_from_file(icone)
    elif icone and Gtk.IconTheme.get_for_display(widget.get_display()).has_icon(icone):
        imagem.set_from_icon_name(icone)
    else:
        imagem.set_from_icon_name("ph-package-symbolic")
    return imagem


MOSTRAR = 200  # itens por grupo na revisão


def janela_de_revisao(janela, resumo, grupos, aviso, rotulo, fazer, abrir=True, selecionavel=False, ao_confirmar=None, tamanhos=None, atomicos=(), rotulos_grupo=None, ficam=()):
    """Mostra o que vai ser apagado antes de apagar.

    Cada grupo é (ícone, nome, descrição, valor, [(título, detalhe, valor)]). `ficam` é o que não vai ser apagado, no mesmo formato dos itens.
    Com `selecionavel=True`, permite marcar/desmarcar itens (exceto índices em `atomicos`)
    e chama `ao_confirmar({indice_grupo: set_de_indices_marcados})`.
    """
    dialogo = Adw.Dialog(title="O que vai ser apagado", content_width=560, content_height=620)
    tela = Adw.ToolbarView()
    tela.add_top_bar(Adw.HeaderBar())
    tudo = coluna(16)
    resumo_lbl = texto(resumo, "apoio", wrap=True)
    tudo.append(resumo_lbl)
    corpo = lista()
    estados = []
    etiquetas_grupo = []
    caixas_grupo = []
    caixas_itens = []
    caixas_extra = []
    atualizando = [False]
    apagar = Gtk.Button(label=rotulo, css_classes=["perigo"])

    def atualizar_totais():
        if not selecionavel:
            return
        total_bytes = 0
        total_itens = 0
        for g_idx, marcados in enumerate(estados):
            pesos = tamanhos[g_idx] if tamanhos and g_idx < len(tamanhos) else [0] * len(marcados)
            g_bytes = sum(pesos[i] if i < len(pesos) else 0 for i, ativo in enumerate(marcados) if ativo)
            g_itens = sum(1 for ativo in marcados if ativo)
            total_bytes += g_bytes
            total_itens += g_itens
            if rotulos_grupo and g_idx in rotulos_grupo:
                etiquetas_grupo[g_idx].set_label(rotulos_grupo[g_idx](g_itens))
            else:
                etiquetas_grupo[g_idx].set_label(tamanho(g_bytes))
            atualizando[0] = True
            try:
                caixas_grupo[g_idx].set_active(g_itens > 0)
                if hasattr(caixas_grupo[g_idx], "set_inconsistent"):
                    caixas_grupo[g_idx].set_inconsistent(0 < g_itens < len(marcados))
                if caixas_extra[g_idx] is not None:
                    caixas_extra[g_idx].set_active(any(marcados[MOSTRAR:]))
            finally:
                atualizando[0] = False
        if total_itens == 0:
            resumo_lbl.set_label("Nenhum item selecionado.")
            apagar.set_label("Nada selecionado")
            apagar.set_sensitive(False)
        else:
            resumo_txt = (f"Libera {tamanho(total_bytes)}. Abra cada categoria para ajustar os itens."
                          if total_bytes else "Abra cada categoria para ajustar os itens.")
            resumo_lbl.set_label(resumo_txt)
            apagar.set_label(f"Apagar {tamanho(total_bytes)}" if total_bytes else "Apagar selecionados")
            apagar.set_sensitive(True)

    for n, (icone, nome, descricao, valor, itens) in enumerate(grupos):
        e_atomico = n in atomicos
        subtitulo = f"{descricao} · Limpo em bloco" if (selecionavel and e_atomico) else descricao
        grupo = Adw.ExpanderRow(title=esc(nome), subtitle=esc(subtitulo), expanded=abrir and n == 0)
        grupo.add_prefix(Gtk.Image(icon_name=icone, pixel_size=22))
        etiqueta = texto(valor, "apoio", "numero")
        grupo.add_suffix(etiqueta)
        etiquetas_grupo.append(etiqueta)
        estados.append([True] * len(itens))
        grupo_caixas_itens = []
        if selecionavel:
            caixa_g = Gtk.CheckButton(active=True, valign=Gtk.Align.CENTER,
                                      tooltip_text="Incluir ou retirar esta categoria inteira")

            def ao_alternar_grupo(botao, g_idx=n):
                if atualizando[0]:
                    return
                ativo = botao.get_active()
                estados[g_idx] = [ativo] * len(estados[g_idx])
                atualizando[0] = True
                try:
                    for cb in caixas_itens[g_idx]:
                        cb.set_active(ativo)
                    if caixas_extra[g_idx] is not None:
                        caixas_extra[g_idx].set_active(ativo)
                finally:
                    atualizando[0] = False
                atualizar_totais()
            caixa_g.connect("toggled", ao_alternar_grupo)
            grupo.add_suffix(caixa_g)
            caixas_grupo.append(caixa_g)
        for i_idx, (titulo, detalhe, quanto) in enumerate(itens[:MOSTRAR]):
            linha = Adw.ActionRow(title=esc(titulo), subtitle=esc(detalhe), subtitle_selectable=True)
            linha.add_suffix(texto(quanto, "apoio", "numero"))
            if selecionavel and not e_atomico:
                caixa_i = Gtk.CheckButton(active=True, valign=Gtk.Align.CENTER)

                def ao_alternar_item(botao, g_idx=n, idx=i_idx):
                    if atualizando[0]:
                        return
                    estados[g_idx][idx] = botao.get_active()
                    atualizar_totais()
                caixa_i.connect("toggled", ao_alternar_item)
                linha.add_suffix(caixa_i)
                linha.set_activatable_widget(caixa_i)
                grupo_caixas_itens.append(caixa_i)
            grupo.add_row(linha)
        caixas_itens.append(grupo_caixas_itens)
        if len(itens) > MOSTRAR:
            extra_qtd = len(itens) - MOSTRAR
            if selecionavel and not e_atomico:
                linha_extra = Adw.ActionRow(
                    title=f"E mais {extra_qtd} menores",
                    subtitle="Inclui ou retira estes itens juntos",
                )
                caixa_extra = Gtk.CheckButton(
                    active=True,
                    valign=Gtk.Align.CENTER,
                    tooltip_text="Incluir ou retirar os itens excedentes desta categoria",
                )

                def ao_alternar_extra(botao, g_idx=n):
                    if atualizando[0]:
                        return
                    ativo = botao.get_active()
                    for idx in range(MOSTRAR, len(estados[g_idx])):
                        estados[g_idx][idx] = ativo
                    atualizar_totais()
                caixa_extra.connect("toggled", ao_alternar_extra)
                linha_extra.add_suffix(caixa_extra)
                linha_extra.set_activatable_widget(caixa_extra)
                grupo.add_row(linha_extra)
                caixas_extra.append(caixa_extra)
            else:
                grupo.add_row(Adw.ActionRow(title=f"E mais {extra_qtd} menores"))
                caixas_extra.append(None)
        else:
            caixas_extra.append(None)
        corpo.append(grupo)
    tudo.append(corpo)
    if ficam:
        tudo.append(texto("Não vai ser apagado", "secao", xalign=0))
        corpo = lista()
        for titulo, detalhe, quanto in ficam[:MOSTRAR]:
            linha = Adw.ActionRow(title=esc(titulo), subtitle=esc(detalhe), subtitle_selectable=True)
            linha.add_prefix(Gtk.Image(icon_name="ph-lock-simple-symbolic", pixel_size=20, css_classes=["bom"]))
            linha.add_suffix(texto(quanto, "apoio", "numero"))
            corpo.append(linha)
        tudo.append(corpo)
    tela.set_content(pagina(tudo, 512))

    pe = coluna(12, margin_top=12, margin_bottom=16, margin_start=24, margin_end=24)
    pe.append(texto(aviso, "apoio", wrap=True, justify=Gtk.Justification.CENTER))
    botoes = Gtk.Box(spacing=10, homogeneous=True)
    cancelar = Gtk.Button(label="Cancelar", css_classes=["adicionar"])
    cancelar.connect("clicked", lambda *_: dialogo.close())

    confirmado = [False]

    def confirmar(*_):
        if confirmado[0]:
            return
        confirmado[0] = True
        dialogo.close()
        if selecionavel:
            if ao_confirmar is not None:
                selecao = {g_idx: {i for i, ativo in enumerate(marcados) if ativo} for g_idx, marcados in enumerate(estados)}
                ao_confirmar(selecao)
        else:
            fazer()
    apagar.connect("clicked", confirmar)
    botoes.append(cancelar)
    botoes.append(apagar)
    pe.append(botoes)
    tela.add_bottom_bar(pe)
    dialogo.set_child(tela)
    dialogo.set_focus(cancelar)
    if selecionavel:
        atualizar_totais()
    dialogo.present(janela)
    return dialogo


class SemBackup(Exception):
    """O backup falhou e, por isso, nada foi removido."""


class Limpeza(Adw.Bin):
    __gtype_name__ = "FaxinaLimpeza"

    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        self.tamanhos = {}
        self.contagens = {}
        self.disponiveis = {}
        self.caixas, self.valores = {}, {}
        self.linhas, self.secoes = {}, {}
        self._ajustando_selecao = False
        tudo = coluna(22)

        topo = coluna(6, margin_top=10)
        self.total = texto("…", "total", "numero")
        self.resumo = texto("Calculando", "apoio")
        topo.append(self.total)
        topo.append(self.resumo)
        atalhos_sel = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER, margin_top=4)
        btn_padrao = Gtk.Button(label="Padrão", css_classes=["filtro"], tooltip_text="Marcar apenas as categorias recomendadas")
        btn_padrao.connect("clicked", lambda *_: self.aplicar_selecao(padrao=True))
        btn_nenhum = Gtk.Button(label="Nenhum", css_classes=["filtro"], tooltip_text="Desmarcar todas as categorias")
        btn_nenhum.connect("clicked", lambda *_: self.aplicar_selecao(padrao=False))
        atalhos_sel.append(btn_padrao)
        atalhos_sel.append(btn_nenhum)
        topo.append(atalhos_sel)
        tudo.append(topo)

        corpos = {}
        for nome in limpeza.GRUPOS:
            secao, corpos[nome] = coluna(10), lista()
            secao.append(texto(nome, "secao", xalign=0))
            secao.append(corpos[nome])
            tudo.append(secao)
            self.secoes[nome] = secao
        for c in limpeza.categorias():
            linha = Adw.ActionRow(title=c.nome, subtitle=c.descricao)
            linha.add_prefix(Gtk.Image(icon_name=c.icone, pixel_size=22))
            valor = texto("", "apoio", "numero")
            caixa = Gtk.CheckButton(active=c.marcada, valign=Gtk.Align.CENTER)
            caixa.connect("toggled", lambda *_: None if self._ajustando_selecao else self.somar())
            linha.add_suffix(valor)
            linha.add_suffix(caixa)
            linha.set_activatable_widget(caixa)
            corpos[c.grupo].append(linha)
            self.linhas[c.id] = linha
            self.caixas[c.id], self.valores[c.id] = caixa, valor
        self._atualizar_disponibilidade({c.id: c.id not in limpeza.DINAMICAS for c in limpeza.categorias()})

        secao, corpo = coluna(10), lista()
        secao.append(texto("Programas que você já removeu", "secao", xalign=0))
        self.linha_orfas = Adw.ActionRow(title="Sobras de programas removidos",
                                         subtitle="Pastas que ficaram para trás. Você escolhe uma por uma")
        self.linha_orfas.add_prefix(Gtk.Image(icon_name="ph-folder-symbolic", pixel_size=22))
        self.valor_orfas = texto("", "apoio", "numero")
        self.linha_orfas.add_suffix(self.valor_orfas)
        ver = Gtk.Button(label="Ver", css_classes=["acao"], valign=Gtk.Align.CENTER)
        ver.connect("clicked", lambda *_: self.abrir_orfas())
        self.linha_orfas.add_suffix(ver)
        self.linha_orfas.set_activatable_widget(ver)
        corpo.append(self.linha_orfas)
        secao.append(corpo)
        tudo.append(secao)

        pe = coluna(12, halign=Gtk.Align.CENTER)
        self.botao = Gtk.Button(label="Limpar selecionados", css_classes=["principal", "redondo"], halign=Gtk.Align.CENTER,
                                sensitive=False)
        self.botao.connect("clicked", lambda *_: self.confirmar())
        pe.append(self.botao)
        pe.append(texto("A senha só é pedida para itens do sistema.", "apoio", "menor", wrap=True))
        tudo.append(pe)

        self.pilha = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=250)
        self.pilha.set_hhomogeneous(False)  # a vassoura é larga, e apertaria a lista na janela estreita
        self.pilha.add_named(pagina(tudo, 636), "lista")
        cena = coluna(10, valign=Gtk.Align.CENTER, margin_start=24, margin_end=24, margin_bottom=48)
        self.vassoura = Animacao(vassoura, vassoura.desligar)
        self.fazendo = texto("", "grande", "numero", wrap=True, justify=Gtk.Justification.CENTER, margin_top=14)
        self.oque = texto("", "apoio", wrap=True, justify=Gtk.Justification.CENTER)
        for peca in (self.vassoura, self.fazendo, self.oque):
            cena.append(peca)
        self.pilha.add_named(cena, "faxina")
        self.orfas = Orfas(janela, self.ao_inicio)
        self.pilha.add_named(self.orfas, "orfas")
        self.set_child(self.pilha)

    def ao_inicio(self):
        if self.pilha.get_visible_child_name() == "orfas":
            self.pilha.set_visible_child_name("lista")
            self.janela.subtela(None)

    def abrir_orfas(self):
        if not self.janela.ocupado:
            self.pilha.set_visible_child_name("orfas")
            self.janela.subtela("Sobras de programas removidos", "Limpeza", self.ao_inicio)
            self.orfas.carregar()

    def contar_orfas(self, achadas, erro=None):
        if erro:
            self.janela.anotar(erro)
        self.valor_orfas.set_label("" if erro else tamanho(sum(o.tamanho for o in achadas)) if achadas else "Nada por aqui")

    def _tem_itens(self, cat_id):
        return self.tamanhos.get(cat_id, 0) > 0

    def _atualizar_disponibilidade(self, disponiveis=None):
        visiveis = {nome: 0 for nome in limpeza.GRUPOS}
        for c in limpeza.categorias():
            ativa = disponiveis[c.id] if disponiveis is not None else limpeza.disponivel(c.id)
            self.linhas[c.id].set_visible(ativa)
            if ativa:
                visiveis[c.grupo] += 1
            elif self.caixas[c.id].get_active():
                self.caixas[c.id].set_active(False)
        for nome, secao in self.secoes.items():
            secao.set_visible(visiveis[nome] > 0)

    def carregar(self, depois=None, falhou=None):
        em_segundo_plano(orfas.procurar, self.contar_orfas)

        def pronto(resultado, erro):
            if erro:
                self.resumo.set_label("Não foi possível calcular")
                self.janela.anotar(erro)
                if falhou:
                    falhou()
                return
            tamanhos, contagens, disponiveis = resultado
            self.tamanhos = tamanhos
            self.contagens = contagens
            self.disponiveis = disponiveis
            self._ajustando_selecao = True
            try:
                self._atualizar_disponibilidade(disponiveis)
            finally:
                self._ajustando_selecao = False
            for c in limpeza.categorias():
                self.valores[c.id].set_label(tamanho(tamanhos[c.id]))
            self.somar()
            self.janela.telas["visao"].mostrar_limpeza(tamanhos)
            if depois:
                depois(tamanhos)
        em_segundo_plano(limpeza._medir_com_disponibilidade, pronto)

    def aplicar_selecao(self, padrao):
        disponiveis = getattr(self, "disponiveis", None)
        self._ajustando_selecao = True
        try:
            for c in limpeza.categorias():
                if padrao:
                    ativa = bool(disponiveis.get(c.id, False)) if disponiveis else (c.id not in limpeza.DINAMICAS)
                    ativo = c.marcada if ativa else False
                else:
                    ativo = False
                self.caixas[c.id].set_active(ativo)
        finally:
            self._ajustando_selecao = False
        self.somar()

    def escolhidas(self):
        return [c for c in limpeza.categorias() if self.linhas[c.id].get_visible() and self.caixas[c.id].get_active()]

    def somar(self):
        if not self.tamanhos:
            return
        escolhidas = self.escolhidas()
        soma = sum(self.tamanhos[c.id] for c in escolhidas)
        tem_algo = any(self._tem_itens(c.id) for c in escolhidas)
        self.total.set_label(tamanho(soma))
        n = len(escolhidas)
        self.resumo.set_label("Nada selecionado" if not n else "1 categoria selecionada" if n == 1
                              else f"{n} categorias selecionadas")
        self.botao.set_sensitive(tem_algo and not self.janela.ocupado)

    def confirmar(self):
        # Categorias vazias ficam de fora, para não pedir senha à toa.
        escolhidas = [c for c in self.escolhidas() if self._tem_itens(c.id)]
        if not escolhidas or self.janela.ocupado:
            return
        self.janela.esperar(True)
        ficam = []

        def juntar():
            if any(c.id == "cache" for c in escolhidas):
                ficam.extend(limpeza.cache_que_fica())
            return [(c, limpeza.itens(c.id)) for c in escolhidas]
        em_segundo_plano(juntar, lambda grupos, erro: self.revisar(grupos, erro, ficam))

    def revisar(self, grupos, erro, ficam=()):
        """Mostra item por item o que vai ser apagado, antes de apagar."""
        self.janela.esperar(False)
        if erro:
            self.janela.mostrar_erro("Não deu para listar os arquivos", str(erro))
            return
        grupos = [(c, itens) for c, itens in grupos if itens]
        if not grupos:
            self.janela.avisar("Nada para apagar.")
            return
        soma = sum(i.tamanho for _, itens in grupos for i in itens)
        aviso = "Não dá para desfazer."
        if any(c.id == "cache" for c, _ in grupos):
            aviso += " Feche os outros aplicativos antes de limpar o cache."
        partes = []
        tamanhos_grupos = []
        atomicos = set()
        rotulos_grupo = {}
        for n, (c, itens) in enumerate(grupos):
            linhas_ = [(i.nome, "\n".join(x for x in (i.detalhe, i.local) if x), fontes.tamanho_legivel(i.tamanho)) for i in itens]
            valor_grupo = tamanho(sum(i.tamanho for i in itens))
            partes.append((c.icone, c.nome, "1 item" if len(itens) == 1 else f"{len(itens)} itens",
                           valor_grupo, linhas_))
            tamanhos_grupos.append([i.tamanho for i in itens])
            if c.id in limpeza.ATOMICAS:
                atomicos.add(n)
        antes_por_cat = {c.id: sum(i.tamanho for i in itens) for c, itens in grupos}
        filtrar = lambda sel: limpeza.filtrar_escolhidos(  # noqa: E731
            grupos, {
                c.id: sel.get(idx, ()) if isinstance(sel, dict) else ()
                for idx, (c, _) in enumerate(grupos)
            }) if isinstance(sel, dict) else []
        resumo_inicial = (f"Libera {tamanho(soma)}. Abra cada categoria para ajustar os itens."
                          if soma else "Abra cada categoria para ajustar os itens.")
        rotulo_inicial = f"Apagar {tamanho(soma)}" if soma else "Apagar selecionados"
        return janela_de_revisao(
            self.janela, resumo_inicial, partes, aviso,
            rotulo_inicial, lambda: None,
            selecionavel=True, tamanhos=tamanhos_grupos, atomicos=atomicos, rotulos_grupo=rotulos_grupo,
            ao_confirmar=lambda sel: (f := filtrar(sel)) and self.limpar(f, sum(i.tamanho for _, its in f for i in its), antes_por_cat),
            ficam=[(i.nome, f"{i.detalhe}\n{i.local}", fontes.tamanho_legivel(i.tamanho)) for i in ficam])

    def varrer(self, grupos):
        """Troca a lista pela vassoura enquanto a limpeza acontece."""
        self.set_sensitive(True)  # apagada, a cena ficaria sem graça
        self.janela.girando.set_spinning(False)
        self.fazendo.set_label("Fazendo a faxina…")
        nomes = [c.nome.lower() for c, _ in grupos]
        self.oque.set_label("Limpando " + (", ".join(nomes[:-1]) + " e " + nomes[-1] if len(nomes) > 1 else nomes[0]) + ".")
        self.pilha.set_visible_child_name("faxina")
        self.vassoura.ligar()

    def limpar(self, grupos, antes, antes_por_cat=None):
        selecionado_por_cat = {c.id: sum(i.tamanho for i in itens) for c, itens in grupos}
        self.janela.trabalhar(True)
        self.varrer(grupos)

        def voltar(depois=None):
            def fim():
                self.janela.trabalhar(False)
                self.pilha.set_visible_child_name("lista")
                self.somar()
                if depois:
                    depois()
            self.vassoura.desligar(fim)

        def pronto(restaram, erro):
            if erro:
                voltar()
            if isinstance(erro, fontes.Cancelado):
                self.janela.avisar("Limpeza cancelada")
            elif isinstance(erro, limpeza.NadaApagado):
                self.janela.mostrar_erro("A limpeza não começou", str(erro))
            elif erro:
                self.janela.mostrar_erro("A limpeza não terminou", str(erro))

            def contar(tamanhos):
                if erro:
                    livre, saiu = limpeza.o_que_saiu(grupos, tamanhos)
                    if livre and not isinstance(erro, (fontes.Cancelado, limpeza.NadaApagado)):
                        self.janela.registrar(historico.LIMPEZA, f"Liberou {tamanho(livre)}", ", ".join(saiu))
                    return
                if antes_por_cat:
                    if restaram:
                        livre = sum(
                            max(0, sum(i.tamanho for i in itens if not any(os.path.lexists(p) for p in i.caminhos)) if any(i.caminhos for i in itens) else 0)
                            for _, itens in grupos
                        )
                    else:
                        livre = sum(
                            min(selecionado_por_cat[c.id], max(0, antes_por_cat[c.id] - tamanhos[c.id]))
                            for c, _ in grupos
                        )
                else:
                    livre = max(0, antes - sum(tamanhos[c.id] for c, _ in grupos))
                sobra = " Alguns itens em uso ficaram." if restaram else ""
                resumo_fim = f"{tamanho(livre)} liberados"
                self.fazendo.set_label(resumo_fim)
                self.oque.set_label("Tudo limpinho!" if not restaram else "Quase tudo limpo. Alguns itens em uso ficaram.")
                if livre:
                    self.janela.registrar(historico.LIMPEZA, f"Liberou {tamanho(livre)}", ", ".join(c.nome for c, _ in grupos))

                def depois():
                    self.janela.avisar(f"{resumo_fim}.{sobra}")
                    self.oferecer_lembrete()
                voltar(depois)
            self.carregar(contar, falhou=voltar)
        em_segundo_plano(lambda: limpeza.limpar({c.id: itens for c, itens in grupos}), pronto)

    def oferecer_lembrete(self):
        """Pergunta uma vez só, depois da primeira limpeza."""
        try:
            if config.ler().get("lembrete_oferecido") or lembrete.frequencia() != "nunca" or not lembrete.disponivel():
                return
            config.mudar(lembrete_oferecido=True)
        except (OSError, ValueError) as e:
            self.janela.anotar(e)
            return
        self.janela.perguntar("Quer um lembrete?", "Uma vez por mês, o Faxina olha quanto dá para limpar e avisa se passar de 1 GB. "
                              "Ele nunca apaga nada sozinho. Dá para mudar em Preferências.", "Quero",
                              lambda: definir_lembrete(self.janela, "mes"), perigo=False, recusar="Agora não")


class Aplicativos(Adw.Bin):
    __gtype_name__ = "FaxinaAplicativos"

    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        self.filtro = None
        self.ordem = "nome"
        self.ordem_reversa = False
        self.carregando = False
        tudo = coluna(16)
        self.busca = Gtk.SearchEntry(placeholder_text="Buscar aplicativo", css_classes=["busca"])
        self.busca.connect("search-changed", lambda *_: self.filtrar())
        self.busca.set_hexpand(True)
        topo = Gtk.Box(spacing=12)
        topo.append(self.busca)
        conteudo = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        conteudo.append(Gtk.Image(icon_name="ph-download-simple-symbolic", pixel_size=20))
        self.nome_instalar = texto("Instalar um arquivo")
        conteudo.append(self.nome_instalar)
        self.botao_instalar = Gtk.Button(child=conteudo, css_classes=["principal"], tooltip_text="Instalar um programa que você baixou")
        self.botao_instalar.update_property([Gtk.AccessibleProperty.LABEL], ["Instalar um arquivo"])
        self.botao_instalar.connect("clicked", lambda *_: self.abrir_instalar())
        topo.append(self.botao_instalar)
        tudo.append(topo)

        fila = Gtk.Box(spacing=8)
        filtros = pilulas(FILTROS, self.trocar_filtro)
        filtros.set_hexpand(True)
        fila.append(filtros)
        self.botao_backups = Gtk.Button(label="Backups", css_classes=["filtro"], tooltip_text="Restaurar aplicativos removidos")
        self.botao_backups.connect("clicked", lambda *_: self.abrir_backups())
        fila.append(self.botao_backups)
        tudo.append(fila)

        self.grupo_data = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.grupo_tamanho = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.grupo_acao = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

        self.cabeca = Gtk.Box(spacing=12, css_classes=["cabeca-tabela"])
        self.sem_data = False
        self.botoes_ordem = {}
        for rotulo, chave in ORDENS:
            botao = Gtk.Button(label=rotulo, css_classes=["flat", "coluna-cabeca"],
                               tooltip_text="Última vez que foi instalado ou atualizado. Clique para ordenar" if chave == "data" else f"Ordenar por {rotulo.lower()}")
            botao.connect("clicked", lambda _, c=chave: self.clicar_coluna(c))
            if chave == "nome":
                botao.set_hexpand(True)
                botao.set_halign(Gtk.Align.START)
            elif chave == "data":
                botao.set_halign(Gtk.Align.END)
                self.grupo_data.add_widget(botao)
                botao.get_child().set_xalign(1)
            else:
                botao.set_halign(Gtk.Align.END)
                self.grupo_tamanho.add_widget(botao)
                botao.get_child().set_xalign(1)
            self.botoes_ordem[chave] = (botao, rotulo)
            self.cabeca.append(botao)
        espaco_acao = Gtk.Box()
        self.grupo_acao.add_widget(espaco_acao)
        self.cabeca.append(espaco_acao)

        self.lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["tabela-apps"], valign=Gtk.Align.START)
        self.lista.set_filter_func(self.visivel)
        self.lista.set_sort_func(self.comparar)

        self.cartao_apps = coluna(0, css_classes=["boxed-list"], valign=Gtk.Align.START, overflow=Gtk.Overflow.HIDDEN)
        self.cartao_apps.append(self.cabeca)
        self.cartao_apps.append(self.lista)

        self.estado = texto("Procurando aplicativos…", "apoio", margin_top=28)
        tudo.append(self.cartao_apps)
        tudo.append(self.estado)
        if fontes.base_nixos():
            tudo.append(texto("Os programas que vêm da configuração do NixOS ou do Home Manager não aparecem aqui. Para tirar um deles, mude a configuração.",
                              "apoio", "menor", wrap=True, justify=Gtk.Justification.CENTER))
        self.pilha = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120, vhomogeneous=False, hhomogeneous=False)
        self.pilha.add_named(pagina(tudo, 696), "lista")
        self.instalar = Instalar(janela, self.ao_inicio)
        self.pilha.add_named(self.instalar, "instalar")
        self.set_child(self.pilha)
        self.atualizar_cabeca()
        self.filtrar()

    def carregar(self):
        if self.carregando:
            return
        self.carregando = True
        self.filtrar()
        em_segundo_plano(lambda: vistos.marcar(*fontes.listar_tudo()), self.ao_carregar)

    def ao_carregar(self, resultado, erro):
        self.carregando = False
        apps, erros = resultado if resultado else ([], [str(erro)])
        for linha in linhas(self.lista):
            for grupo, widget in zip((self.grupo_data, self.grupo_tamanho, self.grupo_acao), linha.colunas):
                grupo.remove_widget(widget)
        self.lista.remove_all()
        for app in apps:
            self.lista.append(self.criar_linha(app))
        for e in erros:
            self.janela.anotar(e)
        if erros:
            self.janela.avisar("Parte dos aplicativos não pôde ser lida")
        self.lista.invalidate_sort()
        self.filtrar()

    def criar_linha(self, app):
        corpo = Gtk.Box(spacing=12, css_classes=["linha-app"])
        linha = Gtk.ListBoxRow(child=corpo, activatable=False)
        linha.app = app
        corpo.append(icone_app(self, app.icone, 40))
        nomes, topo = coluna(1, valign=Gtk.Align.CENTER, hexpand=True), Gtk.Box(spacing=8)
        topo.append(texto(app.nome, "title", xalign=0, ellipsize=Pango.EllipsizeMode.END, tooltip_text=app.nome))
        tipo = "AUR ou avulso" if app.escopo == "aur" else ROTULOS[app.tipo]
        if app.novo_desde:
            topo.append(texto("Novo", "etiqueta", valign=Gtk.Align.CENTER, tooltip_text="Instalado recentemente"))
            tipo += time.strftime(" · novo desde %d/%m", time.localtime(app.novo_desde))
        nomes.append(topo)
        nomes.append(texto(tipo, "subtitle", xalign=0, ellipsize=Pango.EllipsizeMode.END))
        corpo.append(nomes)
        data = texto(fontes.data_legivel(app.instalado_em) or "—", "apoio", "numero", xalign=1, visible=not self.sem_data)
        tam = texto(fontes.tamanho_legivel(app.tamanho), "numero", xalign=1)
        botao = Gtk.Button(icon_name="ph-trash-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                           tooltip_text=f"Remover {app.nome}")
        botao.connect("clicked", lambda *_: self.pedir_remocao(app))
        self.grupo_data.add_widget(data)
        self.grupo_tamanho.add_widget(tam)
        self.grupo_acao.add_widget(botao)
        linha.colunas = (data, tam, botao)
        for peca in linha.colunas:
            corpo.append(peca)
        return linha

    def ao_inicio(self):
        if self.pilha.get_visible_child_name() != "lista":
            self.pilha.set_visible_child_name("lista")
            self.instalar.pedido += 1  # o que estiver sendo lido não aparece mais
            self.instalar.set_child(None)
            self.janela.subtela(None)

    def abrir_instalar(self, arquivo=""):
        if self.janela.ocupado:
            return
        self.pilha.set_visible_child_name("instalar")
        self.instalar.abrir(arquivo) if arquivo else self.instalar.comecar()

    def apertar(self, sim):
        """Na janela estreita a data sai, para o nome caber."""
        self.sem_data = sim
        self.nome_instalar.set_visible(not sim)
        self.botoes_ordem["data"][0].set_visible(not sim)
        for linha in linhas(self.lista):
            linha.colunas[0].set_visible(not sim)

    def clicar_coluna(self, criterio):
        if self.ordem == criterio:
            self.ordem_reversa = not self.ordem_reversa
        else:
            self.ordem = criterio
            self.ordem_reversa = False
        self.atualizar_cabeca()
        self.lista.invalidate_sort()

    def atualizar_cabeca(self):
        for chave, (botao, rotulo) in self.botoes_ordem.items():
            if chave == self.ordem:
                crescente = self.ordem_reversa if chave != "nome" else not self.ordem_reversa
                seta = "↑" if crescente else "↓"
                botao.set_label(f"{rotulo} {seta}")
                botao.add_css_class("ativa")
            else:
                botao.set_label(rotulo)
                botao.remove_css_class("ativa")

    def comparar(self, a, b):
        return fontes.comparar_apps(a.app, b.app, self.ordem, self.ordem_reversa)

    def trocar_filtro(self, tipo):
        self.filtro = tipo
        self.filtrar()

    def visivel(self, linha):
        procura, app = fontes.sem_acento(self.busca.get_text().strip()), linha.app
        tipos = self.filtro if isinstance(self.filtro, tuple) else (self.filtro,)
        return (self.filtro is None or app.tipo in tipos) and \
            (procura in fontes.sem_acento(app.nome) or procura in fontes.sem_acento(os.path.basename(app.id)))

    def filtrar(self):
        self.lista.invalidate_filter()
        algum = any(self.visivel(x) for x in linhas(self.lista))
        self.cartao_apps.set_visible(algum)
        self.estado.set_visible(not algum)
        self.estado.set_label("Procurando aplicativos…" if self.carregando else "Nenhum aplicativo encontrado.")

    def pedir_remocao(self, app):
        if self.janela.ocupado:
            return
        self.janela.esperar(True)
        todos = [x.app for x in linhas(self.lista)]

        def pronto(resultado, erro):
            previa, restos = resultado or (None, [])
            self.confirmar(app, previa, restos, erro)
        em_segundo_plano(lambda: (fontes.prever(app), sobras.procurar(app, todos)), pronto)

    def lista_de_sobras(self, restos):
        """Lista com caixas desmarcadas. Devolve (peça, função que diz o que foi marcado)."""
        caixa, corpo, caixas = coluna(8), lista(), []
        caixa.append(texto("Estes arquivos parecem ser dele. Marque os que quer apagar também:", wrap=True, xalign=0))
        for s in restos:
            linha = Adw.ActionRow(title=s.tipo, subtitle=esc(limpeza.curto(s.caminho)))
            marca = Gtk.CheckButton(valign=Gtk.Align.CENTER)
            linha.add_suffix(texto(fontes.tamanho_legivel(s.tamanho), "apoio", "numero"))
            linha.add_suffix(marca)
            linha.set_activatable_widget(marca)
            corpo.append(linha)
            caixas.append((marca, s))
        caixa.append(Gtk.ScrolledWindow(child=corpo, hscrollbar_policy=Gtk.PolicyType.NEVER, max_content_height=230,
                                        propagate_natural_height=True))
        caixa.append(texto("Os marcados vão para a lixeira.", "apoio", "menor", xalign=0))
        return caixa, lambda: [s for marca, s in caixas if marca.get_active()]

    def confirmar(self, app, previa, restos, erro):
        self.janela.esperar(False)
        if erro or previa.bloqueio:
            self.janela.mostrar_erro(f"Não dá para remover {app.nome}", previa.bloqueio if previa else str(erro))
            return
        libera = fontes.tamanho_legivel(app.tamanho)
        if app.tipo == fontes.APPIMAGE:
            corpo = "O arquivo vai para a lixeira, e dá para restaurar de lá."
        elif app.tipo == fontes.LOCAL:
            corpo = "Vão para a lixeira:\n" + "\n".join(limpeza.curto(c) for c in (app.id, *app.atalhos))
        else:
            corpo = (f"Libera {libera}. " if libera else "") + "Seus documentos ficam onde estão."
        extra = coluna(12)
        trava = None
        if perdas := fontes.consequencias(app, previa.outros):
            trava = Gtk.CheckButton(label="Entendi e quero remover mesmo assim")
            quadro = coluna(8, css_classes=["cartao"])
            topo = Gtk.Box(spacing=8)
            topo.append(Gtk.Image(icon_name="ph-warning-fill-symbolic", pixel_size=20, css_classes=["atencao"]))
            topo.append(texto("Isto mexe com o seu sistema", "secao", xalign=0, wrap=True))
            quadro.append(topo)
            for frase in perdas:
                quadro.append(texto(frase, xalign=0, wrap=True))
            quadro.append(texto("Na dúvida, cancele. Deixar como está não atrapalha em nada.", "apoio", xalign=0, wrap=True))
            extra.append(quadro)
        elif previa.de_fabrica:
            extra.append(texto("Ele veio com o sistema, mas é um programa comum. O computador continua funcionando sem ele.",
                               "apoio", wrap=True, justify=Gtk.Justification.CENTER))
        if previa.outros:
            nomes = ", ".join(previa.outros[:12])
            if len(previa.outros) > 12:
                nomes += f" e mais {len(previa.outros) - 12}"
            extra.append(texto(f"Também serão removidos: {nomes}.", "warning", wrap=True, justify=Gtk.Justification.CENTER))
        apagar = None
        if app.tipo in (fontes.FLATPAK, fontes.SNAP):
            apagar = Gtk.CheckButton(label="Apagar também as configurações do app")
            extra.append(apagar)
        marcadas = list
        if restos:
            peca, marcadas = self.lista_de_sobras(restos)
            extra.append(peca)
        eu = novaversao.sou_eu(app)
        guardar = Gtk.CheckButton(label="Fazer backup antes, para poder restaurar", active=not eu)
        if eu:  # sem o Faxina, não haveria por onde restaurar
            extra.append(texto("Este é o próprio Faxina. Ele fecha quando terminar. Os backups de outros aplicativos ficam guardados, "
                               "mas só dá para restaurar com o Faxina instalado.", "warning", wrap=True, justify=Gtk.Justification.CENTER))
        else:
            extra.append(guardar)
        if trava:
            extra.append(trava)
        self.janela.perguntar(f"Remover {app.nome}?", corpo, "Remover",
                              lambda: self.remover(app, bool(apagar and apagar.get_active()), previa.outros,
                                                   guardar.get_active(), marcadas()), extra, trava=trava)

    def remover(self, app, apagar_dados, esperados, guardar, restos=()):
        self.janela.trabalhar(True)
        aviso = self.janela.avisar((f"Fazendo backup de {app.nome} e removendo." if guardar else f"Removendo {app.nome}.") + " Pode levar alguns minutos.", fica=True)

        nome_da_copia = []

        def tarefa():
            copia = None
            if guardar:
                try:
                    copia = backups.criar(app, esperados, apagar_dados, restos)
                except fontes.Falha as e:
                    raise SemBackup(str(e)) from e
            nome_da_copia[:] = [os.path.basename(copia.pasta)] if copia else []
            try:
                fontes.remover(app, apagar_dados, esperados)
            except Exception:
                # Continua instalado: a cópia não tem utilidade. Na dúvida, fica guardada.
                if copia and fontes.ainda_instalado(app):
                    backups.descartar(copia)
                raise
            return sobras.remover(restos)

        def pronto(ficaram, erro):
            self.janela.trabalhar(False)
            aviso.dismiss()
            if isinstance(erro, SemBackup):
                self.janela.perguntar("O backup não deu certo", f"{erro}\n\n{app.nome} continua instalado.", "Remover sem backup",
                                      lambda: self.remover(app, apagar_dados, esperados, False, restos))
            elif isinstance(erro, fontes.Cancelado):
                self.janela.avisar("Remoção cancelada")
            elif erro:
                self.janela.mostrar_erro(f"{app.nome} não foi removido", str(erro))
            else:
                fim = "foi para a lixeira" if app.tipo in (fontes.APPIMAGE, fontes.LOCAL) else "removido"
                self.janela.avisar(f"{app.nome} {fim}" + (". O backup está em Backups" if guardar else ""))
                self.janela.registrar(historico.REMOCAO, f"Removeu {app.nome}", "Com backup" if guardar else "Sem backup",
                                      backup=nome_da_copia[0] if nome_da_copia else "")
                if ficaram:
                    self.janela.mostrar_erro("Alguns arquivos ficaram", "Não consegui mandar para a lixeira:\n"
                                             + "\n".join(limpeza.curto(c) for c in ficaram))
                if novaversao.sou_eu(app):
                    self.janela.mostrar_erro("O Faxina foi removido", "Ele vai fechar agora. Obrigado por ter usado.", self.janela.get_application().quit)
                    return
                self.janela.recarregar()
        em_segundo_plano(tarefa, pronto)

    # ----- backups -----

    def abrir_backups(self):
        dialogo = Adw.Dialog(title="Backups", content_width=560, content_height=560)
        tela = Adw.ToolbarView()
        tela.add_top_bar(Adw.HeaderBar())
        tudo = coluna(16)
        guardados = backups.listar()
        if guardados:
            total = sum(b.tamanho for b in guardados)
            tudo.append(texto(f"Aplicativos que você removeu com backup. Ocupam {tamanho(total)}. Ao restaurar, o backup é apagado.", "apoio", wrap=True))
            corpo = lista()
            for b in guardados:
                corpo.append(self.linha_backup(b, dialogo))
            tudo.append(corpo)
            tudo.append(texto("Flatpak e Snap da loja são baixados de novo ao restaurar, na versão mais recente. "
                              "O backup guarda os dados deles que seriam apagados. "
                              "O Flatpak que veio de um arquivo é guardado inteiro.",
                              "apoio", "menor", wrap=True, justify=Gtk.Justification.CENTER))
        else:
            tudo.append(texto("Nenhum backup ainda. Ao remover um aplicativo, deixe marcada a opção de fazer backup.",
                              "apoio", wrap=True, justify=Gtk.Justification.CENTER, margin_top=28))
        tela.set_content(pagina(tudo, 512))
        dialogo.set_child(tela)
        dialogo.present(self.janela)
        return dialogo

    def linha_backup(self, b, dialogo):
        partes = [ROTULOS.get(b.app.tipo, ""), b.versao, time.strftime("%d/%m/%Y %H:%M", time.localtime(b.quando)), tamanho(b.tamanho)]
        linha = Adw.ActionRow(title=esc(b.app.nome), subtitle=esc(" · ".join(p for p in partes if p)))
        linha.add_prefix(icone_app(self, b.app.icone, 32))
        voltar = Gtk.Button(label="Restaurar", valign=Gtk.Align.CENTER)

        def ao_restaurar(*_):
            dialogo.close()
            self.restaurar(b)
        voltar.connect("clicked", ao_restaurar)
        fora = Gtk.Button(icon_name="ph-trash-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                          tooltip_text=f"Apagar o backup de {b.app.nome}")

        def ao_apagar(*_):
            dialogo.close()
            self.janela.perguntar(f"Apagar o backup de {b.app.nome}?", "Depois disso não dá mais para restaurar por aqui.",
                                  "Apagar", lambda: self.apagar_backup(b))
        fora.connect("clicked", ao_apagar)
        linha.add_suffix(voltar)
        linha.add_suffix(fora)
        return linha

    def apagar_backup(self, b):
        backups.descartar(b)
        self.janela.avisar("Backup apagado")

    def restaurar(self, b):
        if self.janela.ocupado:
            return
        self.janela.trabalhar(True)
        como = "Ele é baixado de novo e pode" if b.baixa_de_novo else "Pode"
        aviso = self.janela.avisar(f"Restaurando {b.app.nome}. {como} levar alguns minutos.", fica=True)

        def pronto(_resultado, erro):
            self.janela.trabalhar(False)
            aviso.dismiss()
            if isinstance(erro, fontes.Cancelado):
                self.janela.avisar("Restauração cancelada")
            elif erro:
                self.janela.mostrar_erro(f"{b.app.nome} não foi restaurado", f"{erro}\n\nO backup continua guardado.")
                self.janela.recarregar()
            else:
                self.janela.avisar(f"{b.app.nome} restaurado. O backup foi apagado")
                self.janela.registrar(historico.RESTAURACAO, f"Restaurou {b.app.nome}", "A partir do backup", backup=os.path.basename(b.pasta))
                self.janela.recarregar()
        em_segundo_plano(lambda: backups.restaurar(b), pronto)


class Inicializacao(Adw.Bin):
    __gtype_name__ = "FaxinaInicializacao"

    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        tudo = coluna(18)
        self.resumo = texto("", "apoio", wrap=True, xalign=0)
        tudo.append(self.resumo)
        self.lista = lista()
        tudo.append(self.lista)
        conteudo = Gtk.Box(spacing=10)
        conteudo.append(Gtk.Image(icon_name="ph-plus-symbolic", pixel_size=18))
        conteudo.append(texto("Adicionar aplicativo"))
        botao = Gtk.Button(child=conteudo, css_classes=["adicionar"], halign=Gtk.Align.CENTER)
        botao.connect("clicked", lambda *_: self.adicionar())
        tudo.append(botao)
        self.set_child(pagina(tudo, 636))

    def carregar(self):
        self.lista.remove_all()
        self.itens = inicio.listar()
        for item in self.itens:
            linha = Adw.SwitchRow(title=esc(item.nome), subtitle=esc(item.descricao), active=item.ativo)
            linha.connect("notify::active", self.ao_alternar, item)
            self.lista.append(linha)
        self.lista.set_visible(bool(self.itens))
        self.contar()

    def contar(self):
        n = sum(i.ativo for i in self.itens)
        ativos = "Nenhum está ativo." if not n else "1 está ativo." if n == 1 else f"{n} estão ativos."
        self.resumo.set_label("Estes aplicativos abrem sozinhos quando você entra na sua conta. " + ativos)

    def ao_alternar(self, linha, _prop, item):
        ativo = linha.get_active()
        if ativo == item.ativo:
            return
        if not ativo and item.perde:
            self.janela.perguntar(f"Desligar {item.nome}?", f"{item.perde}\n\nDá para ligar de novo aqui.", "Desligar", lambda: self.alternar(linha, item, False),
                                  desistir=lambda: linha.set_active(True))
            return
        self.alternar(linha, item, ativo)

    def alternar(self, linha, item, ativo):
        try:
            inicio.alternar(item, ativo)
            item.ativo = ativo
            self.janela.registrar(historico.AJUSTE, f"{'Ligou' if ativo else 'Desligou'} {item.nome} ao iniciar", "Inicialização")
        except (OSError, ValueError) as e:
            linha.set_active(item.ativo)
            self.janela.mostrar_erro(f"Não deu para alterar {item.nome}", str(e))
        self.contar()

    def adicionar(self):
        dialogo = Adw.Dialog(title="Adicionar aplicativo", content_width=440, content_height=560)
        tela = Adw.ToolbarView()
        tela.add_top_bar(Adw.HeaderBar())
        tudo = coluna(12)
        busca = Gtk.SearchEntry(placeholder_text="Buscar aplicativo")
        corpo = lista()
        for nome, caminho, icone in inicio.disponiveis():
            linha = Adw.ActionRow(title=esc(nome), activatable=True)
            linha.dados = (nome, caminho)
            linha.add_prefix(icone_app(self, icone, 32))
            corpo.append(linha)
        corpo.set_filter_func(lambda x: busca.get_text().strip().casefold() in x.dados[0].casefold())
        busca.connect("search-changed", lambda *_: corpo.invalidate_filter())

        def escolher(_lista, linha):
            nome, caminho = linha.dados
            dialogo.close()
            try:
                inicio.gravar(caminho, os.path.basename(caminho), True)
                self.janela.avisar(f"{nome} vai abrir quando você entrar")
                self.janela.registrar(historico.AJUSTE, f"Ligou {nome} ao iniciar", "Inicialização")
            except (OSError, ValueError) as e:
                self.janela.mostrar_erro(f"Não deu para adicionar {nome}", str(e))
            self.carregar()
        corpo.connect("row-activated", escolher)
        tudo.append(busca)
        tudo.append(corpo)
        tela.set_content(pagina(tudo, 440))
        dialogo.set_child(tela)
        dialogo.present(self.janela)
        busca.grab_focus()


def aplicar_tema(tema):
    Adw.StyleManager.get_default().set_color_scheme({
        "claro": Adw.ColorScheme.FORCE_LIGHT, "escuro": Adw.ColorScheme.FORCE_DARK}.get(tema, Adw.ColorScheme.DEFAULT))


def definir_lembrete(janela, vez):
    def pronto(_resultado, erro):
        if erro:
            janela.mostrar_erro("Não deu para mudar o lembrete", str(erro))
        else:
            janela.avisar({"semana": "Lembrete toda semana", "mes": "Lembrete todo mês"}.get(vez, "Lembrete desligado"))
    em_segundo_plano(lambda: lembrete.definir(vez), pronto)


class Preferencias:
    """Aparência, lembrete e pastas que a limpeza nunca apaga."""

    def __init__(self, janela):
        self.janela = janela
        self.dialogo = Adw.Dialog(title="Preferências", content_width=520, content_height=640)
        tela = Adw.ToolbarView()
        tela.add_top_bar(Adw.HeaderBar())
        tudo = coluna(12)
        tudo.append(texto("Aparência", "secao", xalign=0))
        tudo.append(pilulas([("Igual ao sistema", "sistema"), ("Claro", "claro"), ("Escuro", "escuro")], self.trocar_tema, config.tema()))
        if lembrete.disponivel():
            tudo.append(texto("Lembrete de limpeza", "secao", xalign=0, margin_top=14))
            tudo.append(texto("Avisa quando der para liberar mais de 1 GB. Nunca apaga nada sozinho.", "apoio", wrap=True, xalign=0))
            tudo.append(pilulas([("Nunca", "nunca"), ("Toda semana", "semana"), ("Todo mês", "mes")],
                                lambda vez: definir_lembrete(janela, vez), lembrete.frequencia()))
        tudo.append(texto("Pastas protegidas", "secao", xalign=0, margin_top=14))
        tudo.append(texto("A Limpeza nunca apaga o que está dentro delas. Não vale para o que é limpo com senha, "
                          "como pacotes e registros.", "apoio", wrap=True, xalign=0))
        self.lista = lista()
        tudo.append(self.lista)
        botao = Gtk.Button(label="Adicionar pasta", css_classes=["adicionar"], halign=Gtk.Align.CENTER, margin_top=6)
        botao.connect("clicked", self.escolher)
        tudo.append(botao)
        tela.set_content(pagina(tudo, 472))
        self.dialogo.set_child(tela)
        self.mostrar()
        self.dialogo.present(janela)

    def mostrar(self):
        self.lista.remove_all()
        try:
            escolhidas = config.protegidas()
        except ValueError as e:
            self.janela.mostrar_erro("Preferências ilegíveis", str(e))
            escolhidas = []
        for pasta in escolhidas:
            linha = Adw.ActionRow(title=esc(os.path.basename(pasta)), subtitle=esc(limpeza.curto(pasta)))
            linha.add_prefix(Gtk.Image(icon_name="ph-folder-symbolic", pixel_size=22))
            tirar = Gtk.Button(icon_name="ph-x-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                               tooltip_text=f"Deixar de proteger {os.path.basename(pasta)}")
            tirar.connect("clicked", lambda _b, p: self.mudar(config.desproteger, p), pasta)
            linha.add_suffix(tirar)
            self.lista.append(linha)
        for pasta in limpeza.sempre_protegidas():
            porque = {"rclone": "Pode ter arquivos que ainda não subiram para a nuvem", "ms-playwright": "Navegadores de teste"}.get(os.path.basename(pasta), "Modelos de IA")
            if os.path.basename(pasta) in arch.CACHES_AUR:
                porque = "Instaladores usados para recuperar programas no Arch"
            linha = Adw.ActionRow(title=esc(os.path.basename(pasta)), subtitle=esc(f"{limpeza.curto(pasta)} · {porque}"))
            linha.add_prefix(Gtk.Image(icon_name="ph-folder-symbolic", pixel_size=22))
            linha.add_suffix(Gtk.Image(icon_name="ph-lock-simple-symbolic", pixel_size=18, tooltip_text="Sempre protegida"))
            self.lista.append(linha)

    def trocar_tema(self, tema):
        aplicar_tema(tema)
        try:
            config.mudar(tema=tema)
        except (OSError, ValueError) as e:
            self.janela.mostrar_erro("Não deu para guardar a escolha", str(e))

    def escolher(self, *_):
        def pronto(janelinha, resultado):
            try:
                pasta = janelinha.select_folder_finish(resultado)
            except GLib.Error:
                return  # fechou sem escolher
            if pasta and pasta.get_path():
                self.mudar(config.proteger, pasta.get_path())
        escolha = Gtk.FileDialog(title="Escolha a pasta a proteger", initial_folder=Gio.File.new_for_path(os.path.expanduser("~")))
        escolha.select_folder(self.janela, None, pronto)

    def mudar(self, acao, pasta):
        try:
            acao(pasta)
        except (OSError, ValueError) as e:
            self.janela.mostrar_erro("Não deu para alterar", str(e))
        self.mostrar()
        self.janela.telas["limpeza"].carregar()
