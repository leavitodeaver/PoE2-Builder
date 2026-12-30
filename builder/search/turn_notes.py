"""(U330, part F) The result names each part of the build that got only the quick turn, or no turn (POE2_SEARCH_TURN_NOTES=1,
OFF).

A search that runs out of time delivers what it has. Which parts it had looked at closely, and which not, was in no row:
the "Not finished" rows spoke of single jewels, slots and picks. Here every step of the search that begins is counted for
its part (fine_turns.PARTS; the quick turn's own steps apart), the counts go on with the line, and the finished build gets
one row for each part that had no improving turn, or not for each of its steps (Ice Shot, 10 minutes, 30 Dec 2026: "other
skills" had four turns, none of them came to the mirages, and no row said so). With the switch on these rows stand in for coarse_fill.unreached_notes'
row for each single pick.
"""

from __future__ import annotations

import os
from typing import Any

from builder.search import fine_turns, unfinished

SWITCH = "POE2_SEARCH_TURN_NOTES"
STEP = "improving turns"
WORDS = {"gear": "gear", "supports": "support gems", "tree": "passive tree", "jewels": "jewels", "ascendancy": "ascendancy",
         "play": "how you play (what you press and keep up)", "other skills": "other skills (auras, curses, meta gems)"}
QUICK = {"quick passives": "tree", "quick gear": "gear", "quick supports": "supports", "quick paid supports": "supports",
         "quick ascendancy": "ascendancy", "quick jewels": "jewels", "quick flasks": "gear", "quick spirit": "other skills",
         "quick feed": "other skills"}
# The steps in the player's words, for those that never had a turn
STAGES = {"mana first": "whether Life or Mana takes the hits first", "gear": "gear", "starved makers": "skills that feed your main skill",
          "paid supports": "support gems that cost more than you can pay", "supports": "support gems",
          "socket fill": "sockets still empty", "weapon sets": "which weapon set each skill uses",
          "tree rebuild": "the passive tree grown anew", "tree": "new passives", "attributes": "attribute passives",
          "prune and regrow": "swapping weak passives", "jewels": "jewels", "ascendancy": "ascendancy",
          "conditions": "what you keep up in the fight", "press rates": "how often you press each skill",
          "condition sources": "new sources of Shock, Chill and the like", "low life bundle": "playing on Low Life",
          "side presses": "side skills to press", "persistent": "auras and other lasting skills", "curses": "curses",
          "granted metas": "skills your items and passives grant", "meta gems": "meta gems", "meta spells": "the spells in meta gems",
          "meta main spell": "your main skill in a meta gem", "totems": "totems", "weaver": "Weaver's Trap", "marks": "marks",
          "mirages": "mirages", "roar": "Ferocious Roar", "eclipse": "Eclipse"}
FINE = {phase: part for part, phases in fine_turns.PARTS.items() for phase in phases}


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


def had(search: Any, phase: str) -> None:
    """(Search.step) A step begins."""
    if not on() or getattr(search, "turns_closed", False):
        return
    kind, part = ("quick", QUICK[phase]) if phase in QUICK else ("fine", FINE.get(phase))
    if part is not None:
        counts = search.__dict__.setdefault("part_turns", {}).setdefault(part, {"quick": 0, "fine": 0})
        counts[kind] += 1


def found(search: Any, steps: Any) -> None:
    """(quick_turn.run) The quick turn's steps that put something in, by their names without "quick"."""
    counts = getattr(search, "part_turns", {})
    for part in {QUICK.get(f"quick {name}") for name in steps} & set(counts):
        counts[part]["found"] = 1


def close(search: Any) -> None:
    """(finalize_task) From here on no step counts: the finish has its own, much shorter."""
    search.turns_closed = True


def saved(search: Any) -> dict:
    return {part: dict(counts) for part, counts in getattr(search, "part_turns", {}).items()}


def loaded(search: Any, state: dict | None) -> None:
    if state:
        search.part_turns = {part: dict(counts) for part, counts in state.items()}


def notes(search: Any) -> list[dict]:
    """The rows; a part that had an improving turn since loses its row."""
    counts, out = getattr(search, "part_turns", {}), []
    for part, words in WORDS.items():
        turns = counts.get(part) or {"quick": 0, "fine": 0}
        if turns["fine"]:
            if never := fine_turns.undone(search, part):
                out.append(unfinished.note(search.build, STEP, words, detail=(
                    "the time ran out before the search came to: " + ", ".join(STAGES.get(p, p) for p in never))))
            else:
                unfinished.done(search.build, STEP, words)
            continue
        out.append(unfinished.note(search.build, STEP, words, detail=(
            "it has the quick turn's picks: the time ran out before the search could improve them" if turns.get("found") else
            "its quick turn found nothing in its time, and the search didn't come to it again; what it has, the finish put in"
            if turns["quick"] else
            "the time ran out before the search came to it; the finish filled what was empty")))
    return out
