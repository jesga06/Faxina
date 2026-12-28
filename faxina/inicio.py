# SPDX-License-Identifier: MIT
"""Aplicativos que abrem ao entrar na conta. Só altera arquivos em ~/.config/autostart."""

import glob
import os
import shutil
import tempfile
from dataclasses import dataclass

from . import nix
from .fontes import aparece_no_menu, ler_desktop

CHAVE = "X-GNOME-Autostart-enabled"

NOTIFICACOES = ("Notificações", "Mostra os avisos no canto da tela", "Os avisos que aparecem no canto da tela param de aparecer.")
SENHA = ("Pedidos de senha", "Abre a janela de senha quando algo precisa de permissão", "Nada que precise de senha vai funcionar, nem a limpeza do sistema pelo Faxina.")
# Peças da área de trabalho: (nome, o que faz, o que a pessoa perde). Estas perguntam antes de desligar.
PECAS = {
    "xfsettingsd.desktop": ("Aparência e teclado", "Aplica o tema, o teclado, o mouse e o monitor que você escolheu",
                            "O tema, o teclado, o mouse e o monitor podem voltar ao padrão quando você entrar de novo."),
    "xfce4-notifyd.desktop": NOTIFICACOES,
    "mate-notification-daemon.desktop": NOTIFICACOES,
    "xfce4-power-manager.desktop": ("Bateria e energia", "Avisa da bateria e cuida do brilho da tela",
                                    "O computador para de avisar que a bateria está acabando, e o brilho deixa de se ajustar sozinho."),
    "pulseaudio.desktop": ("Som", "Faz o som funcionar", "O computador pode ficar sem som."),
    "nm-applet.desktop": ("Ícone da rede", "Mostra o Wi-Fi e a internet na barra", "Some o ícone do Wi-Fi da barra. A conexão que já existe continua."),
    "polkit-gnome-authentication-agent-1.desktop": SENHA,
    "xfce-polkit.desktop": SENHA,
    "polkit-mate-authentication-agent-1.desktop": SENHA,
}


@dataclass
class Item:
    arquivo: str  # nome do .desktop
    origem: str
    nome: str
    descricao: str
    ativo: bool
    perde: str = ""  # o que deixa de funcionar, se for uma peça da área de trabalho


def pasta_usuario():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart")


def ligado(d):
    return d.get("Hidden", "").lower() != "true" and d.get(CHAVE, "true").lower() != "false"


def pastas_do_sistema():
    """Da que vale menos para a que vale mais."""
    if not nix.base():
        return ["/etc/xdg/autostart"]
    pastas = (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":") + [nix.PROGRAMAS + "/etc/xdg"]
    return [p + "/autostart" for p in reversed(list(dict.fromkeys(filter(None, pastas))))]


def listar(usuario=None, sistema=None):
    itens = {}
    for pasta in (*([sistema] if sistema else pastas_do_sistema()), usuario or pasta_usuario()):  # o do usuário vale mais
        for caminho in glob.glob(os.path.join(pasta, "*.desktop")):
            d = ler_desktop(caminho)
            # Hidden aqui significa desligado, então não esconde o item da lista.
            if aparece_no_menu({**d, "Hidden": ""}):
                arq = os.path.basename(caminho)
                nome, descricao, perde = PECAS.get(arq, (d["Name"], d["Comment"], ""))
                itens[arq] = Item(arq, caminho, nome, descricao, ligado(d), perde)
            else:
                itens.pop(os.path.basename(caminho), None)
    return sorted(itens.values(), key=lambda i: i.nome.casefold())


def definir(texto, valores):
    """Troca ou acrescenta chaves no grupo [Desktop Entry], preservando o resto."""
    linhas, dentro, faltam, fim = [], False, dict(valores), None
    for linha in texto.splitlines():
        if linha.strip().startswith("["):
            dentro = linha.strip() == "[Desktop Entry]"
        elif dentro and "=" in linha and linha.split("=", 1)[0].strip() in valores:
            chave = linha.split("=", 1)[0].strip()
            if chave not in faltam:
                continue
            linha = f"{chave}={faltam.pop(chave)}"
        linhas.append(linha)
        if dentro and linha.strip():
            fim = len(linhas)
    if fim is None:
        raise ValueError("O arquivo não é um atalho válido.")
    linhas[fim:fim] = [f"{c}={v}" for c, v in faltam.items()]
    return "\n".join(linhas) + "\n"


def gravar(origem, nome, ativo, usuario=None):
    pasta = usuario or pasta_usuario()
    if nix.da_loja(os.path.join(pasta, nome)):
        raise ValueError("Este item vem da configuração do Home Manager. Mude por lá, senão ele volta sozinho.")
    with open(origem, encoding="utf-8") as arq:
        # Hidden é o que todos entendem. A outra chave é do GNOME, e o systemd, que abre estes itens em várias áreas de trabalho, não a lê.
        valores = {CHAVE: "true" if ativo else "false", "Hidden": "false" if ativo else "true"}
        texto = nix.sem_endereco(definir(arq.read(), valores), shutil.which)
    os.makedirs(pasta, exist_ok=True)
    fd, temporario = tempfile.mkstemp(dir=pasta, prefix=".faxina-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as arq:
            arq.write(texto)
        os.chmod(temporario, 0o644)
        os.replace(temporario, os.path.join(pasta, nome))
    except BaseException:
        if os.path.exists(temporario):
            os.unlink(temporario)
        raise


def so_muda_a_chave(copia, original):
    """A cópia é a do Faxina? Ela só difere do original nas linhas de ligar e desligar, e no endereço dentro da loja do Nix."""
    def resto(caminho):
        with open(caminho, encoding="utf-8") as arq:
            texto = nix.sem_endereco(arq.read(), lambda _: True)
        return [x.strip() for x in texto.splitlines() if x.strip() and x.split("=", 1)[0].strip() not in (CHAVE, "Hidden")]
    try:
        return resto(copia) == resto(original)
    except (OSError, ValueError):
        return False


def alternar(item, ativo, usuario=None):
    copia = os.path.join(usuario or pasta_usuario(), item.arquivo)
    do_sistema = [c for p in pastas_do_sistema() if os.path.isfile(c := os.path.join(p, item.arquivo))]
    if ativo and nix.base() and os.path.isfile(copia) and not nix.da_loja(copia) and do_sistema \
            and ligado(ler_desktop(do_sistema[-1])) and so_muda_a_chave(copia, do_sistema[-1]):
        os.unlink(copia)  # o do sistema acompanha as atualizações, e a cópia guardaria um endereço velho
        return
    gravar(item.origem, item.arquivo, ativo, usuario)


def disponiveis():
    """Aplicativos do menu que ainda não estão na lista: (nome, caminho, ícone)."""
    ja = {i.arquivo for i in listar()}
    pastas = [os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
              *(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    achados = {}
    for pasta in pastas:
        for caminho in glob.glob(os.path.join(pasta, "applications", "*.desktop")):
            arq = os.path.basename(caminho)
            if arq in ja or arq in achados:
                continue
            d = ler_desktop(caminho)
            achados[arq] = (d["Name"], caminho, d.get("Icon", "")) if d and aparece_no_menu(d) else None
    return sorted((v for v in achados.values() if v), key=lambda v: v[0].casefold())
