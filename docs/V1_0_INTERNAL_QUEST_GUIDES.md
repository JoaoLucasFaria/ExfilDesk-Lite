# Guias de quests no EXE interno

1. Extraia o ZIP interno e abra `TarkovWikiLite.exe` pelo Explorador.
2. Em **Settings → Guide References**, clique em **Import Guide Folder** e escolha a pasta local que contém os JSONs por ID de quest.
3. Confira a quantidade de arquivos válidos e rejeitados. Se houver catálogo pessoal, confirme a substituição pelos arquivos válidos. Cancelar, importar uma pasta sem arquivos válidos ou falhar ao gravar preserva o catálogo anterior.
4. Em Quests, abra uma missão com referência e clique em **View Location Guide**. Fixe a missão para usar o mesmo guia na Home ou no Companion.

A importação copia somente os metadados validados. O catálogo pessoal fica em `%LOCALAPPDATA%\TarkovWikiLite\profile\guide_catalogs\personal.json`. A pasta original pode mudar depois. As imagens ficam em `%LOCALAPPDATA%\TarkovWikiLite\cache\guide_images`. O cache permite abrir imagens já disponíveis offline. **Clear Cache** limpa imagens armazenadas, preservando o catálogo pessoal. A instalação pode ser substituída mantendo o perfil no AppData.

## Prioridade das fontes

A aplicação escolhe uma fonte inteira. Se a fonte explícita estiver indisponível ou não contiver a missão, a interface informa o estado. A prioridade é:

1. Override de desenvolvimento `EXFILDESK_GUIDES_DIR`, com caminho absoluto.
2. Pasta selecionada em **Use External Folder**, persistida nas preferências. Use **Clear External Folder** para voltar à fonte seguinte.
3. Catálogo pessoal importado.
4. Catálogo versionado previamente instalado e validado em `profile/guide_catalogs/versioned.json`.
5. `guides/` do checkout em execução Python, quando presente.

**Active source** identifica a seleção. Um override legado ou uma pasta externa configurada tem prioridade sobre um catálogo pessoal recém-importado. Para o uso pessoal comum, basta abrir o EXE depois de importar uma vez.

## Catálogo versionado e homologação

O ponto de instalação local aceita um documento com formato, versão, origem e guias por ID. Valida um SHA-256 esperado, fornecido por um canal confiável, sobre o documento sem o campo `sha256`. A serialização canônica usa JSON UTF-8 com chaves ordenadas, caracteres não ASCII escapados e separadores compactos. A validação ocorre antes de uma substituição atômica, preservando a versão instalada em caso de erro. Downloads automáticos de catálogos estão desabilitados nesta etapa. A fonte autorizada, a obtenção do digest confiável e sua integração futura ainda precisam de definição.

Para homologação entre execuções, a opção de diagnóstico `--pmc-sandbox --sandbox-profile-dir <pasta no TEMP>` mantém um perfil descartável próprio para reiniciar o EXE. O fluxo normal pelo Explorador usa AppData e dispensa argumentos. O download de imagens continua sob demanda, sujeito às condições da origem.

**P0-1 e P0-4 continuam abertos.** Nenhum JSON de guia ou imagem foi adicionado ao ZIP. A importação local não representa autorização de redistribuição.
