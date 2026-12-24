#!/usr/bin/env bash
# Monta dist/Faxina.AppImage com o Python, o GTK 4 e a libadwaita dentro.
# Rode em um Ubuntu 24.04: é a base mais antiga em que o Faxina funciona.
set -Eeuo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
trap 'echo "FALHOU na linha $LINENO"' ERR

VERSAO=$(sed -n 's/^VERSAO = "\(.*\)"$/\1/p' faxina/__init__.py)
OBRA=$(mktemp -d); trap 'rm -rf "$OBRA"' EXIT
D="$OBRA/AppDir"; L="$D/usr/lib"; S="$D/usr/share"; TRIO=/usr/lib/x86_64-linux-gnu
mkdir -p "$D/usr/bin" "$L/girepository-1.0" "$S/faxina" "$S/licencas" "$S/glib-2.0/schemas" dist

echo "== Faxina $VERSAO"
cp faxina.py "$S/faxina/"; cp -r faxina dados "$S/faxina/"
find "$S/faxina" -name __pycache__ -prune -exec rm -rf {} +

echo "== Python"
cp /usr/bin/python3.12 /usr/bin/qpdf "$D/usr/bin/"
cp -r /usr/lib/python3.12 "$L/"
rm -rf "$L"/python3.12/{test,idlelib,tkinter,ensurepip,turtledemo,lib2to3,pydoc_data,venv,config-*,sitecustomize.py}
mkdir -p "$L/python3/dist-packages"
cp -r /usr/lib/python3/dist-packages/gi "$L/python3/dist-packages/"
find "$L" -name __pycache__ -prune -exec rm -rf {} +
/usr/bin/python3.12 -m compileall -q --invalidation-mode unchecked-hash "$S/faxina" "$L/python3.12" "$L/python3" || true

echo "== GTK"
for t in GLib-2.0 GObject-2.0 Gio-2.0 GModule-2.0 Gtk-4.0 Gdk-4.0 Gsk-4.0 GdkWayland-4.0 GdkX11-4.0 Adw-1 Pango-1.0 PangoCairo-1.0 PangoFT2-1.0 \
         cairo-1.0 freetype2-2.0 fontconfig-2.0 HarfBuzz-0.0 Graphene-1.0 GdkPixbuf-2.0 xlib-2.0; do
  for pasta in "$TRIO" /usr/lib; do
    if [ -f "$pasta/girepository-1.0/$t.typelib" ]; then cp "$pasta/girepository-1.0/$t.typelib" "$L/girepository-1.0/"; break; fi
  done
done
cp "$TRIO"/gdk-pixbuf-2.0/2.10.0/loaders/libpixbufloader-svg.so "$L/"
# Só o nome do arquivo, sem pasta: quem acha é o LD_LIBRARY_PATH, já que o AppImage muda de lugar a cada abertura.
"$TRIO"/gdk-pixbuf-2.0/gdk-pixbuf-query-loaders "$L/libpixbufloader-svg.so" | sed "s|$L/||" > "$L/loaders.cache"
cp /usr/share/glib-2.0/schemas/org.gtk.gtk4.*.xml "$S/glib-2.0/schemas/"
glib-compile-schemas "$S/glib-2.0/schemas"

echo "== Bibliotecas"
# Estas são sempre as do computador: conversam com o driver de vídeo, com a sessão ou com módulos já instalados nele.
FORA='^(ld-linux.*|lib(c|m|dl|rt|pthread|resolv|util|anl|stdc\+\+|gcc_s|GL|EGL|GLX|GLdispatch|OpenGL|GLESv2|drm|gbm|X11|X11-xcb|xcb|Xau|Xdmcp|wayland-client|wayland-egl|glib-2.0|gobject-2.0|gio-2.0|gmodule-2.0|gthread-2.0|z|expat|fontconfig|freetype|harfbuzz|systemd|udev|selinux|mount|blkid|asound|dbus-1))\.so.*$'
mapfile -t SEMENTES < <(ls "$TRIO"/libgtk-4.so.1 "$TRIO"/libadwaita-1.so.0 "$TRIO"/libgirepository-1.0.so.1 "$L/libpixbufloader-svg.so" \
                           "$L"/python3.12/lib-dynload/*.so "$L"/python3/dist-packages/gi/*.so "$D/usr/bin/python3.12" "$D/usr/bin/qpdf")
cp -L "$TRIO"/libgtk-4.so.1 "$TRIO"/libadwaita-1.so.0 "$TRIO"/libgirepository-1.0.so.1 "$L/"
ldd "${SEMENTES[@]}" 2>/dev/null | awk '$2 == "=>" && $3 ~ /^\// {print $1, $3}' | sort -u | while read -r nome onde; do
  [[ "$nome" =~ $FORA ]] || cp -L --update=none "$onde" "$L/$nome"
done
# A licença de cada peça vai junto.
for f in "$L"/*.so*; do
  dono=$(dpkg-query -S "*/$(basename "$f")" 2>/dev/null | head -1 | cut -d: -f1 || true)
  if [ -n "$dono" ] && [ -e "/usr/share/doc/$dono/copyright" ]; then cp -L --update=none "/usr/share/doc/$dono/copyright" "$S/licencas/$dono" || true; fi
done
cp LICENSE "$S/licencas/faxina"; cp dados/icons/LICENSE-Phosphor.txt "$S/licencas/phosphor"; cp /usr/share/doc/python3.12/copyright "$S/licencas/python3.12" || true

echo "== Entrada"
install -Dm 644 dados/local.faxina.Faxina.svg "$S/icons/hicolor/scalable/apps/local.faxina.Faxina.svg"
for t in dados/icone/*; do install -Dm 644 "$t/local.faxina.Faxina.png" "$S/icons/hicolor/$(basename "$t")/apps/local.faxina.Faxina.png"; done
cp dados/local.faxina.Faxina.svg "$D/"; ln -s local.faxina.Faxina.svg "$D/.DirIcon"
install -Dm 644 dados/local.faxina.Faxina.metainfo.xml "$S/metainfo/local.faxina.Faxina.appdata.xml"
cat > "$D/local.faxina.Faxina.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=Faxina
GenericName=Limpeza do sistema
Comment=Limpar o sistema e remover aplicativos
Exec=faxina
Icon=local.faxina.Faxina
Categories=System;Utility;
Keywords=desinstalar;remover;aplicativos;limpeza;
X-AppImage-Version=$VERSAO
FIM
install -Dm 644 "$D/local.faxina.Faxina.desktop" "$S/applications/local.faxina.Faxina.desktop"
cat > "$D/AppRun" <<'FIM'
#!/bin/sh
A=$(dirname "$(readlink -f "$0")")
export FAXINA_APPIMAGE=1
# O Faxina devolve estes valores depois de abrir, para o apt e os outros programas usarem o que é do sistema.
for v in LD_LIBRARY_PATH PYTHONHOME PYTHONPATH GI_TYPELIB_PATH GDK_PIXBUF_MODULE_FILE XDG_DATA_DIRS; do
  eval "antes=\${$v:-}"; export "FAXINA_ANTES_$v=$antes"
done
export LD_LIBRARY_PATH="$A/usr/lib" PYTHONHOME="$A/usr" PYTHONPATH="$A/usr/lib/python3/dist-packages" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export GI_TYPELIB_PATH="$A/usr/lib/girepository-1.0" GDK_PIXBUF_MODULE_FILE="$A/usr/lib/loaders.cache"
export XDG_DATA_DIRS="$A/usr/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
if [ -z "${SSL_CERT_FILE:-}" ]; then
  for ca in /etc/ssl/certs/ca-certificates.crt /etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem /etc/ssl/certs/ca-bundle.crt; do
    if [ -f "$ca" ] && [ -r "$ca" ] && [ -s "$ca" ]; then export SSL_CERT_FILE="$ca"; break; fi
  done
fi
exec "$A/usr/bin/python3.12" "$A/usr/share/faxina/faxina.py" "$@"
FIM
chmod 755 "$D/AppRun"

echo "== Fechando o AppImage"
baixar() { curl -fsSL --retry 3 -o "$1" "$2"; echo "$3  $1" | sha256sum -c --quiet; }
baixar "$OBRA/ferramenta" https://github.com/AppImage/appimagetool/releases/download/1.9.0/appimagetool-x86_64.AppImage 46fdd785094c7f6e545b61afcfb0f3d98d8eab243f644b4b17698c01d06083d1
baixar "$OBRA/motor" https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64 2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
chmod +x "$OBRA/ferramenta"
(cd "$OBRA" && ARCH=x86_64 VERSION="$VERSAO" ./ferramenta --appimage-extract-and-run --no-appstream --runtime-file motor \
  -u "gh-releases-zsync|bezkyn|Faxina|latest|Faxina.AppImage.zsync" AppDir Faxina.AppImage)
mv "$OBRA"/Faxina.AppImage* dist/
ls -la dist
./dist/Faxina.AppImage --appimage-extract-and-run --versao
