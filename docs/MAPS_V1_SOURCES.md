# Maps V1 source audit

Checked November 26, 2026. The catalog opens community maps on their original
publication pages. There are currently no third-party image endpoints enabled
for in-app display or offline caching. No map image is bundled.

[RE3MR](https://reemr.se/) publishes these maps under
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
The author's [FAQ for website and application use](https://reemr.se/about/)
asks developers to contact the author. This catalog uses original page links
pending confirmation for in-app delivery and offline copies.

## Confirmed 3D artwork

The publication pages list static editions. The checks below used the
image links published on those pages, with partial HTTPS reads to verify
headers and pixel dimensions. A 403 records the result from this environment
and leaves file availability and dimensions unverified. All editions in this
table open externally.

| Location | Original publication and editions | Original image endpoint checks |
| --- | --- | --- |
| Customs | [RE3MR](https://reemr.se/customs/), Customs and Dorms 3D | [Customs PNG](https://maps.reemr.se/Customs/re3mrCustoms2.png) and [Dorms PNG](https://maps.reemr.se/Customs/re3mrDorms3d.png) returned 403 |
| Woods | [RE3MR](https://reemr.se/woods/), Woods, clean Woods and Train Depot | [Woods PNG](https://www.reemr.se/maps/Woods/WoodsRe3mrPNG.png), [clean JPEG](https://reemr.se/maps/Woods/WoodsRe3mrClean.jpg) and [Train Depot PNG](https://reemr.se/maps/Woods/TrainDepotHQ.png) returned 403 |
| Shoreline | [RE3MR](https://reemr.se/shoreline/), Shoreline and Resort | [Shoreline PNG](https://reemr.se/maps/Shoreline/re3mrShoreline2.png) and [Resort PNG](https://reemr.se/maps/Shoreline/Resort/re3mrShorelineResort.png) returned 403 |
| Reserve | [RE3MR](https://reemr.se/reserve/), Reserve and Tunnels 3D | [Reserve PNG](https://reemr.se/maps/Reserve/Re3mrReserveLossless.png) and [Tunnels PNG](https://maps.reemr.se/Reserve/re3mrReserveTunnels3D.png) returned 403 |
| Interchange | [RE3MR](https://reemr.se/interchange/), Interchange and Mall interior | 206, [JPEG](https://www.re3mr.com/maps/Interchange/re3mrInterchange.jpg) 9600 × 5400 and [PNG](https://www.re3mr.com/maps/Interchange/re3mrULTRA3Dmap.png) 12241 × 8380 |
| Factory | [RE3MR](https://reemr.se/factory/) | 206, [PNG](https://www.re3mr.com/maps/Factory/FactorybyRe3mr.png) 13440 × 6656 |
| Lighthouse | [RE3MR](https://reemr.se/lighthouse/), Vertical and Horizontal. The author recommends the newer Vertical edition. | [Vertical PNG](https://reemr.se/maps/Lighthouse/re3mrLighthouseVERT.png) and [Horizontal PNG](https://reemr.se/maps/Lighthouse/re3mrLighthouseISO.png) returned 403 |
| Streets of Tarkov | [RE3MR](https://reemr.se/streetsoftarkov/), main map, Cache map and Lexos minefield | [Main PNG](https://reemr.se/maps/Streets/re3mrStreetsofTarkov.png), [Cache PNG](https://reemr.se/maps/Streets/re3mrStreetsofTarkovCache.png) and [Lexos PNG](https://reemr.se/maps/Streets/re3mrLexosMinefield.png) returned 403 |
| Ground Zero | [RE3MR](https://reemr.se/ground-zero/) | 206, [PNG](https://www.re3mr.com/maps/Groundzero/GroundZero.png) 2656 × 2160 |
| Labyrinth | [RE3MR](https://reemr.se/labyrinth/) | 206, [PNG](https://www.re3mr.com/maps/Labyrinth/re3mrLabyrinthPNG.png) 4800 × 4320 |
| Icebreaker | [RE3MR](https://reemr.se/icebreaker/), preliminary edition | [PNG](https://reemr.se/maps/Icebreaker/re3mrIcebreaker.png) returned 403 |

## Locations without a confirmed static 3D edition

- **The Lab** opens the [Tarkov Handbook 2D reference](https://thetarkovhandbook.com/Labs.html).
- **Terminal** opens the [RE3MR Terminal page](https://reemr.se/terminal/),
  which offers a 2D edition and lists its 3D edition as unavailable.

[Tarkov.dev's map index](https://tarkov.dev/maps/) and
[Customs 3D](https://tarkov.dev/map/customs-3d) were reviewed alongside the
[site's map metadata](https://github.com/the-hideout/tarkov-dev/blob/main/src/data/maps.json).
That metadata credits RE3MR for Customs 3D and lists separate interactive tile
and SVG sources. [The Tarkov Handbook's index](https://thetarkovhandbook.com/Maps.html)
helped cross-check available presentations, including The Lab in 2D. The
[Fandom Wiki map index](https://escapefromtarkov.fandom.com/wiki/Maps) could
not be inspected directly from the research environment.
