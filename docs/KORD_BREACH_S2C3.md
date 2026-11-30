# Seasonal S2C.3

Seasonal Tasks previously sent an empty legacy supplement to the availability evaluator.
In the level-10 USEC replay, all 448 quests that passed the faction check inherited a
missing-supplement warning. The legacy issuer-access check also treated unset trader LL
as missing access evidence. A quest with no known blockers therefore still landed in Verify. Seasonal availability uses its own API and matching season
rules. The base-campaign Tour rules, curated PvP/PvE LL exceptions and opening dialogue
exceptions are excluded from the Seasonal prediction.

## API availability

The evaluator checks published faction, PMC level, prerequisites and their accepted statuses,
explicit trader requirements, quest-based failure conditions and other gates. Published start
and finish trader unlocks are usable with the corresponding recorded quest status. A configured
LL0 blocks access. For Prapor, Therapist, Fence, Skier, Peacekeeper, Mechanic and Ragman, an unset
LL alone allows a Likely forecast when the API lists no relevant access condition. Jaeger, Ref
and special issuers with unverified access remain uncertain. Explicit LL gates still use a
recorded LL or a published and earned unlock. Unresolved counters, dialogue, reputation,
Lightkeeper and timing requirements remain visible as uncertainty.

Available contains Active tasks, Likely predictions and tasks manually moved there. Upcoming
contains known blocks, uncertainty and manually hidden forecasts. The manual override changes
the lane and preserves the original prediction. Completed and Failed are recorded player states.
A known blocker and a separate unknown can both appear in the detail.

## Real snapshot review

On 2026-11-29, the [season endpoint](https://json.tarkov.dev/pvp-season/season) returned
`69e232a764dfe95549003f0f`. The [tasks endpoint](https://json.tarkov.dev/pvp-season/tasks)
and the translated cache contained the same 465 distinct quest IDs. The previous evaluator
returned 0 Likely, 252 Blocked, 196 Verify and 17 Other faction on the cached snapshot.
Both inputs returned the following classifications with the updated evaluator for a sandbox
USEC PMC at level 10 with no recorded quests, trader LL or overrides.

| Prediction | Count |
| --- | ---: |
| Likely in Available | 16 |
| Blocked in Upcoming | 236 |
| Verify in Upcoming | 196 |
| Other faction in Upcoming | 17 |

145 quests returned a prediction without an unresolved warning for this PMC, including 16
Likely. The 17 faction mismatches short-circuit at the faction gate. Live data includes 186
prerequisite rows, 112 LL rows, four reputation rows, 168 global-variable rows and 12 dialogue
rows. Several rows may apply to a single quest. The per-quest audit is available in
`test-output/s2c3-evidence/s2c3-availability-live.csv` and uses the cache's translated names.

## Kord Breach

Quests and Tasks project 21 local quests and 68 objectives from the existing story catalog.
The 465 API records have their own count and cache. Local IDs contain the entire Seasonal
profile identifier and the stable quest key. Story Quests, Quests, Tasks, Home and Companion
use the existing story keys for completion, acceptance, objectives and the laptop decision.
Pins remain in SQLite. The route stays selectable in Story Quests and appears in the relevant
details. Reversing completion preserves recorded objectives and prior acceptance. The local
quests remain searchable offline. Quests and Companion display the missing image guide state.

Part 1 shows Verify until the user records its in-game status or overrides availability, since
sources disagree on the reputation and exact hand-in requirements. Confirming Part 1 makes
Part 2 eligible while keeping its own progress. The recorded Fence or Mechanic choice determines
which branch completion opens the shared downstream quest.
