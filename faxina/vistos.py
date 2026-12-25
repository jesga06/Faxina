# SPDX-License-Identifier: MIT
"""Lembra quais aplicativos já estavam aqui, para saber quais são novos. Não depende do GTK.

A data do sistema não serve para isso: ela muda a cada atualização do programa.
"""

import json
import os
import time

DURACAO = 7 * 86400


def arquivo():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "faxina", "aplicativos.json")


def chave(app):
    return f"{app.tipo}|{app.escopo}|{app.id}"


def ler():
    """{chave: quando apareceu}, com 0 para o que já estava aqui. None se nunca olhou."""
    try:
        with open(arquivo(), encoding="utf-8") as arq:
            dados = json.load(arq)
    except (OSError, ValueError):
        return None
    return {k: v for k, v in dados.items() if type(v) in (int, float)} if isinstance(dados, dict) else None


def marcar(apps, erros=()):
    """Preenche `novo_desde` em cada aplicativo e devolve (apps, erros)."""
    agora, antes = int(time.time()), ler()
    # Se uma das listas falhou, quem não apareceu continua lembrado: senão voltaria depois como novo.
    depois = dict(antes or {}) if erros else {}
    for app in apps:
        quando = 0 if antes is None else antes.get(chave(app), agora)
        depois[chave(app)] = quando
        app.novo_desde = quando if 0 <= agora - quando < DURACAO else 0
    if depois != antes and not (antes is None and erros):
        try:
            os.makedirs(os.path.dirname(arquivo()), mode=0o700, exist_ok=True)
            with open(arquivo() + ".novo", "w", encoding="utf-8") as arq:
                json.dump(depois, arq, ensure_ascii=False, indent=0)
            os.replace(arquivo() + ".novo", arquivo())
        except OSError:
            pass  # sem a lista não há etiqueta, e o resto funciona igual
    return apps, erros
