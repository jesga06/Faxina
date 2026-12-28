# Perguntas frequentes

### O Linux precisa de limpeza?

Precisa bem menos que o Windows, e ninguém precisa limpar todo dia. O que costuma crescer é lixeira esquecida, pacote baixado, cache e vídeo repetido. Em um disco de 128 GB, isso aparece.

### Vai deixar meu computador mais rápido?

Limpar arquivo raramente deixa. O que ajuda é ver o que está pesando na hora, em **Descobrir por quê**, e desligar o que abre junto com o sistema. Espaço livre faz diferença mesmo quando o disco está quase cheio.

### Posso confiar? E se ele apagar algo errado?

Você vê a lista antes, e o que é arrumação comum vai para a lixeira ou tem backup. O código é aberto. A página [o que é apagado](o-que-e-apagado.md) explica cada categoria.

Ainda assim, é um projeto novo. Mantenha uma cópia do que é importante em outro lugar, com ou sem o Faxina.

### Ele manda algum dado meu para a internet?

Não. Não há conta, estatística nem propaganda.

Ao abrir, no máximo uma vez por hora, ele pergunta ao GitHub qual é a versão mais nova do Faxina. É como visitar a página do projeto: o GitHub vê o endereço da sua internet, e mais nada. Se preferir, desligue **Procurar sozinho** no fim da tela Atualizações e use o botão só quando quiser.

### Funciona no Fedora, no Arch, no NixOS ou no openSUSE?

No **Fedora com DNF5**, no **Arch** (e derivados) e no [**NixOS**](nixos.md), sim. No openSUSE e em outras famílias, ainda não. Preferi suportar bem alguns sistemas a funcionar pela metade em todos.

### Funciona no Bazzite ou no Silverblue?

Ainda não. Nesses sistemas, chamados de atômicos, a parte principal fica protegida e os programas são instalados de outro jeito. O Faxina avisa e não abre.

### Foi feito com IA?

Sim. A maior parte do código foi escrita com ajuda de IA. Eu decido o que entra, testo e cuido do projeto. O código está todo aberto para quem quiser conferir.

### E a AUR?

O Faxina mostra, remove e faz backup do que você instalou da AUR. O backup precisa do arquivo que o yay ou o paru montou, então, se você limpou o cache deles, ele avisa que não dá.

Atualizar os programas da AUR continua com o yay ou o paru. Cada atualização roda uma receita escrita por outra pessoa, e é você quem deve ler antes.

### Por que no Arch não dá para atualizar só um programa?

Porque o próprio Arch não suporta isso. Os programas são feitos para andar juntos, e atualizar um sozinho pode quebrar os outros. Por isso o Faxina atualiza tudo de uma vez, e a busca por novidades usa uma lista separada, sem mexer na do sistema.

### Por que não está na Flathub?

Um Flatpak roda isolado, e isso é bom para quase todo programa. Um que precisa instalar pacotes, ler registros e remover aplicativos teria que furar esse isolamento em todo lugar.

### Tem em inglês?

Ainda não. Ele nasceu em português.

### É uma versão nova do Stacer?

Não. O Stacer foi uma das inspirações, com o CCleaner e o PrivaZer, mas o Faxina foi escrito do zero, em Python com GTK 4. Não usa código dele.

### Onde ficam os backups? Eles ocupam muito?

Em `~/.local/share/faxina/backups`. Cada um tem mais ou menos o tamanho do programa removido. O botão **Backups**, na tela Aplicativos, mostra o total e deixa apagar um por um.

### Removi um programa e me arrependi. E agora?

Se o backup estava marcado, abra **Aplicativos > Backups** e clique em **Restaurar**.
