# Manifesto de recursos da V1.0

Inventário de 24 de novembro de 2026. Quantidades são do checkout, incluindo alterações locais. Tamanhos usam unidades decimais, antes da compactação. Grants, atribuições, restrições e fontes estão detalhados na [auditoria de licenciamento](V1_0_LICENSE_AUDIT.md). **Approved** identifica uma base documental suficiente para o uso indicado. **Approved with Conditions** indica componentes elegíveis mediante cumprimento das condições. **Unverified** fica fora da seleção pública atual. **Excluded** fica fora do ZIP planejado.

## Recursos de projeto, dados e mídia

| Caminho ou padrão | Volume aproximado | Origem e estado | Tratamento no ZIP |
|---|---:|---|---|
| `main.py`, `app/**/*.py` | 76 arquivos, 775 KB | Código do projeto. **Unverified** para publicação até decisão formal do titular e revisão de contribuições | Selecionar apenas código de execução após autorização |
| `app/models/pmc_group_counters.json` | 1, 25,5 KB | Regras curadas e IDs do jogo. **Unverified** para redistribuição integral | Rastrear entradas e confirmar origem autoral ou licença |
| `app/models/pmc_main_goals_catalog.json` | 1, 4,4 KB | Curadoria usa AquaPado, TarkovTracker, Steam e capítulos de tarkov-quest-data. **Unverified** | Revisar IDs, seleção, capítulos, finais e redação contra fontes autorizadas. [AquaPado Collector](https://tarkov.aquapado.com/guide/en/quest/collector/) · [TarkovTracker](https://tarkovtracker.org/) · [Catálogo de capítulos](https://szepiz.github.io/tarkov-quest-data/api/maps.json) |
| `guides/*.json` | 391, 1,05 MB, 2.390 referências | Índices de quests com links da Wiki e do CDN Wikia. **Unverified** | Excluir o lote. Examinar a origem editorial dos índices e preferir links de página quando a mídia não for autorizada |
| `data/key_guides/*.json` | 260, 215 KB | 236 `draft_auto` e 24 outros registros. Referências à Wiki em 251 fichas e ao KappaPath em 10, com sobreposição possível. **Unverified** | Excluir o lote. Revisar separadamente ficha por ficha, fontes e redação independente. [Wiki](https://escapefromtarkov.fandom.com/wiki/Escape_from_Tarkov_Wiki) · [KappaPath](https://kappapath.com/) |
| `data/item_loot_guides/*.json` | 2, 1,5 KB | Curadoria com fonte Wiki. **Unverified** | Excluir até verificar conteúdo, adaptação e créditos |
| Ícones locais, fontes, mapas, capturas, áudio ou binários de mídia | Zero assets binários versionados neste checkout | UI estilizada em Python e Segoe UI do sistema. Artes remotas do jogo, Wiki ou terceiros **Unverified** | Usar fonte do sistema. Ícone original com autoria registrada é a alternativa. Excluir fontes copiadas e arte externa |
| `cache/**` | 1.527 arquivos, 182,7 MB | Respostas de API, HTML, JSON/CSV, 256 `.img` e 93 PNG. **Excluded** | Excluir a pasta inteira. Inclui imagens de itens via assets.tarkov.dev, guias/quests via Fandom/Wikia e quaisquer mapas/capturas/cache derivado. Obter conteúdo posteriormente somente quando seus termos aplicáveis estiverem verificados |
| Itens, preços, crafts, barters, ofertas e Where to Find | Sem snapshots versionados identificados | Tarkov Stammtisch REST e espelho Tarkov.dev. **Unverified** para embutir | Consulta direta conforme termos confirmados. Não usar os caches como recurso de build |
| `audit/`, `planning/`, `tools/` | 17 + 2 + 81 arquivos, cerca de 2,72 MB | Relatórios derivados, ferramentas e fixtures de desenvolvimento. **Excluded** | Manter no ambiente do mantenedor. Extrair apenas documentação aprovada para usuários |
| Banco, configurações e backups | 1 banco em `data/`, 1 INI em `config/`, 2 arquivos em `backups/`, 2 em `backup_pmc_tests/`, além de cópias na raiz | Perfil e backups locais. **Excluded** | Gerar perfil no destino de dados do usuário. Excluir bancos, sidecars SQLite, exports, preferências e cópias locais |
| `test-output/`, `__pycache__/`, `.git/`, `.venv/`, `*.spec`, `build/`, `dist/` antigos | 4 relatórios locais em `test-output/`, nenhum build/spec identificado | Material local de desenvolvimento. **Excluded** | Usar staging novo. Recolher só arquivos de execução aprovados |
| Licenças e avisos próprios de release | Este manifesto, auditoria e rascunho | Documentação produzida para o projeto. **Approved** como material de preparação | Selecionar avisos públicos e anexar textos oficiais das licenças dos componentes efetivamente entregues |

## Pacote offline My PMC

Todos os cinco arquivos estão **Unverified** e ficam fora do ZIP público por enquanto. Os tamanhos referem-se a caches locais, não a artefatos de release.

| Arquivo | Registros / tamanho | Origem e risco de derivação | Evidência e créditos necessários |
|---|---:|---|---|
| `tasks_regular.json` | 503 / 2.096 KB | [Quests PvP no espelho](https://api.tarkov-stammtisch.de/api/v2/regular/tasks), com tradução, objetivos, texto, recompensas, nomes e referências externas | Permissão para snapshot localizado. Registrar contribuintes upstream e créditos por origem |
| `tasks_pve.json` | 499 / 2.082 KB | [Quests PvE no espelho](https://api.tarkov-stammtisch.de/api/v2/pve/tasks), transformação equivalente no modo PvE | Aprovação separada por snapshot e idioma, inclusive dados da Wiki ou do jogo quando presentes |
| `pmc_requirements.json` | 540 / 82,5 KB | [Fatia requirements](https://raw.githubusercontent.com/szepiz/tarkov-quest-data/main/api/quests/requirements.json) do combinado, com campos de origem mista | Identificar revisão e proveniência por campo. Confirmar versão e termos para cada origem, com créditos à Wiki e outros upstreams quando aplicáveis |
| `item_hideout_requirements_regular.json` | 26 estações / 46,1 KB | [Hideout PvP](https://json.tarkov.dev/regular/hideout) ou espelho, normalizado pelo aplicativo. Mantém nomes, IDs, níveis, materiais e pré-requisitos | Registrar endpoint e revisão, permitir a transformação e redistribuição do resultado, atribuir fontes conforme grants |
| `item_hideout_requirements_pve.json` | 26 estações / 46,1 KB | [Hideout PvE](https://json.tarkov.dev/pve/hideout) ou espelho, normalização por modo | Mesma evidência, específica para PvE |

Procedimento após autorização. Criar um staging separado do cache pessoal. Registrar licença, titular, revisão, data, endpoint, hash de entrada, transformação, hash de saída e referência da autorização. Produzir os cinco arquivos nos esquemas aceitos e executar:

```text
python -m tools.prepare_pmc_catalog_bundle <entradas-aprovadas> <staging>/app/resources/pmc_catalogs --snapshot <revisao> --review-reference <registro-da-aprovacao>
```

O gerador verifica tamanho, contagem, cobertura, esquema e integridade. O campo de referência vincula uma decisão externa. Incluir somente o manifesto resultante e as cinco entradas autorizadas, com os avisos correspondentes. A licença continua pendente se algum dos cinco não passar pela revisão. A obtenção pela interface preserva o fluxo sem terminal, mas só deve ser oferecida publicamente para fontes cujos termos cubram a operação.

## Componentes do binário

| Componente | Inventário local aproximado | Estado para o ZIP |
|---|---:|---|
| CPython 3.14.6 x64 e stdlib | 1 runtime e subconjunto a medir em staging | **Approved with Conditions**, licença PSF e licenças incorporadas da seleção |
| SQLite 3.50.4 | 1 biblioteca upstream, DLL ou vínculo a conferir | **Approved**, domínio público upstream para o SQLite. Binário e extensões precisam corresponder ao inventário final |
| Pillow 13.0.0 | 219 arquivos / 16,5 MB instalados | **Approved with Conditions** para Pillow sob MIT-CMU. Codecs e bibliotecas da wheel ainda precisam ser confrontados com as licenças correspondentes |
| PySide6, Essentials, Shiboken6 6.12.0 | 76 + 2.546 + 77 arquivos / 230 MB instalados | **Approved with Conditions** para subconjunto LGPLv3: Core/Gui/Widgets/Network, bindings, Shiboken e plugins elegíveis. Confirmar fonte, avisos e substituição de bibliotecas |
| PySide6 Addons 6.12.0 | 1.254 / 105 MB instalados | **Excluded** por padrão. Sem import direto em produção. Revisar se o build final demonstrar dependência |
| PySide6 Pdf e WebEngine 6.12.0.140 | 27 + 135 / 355 MB instalados | **Excluded**. Sem import direto em produção. Excluir também `qpdf.dll` e componentes Chromium coletados por engano |
| Qt plugins nativos | Candidatos qwindows, formatos de imagem, estilo Windows e TLS | **Approved with Conditions** apenas para plugins que passarem revisão individual e teste. Plugins recolhidos por heurística ficam fora até verificação |
| Runtime MSVC, empacotador, OpenSSL e bibliotecas adicionais | Quantidade depende da receita final | **Unverified** até fechar versões, origem, lista REDIST, dependência nativa e licença de bootloader |

O manifesto operacional do próximo build deve listar cada arquivo do staging com caminho, versão, SHA-256, licença, origem, estado, texto de aviso e referência de aprovação. O inventário acima é a seleção documental. O ZIP deve ser comparado com a lista aprovada, incluindo DLLs, plugins carregados, componentes estáticos do SBOM e conteúdo dos arquivos internos do empacotador.
