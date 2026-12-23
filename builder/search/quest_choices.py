"""(SEARCHB48) The campaign rewards that are a choice, and which of them the search may choose.

THE MANAGER, 22 Dec 2026 20:14, after a finish on THE USER's own build changed two rewards their character already had
(Tattoo of Tawhoa: Lightning Resistance -> Dexterity; Karui Lesson: Armour, Evasion and Energy Shield -> the other one):
until two sources say a character can change a reward it took, a pasted code's own choices are KEPT, a fresh build is told
which to pick, a swap that would help is advice with its worth, and any change is named in the result.

What the sources say (22 Dec 2026, game build 27491293):
- CLAN RELICS and the GODDESS OF JUSTICE: free to swap, two sources. The game's PassiveSkills give both options of each the
  same QuestFlag (MedallionsUsedMaster; GoddessOfJusticePoweredReceivedBefore), so a character that has one option open has
  both; Maxroll's campaign page ("Updated for 1.0", 12 Dec 2026): "These stats can be swapped at any point by returning to
  the altar" and "Come back here at any moment to swap between them".
- VENOM DRAUGHT, the three TATTOOS and the KARUI LESSON: not settled, so held. In the same table each option waits for a
  flag of its own, the one that using that option's item sets (SnakeLadyPotionUsed1 / 2 / 3, TattooNUsed / TattooN_2Used,
  Act4KaomTotemUsed / Act4RakiataTotemUsed), which reads as "the option you didn't take stays closed". PoE Vault (no date)
  says both "(cannot be changed)" of the Venom Draught and "Rewards that are multi choice can be clicked here and
  reassigned" of all; the 0.3.0 to 1.0.0c patch notes say nothing (searched: quest, campaign, draught, tattoo, reallocat).
  Path of Building lets anyone click them, which proves nothing.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any
from xml.etree import ElementTree

from builder.pob import codes, quest_rewards

SWAPPABLE = {"Medallion": "at the altar in the Valley of the Titans", "Goddess of Justice": "in the Abandoned Prison"}
MIN_CHANGE = 0.0005  # (advice under 0.05% of the DPS isn't worth a row)


def info(quest: dict) -> str:
    """PoB's name for the reward ("Medallion"), which its label ends with."""
    return quest.get("info") or (re.search(r"\(([^()]*)\)\s*$", quest.get("label") or "") or ["", ""])[1]


def name(quest: dict) -> str:
    from builder.search.conditions import QUEST_NAMES_10

    return QUEST_NAMES_10.get(info(quest)) or quest.get("label") or info(quest)


def flat(text: Any) -> str:
    return " ".join(str(text or "").split())


def said(option: str) -> str:
    """An option's lines as one phrase: PoB writes them on lines of their own."""
    return "; ".join(line for line in (flat(x) for x in str(option).splitlines()) if line)


def swappable(quest: dict) -> bool:
    return info(quest) in SWAPPABLE


@lru_cache(maxsize=4)
def of_code(code: str) -> dict | None:
    """What a PoB code says its character took: {"class", "boxes": {Config box: text}, "nodes": {reward: a phrase of its
    option}}. PoB up to v0.26 saves the choices as Configuration boxes, v0.27.0 and later as nodes of the passive tree
    (quest_rewards' note). None when the code can't be read."""
    from builder.search.outside_part import _active

    try:
        root = ElementTree.fromstring(codes.decode(code))
    except Exception:  # noqa: BLE001 (with_seed says a code that can't be read)
        return None
    config = _active(root.find("Config"), "ConfigSet", "activeConfigSet")
    spec = _active(root.find("Tree"), "Spec", "activeSpec", by_id=False)
    boxes = {i.get("name"): flat(i.get("string")) for i in (config if config is not None else ())
             if (i.get("name") or "").startswith("quest") and flat(i.get("string")) not in ("", "None", "Nothing")}
    nodes = {}
    if spec is not None:
        allocated = set((spec.get("nodes") or "").split(","))
        taken = {o.get("nodeId"): o.get("effectId") for o in spec.iter("VariantOverride")}
        for reward, (node, effects) in quest_rewards.CHOICES.items():
            phrase = next((p for p, effect in effects if str(effect) == taken.get(str(node))), None)
            if phrase and str(node) in allocated:
                nodes[reward] = phrase
    build = root.find("Build")
    return {"class": build.get("className") if build is not None else None, "boxes": boxes, "nodes": nodes}


def held(build: Any, quests: list[dict]) -> dict[str, str] | None:
    """{Config box: option} for each reward the pasted code's character has taken; None when the build isn't that
    character: no code, or one of another class (an assumption: a request for another class means a new character).
    The tree's nodes come before the boxes: PoB v0.27 dropped the boxes, so where both stand the nodes are newer."""
    code = getattr(getattr(getattr(build, "ctx", None), "request", None), "seed_code", None)
    own = of_code(code) if code else None
    if own is None:
        return None
    now = build.call("facts", fields=[]).get("className")
    if own["class"] and now and own["class"] != now:
        return None
    out = {}
    for quest in quests:
        reward, options = info(quest), quest.get("options") or []
        phrase = own["nodes"].get(reward)
        box = own["boxes"].get(quest["var"]) or next((t for v, t in own["boxes"].items() if reward and v.endswith(reward)), None)
        option = (next((o for o in options if phrase and phrase in o), None)
                  or next((o for o in options if box and flat(o) == box), None))
        if option:
            out[quest["var"]] = option
    return out


def _counted(build: Any) -> tuple[list[dict], dict]:
    """The choice rewards this build counts (reached by its level, still in the game) and the Configuration as it stands."""
    from builder import rules10
    from builder.search.conditions import quest_gone_at_10

    quests = [q for q in build.call("questOptions")["quests"]
              if q.get("reached", True) and not (rules10.on() and quest_gone_at_10(q))]
    return quests, build.call("getConfig")["input"]


def notes(build: Any) -> list[str]:
    """What the result says of these rewards: each one it counts other than the pasted code has it, by name; each one the
    code leaves open; for a new character, that they are to be picked with care."""
    quests, config = _counted(build)
    own = held(build, quests)
    now = {q["var"]: config.get(q["var"]) for q in quests}
    taken = [q for q in quests if (now[q["var"]] or "None") != "None"]
    if own is None:
        care = [name(q) for q in taken if not swappable(q)]
        return [f"Take the campaign rewards listed under \"Campaign reward choices\": this build counts them. Choose "
                f"{_and(care)} with care: we couldn't confirm that they can be changed once taken."] if care else []
    out = []
    if moved := [q for q in quests if q["var"] in own and own[q["var"]] != (now[q["var"]] or "None")]:
        out.append("Campaign rewards changed from your code: " + "; ".join(
            f"{name(q)}, \"{said(own[q['var']])}\" -> \"{said(now[q['var']] or 'None')}\""
            + (f" (you can swap it {SWAPPABLE[info(q)]})" if swappable(q) else "") for q in moved) + ".")
    if opened := [q for q in taken if q["var"] not in own]:
        out.append("Your code doesn't say which of these campaign rewards you took, so this build counts the best one: "
                   + "; ".join(f"{name(q)}, \"{said(now[q['var']])}\"" for q in opened)
                   + ". If your character has the other one, set it in Path of Building and run this again.")
    return out


def _and(words: list[str]) -> str:
    return ", ".join(words[:-1]) + " and " + words[-1] if len(words) > 1 else "".join(words)


def guide_rows(search: Any) -> list[dict]:
    """The play guide's advice: each reward the search held because the pasted code has it, whose other option would score
    higher, with the DPS it would read. Every try is put back."""
    from builder.search import play_guide

    build = search.build
    quests, config = _counted(build)
    own = held(build, quests) or {}
    rows = []
    if not own or not play_guide.whatifs_on():
        return rows
    headline, score = float(build.objective.dps(build.stats)), build.score
    for quest in quests:
        var = quest["var"]
        mine = own.get(var)
        if not mine or swappable(quest) or config.get(var) != mine:
            continue
        best = None
        for option in quest.get("options") or []:
            if option == mine:
                continue
            build.set_config({var: option})
            if build.score > (best[0] if best else score):
                best = (build.score, option, float(build.objective.dps(build.stats)))
        build.set_config({var: mine})
        if best is None:
            continue
        change = (best[2] - headline) / headline if headline else 0.0
        if abs(change) < MIN_CHANGE and best[0] - score < MIN_CHANGE:
            continue
        rows.append({
            "var": f"questChoice:{info(quest)}", "label": f"{name(quest)}: \"{said(best[1])}\" would score higher",
            "kind": "player", "counted": False, "dps_with": best[2], "dps_without": headline, "change": change,
            # (no full stop at its end: the checklist adds it)
            "play": (f"Your character has \"{said(mine)}\", and this build keeps it. "
                     + ("" if change >= MIN_CHANGE else "The other one helps your other requirements more than the DPS. ")
                     + "If the game lets you click the reward on the passive tree and choose again, take the other one"),
            "confidence": "the DPS: read as the headline is; that a taken reward can be changed: UNVERIFIED (the game's "
                          "tables open each option by its own item, and guides disagree)"})
    return rows


__all__ = ["SWAPPABLE", "guide_rows", "held", "info", "notes", "of_code", "swappable"]
