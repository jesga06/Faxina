# Como instalar

O Faxina funciona no **Ubuntu 24.04 ou mais novo**, no **Zorin OS 18**, no **Linux Mint 22**, no **Debian 13**, no **Fedora (com DNF5)**, no **Arch Linux** e derivados e no **NixOS**, em computadores de 64 bits comuns (x86_64). No openSUSE, em outras famílias e em sistemas atômicos, como Bazzite e Silverblue, ele avisa que não é compatível e não abre.

Existem dois jeitos. Na dúvida, vá de `.deb` (Ubuntu/Debian), `.rpm` (Fedora) ou `.pkg.tar.zst` (Arch). O NixOS tem um [guia só dele](nixos.md).

| | `.deb` / `.rpm` / `.pkg.tar.zst` | AppImage |
|---|---|---|
| Aparece no menu | Sim | Sim, se você ligar: abra o Faxina, vá em Atualizações e ligue **Mostrar no menu de aplicativos** |
| Pede senha para instalar | Sim | Não instala nada |
| Bom para | Usar sempre | Experimentar, ou levar no pendrive |

## Com o arquivo .deb

1. Baixe o [faxina.deb](https://github.com/bezkyn/Faxina/releases/latest/download/faxina.deb).
2. Abra a pasta Downloads e dê dois cliques nele.
3. Clique em Instalar e digite a sua senha.

Pronto, o Faxina está no menu de aplicativos.

Se preferir o terminal, ou se os dois cliques não abrirem o instalador:

```bash
cd ~/Downloads
sudo apt install ./faxina.deb
```

O `./` antes do nome faz diferença: sem ele, o apt procura na internet em vez de usar o arquivo que você baixou.

## Com o arquivo .rpm (Fedora)

1. Baixe o [faxina.rpm](https://github.com/bezkyn/Faxina/releases/latest/download/faxina.rpm).
2. Pelo terminal:

```bash
cd ~/Downloads
sudo dnf5 install ./faxina.rpm
```

## Com o arquivo .pkg.tar.zst (Arch)

1. Baixe o [faxina.pkg.tar.zst](https://github.com/bezkyn/Faxina/releases/latest/download/faxina.pkg.tar.zst).
2. Atualize o sistema e instale, pelo terminal:

```bash
sudo pacman -Syu
cd ~/Downloads
sudo pacman -U faxina.pkg.tar.zst
```

Atualizar antes evita o erro 404 ao baixar o que o Faxina precisa. No Arch, a lista de pacotes envelhece em poucos dias.

## Com o AppImage

1. Baixe o [Faxina.AppImage](https://github.com/bezkyn/Faxina/releases/latest/download/Faxina.AppImage).
2. Clique nele com o botão direito e abra **Propriedades**.
3. Ligue a opção **Executável como programa**. O nome muda um pouco de um sistema para outro.
4. Dê dois cliques para abrir.

Pelo terminal:

```bash
chmod +x ~/Downloads/Faxina.AppImage
~/Downloads/Faxina.AppImage
```

Se você ligar o lembrete de limpeza e depois mudar o AppImage de pasta, ligue o lembrete de novo em Preferências. Ele guarda o endereço do arquivo.

## Atualizar

O Faxina avisa quando sai uma versão nova. Em **Atualizações**, clique em **Atualizar**: ele baixa, confere se o arquivo é igual ao publicado e instala. Suas preferências, seu histórico e seus backups continuam no lugar.

- No `.deb`, no `.rpm` e no pacote do Arch, o sistema pede a sua senha.
- No AppImage, o arquivo novo fica no lugar do antigo, com o mesmo nome.
- No NixOS, quem atualiza é o Nix, por onde você instalou.
- Se você abre o Faxina por uma pasta, o botão leva à página do projeto, e a troca é com você.

Não quer que ele procure sozinho? Desligue **Procurar sozinho** nessa mesma tela. O botão continua lá.

Até a 0.13 esse botão não existia. Se a sua é uma dessas, baixe a nova e repita os passos de cima, só desta vez.

## Remover

```bash
sudo apt remove faxina   # Ubuntu, Debian, Zorin e Mint
sudo dnf5 remove faxina  # Fedora
sudo pacman -R faxina    # Arch
```

No caso do AppImage, basta apagar o arquivo. Suas preferências, o histórico e os backups ficam em duas pastas. Se quiser apagar isso também:

```bash
rm -r ~/.config/faxina ~/.local/share/faxina
```

Isso leva junto os backups dos aplicativos que você removeu. Se tiver ligado o lembrete, desligue em Preferências antes de remover o Faxina.

## Conferir se o arquivo é o verdadeiro

Cada lançamento traz um `SHA256SUMS`. Com ele e o arquivo na mesma pasta:

```bash
sha256sum --check --ignore-missing SHA256SUMS
```

Tem que aparecer `OK` (ou `SUCESSO`) ao lado do nome.

## Não deu certo?

**"Dependências não satisfeitas" ao instalar o .deb.** O sistema provavelmente é mais antigo que o Ubuntu 24.04. O Faxina precisa do GTK 4.14 e da libadwaita 1.5, que só chegaram nele.

**O AppImage não abre e fala em FUSE.** Instale o que falta com `sudo apt install fuse3` ou abra assim: `./Faxina.AppImage --appimage-extract-and-run`.

**Outra coisa.** Abra pelo terminal, digitando `faxina`, copie o que aparecer e [conte aqui](https://github.com/bezkyn/Faxina/issues/new/choose).
