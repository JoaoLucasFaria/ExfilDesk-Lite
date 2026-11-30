"""Offline Kord Breach quest coverage. See docs/KORD_BREACH_S2C2.md."""

from dataclasses import dataclass

from app.models.story_catalog import KORD_BREACH


@dataclass(frozen=True)
class SeasonalQuest:
    key: str
    title: str
    trader: str
    objectives: tuple[tuple[str, str], ...] = ()
    after: tuple[str, ...] = ()
    level: int = 0
    side: bool = False
    route: str = ""
    note: str = ""
    offer: str = ""
    after_any: tuple[str, ...] = ()
    after_accepting: str = ""
    uncertain_start: bool = False

    def progress_key(self, step):
        return f"kord-{self.key}/{step}"

    @property
    def completion_key(self):
        return self.progress_key("confirmed")

    @property
    def acceptance_key(self):
        return self.progress_key("accepted")

    def pending_requirements(self, catalog, done, level, *, alternatives=None):
        missing = [catalog[key].title for key in self.after
                   if catalog[key].completion_key not in done]
        alternatives = self.after_any if alternatives is None else alternatives
        if alternatives and not any(catalog[key].completion_key in done for key in alternatives):
            missing.append(" or ".join(catalog[key].title for key in alternatives))
        if self.after_accepting:
            predecessor = catalog[self.after_accepting]
            if not {predecessor.acceptance_key, predecessor.completion_key}.intersection(done):
                missing.append(f"Accept {predecessor.title}")
        if level < self.level:
            missing.append(f"PMC level {self.level}")
        return missing


@dataclass(frozen=True)
class SeasonalQuestline:
    title: str
    revision: str
    source: str
    quests: dict[str, SeasonalQuest]
    route_key: str
    route_prompt: str
    route_options: tuple[tuple[str, str], ...]

    def pending_requirements(self, quest, done, choices, level):
        choice = choices.get(self.route_key)
        matching = tuple(key for key in quest.after_any if choice and self.quests[key].route == choice)
        return quest.pending_requirements(self.quests, done, level, alternatives=matching or quest.after_any)

    def next_quest(self, done, choices, level):
        eligible = (
            quest for quest in self.quests.values()
            if quest.objectives and quest.completion_key not in done
            and quest.progress_key("failed") not in done
            and (not quest.route or choices.get(self.route_key) == quest.route)
            and not self.pending_requirements(quest, done, choices, level)
        )
        return min(eligible, key=lambda quest: quest.side, default=None)


_CAMERA_SPOTS = (
    ("shore-truck", "Shoreline, hydroelectric station truck"),
    ("shore-excavator", "Shoreline, excavator near the smugglers' base"),
    ("ground-truck", "Ground Zero, Mira Avenue cargo truck"),
    ("ground-bus", "Ground Zero, underground bus"),
)

_RAGMAN_ITEMS = (
    ("siege", "Black Division Siege-R"), ("lv119-v1", "Black Division LV-119 V1"),
    ("lv119-v2", "Black Division LV-119 V2"), ("fcpc", "Black Division FCPC V5"),
    ("tt45", "Tasmanian Tiger 45+"), ("2day", "Mystery Ranch 2 Day Assault"),
    ("nice", "Mystery Ranch NICE Frame Load Sling"), ("m53a1", "Avon M53A1"),
    ("sotr", "Ops-Core SOTR"), ("specter", "Gatorz Specter"),
)

_QUESTS = (
    SeasonalQuest("guests-1", "Uninvited Guests - Part 1", "Prapor",
                  (("case", "Find the military equipment case on Shoreline."),),
                  note="Prapor reputation and the exact Part 1 hand-in boundary differ by source.", uncertain_start=True),
    SeasonalQuest("guests-2", "Uninvited Guests - Part 2", "BTR Driver",
                  (("hand-in", "Give the military equipment case to the BTR Driver."),), ("guests-1",)),
    SeasonalQuest("calls", "Unanswered Calls", "Therapist",
                  (("letter", "Leave the letter on TerraGroup's second floor in Ground Zero."),
                   ("extract", "Use Emercom Checkpoint or Nakatani Basement Stairs in that raid.")),
                  ("guests-1",), side=True),
    SeasonalQuest("cast", "Cast the Net", "Prapor",
                  tuple((key, f"Place one Wi-Fi camera at {spot}.") for key, spot in _CAMERA_SPOTS),
                  ("guests-2",)),
    SeasonalQuest("enemy", "Know Your Enemy", "Prapor",
                  (("carriers", "Submit 3 Black Division plate carriers."),), ("cast",)),
    SeasonalQuest("reverse", "Reverse Gear", "Prapor",
                  tuple(step for key, spot in _CAMERA_SPOTS for step in (
                      (key, f"Recover the camera at {spot}."), (f"{key}-turn-in", f"Submit the camera from {spot}."),
                  )), ("enemy",), note="The delay before this quest opens is unverified.", uncertain_start=True,
                  offer="Gatorz Specter glasses · Peacekeeper LL1"),
    SeasonalQuest("wave", "Riding the Wave", "Ragman",
                  tuple((key, f"Submit 1 found-in-raid {item}.") for key, item in _RAGMAN_ITEMS),
                  ("reverse",), side=True),
    SeasonalQuest("keys", "Key to Understanding", "Fence",
                  (("find", "Recover Black Division encryption keys."),
                   ("submit", "Give the encryption keys to Fence.")), ("reverse",), level=20),
    SeasonalQuest("bag", "What's in the Bag?", "Fence",
                  (("find", "Recover a briefcase containing documents."),
                   ("submit", "Give the briefcase to Fence.")), ("keys",), level=20),
    SeasonalQuest("knowledge", "Forbidden Knowledge", "Fence",
                  (("find", "Recover 2 KORD 14-4 SSDs."), ("submit", "Give 2 KORD 14-4 SSDs to Fence.")),
                  ("bag",), offer="Avon M53A1 gas mask · Peacekeeper LL2"),
    SeasonalQuest("sheep", "Sheep in Wolf's Clothing", "Fence",
                  (("operatives", "Defeat 8 Black Division operatives while wearing a Black Division carrier (any eligible map)."),),
                  ("knowledge",), offer="Mystery Ranch 2 Day Assault · Ragman LL3 · PMC level 25"),
    SeasonalQuest("stretch", "Final Stretch", "Fence",
                  (("laptop", "Recover the laptop from Fence's cache on Streets of Tarkov."),
                   ("submit", "Deliver the laptop to Fence.")), ("sheep",), route="fence"),
    SeasonalQuest("decisions", "Consequences of Our Decisions", "Mechanic",
                  (("decrypt", "Decrypt the laptop data."), ("read", "Read the recovered data."),
                   ("submit", "Deliver the laptop to Mechanic.")), ("sheep",), route="mechanic",
                  note="Accept Final Stretch in game before choosing Mechanic's hand-in.",
                  after_accepting="stretch"),
    SeasonalQuest("assault", "Desperate Assault", "Mechanic",
                  (("operatives", "Defeat 8 Black Division operatives in The Lab."),),
                  after_any=("stretch", "decisions")),
    SeasonalQuest("blast", "Stay Clear of Blast Zone", "Jaeger",
                  tuple((side, f"Place 1 TP-200 charge at the {side} Health Resort fence breach on Shoreline.")
                        for side in ("west", "north", "east")), side=True, after_accepting="assault",
                  note="TarkovHead lists Consequences; the reviewed route uses acceptance of Desperate Assault.",
                  uncertain_start=True),
    SeasonalQuest("chain", "Break the Chain", "Mechanic",
                  (("chimney", "Disable the Customs factory chimney transmitter."),
                   ("power", "Disable the Customs power-line transmitter."),
                   ("mountain", "Disable the Woods mountain transmitter."),
                   ("tower", "Disable the Woods cell tower transmitter.")), ("assault",)),
    SeasonalQuest("puzzle", "Digital Puzzle", "Mechanic",
                  (("data", "Submit the data from the rugged Black Division laptop."),), ("chain",),
                  offer="Black Division LV-119 V1 · Peacekeeper LL4 · PMC level 30"),
    SeasonalQuest("price", "Price for Information", "Lightkeeper",
                  (("shore", "Transit from Shoreline to Lighthouse."),
                   ("reserve", "Transit from Lighthouse to Reserve."),
                   ("woods", "Transit from Reserve to Woods."),
                   ("targets", "Defeat 10 targets other than Black Division during the route.")), ("puzzle",),
                  note="Complete the transits and eliminations in the same raid sequence. Trader access must be verified in game.",
                  uncertain_start=True),
    SeasonalQuest("humanity", "In the Name of Humanity...", "Lightkeeper",
                  (("interchange", "Defeat 3 targets on Interchange between 20:00 and 08:00."),
                   ("panel", "Locate the Burger Spot restroom keycard panel."),
                   ("saferoom", "Find the TerraGroup saferoom."),
                   ("container", "Access Container 14."), ("case", "Retrieve the carbon fiber case."),
                   ("transit", "Transit from Interchange to Streets of Tarkov."),
                   ("streets", "Defeat 3 targets on Streets between 20:00 and 08:00."),
                   ("stash", "Leave the case on the Pinewood restaurant balcony."),
                   ("flare", "Use a yellow signal flare at the tram in the sewer.")), ("price",),
                  note="Complete all tracked steps in the same raid sequence."),
    SeasonalQuest("chosen", "...for the Good of the Chosen", "Lightkeeper",
                  (("report", "Return to Lightkeeper to report."),), ("humanity",),
                  note="This follow-up is missing from the TarkovHead season index.", uncertain_start=True),
    SeasonalQuest("prospects", "Historical Prospects", "Lightkeeper",
                  tuple(step for key, location, stash in (
                      ("customs", "Customs", "Dorms marked room (314 key)"),
                      ("woods", "Woods", "abandoned village marked circle"),
                      ("streets", "Streets of Tarkov", "Nikitskaya 8 marked apartment upstairs"),
                  ) for step in (
                      (f"{key}-pmcs", f"Defeat 3 PMCs on {location} between 22:00 and 08:00."),
                      (f"{key}-tags", f"Stash 3 PMC dogtags at {stash} on {location}."),
                  )), ("chosen",),
                  note="TarkovHead lists In the Name of Humanity as the direct gate. Current route evidence includes the Lightkeeper follow-up.",
                  uncertain_start=True,
                  offer="Black Division Siege-R · Peacekeeper LL4 · PMC level 30"),
)

_QUESTLINES = {
    KORD_BREACH: SeasonalQuestline(
        "Kord Breach", "Season 1 · November update review · 2026-11-29",
        "https://tarkov101.com/kordbreach",
        {quest.key: quest for quest in _QUESTS}, "kord/laptop-route", "Laptop delivery choice",
        (("fence", "Deliver to Fence"), ("mechanic", "Deliver to Mechanic")),
    ),
}


def seasonal_questline(mode):
    return _QUESTLINES.get(mode)

def seasonal_quest_id(mode, key):
    return f"seasonal-{mode}--{key}"


def local_seasonal_quest(mode, quest_id):
    catalog = seasonal_questline(mode)
    prefix = seasonal_quest_id(mode, "")
    if catalog and quest_id.startswith(prefix):
        return catalog.quests.get(quest_id.removeprefix(prefix))
    return None


def with_seasonal_questline(mode, tasks):
    """Project the local catalog into the existing quest presentation format."""
    catalog = seasonal_questline(mode)
    if not catalog:
        return tasks

    def requirement(key, *statuses):
        return {"task": seasonal_quest_id(mode, key), "status": list(statuses)}

    rows = []
    for quest in catalog.quests.values():
        dependencies = [requirement(key, "complete") for key in (*quest.after, *quest.after_any)]
        if quest.after_accepting:
            dependencies.append(requirement(quest.after_accepting, "active", "complete"))
        description = f"Seasonal Questline - {catalog.title}."
        if quest.route:
            route = dict(catalog.route_options)[quest.route]
            description += f" {catalog.route_prompt}: {route}."
        if quest.note:
            description += f" {quest.note}"
        rows.append({
            "id": seasonal_quest_id(mode, quest.key),
            "name": quest.title,
            "trader": quest.trader,
            "description": description,
            "seasonalQuestline": True,
            "seasonalRoute": quest.route,
            "minPlayerLevel": quest.level,
            "taskRequirements": dependencies,
            "seasonalAlternatives": [seasonal_quest_id(mode, key) for key in quest.after_any],
            "objectives": [
                {"id": step, "description": text, "count": 1}
                for step, text in quest.objectives
            ],
        })
    # The local namespace owns these records, including when inputs were already projected.
    ids = {row["id"] for row in rows}
    return [task for task in tasks if isinstance(task, dict) and task.get("id") not in ids] + rows
