# Story Quests 2.0 — auditoria de cobertura

Revisão de conteúdo em 27 de novembro de 2026. Os capítulos são da campanha
de lançamento 1.0. A referência Aquapado indica dados de 25 de novembro
de 2026. A revisão combina fontes comunitárias e não equivale a verificar
cada variação diretamente no jogo.

## Implementação anterior e compatibilidade

- **Tour** tinha nove posições de marco e guardava apenas o índice por modo.
  Os marcos continuam disponíveis em **Show legacy Tour milestones** para
  reconciliação manual. O índice continua sendo lido pelas regras existentes
  de Tasks e não é convertido em objetivos concluídos.
- **Boreas** tinha um único sinal por modo para a entrega dos três discos de
  C-1. O checkbox correspondente no novo checklist usa exatamente esse sinal.
  Continuam válidos os requisitos já implementados de *A Wedge Between Us*,
  *Fresh Stock*, *Oil Change* e *War Never Changes*. Marcar os objetivos
  anteriores não aciona o sinal.
- **Os outros oito capítulos** tinham nomes sem objetivos acompanháveis. O
  checklist guarda objetivos e escolhas sob `pmc/<mode>/story/checklist`.
  O backup portátil e a restauração usam a mesma camada de perfil. Um ramo
  oculto preserva seus registros e reexibe o progresso se for selecionado
  novamente. Tasks, Hideout, Needed Items e Main Goals mantêm suas áreas.

## Lacunas e fontes

| Capítulo | Cobertura inicial | Lacuna principal |
| --- | --- | --- |
| Tour | 21 objetivos, do tutorial à drenagem do Lab | Falas, alternativas de raid e valores sujeitos a revisão |
| Falling Skies | 18 objetivos, incluindo a decisão da maleta | Tempos de espera e condições alternativas |
| Boreas | 29 objetivos, incluindo C-1 e etapas de evacuação | Variações de transporte, histórico do BTR e revisitas |
| The Ticket | 10 objetivos e quatro rotas com registro manual | Exigências, valores e prazos específicos de cada rota |
| Batya | 9 objetivos, do rastro Bogatyr a Lightkeeper | Desafios posteriores e itens alternativos |
| Accidental Witness | 8 objetivos na investigação de Kozlov | Chaves opcionais e evidências intermediárias |
| Blue Fire | 9 objetivos, incluindo a decisão sobre Item 1156 | Dependências e efeitos posteriores |
| The Labyrinth | 8 objetivos, incluindo a fita e o relatório | Alternativas de acesso e exploração opcional |
| The Unheard | 7 objetivos da investigação Blue Ice | Comunicações e decodificação posteriores |
| They Are Already Here | 9 objetivos do rastro cultista à estação KORD | Etapas de Sordi e gatilhos alternativos |

As contagens incluem alternativas e opcionais. Na interface, o denominador
mostra somente os objetivos obrigatórios do recorte ativo. O status
**Checklist complete** indica o fim desse recorte e mantém **Partial
coverage** visível. A ordem dos capítulos no seletor não é uma dependência.
Tour, Falling Skies e The Ticket compõem a cadeia principal. Os demais
possuem gatilhos próprios. O app não deduz conclusão pelo progresso de
outros capítulos ou de Tasks.

- [Aquapado](https://tarkov.aquapado.com/guide/en/story/) fundamenta a ordem
  consultiva, as condições de ramo e os objetivos. O catálogo mostra o link
  da página específica.
- [XiaoMeow](https://www.xiaomeow.com/story) cruza os dez nomes e distingue
  a cadeia principal dos capítulos com gatilhos próprios. A fonte informa
  que não oferece verificação por objetivo.
- [Tarkov.help](https://tarkov.help/en/trader/storyteller/quests) cruza a
  cadeia principal, os itens de Falling Skies e as rotas de The Ticket.
  O próprio guia de Tour diverge no valor do pagamento a Mechanic, omitido
  aqui. A marcação manual por PvP/PvE é uma capacidade do ExfilDesk e não
  confirma que todos os requisitos sejam idênticos nos dois modos.
- [TarkovForge sobre Boreas](https://tarkovforge.com/story-guide/boreas)
  confirma os gatilhos, a coleta C-1 e o desbloqueio das quatro side tasks.
- [Escape from Tarkov Wiki](https://escapefromtarkov.fandom.com/wiki/Story_chapters)
  foi consultada como referência, mas a página de índice retornou HTTP 402
  no ambiente de pesquisa. O teor da confirmação de licenciamento relatada
  pelo usuário não foi fornecido nesta tarefa. Seu escopo continua pendente
  de documentação antes de qualquer reutilização editorial ou de mídia.

O catálogo contém resumos factuais escritos para o projeto, nomes de
entidades do jogo e links de verificação. Nenhuma imagem, transcrição,
captura ou guia editorial de terceiros foi incorporado.
