# Avisos de terceiros — rascunho para a V1.0

Este rascunho acompanha a [auditoria](docs/V1_0_LICENSE_AUDIT.md) e deve ser consolidado a partir do inventário do ZIP. A referência a uma fonte informa a origem e não constitui autorização de redistribuição.

## Aviso de independência proposto

> Tarkov Wiki Lite is an independent companion for Escape from Tarkov. It is not affiliated with, endorsed by, or sponsored by Battlestate Games or the Escape from Tarkov Wiki. Escape from Tarkov and associated marks and game materials belong to their respective rights holders.

Se a identidade pública ExfilDesk for aprovada, substituir apenas o nome do aplicativo nesta declaração e revisar ícone, título e página de distribuição.

## Avisos para os componentes previstos

- **CPython 3.14.6** — Python Software Foundation e demais titulares identificados na distribuição. Anexar `LICENSE` da versão exata com os avisos históricos e das bibliotecas incluídas. [Licença CPython](https://github.com/python/cpython/blob/v3.14.6/LICENSE)
- **SQLite** — SQLite authors. Código upstream dedicado ao domínio público. Registrar versão do componente entregue. [SQLite Copyright](https://www.sqlite.org/copyright.html)
- **Pillow 13.0.0** — Pillow contributors, Secret Labs AB e Fredrik Lundh conforme o arquivo upstream. Incluir texto MIT-CMU e avisos de cada biblioteca nativa presente no artefato efetivo. [Licença Pillow](https://github.com/python-pillow/Pillow/blob/13.0.0/LICENSE)
- **Qt, PySide6 e Shiboken6 6.12.0** — The Qt Company e colaboradores. O build sob LGPLv3 deve informar o uso dessas bibliotecas, incluir LGPLv3 e GPLv3, preservar avisos e licenças dos plugins e componentes, indicar como obter a fonte correspondente à compilação e publicar instruções testadas para substituir as bibliotecas compatíveis. A versão final deste aviso precisa dos links ou anexos exatos e respectivos hashes. [Qt Licensing](https://doc.qt.io/qt-6/licensing.html) · [PySide6](https://pypi.org/project/PySide6/6.12.0/) · [Licenças de terceiros Qt](https://doc.qt.io/qt-6/licenses-used-in-qt.html)

## Créditos a completar quando a seleção for aprovada

- Identificar o empacotador e bootloader, o runtime MSVC e bibliotecas TLS, codecs e demais componentes selecionados. Registrar versão, titular, licença e obrigação por artefato.
- Creditar [Tarkov.dev / The Hideout](https://tarkov.dev/about), [Tarkov Stammtisch](https://api.tarkov-stammtisch.de/) e [szepiz / tarkov-quest-data](https://github.com/szepiz/tarkov-quest-data) como fontes para integrações efetivamente presentes. Para snapshots autorizados, acrescentar revisão, titular por fonte, licença e descrição das transformações.
- Para material da Wiki selecionado e autorizado, registrar título, autores ou histórico, revisão, URL, licença aplicável à versão e indicação de alterações. Se for aplicável o aviso do fornecedor do suplemento, creditar colaboradores da [Escape from Tarkov Wiki](https://escapefromtarkov.fandom.com/wiki/Escape_from_Tarkov_Wiki) e informar os termos confirmados por origem. A atribuição do licenciante precisa resolver a divergência entre BY-SA e BY-NC-SA antes da publicação.
- Para ícone próprio com distribuição autorizada, registrar autor, data e licença. Imagens do jogo, mídia da Wiki, guias de origem incerta e os cinco snapshots permanecem fora da seleção pública atual.
