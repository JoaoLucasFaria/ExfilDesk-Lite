# Guias de quests no EXE interno

O build interno lê referências dos guias de um diretório externo indicado pelo mantenedor. A pasta continua fora do ZIP. O formato esperado é o da pasta `guides` do checkout, com um JSON por ID de quest.

## Abrir no Windows

Extraia o ZIP inteiro e mantenha a pasta `_internal` junto ao executável. No PowerShell, ajuste os dois caminhos:

```powershell
$env:EXFILDESK_GUIDES_DIR = 'D:\TarkovWikiLite\guides'
& 'C:\Teste do ExfilDesk\TarkovWikiLite\TarkovWikiLite.exe'
```

Use aspas se o caminho contiver espaços ou acentos. A configuração vale para os processos iniciados nessa sessão do PowerShell. Para testar com progresso descartável, passe `--pmc-sandbox` ao EXE. O Sandbox começa com perfil próprio. O teste pessoal com progresso existente usa a execução normal.

A configuração aponta para os JSONs originais em modo de leitura. O catálogo de quests continua sendo carregado pelo fluxo de Quests. Depois de selecionar uma missão, use **View Location Guide** e avance com **Next**. Para Home e Companion, fixe a missão em Quests e expanda o cartão fixado quando necessário. A primeira imagem de uma galeria é carregada sob demanda. O Second Screen também pode carregar as prévias dos cartões visíveis. Use as fontes remotas apenas nos termos aplicáveis.

Os downloads continuam sujeitos à origem HTTPS permitida. O cache fica em `%LOCALAPPDATA%\TarkovWikiLite\cache\guide_images` na execução normal. Uma referência já em cache pode ser exibida offline enquanto o JSON externo estiver acessível. **Settings → Clear Cache** remove as imagens de itens e quests reconhecidas no cache. Os catálogos, os JSONs externos, os backups e o progresso ficam preservados.

O app distingue referências indisponíveis, missão sem guia, guia sem imagens, JSON inválido, falha de rede e erro de imagem. As mensagens aparecem no painel ou na própria galeria.

## Escopo

P0-1 e P0-4 seguem abertos. O diretório externo é um mecanismo explícito para homologação pessoal. A obtenção definitiva e a autorização para redistribuir referências e imagens são pendências da versão pública.