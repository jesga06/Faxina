# Novidades

O que mudou em cada versão, contado para quem usa.

## 0.24.0

Agora você escolhe item por item o que sai na Limpeza, e as pastas da nuvem ficam protegidas. As duas coisas são do [@jesga06](https://github.com/jesga06). 💙

- **Desmarque o que quer guardar.** Na revisão, abra a categoria e tire só aquele item. O total muda na hora. O que o sistema limpa de uma vez só, como os pacotes baixados, continua sendo tudo ou nada.
- **Botões Padrão e Nenhum**, para voltar ao recomendado ou começar do zero.
- **Pastas de rede e da nuvem ficam intactas.** Quem usa rclone, sshfs, NFS ou parecido pode ficar tranquilo: o Faxina não mede, não apaga e não tritura nada lá dentro.
- **Para quem programa:** a Limpeza mostra os caches do pip, npm, cargo, Go, Gradle e outros. Já vêm desmarcados.
- **O que não serve para o seu computador some da lista**, como Snap em quem não usa Snap.

## 0.23.0

Os outros discos agora aparecem no Espaço, e a limpeza no Arch ficou mais cuidadosa. As duas coisas são do [@meursault03](https://github.com/meursault03). 💙

- **Veja o que ocupa os outros discos.** Em Espaço, clique em **Outros discos** e escolha um SSD, HD ou pendrive. Aparecem as maiores pastas e os arquivos grandes. Essa tela só mostra, não apaga nada.
- **No Arch, a limpeza segue a configuração do pacman.** Se você pediu para ele guardar mais versões dos pacotes, a lista do Faxina respeita isso.
- **Os instaladores da AUR ficam.** As pastas do yay, paru, pikaur e pamac não saem mais na limpeza do cache, porque podem ter a única cópia para recuperar um programa.
- **O Faxina tem um Discord.** Está no menu, em **Conversar no Discord**. Apareça para tirar dúvidas e dar ideias.

## 0.22.2

Um conserto para quem usa Arch. Quem achou e corrigiu foi o [@meursault03](https://github.com/meursault03).

- **Pacotes baixados: a lista mostra tudo o que vai sair.** Quem configurou mais de uma pasta para o pacman guardar os pacotes via só a padrão, mas a limpeza passava por todas.
- Se uma das pastas não puder ser lida, como a de um disco desconectado, o Faxina nem oferece essa limpeza.
- Se a lista mudar depois que você revisou, ele para sem apagar nada.
- **O backup procura nas mesmas pastas**, sem baixar de novo o que você já tem.

## 0.22.1

Um conserto importante na Limpeza. Obrigado ao MatFerrari, que avisou no Reddit. 💙

- **O cache que tem um programa dentro não sai mais.** Alguns programas, como o Orca, se instalam na pasta de cache, que deveria guardar só coisa descartável. A Limpeza apagava a pasta, e o programa parava de abrir.
- O Faxina agora confere os atalhos, os comandos, o que abre junto com o computador e os programas que estão abertos. Se algum deles precisa de uma pasta do cache, ela fica.
- **A revisão mostra o que não vai ser apagado**, com o nome do programa que precisa daquilo.
- **NixOS:** ligar de novo um item da Inicialização não apaga mais um arquivo que você personalizou.

Se um programa seu parou de abrir depois de uma limpeza, abra ou instale ele de novo pelo site oficial.

## 0.22.0

O Faxina chegou ao **NixOS**! ❄️ Quem trouxe foi o [@v1cferr](https://github.com/v1cferr).

- **Experimente sem instalar**, com `nix run github:bezkyn/Faxina`. Para instalar pela configuração, veja o [guia do NixOS](docs/nixos.md).
- **Cada tela respeita o NixOS.** O que vem da configuração aparece explicado, em vez de virar um botão que não funciona.
- **Mais cuidado com as sobras.** Se o programa também veio do Nix ou do Home Manager, a pasta dele não aparece como sobra, em qualquer sistema.

## 0.21.2

Consertos que valem para todos os sistemas. O primeiro é o mais importante.

- **Sem a senha, nada é apagado.** Com a senha errada, a Limpeza ainda esvaziava a lixeira e o que mais estivesse marcado. Atualizar tudo ainda mexia nos Flatpaks. Agora os dois param e dizem o motivo.
- **O Histórico conta o que saiu** mesmo quando uma parte da limpeza falha.
- **Registros antigos: sai só o que você viu.** Um arquivo antigo com registros recentes podia sair junto, sem estar na lista.
- **Flatpak desligado não é Flatpak removido.** As pastas dos programas que continuam no computador ficam fora das sobras.
- **Desligar na Inicialização agora vale em todo lugar.** No KDE, no Hyprland e em outros, o aplicativo continuava abrindo.
- **Restaurar e remover avisam até terminar.** Um Flatpak da loja é baixado de novo ao restaurar, e a tela parecia travada.
- **Zen e LibreWolf aparecem em Privacidade** também quando guardam os perfis em `~/.config`, como as versões novas fazem.
- **Hyprland, sway e parecidos:** Processos não oferece mais encerrar a sua sessão.

## 0.21.1

Consertos para quem baixa um `.flatpak` direto do site do programa.

- **Agora ele instala.** O Faxina clicava em instalar, e aparecia só "Nada foi instalado", sem nem pedir a senha.
- **Mostra o nome certo do programa** e avisa quando ele pede acesso aos seus arquivos.
- **Um arquivo mais novo atualiza** o programa que você já tem.
- **O backup desses programas funciona.** Eles não estão em nenhuma loja, então o Faxina guarda uma cópia inteira.
- **Snap instalado por arquivo:** o Faxina avisa que não consegue fazer backup, em vez de prometer o que não dá.
- Quando você desiste na hora da senha, a mensagem diz isso.

## 0.21.0

O que ficou para trás dos programas que você já tirou. A ideia veio de quem testou e comentou. 💙

- **Sobras de programas removidos.** Em **Limpeza**, o Faxina acha as pastas de programas que já saíram, mesmo os que você tirou sem ele. Vale para Flatpak, Snap e os programas do sistema.
- **Você escolhe uma por uma.** Nada vem marcado. Cada pasta mostra o nome, o lugar, o tamanho e a data, e dá para abrir e olhar antes.
- **Ele avisa quando pode ter algo importante**, como senhas, conversas, e-mails ou jogos salvos, e pede uma confirmação a mais.
- **Vai para a lixeira, e dá para desfazer** na hora.
- **Só aparece o que ele tem certeza.** Se algum programa ainda usa a pasta, ou se ela mudou depois da remoção, ela nem entra na lista.
- **Peças do Flatpak sem uso.** Quando você remove um Flatpak, as peças que vieram com ele ficam, e podem passar de 1 GB. Agora dá para limpar.
- "Pacotes que sobraram" agora diz também **órfãos**, que é o nome que muita gente procura.
- **Abre mais rápido com o Snap parado.** Se o Snap estava instalado e desligado, o Faxina ficava esperando por ele.
- Na janela bem estreita, a Limpeza não corta mais a borda.
- **Bazzite, Silverblue e outros sistemas atômicos.** O Faxina ainda não funciona neles. Agora ele explica o motivo e não abre, em vez de tentar e dar erro no meio do caminho.
- **Feito com ajuda de IA.** Isso agora está escrito no README e nas perguntas frequentes, para todo mundo saber antes de instalar.

## 0.20.0

Duas novidades grandes: dá para **instalar** programas pelo Faxina, e ele chegou ao **Arch**! 🎉

### Instalar um arquivo

- Baixou um programa e não sabe o que fazer com ele? Em **Aplicativos**, clique em **Instalar um arquivo**. Funciona com `.deb`, `.rpm`, pacote do Arch, AppImage, Flatpak e Snap.
- **Falta o Flatpak ou o Snap no computador?** Ele oferece instalar e continua de onde parou, sem terminal.
- **Pode estar dentro de um `.zip`.** Ele abre, acha o instalador e já marca o melhor para o seu computador.
- **Você vê tudo antes.** O que entra, o que sai, quanto ocupa e se dá para confirmar quem fez. Se fosse tirar algo essencial do sistema, ele bloqueia.
- **É de outro sistema?** Ele explica por que não serve e diz qual arquivo procurar.
- AppImage vai para uma pasta só dele e aparece no menu, com nome e ícone.
- A tela já mostra o que você tem em Downloads. E dá para abrir um pacote com o Faxina clicando nele com o botão direito.

### Arch

- Vê, remove com backup, limpa e atualiza os programas do Arch e dos derivados dele, como o EndeavourOS.
- **AUR também.** O que você instalou por lá aparece marcado, sai com backup e volta. Atualizar continua com o yay ou o paru.
- **Do jeito que o Arch pede.** A atualização é sempre completa, e procurar novidades não mexe na lista do sistema.
- **Backup de qualquer versão.** Se o pacote não estiver mais guardado, ele busca no arquivo histórico do Arch.
- Depois de atualizar o kernel, a Visão geral avisa que é hora de reiniciar.
- **Mais cuidado com o Xfce.** O Faxina explica o que você perde ao remover ou desligar uma peça da área de trabalho, e pergunta antes.
- Tem um pacote só para ele, o `faxina.pkg.tar.zst`, que também se atualiza pelo próprio Faxina.

## 0.19.0

- **Mapa do disco.** A tela **Espaço** agora mostra o computador em blocos: quanto maior o bloco, mais espaço ele ocupa. Clique em um e veja o que tem dentro.
- **Cores que dizem o que fazer.** Verde é **Pode apagar**, amarelo é **Confira antes** e vermelho é **Não mexa**. O botão **i** explica cada uma, e ao clicar em um bloco o Faxina conta o porquê.
- **O que pode sair.** Uma lista só com cópias idênticas e instaladores de programas que você já tem. Nada vem marcado, quem escolhe é você.
- **Desfazer.** Mandou para a lixeira e se arrependeu? O botão aparece na hora e traz o arquivo de volta para o lugar.
- **Nada sai sem confirmar.** Antes de tirar qualquer arquivo, o Faxina mostra o nome, o tamanho e a pasta, e confere tudo de novo. O que está em vermelho é travado.
- A tela já abre com o último resultado e se atualiza sozinha.

## 0.18.0

- **Coloque os aplicativos em ordem.** Clique em Aplicativo, Atualizado ou Tamanho, no alto da lista. Ficou fácil achar o que ocupa mais espaço. Quem trouxe foi o [@jesga06](https://github.com/jesga06), de novo. Valeu demais!
- **Etiqueta Novo.** Quem chegou nos últimos sete dias aparece marcado na lista.
- **AppImage no menu.** Em **Atualizações**, ligue **Mostrar no menu de aplicativos** e abra o Faxina como qualquer outro programa.
- Nomes com acento ficam no lugar certo da lista, e a busca acha a Câmera mesmo se você digitar "camera".
- Na janela bem estreita, as telas não aparecem mais cortadas do lado direito.
- O aviso ao remover o atualizador e a janela de aparência do Zorin agora diz o que eles fazem.

## 0.17.0

- **Créditos de quem faz.** Em **Sobre o Faxina**, Créditos, agora aparecem o [@bezkyn](https://github.com/bezkyn), que idealizou o projeto, e quem contribuiu. O primeiro é o [@jesga06](https://github.com/jesga06), que trouxe o Fedora.
- **Versão nova aparece mais rápido.** O Faxina procura quando você abre, no máximo uma vez por hora. Antes era uma vez por dia.

## 0.16.0

O Faxina chegou ao **Fedora**! 🎉 Quem trouxe foi o [Jessé (@jesga06)](https://github.com/jesga06). Muito obrigado!

- Vê, remove com backup, limpa e atualiza os programas do Fedora, do mesmo jeito que já fazia no Ubuntu, no Zorin, no Mint e no Debian.
- Tem um pacote só para ele, o `faxina.rpm`, que também se atualiza pelo próprio Faxina.
- Aplicativos feitos para outras áreas de trabalho, como o KDE, agora aparecem quando você usa uma delas.

## 0.15.0

- **Mais cuidado com o que veio com o sistema.** Ao remover a loja de aplicativos, o terminal ou outra ferramenta assim, o Faxina conta em palavras simples o que vai deixar de funcionar. O botão só libera depois que você marcar **Entendi e quero remover mesmo assim**, e o sistema ainda pede a sua senha. O backup continua valendo.
- Programas comuns que vieram junto, como a calculadora, mostram que dá para remover sem susto.

O que é essencial continua bloqueado, como antes.

## 0.14.1

- **Os ícones não somem mais.** Se os arquivos do Faxina saíssem do lugar com ele aberto, os desenhos dos botões viravam uma folhinha com aviso até você abrir de novo.
- **Remover o próprio Faxina** agora avisa que é ele mesmo, e ele fecha quando termina.
- **Procurar versão nova** também está no menu, no alto à esquerda.

## 0.14.0

O Faxina agora avisa quando sai uma versão nova dele e se atualiza por aqui mesmo.

- **Versão nova em um clique.** No fim da tela **Atualizações** tem uma parte só dele. Quando sai uma versão, ele avisa, e você clica em **Atualizar**. Vale para o `.deb` e para o AppImage.
- **Você decide se ele procura.** Ele olha uma vez por dia, e a chave **Procurar sozinho** desliga isso. O botão continua funcionando.
- Antes de instalar, ele confere se o arquivo é igual ao que foi publicado. Se vier incompleto, a versão que você tem fica no lugar.

Da 0.13 para esta ainda é preciso baixar na mão. É a última vez.

## 0.13.0

A tela **Privacidade** cresceu e ganhou duas abas.

- **Antes de postar.** Sabe a foto do sofá que você vai vender na internet? Ela pode levar junto o endereço da sua casa, sem aparecer em lugar nenhum. O Faxina mostra o que está escondido e faz uma cópia sem isso, para você postar ou enviar. A sua foto continua como está, com a data e o lugar que o seu álbum usa, e a cópia não perde qualidade. Vale para JPG, PNG, WebP, PDF, Word, Excel, PowerPoint e LibreOffice.
- **Câmera e microfone.** Mostra na hora se algum programa pode estar vendo ou ouvindo você, e quais estão usando a internet.

O `.deb` agora instala junto o `qpdf`, um programa pequeno que abre os PDFs.

## 0.12.0

O Faxina chegou 🧹

Quando vim para o Linux, senti falta de um programa que cuidasse do computador sem me mandar abrir o terminal. O Faxina nasceu disso.

Ele limpa o que está sobrando, mostra o que está enchendo o disco, atualiza o sistema e remove aplicativos. Se você se arrepender de ter removido um, dá para trazer de volta. E antes de apagar qualquer coisa, ele mostra a lista e espera o seu ok.

É a primeira versão, então pode ter um defeito ou outro. Se achar algum, ou se um texto ficar confuso, [me conta](https://github.com/bezkyn/Faxina/issues/new/choose). Ajuda muito.

### O que já vem nela

- **Visão geral** que diz se o computador está bem, sem termo técnico
- **Limpeza** que mostra cada item antes de apagar
- **Espaço**, com arquivos grandes, esquecidos e repetidos
- **Atualizações** do sistema, do Flatpak e do Snap em um botão só
- **Privacidade** para dez navegadores, com os sites em que você continua conectado
- **Triturador** para o que ninguém pode recuperar
- **Aplicativos** de todo tipo, removidos com backup e restaurados com um clique
- Inicialização, histórico, processos, serviços e repositórios
- Temas claro e escuro, e um lembrete que só avisa
