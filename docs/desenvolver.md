# Para quem quer mexer no código

Python 3.12, GTK 4 e libadwaita, sem dependência baixada da internet e sem etapa de compilação.

## Rodar

```bash
git clone https://github.com/bezkyn/Faxina.git
cd Faxina
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 qpdf     # Ubuntu/Debian
sudo dnf5 install python3-gobject gtk4 libadwaita qpdf           # Fedora
sudo pacman -S python-gobject gtk4 libadwaita qpdf pacman-contrib fakeroot  # Arch
nix develop                                                      # NixOS, ou qualquer sistema com o Nix
python3 faxina.py
```

Para testar sem risco, com dados inventados:

```bash
bash fotos.sh                       # uma foto de cada tela, em fotos/
python3 testes/teste_fontes.py      # testes da lógica: não removem nada do sistema
python3 faxina.py --autoteste       # abre a janela, passa pelas telas e fecha
```

## Como está organizado

A lógica não sabe que existe janela. Isso deixa os testes rápidos e permite reaproveitar tudo em outra interface.

| Arquivos | O que fazem |
|---|---|
| `fontes.py`, `sobras.py`, `backups.py` | Acham, removem, guardam e restauram aplicativos |
| `arch.py` | O que é próprio do Arch: pacman, AUR e o jeito de atualizar |
| `nix.py` | O que é próprio do NixOS |
| `instalador.py` | Reconhece o arquivo baixado, simula e instala |
| `limpeza.py`, `navegadores.py`, `triturador.py` | O que apaga |
| `metadados.py` | Lê os dados escondidos e cria a cópia limpa |
| `espaco.py`, `repetidos.py`, `lentidao.py`, `emuso.py`, `verificacao.py` | O que só olha |
| `atualizacoes.py`, `servicos.py`, `repositorios.py`, `processos.py`, `inicio.py` | O que conversa com o sistema |
| `novaversao.py` | Procura, confere e instala a versão nova do próprio Faxina |
| `config.py`, `historico.py`, `lembrete.py` | Preferências, histórico e aviso |
| `janela.py`, `telas*.py`, `tela_*.py`, `base.py` | A interface |
| `vassoura.py`, `maquina.py`, `animacao.py` | As animações, desenhadas com formas simples |
| `appimage.py` | Cuidados para rodar de dentro do AppImage |

## Combinados

- **O que apaga mostra antes.** Sem exceção.
- **Comando com senha é texto fixo.** Nada lido do sistema entra no meio do texto. Quando um nome precisa ir, vai como argumento separado e já conferido.
- **Na dúvida, não apaga.** Se um arquivo de preferências estiver ilegível, a limpeza para em vez de supor que não há nada protegido.
- **Texto de tela é para quem nunca abriu um terminal.** Se precisar de termo técnico, explique ao lado.
- **Correção vem com teste** que falharia sem ela.

## Montar os pacotes

```bash
bash empacotar.sh --so-montar          # .deb (Debian/Ubuntu) , .rpm (Fedora) ou .pkg.tar.zst (Arch) em dist/
bash ferramentas/montar-appimage.sh    # AppImage em dist/. Precisa de um Ubuntu 24.04
```

Sem o `--so-montar`, o primeiro também instala.

Para o Nix, o pacote está em `nix/pacote.nix`, e o `nix build` monta. Os testes estão em [Faxina no NixOS](nixos.md#mexer-no-código).

Trocou ou acrescentou um ícone em `dados/icons`? Rode `bash ferramentas/juntar-icones.sh`. O Faxina lê todos de um arquivo só.

## Como sai uma versão

Ninguém publica na mão:

1. Você abre um pull request. O GitHub testa a lógica, monta os pacotes (`.deb`, `.rpm`, `.pkg.tar.zst` e AppImage) e abre cada um em um Ubuntu 24.04, um Debian 13, um Linux Mint 22, um Fedora e um Arch limpos, passando por todas as telas. No Arch, ele também remove, restaura, limpa e atualiza com o pacman de verdade.
2. No merge para a `main`, tudo é testado de novo.
3. Passou? Ele cria a tag e publica o lançamento com o `.deb`, o `.rpm`, o pacote do Arch e o AppImage. Falhou? Nada é publicado.

O número sobe sozinho no final: de `0.12.0` para `0.12.1`. Para uma mudança maior, escreva o número que quiser em `faxina/__init__.py`, no mesmo pull request, e ele vale.

Se houver um trecho com esse número em [NOVIDADES.md](../NOVIDADES.md), ele vira o texto do lançamento. Mudanças só de documentação não geram versão.
