#!/usr/bin/env bash
# Usado no GitHub, dentro de um Ubuntu, Debian, Mint, Fedora ou Arch limpo: instala, abre de verdade e passa por todas as telas.
# Uso: testar-instalado.sh deb|rpm|pacman|appimage
set -Eeuo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
AQUI=$PWD
export DEBIAN_FRONTEND=noninteractive FAXINA_TELAS="$PWD/telas-$1"
mkdir -p "$FAXINA_TELAS"; chmod 777 "$FAXINA_TELAS"
exec > >(tee "$FAXINA_TELAS/registro.txt") 2>&1
. /etc/os-release; echo "== $PRETTY_NAME, $1"
# Os servidores do Fedora às vezes não respondem: tenta de novo antes de desistir.
dnf5() { for espera in 20 60 120 0; do command dnf5 "$@" && return 0; [ "$espera" = 0 ] || { echo "Tentando de novo em $espera s" >&2; sleep "$espera"; }; done; return 1; }
if [ -d /var/lib/pacman/local ] && [ "$1" != rpm ]; then
  # No contêiner não dá para isolar os downloads do pacman do jeito que ele gosta.
  grep -q '^DisableSandbox' /etc/pacman.conf || sed -i 's/^\[options\]/[options]\nDisableSandbox/' /etc/pacman.conf
  pac() { for espera in 20 60 120 0; do pacman "$@" && return 0; [ "$espera" = 0 ] || { echo "Tentando de novo em $espera s" >&2; sleep "$espera"; }; done; return 1; }
  pac -Syu --noconfirm --needed xorg-server-xvfb xorg-xauth xterm hicolor-icon-theme ttf-dejavu mesa python >/dev/null
  if [ "$1" = pacman ]; then
    pac -U --noconfirm ./dist/faxina.pkg.tar.zst | tail -5
    ABRIR=(faxina)
  else
    pac -S --noconfirm --needed glib2 harfbuzz fontconfig freetype2 expat wayland libglvnd libx11 ca-certificates >/dev/null
    chmod +x dist/Faxina.AppImage
    ABRIR=(dist/Faxina.AppImage --appimage-extract-and-run)
    (cd /tmp && "$AQUI/dist/Faxina.AppImage" --appimage-extract >/dev/null)
    FALTAM=$(find /tmp/squashfs-root/usr/lib -name '*.so*' -exec env LD_LIBRARY_PATH=/tmp/squashfs-root/usr/lib ldd {} \; 2>/dev/null | awk '/not found/{print $1}' | sort -u)
    echo "Bibliotecas que faltam: ${FALTAM:-nenhuma}"
    [ -z "$FALTAM" ]
  fi
  "${ABRIR[@]}" --versao
  "${ABRIR[@]}" --olhar ferramentas/exemplo.pdf | tee /dev/stderr | grep -q "Ana de Exemplo"
  timeout 300 xvfb-run -a -s "-screen 0 1280x900x24" dbus-run-session -- "${ABRIR[@]}" --autoteste
  ls "$FAXINA_TELAS" | wc -l
  "${ABRIR[@]}" --nova-versao 2>&1 | tee /tmp/nova.txt || true
  grep -qE "Saiu o Faxina|é o mais novo|esperar um pouco|código" /tmp/nova.txt
  if [ "$1" = pacman ]; then
    pac -S --noconfirm --needed base-devel >/dev/null
    /usr/bin/python3 ferramentas/testar-arch.py
    /usr/bin/python3 ferramentas/testar-instalador.py pacman
    /usr/bin/python3 ferramentas/testar-orfas.py pacman
    /usr/bin/python3 ferramentas/testar-atualizacao.py "$1"
    pacman -R --noconfirm faxina | tail -3
    test ! -e /usr/share/faxina
    echo "Saiu sem deixar nada"
  else
    /usr/bin/python3 ferramentas/testar-atualizacao.py "$1"
  fi
  exit 0
fi
if [ "$1" = rpm ] || { [ "$1" = appimage ] && type -P dnf5 >/dev/null; }; then
  dnf5 install -y -q xorg-x11-server-Xvfb xorg-x11-xauth dbus-daemon xterm hicolor-icon-theme dejavu-sans-fonts mesa-libEGL mesa-dri-drivers libxkbcommon python3 >/dev/null
  if [ "$1" = rpm ]; then
    dnf5 install -y ./dist/faxina.rpm | tail -5
    ABRIR=(faxina)
  else
    dnf5 install -y -q glib2 harfbuzz fontconfig freetype expat libwayland-client libwayland-egl mesa-libGLES libX11 libX11-xcb ca-certificates >/dev/null
    chmod +x dist/Faxina.AppImage
    ABRIR=(dist/Faxina.AppImage --appimage-extract-and-run)
    (cd /tmp && "$AQUI/dist/Faxina.AppImage" --appimage-extract >/dev/null)
    FALTAM=$(find /tmp/squashfs-root/usr/lib -name '*.so*' -exec env LD_LIBRARY_PATH=/tmp/squashfs-root/usr/lib ldd {} \; 2>/dev/null | awk '/not found/{print $1}' | sort -u)
    echo "Bibliotecas que faltam: ${FALTAM:-nenhuma}"
    [ -z "$FALTAM" ]
  fi
  "${ABRIR[@]}" --versao
  "${ABRIR[@]}" --olhar ferramentas/exemplo.pdf | tee /dev/stderr | grep -q "Ana de Exemplo"
  timeout 300 xvfb-run -a -s "-screen 0 1280x900x24" dbus-run-session -- "${ABRIR[@]}" --autoteste
  ls "$FAXINA_TELAS" | wc -l
  "${ABRIR[@]}" --nova-versao 2>&1 | tee /tmp/nova.txt || true
  grep -qE "Saiu o Faxina|é o mais novo|esperar um pouco|código" /tmp/nova.txt
  if [ "$1" = rpm ]; then
    dnf5 install -y -q rpm-build >/dev/null
    /usr/bin/python3 ferramentas/testar-instalador.py rpm
    /usr/bin/python3 ferramentas/testar-orfas.py rpm
    /usr/bin/python3 ferramentas/testar-atualizacao.py "$1"
    dnf5 remove -y faxina | tail -3
    test ! -e /usr/share/faxina
    echo "Saiu sem deixar nada"
  else
    /usr/bin/python3 ferramentas/testar-atualizacao.py "$1"
  fi
  exit 0
fi
apt-get update -qq
# O xterm é só para a lista de aplicativos não ficar vazia.
apt-get install -y -qq xvfb xauth dbus-x11 xterm hicolor-icon-theme fonts-dejavu-core libegl1 libgl1-mesa-dri libxkbcommon0 >/dev/null
if [ "$1" = deb ]; then
  apt-get install -y ./dist/faxina.deb | tail -3
  ABRIR=(faxina)
else
  # Sem GTK 4 instalado: o AppImage precisa trazer tudo.
  if dpkg-query -W gir1.2-adw-1 >/dev/null 2>&1; then echo "Aviso: este sistema já tem a libadwaita"; fi
  # Peças que todo computador com área de trabalho tem, e que este sistema de teste não traz.
  apt-get install -y -qq libglib2.0-bin libharfbuzz0b libfontconfig1 libfreetype6 libexpat1 libwayland-client0 libwayland-egl1 libgles2 libx11-6 libx11-xcb1 ca-certificates >/dev/null
  chmod +x dist/Faxina.AppImage
  ABRIR=(dist/Faxina.AppImage --appimage-extract-and-run)
  (cd /tmp && "$AQUI/dist/Faxina.AppImage" --appimage-extract >/dev/null)
  FALTAM=$(find /tmp/squashfs-root/usr/lib -name '*.so*' -exec env LD_LIBRARY_PATH=/tmp/squashfs-root/usr/lib ldd {} \; 2>/dev/null | awk '/not found/{print $1}' | sort -u)
  echo "Bibliotecas que faltam: ${FALTAM:-nenhuma}"
  [ -z "$FALTAM" ]
fi
"${ABRIR[@]}" --versao
"${ABRIR[@]}" --olhar ferramentas/exemplo.pdf | tee /dev/stderr | grep -q "Ana de Exemplo"
timeout 300 xvfb-run -a -s "-screen 0 1280x900x24" dbus-run-session -- "${ABRIR[@]}" --autoteste
ls "$FAXINA_TELAS" | wc -l
# O GitHub pode recusar a busca quando muita gente usa a mesma máquina de testes, e isso não é defeito daqui. Falha de certificado seria.
"${ABRIR[@]}" --nova-versao 2>&1 | tee /tmp/nova.txt || true
grep -qE "Saiu o Faxina|é o mais novo|esperar um pouco|código" /tmp/nova.txt
if [ "$1" = appimage ]; then apt-get install -y -qq python3 >/dev/null; fi
if [ "$1" = deb ]; then /usr/bin/python3 ferramentas/testar-instalador.py deb; /usr/bin/python3 ferramentas/testar-orfas.py deb; fi
/usr/bin/python3 ferramentas/testar-atualizacao.py "$1"
if [ "$1" = deb ]; then apt-get remove -y faxina | tail -1; test ! -e /usr/share/faxina; echo "Saiu sem deixar nada"; fi
