#!/usr/bin/env bash
# Texto do lançamento: o trecho da versão em NOVIDADES.md, se houver, e como instalar.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
awk -v v="$1" '$1 == "##" {dentro = ($2 == v); next} dentro' NOVIDADES.md
cat <<'FIM'

### Qual baixar?

- **`faxina.deb`**: o recomendado para Ubuntu, Zorin OS, Linux Mint e Debian. Baixe, abra com dois cliques e instale.
- **`faxina.rpm`**: para o Fedora. Baixe e rode `sudo dnf5 install ./faxina.rpm` na pasta do arquivo.
- **`faxina.pkg.tar.zst`**: para o Arch e derivados. Baixe e rode `sudo pacman -U faxina.pkg.tar.zst` na pasta do arquivo.
- **NixOS**: rode `nix run github:bezkyn/Faxina`, ou instale pela configuração.
- **`Faxina.AppImage`**: para usar sem instalar. Clique com o botão direito, abra Propriedades, permita executar como programa e dê dois cliques.

Dúvidas na hora de instalar? O [guia de instalação](https://github.com/bezkyn/Faxina/blob/main/docs/instalar.md) mostra cada passo.
FIM
