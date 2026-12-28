# Faxina no NixOS

No NixOS, os programas e os serviços vêm de uma configuração, e não de um gerenciador como o apt. O Faxina respeita isso: ele mostra, limpa o que é seu e deixa para a configuração o que é dela.

Se você tem o Nix em outra distribuição, como o Ubuntu ou o Fedora, o Faxina continua igual.

## Experimentar sem instalar

```bash
nix run github:bezkyn/Faxina
```

Se o Nix reclamar de recurso experimental, acrescente `--extra-experimental-features 'nix-command flakes'` depois de `nix`.

## Instalar

Com flakes, no `flake.nix` do seu sistema:

```nix
{
  inputs.faxina.url = "github:bezkyn/Faxina";
  inputs.faxina.inputs.nixpkgs.follows = "nixpkgs";
}
```

E na configuração do NixOS:

```nix
{ inputs, pkgs, ... }:
{
  environment.systemPackages = [ inputs.faxina.packages.${pkgs.stdenv.hostPlatform.system}.default ];
}
```

O `inputs` chega aí se você passar `specialArgs = { inherit inputs; };` para o `nixosSystem`. No Home Manager é a mesma linha, em `home.packages`, com `extraSpecialArgs`.

Só na sua conta, sem mexer na configuração:

```bash
nix profile install github:bezkyn/Faxina
```

Para limpar os registros e os relatórios de falha, o Faxina pede a sua senha pelo `pkexec`. Desde o NixOS 26.11 ele vem desligado, e só algumas áreas de trabalho, como o GNOME, ligam por conta própria. Nas outras, ponha na configuração:

```nix
security.polkit.enablePkexecWrapper = true;
```

Quem atualiza o Faxina é o Nix, por onde você instalou: `nix flake update faxina` na sua configuração, ou `nix profile upgrade`. O Faxina avisa quando sai uma versão, mas não se troca sozinho.

## O que muda em cada tela

| Tela          | No NixOS                                                                                     |
|---------------|----------------------------------------------------------------------------------------------|
| Limpeza       | Lixeira, cache, rastros, peças do Flatpak sem uso, relatórios de falha e registros           |
| Sobras        | Só as de Flatpak e Snap. O NixOS não anota quais programas saíram, então o resto fica quieto |
| Atualizações  | Só os Flatpaks. O NixOS se atualiza pela configuração                                        |
| Aplicativos   | Flatpak, AppImage e o que você pôs à mão. O que vem da configuração não aparece              |
| Instalar      | Flatpak, se estiver ligado. AppImage, com `programs.appimage` ligado, `enable` e `binfmt`    |
| Inicialização | Liga e desliga, menos o que o Home Manager criou                                             |
| Serviços      | Só mostra. Eles se ligam e desligam na configuração                                          |
| Repositórios  | Não aparece                                                                                  |
| Visão geral   | Avisa para reiniciar quando o próximo início usa outro kernel                                |

O lembrete de limpeza só aparece com o Faxina instalado. Aberto por `nix run`, ele não tem um endereço fixo para o sistema chamar.

## O que o Faxina não faz

- **Não limpa a loja do Nix.** O que ele guarda em `/nix/store` fica como está. No mapa do disco, a loja aparece junto com as outras partes do sistema, sem botão para apagar.
- **Não apaga versões anteriores do sistema.** São elas que deixam voltar atrás se uma mudança der errado.
- **Não mexe na sua configuração** e nunca refaz o sistema.

## Não deu certo?

**O ícone não aparece na barra, e o Faxina não está no menu.** Com `nix run`, ele abre sem ser instalado, e o sistema não acha o ícone nem o atalho. Instalado, os dois aparecem.

**Um AppImage não abre.** Ligue na configuração e refaça o sistema:

```nix
programs.appimage = { enable = true; binfmt = true; };
```

**A limpeza diz que o NixOS não deixou pedir a senha.** Ligue `security.polkit.enablePkexecWrapper`, como está em [Instalar](#instalar). Se a janela da senha não aparece, falta um agente do polkit na sua sessão, comum no Hyprland e parecidos.

## Mexer no código

```bash
nix develop                                  # Python, GTK e as ferramentas, sem instalar nada no sistema
python3 faxina.py                            # dentro dele, abre o Faxina da pasta
python3 testes/teste_fontes.py               # testes da lógica
nix build                                    # monta o pacote em ./result
nix flake check                              # tudo, com uma máquina virtual NixOS
python3 -B -m faxina.fotos                   # uma foto de cada tela, em fotos/, com dados inventados
```

Um arquivo novo só entra no pacote depois de um `git add`: o flake enxerga apenas o que o git conhece.

A máquina virtual de `nix/teste-nixos.nix` abre todas as telas em um NixOS inteiro e some no fim. É o lugar certo para testar o que apaga ou pede senha.

O pacote foi testado em x86_64. Em aarch64 ele é avaliado, mas ninguém rodou ainda. Rodou? [Conte aqui](https://github.com/bezkyn/Faxina/issues/new/choose).
