{
  description = "Faxina: cuida do seu Linux e mostra tudo antes de apagar";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      # Só o x86_64 foi testado de verdade. O aarch64 fica aqui porque nada no pacote depende do processador.
      sistemas = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      paraCada = f: nixpkgs.lib.genAttrs sistemas (sistema: f nixpkgs.legacyPackages.${sistema});
    in
    {
      packages = paraCada (pkgs: rec {
        faxina = pkgs.callPackage ./nix/pacote.nix { };
        default = faxina;
      });

      devShells = paraCada (pkgs: {
        default = pkgs.mkShell {
          # Tudo o que o pacote usa, e as ferramentas de quem mexe no código.
          inputsFrom = [ self.packages.${pkgs.stdenv.hostPlatform.system}.default ];
          packages = with pkgs; [
            qpdf
            glib.dev # glib-compile-resources, para o ferramentas/juntar-icones.sh
            desktop-file-utils
            appstream
          ];
          # Sem o embrulho do pacote, o GTK não acha as próprias preferências.
          shellHook = ''
            export XDG_DATA_DIRS="$GSETTINGS_SCHEMAS_PATH''${XDG_DATA_DIRS:+:$XDG_DATA_DIRS}"
          '';
        };
      });

      apps = paraCada (pkgs: {
        default = {
          type = "app";
          program = pkgs.lib.getExe self.packages.${pkgs.stdenv.hostPlatform.system}.default;
          meta.description = "Limpa, atualiza e explica o computador, em português";
        };
      });

      checks = paraCada (
        pkgs:
        let
          faxina = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
        in
        {
          # Monta e roda os testes da lógica.
          inherit faxina;
          # O atalho e a ficha do programa seguem as normas do menu e das lojas.
          fichas =
            pkgs.runCommand "faxina-fichas"
              {
                nativeBuildInputs = [
                  pkgs.desktop-file-utils
                  pkgs.appstream
                ];
              }
              ''
                desktop-file-validate ${faxina}/share/applications/*.desktop
                appstreamcli validate --no-net ${faxina}/share/metainfo/*.xml
                touch $out
              '';
          # Um NixOS inteiro, em uma máquina virtual: as telas, as sobras e os comandos com senha.
          nixos = pkgs.testers.runNixOSTest (import ./nix/teste-nixos.nix faxina);
        }
      );

      formatter = paraCada (pkgs: pkgs.nixfmt);
    };
}
