# O que o Faxina apaga, e o que ele nunca toca

Entregar a limpeza do computador para um programa pede confiança. Esta página conta o que acontece em cada botão.

## As regras que valem sempre

- **Você vê antes.** Toda limpeza abre uma lista com o nome, o lugar e o tamanho de cada item. Nada sai antes de você confirmar.
- **Só sai o que estava na lista.** Se um arquivo chegar à lixeira depois da revisão, ele fica. A exceção são os pacotes baixados, os pacotes que sobraram, os relatórios de falha, os registros antigos e os documentos recentes, que são limpos em bloco; nas demais categorias, dá para desmarcar itens individuais na revisão.
- **Sozinho, ele não apaga nada.** O lembrete só avisa.
- **Nada sai do seu computador.** Não há conta, estatística nem envio de dados. A internet serve para buscar atualizações e baixar pacotes. Ao abrir, no máximo uma vez por hora, o Faxina também pergunta ao GitHub qual é a versão mais nova dele, sem mandar nada sobre você. Dá para desligar em **Atualizações**.
- **Pastas remotas ficam intactas.** Pastas de rede ou da nuvem montadas no computador (como `rclone`, `sshfs`, `nfs` e `cifs`) nunca são varridas nem apagadas na Limpeza, em Espaço, nas sobras de aplicativos ou no Triturador.

## Limpeza

| Categoria | O que é | Já vem marcada |
|---|---|:---:|
| Lixeira | O que você já tinha apagado | ✓ |
| Lixeira de pendrives e HDs | A sua lixeira em cada disco conectado | |
| Miniaturas | Imagens pequenas das pastas. Voltam quando você abre a pasta | ✓ |
| Cache de aplicativos | Arquivos temporários. Alguns programas abrem mais devagar na primeira vez | |
| Pacotes baixados | Instaladores que o apt ou o dnf5 já usou. No Arch, preserva as versões instaladas e, quando configurado, as dos repositórios. Se o pacman permitir apagar a versão instalada, o Faxina não oferece essa limpeza | ✓ |
| Pacotes que sobraram (órfãos) | Vieram com programas que você não tem mais. No Arch, quem tem ícone no menu fica | |
| Peças do Flatpak sem uso | As que o próprio Flatpak diz que nenhum programa usa. Se precisar, ele baixa de novo | |
| Versões antigas de Snap | Guardadas para voltar atrás | |
| Relatórios de falha | Só interessam a quem desenvolve | |
| Registros antigos | Com mais de 7 dias | |
| Documentos recentes | Só a lista. Os documentos ficam | |
| Recentes dos programas | VLC, LibreOffice, mpv e Editor de Texto | |
| Histórico do terminal | Os comandos que você digitou | |
| Atalhos quebrados | Itens do menu que abrem programas que não existem mais | |
| Caches de desenvolvimento | Downloads recriáveis de pip, uv, poetry, npm, yarn, pnpm, cargo, go e gradle. Binários e modelos de IA não são tocados | |

Categorias que não se aplicam ao sistema ou às ferramentas instaladas ficam ocultas.

### O que fica mesmo dentro do cache

- **Instaladores no Arch.** As pastas do yay, paru, pikaur e pamac ficam guardadas porque podem conter a única cópia para recuperar um programa.

- Modelos de inteligência artificial: huggingface, torch, whisper, ollama, lm-studio, gpt4all e kagglehub. São grandes e demoram para baixar.
- A pasta do rclone, que pode ter arquivos seus ainda a caminho da nuvem.
- Os navegadores de teste do Playwright.
- **Pastas com um programa dentro.** Alguns programas se instalam no cache. Se um atalho, um comando, algo que abre junto com o computador ou um programa aberto depende da pasta, ela fica, e a revisão mostra qual programa precisa dela.
- Qualquer pasta que você colocar em **Preferências > Pastas protegidas**.

### Sobras de programas removidos

São as pastas de configurações e dados de programas que já saíram. Aqui a escolha é sempre sua: nada vem marcado, e o que você tirar vai para a lixeira, com a opção de desfazer.

Uma pasta só aparece quando dá para provar que ela sobrou:

- **Flatpak e Snap:** cada programa tem uma pasta com o próprio nome. Se ele não está instalado, a pasta sobrou. Se o Flatpak ou o Snap não responder, o Faxina não mostra nada.
- **Programas do sistema:** o apt, o dnf5 ou o pacman anotou que aquele programa foi removido, a pasta tem exatamente o mesmo nome, e nada que ficou instalado usa esse nome.
- **AppImage e instalados à mão:** só os que você removeu pelo próprio Faxina.
- **NixOS:** só as de Flatpak e Snap. Ele não anota quais programas saíram, então o Faxina deixa as outras pastas quietas.

Se o mesmo programa veio do Nix ou do Home Manager, em qualquer sistema, a pasta dele também fica.

**Fica de fora:** o que mudou depois da remoção, porque alguém ainda usa; pastas de uso geral, como as do tema e das senhas do sistema; e as suas pastas protegidas.

Se a pasta pode ter senhas, e-mails, conversas ou jogos salvos, o Faxina avisa e pede uma confirmação a mais. Se você usa a mesma pasta pessoal em dois sistemas instalados no computador, confira antes: o programa pode estar no outro.

## Espaço

Em **Outros discos**, você escolhe qual disco analisar. Dá para ver as pastas e os arquivos grandes, inclusive em discos que só permitem leitura. Essa tela não apaga nada. A análise ignora itens ocultos na raiz, pastas sem acesso e outros discos montados dentro do escolhido.

Só sai arquivo da sua pasta pessoal, um por um, sempre com confirmação e sempre para a lixeira. Dá para desfazer na hora.

- **Nunca apaga** pastas inteiras, arquivos do sistema, configurações dos programas, AppImages nem o que está em uma pasta que você protegeu.
- **Pode apagar** só aparece quando ele tem certeza: o conteúdo é idêntico ao de outro arquivo que fica, ou é o instalador de um programa que já está no computador. Cópias só ganham esse aviso em Vídeos, Imagens, Músicas, Documentos, Downloads e na Área de trabalho. Em outras pastas, um arquivo igual a outro pode ser peça de um jogo ou de um projeto.
- **Confere de novo na hora.** Se o arquivo mudou, se a outra cópia sumiu ou se o programa foi removido, ele fica no lugar.

## Aplicativos

Antes de remover, o Faxina pergunta ao apt, ao dnf5 ou ao pacman o que mais sairia junto e mostra a lista. Se a remoção levasse uma parte essencial do sistema, ele recusa.

O backup já vem marcado:

| Tipo | O que o backup guarda | Como volta |
|---|---|---|
| `.deb` / `.rpm` | Os pacotes, na mesma versão (no Fedora, se ainda estiverem no cache ou nos repositórios) | Sem internet quando a cópia está guardada e as dependências existem |
| Arch | Os pacotes, na mesma versão. Se não estiverem guardados, vêm do arquivo histórico do Arch, com a assinatura | Sem internet quando as dependências existem |
| AUR | O arquivo que o yay ou o paru montou, se ainda existir | Do jeito que estava |
| Flatpak e Snap | De onde veio e os dados que seriam apagados | Baixa a versão atual e devolve os dados |
| AppImage e locais | O arquivo e o atalho | Do jeito que estava |

Se o backup falhar, a remoção para e você decide. Quando você restaura um aplicativo por completo, o backup dele é apagado.

As sobras (configurações, dados e cache do programa) aparecem **desmarcadas**. As que você marcar vão para a lixeira.

## Privacidade

Apaga histórico, cookies e formulários do Firefox, LibreWolf, Zen, Waterfox, Chrome, Brave, Chromium, Edge, Vivaldi e Opera.

**Nunca são tocados:** senhas, favoritos, cartões, endereços e abas abertas.

Em **Sites que continuam conectados**, você escolhe os sites que não quer ter que entrar de novo.

### Antes de postar

Aqui nada é apagado: o Faxina cria uma cópia sem os dados e deixa o original como estava.

**Sai da cópia:** lugar, datas, autor, empresa, aparelho, número de série, programa usado, miniaturas, comentários da foto, selos de origem e o vídeo curto que alguns celulares guardam dentro da foto. Em documentos, as fotos de dentro também são limpas.

**Fica na cópia:** o nome do arquivo, o que aparece na imagem ou no texto, as cores e a posição da foto. Em documentos, os comentários e as alterações marcadas também ficam, com o nome de quem fez. O Faxina avisa quando encontra.

**Ele não limpa:** arquivos com senha, documentos com assinatura digital (limpar anularia a assinatura), vídeos, HEIC e RAW.

### Câmera e microfone

Só olha. Mostra os programas da sua conta, e não os do sistema. Um programa que use a câmera por poucos segundos entre uma olhada e outra pode não aparecer. Os endereços são mostrados como estão, porque descobrir o dono de cada um exigiria perguntar para a internet.

## Triturador

É o único lugar em que o arquivo some sem passar pela lixeira. Ele escreve dados aleatórios por cima do conteúdo, troca o nome e só então apaga.

**Não tem volta, nem com programa de recuperação.** Por isso a tela mostra a lista completa antes.

O quanto isso protege depende do disco:

- **HD comum:** programas de recuperação não trazem de volta.
- **SSD e pendrive:** programas de recuperação também não. Um laboratório especializado ainda poderia achar restos, porque esses discos trocam os dados de lugar por conta própria.
- **Btrfs, ZFS e parecidos:** não há garantia, e o Faxina avisa.

Ele só aceita o que está na sua pasta pessoal ou em discos externos, e nunca a pasta pessoal inteira. Cópias em backups e na nuvem não são tocadas.

## Quando ele pede a senha

Só para o que é do sistema: pacotes, registros, serviços e repositórios. Quem pede é a janela do próprio sistema, então o Faxina não vê a sua senha. Ao cancelar, nada é feito.

Os comandos que rodam como administrador são textos fixos no código. Dá para ler todos em [`limpeza.py`](../faxina/limpeza.py), [`fontes.py`](../faxina/fontes.py), [`backups.py`](../faxina/backups.py), [`atualizacoes.py`](../faxina/atualizacoes.py), [`servicos.py`](../faxina/servicos.py), [`repositorios.py`](../faxina/repositorios.py) e [`novaversao.py`](../faxina/novaversao.py).
