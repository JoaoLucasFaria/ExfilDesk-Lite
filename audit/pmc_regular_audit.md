# My PMC quest requirement audit

Mode: regular; faction: BEAR; PMC level: 1
User quest progress is **not** read. 503 local quests and 540 supplemental records.

## Result states

- faction_locked: 17
- needs_review: 90
- potentially_available: 16
- upcoming: 380

## Data quality flags

- 180: Special dialogue/other requirement
- 36: Exclusive/failed quest branch needs status-aware checking
- 18: LL2+ exists only in supplemental loyalty
- 11: No published quest/trader prerequisites in the supplied data
- 9: OR prerequisite branch
- 8: Trader reputation is not tracked in the PMC profile
- 5: Not present in supplemental snapshot
- 2: Curated LL requirement: absent from supplemental source

## Highest-priority quests to review

| Quest | Trader | State | Potential issue |
|---|---|---|---|
| The Huntsman Path - Factory Chief | Jaeger | upcoming | Curated LL requirement: absent from supplemental source |
| The Huntsman Path - Sellout | Jaeger | upcoming | Curated LL requirement: absent from supplemental source |
| Dangerous Props | Skier | upcoming | LL2+ exists only in supplemental loyalty |
| Drip-Out - Part 1 | Ragman | faction_locked | LL2+ exists only in supplemental loyalty |
| Drip-Out - Part 2 | Ragman | faction_locked | LL2+ exists only in supplemental loyalty |
| Gunsmith Master - Part 1 | Mechanic | upcoming | LL2+ exists only in supplemental loyalty |
| Health Care Privacy - Part 2 | Therapist | upcoming | LL2+ exists only in supplemental loyalty |
| Health Care Privacy - Part 4 | Therapist | upcoming | LL2+ exists only in supplemental loyalty |
| Health Care Privacy - Part 6 | Therapist | upcoming | LL2+ exists only in supplemental loyalty |
| Hell on Earth - Part 2 | Prapor | upcoming | LL2+ exists only in supplemental loyalty |
| Irresistible | Skier | upcoming | LL2+ exists only in supplemental loyalty |
| Textile - Part 1 | Ragman | faction_locked | LL2+ exists only in supplemental loyalty |
| The Invisible Hand | Ragman | upcoming | LL2+ exists only in supplemental loyalty |
| The Punisher - Part 3 | Prapor | upcoming | LL2+ exists only in supplemental loyalty |
| The Punisher - Part 4 | Prapor | upcoming | LL2+ exists only in supplemental loyalty |
| The Survivalist Path - Thrifty | Jaeger | upcoming | LL2+ exists only in supplemental loyalty |
| The Tarkov Shooter - Part 2 | Jaeger | upcoming | LL2+ exists only in supplemental loyalty |
| The Tarkov Shooter - Part 4 | Jaeger | upcoming | LL2+ exists only in supplemental loyalty |
| The Tarkov Shooter - Part 6 | Jaeger | upcoming | LL2+ exists only in supplemental loyalty |
| Wet Job - Part 1 | Peacekeeper | upcoming | LL2+ exists only in supplemental loyalty |
| A Big Loss | Ragman | faction_locked | Special dialogue/other requirement |
| A Difficult Choice | Therapist | needs_review | Exclusive/failed quest branch needs status-aware checking |
| A Healthy Alternative | Therapist | needs_review | Exclusive/failed quest branch needs status-aware checking |
| A Helping Hand | Mechanic | potentially_available | No published quest/trader prerequisites in the supplied data |
| Abandoned Cargo | Therapist | needs_review | Special dialogue/other requirement |
| Aid Stations | Therapist | upcoming | OR prerequisite branch |
| Akimbo | Ragman | needs_review | Not present in supplemental snapshot; Special dialogue/other requirement |
| Anesthesia | Prapor | upcoming | Special dialogue/other requirement |
| Background Check | Prapor | needs_review | Special dialogue/other requirement |
| Bad Habit | Mechanic | needs_review | Special dialogue/other requirement |
| Bad Rep Evidence | Prapor | needs_review | Special dialogue/other requirement |
| Ballet Lover | Ragman | upcoming | Special dialogue/other requirement |
| Battery Change | BTR Driver | upcoming | Exclusive/failed quest branch needs status-aware checking; OR prerequisite branch |
| Battery Change | BTR Driver | upcoming | OR prerequisite branch |
| Belka and Strelka | Prapor | needs_review | Special dialogue/other requirement |
| Best Job in the World | Prapor | upcoming | Special dialogue/other requirement |
| Between Two Fires [PVP ZONE] | Fence | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Big Customer | Prapor | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Big Sale | Ragman | upcoming | Special dialogue/other requirement |
| Blood in the Water | Therapist | needs_review | Special dialogue/other requirement |
| Building Foundations | BTR Driver | needs_review | OR prerequisite branch |
| Bullshit | Skier | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Burning Rubber | Skier | potentially_available | Special dialogue/other requirement |
| Can't Drink Away Skill | Ragman | upcoming | Not present in supplemental snapshot |
| Car Repair | Therapist | upcoming | Special dialogue/other requirement |
| Cargo X | Peacekeeper | upcoming | Special dialogue/other requirement |
| Chemical - Part 1 | Skier | needs_review | Special dialogue/other requirement |
| Chemical - Part 4 | Skier | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Chemistry Closet | Mechanic | upcoming | Special dialogue/other requirement |
| Choose Your Friends Wisely | Skier | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Claustrophobia | Jaeger | needs_review | Special dialogue/other requirement |
| Collector | Fence | upcoming | Trader reputation is not tracked in the PMC profile |
| Compensation for Damage - Barkeep | Fence | needs_review | Trader reputation is not tracked in the PMC profile |
| Compensation for Damage - Collection | Fence | needs_review | Trader reputation is not tracked in the PMC profile |
| Compensation for Damage - Trust | Fence | needs_review | Trader reputation is not tracked in the PMC profile |
| Compensation for Damage - Wager | Fence | needs_review | Trader reputation is not tracked in the PMC profile |
| Compensation for Damage - Wergild | Fence | needs_review | Trader reputation is not tracked in the PMC profile |
| Connections Up North | Skier | needs_review | Special dialogue/other requirement |
| Consolation Prize | Skier | upcoming | No published quest/trader prerequisites in the supplied data; OR prerequisite branch |
| Corporate Perks | Mechanic | needs_review | Special dialogue/other requirement |
| Corporate Secrets | Mechanic | upcoming | Special dialogue/other requirement |
| Counteraction | Peacekeeper | faction_locked | Special dialogue/other requirement |
| Courtesy Visit | Jaeger | upcoming | Special dialogue/other requirement |
| Create a Distraction - Part 2 [PVP ZONE] | Ref | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Crisis | Therapist | upcoming | Special dialogue/other requirement |
| Debtor | Skier | upcoming | Special dialogue/other requirement |
| Decisions, Decisions [PVP ZONE] | Ref | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Delivery From the Past | Prapor | upcoming | Special dialogue/other requirement |
| Disease History | Therapist | upcoming | Special dialogue/other requirement |
| Documents | Prapor | upcoming | Special dialogue/other requirement |
| Dragnet | Jaeger | upcoming | OR prerequisite branch |
| Dressed to Kill | Ragman | needs_review | Special dialogue/other requirement |
| Drug Trafficking | Therapist | upcoming | Special dialogue/other requirement |
| Eagle Eye | Peacekeeper | upcoming | Special dialogue/other requirement |
| Easy-Breezy | Prapor | upcoming | Special dialogue/other requirement |
| Energy Crisis | Mechanic | upcoming | Special dialogue/other requirement |
| Escort | Prapor | upcoming | Special dialogue/other requirement; Exclusive/failed quest branch needs status-aware checking |
| Establish Contact | Fence | needs_review | Trader reputation is not tracked in the PMC profile |
| Fall Ailment | Therapist | needs_review | Special dialogue/other requirement |
| Farming | Mechanic | needs_review | Special dialogue/other requirement |
| Fertilizers | Mechanic | upcoming | Special dialogue/other requirement |
| First Aid | Jaeger | needs_review | Special dialogue/other requirement |
| First in Line | Therapist | potentially_available | Special dialogue/other requirement |
| Forester's Duty | Jaeger | needs_review | Special dialogue/other requirement |
| Friend Among Strangers | Fence | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Friend From the West | Skier | upcoming | Special dialogue/other requirement |
| From Hand to Hand | Skier | upcoming | Special dialogue/other requirement |
| Fuel Crisis | Ragman | needs_review | Special dialogue/other requirement |
| General Wares | Therapist | upcoming | Special dialogue/other requirement |
| Gifts from Tarkov | Peacekeeper | upcoming | Special dialogue/other requirement |
| Goals and Means | Mechanic | needs_review | Special dialogue/other requirement |
| Golden Swag | Skier | needs_review | Special dialogue/other requirement |
| Gratitude | Ragman | needs_review | Special dialogue/other requirement |
| Green Corridor | Prapor | potentially_available | No published quest/trader prerequisites in the supplied data |
| Gunsmith - AK-105 | Mechanic | upcoming | Special dialogue/other requirement |
| Gunsmith - AKS-74N | Mechanic | upcoming | Special dialogue/other requirement |
| Gunsmith - AKS-74U | Mechanic | needs_review | Special dialogue/other requirement |
| Gunsmith - AS VAL | Mechanic | upcoming | Special dialogue/other requirement |
| Gunsmith - HK MP5 | Mechanic | needs_review | Special dialogue/other requirement |
| Gunsmith - Model 870 | Mechanic | upcoming | Special dialogue/other requirement |
| Gunsmith - MP-133 | Mechanic | needs_review | Special dialogue/other requirement |
| Gunsmith - MPX | Mechanic | faction_locked | Special dialogue/other requirement |
| Gunsmith - OP-SKS | Mechanic | upcoming | Special dialogue/other requirement |
| Gunsmith - P226R | Mechanic | faction_locked | Special dialogue/other requirement |
| Gunsmith - Vector 9x19 | Mechanic | faction_locked | Special dialogue/other requirement |
| Health Care Privacy - Part 1 | Therapist | potentially_available | No published quest/trader prerequisites in the supplied data |
| Hiking | Peacekeeper | needs_review | Special dialogue/other requirement |
| Hindsight 20/20 | Skier | upcoming | Exclusive/failed quest branch needs status-aware checking |
| Hot Delivery | Ragman | upcoming | Special dialogue/other requirement |
| Hot Wheels | BTR Driver | upcoming | Exclusive/failed quest branch needs status-aware checking |
| House Arrest | Skier | faction_locked | Special dialogue/other requirement |
| Humanitarian Supplies | Peacekeeper | upcoming | Special dialogue/other requirement |
| Hunting Trip | Jaeger | upcoming | Special dialogue/other requirement |
| I Need More Power | Peacekeeper | upcoming | Special dialogue/other requirement |
| Ill-Wisher | Mechanic | upcoming | Special dialogue/other requirement |
| Import | Mechanic | upcoming | Special dialogue/other requirement |
| Informed Means Armed | Skier | needs_review | Special dialogue/other requirement |
| Insomnia | Peacekeeper | needs_review | Special dialogue/other requirement |
| Intimidator | Prapor | needs_review | Special dialogue/other requirement |
| Introduction | Mechanic | needs_review | Special dialogue/other requirement |

Full audit records, including source fields and IDs, are in the JSON file.
A quest without published prerequisites is **not** proof it is available in-game.
