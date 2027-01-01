"""(R10 REL1; the manager 9 Dec 08:02, from TREE1's turn 6) What an imported 0.5 build loses on its 1.0 load.

1.0.0 line 1514: "The effect Radius of all Jewels that modify Passives in a radius has been lowered by 30%. This includes
Unique items, and existing items will be affected by this change." A passive the code allocated without a connection,
held only by an Intuitive Leap-like jewel's or a From Nothing keystone's radius, falls outside the smaller radius and PoB
drops it at load (PassiveSpec BuildAllDependsAndPaths; TREE1's example 15: From Nothing loses Brain Storm, Chakra of
Elements, Brain Freeze and Tempered Mind, 123 -> 119 points used). radius_losses() lists every passive the code allocated
that the load dropped (bridge.radiusDropped: the code's ids against PoB's allocation after the load), each with the jewel
whose 0.5 radius held it, and says the points come back to spend.
"""
from __future__ import annotations

import re
from typing import Any

from builder import rules10

_TREE = re.compile(r"<Tree\b[^>]*>", re.S)
_SPEC = re.compile(r"<Spec\b[^>]*>", re.S)


def spec_nodes(xml: str) -> list[int]:
    """The allocated passive ids of the code's active spec (<Tree activeSpec="n">, 1-based; the first when absent)."""
    tree = _TREE.search(xml)
    active = re.search(r'\bactiveSpec="(\d+)"', tree.group(0)) if tree else None
    specs = _SPEC.findall(xml)
    if not specs:
        return []
    index = int(active.group(1)) - 1 if active else 0
    spec = specs[index] if 0 <= index < len(specs) else specs[0]
    nodes = re.search(r'\bnodes="([^"]*)"', spec)
    return sorted({int(n) for n in nodes.group(1).split(",") if n.strip().isdigit()}) if nodes else []


def radius_losses(build: Any, xml: str) -> list[dict]:
    """Under the 1.0 rules, the passives the code allocated that PoB dropped at load: rows {id, name, type, jewel,
    centre} (jewel / centre set when the 0.5 radius held it and the 1.0 radius doesn't). [] under POE2_RULES=0.5."""
    if not rules10.on():
        return []
    ids = spec_nodes(xml)
    if not ids:
        return []
    return list(build.call("radiusDropped", ids=ids).get("dropped") or [])


def radius_notes(rows: list[dict], loaded: Any = None) -> list[str]:
    """The seed notes for radius_losses' rows: one per jewel (the radius) and one for any other dropped passive (not for a code
    whose passives were joined anew, `loaded`'s oldCode: old_code_notes says what made room, and no point came back)."""
    if ((loaded or {}).get("oldCode") or {}).get("passives"):
        rows = [row for row in rows if row.get("jewel")]
    notes: list[str] = []
    by_jewel: dict[tuple[str, str], list[str]] = {}
    other: list[str] = []
    for row in rows:
        name = row.get("name") or str(row["id"])
        if row.get("jewel"):
            by_jewel.setdefault((row["jewel"], row.get("centre") or ""), []).append(name)
        else:
            other.append(name)
    for (jewel, centre), names in by_jewel.items():
        where = f" (around {centre})" if centre and centre != jewel else ""
        notes.append(f"{jewel}{where}: {len(names)} passive{'s' if len(names) != 1 else ''} fall outside the 1.0 radius, "
                     f"30% smaller (1.0.0 line 1514), and the 1.0 load drops them: {', '.join(names)}; "
                     f"{len(names)} point{'s' if len(names) != 1 else ''} come back to spend")
    if other:
        notes.append(f"the 1.0 load also dropped {len(other)} passive{'s' if len(other) != 1 else ''} the code allocated "
                     f"(not a jewel radius: e.g. a passive 1.0 removed, or one left unconnected): {', '.join(other)}; "
                     "the points come back to spend")
    return notes


def old_code_notes(loaded: Any) -> list[str]:
    """(OLD1, U278) What a loadXml read anew in a code saved before 1.0 (the bridge's oldCode: { tree, bases, gems })."""
    row = (loaded or {}).get("oldCode") if isinstance(loaded, dict) else None
    if not row:
        return []
    notes = []
    if row.get("tree"):
        notes.append(f"your code was saved before 1.0 (passive tree {str(row['tree']).replace('_', '.')}): its passives are read on "
                     "the live game's tree, with today's numbers")
    if joined := row.get("passives"):  # (bridge.rejoinPassives)
        lost = ", ".join(joined.get("lost") or [])
        notes.append(f"the live tree's paths run elsewhere: {joined['cut']:.0f} of its passives no longer reached the start. They are joined "
                     f"by the new paths ({joined['added']:.0f} passives on the way), within the points the build had: {joined['given']:.0f} "
                     f"of its passives made room{f' (among them {lost})' if lost else ''}")
    if bases := row.get("bases"):
        renamed = dict.fromkeys(f"{b['old']} is {b['new']} now" for b in bases)
        notes.append(f"items on a base that 1.0 renamed are read under its new name: {', '.join(renamed)}")
    if gems := row.get("gems"):
        notes.append(f"{', '.join(dict.fromkeys(gems))}: 1.0 made this support Elemental Penetration")
    return notes


def skipped_item_notes(loaded: Any) -> list[str]:
    """(PARSE2) One note per item a loadXml left out because PoB's loaded data has no such base (the bridge's
    skippedItems: { slot, why }; PoB's own load drops it silently); the build is scored without it. [] when none was."""
    rows = ((loaded or {}).get("skippedItems") or []) if isinstance(loaded, dict) else []
    return [f"left out the {row.get('slot')} item: {row.get('why')} (the build is scored without it)" for row in rows]
