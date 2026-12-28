# SPDX-License-Identifier: MIT
"""Processos, Serviços e Repositórios."""

from . import fontes, historico, processos, repositorios, servicos
from .base import Adw, GLib, Gtk, coluna, em_segundo_plano, esc, linhas, lista, pagina, texto
from .telas import icone_app, pilulas, tamanho


class Processos(Adw.Bin):
    __gtype_name__ = "FaxinaProcessos"
    MAXIMO = 60

    def __init__(self, janela):
        super().__init__()
        self.janela, self.leitor = janela, processos.Leitor()
        self.linhas, self.ordem, self.lendo = {}, "memoria", False
        tudo = coluna(16)
        self.busca = Gtk.SearchEntry(placeholder_text="Buscar processo", css_classes=["busca"])
        self.busca.connect("search-changed", lambda *_: self.lista.invalidate_filter())
        tudo.append(self.busca)
        tudo.append(pilulas([("Mais memória", "memoria"), ("Mais processador", "cpu")], self.ordenar))
        self.lista = lista()
        self.lista.set_filter_func(lambda x: self.busca.get_text().strip().casefold() in
                                   (x.grupo.nome + " " + x.grupo.chave).casefold())
        self.lista.set_sort_func(self.comparar)
        tudo.append(self.lista)
        tudo.append(texto("Só os seus processos. Os que mantêm a sessão funcionando não aparecem.", "apoio", "menor", wrap=True))
        self.set_child(pagina(tudo, 696))
        self.connect("map", lambda *_: self.carregar())
        GLib.timeout_add_seconds(3, self.repetir)

    def repetir(self):
        if self.get_mapped() and self.janela.is_active() and not self.janela.ocupado:
            self.carregar()
        return GLib.SOURCE_CONTINUE

    def carregar(self):
        if not self.lendo:
            self.lendo = True
            em_segundo_plano(self.leitor.ler, self.mostrar)

    def mostrar(self, grupos, erro):
        self.lendo = False
        if erro:
            self.janela.anotar(erro)
            return
        grupos.sort(key=lambda g: getattr(g, self.ordem), reverse=True)
        atuais = {g.chave: g for g in grupos[:self.MAXIMO]}
        for chave in [c for c in self.linhas if c not in atuais]:
            self.lista.remove(self.linhas.pop(chave))
        for chave, g in atuais.items():
            linha = self.linhas.get(chave)
            novo = linha is None
            if novo:
                linha = self.criar(g)
            linha.grupo = g
            n = len(g.pids)
            linha.set_subtitle("1 processo" if n == 1 else f"{n} processos")
            linha.cpu.set_label(f"{g.cpu * 100:.0f}%")
            linha.memoria.set_label(tamanho(g.memoria))
            if novo:
                self.linhas[chave] = linha
                self.lista.append(linha)
        self.lista.invalidate_sort()

    def criar(self, g):
        linha = Adw.ActionRow(title=esc(g.nome))
        linha.add_prefix(icone_app(self, g.icone, 32))
        linha.cpu = texto("", "apoio", "numero", width_chars=5, xalign=1, tooltip_text="Processador")
        linha.memoria = texto("", "numero", width_chars=8, xalign=1, tooltip_text="Memória")
        botao = Gtk.Button(icon_name="ph-x-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                           tooltip_text=f"Encerrar {g.nome}")
        botao.connect("clicked", lambda *_: self.pedir(linha.grupo))
        for peca in (linha.cpu, linha.memoria, botao):
            linha.add_suffix(peca)
        return linha

    def ordenar(self, ordem):
        self.ordem = ordem
        self.carregar()

    def comparar(self, a, b):
        x, y = getattr(a.grupo, self.ordem), getattr(b.grupo, self.ordem)
        return (x < y) - (x > y) or (a.grupo.nome > b.grupo.nome) - (a.grupo.nome < b.grupo.nome)

    def pedir(self, g, forcar=False):
        if self.janela.ocupado:
            return
        if forcar:
            self.janela.perguntar(f"{g.nome} não fechou", "Forçar o encerramento descarta o que não foi salvo.",
                                  "Forçar", lambda: self.encerrar(g, True))
        else:
            self.janela.perguntar(f"Encerrar {g.nome}?", "O que não foi salvo nele pode se perder.",
                                  "Encerrar", lambda: self.encerrar(g, False))

    def encerrar(self, g, forcar):
        self.janela.esperar(True)

        def pronto(restam, erro):
            self.janela.esperar(False)
            if erro:
                self.janela.mostrar_erro(f"{g.nome} não foi encerrado", str(erro))
            elif restam and not forcar:
                g.pids = restam
                self.pedir(g, True)
            elif restam:
                self.janela.mostrar_erro(f"{g.nome} não foi encerrado", "O sistema não conseguiu fechar este processo.")
            else:
                self.janela.avisar(f"{g.nome} encerrado")
            self.carregar()
        em_segundo_plano(lambda: processos.encerrar(g.pids, forcar), pronto)


class ListaDeChaves(Adw.Bin):
    """Base de Serviços e Repositórios: busca, filtros e uma chave por linha."""

    __gtype_name__ = "FaxinaListaDeChaves"
    BUSCA, FILTROS, NOTA, INTRODUCAO, ONDE = "", [], "", "", ""

    def __init__(self, janela):
        super().__init__()
        self.janela, self.filtro, self.lendo = janela, None, False
        tudo = coluna(16)
        if self.INTRODUCAO:
            tudo.append(texto(self.INTRODUCAO, "apoio", wrap=True, xalign=0))
        self.busca = Gtk.SearchEntry(placeholder_text=self.BUSCA, css_classes=["busca"])
        self.busca.connect("search-changed", lambda *_: self.filtrar())
        tudo.append(self.busca)
        tudo.append(pilulas(self.FILTROS, self.trocar))
        self.lista = lista()
        self.lista.set_filter_func(self.visivel)
        self.estado = texto("Carregando…", "apoio", margin_top=28)
        tudo.append(self.lista)
        tudo.append(self.estado)
        tudo.append(texto(self.nota(), "apoio", "menor", wrap=True, justify=Gtk.Justification.CENTER))
        self.set_child(pagina(tudo, 696))
        self.connect("map", lambda *_: self.carregar())

    def nota(self):
        return self.NOTA

    def trocar(self, filtro):
        self.filtro = filtro
        self.filtrar()

    def visivel(self, linha):
        return self.passa(linha.item) and self.busca.get_text().strip().casefold() in self.procuravel(linha.item)

    def filtrar(self):
        self.lista.invalidate_filter()
        algum = any(self.visivel(x) for x in linhas(self.lista))
        self.lista.set_visible(algum)
        self.estado.set_visible(not algum)
        if not self.lendo:
            self.estado.set_label("Nada encontrado.")

    def carregar(self):
        if self.lendo or self.janela.ocupado:
            return
        self.lendo = True
        em_segundo_plano(self.ler, self.mostrar)

    def mostrar(self, itens, erro):
        self.lendo = False
        if erro:
            self.janela.anotar(erro)
            self.estado.set_label("Não foi possível carregar.")
            return
        self.lista.remove_all()
        for item in itens:
            self.lista.append(self.criar(item))
        self.filtrar()

    def criar(self, item):
        titulo, subtitulo, ligado, fixo = self.descrever(item)
        linha = Adw.ActionRow(title=esc(titulo), subtitle=esc(subtitulo))
        linha.item = item
        if fixo:
            linha.add_suffix(Gtk.Image(icon_name="ph-lock-simple-symbolic", pixel_size=18, tooltip_text=fixo))
            return linha
        chave = Gtk.Switch(active=ligado, valign=Gtk.Align.CENTER)
        linha.add_suffix(chave)
        linha.set_activatable_widget(chave)
        chave.connect("state-set", self.ao_mudar, linha)
        return linha

    def ao_mudar(self, chave, ligar, linha):
        if ligar == chave.get_state():
            return False
        if self.janela.ocupado:
            chave.set_active(chave.get_state())
            return True

        def voltar():
            chave.set_active(chave.get_state())

        def fazer():
            self.janela.trabalhar(True)

            def pronto(_resultado, erro):
                self.janela.trabalhar(False)
                if erro:
                    voltar()
                    if isinstance(erro, fontes.Cancelado):
                        self.janela.avisar("Nada foi alterado")
                    else:
                        self.janela.mostrar_erro("Não deu para alterar", str(erro))
                else:
                    chave.set_state(ligar)
                    self.janela.avisar(self.aviso(linha.item, ligar))
                    self.janela.registrar(historico.AJUSTE, f"{'Ligou' if ligar else 'Desligou'} {linha.item.nome}", self.ONDE)
                self.carregar()
            em_segundo_plano(lambda: self.alternar(linha.item, ligar), pronto)
        if ligar:
            fazer()
        else:
            self.janela.perguntar(*self.pergunta(linha.item), "Desligar", fazer, desistir=voltar)
        return True  # a chave só muda de fato quando o sistema confirma


class Servicos(ListaDeChaves):
    __gtype_name__ = "FaxinaServicos"
    BUSCA, ONDE = "Buscar serviço", "Serviços"
    FILTROS = [("Todos", None), ("Em execução", "rodando"), ("Desligados", "desligado")]
    INTRODUCAO = "São programas que trabalham em segundo plano. Se tiver dúvida, deixe como está."
    NOTA = "Os serviços com cadeado são essenciais e não podem ser desligados aqui."
    ler, alternar = staticmethod(servicos.listar), staticmethod(servicos.alternar)

    def nota(self):
        return "No NixOS, os serviços se ligam e desligam na configuração do sistema. Aqui dá para ver o que está em execução." if fontes.base_nixos() else self.NOTA

    def passa(self, s):
        return self.filtro is None or (s.rodando if self.filtro == "rodando" else not s.ativado and not s.rodando)

    def procuravel(self, s):
        return f"{s.nome} {s.para_que} {s.descricao} {s.id}".casefold()

    def descrever(self, s):
        estado = "Em execução" if s.rodando else "Parado"
        return s.nome, f"{s.para_que}\nNome técnico: {s.curto} · {estado}", s.ativado, "Essencial" if s.essencial else "Vem da configuração do NixOS" if fontes.base_nixos() else ""

    def pergunta(self, s):
        return f"Desligar {s.nome}?", ("Ele para agora e não inicia mais com o computador. "
                                            "O que depende dele pode deixar de funcionar. Dá para ligar de novo aqui.")

    def aviso(self, s, ligar):
        return f"{s.nome}: {'ligado' if ligar else 'desligado'}"


class Repositorios(ListaDeChaves):
    __gtype_name__ = "FaxinaRepositorios"
    BUSCA, ONDE = "Buscar repositório", "Repositórios"
    FILTROS = [("Todos", None), ("De terceiros", "terceiros"), ("Oficiais", "oficiais")]
    NOTA = "Os repositórios com cadeado são do sistema e trazem as atualizações de segurança."
    ler, alternar = staticmethod(repositorios.listar_agrupado), staticmethod(repositorios.alternar)

    def passa(self, r):
        return self.filtro is None or r.oficial == (self.filtro == "oficiais")

    def procuravel(self, r):
        return f"{r.nome} {r.endereco} {r.detalhe}".casefold()

    def descrever(self, r):
        desligado = "" if r.ativo or not r.oficial else " · Desligado"
        return r.nome, f"{r.endereco} · {r.detalhe}{desligado}", r.ativo, "Oficial" if r.oficial else ""

    def pergunta(self, r):
        return f"Desligar {r.nome}?", ("Os aplicativos que vieram dele continuam instalados, mas deixam de receber "
                                       "atualizações, inclusive de segurança.")

    def aviso(self, r, ligar):
        return f"{r.nome} {'ligado' if ligar else 'desligado'}. Vale a partir da próxima busca por atualizações"
