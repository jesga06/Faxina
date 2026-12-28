# SPDX-License-Identifier: MIT
"""Passeia pelo Faxina com dados de exemplo, para gravar o vídeo da página. Nada é apagado."""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from faxina import config, demonstracao, historico, lembrete, limpeza, telas_sistema, triturador  # noqa: E402
from faxina.base import GLib  # noqa: E402
from faxina.janela import ID, Aplicativo  # noqa: E402
from faxina.telas import aplicar_tema  # noqa: E402

demonstracao.ativar(telas_sistema)
config.mudar = lambda **_: None
lembrete.disponivel = lambda: False
historico.registrar = lambda *_a, **_k: None


def apertar(raiz, nome):
    """Acha um botão pelo texto e clica nele."""
    fila = [raiz]
    while fila:
        w = fila.pop(0)
        if hasattr(w, "get_label") and w.get_label() == nome and hasattr(w, "emit") and "Button" in type(w).__name__:
            w.emit("clicked")
            return
        filho = w.get_first_child()
        while filho:
            fila.append(filho)
            filho = filho.get_next_sibling()
    raise RuntimeError(f"Não achei o botão {nome}")


def limpar_de_mentira(_escolhidos):
    time.sleep(3.6)
    limpeza.itens = lambda _cat: []
    return 0


def triturar_de_mentira(_plano, andar, parar=None):
    for n in range(45):
        andar(n / 45)
        time.sleep(0.09)
    return 3, []


limpeza.limpar, triturador.triturar = limpar_de_mentira, triturar_de_mentira


def roteiro(j):
    t = j.telas
    yield 2.6
    j.abrir("limpeza")
    yield 2.0
    t["limpeza"].botao.emit("clicked")
    yield 2.6
    soma = sum(i.tamanho for c in limpeza.categorias() if c.marcada for i in limpeza.itens(c.id))
    from faxina.telas import tamanho
    apertar(j.get_visible_dialog(), f"Apagar {tamanho(soma)}")
    yield 7.4
    j.abrir("espaco")
    yield 2.0
    t["espaco"].mapa.blocos[0][0].emit("clicked")
    yield 1.0
    t["espaco"].dentro_mapa.blocos[2][0].emit("clicked")
    yield 2.4
    j.abrir("apps")
    yield 1.6
    from faxina import fontes
    t["apps"].confirmar(next(a for a in demonstracao.APPS if a.id == "vlc"), fontes.Previa(), demonstracao.SOBRAS, None)
    yield 2.8
    j.get_visible_dialog().close()
    yield 0.6
    j.abrir("triturador")
    yield 1.4
    t["triturador"].triturar(triturador.Plano([("a", 1)]), "3 arquivos")
    yield 6.6
    j.abrir("privacidade")
    yield 2.2
    j.abrir("visao")
    yield 1.0
    aplicar_tema("claro")
    yield 2.4


def principal():
    aplicar_tema("escuro")
    app = Aplicativo()
    app.set_application_id(ID + "Filme")
    estado = {"ok": False}

    def comecar(*_):
        aplicar_tema("escuro")
        passos = roteiro(app.get_active_window())

        def andar():
            try:
                GLib.timeout_add(int(next(passos) * 1000), andar)
            except StopIteration:
                estado["ok"] = True
                app.quit()
            except Exception as e:  # noqa: BLE001
                print("FALHOU:", repr(e))
                app.quit()
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(1500, andar)
    app.connect_after("activate", comecar)
    app.run([sys.argv[0]])
    return 0 if estado["ok"] else 1


if __name__ == "__main__":
    sys.exit(principal())
