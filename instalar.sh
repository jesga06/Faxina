#!/usr/bin/env bash
# Instala as dependências, testa e coloca o Faxina no menu de aplicativos.
# Tudo o que aparece aqui também vai para instalacao.log. Nenhum aplicativo é removido.
set -Eeuo pipefail
cd "$(dirname "$(readlink -f "$0")")"
exec > >(tee instalacao.log) 2>&1
trap 'echo; echo "RESULTADO: FALHOU na linha $LINENO. O registro está em $PWD/instalacao.log"; sleep 0.3' ERR

echo "== Sistema"; . /etc/os-release; echo "$PRETTY_NAME"
if [ "$(id -u)" = 0 ]; then echo "Rode sem sudo. O script pede a senha só para instalar as dependências."; false; fi

if ls -d /var/lib/pacman/local/filesystem-[0-9]* >/dev/null 2>&1; then
  PACOTES=(python-gobject gtk4 libadwaita glib2 polkit qpdf pacman-contrib fakeroot)
  FALTAM=()
  for p in "${PACOTES[@]}"; do pacman -Q "$p" >/dev/null 2>&1 || FALTAM+=("$p"); done
  if [ ${#FALTAM[@]} -gt 0 ]; then
    echo "== Instalando: ${FALTAM[*]}"
    # No Arch, instalar algo novo sem atualizar o resto pode quebrar o que já existe.
    sudo pacman -Syu --needed --noconfirm "${FALTAM[@]}"
  fi
elif command -v apt-get >/dev/null && command -v dpkg-query >/dev/null; then
  PACOTES=(python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 libglib2.0-bin pkexec qpdf)
  FALTAM=()
  for p in "${PACOTES[@]}"; do dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'install ok installed' || FALTAM+=("$p"); done
  if [ ${#FALTAM[@]} -gt 0 ]; then
    echo "== Instalando: ${FALTAM[*]}"
    sudo apt-get update || true
    sudo apt-get install -y "${FALTAM[@]}"
  fi
elif command -v dnf5 >/dev/null && command -v rpm >/dev/null; then
  PACOTES=(python3-gobject gtk4 libadwaita glib2 polkit qpdf)
  FALTAM=()
  for p in "${PACOTES[@]}"; do rpm -q "$p" >/dev/null 2>&1 || FALTAM+=("$p"); done
  if [ ${#FALTAM[@]} -gt 0 ]; then
    echo "== Instalando: ${FALTAM[*]}"
    sudo dnf5 install -y "${FALTAM[@]}"
  fi
else
  echo "O Faxina é feito para Ubuntu, Debian (e derivados), Fedora com DNF5 ou Arch."
  false
fi

echo "== Testes da lógica"
/usr/bin/python3 -B testes/teste_fontes.py
echo "== Abrindo a janela e passando pelas telas (as imagens ficam em telas/)"
echo "   Não clique nem feche a janela: ela fecha sozinha em até 2 minutos."
timeout 300 /usr/bin/python3 -B faxina.py --autoteste

echo "== Colocando no menu"
APPS="$HOME/.local/share/applications"; ICONES="$HOME/.local/share/icons/hicolor/scalable/apps"
mkdir -p "$APPS" "$ICONES"
cp dados/local.faxina.Faxina.svg "$ICONES/"
# Versões desenhadas para tamanhos pequenos, onde o traço fino sumiria.
for t in dados/icone/*; do
  install -Dm 644 "$t/local.faxina.Faxina.png" "$HOME/.local/share/icons/hicolor/$(basename "$t")/apps/local.faxina.Faxina.png"
done
touch "$HOME/.local/share/icons/hicolor"
cat > "$APPS/local.faxina.Faxina.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=Faxina
Comment=Limpar o sistema e remover aplicativos
Exec=/usr/bin/python3 "$PWD/faxina.py"
Icon=local.faxina.Faxina
Categories=System;Utility;
Keywords=desinstalar;remover;aplicativos;
FIM
update-desktop-database "$APPS" 2>/dev/null || true
echo; echo "RESULTADO: PRONTO. Abra o Faxina pelo menu ou rode: python3 $PWD/faxina.py"
