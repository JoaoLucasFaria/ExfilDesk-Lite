# Auditoria de lan?amento do Tarkov Wiki Lite V1.0

**Parecer ? n?o liberar o ZIP p?blico ainda.** A aplica??o inicia a partir do c?digo-fonte e os fluxos principais passaram na su?te protegida. Ainda faltam um pacote Windows reproduz?vel, um local est?vel para o perfil ap?s atualiza??es e um caminho para disponibilizar as regras suplementares de My PMC em instala??es novas sem Python.

A auditoria cobre a branch `feature/onboarding`, com base em `2f6d0fc` e as altera??es locais de onboarding e responsividade. Foram inspecionados 7 arquivos modificados e 3 novos al?m do commit. Os testes e sondas executaram sobre c?pias tempor?rias com a ?rvore efetiva. Os cat?logos p?blicos opcionais usados na su?te foram copiados apenas como fixtures. A sonda offline simulou falhas de rede. Nenhum execut?vel foi gerado. Este trabalho n?o verificou disponibilidade de endpoints ao vivo, direitos de redistribui??o de cada fonte, nem a instala??o em outra m?quina.

## 1. Estado dos m?dulos

| M?dulo | Estado observado e limite da cobertura |
| --- | --- |
| Home | Navega??o, atalhos e lista de quests fixadas ancorados no perfil e no modo global. Nomes e detalhes dependem do cat?logo. O novo onboarding direciona para Home ap?s sucesso. Ver P0-3 e P1-3. [Janela principal](../app/ui/main_window.py#L534) |
| My PMC ? Overview | Perfil por modo, n?vel, fac??o, traders, vis?o de progress?o e cart?es de necessidades e objetivos. A disponibilidade prevista depende do cat?logo suplementar. O perfil registrado fica separado das previs?es. Ver P0-3 e P1-1. [My PMC](../app/ui/my_pmc_page.py#L879) |
| My PMC ? Tasks | Status e overrides explic?veis, lista por categoria, pr?via somente leitura e liga??o com Quests. Cobre confirma??es e depend?ncias conhecidas. Descri??es completas podem faltar na fonte. Ver P0-3, P1-5 e P2-1. [Tasks](../app/ui/my_pmc_page.py#L1199) |
| My PMC ? Hideout | N?veis manuais por modo e avalia??o de requisitos. O cat?logo e a evid?ncia determinam a cobertura. Aus?ncia de fonte limita sugest?es. [Hideout](../app/ui/my_pmc_hideout_page.py) ? [Cat?logo](../app/services/item_hideout_requirements.py) |
| My PMC ? Needed Items | Entregas, invent?rio, FIR, Hideout e prioridades P1?P4. P2 de objetivo acompanhado sinaliza planejamento futuro. Entradas condicionais s?o identificadas. Ver P0-3, P1-5 e P1-7. [Prioridades](../app/models/pmc_item_priorities.py) |
| My PMC ? Main Goals | Acompanhamento m?ltiplo, Bigger Pockets, Kappa com galeria de 44 itens FIR quando o cat?logo tem cobertura e Escape Tarkov com quatro finais. Resultados manuais persistem e depend?ncias disputadas ficam em Verify. A cobertura narrativa e algumas regras do Collector s?o parciais. Ver P1-5. [Auditoria do avaliador](../audit/pmc_main_goals_evaluation.md) |
| Quests | Busca, fixa??o, conclus?o, depend?ncias, edi??o de objetivos e guias. Compartilha o status de Tasks. A atualiza??o for?ada pode limpar a visualiza??o e terminar em erro apesar do cache v?lido. Ver P1-3. [Carregamento e atualiza??o](../app/ui/main_window.py#L1200) |
| Items | Busca, receitas, ofertas de compra, venda a traders, necessidades do Hideout e imagens sob demanda. Pain?is dependem de v?rias fontes independentes. Um ?ndice local ajuda offline, e cobertura varia por fonte e modo. Ver P0-2 e P1-7. [Items](../app/ui/items_page.py#L69) |
| Key Details | Busca por ID antes de slug, indica??o de rascunho e fallback para dados ausentes. H? 260 fichas versionadas e apenas 24 sem marca??o de rascunho. A revis?o do conte?do ainda ? incompleta. Ver P1-4. [Regras de guia](../app/services/item_key_guides.py) |
| Where to Find | Separa fontes em cont?ineres, marcadores de loot solto e estimativas externas. Marcadores s?o carregados sob demanda. H? estados de cobertura parcial e cache antigo. Nenhuma coordenada foi confirmada em partida nesta auditoria. Ver P1-4 e P1-7. [Apresenta??o](../app/ui/items_page.py#L500) ? [?ndice](../app/services/item_spawn_locations.py) |
| Flea Market | **Placeholder confirmado.** Aparece na navega??o; n?o tem consulta de mercado. Os pre?os de traders s?o um recurso distinto. Ver P1-6. [Registro da p?gina](../app/ui/main_window.py#L232) |
| Companion Second Screen | Janela independente com geometria e prefer?ncias pr?prias, quests fixadas, edi??o de objetivos e guias. Usa o mesmo progresso da aplica??o. A sess?o longa com muitos previews ainda precisa de medi??o. Ver P1-7 e P2-2. [Second Screen](../app/ui/companion_window.py) |
| Companion In-Game | Janela Qt em tr?s estados de consulta al?m dos ajustes r?pidos, com encaixe a bordas, galeria, fallback offline e atalho opcional. Recolhe na sa?da do cursor. O teste manual em Tarkov Borderless foi informado pelo usu?rio e n?o repetido nesta auditoria. Ver P2-2. [Overlay](../app/ui/companion_overlay.py) ? [Atalho](../app/services/companion_hotkey.py) |
| Settings | Prefer?ncias, exportar/importar, backup/restaura??o, limpeza restrita a imagens e reset por modo. Integridade e atualiza??o centralizada permanecem informativas. Ver P0-2, P1-1, P1-2 e P2-3. [Settings](../app/ui/settings_page.py) |
| Onboarding | Configura??o offline a n?vel 1, escolha de fac??o e modo, prote??o de instala??es existentes, retomada da etapa pendente e importa??o compartilhada. Dados iniciais e marca de conclus?o s?o gravados na mesma transa??o. Layout passou em testes, inclusive o dimensionamento adicionado localmente. Ver P0-2 para detec??o ap?s troca de pasta. [Servi?o](../app/services/pmc_onboarding.py) ? [Tela](../app/ui/onboarding_page.py) |

## 2. Problemas por prioridade

**P0** bloqueia a distribui??o. **P1** deve ser corrigido ou receber uma delimita??o expl?cita de escopo antes da V1.0. **P2** pode seguir para uma vers?o posterior quando a limita??o estiver documentada. A evid?ncia distingue defeito reproduzido, comportamento est?tico confirmado e risco ainda n?o medido.

### P0-1 ? ZIP autossuficiente e reproduz?vel ausente

- **Evid?ncia.** O README descreve execu??o com Python e `requirements.txt`. A ?rvore n?o cont?m receita de empacotamento, manifesto do ZIP ou teste de execut?vel congelado. H? JSONs abertos diretamente pelo c?digo, incluindo `pmc_group_counters.json`, carregado no import, e `pmc_main_goals_catalog.json`. O pacote tamb?m precisa preservar 391 arquivos em `guides/`, 260 fichas em `data/key_guides/` e os dois guias de loot se anunciar essas fun??es. [Instala??o](../readme.md) ? [Contadores](../app/models/pmc_group_gates.py#L11) ? [Recursos](../app/models/guide_catalog.py#L10)
- **Impacto.** Um ZIP do c?digo n?o abre sem Python. Um empacotamento que esque?a JSONs ou plugins Qt pode encerrar na inicializa??o ou perder m?dulos sem aviso.
- **Corre??o proposta.** Preparar uma receita Windows fixada, inicialmente no formato de pasta autocontida dentro do ZIP. Declarar recursos e plugins, incluindo Windows, formatos de imagem e TLS. Validar o uso dos pacotes extras de Qt. Pillow ? usado no decoder de fallback. N?o foram encontrados imports diretos de QtPdf ou QtWebEngine no c?digo auditado. Evitar remover depend?ncias antes de confirmar a cadeia. [Qt for Python deployment](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html)
- **Aceita??o.** Em VM Windows limpa, com conta comum e sem Python, extrair em pasta com espa?os e caracteres n?o ASCII e abrir pelo Explorador. Confirmar inicializa??o offline, SQLite, HTTPS, PNG/WebP, guias, imagem em cache, Settings e abertura do Companion. Registrar vers?o, hash do ZIP e invent?rio de arquivos.


**Atualização de 24 de novembro de 2026.** A receita PyInstaller onedir para Windows x64, o inventário de arquivos e o checklist estão documentados no [build local interno](V1_0_WINDOWS_INTERNAL_BUILD.md). A seleção inicial exclui dados, guias e mídia pendentes do manifesto. Main Goals fica indisponível sem suas regras e contadores sem regra permanecem desconhecidos. P0-1 segue aberto até a homologação em Windows limpo. P0-4 continua impedindo publicação.

- **Artefato interno.** O ZIP local tem 37.207.050 bytes, 66 arquivos e SHA-256 `02e50c8996cb806603ad164844fe4fe1991d30463fb80ad9884ec308a97829ca`. O inventário conferiu os arquivos da pasta, do ZIP e da cópia extraída após as sondas.
- **Sondas e limites.** Os 355 testes via `tools.run_isolated_tests` passaram. No Windows de desenvolvimento, o EXE extraído em caminho com espaços e acentos carregou CPython, Qt, o plugin Windows e SQLite do pacote, com Python ausente do PATH do processo. O Sandbox temporário cobriu onboarding, Home, Settings, gravação SQLite/INI, criação de backup, Clear Cache, navegação em My PMC com catálogos incompletos, cancelamento do diálogo de download e abertura de Second Screen e In-Game no desktop. O encerramento e o descarte do Sandbox passaram nas sondas de inicialização e do overlay. A sonda ocorreu com rede disponível. Consultas sob demanda fora do diálogo explícito chegaram a abastecer dados do Hideout no Sandbox.
- **Homologação pendente.** Executar o checklist em Windows limpo sem Python, com perfil exclusivo e rede desligada na primeira rodada. Verificar persistência padrão, QLockFile entre instâncias, atualização em outra pasta, execução somente leitura, transferências e Reset PMC, recuperação consentida pela interface e Companion dentro do jogo.

**Correção de guias no EXE interno.** O catálogo de guias permanece externo e opcional. A [configuração de guias locais](V1_0_INTERNAL_QUEST_GUIDES.md) permite abrir galerias na aba Quests, na Home e nos dois modos do Companion. O EXE corrigido passou nessas quatro entradas com imagens de teste no Sandbox e abriu referências originais do checkout com pixels sintéticos. A suíte isolada passou 358 testes. A verificação ao vivo de downloads e a homologação em Windows limpo permanecem pendentes.

### P0-2 ? O perfil ? relativo ? instala??o

- **Evid?ncia.** A janela deriva `APP_DIR` de `__file__` e grava `data/progress.db` e `config/preferences.ini` nesse local. Items, Companion e os suplementos tamb?m derivam caminhos individualmente. Backups j? usam dados locais do usu?rio. Em PyInstaller, o diret?rio interno do bundle pode ser uma pasta tempor?ria em modo onefile. [Caminhos da janela](../app/ui/main_window.py#L85) ? [Items](../app/ui/items_page.py#L78) ? [Companion](../app/ui/companion_window.py#L198) ? [PyInstaller](https://pyinstaller.org/en/stable/runtime-information.html)
- **Impacto.** Extrair uma atualiza??o em outra pasta pode iniciar um perfil vazio e acionar onboarding. Em ?rea sem permiss?o de escrita, a cria??o ou migra??o do banco pode falhar antes da UI. Empacotar sem separar recursos e arquivos mut?veis pode causar perda aparente de progresso ou escrita em diret?rio vol?til.
- **Corre??o proposta.** Centralizar caminhos de recursos somente leitura, cache e perfil. Definir diret?rio persistente por usu?rio como padr?o, com modo port?til expl?cito caso desejado. Migrar a instala??o antiga com detec??o, c?pia SQLite consistente inclusive WAL, valida??o e manuten??o do original. Nunca incluir arquivos pessoais no ZIP.
- **Aceita??o.** Popular ambos os modos, Companion e prefer?ncias. Abrir o RC a partir de outra pasta e repetir depois de atualizar. Confirmar igualdade de dados, inexist?ncia de onboarding indevido e acesso em pasta somente leitura. Simular permiss?o negada e disco cheio, com aviso e original ?ntegro.

### P0-3 ? My PMC depende de uma etapa de terminal que n?o existe no ZIP

- **Evid?ncia reproduzida.** A c?pia fria abriu em Sandbox sem internet simulada. Ao fornecer somente um cat?logo de quests v?lido, My PMC continuou exibindo `Supplemental cache missing. Run: python -m app.services.pmc_enriched`. O suplemento vive em cache ignorado pelo Git. O atual download s? ? acionado pelo utilit?rio, e `refresh` abandona a prepara??o de Tasks quando falta o suplemento. Onde existe progresso registrado, partes de Main Goals ainda podem ser derivadas. [My PMC](../app/ui/my_pmc_page.py#L879) ? [Suplemento](../app/services/pmc_enriched.py#L46)
- **Impacto.** Um jogador novo pode baixar Quests pelo aplicativo e continuar sem a lista de Tasks e sem cobertura de progress?o, apesar de ter seguido a interface.
- **Corre??o proposta.** Oferecer abastecimento e recupera??o pelo aplicativo. Escolher entre um snapshot auditado que possa ser distribu?do e um download sob demanda. Manter o ?ltimo snapshot ?ntegro e oferecer um modo degradado expl?cito que permita consultar progresso registrado e itens com evid?ncia dispon?vel.
- **Aceita??o.** ZIP sem cache cobre quatro cen?rios: offline total, apenas quests com rede indispon?vel, sincroniza??o inicial pelos controles da UI e suplemento corrompido. Progresso gravado permanece vis?vel ou recuper?vel, os estados ausentes ficam identificados e nenhum fluxo pede Python.

### P0-4 ? Autoriza??o e manifesto de redistribui??o pendentes

- **Evid?ncia.** O README atribui direitos aos donos de recursos e remete a fontes, mas a ?rvore n?o cont?m um manifesto de licen?as do execut?vel nem comprova??o de autoriza??o para todos os recursos a empacotar. O projeto consome Qt/PySide, dados comunit?rios e refer?ncias externas. O Qt for Python publica op??es LGPLv3, GPLv3 e comercial. [README](../readme.md#L352) ? [Qt for Python](https://doc.qt.io/qtforpython-6/)
- **Impacto.** A prontid?o para redistribuir n?o pode ser deduzida da aprova??o da su?te. O pacote pode precisar de avisos ou da exclus?o de snapshots e imagens sem permiss?o confirmada. Esta ? uma pend?ncia de verifica??o, sem conclus?o jur?dica sobre recursos espec?ficos.
- **Corre??o proposta.** Inventariar depend?ncias, plugins, guias, dados e artefatos pr?prios. Documentar a licen?a aplic?vel, atribui??es e permiss?es. Distribuir somente recursos liberados e manter refer?ncias remotas quando apropriado.
- **Aceita??o.** O conte?do de um ZIP real coincide com o invent?rio revisado e inclui avisos correspondentes. Caches pessoais e imagens baixadas ficam fora do manifesto.

### P1-1 ? Duas inst?ncias podem reintroduzir prefer?ncias de PMC ap?s reset

- **Evid?ncia reproduzida.** Em um banco tempor?rio, uma inst?ncia de `PMCProfileSettings` leu n?vel 42. Outra opera??o resetou PvP. Uma nova inst?ncia confirmou n?vel ausente, mas a primeira ainda conseguiu gravar 43 sem detectar a mudan?a de gera??o. O adaptador mescla escritas pendentes e My PMC escreve o conjunto vis?vel de n?vel, fac??o e traders. SQLite protege transa??es, mas n?o invalida automaticamente a UI de outro processo. [Cache e sync](../app/services/pmc_profile_settings.py#L49) ? [Escrita do perfil](../app/ui/my_pmc_page.py#L849) ? [Reset](../app/services/progress_transfer.py#L271)
- **Impacto.** Uma tela antiga pode restaurar dados sazonais ou continuar gravando no INI legado mesmo ap?s a fonte de My PMC passar para o SQLite em outro processo. A sonda confirmou o problema l?gico com duas inst?ncias do adaptador. N?o houve corrup??o de SQLite.
- **Corre??o proposta.** Impedir duas inst?ncias por perfil mut?vel ou usar revis?o persistente do perfil e rejeitar edi??es obsoletas. Recarregar abas abertas ao detectar importa??o ou reset. Definir pol?tica de downgrade.
- **Aceita??o.** Abrir duas sess?es da mesma pasta. Depois de resetar PvP ou importar em uma, a outra n?o pode ressuscitar valores sazonalmente limpos ou perder edi??es silenciosamente. PvE permanece igual.

### P1-2 ? Prefer?ncias antigas toleradas podem bloquear backup e recupera??o

- **Evid?ncia reproduzida.** Com a chave legada `pmc/regular/level=999`, My PMC usa o limite de n?vel 79. A cria??o de backup falhou com `Invalid My PMC field: pmc/regular/level.`. O mesmo validador ? pr?-requisito do backup de seguran?a para importar, restaurar e resetar. Al?m disso, um banco reprovado no `quick_check` bloqueia esse fluxo de restaura??o no banco atual. [Normaliza??o da UI](../app/ui/my_pmc_page.py#L722) ? [Transfer?ncia e backup](../app/services/progress_transfer.py#L204)
- **Impacto.** O aplicativo pode funcionar com valores legados e, ainda assim, impedir o jogador de proteger ou recuperar o perfil. A barreira ? conservadora e n?o apagou dados na sonda.
- **Corre??o proposta.** Normalizar valores legados de forma versionada, com diagn?stico de chaves afetadas. Fornecer recupera??o por perfil separado ou exporta??o de salvamento antes de tocar um banco ileg?vel. Preservar a valida??o rigorosa de pacotes externos.
- **Aceita??o.** Perfis com valores legados fora do intervalo, falta de espa?o, backup inacess?vel e banco inv?lido t?m instru??es distintas. Backup v?lido, cancelamento e falha no meio da restaura??o preservam ambos os modos. A vers?o anterior continua recuper?vel por procedimento documentado.

### P1-3 ? Atualizar Quests offline pode ocultar um cache v?lido

- **Evid?ncia est?tica.** A atualiza??o for?ada limpa a lista, ignora o cache e vai para erro se a resposta base ou a tradu??o falhar. Os callbacks verificam o modo, mas n?o distinguem duas requisi??es da mesma gera??o de modo. [Carregamento](../app/ui/main_window.py#L1200) ? [Tradu??o](../app/ui/main_window.py#L1263)
- **Impacto.** A sess?o pode terminar sem quests e pr?vias at? o pr?ximo carregamento. Um erro de uma tradu??o suplementar pode inutilizar a resposta base naquela atualiza??o. Respostas concorrentes fora de ordem s?o um risco de c?digo, sem reprodu??o nesta rodada.
- **Corre??o proposta.** Manter o snapshot atual at? haver substituto v?lido e identificar vers?es das requisi??es. Exibir stale, cobertura parcial e modo. Associar tradu??es ? resposta base correspondente.
- **Aceita??o.** Com um cache completo, desligar a rede e usar Refresh. O conte?do local segue dispon?vel e o erro ? claro. Repetir com tradu??o inv?lida e modo alternado rapidamente, usando replies em ordem inversa.

### P1-4 ? Fichas de chaves e localiza??es exigem revis?o de dados e de rotulagem

- **Evid?ncia confirmada.** Contagem dos arquivos versionados: 260 fichas de Key Details, 236 `draft_auto` e 24 sem `review_status`. Dos rascunhos, 119 usam `Not verified`, 117 t?m mapa inferido do nome e 9 est?o sem link de fonte. A UI j? marca rascunho. Os dois guias locais de loot t?m cobertura deliberadamente estreita. A busca de marcadores permite snapshots parciais e fallback antigo, e a refer?ncia externa de loot ? rotulada como estimativa derivada de SPT. [Planejamento das chaves](../planning/KEY_DETAILS_STATUS.md) ? [R?tulo de rascunho](../app/ui/key_details_html.py#L30) ? [Where to Find](../app/ui/items_page.py#L526)
- **Impacto.** O cat?logo parece extenso, mas a exist?ncia da ficha n?o prova mapa, porta, spawn ou conte?do. Um mapa inferido, um campo vazio ou uma coordenada antiga podem induzir uma decis?o errada durante a raid.
- **Corre??o proposta.** Exibir confian?a por campo, separar mapa inferido de mapa confirmado, registrar fonte, data, patch e modo quando houver evid?ncia. Manter resultados sem confirma??o explicitamente provis?rios. Revisar primeiro chaves exigidas por quests e fichas mais expostas.
- **Aceita??o.** Testar arquivos com mapa inferido, campos ausentes, chaves hom?nimas com IDs diferentes, resposta de mapas parcial e fallback antigo. Nenhum caso afirma aus?ncia real de spawn nem apresenta probabilidade live. Amostras de rotas e posi??es devem ter revis?o de jogo ou evid?ncia registrada antes de promo??o para confirmado.

### P1-5 ? Previs?es de progress?o ainda t?m lacunas relevantes em PvP/PvE

- **Evid?ncia documentada.** A auditoria de Main Goals mant?m em aberto os n?veis 40/42 de Kappa, Postman Pat, Chemical em PvE e um contador de Mechanic. Escape Tarkov usa cobertura narrativa parcial e confirma??es manuais. Os dados de pr?via de Tasks nem sempre cont?m descri??es publicadas. [Avalia??o de Main Goals](../audit/pmc_main_goals_evaluation.md#completion-and-coverage)
- **Impacto.** Disponibilidade e prioridades podem divergir do jogo, sobretudo ap?s patches. O status registrado funciona como fonte do jogador, mas o resultado autom?tico depende de regras e dos dois cat?logos. N?o houve auditoria de cada quest em partida.
- **Corre??o proposta.** Publicar data e escopo por modo, construir matriz dos gates disputados e revisar o subconjunto de maior impacto. Manter corre??es manuais e indica??o de incerteza. Rotular trajet?rias narrativas parciais.
- **Aceita??o.** Repetir cen?rios conhecidos em PvP e PvE com cat?logo datado, gates contradit?rios, Collector, Old Patterns e final confirmado. Diverg?ncias aparecem como Verify ou requerem confirma??o, sem inventar entrega, conclus?o ou requisito.

### P1-6 ? Flea Market exposto como m?dulo dispon?vel

- **Evid?ncia confirmada.** A navega??o aponta para `_create_placeholder_page`, com descri??o de pre?os de mercado. Items explicitamente exclui pre?os de Flea Market dos pre?os de trader. [Navega??o](../app/ui/main_window.py#L178) ? [Placeholder](../app/ui/main_window.py#L232) ? [Items](../app/ui/items_page.py#L841)
- **Impacto.** O jogador encontra uma promessa de consulta sem fluxo funcional.
- **Corre??o proposta.** Retirar o destino da navega??o ou marcar explicitamente como futuro e retirar a promessa de V1.0. O lan?amento n?o precisa ganhar um novo m?dulo para resolver a incoer?ncia.
- **Aceita??o.** A navega??o e o material de lan?amento n?o apresentam consulta de Flea Market como dispon?vel. Os pre?os de trader continuam identificados como tais.

### P1-7 ? Trabalho s?ncrono e imagens podem afetar a responsividade

- **Evid?ncia.** A UI chama leitura, valida??o, backup, `quick_check` e escrita SQLite diretamente em slots. O limite de pacote ? 32 MiB. Where to Find limita mapas e marcadores, mas faz parsing, indexa??o e cache nos callbacks de rede, e o cliente JSON gen?rico l? toda a resposta. O Second Screen mant?m previews decodificados para diferentes cards. H? limites de tamanho e dimens?es em vistas de imagem. [Settings](../app/ui/settings_page.py#L16) ? [Transfer?ncia](../app/services/progress_transfer.py#L242) ? [Rede](../app/services/tarkov_api.py#L39) ? [Marcadores](../app/services/item_spawn_locations.py#L319) ? [Previews](../app/ui/companion_window.py#L571)
- **Impacto medido e risco.** Em uma sonda local com 20 mil entregas sint?ticas, o backup de 1.040.393 bytes levou 85?88 ms e substitui??o com backup levou 263 ms. O slot s?ncrono torna esse tempo vis?vel ? UI. O ensaio n?o demonstrou travamento prolongado nem vazamento. Arquivos pr?ximos do limite, disco lento, lat?ncia, respostas grandes e repeti??o de previews s?o riscos ainda sem perfil prolongado de RAM/CPU.
- **Corre??o proposta.** Medir lat?ncia de intera??o, working set, CPU em repouso e picos em uma matriz de hardware. Fazer I/O e parsing pesados fora da UI quando excederem o or?amento medido. Limitar payloads antes de acumular e evitar decodificar previews fora da ?rea vis?vel. Preservar a atomicidade da transfer?ncia e a entrega de eventos Qt na thread correta.
- **Aceita??o.** Executar cen?rio repet?vel de sess?o prolongada com modos alternados, m?ltiplas quests com imagens, a galeria, busca de mapas, importa??o grande e rede lenta. Reportar tempos, mem?ria e escopo de cache antes/depois. O overlay recolhido deve ficar ocioso e n?o deixar de receber o atalho.

### P2-1 ? Descri??es e informa??es incompletas de quests

- **Evid?ncia documentada.** Os snapshots auditados entregam objetivos, mapas e contagens quando presentes, por?m sem um campo espec?fico de descri??o completa. A pr?via tem fallback. [Auditoria Tasks](../audit/pmc_main_goals_evaluation.md#interface-integration) ? [Pr?via](../app/ui/pmc_quest_preview.py)
- **Impacto.** Parte das quests abre sem descri??o, mesmo quando o progresso est? funcionando.
- **Corre??o proposta.** Manter a mensagem atual e completar cobertura somente a partir de fonte com permiss?o e correspond?ncia por ID e modo.
- **Aceita??o.** Um cache sem descri??o permanece leg?vel e sem texto fabricado. Uma amostra de descri??es com fonte aparece na quest correta.

### P2-2 ? Limites nativos e bateria manual de Companion

- **Evid?ncia.** Hotkey usa `RegisterHotKey`. O overlay recolhe por sa?da do cursor e tem guardas para intera??es pr?prias. Salvar tela, borda e posi??o depende da identifica??o de monitores pelo Qt. O usu?rio informou teste Borderless anterior. Os testes automatizados simulam monitores e mensagens, sem medir foco em jogo. [Overlay](../app/ui/companion_overlay.py#L493) ? [Testes](../tools/test_companion_overlay.py)
- **Impacto.** M?ltiplos monitores com escalas diferentes, reinicializa??o, perda de monitor, hotkey ocupado ou janela do jogo com outra pol?tica de foco podem alterar a experi?ncia. O clique externo quando o cursor j? estava fora n?o ? detectado pelo design.
- **Corre??o proposta.** Manter as limita??es documentadas, o Second Screen como op??o e um roteiro de verifica??o por vers?o. Evitar prometer compatibilidade com Fullscreen exclusivo ou com o anti-cheat.
- **Aceita??o.** Repetir com mouse real, Borderless, duas escalas de DPI, tela secund?ria em coordenada negativa, desconex?o de monitor e teclas conflitantes. Validar clique fora do overlay, sa?da de cursor, arrasto, galeria, foco e libera??o do atalho.

### P2-3 ? Ferramentas de manuten??o e identifica??o da vers?o ainda incompletas

- **Evid?ncia est?tica.** Settings indica integridade e atualiza??o como informativas. O Sandbox reaproveita os caches e Clear Cache pode remover miniaturas compartilhadas. A janela e a barra ainda mostram v0.2. [Settings](../app/ui/settings_page.py#L108) ? [Janela](../app/ui/main_window.py#L105) ? [C?pia tempor?ria](../readme.md#pmc-test-sandbox)
- **Impacto.** O suporte pode confundir a vers?o instalada. Quem testar limpeza pelo Sandbox pode perder miniaturas compartilhadas, embora cat?logos e perfil permane?am separados.
- **Corre??o proposta.** Expor a vers?o do artefato em fonte ?nica, deixar expl?cito o escopo de limpeza e documentar a manuten??o informativa. Considerar cache pr?prio em uma op??o de teste.
- **Aceita??o.** A vers?o na janela e na documenta??o coincide com o ZIP. A confirma??o de limpeza deixa claro o alcance no Sandbox, e opera??es futuras continuam sem bot?es enganosos.

## 3. Dados, integridade e recupera??o

O SQLite usa um registro com ID est?vel da quest e modo, e persiste objetivos, Hideout, invent?rio e Main Goals em tabelas separadas. As migra??es executam em transa??o, incluindo a substitui??o da coluna legada `completed`. O in?cio do onboarding cria estado pendente apenas quando o perfil ? novo. Em importa??o ou reset, o snapshot de My PMC passa a ser autoritativo no SQLite e o INI continua dispon?vel para Companion e interface. Essa estrat?gia evita atualizar dois arquivos na mesma opera??o destrutiva. [Migra??o](../app/services/progress_manager.py#L39) ? [Perfil](../app/services/pmc_profile_settings.py#L24) ? [Onboarding](../app/services/pmc_onboarding.py)

A vers?o 1 do pacote JSON lista tabelas e campos, tem tamanho m?ximo de 32 MiB e checksum para verificar integridade. Exporta??o faz leitura consistente com WAL e grava com `QSaveFile` sem fallback de escrita direta. Importa??o e reset exigem transa??o de escrita, backup verificado por leitura e rollback quando o SQL falha. O reset ? por modo, mas restaurar seu backup rep?e **os dois modos**. O formato ? uma c?pia l?gica do progresso. Prefer?ncias visuais, geometria e o marcador local de onboarding n?o fazem parte do pacote. [Formato](../readme.md#settings--data-management) ? [Transa??o](../app/services/progress_transfer.py#L242)

A prioridade para evitar perda ? resolver a localiza??o do perfil e os cen?rios de migra??o e downgrade, depois proteger contra duas inst?ncias e oferecer recupera??o para arquivos legados inv?lidos. Manter fixture de cada schema suportado e teste com progresso preenchido nos dois modos, mesmo quando a vers?o anterior n?o entende a estrutura nova. Nenhum dado pessoal foi inclu?do nas sondas.

## 4. Distribui??o Windows

- Definir Windows e arquitetura suportados. Fixar a vers?o de Python de build, o compilador ou empacotador e as depend?ncias. `pip check` passou no ambiente local. Isso valida o ambiente Python atual, sem provar o funcionamento em m?quina limpa.
- Separar os recursos instalados dos arquivos grav?veis. Respeitar o perfil ao trocar de diret?rio, publicar pol?tica de atualiza??o e rollback e garantir diagn?stico de erro vis?vel em vers?o sem console. Avaliar o caso offline com cache vazio e o caso com snapshot v?lido.
- Validar o manifesto de Python, SQLite, DLLs e plugins Qt, incluindo a vers?o de SQLite necess?ria ? migra??o legada. Validar HTTPS e certificados, plugins de imagem, recursos de guia, prefer?ncias e hotkey nativo. Conferir os arquivos finais e seus direitos de redistribui??o antes da publica??o.
- Testar extra??o e atualiza??o do ZIP em VM sem Python, como usu?rio comum, com diret?rios Unicode, pasta somente leitura, Defender/SmartScreen e permiss?es diferentes. Registrar a revis?o e o SHA-256. Assinatura e reputa??o s?o crit?rios de pol?tica de lan?amento, sem garantia de aceita??o pelo Windows ou pelo jogo.

## 5. Testes e lacunas

| Execu??o | Resultado |
| --- | --- |
| Su?te geral com fixtures p?blicas opcionais | **344 aprovados, 0 falhas, 0 pulados** |
| Su?te geral sem caches locais | **333 aprovados, 0 falhas, 11 pulados**, de 344 descobertos |
| Sondas adicionais em perfis tempor?rios | 2 aprovadas. Startup vazio/offline e My PMC sem suplemento. Backup legado, inconsist?ncia entre inst?ncias e tempos de opera??es SQLite. |

A su?te cobre parsing e cobertura de guias, separa??o de fontes de Where to Find, regras de progress?o e modos, migra??o e rollback, opera??es WAL, restaura??o restrita aos registros pessoais, presen?a de backup, onboarding interrompido, layout, assentamento do overlay e hotkey simulado. [Migra??o](../tools/test_pmc_quest_status.py) ? [Transfer?ncia](../tools/test_progress_transfer.py) ? [Settings](../tools/test_settings_maintenance.py) ? [Onboarding](../tools/test_onboarding.py) ? [Overlay](../tools/test_companion_overlay.py)

Lacunas priorit?rias: primeira execu??o e atualiza??o **do artefato**, atualiza??o offline mantendo caches j? carregados, toler?ncia a perfis legados aceitos pela UI, integra??o entre duas inst?ncias e recupera??o de banco inacess?vel ou corrompido. Lacunas de homologa??o: dados reais de chaves e posi??es, reprodu??o em Borderless com foco real e monitores distintos, e uma bateria de RAM/CPU de uso prolongado. A aus?ncia de falhas na su?te n?o cobre essas lacunas.

Comando executado em c?pias descart?veis:

```powershell
python -m tools.run_isolated_tests discover -s tools -q
```

## 6. Roadmap e crit?rios de libera??o

1. **Fechar bloqueadores P0.** Resolver caminhos e migra??o de perfil, disponibilizar o suplemento por interface ou bundle auditado e produzir uma receita Windows reproduz?vel. Revisar direitos e conte?do do ZIP.
2. **Fechar P1 de seguran?a e offline.** Corrigir escrita concorrente de perfil, recupera??o legada e fallback de Quests. Documentar como restaurar progresso e testar inje??o de falhas em perfis tempor?rios.
3. **Fechar P1 de experi?ncia e dados.** Retirar a promessa de Flea Market funcional, revisar r?tulos de confian?a e principais gates, medir opera??es bloqueantes e reduzir as que ultrapassarem o or?amento de responsividade.
4. **Homologar o release candidate.** Repetir a su?te, testar o ZIP em VM sem Python, validar atualiza??o com dados de dois modos, executar o roteiro Borderless e registrar c?digo, pacote e resultados. Itens P2 permanecem expl?citos nas notas quando n?o forem tratados.

**Port?o de libera??o:** todos os P0 fechados com evid?ncia do ZIP real, nenhum cen?rio conhecido de perda silenciosa na migra??o ou atualiza??o, recupera??o validada em perfil legado, My PMC utiliz?vel sem a??o de terminal, escopo p?blico condizente com as fun??es oferecidas, su?te protegida aprovada e homologa??o manual registrada para Windows/Borderless. As ressalvas de dados provis?rios devem continuar vis?veis no produto.

## Atualização de P0-3 (2026-11-24)

My PMC usa dados locais e, na falta deles, um pacote de catálogos validado em
`app/resources/pmc_catalogs/`. O pacote precisa de `manifest.json` com
versão do formato, identificação do snapshot, fontes, contagens e SHA-256 de
`tasks_regular.json`, `tasks_pve.json`, `pmc_requirements.json`,
`item_hideout_requirements_regular.json` e `item_hideout_requirements_pve.json`.
`tools.prepare_pmc_catalog_bundle` gera esse layout a partir de arquivos
revisados, passando `--snapshot` e `--review-reference`. A conferência
automática inclui cobertura mínima por modo e sobreposição de IDs.

Em My PMC, **Download PMC Catalogs** pede confirmação e baixa os dados do
modo selecionado. Com dados de quests e sem regras suplementares, My PMC
preserva o progresso e sinaliza estados automáticos que exigem verificação.
Sem quests locais, informa a indisponibilidade e mantém a contagem do
progresso gravado. Catálogos obtidos pela interface ficam disponíveis offline.

As fontes de quests, traduções e Hideout são
[json.tarkov.dev](https://json.tarkov.dev/) e o
[espelho do Tarkov Stammtisch](https://api.tarkov-stammtisch.de/).
O suplemento vem de [tarkov-quest-data](https://github.com/szepiz/tarkov-quest-data)
via GitHub Pages ou o arquivo raw do mesmo projeto. A
[licença do suplemento](https://github.com/szepiz/tarkov-quest-data/blob/main/LICENSE.md)
distingue contribuições CC0 e dados derivados da wiki CC BY-SA 3.0.
A revisão de P0-4 precisa confirmar o escopo aplicável a cada arquivo
redistribuído, incluindo atribuição e compartilhamento pela mesma licença,
quando aplicáveis. A disponibilidade da API não estabelece por si só permissão
para redistribuir snapshots integrais.

A eliminação do terminal para o jogador foi implementada. A liberação da
primeira execução completamente offline depende de incluir os cinco dados
autorizados e homologar o ZIP em Windows limpo (P0-4 e P0-1).

Validação desta etapa: 355 testes aprovados com
`tools.run_isolated_tests`, quatro deles novos para P0-3. O teste de primeira
execução usa um pacote sintético, cache vazio e rede simulada. Ele verifica
leitura dos recursos sem alterá-los, onboarding, progressão por modo,
Hideout, Needed Items e Main Goals. A suíte confirmou os hashes do banco
e das preferências reais. Ainda falta o teste do ZIP com ACL de somente
leitura em um Windows sem Python instalado.

## Atualização de P0-4 (2026-11-24)

**P0-4 permanece aberto.** A [auditoria de licenciamento](V1_0_LICENSE_AUDIT.md), o [manifesto de recursos](V1_0_RESOURCE_MANIFEST.md) e o [rascunho de avisos](../THIRD_PARTY_NOTICES.md) documentam as fontes, condições e exclusões. Os cinco snapshots offline, a mídia e os guias ainda não têm base suficiente para entrar no ZIP. A seleção de dependências deve ser conferida contra o futuro staging, incluindo fontes correspondentes e substituição de DLLs na rota LGPL. A distribuição pública depende também da autorização do titular do código, da revisão da identidade e da homologação do ZIP em P0-1. Nenhum recurso foi incorporado nesta etapa.
