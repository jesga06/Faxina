# SPDX-License-Identifier: MIT
"""Responde se o computador está bem, em linguagem simples. Só lê."""

import json
import os
import shutil
from dataclasses import dataclass

from . import arch, fontes, nix, sistema
from .fontes import rodar, tamanho_legivel

BOM, ATENCAO, INFO, ESPERA = "bom", "atencao", "info", "espera"


@dataclass
class Resultado:
    id: str
    estado: str
    titulo: str
    detalhe: str
    acao: str = ""  # texto do botão
    destino: str = ""  # tela que ele abre, ou "reiniciar"


def reinicio(marca="/var/run/reboot-required"):
    precisa = os.path.exists(marca)
    if not precisa and marca == "/var/run/reboot-required" and fontes.base_fedora():
        r = rodar(["dnf5", "--cacheonly", "needs-restarting", "-r"], tempo=15)
        precisa = r.returncode == 1 and "Reboot is required" in (r.stdout + r.stderr)
    if not precisa and marca == "/var/run/reboot-required" and fontes.base_arch():
        precisa = arch.falta_reiniciar()
    if not precisa and marca == "/var/run/reboot-required" and fontes.base_nixos():
        precisa = nix.falta_reiniciar()
    if not precisa:
        return None
    return Resultado("reinicio", ATENCAO, "Reinicie quando puder", "Uma atualização só termina depois de reiniciar",
                     "Reiniciar", "reiniciar")


def espaco(livre, total):
    detalhe = f"{tamanho_legivel(livre)} livres de {tamanho_legivel(total)}"
    if livre < 5 * 10**9 or livre < total * 0.05:
        return Resultado("espaco", ATENCAO, "O disco está quase cheio", detalhe, "Ver o que ocupa", "espaco")
    if livre < total * 0.12:
        return Resultado("espaco", ATENCAO, "O espaço está acabando", detalhe, "Ver o que ocupa", "espaco")
    return Resultado("espaco", BOM, "Espaço de sobra", detalhe, "Ver o que ocupa", "espaco")


def memoria(usada, total):
    livre = 1 - sistema.porcento(usada, total)
    if livre < 0.1:
        return Resultado("memoria", ATENCAO, "Memória quase cheia", "Feche programas que não está usando para ganhar velocidade",
                         "Ver programas", "processos")
    return Resultado("memoria", BOM, "Memória tranquila", f"{livre * 100:.0f}% livre para abrir mais programas")


def interpretar_discos(texto):
    """'bom', 'ruim' ou 'sem dados', a partir dos objetos do UDisks."""
    try:
        objetos = json.loads(texto)["data"][0]
    except (ValueError, KeyError, IndexError, TypeError):
        return "sem dados"
    visto = False
    for interfaces in objetos.values():
        ata = interfaces.get("org.freedesktop.UDisks2.Drive.Ata", {})
        nvme = interfaces.get("org.freedesktop.UDisks2.NVMe.Controller", {})
        valor = lambda d, k: d.get(k, {}).get("data")
        if valor(ata, "SmartUpdated"):
            visto = True
            if valor(ata, "SmartFailing"):
                return "ruim"
        if valor(nvme, "SmartUpdated"):
            visto = True
            if valor(nvme, "SmartCriticalWarning"):
                return "ruim"
    return "bom" if visto else "sem dados"


def saude_do_disco():
    r = rodar(["busctl", "--json=short", "call", "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2",
               "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"], tempo=15)
    estado = interpretar_discos(r.stdout)
    if estado == "ruim":
        return Resultado("disco", ATENCAO, "O disco dá sinais de defeito", "Copie seus arquivos importantes para outro lugar o quanto antes")
    if estado == "bom":
        return Resultado("disco", BOM, "Disco saudável", "Nenhum sinal de defeito")
    return Resultado("disco", INFO, "Saúde do disco desconhecida", "Este disco não informou o estado dele")


def rapidas():
    disco = shutil.disk_usage(os.path.expanduser("~"))
    usada, total = sistema.ler_memoria()
    achados = [reinicio(), espaco(disco.free, disco.used + disco.free), saude_do_disco(), memoria(usada, total)]
    return [a for a in achados if a]


def de_atualizacoes(busca):
    n = len(busca.itens)
    if not n:
        if busca.erros:
            return Resultado("atualizacoes", INFO, "Não deu para ver todas as atualizações", "Confira a internet e verifique de novo",
                             "Abrir", "atualizacoes")
        if fontes.base_nixos():
            return Resultado("atualizacoes", INFO, "O NixOS se atualiza pela configuração", "O Faxina só acompanha o que não vem dela, como os Flatpaks")
        return Resultado("atualizacoes", BOM, "Tudo atualizado", "Nenhuma atualização esperando")
    seguras = sum(i.seguranca for i in busca.itens)
    titulo = "Há 1 atualização esperando" if n == 1 else f"Há {n} atualizações esperando"
    detalhe = ("1 delas corrige uma falha de segurança" if seguras == 1 else f"{seguras} delas corrigem falhas de segurança") \
        if seguras else "Trazem melhorias e correções"
    return Resultado("atualizacoes", ATENCAO, titulo, detalhe, "Ver atualizações", "atualizacoes")


def de_versao(versao):
    return Resultado("versao", INFO, f"Saiu o Faxina {versao}", "Uma versão nova deste programa", "Ver", "atualizacoes")


def de_limpeza(soma):
    if soma < 200 * 10**6:
        return None
    return Resultado("limpeza", INFO, f"Dá para liberar {tamanho_legivel(soma)}", "Miniaturas e lixeira" if fontes.base_nixos() else "Pacotes baixados, miniaturas e lixeira",
                     "Revisar limpeza", "limpeza")


def resumir(resultados):
    """(título, frase) do topo da tela."""
    n = sum(r.estado == ATENCAO for r in resultados)
    if any(r.id == "disco" and r.estado == ATENCAO for r in resultados):
        return "Seu computador precisa de cuidado", "O disco dá sinais de defeito"
    if n:
        return "Está quase tudo certo", "1 ponto pede a sua atenção" if n == 1 else f"{n} pontos pedem a sua atenção"
    return "Está tudo certo", "Nenhum problema encontrado"
