# Política de organização do repositório V1.0

| Local | Conteúdo |
| --- | --- |
| GitHub | Código, ferramentas de auditoria e revisão, testes, receita e lockfile de build, documentação técnica e recursos com publicação aprovada. Recursos históricos ainda em revisão exigem decisão explícita antes da publicação. |
| ZIP público | Executável, dependências, avisos e recursos autorizados necessários à execução, selecionados pelo manifesto do empacotamento. |
| AppData | Progresso, preferências, caches, backups e conteúdo baixado durante o uso. O perfil Windows usa `%LOCALAPPDATA%\TarkovWikiLite`. |
| Checkout local | Recursos em revisão, arquivos temporários, relatórios regeneráveis, builds internos, ambientes virtuais e dados locais do mantenedor. |

Excluir imagens do ZIP ainda exige verificar os termos de consulta, exibição e cache de cada fonte. P0-1 e P0-4 permanecem abertos. Consulte a [auditoria de licenciamento](V1_0_LICENSE_AUDIT.md) e o [manifesto de recursos](V1_0_RESOURCE_MANIFEST.md).

## Inventário de fichas de chaves sem alterar o índice

Execute na raiz do checkout. A origem dos arquivos está em revisão. Toda ficha nova é candidata a revisão de licença e procedência antes de qualquer staging, mesmo se já estiver marcada como curada. Fichas rastreadas também continuam sujeitas à revisão para publicação.

```powershell
$env:GIT_OPTIONAL_LOCKS = '0'
$tracked = @(git ls-files --cached -- 'data/key_guides/*.json')
if ($LASTEXITCODE -ne 0) { throw 'Falha ao consultar o índice Git.' }
$existing = @(Get-ChildItem -LiteralPath data/key_guides -File -Filter '*.json' -Recurse |
    ForEach-Object { $_.FullName.Substring((Get-Location).Path.Length + 1).Replace('\', '/') })
$new = @($existing | Where-Object { $_ -cnotin $tracked })
$missing = @($tracked | Where-Object { $_ -cnotin $existing })

[pscustomobject]@{
    Existentes = $existing.Count
    Rastreadas = $tracked.Count
    NovasParaRevisar = $new.Count
    RastreadasAusentes = $missing.Count
}
$new | ForEach-Object { "Revisar origem e licença — $_" }
$missing | ForEach-Object { "Rastreada ausente no disco — $_" }
```

O ignore continua cobrindo fichas novas para evitar staging acidental. As fichas rastreadas ficam no índice e no checkout. Se uma adição for aprovada, selecione o caminho exato em uma operação explícita. A marca de qualidade editorial e a autorização para publicação são decisões independentes.

## Relatórios de auditoria

As sondas rodaram em cópia temporária com os catálogos disponíveis na máquina, sem perfil ou backups. Os quatro geradores produziram saídas. A busca por referências no código e nos testes não identificou esses JSONs como fixtures essenciais.

| Relatório | Gerador e insumos | Decisão |
| --- | --- | --- |
| `pmc_counter_coverage.json` | `tools.audit_pmc_counters` com catálogos PvP/PvE e regras de contadores. | A cópia regenerada teve o mesmo SHA-256. JSON ignorado e preservado no disco. O Markdown editorial permanece rastreado. |
| `pmc_requirements_audit.json` | `tools.audit_pmc_requirements` com catálogos PvP/PvE, suplemento e regras atuais. | O conteúdo dos modos divergiu. Preservar o snapshot rastreado. |
| `pmc_regular_audit.json` | `tools.audit_pmc_catalog --mode regular --faction BEAR --level 1 --all-traders-ll1` com catálogo PvP e suplemento. | Contagens e quests divergiram mesmo reproduzindo os parâmetros registrados. Preservar o snapshot rastreado. |
| `pmc_main_goals_audit.json` | `tools.audit_pmc_main_goals` com catálogos locais e, para a comparação histórica, snapshots externos. | A saída local divergiu, inclusive nas seções de fontes externas. As revisões históricas exatas não foram confirmadas. Preservar o snapshot rastreado. |

## Próxima seleção para desenvolvimento

Revise o diff e selecione caminhos explícitos por finalidade. Código, testes, ferramentas, receita e documentação devem continuar juntos quando necessários à reprodução. Verifique origem e permissões antes de acrescentar recursos de terceiros. Preserve `guides/`, as fichas de chaves e loot e os dois JSONs de regras My PMC enquanto a estratégia pública estiver aberta.
