"""(UI10, 22 Dec 2026) What a one-part run changed outside its part, read from the two PoB codes themselves: the one the run
started from and the one it delivers.

THE MANAGER, 22 Dec 03:25: "'Optimize this part only' must change only that part ... it must NAME every change outside the
part on the page." The run holds the other parts step by step (focus.held_changes) and its finish leaves the whole-build
steps out (inner.finalize_task), but loading a build can change it too (a gem the character can't use is switched off, a
banned item taken out), and both sides are loaded the same way, so comparing them with each other shows none of that. The
codes do: whatever the reason, a difference is found here.

Compared: every slot's item (its text), the skill groups (their gems, levels, quality, counts, on or off, weapon sets), the
passives and the attribute each attribute passive gives, and the quest rewards. Not compared: how the build is played and
what PoB is told of the fight (the other Config rows, the calculated skill or stat set), which every finish reads again.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any
from xml.etree import ElementTree

from builder.pob import codes, quest_rewards

ATTRIBUTES = {"strNodes": "Strength", "dexNodes": "Dexterity", "intNodes": "Intelligence"}
SHOWN = 8  # passives named in one line; the rest are counted


def read(code: str | None) -> dict | None:
    """The parts of a build in a PoB code; None when it can't be read."""
    try:
        root = ElementTree.fromstring(codes.decode(code))
    except Exception:  # noqa: BLE001 (not a code, or no XML: nothing to compare)
        return None
    spec = _active(root.find("Tree"), "Spec", "activeSpec", by_id=False)
    skills = _active(root.find("Skills"), "SkillSet", "activeSkillSet")
    config = _active(root.find("Config"), "ConfigSet", "activeConfigSet")
    texts = {i.get("id"): _item(i.text or "") for i in root.iterfind("Items/Item")}
    worn = _active(root.find("Items"), "ItemSet", "activeItemSet")
    slots = {s.get("name"): s.get("itemId") for s in (worn if worn is not None else ()) if s.tag == "Slot"}
    items, tree, attributes = {}, set(), {}
    if spec is not None:
        # (SEARCHB48) PoB v0.27 saves the campaign's rewards as nodes too: `rewards` below, no passives of the tree
        tree = {int(n) for n in (spec.get("nodes") or "").split(",") if n.strip().isdigit()} - quest_rewards.NODES
        slots.update({f"Jewel {s.get('nodeId')}": s.get("itemId") for s in spec.iter("Socket")})
        for override in spec.iter("AttributeOverride"):
            for key, name in ATTRIBUTES.items():
                attributes.update({int(n): name for n in (override.get(key) or "").split(",") if n.strip().isdigit()})
    for slot, item in slots.items():
        if slot and texts.get(item):
            items[slot] = texts[item]
    groups = [{"slot": g.get("slot"), "source": g.get("source"), "on": g.get("enabled") != "false",
               "sets": (g.get("set1") != "false", g.get("set2") != "false"),
               "gems": [(x.get("nameSpec") or x.get("skillId") or "?", x.get("level"), x.get("quality"),
                         x.get("enabled") != "false", x.get("count") or "1") for x in g.iter("Gem")]}
              for g in (skills if skills is not None else ()) if g.tag == "Skill" and g.get("removed") != "true"]
    # (removed="true": PoB's memory of the settings of a skill whose item is gone, no group of the build)
    quests = {i.get("name"): i.get("string") for i in (config if config is not None else ())
              if (i.get("name") or "").startswith("quest") and i.get("string")}
    from builder.search import quest_choices

    return {"items": items, "groups": groups, "tree": tree, "rewards": (quest_choices.of_code(code) or {}).get("nodes") or {},
            "attributes": {n: a for n, a in attributes.items() if n in tree}, "quests": quests}


def _active(parent: Any, tag: str, key: str, by_id: bool = True) -> Any:
    """The set PoB has selected (by its id, or its place in the list), else the first."""
    found = [] if parent is None else parent.findall(tag)
    chosen = parent.get(key) if found else None
    if by_id:
        return next((s for s in found if s.get("id") == chosen), found[0] if found else parent)
    return found[int(chosen) - 1] if (chosen or "").isdigit() and 0 < int(chosen) <= len(found) else next(iter(found), None)


def _item(text: str) -> tuple[str, ...]:
    return tuple(line.strip() for line in text.strip().splitlines() if line.strip())


def item_name(item: tuple[str, ...] | None) -> str:
    """The item as a player reads it: "Name (Base)", or its base alone."""
    if not item:
        return "empty"
    named = list(item[1:3]) if item[0].startswith("Rarity:") else list(item[:2])
    if item[0].split(":")[-1].strip().upper() in ("NORMAL", "MAGIC") or len(named) < 2 or ":" in named[1]:
        return named[0] if named else "an item"
    if named[0].startswith("Optimizer "):  # (rares.rare_text's name for a rare the search wrote)
        return f"a rare {named[1]}"
    return f"{named[0]} ({named[1]})"


def changes(start: dict | None, end: dict | None, focus: dict, names: dict[int, str] | None = None) -> list[str]:
    """Each difference between two builds (`read`) outside the part `focus` names, in plain words. [] too when one of them
    can't be read. `names`: the passives' names by id."""
    if start is None or end is None:
        return []
    kind, slot = focus["kind"], focus.get("slot")
    out = []
    for at in sorted(set(start["items"]) | set(end["items"])):
        was, now = start["items"].get(at), end["items"].get(at)  # (PoB writes some lines of a unique in no fixed order)
        if Counter(was) == Counter(now) or (kind == "slot" and at == slot) or (kind == "jewels" and _jewels_own(at, was, now)):
            continue
        a, b = item_name(was), item_name(now)
        out.append(f"{at}: {a} -> {b}" if a != b else f"{at}: {a}, its lines ({_lines(was, now)})")
    out += _group_changes(*(_groups(side, focus) for side in (start, end)))
    if kind not in ("tree", "jewels"):
        out += _tree_changes(start, end, names or {})
    for quest in sorted(set(start["quests"]) | set(end["quests"])):
        was, now = start["quests"].get(quest) or "None", end["quests"].get(quest) or "None"
        same = any(quest.endswith(reward) and phrase in now for reward, phrase in (start.get("rewards") or {}).items())
        if was != now and not (was == "None" and same):  # (the start's own choice, saved as a node)
            out.append(f"quest reward, {_quest(quest)}: {_flat(was)} -> {_flat(now)}")
    return out


SAID = 6  # changes named in one sentence; the rest are counted


def as_delivered(given: str | None, delivered: str | None, names: dict[int, str] | None = None) -> str:
    """(SEARCHB50, FRESH1's D7) How the build a run started from is delivered, to end "so that build is delivered ...". It goes
    through the whole finish first: "as it was" was said of 1,986 DPS and 26.76 divines come back as 5,892 and 49.89, with new
    supports in seven groups, a new body armour, ring and focus."""
    start, end = read(given), read(delivered)
    if start is None or end is None:
        return "after the finishing steps (what they changed in it couldn't be read)"
    found = changes(start, end, {"kind": "whole"}, names)
    if not found:
        return "as it was"
    more = f"; and {len(found) - SAID} more" if len(found) > SAID else ""
    return (f"with {len(found)} change{'s' if len(found) > 1 else ''} the finishing steps made to it: " + "; ".join(found[:SAID]) + more)


def part_of(build: dict, focus: dict) -> Any:
    """The part itself as a code has it, in the shape focus_report shows it (run._gear_view, _group_view); None for the
    tree and the jewels, whose rows are counts."""
    if focus["kind"] == "group":
        held = _groups(build, focus)
        own = next((g for g in build["groups"] if not any(g is other for other in held)), None)
        return [g[0] for g in own["gems"]] if own else None
    if focus["kind"] == "tree":
        return {"passives": len(build["tree"])}
    item = build["items"].get(focus.get("slot")) if focus["kind"] == "slot" else None
    if not item:
        return None
    named = {"name": item[1] if item[0].startswith("Rarity:") else item[0], "base": item[2] if len(item) > 2 and ":" not in item[2] else ""}
    if "UNIQUE" in item[0].upper():  # (a result lists no lines for a unique: with them here, kept gloves looked changed)
        return {**named, "affixes": []}
    at = next((i for i, line in enumerate(item) if line.startswith("Implicits:")), len(item) - 1)
    first = at + 1 + int((re.search(r"\d+", item[at]) or [0])[0]) if item[at].startswith("Implicits:") else len(item)
    chosen = next((line.split(":")[1].strip() for line in item if line.startswith("Selected Variant:")), None)
    shown = lambda line: (v := re.search(r"\{variant:([\d,]+)\}", line)) is None or chosen in v.group(1).split(",")
    lines = [_flat(line) for line in item[first:] if shown(line) and not re.match(r"Rune: |Sockets: ", line)]
    return {**named, "affixes": lines}


def _jewels_own(slot: str, was: tuple | None, now: tuple | None) -> bool:
    from builder.search.jewels import jewel_slot, round_change

    return jewel_slot(slot) or round_change("\n".join(was) if was else None, "\n".join(now) if now else None)


def _lines(was: tuple[str, ...], now: tuple[str, ...]) -> str:
    gone, new = Counter(was) - Counter(now), Counter(now) - Counter(was)
    said = [f"{word} {_flat(line)}" for word, lines in (("without", gone), ("with", new)) for line in lines]
    return "; ".join(said[:4]) + (f"; {len(said) - 4} more" if len(said) > 4 else "")


def _groups(build: dict, focus: dict) -> list[dict]:
    """The skill groups the run holds: not the one it optimizes, nor one the optimized item or the tree grants."""
    groups = list(build["groups"])
    if focus["kind"] == "group":
        index, skill = focus.get("group"), focus.get("skill")
        leads = lambda g: bool(g["gems"]) and g["gems"][0][0] == skill
        own = (groups[index - 1] if isinstance(index, int) and 0 < index <= len(groups) and leads(groups[index - 1])
               else next((g for g in groups if leads(g)), None))
        return [g for g in groups if g is not own]
    if focus["kind"] == "slot":
        return [g for g in groups if not (g["source"] and g["slot"] == focus.get("slot"))]
    return [g for g in groups if not (g["source"] or "").startswith("Tree")]


def _group_changes(was: list[dict], now: list[dict]) -> list[str]:
    key = lambda g: (g["on"], g["sets"], tuple(g["gems"]))
    left = list(now)
    changed = []
    for group in was:  # (by content first: groups may move places)
        same = next((g for g in left if key(g) == key(group)), None)
        if same is not None:
            left.remove(same)
        else:
            changed.append(group)
    out = []
    lead = lambda g: g["gems"][0][0] if g["gems"] else "an empty group"
    for group in changed:
        other = next((g for g in left if lead(g) == lead(group)), None)
        if other is None:
            out.append(f"{lead(group)}'s skill group taken out ({_names(group)})")
            continue
        left.remove(other)
        out.append(f"{lead(group)}'s skill group: {_group_diff(group, other)}")
    return out + [f"a new skill group: {_names(g)}" for g in left]


def _names(group: dict) -> str:
    return " + ".join(g[0] for g in group["gems"]) or "empty"


def _group_diff(was: dict, now: dict) -> str:
    said = []
    if was["on"] != now["on"]:
        said.append("switched on" if now["on"] else "switched off")
    if was["sets"] != now["sets"]:
        said.append("on other weapon sets")
    before, after = (Counter(g[0] for g in side["gems"]) for side in (was, now))
    said += [f"{name} taken out" for name in before - after] + [f"{name} added" for name in after - before]
    for name in before & after:
        a, b = (next(g for g in side["gems"] if g[0] == name) for side in (was, now))
        if a[1:3] != b[1:3]:
            said.append(f"{name} level {a[1]} -> {b[1]}" if a[1] != b[1] else f"{name} quality {a[2]} -> {b[2]}")
        if a[4] != b[4]:
            said.append(f"{name} count {a[4]} -> {b[4]}")
        if a[3] != b[3]:
            said.append(f"{name} switched {'on' if b[3] else 'off'}")
    return ", ".join(said) or "its gems in another order"


def _tree_changes(start: dict, end: dict, names: dict[int, str]) -> list[str]:
    out = []
    for word, nodes in (("removed", start["tree"] - end["tree"]), ("added", end["tree"] - start["tree"])):
        if nodes:
            said = sorted(names.get(n) or str(n) for n in nodes)
            out.append(f"{len(nodes)} passive{'s' if len(nodes) > 1 else ''} {word}: " + ", ".join(said[:SHOWN])
                       + (f" and {len(said) - SHOWN} more" if len(said) > SHOWN else ""))
    moved = Counter((start["attributes"][n], end["attributes"][n]) for n in set(start["attributes"]) & set(end["attributes"])
                    if start["attributes"][n] != end["attributes"][n])
    return out + [f"{count} attribute passive{'s' if count > 1 else ''} switched from {a} to {b}"
                  for (a, b), count in sorted(moved.items())]


def _flat(text: str) -> str:
    return re.sub(r"^(?:\{[^}]*\})+", "", " ".join(text.split()))


def _quest(name: str) -> str:
    """PoB's Config row, readable: "questAct 2Valley of the TitansMedallion" -> "Act 2 Valley of the Titans Medallion"."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name.removeprefix("quest"))
