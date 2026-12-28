<p align="center">
  <img src="docs/imagens/capa.png" alt="Faxina: cuida do seu Linux e mostra tudo antes de apagar" width="100%">
</p>

<p align="center">
  <a href="https://github.com/bezkyn/Faxina/releases/latest"><img src="https://img.shields.io/github/v/release/bezkyn/Faxina?label=vers%C3%A3o&color=0a8f41" alt="Versão mais recente"></a>
  <a href="https://github.com/bezkyn/Faxina/actions/workflows/publicar.yml"><img src="https://img.shields.io/github/actions/workflow/status/bezkyn/Faxina/publicar.yml?label=testes&color=0a8f41" alt="Resultado dos testes"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-MIT-ffd800" alt="Licença MIT"></a>
</p>

<p align="center">
  <a href="https://github.com/bezkyn/Faxina/releases/latest/download/faxina.deb"><b>Baixar .deb</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/bezkyn/Faxina/releases/latest/download/faxina.rpm"><b>Baixar .rpm</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/bezkyn/Faxina/releases/latest/download/faxina.pkg.tar.zst"><b>Baixar para o Arch</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/bezkyn/Faxina/releases/latest/download/Faxina.AppImage"><b>Baixar AppImage</b></a>
  &nbsp;·&nbsp;
  <a href="docs/guia.md">Guia de uso</a>
  &nbsp;·&nbsp;
  <a href="docs/perguntas.md">Perguntas frequentes</a>
  &nbsp;·&nbsp;
  <a href="https://discord.com/invite/9AKK9VEHWb">Discord</a>
</p>

Quem veio do Windows costuma sentir falta de um CCleaner ou de um PrivaZer. No Linux dá para fazer tudo aquilo, só que espalhado em vários comandos e programas.

O Faxina junta essas tarefas em uma janela, em português, para quem nunca abriu um terminal. Ele limpa, mostra o que ocupa espaço, atualiza e remove aplicativos. E sempre conta o que vai fazer antes de fazer.

<p align="center">
  <img src="docs/imagens/limpeza.gif" alt="A limpeza: escolher, conferir a lista e ver a vassoura trabalhar" width="88%">
</p>

<p align="center"><a href="docs/imagens/passeio.mp4"><b>▶ Ver o passeio completo</b></a> (36 segundos, sem som)</p>

## O que ele faz

**Diz se está tudo bem.** A primeira tela olha atualizações, disco, espaço e memória, e põe no alto o que pede atenção.

**Limpa sem susto.** Lixeira, miniaturas, pacotes baixados, sobras e cache. Cada item aparece com nome, lugar e tamanho antes de sair. Também acha as pastas que os programas removidos deixaram para trás.

**Mostra para onde foi o espaço.** Um mapa em blocos, com cores que dizem o que pode apagar, o que conferir antes e no que não mexer. Também acha arquivos grandes, esquecidos em Downloads e fotos repetidas, mesmo com nomes diferentes.

**Remove aplicativos com volta.** Vale para `.deb`, `.rpm`, pacotes do Arch e da AUR, Flatpak, Snap e AppImage. O backup já vem marcado, e se bater o arrependimento é só restaurar.

**Instala o que você baixou.** Arraste o arquivo, mesmo dentro de um `.zip`. O Faxina descobre o que é, diz se serve no seu computador e mostra o que entra e o que sai antes de instalar.

**Atualiza tudo em um botão.** Sistema, Flatpak e Snap, com as correções de segurança primeiro.

**Apaga os rastros do navegador.** São dez navegadores, e você escolhe os sites em que quer continuar conectado. Senhas e favoritos nunca são tocados.

**Protege o que você posta.** A foto do sofá que você vai vender pode levar junto o endereço da sua casa. Ele mostra os dados escondidos em fotos e documentos e cria uma cópia sem eles, para você compartilhar.

**Avisa se tem alguém vendo ou ouvindo você.** Mostra na hora qual programa está com a câmera ou o microfone, e quais estão usando a internet.

**Explica por que está lento.** Ele observa o computador por alguns segundos e aponta quem está pesando.

**Tritura o que ninguém pode recuperar.** Com direito a maquininha:

<p align="center">
  <img src="docs/imagens/triturador.gif" alt="O Triturador em ação" width="88%">
</p>

## Por dentro

<table>
  <tr>
    <td width="50%"><img src="docs/imagens/visao-geral.png" alt="Visão geral"><p align="center">Visão geral</p></td>
    <td width="50%"><img src="docs/imagens/espaco.png" alt="Espaço"><p align="center">Espaço</p></td>
  </tr>
  <tr>
    <td><img src="docs/imagens/revisao.png" alt="Lista do que vai ser apagado"><p align="center">Você confere antes de apagar</p></td>
    <td><img src="docs/imagens/remover.png" alt="Remover com backup"><p align="center">Remover com backup</p></td>
  </tr>
  <tr>
    <td><img src="docs/imagens/privacidade.png" alt="Privacidade"><p align="center">Privacidade</p></td>
    <td><img src="docs/imagens/visao-geral-claro.png" alt="Tema claro"><p align="center">Também tem tema claro</p></td>
  </tr>
</table>

As imagens usam dados de exemplo.

## Instalar

Funciona no **Ubuntu 24.04** ou mais novo, **Zorin OS 18**, **Linux Mint 22**, **Debian 13**, **Fedora** (com DNF5), **Arch Linux** e derivados e **NixOS**. Ainda não funciona em sistemas atômicos, como Bazzite e Silverblue.

1. Baixe o [**faxina.deb**](https://github.com/bezkyn/Faxina/releases/latest/download/faxina.deb) (Ubuntu/Debian), o [**faxina.rpm**](https://github.com/bezkyn/Faxina/releases/latest/download/faxina.rpm) (Fedora) ou o [**faxina.pkg.tar.zst**](https://github.com/bezkyn/Faxina/releases/latest/download/faxina.pkg.tar.zst) (Arch).
2. Dê dois cliques no arquivo e clique em Instalar. No Fedora e no Arch, use o comando logo abaixo.
3. Abra o Faxina pelo menu de aplicativos.

Pelo terminal também dá:

```bash
sudo apt install ./faxina.deb       # Ubuntu, Debian, Zorin e Mint
sudo dnf5 install ./faxina.rpm      # Fedora
sudo pacman -U faxina.pkg.tar.zst   # Arch
nix run github:bezkyn/Faxina        # NixOS, sem instalar
```

No NixOS, veja [como instalar pela configuração](docs/nixos.md).

Quer só experimentar, sem instalar? Use o [**AppImage**](https://github.com/bezkyn/Faxina/releases/latest/download/Faxina.AppImage). O [guia de instalação](docs/instalar.md) mostra cada passo e o que fazer se algo não der certo.

## Dá para confiar?

É a pergunta certa para um programa que apaga coisas.

- Nada sai sem você ver a lista e confirmar.
- Sozinho, ele não limpa nada. O lembrete, se você ligar, só avisa.
- Não há conta, propaganda nem envio de dados.
- Ele se recusa a remover o que o sistema precisa para funcionar.
- A senha é pedida pela janela do próprio sistema. O Faxina não a vê.

A página [o que é apagado](docs/o-que-e-apagado.md) explica cada botão, inclusive os limites. É um projeto novo, então vale o conselho de sempre: tenha cópia do que é importante.

**Foi feito com IA?** Sim. A maior parte do código foi escrita com ajuda de IA. Eu decido o que entra, testo e cuido do projeto. Como é um programa que apaga coisas, prefiro deixar isso claro. O código está todo aberto, e se você achar algo errado, [me conte](https://github.com/bezkyn/Faxina/issues/new/choose).

## Participe

Achou um defeito, não entendeu um texto ou teve uma ideia? [Conte aqui](https://github.com/bezkyn/Faxina/issues/new/choose). Não precisa saber programar.

Para trocar ideia, sugerir ou tirar uma dúvida, também temos um [Discord](https://discord.com/invite/9AKK9VEHWb). Se for um defeito, prefira contar aqui no GitHub, para não se perder na conversa.

Se quiser mexer no código, comece pelo [guia de desenvolvimento](docs/desenvolver.md) e por [como ajudar](CONTRIBUTING.md). O que mudou em cada versão está em [Novidades](NOVIDADES.md).

## Quem faz

- [@bezkyn](https://github.com/bezkyn) idealizou o Faxina e cuida do projeto
- [@jesga06](https://github.com/jesga06) trouxe o suporte ao Fedora, a ordem dos aplicativos, a escolha item por item na Limpeza e a proteção das pastas de rede e da nuvem
- [@v1cferr](https://github.com/v1cferr) trouxe o suporte ao NixOS
- [@meursault03](https://github.com/meursault03) ajustou a limpeza e o backup no pacman e trouxe a análise de outros discos

Ajudou com alguma coisa? O seu @ entra aqui e nos créditos do aplicativo.

## Agradecimentos

O Faxina foi feito com IA, do zero, em Python com GTK 4 e libadwaita, com inspiração no [Stacer](https://github.com/oguzhaninan/Stacer), no [BleachBit](https://www.bleachbit.org), no CCleaner e no PrivaZer. Os ícones são do [Phosphor](https://phosphoricons.com) (MIT).

A licença é a [MIT](LICENSE): use, estude, mude e passe adiante. O AppImage leva junto bibliotecas de outros projetos, cada uma com a sua licença, em `usr/share/licencas`.
