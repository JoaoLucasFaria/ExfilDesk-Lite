# Seasonal S2B data audit

## Initial coverage

| Feature | PvP and PvE before S2B | Seasonal before S2B | S2B change |
| --- | --- | --- | --- |
| Items search and item details | Shared English index and per-item details, including related-item links and images | Same identity information | Reused the existing search, details and thumbnail cache |
| Crafts in both directions | Mode-specific mirror with legacy fallbacks, cached by mode | Disabled in Items and in the recipe service | Official JSON endpoint per mode, same indices and UI, and a season-qualified cache |
| Barters in both directions | Mode-specific REST catalog or JSON mirror, cached by mode | Disabled in Items and in the recipe service | Official JSON endpoint per mode, with exact input and output counts and published limits |
| Hideout usage and station localization | Same-mode public catalog and player-tracked station levels in My PMC | Already integrated with a season-qualified catalog | Reused both sources for station names and access checks |
| Cash purchases | Separate per-item mirror request that could include noncash trades | Unavailable | Indexed official cash offers from the existing bulk Items and Traders download |
| Trader resale | Separate mode-aware price index and offline cache | Already season-aware | Kept resale separate and reused its worker for the two independently cached indices |
| Profile access checks | Recipe and purchase requirements mostly informational | No recipe checks | Read station levels, loyalty, PMC level where published for a trader tier, and recorded quest states from the active profile |
| Offline | Legacy recipe, resale, and per-item purchase caches | Hideout and resale caches only | Added season-qualified recipe and cash-purchase snapshots. Legacy recipe caches remain readable |

## Official JSON snapshot

Retrieved on 2026-11-29 from the [Tarkov.dev endpoint manifest](https://json.tarkov.dev/endpoints).
Requested `crafts`, `barters`, `traders`, `items`, and `hideout` independently
for each of `regular`, `pve`, and `pvp-season`.

| Mode | Crafts input / parsed | Barters input / parsed | Traders | Hideout stations | Items | Cash rows input / displayed | Items with cash offers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Regular PvP | 214 / 214 | 888 / 888 | 16 | 26 | 5,498 | 2,678 / 2,673 | 2,617 |
| PvE | 214 / 214 | 888 / 888 | 16 | 26 | 5,498 | 2,678 / 2,673 | 2,617 |
| Seasonal PvP | 214 / 214 | 905 / 905 | 16 | 26 | 5,498 | 2,648 / 2,643 | 2,587 |

- Crafts publish the station ID, tier, duration in seconds, `requiredItems`,
  `productItem`, optional quest IDs, quest items, and edition restrictions.
  `attributes.tool` identifies reusable tools. The empty input list for Bitcoin
  Farm is a legitimate craft. Quest-item counts are sometimes absent and show
  as unknown. An edition or untracked special condition keeps access unverified.
- Barters publish trader ID, `requiredItems`, `offeredItem`, loyalty,
  optional quest unlock, and purchase limit. The generic dogtag reference
  `customdogtags12345678910` has no item page. It remains visible as a
  payment with its published quantity and minimum dogtag level.
- `traders` publishes trader names, currencies and loyalty thresholds, including
  PMC level, reputation, and commerce. It does not list detailed purchase
  offers. `items.buyFromTrader` supplies the cash amount in its original currency,
  loyalty, quest, restock amount, and limit. The converted `priceRUB` is not
  the payment amount for a USD or EUR offer. `items.sellToTrader` is resale.
  Five equivalent cash rows per mode collapsed after ignoring restock metadata.
  Live stock and an individual player's remaining purchase allowance are unavailable.
- Equal craft counts do not establish identical conditions. Seasonal barter
  examples include one 14.4 KORD SSD for a Graphics Card at Mechanic LL2,
  and one Black Division Encryption Keys for 120 BP gs at Prapor LL3.
  These records were absent from the sampled regular PvP barter response.

Craft and barter output and input directions use the same validated index.
Malformed rows without usable output or required barter inputs cannot form a
relation. Unknown quantities and unsupported player conditions remain visible
as unknown. Access labels evaluate only the published gates and recorded PMC
facts. They do not check material ownership, live offer stock, eligibility by
game edition, or purchase allowance.

Seasonal recipes and bulk Trader data verify the active season before and
after the request. Disk and memory keys include the entire season profile ID.
A refresh failure preserves the prior snapshot for that same profile. A new
season starts with its own cache. Legacy per-item mirror purchase caches stayed
on disk. The Items purchase section now uses the new official cash snapshot.
