# SPDX-License-Identifier: MIT
"""Dados de exemplo para as fotos de divulgação. Nada aqui vem do computador da pessoa."""

import os
import time

from . import (VERSAO, atualizacoes, backups, config, emuso, espaco, fontes, historico, inicio, instalador, lentidao, limpeza, mapa, metadados, navegadores, nix, novaversao, orfas, processos, repetidos, repositorios,
               servicos, sistema, sobras, triturador, verificacao, vistos)
from .fontes import APPIMAGE, DEB, FLATPAK, LOCAL, SNAP, App

MB, GB = 10**6, 10**9
CASA = "/home/ana"

APPS = [
    App(DEB, "audacity", "Audacity", 94 * MB, "audacity"), App(SNAP, "blender", "Blender", 1100 * MB, "blender"),
    App(DEB, "gnome-calculator", "Calculadora", 3 * MB, "org.gnome.Calculator"), App(DEB, "firefox", "Firefox", 268 * MB, "firefox"),
    App(FLATPAK, "org.gimp.GIMP", "GIMP", 412 * MB, "gimp", "system"), App(FLATPAK, "org.inkscape.Inkscape", "Inkscape", 386 * MB, "inkscape", "system"),
    App(APPIMAGE, CASA + "/AppImages/Krita.AppImage", "Krita", 402 * MB, "krita"), App(DEB, "libreoffice-writer", "LibreOffice Writer", 36 * MB, "libreoffice-writer"),
    App(LOCAL, CASA + "/.local/share/applications/notas.desktop", "Minhas notas", 4 * MB, "accessories-text-editor"),
    App(DEB, "thunderbird", "Thunderbird", 231 * MB, "thunderbird"), App(DEB, "vlc", "VLC", 71 * MB, "vlc"),
]


def _item(nome, detalhe, tamanho, onde):
    return limpeza.Item(nome, detalhe, tamanho, [], onde)


ITENS = {
    "lixeira": [_item("Vídeo antigo.mp4", "Estava em ~/Vídeos", 742 * MB, "~/.local/share/Trash/files/Vídeo antigo.mp4"),
                _item("apresentação-v1.odp", "Estava em ~/Documentos", 38 * MB, "~/.local/share/Trash/files/apresentação-v1.odp"),
                _item("foto tremida.jpg", "Estava em ~/Imagens", 6 * MB, "~/.local/share/Trash/files/foto tremida.jpg")],
    "miniaturas": [_item("large", "", 96 * MB, "~/.cache/thumbnails/large"), _item("normal", "", 31 * MB, "~/.cache/thumbnails/normal")],
    "cache": [_item("mesa_shader_cache", "", 210 * MB, "~/.cache/mesa_shader_cache"), _item("org.gimp.GIMP", "Cache do Flatpak", 84 * MB, "~/.var/app/org.gimp.GIMP/cache")],
    "pacotes": [_item("firefox", "Versão 146.0", 96 * MB, "/var/cache/apt/archives/firefox_146.0_amd64.deb"),
                _item("libreoffice-core", "Versão 25.8.3", 74 * MB, "/var/cache/apt/archives/libreoffice-core_25.8.3_amd64.deb")],
    "sobras": [_item("linux-image-6.8.0-79-generic", "Versão 6.8.0-79", 148 * MB, "")],
    "flatpaks": [_item("GNOME Application Platform", "Versão 48", 1100 * MB, "org.gnome.Platform"), _item("Mesa", "Versão 24.08", 470 * MB, "org.freedesktop.Platform.GL.default")],
    "snaps": [_item("blender", "Versão 4.2, revisão 5011", 350 * MB, "/var/lib/snapd/snaps/blender_5011.snap")],
    "externa": [_item("Aula gravada.mp4", "Estava em /media/ana/PENDRIVE", 890 * MB, "/media/ana/PENDRIVE/.Trash-1000/files/Aula gravada.mp4")],
    "programas": [_item("VLC", "Só a lista de recentes", 2048, "~/.config/vlc")], "terminal": [_item("Terminal (bash)", "", 24576, "~/.bash_history")],
    "falhas": [], "registros": [_item("system@0006.journal", "De 02/12/2026", 128 * MB, "/var/log/journal")],
    "recentes": [_item("Lista de documentos recentes", "Só a lista é apagada", 4096, "~/.local/share/recently-used.xbel")], "atalhos": [],
    "dev_cache": [_item("Python (pip)", "Cache de desenvolvimento (recriável)", 310 * MB, "~/.cache/pip"),
                  _item("Node (npm)", "Cache de desenvolvimento (recriável)", 540 * MB, "~/.npm/_cacache")],
}


def _atualizacoes(_apps=()):
    novo = atualizacoes.Atualizacao
    itens = [novo(DEB, "firefox", "Firefox", "146.0", "146.1", 96 * MB, aplicativo=True, icone="firefox"),
             novo(FLATPAK, "org.gimp.GIMP", "GIMP", "3.0.6", "3.0.8", 118 * MB, aplicativo=True, icone="gimp"),
             novo(DEB, "vlc", "VLC", "3.0.21", "3.0.22", 42 * MB, aplicativo=True, icone="vlc"),
             *(novo(DEB, n, n, "1.0", "1.1", 4 * MB, seguranca=True) for n in ("openssl", "libc6", "curl")),
             *(novo(DEB, f"lib{n}", f"lib{n}", "2.0", "2.1", 3 * MB) for n in "abcdef")]
    return atualizacoes.Busca(itens, [], time.time() - 3600)


def _retrato():
    a = espaco.Arquivo
    return espaco.Retrato(
        240 * GB, 96 * GB,
        [("Vídeos", 48 * GB), ("Imagens", 17 * GB), ("Músicas", 12 * GB), ("Downloads", 14 * GB), ("Outros arquivos seus", 9 * GB),
         ("Sistema e aplicativos", 44 * GB)],
        [("Vídeos", CASA + "/Vídeos", 48 * GB), ("Imagens", CASA + "/Imagens", 17 * GB), ("Downloads", CASA + "/Downloads", 14 * GB)],
        [a(CASA + "/Vídeos/Férias na praia.mp4", 8400 * MB, "~/Vídeos"), a(CASA + "/Downloads/linux.iso", 3600 * MB, "~/Downloads"),
         a(CASA + "/Vídeos/Aniversário.mov", 3100 * MB, "~/Vídeos"), a(CASA + "/Downloads/fotos-celular.zip", 2200 * MB, "~/Downloads"),
         a(CASA + "/Vídeos/Show de fim de ano.mp4", 1400 * MB, "~/Vídeos")], [])


def _item(pasta, nome, n, aviso=mapa.CONFIRA, motivo="", meses=5):
    caminho = f"{CASA}/{pasta}/{nome}"
    e_pasta = "." not in nome
    if not motivo:
        motivo = mapa.avaliar(caminho, e_pasta)[1]
    return mapa.Item(nome, caminho, n, e_pasta, aviso, motivo, time.time() - meses * 31 * 86400)


def _que_podem_sair(_certezas=None):
    ja_tem = "É o instalador de um programa que você já tem. Se precisar de novo, é só baixar."
    return [_item("Vídeos", "Férias na praia (cópia).mp4", 8400 * MB, mapa.PODE, "É igualzinho a “Férias na praia.mp4”, que continua na mesma pasta."),
            _item("Downloads", "blender.deb", 620 * MB, mapa.PODE, ja_tem), _item("Downloads", "gimp.deb", 480 * MB, mapa.PODE, ja_tem),
            _item("Downloads", "krita.deb", 430 * MB, mapa.PODE, ja_tem)]


def _parte(nome, total, _certezas=None):
    if nome == mapa.SISTEMA:
        apps = "Apagar por aqui quebraria os programas. Para tirar um deles, use a tela Aplicativos, que faz backup antes."
        return [mapa.Item(n, "", t, True, mapa.NAO, m, destino=d) for n, t, m, d in (
            ("Sistema e programas", 21 * GB, "É o próprio Linux e as peças que os programas usam. Sem isso, o computador não liga.", "apps"),
            ("Aplicativos Flatpak", 12 * GB, apps, "apps"), ("Outras partes do sistema", 5 * GB, "Registros, bancos de dados e arquivos que o sistema mantém "
             "sozinho. O que dá para limpar com segurança aparece na tela Limpeza.", "limpeza"),
            ("Memória de reserva", 4 * GB, "O computador usa este espaço quando a memória enche.", ""), ("Programas instalados à parte", 2 * GB, apps, "apps"))]
    if nome == "Vídeos":
        return [_item(nome, "Filmes", 14200 * MB), _item(nome, "Férias na praia.mp4", 8400 * MB, meses=6), _que_podem_sair()[0], _item(nome, "Gravações de tela", 7800 * MB),
                mapa.Item("Itens menores", f"{CASA}/{nome}", 4700 * MB, True, mapa.CONFIRA, "São 37 itens pequenos somados. Abra a pasta para ver um por um."),
                _item(nome, "Aniversário.mov", 3100 * MB), _item(nome, "Show de fim de ano.mp4", 1400 * MB)]
    if nome == "Downloads":
        return [_item(nome, "linux.iso", 3600 * MB), _item(nome, "fotos-celular.zip", 2200 * MB), *_que_podem_sair()[1:], _item(nome, "Trabalho", 900 * MB)]
    return [_item(nome, "Família", total // 2), _item(nome, "Antigos", total // 3), _item(nome, "Diversos", total // 6)]


def _navegadores():
    n = navegadores.Navegador
    return [n("Firefox", ("firefox",), True, "/exemplo/firefox", [], ()), n("Brave", ("brave-browser",), False, "/exemplo/brave", [], ())]


def _processos(_leitor):
    g = processos.Grupo
    dados = [("Firefox", "firefox", 14, 1900, .06), ("Blender", "blender", 2, 1240, .21), ("GIMP", "gimp", 3, 610, .02), ("LibreOffice Writer", "libreoffice-writer", 2, 288, .01),
             ("VLC", "vlc", 1, 164, .03), ("Arquivos", "org.gnome.Nautilus", 1, 97, 0), ("Calendário", "org.gnome.Calendar", 1, 42, 0), ("Terminal", "org.gnome.Terminal", 2, 31, 0)]
    return [g(n, n, i, [(0, 0)] * q, m * MB, {}, c) for n, i, q, m, c in dados]


def _servicos():
    ligados = {"cups": 1, "bluetooth": 1, "avahi-daemon": 1, "brltty": 0, "ModemManager": 0, "unattended-upgrades": 1, "ssh": 0, "cron": 1,
               "NetworkManager": 1, "accounts-daemon": 1, "udisks2": 1}
    itens = [servicos.Servico(n + ".service", n, bool(v), bool(v), servicos.essencial(n + ".service")) for n, v in ligados.items()]
    return sorted(itens, key=lambda s: (s.essencial, s.nome.casefold()))


def _repositorios():
    r = repositorios.Repositorio
    return [r("", 0, "Brave browser", "brave-browser-apt-release.s3.brave.com", "stable", True, False, ""),
            r("", 0, "Vscode", "packages.microsoft.com", "stable", False, False, ""),
            r("", 0, "Ubuntu", "archive.ubuntu.com, security.ubuntu.com", "noble, noble-updates, noble-security", True, True, ""),
            r("", 0, "Zorin OS", "packages.zorinos.com", "noble", True, True, "")]


def _inicio():
    i = inicio.Item
    return [i("a", "", "Área de transferência", "Guarda o histórico do que você copia", True), i("b", "", "Backup automático", "Copia sua pasta pessoal toda noite", True),
            i("c", "", "Cliente de e-mail", "Abre minimizado na bandeja", False), i("d", "", "Sincronização de arquivos", "Mantém a pasta da nuvem atualizada", True)]


def _medir(_medidor):
    return {"cpu": .18, "memoria": (int(6.1 * 1024**3), int(15.5 * 1024**3)), "disco": (144 * GB, 240 * GB), "recebendo": 1.2 * MB,
            "enviando": 84_000, "recebido": 6.3 * GB, "enviado": 376 * MB, "ligado": "3 h 12 min"}


def _backups():
    krita = next(a for a in APPS if a.nome == "Krita")
    return [backups.Backup("/exemplo/krita", krita, time.time() - 90000, "5.2", 402 * MB, {})]


def _historico(_guardados=()):
    e, h = historico.Entrada, historico
    base = time.mktime((*time.localtime()[:3], 15, 20, 0, 0, 0, -1))  # hora fixa, para a data não virar no meio
    return [e(base, h.LIMPEZA, "Liberou 1,1 GB", "Lixeira, Miniaturas, Pacotes baixados"),
            e(base - 300, h.ATUALIZACAO, "Atualizou 12 itens", "", ["Firefox: 146.0 → 146.1", "GIMP: 3.0.6 → 3.0.8", "VLC: 3.0.21 → 3.0.22"]),
            e(base - 90000, h.REMOCAO, "Removeu Krita", "Com backup", backup="krita", estado="guardado"),
            e(base - 91000, h.LIXEIRA, "Mandou 4 cópias para a lixeira", "212 MB em arquivos repetidos"),
            e(base - 92000, h.PRIVACIDADE, "Apagou rastros do Firefox", "Histórico, Cookies"),
            e(base - 260000, h.RESTAURACAO, "Restaurou Audacity", "A partir do backup"),
            e(base - 261000, h.REMOCAO, "Removeu Audacity", "Com backup", backup="audacity", estado="restaurado")]


def grupos_repetidos():
    c, agora = repetidos.Copia, time.time()
    return [repetidos.Grupo(412 * MB, [c(CASA + "/Vídeos/Formatura.mp4", agora - 9 * 10**7), c(CASA + "/Downloads/Formatura (1).mp4", agora - 10**7)]),
            repetidos.Grupo(18 * MB, [c(CASA + "/Documentos/Apostila.pdf", agora - 5 * 10**7), c(CASA + "/Downloads/Apostila.pdf", agora - 4 * 10**7)]),
            repetidos.Grupo(6 * MB, [c(CASA + "/Imagens/Praia.jpg", agora - 8 * 10**7), c(CASA + "/Imagens/Celular/IMG_2041.jpg", agora - 7 * 10**7),
                                     c(CASA + "/Downloads/Praia.jpg", agora - 6 * 10**7)])]


def _em_downloads():
    d = CASA + "/Downloads/"
    return [(d + "estudio-de-som.zip", "Tem um instalador dentro", instalador.VER), (d + "Player-x86_64.AppImage", "AppImage. Funciona em qualquer Linux", instalador.VER),
            (d + "editor-3.2.rpm", "Feito para Fedora e parecidos. Não serve neste computador", instalador.POR_QUE)]


def para_instalar():
    a = instalador.Arquivo(CASA + "/Downloads/estudio-de-som_3.4_amd64.deb", fontes.DEB, "Estúdio de Som", "estudio-de-som", "3.4", "Gravar e editar músicas",
                           "https://exemplo.org", "amd64", 52 * MB, 148 * MB, veio_de=CASA + "/Downloads/estudio-de-som.zip")
    return a, instalador.Plano(["estudio-de-som", "libsndfile1", "libflac12", "libmp3lame0"])


def lentidao_exemplo():
    grupos = [processos.Grupo("Blender", "Blender", "blender", [(0, 0)], 1240 * MB, {}, .62), processos.Grupo("Firefox", "Firefox", "firefox", [(0, 0)], 6200 * MB, {}, .06)]
    return lentidao.avaliar(lentidao.Leitura(.7, grupos, (int(9.2 * 1024**3), int(15.5 * 1024**3)), (0, 0), (96 * GB, 240 * GB), 0, False, 8, 0))


def dados_escondidos(tela):
    """Preenche a aba com arquivos inventados."""
    m = metadados
    tela.abrir_aba("dados")
    tela.dados.olhadas = [
        m.Olhada(CASA + "/Imagens/Praia.jpg", [(m.LUGAR, "Lugar da foto", "-22.98470, -43.19860"), (m.APARELHO, "Modelo do celular ou câmera", "edge 50 fusion"),
                                               (m.QUANDO, "Tirada em", "14/11/2026 às 16:20")]),
        m.Olhada(CASA + "/Documentos/Currículo.docx", [(m.PESSOA, "Nome de quem fez", "Ana Souza"), (m.QUANDO, "Criado em", "03/12/2026 às 09:12")]),
        m.Olhada(CASA + "/Imagens/Desenho.png")]
    tela.dados.feitas = {}
    tela.dados.mostrar()
    tela.dados.lista.get_row_at_index(0).set_expanded(True)


def _em_uso(_olheiro):
    u, c = emuso.Uso, emuso.Conectado
    return emuso.Retrato([u("firefox", "Firefox", "firefox")], [u("firefox", "Firefox", "firefox")],
                         [c("firefox", "Firefox", "firefox", [("203.0.113.20", 443, 8), ("203.0.113.41", 3478, 2)]),
                          c("steam", "Steam", "steam", [("198.51.100.7", 443, 3)]), c("thunderbird", "Thunderbird", "thunderbird", [("192.0.2.14", 993, 2)])])


SOBRAS = [sobras.Sobra("Configurações", "~/.config/vlc", 180_000), sobras.Sobra("Dados", "~/.local/share/vlc", 12 * MB), sobras.Sobra("Cache", "~/.cache/vlc", 34 * MB)]


def _orfas():
    agora, o = time.time(), orfas.Orfa
    return [o(FLATPAK, "com.heroicgameslauncher.hgl", "Heroic", ["~/.var/app/com.heroicgameslauncher.hgl"], 2300 * MB, agora - 96 * 86400, 0.0, "Pode ter jogos e partidas salvas"),
            o(FLATPAK, "com.spotify.Client", "Spotify", ["~/.var/app/com.spotify.Client"], 640 * MB, agora - 41 * 86400),
            o(FLATPAK, "org.kde.kdenlive", "Kdenlive", ["~/.var/app/org.kde.kdenlive"], 18 * MB, agora - 150 * 86400),
            o(orfas.SISTEMA, "obs-studio", "Obs studio", ["~/.config/obs-studio"], 74 * MB, agora - 70 * 86400, agora - 62 * 86400, "", ["Configurações"]),
            o(orfas.SISTEMA, "transmission", "Transmission", ["~/.config/transmission", "~/.cache/transmission"], 3 * MB, agora - 30 * 86400, agora - 29 * 86400, "",
              ["Configurações", "Cache"])]


def ativar(telas_sistema=None):
    """Troca as leituras do computador por exemplos, só neste processo."""
    v = verificacao
    # As fotos saem iguais em qualquer computador, até em um que o Faxina recusaria.
    fontes.suportado, nix.base = lambda: True, lambda: False
    for i, app in enumerate(APPS):
        app.instalado_em = time.time() - (i * 37 % 11 + 1) * 5 * 86400
        app.novo_desde = app.instalado_em = time.time() - 2 * 86400 if app.nome in ("Blender", "Krita") else app.instalado_em
        app.novo_desde *= app.nome in ("Blender", "Krita")
    fontes.listar_tudo = lambda: (list(APPS), [])
    vistos.marcar = lambda apps, erros: (apps, erros)
    orfas.procurar = _orfas
    limpeza.itens = lambda cat: list(ITENS[cat])
    limpeza.disponivel = lambda cat: cat in ITENS
    limpeza.cache_que_fica = lambda: [_item("editor", "O programa “Editor” precisa desta pasta para abrir", 412 * MB, "~/.cache/editor")]
    atualizacoes.procurar = _atualizacoes
    novaversao.lembrada, novaversao.esta_na_hora, novaversao.sozinho = lambda: (VERSAO, time.time() - 3600), lambda: False, lambda: True
    espaco.retratar = _retrato
    mapa.abrir_parte, mapa.pode_sair = _parte, _que_podem_sair
    mapa.olhar = lambda caminho, *_: _parte(os.path.basename(caminho), 6 * GB)
    instalador.em_downloads = _em_downloads
    mapa.guardar, mapa.lembrar = lambda _retrato: None, lambda: None
    repetidos.procurar = lambda *_, **__: grupos_repetidos()
    navegadores.listar, navegadores.aberto = _navegadores, lambda nav: nav.nome == "Firefox"
    config.cookies_mantidos = lambda: ["google.com", "github.com"]
    navegadores.sites_com_cookies = lambda _navs: [("google.com", 412), ("youtube.com", 230), ("github.com", 96), ("wikipedia.org", 54), ("uol.com.br", 31), ("anuncios.example", 0)]
    navegadores.contar = lambda nav, _mantidos=(): {"historico": 1284, "cookies": 312, "formularios": 47} if nav.nome == "Firefox" else {"historico": 86, "cookies": 40, "formularios": 0}
    processos.Leitor.ler = _processos
    emuso.Olheiro.olhar = _em_uso
    triturador.garantia = lambda _c: triturador.MEDIA
    backups.listar, historico.listar = _backups, _historico
    inicio.listar = lambda *_: _inicio()
    v.rapidas = lambda: [v.espaco(96 * GB, 240 * GB), v.Resultado("disco", v.BOM, "Disco saudável", "Nenhum sinal de defeito"), v.memoria(39, 100)]
    original = sistema.Medidor.__init__

    def novo(medidor):
        original(medidor)
        medidor.nome_cpu, medidor.nucleos, medidor.sistema, medidor.kernel = "Intel Core i5", 4, "Zorin OS 18", "6.8"
    sistema.Medidor.__init__, sistema.Medidor.medir = novo, _medir
    if telas_sistema:
        telas_sistema.Servicos.ler = staticmethod(_servicos)
        telas_sistema.Repositorios.ler = staticmethod(_repositorios)
