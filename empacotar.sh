#!/usr/bin/env bash
# Testa, monta o pacote .deb (Ubuntu/Debian) .rpm (Fedora com DNF5) ou .pkg.tar.zst (Arch) em dist/ e instala neste computador.
# Com --so-montar, para depois de criar o pacote. O registro fica em empacotamento.log.
set -Eeuo pipefail
cd "$(dirname "$(readlink -f "$0")")"
exec > >(tee empacotamento.log) 2>&1
trap 'echo; echo "RESULTADO: FALHOU na linha $LINENO. O registro está em $PWD/empacotamento.log"; sleep 0.3' ERR
if ls -d /var/lib/pacman/local/filesystem-[0-9]* >/dev/null 2>&1; then
  FAMILIA=pacman
  command -v makepkg >/dev/null && command -v fakeroot >/dev/null || { echo "Para montar o pacote, instale: sudo pacman -S --needed base-devel"; false; }
elif command -v apt-get >/dev/null && command -v dpkg-query >/dev/null; then
  FAMILIA=deb
elif command -v dnf5 >/dev/null && command -v rpm >/dev/null; then
  FAMILIA=rpm
  command -v rpmbuild >/dev/null || { echo "Para montar o .rpm, instale: sudo dnf5 install rpm-build"; false; }
else
  echo "O Faxina é feito para Ubuntu, Debian (e derivados), Fedora com DNF5 ou Arch."
  false
fi
if [ "$(id -u)" = 0 ] && [ "${1:-}" != --so-montar ]; then echo "Rode sem sudo. O script pede a senha só para instalar."; false; fi

VERSAO=$(sed -n 's/^VERSAO = "\(.*\)"$/\1/p' faxina/__init__.py)
echo "== Faxina $VERSAO: testes da lógica"
/usr/bin/python3 -B testes/teste_fontes.py

echo "== Montando o pacote"
OBRA=$(mktemp -d); trap 'rm -rf "$OBRA"' EXIT
R="$OBRA/raiz"; D="$R/usr/share/faxina"
install -d -m 755 "$R" "$R/DEBIAN" "$R/usr/bin" "$D/faxina" "$R/usr/share/applications" "$R/usr/share/doc/faxina" \
  "$R/usr/share/icons/hicolor/scalable/apps"
install -m 644 faxina.py "$D/"
install -m 644 faxina/*.py "$D/faxina/"
cp -r dados "$D/"
install -m 644 dados/local.faxina.Faxina.svg "$R/usr/share/icons/hicolor/scalable/apps/"
for t in dados/icone/*; do
  install -Dm 644 "$t/local.faxina.Faxina.png" "$R/usr/share/icons/hicolor/$(basename "$t")/apps/local.faxina.Faxina.png"
done
install -m 644 LICENSE "$R/usr/share/doc/faxina/copyright"
install -m 644 README.md "$R/usr/share/doc/faxina/"
printf '#!/bin/sh\nexec /usr/bin/python3 /usr/share/faxina/faxina.py "$@"\n' > "$R/usr/bin/faxina"
cat > "$R/usr/share/applications/local.faxina.Faxina.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=Faxina
GenericName=Limpeza do sistema
Comment=Limpar o sistema e remover aplicativos
Exec=/usr/bin/faxina %f
MimeType=application/vnd.debian.binary-package;application/x-deb;application/x-rpm;application/x-redhat-package-manager;application/x-alpm-package;application/vnd.appimage;application/x-iso9660-appimage;application/vnd.flatpak;application/vnd.flatpak.ref;application/vnd.snap;
Icon=local.faxina.Faxina
Categories=System;Utility;
Keywords=desinstalar;remover;aplicativos;limpeza;
FIM
install -Dm 644 dados/local.faxina.Faxina.metainfo.xml "$R/usr/share/metainfo/local.faxina.Faxina.metainfo.xml"
rm -f "$D/dados/local.faxina.Faxina.metainfo.xml"
chmod -R u=rwX,go=rX "$R"; chmod 755 "$R/usr/bin/faxina"
# Deixa o código já compilado, para a janela abrir mais rápido, e tira o que foi gerado ao remover.
printf '#!/bin/sh\nset -e\nif [ "$1" = configure ] && command -v py3compile >/dev/null; then py3compile -p faxina /usr/share/faxina || true; fi\n' > "$R/DEBIAN/postinst"
printf '#!/bin/sh\nset -e\nif command -v py3clean >/dev/null; then py3clean -p faxina /usr/share/faxina || true; fi\n' > "$R/DEBIAN/prerm"
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/prerm"
cat > "$R/DEBIAN/control" <<FIM
Package: faxina
Version: $VERSAO
Architecture: all
Maintainer: bezkyn <faxina@localhost>
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Depends: python3 (>= 3.12), python3-gi, gir1.2-gtk-4.0 (>= 4.14), gir1.2-adw-1 (>= 1.5), libglib2.0-bin, pkexec, qpdf, ca-certificates
Section: utils
Priority: optional
Description: Limpeza do sistema e remoção de aplicativos
 Limpa arquivos desnecessários, remove aplicativos .deb, Flatpak, Snap e
 AppImage e controla inicialização, processos, serviços e repositórios.
FIM
mkdir -p dist
if [ "$FAMILIA" = pacman ]; then
  rm -rf "$R/DEBIAN"
  cat > "$OBRA/faxina.install" <<'FIM'
post_remove() {
  rm -rf /usr/share/faxina/__pycache__ /usr/share/faxina/faxina/__pycache__
  rmdir /usr/share/faxina/faxina /usr/share/faxina 2>/dev/null || true
}
FIM
  cat > "$OBRA/PKGBUILD" <<FIM
pkgname=faxina
pkgver=$VERSAO
pkgrel=1
pkgdesc='Limpeza do sistema e remoção de aplicativos'
arch=(any)
url='https://github.com/bezkyn/Faxina'
license=(MIT)
depends=('python>=3.12' python-gobject 'gtk4>=4.14' 'libadwaita>=1.5' glib2 polkit qpdf ca-certificates pacman-contrib fakeroot)
install=faxina.install
options=(!strip !debug)
package() {
  cp -a "\$startdir/raiz/usr" "\$pkgdir/"
  install -Dm 644 "\$startdir/raiz/usr/share/doc/faxina/copyright" "\$pkgdir/usr/share/licenses/faxina/LICENSE"
}
FIM
  MONTAR=(env "PKGDEST=$OBRA" PKGEXT=.pkg.tar.zst makepkg -d --noconfirm)
  # O makepkg se recusa a rodar como administrador, e no GitHub só existe ele.
  if [ "$(id -u)" = 0 ]; then chown -R nobody "$OBRA"; MONTAR=(runuser -u nobody -- env "HOME=$OBRA" "${MONTAR[@]:1}"); fi
  (cd "$OBRA" && "${MONTAR[@]}")
  PACOTE="dist/faxina-${VERSAO}-1-any.pkg.tar.zst"
  cp "$OBRA/faxina-${VERSAO}-1-any.pkg.tar.zst" "$PACOTE"
  if [ "${1:-}" = --so-montar ]; then echo; echo "RESULTADO: PACOTE PRONTO em $PWD/$PACOTE"; exit 0; fi
  echo "== Instalando (pede a senha)"
  sudo pacman -U --noconfirm "$PACOTE"
elif [ "$FAMILIA" = rpm ]; then
  rm -rf "$R/DEBIAN"
  TOP="$OBRA/rpmbuild"
  mkdir -p "$TOP"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS,tmp}
  cp -a "$R" "$OBRA/faxina-$VERSAO"
  tar -czf "$TOP/SOURCES/faxina-$VERSAO.tar.gz" -C "$OBRA" "faxina-$VERSAO"
  cat > "$TOP/SPECS/faxina.spec" <<FIM
Name:           faxina
Version:        $VERSAO
Release:        1%{?dist}
Summary:        Limpeza do sistema e remoção de aplicativos
License:        MIT
BuildArch:      noarch
Requires:       python3 >= 3.12, python3-gobject, gtk4 >= 4.14, libadwaita >= 1.5, glib2, polkit, qpdf, ca-certificates, dnf5
Source0:        %{name}-%{version}.tar.gz

%description
Limpa arquivos desnecessários, remove aplicativos .rpm, Flatpak, Snap e
AppImage e controla inicialização, processos, serviços e repositórios.

%prep
%setup -q -n faxina-%{version}

%install
cp -a usr %{buildroot}/

%postun
if [ "\${1:-}" = 0 ]; then
  rm -rf /usr/share/faxina/__pycache__ /usr/share/faxina/faxina/__pycache__
  rmdir /usr/share/faxina/faxina /usr/share/faxina 2>/dev/null || true
fi

%files
/usr/bin/faxina
/usr/share/faxina
/usr/share/applications/local.faxina.Faxina.desktop
/usr/share/metainfo/local.faxina.Faxina.metainfo.xml
/usr/share/icons/hicolor/*/apps/local.faxina.Faxina.*
/usr/share/doc/faxina
FIM
  rpmbuild --define "_topdir $TOP" --define "_tmppath $TOP/tmp" -bb "$TOP/SPECS/faxina.spec"
  RPM_PRONTO=$(find "$TOP/RPMS/noarch" -name 'faxina-*.rpm' | head -n 1)
  PACOTE="dist/faxina-${VERSAO}-1.noarch.rpm"
  cp "$RPM_PRONTO" "$PACOTE"
  if [ "${1:-}" = --so-montar ]; then echo; echo "RESULTADO: PACOTE PRONTO em $PWD/$PACOTE"; exit 0; fi
  echo "== Instalando (pede a senha)"
  sudo dnf5 install -y "$PACOTE"
else
  PACOTE="dist/faxina_${VERSAO}_all.deb"
  dpkg-deb --root-owner-group --build "$R" "$PACOTE"
  if [ "${1:-}" = --so-montar ]; then echo; echo "RESULTADO: PACOTE PRONTO em $PWD/$PACOTE"; exit 0; fi

  echo "== Instalando (pede a senha)"
  chmod 755 "$OBRA"; cp "$PACOTE" "$OBRA/faxina.deb"; chmod 644 "$OBRA/faxina.deb"
  sudo apt-get install -y --reinstall --allow-downgrades "$OBRA/faxina.deb"
fi
# O atalho criado pelo instalar.sh esconderia o do pacote.
rm -f "$HOME/.local/share/applications/local.faxina.Faxina.desktop" "$HOME"/.local/share/icons/hicolor/*/apps/local.faxina.Faxina.*
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo; echo "RESULTADO: PRONTO. Faxina $VERSAO instalado. Abra pelo menu. O pacote está em $PWD/$PACOTE"
