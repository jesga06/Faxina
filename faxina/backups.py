# SPDX-License-Identifier: MIT
"""Guarda uma cópia do aplicativo antes de remover e restaura depois. Não depende do GTK."""

import glob
import hashlib
import json
import os
import re
import shutil
import stat
import tarfile
import time
from dataclasses import dataclass
from urllib.parse import quote

from . import arch, fontes, nix
from .fontes import APPIMAGE, DEB, FLATPAK, LOCAL, PACMAN, RPM, SNAP, App, Cancelado, Falha, resumo_erro, rodar
from .sobras import CACHE, SERVICO

MANIFESTO = "manifesto.json"
VOLTOU = ".voltou"  # o aplicativo já foi reinstalado, mas faltou devolver as configurações
PACOTE = re.compile(r"[a-z0-9][a-z0-9.+-]*(:[a-z0-9-]+)?")
PACOTE_RPM = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")

# Texto fixo: $1 são os pacotes que estavam marcados como automáticos, o resto são os arquivos .deb.
INSTALAR_DEB = """set -e
trap '' PIPE; export DEBIAN_FRONTEND=noninteractive
autos=$1; shift
/usr/bin/apt-get -o DPkg::Lock::Timeout=30 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold install -y --allow-downgrades --no-remove -- "$@"
[ -z "$autos" ] || /usr/bin/apt-mark auto $autos
"""
INSTALAR_RPM = """set -e
trap '' PIPE
exec /usr/bin/dnf5 install -y -- "$@"
"""


@dataclass
class Backup:
    pasta: str
    app: App
    quando: float
    versao: str
    tamanho: int
    dados: dict

    @property
    def baixa_de_novo(self):
        """Vem da loja ao restaurar? O Flatpak que veio de um arquivo não: a cópia inteira está no backup."""
        return self.app.tipo in (FLATPAK, SNAP) and not self.dados.get("arquivo")


def raiz():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "faxina", "backups")


def sha256(caminho):
    with open(caminho, "rb") as arq:
        return hashlib.file_digest(arq, "sha256").hexdigest()


def peso(caminho):
    from . import limpeza
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None or limpeza._e_remoto_em(caminho, montagens):
        return 0
    if os.path.islink(caminho) or not os.path.isdir(caminho):
        return os.lstat(caminho).st_size if os.path.lexists(caminho) else 0
    total = 0
    for p, subpastas, arqs in os.walk(caminho):
        subpastas[:] = [s for s in subpastas if not limpeza._e_remoto_em(os.path.join(p, s), montagens)]
        for n in arqs:
            arq = os.path.join(p, n)
            if limpeza._e_remoto_em(arq, montagens):
                continue
            try:
                total += os.lstat(arq).st_size
            except OSError:
                pass
    return total


def conferir_espaco(pasta, preciso):
    if shutil.disk_usage(pasta).free < preciso * 1.1 + 200 * 10**6:
        raise Falha("Não há espaço livre suficiente para o backup.")


# ---------- criar ----------

def copiar(origem, destino):
    """Usa um link físico quando dá, que não ocupa espaço a mais."""
    try:
        if os.path.islink(origem):
            raise OSError
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def _ler_regular_seguro(caminho):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(caminho, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            return None
        return os.fdopen(fd, "rb")
    except Exception:
        os.close(fd)
        raise


def _parar(erro):
    """Pasta que não dá para ler para o backup: pela metade, ele só pareceria completo."""
    if not isinstance(erro, FileNotFoundError):
        raise erro


def guardar_pasta(pasta, destino, ignorar=()):
    """Compacta uma pasta de dados. `ignorar` são subpastas de primeiro nível."""
    from . import limpeza
    montagens = limpeza._ler_montagens_ou_none()
    pasta = os.path.normpath(os.path.abspath(pasta))
    if montagens is None or limpeza._e_remoto_em(pasta, montagens) or limpeza._e_remoto_em(destino, montagens):
        raise Falha("Esta pasta está em uma montagem remota ou não foi possível verificar as montagens.")
    base = os.path.basename(pasta)
    pai = os.path.dirname(pasta)
    with tarfile.open(destino, "w:gz", compresslevel=3) as tar:
        raiz_info = tar.gettarinfo(pasta, arcname=base)
        if raiz_info is not None:
            tar.addfile(raiz_info)
        if os.path.islink(pasta):
            return
        for p, subpastas, arqs in os.walk(pasta, onerror=_parar):
            rel_p = os.path.relpath(p, pasta)
            em_topo = rel_p == "."
            subpastas[:] = sorted(
                s for s in subpastas
                if not (em_topo and s in ignorar)
                and not limpeza._e_remoto_em(os.path.join(p, s), montagens)
            )
            for s in subpastas:
                full_s = os.path.join(p, s)
                arc_s = os.path.relpath(full_s, pai)
                info_s = tar.gettarinfo(full_s, arcname=arc_s)
                if info_s is not None:
                    tar.addfile(info_s)
            for n in sorted(arqs):
                if em_topo and n in ignorar:
                    continue
                full_a = os.path.join(p, n)
                if limpeza._e_remoto_em(full_a, montagens):
                    continue
                arc_a = os.path.relpath(full_a, pai)
                info = tar.gettarinfo(full_a, arcname=arc_a)
                if info is None:
                    continue
                if info.isreg():
                    try:
                        arq = _ler_regular_seguro(full_a)
                    except FileNotFoundError:
                        continue  # sumiu no meio do caminho
                    if arq is None:
                        continue
                    with arq:
                        info.size = os.fstat(arq.fileno()).st_size
                        tar.addfile(info, arq)
                else:
                    tar.addfile(info)


def criar_deb(app, outros, pasta, cache="/var/cache/apt/archives"):
    r = rodar(["dpkg-query", "-W", "-f=${binary:Package}\t${Version}\t${Architecture}\n", app.id, *outros])
    if r.returncode != 0:
        raise Falha(resumo_erro(r))
    pacotes = [linha.split("\t") for linha in r.stdout.splitlines()]
    faltam = []
    for nome, versao, arq in pacotes:
        arquivo = f"{nome.split(':')[0]}_{quote(versao, safe='+~.-')}_{arq}.deb".replace("%3A", "%3a")
        if os.path.isfile(f"{cache}/{arquivo}"):
            shutil.copy2(f"{cache}/{arquivo}", pasta)
            continue
        antes = set(os.listdir(pasta))
        rodar(["apt-get", "download", f"{nome}={versao}"], tempo=900, pasta=pasta)
        if set(os.listdir(pasta)) == antes and shutil.which("dpkg-repack"):
            rodar(["dpkg-repack", nome], tempo=900, pasta=pasta)
        if set(os.listdir(pasta)) == antes:
            faltam.append(nome.split(":")[0])
    if faltam:
        raise Falha("Não consegui baixar uma cópia de: " + ", ".join(faltam[:5])
                    + ". Confira a internet. Programas instalados por um .deb avulso podem não estar em nenhum repositório.")
    r = rodar(["apt-mark", "showauto", *(p[0] for p in pacotes)])
    principal = next((v for n, v, _ in pacotes if n.split(":")[0] == app.id.split(":")[0]), "")
    return {"versao": principal, "automaticos": [x for x in r.stdout.split() if PACOTE.fullmatch(x)]}


def criar_rpm(app, outros, pasta, cache="/var/cache/libdnf5"):
    alvos = [app.id, *outros]
    if any(not PACOTE_RPM.fullmatch(x) for x in alvos):
        raise Falha("Nome de pacote RPM inválido para backup.")
    r = rodar(["rpm", "-q", "--qf", "%{NAME}\t%{EPOCHNUM}\t%{VERSION}\t%{RELEASE}\t%{ARCH}\n", "--", *alvos])
    if r.returncode != 0:
        raise Falha(resumo_erro(r))
    pacotes = [linha.split("\t") for linha in r.stdout.splitlines()]
    pacotes = [p for p in pacotes if len(p) == 5 and all(p)]
    cache_real = os.path.realpath(cache)
    faltam, principal = [], ""
    for nome, epoch, versao, release, arq in pacotes:
        if nome == app.id:
            principal = f"{epoch}:{versao}-{release}" if epoch != "0" else f"{versao}-{release}"
        arquivo = f"{nome}-{versao}-{release}.{arq}.rpm"
        if os.path.basename(arquivo) != arquivo or ".." in arquivo or "/" in arquivo or "\x00" in arquivo:
            faltam.append(nome)
            continue
        padrao = f"{glob.escape(cache)}/*/packages/{glob.escape(arquivo)}"
        achados = [
            c for c in glob.glob(padrao)
            if not os.path.islink(c) and os.path.isfile(c)
            and os.path.realpath(c).startswith(cache_real + os.sep)
        ]
        if achados:
            shutil.copy2(achados[0], pasta)
            continue
        antes = set(os.listdir(pasta))
        spec = f"{nome}-{versao}-{release}.{arq}"
        dl = rodar(["dnf5", "download", f"--destdir={pasta}", "--", spec], tempo=900)
        novos = set(os.listdir(pasta)) - antes
        rpms_novos = [n for n in novos if n.endswith(".rpm") and not os.path.islink(os.path.join(pasta, n))]
        if dl.returncode != 0 or not rpms_novos:
            for n in novos:
                try:
                    os.unlink(os.path.join(pasta, n))
                except OSError:
                    pass
            faltam.append(nome)
    if faltam:
        raise Falha("Não consegui baixar uma cópia de: " + ", ".join(faltam[:5])
                    + ". No Fedora, versões antigas costumam sair dos repositórios após atualizações.")
    return {"versao": principal}


SOLTO = "programa.flatpak"


def escopo_flatpak(escopo):
    return f"--{escopo}" if escopo in ("user", "system") else f"--installation={escopo}"


def sem_loja(e, origem):
    """O programa veio de um arquivo .flatpak? Aí a origem existe só no nome, sem endereço para baixar de novo."""
    r = rodar(["flatpak", "remotes", e, "--show-disabled", "--columns=name,url"])
    if r.returncode != 0:
        raise Falha("Não consegui descobrir de onde este Flatpak veio.")
    enderecos = {c[0].strip(): "".join(c[1:]).strip() for c in (linha.split("\t") for linha in r.stdout.splitlines()) if c[0].strip()}
    return enderecos.get(origem, "") in ("", "-")


def criar_flatpak(app, pasta, apagar_dados):
    e = escopo_flatpak(app.escopo)
    ref = rodar(["flatpak", "info", e, "--show-ref", app.id])
    origem = rodar(["flatpak", "info", e, "--show-origin", app.id])
    if ref.returncode or origem.returncode or not origem.stdout.strip():
        raise Falha("Não consegui descobrir de onde este Flatpak veio.")
    # Sem apagar os dados, a pasta fica no lugar e não precisa de cópia.
    dados = os.path.expanduser(f"~/.var/app/{app.id}")
    if apagar_dados and os.path.isdir(dados):
        conferir_espaco(pasta, peso(dados))
        guardar_pasta(dados, f"{pasta}/dados.tar.gz", ignorar=("cache",))
    guardado = {"ref": ref.stdout.strip(), "origem": origem.stdout.strip()}
    if sem_loja(e, guardado["origem"]):
        if app.escopo not in ("user", "system"):
            raise Falha("Este Flatpak veio de um arquivo, e está em um lugar que o Faxina não sabe copiar.")
        conferir_espaco(pasta, app.tamanho)
        repositorio = "/var/lib/flatpak/repo" if app.escopo == "system" else os.path.expanduser("~/.local/share/flatpak/repo")
        r = rodar(["flatpak", "build-bundle", "--runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo", repositorio, os.path.join(pasta, SOLTO),
                   app.id, guardado["ref"].rsplit("/", 1)[-1]], tempo=None)
        if r.returncode != 0:
            raise Falha("Este Flatpak veio de um arquivo, e não consegui guardar uma cópia dele. " + resumo_erro(r))
        guardado["arquivo"] = SOLTO
    return guardado


def criar_snap(app, pasta):
    r = rodar(["snap", "list", app.id])
    campos = r.stdout.splitlines()[1].split() if r.returncode == 0 and len(r.stdout.splitlines()) > 1 else []
    if len(campos) < 6:
        raise Falha("Não consegui ler as informações deste Snap.")
    if campos[2].startswith("x"):
        raise Falha("Este Snap veio de um arquivo, então a loja não teria como trazer ele de volta. Guarde o arquivo .snap se quiser instalar de novo.")
    dados = os.path.expanduser(f"~/snap/{app.id}")
    if os.path.isdir(dados):
        conferir_espaco(pasta, peso(dados))
        guardar_pasta(dados, f"{pasta}/dados.tar.gz")
    return {"versao": campos[1], "canal": campos[3].replace("…", ""), "classico": "classic" in campos[5].split(",")}


def criar_appimage(app, pasta):
    conferir_espaco(pasta, app.tamanho)
    arquivos = []
    for n, origem in enumerate([app.id, *app.atalhos]):
        nome = f"{n}-{os.path.basename(origem)}"
        copiar(origem, os.path.join(pasta, nome))
        arquivos.append([nome, origem])
    return {"arquivos": arquivos}


def guardar_sobras(sobras, pasta):
    """Guarda configurações e dados escolhidos. Cache não entra: o programa recria."""
    from . import limpeza
    casa = os.path.abspath(os.path.expanduser("~"))
    montagens = limpeza._ler_montagens_ou_none()
    if montagens is None:
        raise Falha("Não foi possível verificar as montagens do sistema.")
    if limpeza._e_remoto_em(pasta, montagens):
        raise Falha("A pasta dos backups está em uma pasta de rede ou na nuvem.")
    entram = []
    vistas = []
    for s in sorted(sobras, key=lambda x: (len(os.path.abspath(x.caminho)), os.path.abspath(x.caminho))):
        if s.tipo == CACHE or limpeza._e_remoto_em(s.caminho, montagens):
            continue
        cam = os.path.normpath(os.path.abspath(s.caminho))
        rel = os.path.relpath(cam, casa)
        if rel in (".", "..") or rel.startswith(".." + os.sep) or os.path.isabs(rel):
            continue
        if any(cam == v or cam.startswith(v + os.sep) for v in vistas):
            continue
        vistas.append(cam)
        entram.append((s, cam))
    if not entram:
        return []
    conferir_espaco(pasta, sum(s.tamanho for s, _ in entram))
    with tarfile.open(f"{pasta}/sobras.tar.gz", "w:gz", compresslevel=3) as tar:
        for s, cam in entram:
            if os.path.isdir(cam) and not os.path.islink(cam):
                for p, subpastas, arqs in os.walk(cam, onerror=_parar):
                    arc_p = os.path.relpath(p, casa)
                    info_p = tar.gettarinfo(p, arcname=arc_p)
                    if info_p is not None:
                        tar.addfile(info_p)
                    manter = []
                    for d in sorted(subpastas):
                        full_d = os.path.join(p, d)
                        if limpeza._e_remoto_em(full_d, montagens):
                            continue
                        if os.path.islink(full_d):
                            info_d = tar.gettarinfo(full_d, arcname=os.path.relpath(full_d, casa))
                            if info_d is not None:
                                tar.addfile(info_d)
                            continue
                        manter.append(d)
                    subpastas[:] = manter
                    for n in arqs:
                        full = os.path.join(p, n)
                        if limpeza._e_remoto_em(full, montagens):
                            continue
                        info = tar.gettarinfo(full, arcname=os.path.relpath(full, casa))
                        if info is None:
                            continue
                        if info.isreg():
                            try:
                                arq = _ler_regular_seguro(full)
                            except FileNotFoundError:
                                continue  # sumiu no meio do caminho
                            if arq is None:
                                continue
                            with arq:
                                info.size = os.fstat(arq.fileno()).st_size
                                tar.addfile(info, arq)
                        else:
                            tar.addfile(info)
            else:
                tar.add(cam, arcname=os.path.relpath(cam, casa), recursive=False)
    return [{"caminho": os.path.relpath(cam, casa), "servico": s.tipo == SERVICO, "ativo": s.ativo} for s, cam in entram]


def criar(app, outros=(), apagar_dados=False, sobras=()):
    """Faz o backup inteiro ou nenhum: se algo faltar, não sobra pasta pela metade."""
    base = raiz()
    os.makedirs(base, mode=0o700, exist_ok=True)
    nome = time.strftime("%Y%m%d-%H%M%S-") + re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(app.id))[:80]
    parcial, final = os.path.join(base, ".parcial-" + nome), os.path.join(base, nome)
    os.mkdir(parcial, 0o700)
    try:
        if app.tipo == DEB:
            conferir_espaco(parcial, app.tamanho)
            dados = criar_deb(app, list(outros), parcial)
        elif app.tipo == RPM:
            conferir_espaco(parcial, app.tamanho)
            dados = criar_rpm(app, list(outros), parcial)
        elif app.tipo == PACMAN:
            conferir_espaco(parcial, app.tamanho)
            dados = arch.guardar(app, list(outros), parcial)
        elif app.tipo == FLATPAK:
            dados = criar_flatpak(app, parcial, apagar_dados)
        elif app.tipo == SNAP:
            dados = criar_snap(app, parcial)
        else:
            dados = criar_appimage(app, parcial)
        dados["sobras"] = guardar_sobras(sobras, parcial)
        dados["somas"] = {n: sha256(os.path.join(parcial, n)) for n in sorted(os.listdir(parcial))}
        tudo = {"formato": 1, "quando": time.time(), "tipo": app.tipo, "id": app.id, "nome": app.nome, "icone": app.icone,
                "escopo": app.escopo, "atalhos": app.atalhos, "tamanho_app": app.tamanho, "dados": dados}
        with open(os.path.join(parcial, MANIFESTO), "w", encoding="utf-8") as arq:
            json.dump(tudo, arq, ensure_ascii=False, indent=1)
        os.rename(parcial, final)
    except (OSError, tarfile.TarError) as e:
        raise Falha(f"O backup não foi concluído: {e}") from e
    finally:
        shutil.rmtree(parcial, ignore_errors=True)
    return ler(final)


# ---------- listar e apagar ----------

def ler(pasta):
    with open(os.path.join(pasta, MANIFESTO), encoding="utf-8") as arq:
        m = json.load(arq)
    app = App(m["tipo"], m["id"], m["nome"], m["tamanho_app"], m["icone"], m["escopo"], m["atalhos"])
    return Backup(pasta, app, m["quando"], m["dados"].get("versao", ""), peso(pasta), m["dados"])


def listar():
    achados = []
    try:
        nomes = os.listdir(raiz())
    except OSError:
        return []
    for nome in nomes:
        if not nome.startswith("."):
            try:
                achados.append(ler(os.path.join(raiz(), nome)))
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return sorted(achados, key=lambda b: -b.quando)


def descartar(backup):
    if os.path.dirname(backup.pasta) == raiz():
        shutil.rmtree(backup.pasta, ignore_errors=True)


# ---------- restaurar ----------

def conferir(backup):
    for nome, soma in backup.dados["somas"].items():
        caminho = os.path.join(backup.pasta, nome)
        if "/" in nome or not os.path.isfile(caminho) or sha256(caminho) != soma:
            raise Falha("O backup está incompleto ou foi alterado.")


def devolver_dados(backup, destino):
    """Põe os dados de volta. Se já houver uma pasta nova, ela é mantida com outro nome."""
    pacote = os.path.join(backup.pasta, "dados.tar.gz")
    if not os.path.isfile(pacote):
        return
    if os.path.lexists(destino):
        os.rename(destino, destino + time.strftime(".antes-%Y%m%d-%H%M%S"))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with tarfile.open(pacote) as tar:
        tar.extractall(os.path.dirname(destino), filter="tar")


def devolver_sobras(backup):
    guardadas = backup.dados.get("sobras", [])
    if not guardadas:
        return
    casa = os.path.expanduser("~")
    for s in guardadas:
        destino = os.path.join(casa, s["caminho"])
        if os.path.lexists(destino):
            os.rename(destino, destino + time.strftime(".antes-%Y%m%d-%H%M%S"))
    with tarfile.open(os.path.join(backup.pasta, "sobras.tar.gz")) as tar:
        tar.extractall(casa, filter="tar")
    servicos = [s for s in guardadas if s["servico"]]
    if servicos:
        rodar(["systemctl", "--user", "daemon-reload"])
        for s in servicos:
            if s["ativo"]:
                rodar(["systemctl", "--user", "enable", "--now", "--", os.path.basename(s["caminho"])])


def executar(comando, com_senha):
    r = rodar(comando, tempo=None)
    if com_senha and r.returncode == 126:
        raise Cancelado()
    if r.returncode != 0:
        raise Falha(resumo_erro(r))


def reinstalar(backup, elevar):
    app, dados = backup.app, backup.dados
    if app.tipo == DEB:
        debs = [os.path.join(backup.pasta, n) for n in dados["somas"] if n.endswith(".deb")]
        autos = " ".join(x for x in dados["automaticos"] if PACOTE.fullmatch(x))
        executar([*elevar, "/bin/sh", "-c", INSTALAR_DEB, "faxina", autos, *debs], True)
    elif app.tipo == RPM:
        rpms = [os.path.join(backup.pasta, n) for n in dados["somas"] if n.endswith(".rpm")]
        if not rpms:
            raise Falha("O backup não tem nenhum pacote .rpm para reinstalar.")
        executar([*elevar, "/bin/sh", "-c", INSTALAR_RPM, "faxina", *rpms], True)
    elif app.tipo == PACMAN:
        pacotes = [os.path.join(backup.pasta, n) for n in dados["somas"] if arch.FIM_DE_PACOTE.search(n) and not n.endswith(".sig")]
        if not pacotes:
            raise Falha("O backup não tem nenhum pacote para reinstalar.")
        autos = " ".join(x for x in dados["automaticos"] if arch.NOME.fullmatch(x))
        executar([*elevar, "/bin/sh", "-c", arch.INSTALAR, "faxina", autos, *pacotes], True)
    elif app.tipo == FLATPAK and dados.get("arquivo"):
        from . import instalador  # ele usa coisas daqui
        arquivo = os.path.join(backup.pasta, SOLTO)
        if app.escopo == "user":
            executar(["flatpak", "install", "-y", "--noninteractive", "--user", "--bundle", arquivo], False)
        else:
            executar([*elevar, "/bin/sh", "-c", nix.aqui(instalador.INSTALAR_FLATPAK), "faxina", arquivo, dados["somas"][SOLTO]], True)
    elif app.tipo == FLATPAK:
        executar(["flatpak", "install", "-y", "--noninteractive", escopo_flatpak(app.escopo), dados["origem"], dados["ref"]], False)
    elif app.tipo == SNAP:
        executar([*elevar, shutil.which("snap") or "/usr/bin/snap", "install", f"--channel={dados['canal'] or 'stable'}",
                  *(["--classic"] if dados["classico"] else []), app.id], True)
    elif app.tipo in (APPIMAGE, LOCAL):
        for nome, destino in dados["arquivos"]:
            if not os.path.lexists(destino):
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                shutil.copy2(os.path.join(backup.pasta, nome), destino)
    if not fontes.ainda_instalado(app):
        raise Falha("O comando terminou, mas o aplicativo não apareceu instalado.")


def restaurar(backup, elevar=("pkexec",)):
    """Põe o aplicativo de volta e, só se tudo deu certo, apaga o backup.

    Se o aplicativo voltar e as configurações não, tentar de novo devolve só o que faltou.
    """
    app, marca = backup.app, os.path.join(backup.pasta, VOLTOU)
    conferir(backup)
    if not fontes.ainda_instalado(app):
        reinstalar(backup, elevar)
        with open(marca, "w", encoding="utf-8"):
            pass
    elif not os.path.exists(marca):
        raise Falha("Este aplicativo já está instalado.")
    try:
        if app.tipo in (FLATPAK, SNAP):
            devolver_dados(backup, os.path.expanduser(f"~/.var/app/{app.id}" if app.tipo == FLATPAK else f"~/snap/{app.id}"))
        devolver_sobras(backup)
    except (OSError, tarfile.TarError) as e:
        raise Falha(f"O aplicativo voltou, mas as configurações dele não: {getattr(e, 'strerror', None) or e}. "
                    "Restaure de novo para trazer o que faltou.") from e
    descartar(backup)
