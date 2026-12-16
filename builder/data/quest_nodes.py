"""(QUEST1; THE USER 14 Dec: "your acolyte tree is wrong ... I don't have archon of chayula as an option"; card: "Offer
them, labelled") Ascendancy passives the live game hides until a quest flag is set.

GGG's 1.0 PREVIEW tree export (data/ggg-tree/1.0.0-preview-73854d1, builder/data/tree10.py, builder/pob/ggg_tree.py)
shows these as plain nodes; the live game's PassiveSkills table gives each a QuestFlag, and the passive tree hides the
node until the character has that flag. The search may still take one when it pays (THE USER's ruling); every result
that holds one says plainly which quest it needs first (label()).

Source (checked 16 Dec 2026, build 27404403): every PassiveSkills row with a non-null QuestFlag (40 rows). Six are
character-tree / ascendancy nodes (below); the other 34 are the campaign's quest-reward passives
(QuestFlagRewardPassive*: Tattoos, Venom Draughts, Spirit Skulls, ...), granted by using quest items, not allocated with
points, and outside GGG's export. The other lock-like columns hold no character-tree quest lock: Requirement (486 rows,
all Atlas / endgame-tree ids), UnlockedBy (225 rows: 1.0's node-unlocks-node mechanic, no quest). The flag names come
from QuestFlags (data/snapshot-27404403); the quest behind each, from the game's NPCTalk table where it sets the flag
and from poe2db as the second source (see each entry). tests/test_quest_nodes.py re-checks this table against the live
export whenever one is present, so a hotfix that adds or moves a quest lock fails it.

Blood Mage's two (13254 Minion Damage, 53403 "[DNT] Risen Flesh", flag BloodMinionsUnlocked) are NOT in GGG's export,
so neither our page tree nor PoB's 1_0 tree has them: the notable has no stats and a do-not-translate name, nothing in
our exported game data sets its flag, and poe2db (DNT_Risen_Flesh, 16 Dec) gives no unlock. They stay out as they are
(memory league-obtainable-only); listed here so a tree that ever carries them labels them too. Whether the flag can be
set in the live game: UNVERIFIED (RESEARCH item in workers/QUEST1.report.md).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QuestLock:
    node_id: int  # PassiveSkillGraphId (= the tree's node id, GGG's and PoB's)
    name: str  # the node's name in the live game
    ascendancy: str  # the ascendancy's display name (PoB's ascendancyName)
    flag: str  # QuestFlags.Id the node waits on
    quest: str  # what the player does, in the words the result shows
    evidence: str
    confidence: str  # of `quest` (the lock itself is HIGH: the game's own PassiveSkills row)
    in_tree: bool = True  # in GGG's 1.0 export (our tree); False: out of the tree, listed for completeness


_CHAYULA_QUEST = ("The Dreamer's \"Archon of Chayula\" talk (the endgame Breach questline, Keepers of the Flame: "
                  "defeat It That Was Tul and It That Was Esh, then talk to The Dreamer)")
_CHAYULA_EVIDENCE = ("game: NPCTalk row 2209 (NPC 953 The Dreamer, Metadata/NPC/League/Breach/Chayula; offered to the "
                     "Acolyte of Chayula only) dialogue option 'Archon of Chayula', script SetQuestFlag(ChayulaAlternateSkin) "
                     "then opens the passive tree; Quest table: EndgameLeagueBreach 'Keepers of the Flame'; poe2db "
                     "Archon_of_Chayula (16 Dec): unlocked by defeating It That Was Tul and It That Was Esh, then talking "
                     "to The Dreamer")
_RITUALIST_QUEST = ("the Queen's Ritual (Atlas passive Mysterious Rites: defeat the Queen at a Queen's Ritual Altar and use "
                    "Ritual Sacrifice on her corpse)")
_RITUALIST_EVIDENCE = ("game: no exported table or file sets AscendancyHuntress3HiddenNotableUnlocked (grep of every "
                       "snapshot-27404403 table and file); the live Atlas notable Mysterious Rites (AtlasRitualNotable18, "
                       "stat map_ritual_enable_queen_ritual_type) enables the Queen's ritual; poe2db Devotion_to_the_King "
                       "(16 Dec, community-wiki section): 'Get Mysterious Rites on Atlas passive tree ... Kill the queen and "
                       "use Ritual Sacrifice on corpse'")
_BLOOD_QUEST = "an unlock the game data doesn't name (UNVERIFIED: nothing in our exported data sets BloodMinionsUnlocked)"
_BLOOD_EVIDENCE = "game: PassiveSkills QuestFlag 6358 BloodMinionsUnlocked; nothing exported sets it; poe2db DNT_Risen_Flesh: no unlock"

QUEST_LOCKED: dict[int, QuestLock] = {lock.node_id: lock for lock in (
    QuestLock(60251, "Chaos Damage", "Acolyte of Chayula", "ChayulaAlternateSkin", _CHAYULA_QUEST, _CHAYULA_EVIDENCE,
              "MEDIUM (the talk: HIGH, game data; the Tul / Esh step: poe2db)"),
    QuestLock(34567, "Archon of Chayula", "Acolyte of Chayula", "ChayulaAlternateSkin", _CHAYULA_QUEST, _CHAYULA_EVIDENCE,
              "MEDIUM (the talk: HIGH, game data; the Tul / Esh step: poe2db)"),
    QuestLock(30100, "Movement Speed", "Ritualist", "AscendancyHuntress3HiddenNotableUnlocked", _RITUALIST_QUEST,
              _RITUALIST_EVIDENCE, "LOW-MEDIUM (poe2db's community wiki; the Atlas notable is in the game data)"),
    QuestLock(38813, "Devotion to the King", "Ritualist", "AscendancyHuntress3HiddenNotableUnlocked", _RITUALIST_QUEST,
              _RITUALIST_EVIDENCE, "LOW-MEDIUM (poe2db's community wiki; the Atlas notable is in the game data)"),
    QuestLock(13254, "Minion Damage", "Blood Mage", "BloodMinionsUnlocked", _BLOOD_QUEST, _BLOOD_EVIDENCE, "LOW",
              in_tree=False),
    QuestLock(53403, "[DNT] Risen Flesh", "Blood Mage", "BloodMinionsUnlocked", _BLOOD_QUEST, _BLOOD_EVIDENCE, "LOW",
              in_tree=False),
)}

_BY_NAME: dict[tuple[str, str], QuestLock] = {(lock.ascendancy, lock.name): lock for lock in QUEST_LOCKED.values()}


def lock_for(node_id: int | None = None, name: str | None = None, ascendancy: str | None = None) -> QuestLock | None:
    """The quest lock of a node, by its id (a live build) or by (ascendancy, name) (a saved result lists names only;
    a small node's name alone, "Chaos Damage", isn't enough). None: not quest-locked."""
    if node_id is not None:
        try:
            found = QUEST_LOCKED.get(int(node_id))
        except (TypeError, ValueError):
            found = None
        if found is not None:
            return found
    if name and ascendancy:
        return _BY_NAME.get((ascendancy, name))
    return None


def label(lock: QuestLock) -> str:
    """The plain line a result / play guide shows (THE USER's "Offer them, labelled")."""
    return f"{lock.name}: needs the quest {lock.quest} first"


def labels_for(passives: list[dict]) -> list[str]:
    """One label per quest-locked passive in `passives` (the build's facts passives, {id, name, ascendancy}, or a
    result's ascendancy_nodes, {name, ascendancy?}); the tree's order, each node once."""
    out: list[str] = []
    for p in passives or []:
        lock = lock_for(p.get("id"), p.get("name"), p.get("ascendancy"))
        if lock is not None and (text := label(lock)) not in out:
            out.append(text)
    return out


def note(passives: list[dict]) -> str | None:
    """The result's note for its quest-locked passives (None: it holds none)."""
    found = labels_for(passives)
    if not found:
        return None
    return ("Quest-locked passives (the game hides them until the quest is done; the build counts them): "
            + "; ".join(found) + ".")


def guide_rows(passives: list[dict], headline: float) -> list[dict]:
    """The play guide's rows (builder/search/play_guide's row shape, kind "build"): one per quest-locked passive the
    build holds, saying which quest the player does first. Not a trial: the headline counts the node, so with / without
    are both the headline (no re-score: a label, THE USER's "Offer them, labelled")."""
    rows = []
    seen = set()
    for p in passives or []:
        lock = lock_for(p.get("id"), p.get("name"), p.get("ascendancy"))
        if lock is None or lock.node_id in seen:
            continue
        seen.add(lock.node_id)
        rows.append({"var": f"quest:{lock.node_id}", "label": label(lock), "kind": "build", "counted": True,
                     "play": (f"The game hides {lock.name} ({lock.ascendancy}) until {lock.quest} is done; the DPS above "
                              "counts it, so do the quest before you spend the point there."),
                     "dps_with": headline, "dps_without": headline, "change": 0.0,
                     "confidence": f"the lock: HIGH (the game's PassiveSkills QuestFlag {lock.flag}); the quest: "
                                   f"{lock.confidence}"})
    return rows
