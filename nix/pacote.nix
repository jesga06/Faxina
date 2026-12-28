# O Faxina como pacote do Nix. Sem nada próprio de flake, para poder ir para o nixpkgs quase como está.
{
  lib,
  stdenvNoCC,
  python3,
  makeDesktopItem,
  copyDesktopItems,
  wrapGAppsHook4,
  gobject-introspection,
  gtk4,
  libadwaita,
  librsvg,
  glib,
  qpdf,
}:

let
  # O PyGObject vem dentro do Python, e não pelo PYTHONPATH, que passaria para os programas que o Faxina abre.
  python = python3.withPackages (p: [ p.pygobject3 ]);
in
stdenvNoCC.mkDerivation {
  pname = "faxina";
  # O número mora em um lugar só, o mesmo que o ferramentas/carimbar.sh altera.
  version = lib.head (
    builtins.match ".*VERSAO = \"([0-9.]+)\".*" (builtins.readFile ../faxina/__init__.py)
  );

  src = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [
      ../faxina.py
      ../faxina
      ../dados
      ../testes
      ../ferramentas/exemplo.pdf
      ../LICENSE
      ../README.md
    ];
  };

  nativeBuildInputs = [
    wrapGAppsHook4
    gobject-introspection
    copyDesktopItems
  ];
  buildInputs = [
    python
    gtk4
    libadwaita
    librsvg
  ];

  # Só o que roda no NixOS: .deb, .rpm e pacotes do Arch ficam de fora da lista de arquivos que ele abre.
  desktopItems = [
    (makeDesktopItem {
      name = "local.faxina.Faxina";
      desktopName = "Faxina";
      genericName = "Limpeza do sistema";
      comment = "Limpar o sistema e remover aplicativos";
      exec = "faxina %f";
      icon = "local.faxina.Faxina";
      categories = [
        "System"
        "Utility"
      ];
      keywords = [
        "desinstalar"
        "remover"
        "aplicativos"
        "limpeza"
      ];
      mimeTypes = [
        "application/vnd.appimage"
        "application/x-iso9660-appimage"
        "application/vnd.flatpak"
        "application/vnd.flatpak.ref"
      ];
    })
  ];

  doCheck = true;
  nativeCheckInputs = [ qpdf ];
  checkPhase = ''
    runHook preCheck
    HOME=$(mktemp -d) python3 -B testes/teste_fontes.py
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    destino=$out/share/faxina
    install -Dm 644 faxina.py -t $destino
    install -Dm 644 faxina/*.py -t $destino/faxina
    install -Dm 644 dados/icones.gresource -t $destino/dados
    install -Dm 644 dados/local.faxina.Faxina.metainfo.xml -t $out/share/metainfo
    install -Dm 644 dados/local.faxina.Faxina.svg -t $out/share/icons/hicolor/scalable/apps
    for t in dados/icone/*; do
      install -Dm 644 $t/local.faxina.Faxina.png -t $out/share/icons/hicolor/$(basename $t)/apps
    done
    install -Dm 644 LICENSE README.md -t $out/share/doc/faxina
    # A loja é somente leitura: o que não for compilado agora seria compilado de novo a cada abertura.
    python3 -m compileall -q --invalidation-mode unchecked-hash $destino
    runHook postInstall
  '';

  # Um embrulho só. Os programas do sistema (systemctl, flatpak, pkexec) vêm do PATH de quem abre,
  # para serem sempre os da versão em uso.
  dontWrapGApps = true;
  postFixup = ''
    makeWrapper ${python.interpreter} $out/bin/faxina \
      "''${gappsWrapperArgs[@]}" \
      --suffix PATH : ${
        lib.makeBinPath [
          glib
          qpdf
        ]
      } \
      --add-flags $out/share/faxina/faxina.py
  '';

  meta = {
    description = "Limpeza do sistema e remoção de aplicativos, em português e para quem está começando";
    homepage = "https://github.com/bezkyn/Faxina";
    changelog = "https://github.com/bezkyn/Faxina/blob/main/NOVIDADES.md";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "faxina";
  };
}
