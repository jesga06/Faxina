# Guia de uso

Um passeio pelas telas, na ordem do menu.

## Visão geral

![Visão geral](imagens/visao-geral.png)

É a tela de "está tudo bem?". Ela olha atualizações, espaço, saúde do disco e memória, e coloca no alto o que pede atenção. Cada aviso tem um botão que leva direto para onde resolver.

Mais abaixo fica **Descobrir por quê**, para quando o computador estiver lento. Clique bem na hora da lentidão, com os programas abertos. Em uns cinco segundos ele diz o que está pesando.

## Limpeza

![Limpeza](imagens/limpeza.png)

Marque o que quer limpar e clique em **Limpar selecionados**. Antes de qualquer coisa sair, você vê a lista:

![Revisão antes de apagar](imagens/revisao.png)

Use **Padrão** para voltar ao que já vem marcado ou **Nenhum** para desmarcar tudo de uma vez. Na janela de revisão, dá para desmarcar itens individuais dentro de cada categoria (exceto as que o sistema limpa em bloco). Na dúvida, fique com o que já vem marcado. A [lista completa do que cada categoria apaga](o-que-e-apagado.md) está em outra página.

### Sobras de programas removidos

![Sobras de programas removidos](imagens/sobras-removidos.png)

Quando um programa sai, a pasta com as configurações e os dados dele costuma ficar. No fim da tela Limpeza, clique em **Ver** para achar essas pastas, até as de programas que você removeu sem o Faxina. Marque as que não quer mais, confirme, e elas vão para a lixeira.

O triângulo avisa que pode ter algo importante lá dentro, como senhas ou jogos salvos. O botão da pastinha abre para você olhar antes.

## Espaço

![Espaço](imagens/espaco.png)

Mostra para onde foi o seu disco. Quanto maior o bloco, mais espaço ele ocupa. Clique em um para ver o que tem dentro:

![Dentro de Vídeos](imagens/espaco-dentro.png)

A cor diz o que fazer, e ao clicar o Faxina explica o motivo:

- 🟢 **Pode apagar:** é uma cópia idêntica ou o instalador de um programa que você já tem.
- 🟡 **Confira antes:** é um arquivo seu, sem nada de errado. Só você sabe se ainda quer.
- 🔴 **Não mexa:** o computador ou os programas precisam dele. Fica travado.

Pode clicar à vontade, olhar não apaga nada. O botão **i** mostra essa explicação na própria tela.

Em **Ver o que é** fica a lista do que pode sair sem fazer falta. Nada vem marcado:

![O que pode sair](imagens/espaco-pode-sair.png)

As outras abas são:

- **Arquivos grandes:** tudo acima de 100 MB.
- **Pastas:** quanto cada uma ocupa.
- **Esquecidos em Downloads:** cópias, instaladores já usados e arquivos parados há mais de seis meses.
- **Repetidos:** fotos, vídeos, músicas e documentos iguais. Compara o conteúdo, então acha a cópia mesmo com outro nome.

O Faxina sempre pergunta antes de tirar um arquivo e mostra o nome, o tamanho e a pasta. Ele vai para a lixeira, e o botão **Desfazer** traz de volta na hora.

![Arquivos repetidos](imagens/repetidos.png)

## Atualizações

![Atualizações](imagens/atualizacoes.png)

Junta as novidades do sistema, do Flatpak e do Snap em um botão só, com as correções de segurança em primeiro lugar. Enquanto atualiza, o computador não entra em suspensão.

A parte **O próprio Faxina** mostra se já saiu uma versão nova dele e instala em um clique. Ele procura quando você abre, no máximo uma vez por hora, e dá para desligar.

## Privacidade

![Privacidade](imagens/privacidade.png)

Apaga o rastro dos navegadores. Se o navegador estiver aberto, o Faxina avisa que vai fechá-lo.

Antes de apagar cookies, vale abrir **Sites que continuam conectados** e marcar o seu e-mail e o que mais você usa todo dia.

### Antes de postar

![Antes de postar](imagens/antes-de-postar-inicio.png)

Uma foto guarda, sem mostrar, onde e quando foi tirada e com qual aparelho. Um documento guarda o seu nome. Para você isso é útil: é assim que o álbum organiza as fotos. Para um desconhecido, pode ser o endereço da sua casa.

Arraste os arquivos, veja o que eles contam e clique em **Criar cópia para postar**. Surge um arquivo novo ao lado do original, com "(sem dados)" no nome. Poste ou envie esse. O original continua igual.

![O que os arquivos contam](imagens/antes-de-postar.png)

Boa hora de usar: antes de anunciar algo para vender, mandar um currículo ou postar uma foto de casa.

### Câmera e microfone

![Câmera e microfone](imagens/camera-e-microfone.png)

Mostra se algum programa está com a sua câmera ou o seu microfone ligado. Em uma chamada de vídeo é normal. Se você não está em nenhuma, feche o programa que aparecer.

Embaixo ficam os programas que estão usando a internet. Isso também é normal para quase todos. Desconfie de um que você não conhece.

Esta aba só mostra. Para fechar um programa, clique em **Fechar um programa**.

## Triturador

![Triturador](imagens/triturador.png)

Para o que ninguém pode recuperar: a foto do documento, o contrato antigo, o HD externo que você vai vender. Arraste os arquivos, confira a lista e confirme. **Não tem volta.**

## Aplicativos

![Aplicativos](imagens/aplicativos.png)

Tudo o que está instalado, venha de onde vier. Clique em **Aplicativo**, **Atualizado** ou **Tamanho** para mudar a ordem, e de novo para inverter. A data é a da última vez que o programa foi instalado ou atualizado.

Quem chegou há menos de sete dias ganha a etiqueta **Novo**. A conta começa no dia em que o Faxina viu o programa pela primeira vez, e essa lista fica só no seu computador.

Na lixeirinha, você remove com backup:

![Remover com backup](imagens/remover.png)

Se for uma ferramenta que veio com o sistema, como a loja ou o terminal, o Faxina explica o que vai deixar de funcionar, e o botão só libera depois que você confirmar que entendeu. O que é essencial ele não remove.

Para trazer de volta, use o botão **Backups**, no alto da lista, ou a tela **Histórico**.

### Instalar um arquivo

![Instalar um arquivo](imagens/instalar.png)

Clique em **Instalar um arquivo**, ao lado da busca. Arraste o que você baixou ou escolha na lista de Downloads. Vale para `.deb`, `.rpm`, pacote do Arch, AppImage, Flatpak e Snap, soltos ou dentro de um `.zip`.

Antes de instalar, o Faxina mostra o que entra, o que sai e quanto ocupa:

![Conferir antes de instalar](imagens/instalar-conferir.png)

- **Não dá para confirmar quem fez** aparece na maioria dos arquivos baixados. Não quer dizer que é perigoso, mas o Faxina não consegue garantir. Baixe sempre do site oficial.
- **Arquivo de outro sistema** não é instalado. Converter um pacote de um sistema para outro é um jeito conhecido de quebrar o computador.
- **Flatpak e Snap** precisam de uma peça do sistema. Se ela faltar, o Faxina oferece instalar e continua daí. O Snap tem três exceções: o Linux Mint bloqueia de propósito, o Arch não tem nos repositórios oficiais, e o NixOS não tem o Snap. Nesses três, ele explica e sugere outro caminho.
- **AppImage** vai para a pasta `AppImages`, na sua pasta pessoal, e entra no menu. Não precisa de senha.
- **`.run`, `.sh` e `.exe`** não são instalados, e ele explica o motivo.

## Inicialização

O que abre junto com o computador. Desligar aqui não desinstala nada, e dá para ligar de novo quando quiser.

## Histórico

![Histórico](imagens/historico.png)

O que o Faxina fez, dia por dia. Só existe no seu computador, e você pode apagar. O Triturador anota apenas quantos arquivos foram, sem os nomes.

## Avançado

Fica recolhido de propósito. Tem **Processos**, **Serviços**, **Repositórios** e **Este computador**. O que é essencial aparece com um cadeado e não pode ser desligado. Se não souber o que uma linha faz, deixe como está.

No NixOS, algumas telas mudam: veja [o que é diferente](nixos.md).

## Preferências

No menu de três linhas, ou com `Ctrl` + `,`:

- tema claro, escuro ou igual ao do sistema;
- lembrete toda semana ou todo mês, só quando houver mais de 1 GB para limpar;
- pastas protegidas, que a Limpeza nunca toca.

## Atalhos

| Teclas | O que fazem |
|---|---|
| `F5` ou `Ctrl` + `R` | Atualizar |
| `Ctrl` + `,` | Preferências |
| `Ctrl` + `Q` | Sair |
