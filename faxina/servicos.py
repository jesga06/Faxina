# SPDX-License-Identifier: MIT
"""Lista serviços do systemd e liga ou desliga os que não são essenciais. Não depende do GTK."""

import re
from dataclasses import dataclass

from . import fontes
from .fontes import Cancelado, Falha, resumo_erro, rodar

# Sem estes, o computador pode não iniciar, conectar, pedir senha ou abrir a sessão.
ESSENCIAIS = {
    "NetworkManager", "accounts-daemon", "alsa-restore", "apparmor", "auditd", "blk-availability", "console-setup", "dbus",
    "dbus-broker", "display-manager", "firewalld", "gdm", "gdm3", "keyboard-setup", "lightdm", "lvm2-monitor", "networking",
    "polkit", "rtkit-daemon", "secureboot-db", "setvtrgb", "snapd", "thermald", "udisks2", "ufw", "upower",
    "wpa_supplicant", "power-profiles-daemon", "switcheroo-control", "ubuntu-fan", "finalrd", "dmesg",
    "sddm", "plasma-login-manager", "lxdm", "greetd", "iwd", "connman", "mdadm", "mdmonitor", "multipathd", "lvm2-lvmpolld", "polkitd",
}
PREFIXOS = ("systemd-", "getty", "snapd.", "zorin", "grub", "e2scrub", "plymouth", "cryptsetup", "netplan", "NetworkManager-",
            "gpu-manager", "nvidia", "open-vm", "dm-", "cloud-", "user", "initrd", "rescue", "emergency", "debug-", "zfs-")
NOME = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.\\@-]*\.service")


# Em palavras simples: (nome, para que serve).
EXPLICACOES = {
    "cups": ("Impressão", "Pode desligar se você não usa impressora."),
    "cups-browsed": ("Impressoras da rede", "Encontra impressoras de outros computadores. Pode desligar se não usa."),
    "bluetooth": ("Bluetooth", "Fones, mouse e teclado sem fio dependem dele."),
    "avahi-daemon": ("Achar aparelhos na rede", "Encontra impressoras e TVs perto de você."),
    "brltty": ("Linha Braille", "Só para quem usa leitor em Braille."),
    "NetworkManager": ("Internet e Wi-Fi", "Sem ele, o computador fica sem conexão."),
    "wpa_supplicant": ("Senha do Wi-Fi", "Cuida da conexão segura com o Wi-Fi."),
    "accounts-daemon": ("Contas de usuário", "Cuida da tela de entrada e das contas."),
    "gdm": ("Tela de entrada", "Mostra a tela de senha e abre a área de trabalho."),
    "gdm3": ("Tela de entrada", "Mostra a tela de senha e abre a área de trabalho."),
    "ModemManager": ("Internet por chip", "Só para modem 3G, 4G ou 5G. Pode desligar se não usa."),
    "ssh": ("Acesso remoto (SSH)", "Permite entrar neste computador por outro. Desligue se não usa."),
    "sshd": ("Acesso remoto (SSH)", "Permite entrar neste computador por outro. Desligue se não usa."),
    "cron": ("Tarefas agendadas", "Roda tarefas de manutenção em horários marcados. Melhor deixar ligado."),
    "crond": ("Tarefas agendadas", "Roda tarefas de manutenção em horários marcados. Melhor deixar ligado."),
    "chronyd": ("Hora certa", "Mantém o relógio acertado pela internet. Melhor deixar ligado."),
    "anacron": ("Tarefas atrasadas", "Faz a manutenção que não rodou com o computador desligado."),
    "rsyslog": ("Registros do sistema", "Anota o que acontece, para ajudar a achar problemas."),
    "apport": ("Relatos de erro", "Junta informações quando um programa trava. Pode desligar."),
    "abrtd": ("Relatos de erro", "Junta informações quando um programa trava. Pode desligar."),
    "abrt-journal-core": ("Relatos de erro", "Observa os registros em busca de falhas de programas. Pode desligar."),
    "whoopsie": ("Envio de erros", "Manda relatos de travamento para a Ubuntu. Pode desligar."),
    "kerneloops": ("Erros do kernel", "Anota falhas do núcleo do sistema. Pode desligar."),
    "ufw": ("Firewall", "Ajuda a barrar conexões que você não pediu."),
    "firewalld": ("Firewall", "Ajuda a barrar conexões que você não pediu."),
    "apparmor": ("Proteção dos programas", "Limita o que cada programa pode acessar."),
    "auditd": ("Registro de segurança", "Anota eventos de segurança do sistema. Melhor deixar ligado."),
    "unattended-upgrades": ("Correções automáticas", "Instala sozinho as correções de segurança. Melhor deixar ligado."),
    "dnf-automatic": ("Correções automáticas", "Instala sozinho as atualizações no Fedora. Melhor deixar ligado."),
    "pacman-init": ("Chaves dos pacotes", "Prepara as chaves que conferem se um pacote é verdadeiro. Melhor deixar ligado."),
    "reflector": ("Servidores rápidos", "Escolhe os servidores mais rápidos para baixar as atualizações no Arch."),
    "udisks2": ("Pendrives e discos", "Faz pendrives e HDs aparecerem quando você conecta."),
    "upower": ("Bateria e energia", "Informa a carga da bateria."),
    "power-profiles-daemon": ("Modos de energia", "Troca entre economia e desempenho."),
    "thermald": ("Controle de temperatura", "Evita que o processador esquente demais."),
    "polkit": ("Pedidos de senha", "Mostra a janela de senha quando algo precisa de permissão."),
    "dbus": ("Comunicação entre programas", "Os programas usam para conversar entre si."),
    "snapd": ("Programas Snap", "Instala e atualiza os aplicativos Snap."),
    "colord": ("Cores da tela", "Ajusta as cores do monitor e da impressora."),
    "geoclue": ("Localização", "Informa onde você está a programas autorizados."),
    "fwupd": ("Atualização de peças", "Atualiza o programa interno de peças do computador."),
    "openvpn": ("VPN", "Só para quem usa conexão por OpenVPN. Pode desligar se não usa."),
    "docker": ("Docker", "Roda programas em contêineres. Desligue se não usa."),
    "containerd": ("Contêineres", "Usado pelo Docker."),
    "ollama": ("Ollama", "Roda modelos de IA neste computador."),
    "smbd": ("Pastas compartilhadas", "Divide pastas com computadores Windows. Pode desligar se não usa."),
    "nmbd": ("Nome na rede Windows", "Faz este computador aparecer na rede Windows. Pode desligar se não usa."),
    "apache2": ("Servidor de sites Apache", "Só para quem desenvolve sites."),
    "nginx": ("Servidor de sites Nginx", "Só para quem desenvolve sites."),
    "mysql": ("Banco de dados MySQL", "Usado por alguns programas e sites."),
    "postgresql": ("Banco de dados PostgreSQL", "Usado por alguns programas e sites."),
    "touchegg": ("Gestos no touchpad", "Permite usar gestos com três ou mais dedos."),
    "irqbalance": ("Divisão de trabalho", "Reparte tarefas entre os núcleos do processador."),
    "speech-dispatcherd": ("Leitura em voz alta", "Usado por leitores de tela."),
    "saned": ("Scanner pela rede", "Compartilha o scanner. Pode desligar se não usa."),
    "gnome-remote-desktop": ("Tela remota", "Permite controlar este computador de longe. Desligue se não usa."),
    "teamviewerd": ("TeamViewer", "Acesso remoto. Desligue se não usa."),
    "anydesk": ("AnyDesk", "Acesso remoto. Desligue se não usa."),
    "warp-svc": ("Cloudflare WARP", "Conexão protegida da Cloudflare."),
    "lightdm": ("Tela de entrada", "Mostra a tela de senha e abre a área de trabalho."),
    "sddm": ("Tela de entrada", "Mostra a tela de senha e abre a área de trabalho."),
    "dbus-broker": ("Comunicação entre programas", "Os programas usam para conversar entre si."),
    "systemd-timesyncd": ("Hora certa", "Mantém o relógio acertado pela internet."),
    "systemd-resolved": ("Endereços da internet", "Descobre onde fica cada site que você abre."),
    "systemd-networkd": ("Rede do sistema", "Cuida da conexão em alguns sistemas."),
    "rtkit-daemon": ("Som sem falhas", "Dá prioridade ao som para ele não engasgar."),
    "iptables": ("Firewall antigo", "Regras de conexão feitas à mão. Se você nunca mexeu, deixe como está."),
    "ip6tables": ("Firewall antigo (IPv6)", "Regras de conexão feitas à mão. Se você nunca mexeu, deixe como está."),
    "nftables": ("Regras de firewall", "Regras de conexão feitas à mão. Se você nunca mexeu, deixe como está."),
    "lm_sensors": ("Sensores de temperatura", "Permite ver a temperatura das peças do computador."),
    "tailscaled": ("Tailscale", "Liga seus aparelhos em uma rede particular."),
}


@dataclass
class Servico:
    id: str
    descricao: str
    ativado: bool
    rodando: bool
    essencial: bool

    @property
    def curto(self):
        return self.id.removesuffix(".service")

    @property
    def explicado(self):
        return self.curto in EXPLICACOES

    @property
    def nome(self):
        return EXPLICACOES[self.curto][0] if self.explicado else self.descricao

    @property
    def para_que(self):
        return EXPLICACOES[self.curto][1] if self.explicado else "Sem explicação simples. Na dúvida, deixe como está."


def essencial(unidade):
    nome = unidade.removesuffix(".service")
    return nome in ESSENCIAIS or nome.startswith(PREFIXOS)


def interpretar_arquivos(saida):
    """Só os que podem ser ligados e desligados; modelos (nome@) ficam de fora."""
    nomes = []
    for linha in saida.splitlines():
        p = linha.split()
        if len(p) >= 2 and p[1] in ("enabled", "disabled") and NOME.fullmatch(p[0]) and "@." not in p[0]:
            nomes.append(p[0])
    return nomes


def interpretar_detalhes(saida):
    servicos = []
    for bloco in saida.strip().split("\n\n"):
        d = dict(x.split("=", 1) for x in bloco.splitlines() if "=" in x)
        if d.get("LoadState") == "loaded" and d.get("UnitFileState") in ("enabled", "disabled"):
            servicos.append(Servico(d["Id"], d.get("Description") or d["Id"], d["UnitFileState"] == "enabled",
                                    d.get("ActiveState") in ("active", "activating", "reloading"), essencial(d["Id"])))
    return servicos


def detalhes(nomes):
    r = rodar(["systemctl", "show", "-p", "Id,Description,LoadState,ActiveState,UnitFileState", "--", *nomes])
    if r.returncode != 0:
        raise Falha(resumo_erro(r))
    return interpretar_detalhes(r.stdout)


def listar():
    r = rodar(["systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager", "--plain"])
    if r.returncode != 0:
        raise Falha(resumo_erro(r))
    nomes = interpretar_arquivos(r.stdout)
    unicos = {s.id: s for s in detalhes(nomes)} if nomes else {}
    return sorted(unicos.values(), key=lambda s: (not s.explicado, s.essencial, s.nome.casefold()))


def alternar(servico, ligar):
    if servico.essencial or not NOME.fullmatch(servico.id):
        raise Falha("Este serviço é essencial para o sistema.")
    if fontes.base_nixos():
        raise Falha("No NixOS, os serviços se ligam e desligam na configuração do sistema.")
    r = rodar(["pkexec", "/usr/bin/systemctl", "enable" if ligar else "disable", "--now", "--", servico.id], tempo=120)
    if r.returncode == 126:
        raise Cancelado()
    if r.returncode != 0:
        raise Falha(resumo_erro(r))
    novo = next(iter(detalhes([servico.id])), None)
    if novo is None or novo.ativado != ligar:
        raise Falha("O sistema não aceitou a mudança.")
    return novo
