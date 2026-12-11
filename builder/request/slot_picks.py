"""(SLOTS1) Per-slot item picks: the search side of THE USER's inventory screen (11 Dec 2026: "Ideally, the build page
would use a version of the game's inventory screen, so you could just click on a slot, add whatever piece of gear you
want in that slot, and then the optimizer builds around those choices as well").

A request's `slot_picks` maps a gear slot to one pick (schema.SlotPick):
  (a) `unique`: exactly that unique, its rolls optimized within their ranges;
  (b) `base`: that base type, the optimizer fills its mods within the budget;
  (c) `mods` (with or without `base`): a rare carrying those mod groups, the optimizer fills the rest;
  (d) `text`: an exact item as the game copies it (Ctrl+C) or PoB exports it (builder/request/owned.py reads it);
  a slot not listed: the optimizer decides (as before).
The search treats each pick as a lock for its slot. This module holds the pure parts: the slots, what each slot holds,
the options the page offers for a slot, and the legality check (Check request refuses an illegal pick with the reason).
"""

from __future__ import annotations

import re

from builder.data.rules import OFF_HAND_ITEMS, rules as game_rules

ARMOUR = ("Helmet", "Body Armour", "Gloves", "Boots")
ONE_OF = {**{s: s for s in ARMOUR}, "Amulet": "Amulet", "Belt": "Belt"}
WEAPON_SLOTS = ("Weapon 1", "Weapon 2", "Weapon 1 Swap", "Weapon 2 Swap")
RING_SLOTS = ("Ring 1", "Ring 2", "Ring 3")
FLASK_SLOTS = {"Flask 1": "Life", "Flask 2": "Mana"}  # (flasks.FLASK_SLOTS: PoB's Life flask in 1, Mana in 2)
RARE_LIMITS = {"Prefix": 3, "Suffix": 3}
MAGIC_LIMITS = {"Prefix": 1, "Suffix": 1}  # (a flask or charm is a magic item: gear.MAGIC_LIMIT)
NUMBER = re.compile(r"\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)|-?\d+(?:\.\d+)?")


def charm_slots() -> list[str]:
    from builder.search.items10 import charm_slots as now

    return list(now())


def pick_slots() -> list[str]:
    """Every slot a pick may name, in the inventory screen's order."""
    return [*WEAPON_SLOTS, *ARMOUR, "Amulet", "Belt", *RING_SLOTS, *FLASK_SLOTS, *charm_slots()]


def main_hand_types(data) -> list[str]:
    rules = game_rules()
    return sorted(t for t in data.weapon_types if t not in OFF_HAND_ITEMS and rules.weapon_in_game(t))


def off_hand_types(data) -> list[str]:
    """What the game lets an off hand hold beside SOME main hand (game_rules.yaml off_hand), passive exceptions included
    (a Focus beside a Staff with Instruments of Power: the skeleton then needs the passive)."""
    rules = game_rules()
    found = {o for m in main_hand_types(data) for o in rules.off_hands(m)}
    found |= {p["off_hand"] for p in rules.passive_exceptions}
    return sorted(t for t in found if t in OFF_HAND_ITEMS or rules.weapon_in_game(t))


def slot_classes(data, slot: str) -> list[str]:
    """The item classes a slot holds (a flask slot: "Flask", its kind checked by sub-type)."""
    if slot in ("Weapon 1", "Weapon 1 Swap"):
        return main_hand_types(data)
    if slot in ("Weapon 2", "Weapon 2 Swap"):
        return off_hand_types(data)
    if slot in ONE_OF:
        return [ONE_OF[slot]]
    if slot in RING_SLOTS:
        return ["Ring"]
    if slot in FLASK_SLOTS:
        return ["Flask"]
    if slot in charm_slots():
        return ["Charm"]
    return []


def fits(data, slot: str, item_type: str, sub_type: str | None) -> bool:
    if item_type not in slot_classes(data, slot):
        return False
    return slot not in FLASK_SLOTS or sub_type == FLASK_SLOTS[slot]


def slot_bases(data, slot: str) -> list[dict]:
    return [b for b in data.bases if fits(data, slot, b["type"], b.get("subType"))]


def template(line: str) -> str:
    """A mod line as the page shows it: every number or range as '#'."""
    return NUMBER.sub("#", line)


def _pool(data, slot: str) -> str:
    return "Flask" if slot in FLASK_SLOTS else "Charm" if slot in charm_slots() else "Item"


def mod_groups(data, slot: str, base: dict | None = None) -> dict[str, dict]:
    """{group: {group, type, line, tags}} for every Prefix / Suffix group a base of this slot can roll (`base`: that base
    only), by the mods' spawn weights against the base's tags (rares.pool_tags, as AffixPools reads them). The line is
    the group's highest-level mod's first line as a template."""
    from builder.search.rares import mod_lines, pool_tags

    bases = [base] if base is not None else slot_bases(data, slot)
    tag_sets = [pool_tags(b) for b in bases]
    found: dict[str, dict] = {}
    for mod in data.mods.get(_pool(data, slot), []):
        if mod.get("type") not in ("Prefix", "Suffix") or not mod.get("group"):
            continue
        rolls = False
        for tags in tag_sets:
            weight = next((v for k, v in zip(mod.get("weightKey") or [], mod.get("weightVal") or []) if k in tags), 0)
            if weight > 0:
                rolls = True
                break
        if not rolls:
            continue
        lines = mod_lines(mod)
        known = found.get(mod["group"])
        if known is None or mod.get("level", 0) > known["level"]:
            found[mod["group"]] = {"group": mod["group"], "type": mod["type"], "level": mod.get("level", 0),
                                   "line": " / ".join(template(line) for line in lines)}
    return found


def slot_options(data, slot: str, base_name: str | None = None) -> dict:
    """What the page offers for a slot: its item classes, bases, uniques and rollable mod groups (with `base_name`: that
    base's). The server returns this; the page's pickers read it."""
    bases = slot_bases(data, slot)
    base = next((b for b in bases if b["name"] == base_name), None) if base_name else None
    groups = mod_groups(data, slot, base)
    uniques = sorted({u["name"] for u in data.uniques if fits(data, slot, u.get("type") or "", u.get("subType"))})
    return {"slot": slot, "classes": slot_classes(data, slot),
            "bases": [{"name": b["name"], "type": b["type"]} for b in bases],
            "uniques": uniques,
            "mods": sorted(({"group": g["group"], "type": g["type"], "line": g["line"]} for g in groups.values()),
                           key=lambda g: (g["type"], g["line"]))}


def kind(pick) -> str | None:
    """'unique', 'base', 'rare' (mods, a base or not), 'exact' (text), or None when the pick names none or several."""
    given = [k for k, on in (("unique", bool(pick.unique)), ("exact", bool(pick.text)),
                             ("rare" if pick.mods else "base", bool(pick.base) or bool(pick.mods))) if on]
    return given[0] if len(given) == 1 else None


def check(request, data) -> list[str]:
    """Every reason the request's picks can't be worn as given, in the game's terms (Check request shows each)."""
    from builder.request.owned import read_item

    problems: list[str] = []
    seen: set[str] = set()
    slots = pick_slots()
    uniques = {u["name"]: u for u in data.uniques}
    bases = {b["name"]: b for b in data.bases}
    banned_uniques = set(request.forbid.uniques)
    banned_classes = set(request.forbid.item_classes)
    for pick in request.slot_picks:
        where = pick.slot
        if where not in slots:
            problems.append(f"slot {where!r} isn't one of: {', '.join(slots)}")
            continue
        if where in seen:
            problems.append(f"{where} has two picks: one item per slot")
        seen.add(where)
        what = kind(pick)
        if what is None:
            problems.append(f"{where}: pick ONE of a unique, a base (with or without mods), mods, or a pasted item")
            continue
        if where.endswith("Swap") and request.weapon_swap == "never":
            problems.append(f"{where}: the request forbids weapon swap")
        holds = " or ".join(slot_classes(data, where)) or "nothing"
        if what == "unique":
            unique = uniques.get(pick.unique)
            if unique is None:
                problems.append(f"{where}: no unique named {pick.unique!r} in the game data")
            elif pick.unique in banned_uniques:
                problems.append(f"{where}: {pick.unique} is banned by the request")
            elif not fits(data, where, unique.get("type") or "", unique.get("subType")):
                problems.append(f"{where}: {pick.unique} is a {unique.get('type')}, and {where} holds a {holds}")
        elif what in ("base", "rare"):
            base = bases.get(pick.base) if pick.base else None
            if pick.base and base is None:
                problems.append(f"{where}: no item base named {pick.base!r} in the game data")
                continue
            if base is not None and not fits(data, where, base["type"], base.get("subType")):
                problems.append(f"{where}: {pick.base} is a {base['type']}, and {where} holds a {holds}")
                continue
            if base is not None and base["type"] in banned_classes:
                problems.append(f"{where}: {pick.base} is a {base['type']}, an item class the request bans")
            groups = mod_groups(data, where, base)
            limits = MAGIC_LIMITS if where in FLASK_SLOTS or where.startswith("Charm") else RARE_LIMITS
            counts = {"Prefix": 0, "Suffix": 0}
            for mod in pick.mods:
                found = groups.get(mod.group)
                if found is None:
                    on = pick.base or f"any {holds} base"
                    problems.append(f"{where}: {mod.line or mod.group} can't roll on {on}")
                    continue
                counts[found["type"]] += 1
            if len({m.group for m in pick.mods}) < len(pick.mods):
                problems.append(f"{where}: a mod is listed twice (one modifier per group on an item)")
            for side, limit in limits.items():
                if counts[side] > limit:
                    problems.append(f"{where}: {counts[side]} {side.lower()}es asked, and the item holds {limit}")
        elif where in FLASK_SLOTS or where.startswith("Charm"):
            problems.append(f"{where}: a pasted flask or charm isn't read yet (owned.read_item reads weapons, armour and "
                            "jewellery): pick its base, with mods if you need them")
        else:
            read = read_item(pick.text, data, slot=read_slot(where))
            if read.error:
                problems.append(f"{where}: the pasted item can't be read: {read.error}")
            elif not fits(data, where, read.type, read.sub_type):
                problems.append(f"{where}: the pasted {read.name or read.base} is a {read.type}, and {where} holds a "
                                f"{holds}")
    return problems


def read_slot(slot: str) -> str | None:
    """The slot owned.read_item checks a paste against (it knows set 1's weapon slots only; a swap slot reads as its set 1
    twin; a flask or charm is read without a slot)."""
    if slot.endswith(" Swap"):
        return slot.removesuffix(" Swap")
    if slot in FLASK_SLOTS or slot.startswith("Charm"):
        return None
    return slot


def compile_picks(request, data, issues: list, owned: list) -> dict:
    """The picks as the search reads them (CompiledRequest.picks), each problem an error Issue on 'slot_picks':
    {"uniques": {slot: name}, "rares": {slot: {"base": name | None, "groups": [group, ...]}}, "owned": {slot: bool}}.
    A pasted item (`text`) is read and appended to `owned` (the owned items' reads: Gear.setup_owned equips each as
    pasted, LOCKED, unpriced); a pick on a slot an owned item already takes is an error."""
    from builder.request.constraints import Issue
    from builder.request.owned import read_item

    picks: dict = {"uniques": {}, "rares": {}, "owned": {}}
    if not request.slot_picks:
        return picks
    found = check(request, data)
    for problem in found:
        issues.append(Issue("error", "slot_picks", problem[0].upper() + problem[1:] + "."))
    if found:
        return picks
    taken = {r.slot for r in owned}
    for pick in request.slot_picks:
        if pick.slot in taken:
            issues.append(Issue("error", "slot_picks", f"{pick.slot}: one of your own items already takes it."))
            continue
        what = kind(pick)
        picks["owned"][pick.slot] = pick.owned
        if what == "unique":
            picks["uniques"][pick.slot] = pick.unique
        elif what in ("base", "rare"):
            picks["rares"][pick.slot] = {"base": pick.base or None, "groups": [m.group for m in pick.mods]}
        else:
            read = read_item(pick.text, data, slot=read_slot(pick.slot))
            read.slot = pick.slot
            read.picked = True  # (a slot pick, not request.owned_items: Gear.setup_owned prices it 0 either way)
            owned.append(read)
    return picks


def picked_hand_items(ctx) -> list[tuple[str, str, str | None, str]]:
    """(name, item type, sub-type, slot) for every pick in a weapon slot: the skeleton must hold each in that hand."""
    picks = getattr(ctx.compiled, "picks", None) or {}
    found = []
    for slot, name in (picks.get("uniques") or {}).items():
        option = ctx.unique_option(name)
        if slot in WEAPON_SLOTS and option is not None:
            found.append((name, option.type, option.sub_type if option.type == "Staff" else None, slot))
    for slot, rare in (picks.get("rares") or {}).items():
        base = ctx.bases_by_name.get(rare["base"]) if rare.get("base") else None
        if slot in WEAPON_SLOTS and base is not None:
            found.append((f"a {base['name']}", base["type"], base.get("subType") if base["type"] == "Staff" else None,
                          slot))
    for read in getattr(ctx.compiled, "owned", None) or []:
        if getattr(read, "picked", False) and read.slot in WEAPON_SLOTS:
            found.append((f"your {read.name or read.base}", read.type, read.sub_type if read.type == "Staff" else None,
                          read.slot))
    return found


def hand_of(skeleton, slot: str) -> tuple[str | None, str | None]:
    """(item type, sub-type) a skeleton puts in a weapon slot."""
    return {"Weapon 1": (skeleton.weapon, skeleton.weapon_sub), "Weapon 2": (skeleton.offhand, None),
            "Weapon 1 Swap": (skeleton.swap_weapon if skeleton.swap else None, skeleton.swap_sub),
            "Weapon 2 Swap": (skeleton.swap_offhand if skeleton.swap else None, None)}[slot]


def pick_problem(ctx, skeleton) -> str | None:
    """Why this skeleton's hands don't hold every weapon-slot pick in ITS slot, or None."""
    wrong = []
    for name, item_type, sub, slot in picked_hand_items(ctx):
        held, held_sub = hand_of(skeleton, slot)
        if held != item_type or (sub is not None and held_sub not in (None, sub)):
            wrong.append(f"{name} ({item_type}) is picked for {slot}, where this setup has "
                         f"{'a ' + held if held else 'nothing'}")
    return "; ".join(wrong) or None


def has_group(ctx, raw: str, group: str) -> bool:
    """Whether an item's text carries a line of this mod group (any tier: the lines compared as templates)."""
    cache = ctx.__dict__.setdefault("_group_templates", {})
    if group not in cache:
        from builder.search.rares import mod_lines

        cache[group] = {template(line) for pool in ("Item", "Flask", "Charm") for mod in ctx.data.mods.get(pool, [])
                        if mod.get("group") == group for line in mod_lines(mod)}
    lines = {template(line.strip()) for line in raw.splitlines()}
    return bool(cache[group] & lines)


def picks_check(picks: dict):
    """The result's requirement row: every unique pick in its slot, every base / rare pick a non-unique of that base
    there. (A rare's must-have mod groups are kept by the search, Search.ensure_picks, which says any it couldn't.)"""
    from builder.request.constraints import CheckResult, listing

    def check(f: dict):
        items = {i["slot"]: i for i in f["items"]}
        wanted, wrong = [], []
        for slot, name in (picks.get("uniques") or {}).items():
            wanted.append(f"{name} ({slot})")
            if (items.get(slot) or {}).get("name") != name:
                wrong.append(f"{slot}: {(items.get(slot) or {}).get('name') or 'empty'}")
        for slot, rare in (picks.get("rares") or {}).items():
            wanted.append(f"{rare['base'] or 'a rare'} ({slot})")
            item = items.get(slot)
            if item is None or str(item.get("rarity") or "").upper() in ("UNIQUE", "RELIC") \
                    or (rare["base"] and item.get("base") != rare["base"]):
                wrong.append(f"{slot}: {(item or {}).get('base') or (item or {}).get('name') or 'empty'}")
        return CheckResult("Your slot picks", "in their slots: " + listing(wanted),
                           "different: " + listing(wrong) if wrong else "all in place", not wrong)
    return check
