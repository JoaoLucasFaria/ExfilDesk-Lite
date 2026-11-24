# Snapshots locais do My PMC

A importação destina-se à homologação interna. Selecione uma pasta local com o manifesto e os cinco catálogos de quests, Hideout e requisitos suplementares. O aplicativo valida o conjunto inteiro antes de gravar a nova versão.

## Preparar e importar

Prepare os cinco arquivos com fixtures sintéticas ou entradas explicitamente aprovadas para o teste. Use uma revisão inteira crescente por perfil.

```powershell
python -m tools.prepare_pmc_catalog_bundle .\fixtures-sinteticas .\snapshot-de-teste --snapshot teste-001 --review-reference "Fixtures sinteticas de homologacao" --revision 1 --origin "Synthetic local test"
```

O manifesto registra formato, versão de esquema, revisão, rótulo, origem declarada, hashes e contagens. O campo `app_catalog_format` identifica a geração de compatibilidade. A validação mantém os limites de tamanho, cobertura por modo, vínculo com o suplemento, esquema de Hideout e referências essenciais. SHA-256 verifica integridade em relação ao manifesto selecionado pelo usuário.

No próximo EXE interno, abra **Settings → My PMC Data → Import My PMC Snapshot**, selecione a pasta e confira o resultado. Feche e reabra o aplicativo. A sessão de importação mantém sua versão inicial até reiniciar. Para homologar sem o perfil pessoal, use `--pmc-sandbox --sandbox-profile-dir <pasta no TEMP>` nas duas execuções. Confira Quests e Hideout em PvP e PvE, requisitos suplementares, Clear Cache e uma reinicialização com a rede desligada.

## Armazenamento e recuperação

A instalação normal usa `%LOCALAPPDATA%\TarkovWikiLite\profile\pmc_catalogs`.

- `snapshots/<sha256-do-manifesto>/` guarda cada versão validada como conjunto de seis arquivos.
- `active.json` aponta para a revisão ativa e a última revisão válida anterior.
- `install.lock` serializa instalações com QLockFile. O lock normal do perfil continua protegendo a aplicação.
- `.staging-*` e `.activate-*` são temporários ignorados pela leitura. Uma interrupção pode deixar arquivos órfãos nesses caminhos.

O instalador grava e sincroniza a candidata em staging no mesmo volume, valida o conjunto gravado e renomeia sua pasta fechada. Em seguida, grava e sincroniza o novo registro em um arquivo temporário e substitui `active.json` atomicamente. Uma interrupção antes da troca conserva a ativação anterior. Uma candidata concluída pode ser reutilizada numa nova tentativa. Instalar a mesma revisão com o mesmo manifesto é idempotente. São rejeitados downgrades e reaproveitamento da revisão para outro conteúdo.

Se a versão ativa falhar na verificação, a inicialização tenta a anterior apontada pelo registro. Isso não reduz a revisão mínima para novas instalações. Se ambas falharem ou o registro estiver ilegível, os caminhos preexistentes de bundle embarcado e cache seguem disponíveis. A leitura não escolhe pastas órfãs. Quando um snapshot local está em uso, Quests, Hideout e requisitos suplementares vêm da mesma revisão. O refresh desses catálogos reaproveita a revisão instalada. Novas versões entram por importação em Settings.

Os catálogos ficam fora da instalação e do cache de imagens. Clear Cache, reinicialização e substituição do EXE preservam os snapshots. A ausência de uma quest numa revisão deixa o progresso por ID disponível para uma revisão futura.

## Publicação futura

P0-1 e P0-4 continuam abertos. Antes de oferecer atualizações públicas, aprovar os direitos das revisões exatas e verificar a assinatura de um manifesto confiável antes de passar a candidata ao mesmo validador e instalador local. O importador atual é offline e a origem do manifesto é declarada, sem autenticação.
