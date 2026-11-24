# V1.0 P0-1 — Build Windows para homologação interna

**Uso local exclusivo do mantenedor. P0-1 e P0-4 permanecem abertos. A publicação e o compartilhamento do ZIP estão fora desta etapa.**

## Gerar o pacote

Use Windows x64, CPython 3.14.6 x64 da Python Software Foundation e PowerShell. Na raiz do checkout:

```powershell
py -3.14 -m venv dist/build-venv
.\dist\build-venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r tools/windows-internal-requirements.txt
.\dist\build-venv\Scripts\python.exe -m tools.build_windows_internal
```

Para preparar a instalação offline do ambiente de build, use `pip download --require-hashes --only-binary=:all: --dest <wheelhouse> -r tools/windows-internal-requirements.txt` e acrescente `--no-index --find-links <wheelhouse>` à instalação. A receita cria um diretório novo em `dist/windows-internal-*` a cada execução. Ele contém a pasta `TarkovWikiLite`, o ZIP marcado `INTERNAL`, `manifest.json`, `SHA256SUMS.txt`, `build.log` e o diagnóstico de análise em `work`. O manifesto acompanha o ZIP como arquivo separado e inclui o hash do ZIP. O ambiente fixado e o inventário permitem repetir e comparar a seleção. Não há garantia de igualdade binária entre instalações do toolchain.

PyInstaller 6.21.0 usa hooks para PySide6 e suporta a distribuição onedir com CPython 3.14. A etapa de análise produz um inventário comparável com o staging e facilita a investigação de imports ausentes. Nuitka exigiria também um compilador e aumentaria o número de entradas a fixar nesta rodada. O executável abre pelo Explorer e mantém DLLs, bindings e plugins em arquivos externos em `_internal`. [PyInstaller onedir](https://pyinstaller.org/en/v6.21.0/man/pyi-makespec.html)

## Conteúdo e limites

A especificação começa em `main.py`, sem dados adicionais do projeto. A receita verifica a seleção de bibliotecas e plugins nativos, origens registradas nas wheels, módulos do executável e correspondência entre inventário e staging. Qualquer entrada inesperada bloqueia a montagem do ZIP. A seleção aplica o [manifesto de recursos](V1_0_RESOURCE_MANIFEST.md) ao uso local do código do mantenedor. O código compilado continua pendente de aprovação pública.

- O runtime usa CPython, a biblioteca padrão selecionada, SQLite, PySide6 Essentials, Shiboken, Pillow e as dependências nativas necessárias. Qt usa Core, Gui, Widgets e Network com plugins Windows, JPEG, WebP, estilo Windows e Schannel. Python também traz OpenSSL para sua própria pilha TLS.
- A seleção exclui os cinco snapshots My PMC, os JSONs de contadores e Main Goals, guias, imagens, mapas, todos os caches, bancos, INIs, backups, fixtures, logs e ambientes virtuais. Exclui Addons, PDF, WebEngine, QML, traduções do Qt e o rasterizador OpenGL de software opcional.
- Com perfil novo e sem rede, o onboarding e o progresso registrado ficam disponíveis. My PMC informa os catálogos que faltam. Main Goals informa a ausência de regras e os contadores sem regras ficam sem inferência. Download PMC Catalogs só começa após confirmação e pode recuperar os catálogos remotos que passarem pelas validações existentes. A operação não fornece os dois JSONs de regras retirados do build.
- Os dados de execução ficam em `%LOCALAPPDATA%\TarkovWikiLite`. Para homologação persistente use uma VM descartável ou uma conta Windows exclusiva para testes. O argumento `--pmc-sandbox --onboarding` é útil para uma sonda temporária complementar. Ele usa outro destino e descarta o perfil ao fechar.

## Checklist em Windows x64 limpo, sem Python

Registre versão do Windows, hash do ZIP, modo de rede, resultado e evidência de cada item. Use uma VM nova para evitar o perfil pessoal. Execute os cenários offline e online em perfis de teste distintos.

1. Confirme que Python e ferramentas de desenvolvimento não estão instalados. Confira o SHA-256, extraia em caminho com espaços e caracteres acentuados e abra o EXE pelo Explorer com conta comum. Desabilite a rede antes da primeira execução.
2. Complete o onboarding offline e abra Home, Settings, Quests, Items e My PMC. Verifique as mensagens de ausência e que a interface não presume resultados de progressão. Abra Main Goals e confira a mensagem de regras ausentes.
3. Registre níveis distintos em PvP e PvE e altere uma preferência. Feche normalmente, reabra, confira ambas as mudanças e localize o banco SQLite e o INI no Local AppData. Tente abrir uma segunda instância enquanto a primeira mantém o perfil aberto. Confira o aviso e o encerramento da segunda instância.
4. Em Settings, exporte, faça backup, altere o perfil e confirme importação e restauração. Verifique Reset PMC no modo selecionado e Clear Cache com progresso preservado.
5. Abra outra extração em pasta distinta. Com permissões de leitura e execução sobre a pasta do aplicativo, inicialize e confira que o mesmo perfil e os dois modos permanecem disponíveis. Compare os hashes da instalação antes e depois.
6. Para recuperação, revise os termos aplicáveis às fontes antes de conectar a VM. Abra Download PMC Catalogs, cancele e verifique que a ação não iniciou download. Confirme em uma execução separada. Teste rede indisponível durante a operação e verifique a mensagem e a preservação do estado anterior. Com rede disponível e uso autorizado, confirme validação e recuperação de Quests, Items e My PMC. Registre as fontes e o resultado por modo. Confira carregamento de PNG, JPEG e WebP onde houver conteúdo.
7. Abra Companion Second Screen. Verifique preferências, reabertura e quests fixadas com dados disponíveis. Abra Companion In-Game, teste os estados, o atalho e o comportamento em Borderless quando houver um ambiente de jogo. Feche as janelas e confirme que o aplicativo libera o lock.
8. Compare a pasta extraída com o manifesto. Registre quaisquer dependências do sistema já instaladas na VM. Em outra cópia da extração, substitua a seleção Qt, PySide6 e Shiboken em conjunto por binários compatíveis de uma compilação de teste e repita inicialização, plugins e HTTPS.

## Revisão de licenças

O manifesto identifica origem, versão, licença ou revisão pública pendente para cada arquivo. A receita copia os avisos do projeto e os textos de CPython, Pillow, PyInstaller, Qt LGPLv3/GPLv3, OpenSSL e libffi. Os textos das wheels PySide6 Essentials e Shiboken precisam de revisão porque os metadados declaram opções livres e a seleção de arquivos na wheel traz apenas o texto comercial. Antes de qualquer distribuição, identificar a fonte correspondente exata de Qt/PySide6/Shiboken e de componentes incorporados, conservar os avisos aplicáveis, confirmar os textos LGPLv3/GPLv3 aplicáveis e documentar e testar a substituição das bibliotecas compatíveis. As bibliotecas e plugins externos permitem preparar o teste de substituição sem reconstruir o EXE. A revisão também precisa abranger codecs estáticos de Qt e Pillow, OpenSSL, libffi, MSVC REDIST e a cadeia do runtime. Os avisos de redistribuição da seleção completa seguem pendentes. [Qt LGPL](https://doc.qt.io/qtforpython-6/overviews/qtdoc-lgpl.html) · [Qt Licensing](https://doc.qt.io/qt-6/licensing.html) · [PyInstaller](https://pyinstaller.org/en/v6.21.0/license.html) · [Microsoft REDIST](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution)

Execute a suíte do código-fonte separadamente com `python -m tools.run_isolated_tests discover -s tools -p "test_*.py"` no ambiente de desenvolvimento. Os resultados do executável e da VM devem ter evidências próprias.
