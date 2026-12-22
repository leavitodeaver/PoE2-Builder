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


# (SLOTS1; THE USER 11 Dec: "that needs to account for the alterations to that screen as well, like ritualist having 3
# ring slots and master at arms having 3 weapon swaps and any others I'm forgetting") Master at Arms' Manifold Master:
# "Gain an additional Weapon Set". PoB has two weapon sets (ItemsTab: "<slot> Swap" only), so the tool shows the third
# set's slots but can't calculate or fill them: a pick there is refused with that reason.
THIRD_SET_SLOTS = ("Weapon 1 Set 3", "Weapon 2 Set 3")
EXTRA_RING_LINE = "+1 Ring Slot"  # (Ritualist's Unfurled Finger; legal.EXTRA_RING_STAT)
THIRD_SET_LINE = "Gain an additional Weapon Set"  # (Master at Arms' Manifold Master)
NORMAL_BODY_LINE = "Can only use a Normal Body Armour"  # (Smith of Kitava's Smith's Masterwork; gear.SLOT_RESTRICTIONS)
NO_BODY_LINE = "Can't use Body Armour"  # (The Bringer of Rain; gear.SLOT_RESTRICTIONS)
NO_CHARMS = re.compile(r"^Cannot use Charms$", re.I | re.M)  # (Oasis keystone, mod UniqueCannotUseCharms1; PoB: CharmLimit 0)
NO_LIFE_FLASKS = re.compile(r"^Cannot use Life Flasks$", re.I | re.M)  # (Reverie variant 3)
OTHER_RINGS_LINE = "Can't use other Rings"  # (Thief's Torment)
CHARM_SLOT_LINE = re.compile(r"^\+?\(?\d+(?:-\d+)?\)? Charm Slots?$", re.I)
TAGS = re.compile(r"\{[^}]*\}")


def charm_slots() -> list[str]:
    from builder.search.items10 import charm_slots as now

    return list(now())


def pick_slots() -> list[str]:
    """Every slot a pick may name, in the inventory screen's order (the third weapon set's included: slot_layout says
    whether this build has it)."""
    return [*WEAPON_SLOTS, *THIRD_SET_SLOTS, *ARMOUR, "Amulet", "Belt", *RING_SLOTS, *FLASK_SLOTS, *charm_slots()]


def allowed_ascendancies(request, data) -> list[str]:
    """The ascendancies the request leaves possible (as constraints.compile_request reads them)."""
    classes = data.classes
    if request.ascendancies:
        found = [a for a in request.ascendancies if a in data.ascendancies]
    elif request.class_name in classes:
        found = list(classes[request.class_name])
    else:
        found = list(data.ascendancies)
    return [a for a in found if a not in (request.banned_ascendancies or ())]


def _givers(data, line: str) -> list[tuple[str, str | None]]:
    """(passive, its ascendancy or None) for every tree node carrying this line."""
    return [(n.get("name"), n.get("ascendancy")) for n in data.tree["nodes"] if line in (n.get("stats") or [])]


def _possible(request, data, givers, ascendancies) -> list[str]:
    """The givers this request leaves possible: not banned, an ascendancy one only while that ascendancy is allowed."""
    banned = set(request.forbid.passives or ())
    return [f"{name} ({home})" if home else name for name, home in givers
            if name not in banned and (home is None or home in ascendancies)]


def _item_texts(request, data) -> list[tuple[str, str]]:
    """(name, text) of every item the request puts on the build: required uniques, the weapon unique, unique picks and
    pasted picks (their lines, {variant} tags dropped)."""
    uniques = {u["name"]: u for u in data.uniques}
    names = [*request.require.uniques, *([request.weapon_unique] if request.weapon_unique else []),
             *(p.unique for p in request.slot_picks if p.unique)]
    def lines(raw: str) -> str:  # (a variant's line only some copies have is left out: Reverie's 3rd variant)
        return "\n".join(TAGS.sub("", line) for line in raw.splitlines() if "{variant:" not in line)

    found = [(n, lines((uniques.get(n) or {}).get("raw") or "")) for n in dict.fromkeys(names)]
    found += [(f"your {p.slot} item", p.text) for p in request.slot_picks if p.text]
    return found


def _with_line(items, line: str | re.Pattern) -> list[str]:
    if isinstance(line, str):
        return [n for n, text in items if line in (s.strip() for s in text.splitlines())]
    return [n for n, text in items if line.search(text)]


def slot_layout(request, data) -> dict:
    """(SLOTS1) The inventory screen THIS request's build can have: which slots exist and why, for the page's slot
    pickers and for Check request (check() refuses a pick in a slot the build can't have, with the slot's `why`).

    {"slots": [{"slot", "holds": [item class, ...], "state", "why", "calculated"}, ...], "notes": [...]}
      state "yes": every build of the request has it; "if": only with a passive or item the request leaves possible
      (named in `why`; a pick there makes the search take it); "no": the request rules it out (`why` says what).
      calculated False: the game has it, but PoB (and so the tool) can't fill or score it (Master at Arms' third set).
    `notes`: the screen changes that move items within the slots rather than adding or removing one.

    Sources (checked 11 Dec 2026, SLOTS1: every 1.0 stat whose id names a slot, ring, charm, weapon set, wield or equip,
    with each one's Mods and PassiveSkills users, game-27312575; every PoB unique line naming a slot; the tree's node
    lines; scratch/slots1/layout/scan.txt): Ring 3 = '+1 Ring Slot' (Unfurled Finger, Ritualist); the third weapon set =
    'Gain an additional Weapon Set' (Manifold Master, Master at Arms); no Body Armour = "Can't use Body Armour" (The
    Bringer of Rain); a Normal Body Armour only = Smith's Masterwork (Smith of Kitava); no charms = 'Cannot use Charms'
    (mod UniqueCannotUseCharms1, on no unique PoB has yet); charm slots = the belt's 'Has (1-3) Charm Slot(s)' plus
    '+N Charm Slot' sources (tree, ascendancy and unique lines)."""
    ascendancies = allowed_ascendancies(request, data)
    required = set(request.require.passives or ())
    items = _item_texts(request, data)
    out: list[dict] = []

    def add(slot, state="yes", why="", calculated=True):
        out.append({"slot": slot, "holds": slot_classes(data, slot), "state": state, "why": why,
                    "calculated": calculated})

    for slot in WEAPON_SLOTS:
        if slot.endswith("Swap") and request.weapon_swap == "never":
            add(slot, "no", "weapon set 2: the request sets Weapon swap to 'never'")
        else:
            add(slot, why="weapon set 1" if not slot.endswith("Swap") else
                "weapon set 2 (an item goes here only when ticked 'may go in weapon swap')")
    third = _givers(data, THIRD_SET_LINE)
    from builder.request.legal import MASTER_AT_ARMS, OLD_POB_TWO_SETS, master_at_arms_possible

    third_ok = _possible(request, data, third, ascendancies) if third else (
        [f"Manifold Master ({MASTER_AT_ARMS})"] if master_at_arms_possible(request, data, ascendancies) else [])
    for slot in THIRD_SET_SLOTS:
        if request.weapon_swap == "never":
            add(slot, "no", "weapon set 3: the request sets Weapon swap to 'never'", False)
        elif third_ok:
            add(slot, "if", f"weapon set 3, only with {' or '.join(third_ok)} ('{THIRD_SET_LINE}'); the tool can't score "
                            f"a third weapon set yet: {OLD_POB_TWO_SETS}", False)
        else:
            who = ", ".join(f"{n} ({h})" if h else n for n, h in third) or f"Manifold Master ({MASTER_AT_ARMS})"
            add(slot, "no", f"weapon set 3 needs {who}, which this request rules out (ascendancy or ban)", False)
    no_body = _with_line(items, NO_BODY_LINE)
    for slot in ARMOUR:
        if slot == "Body Armour" and no_body:
            add(slot, "no", f"{' and '.join(no_body)}: \"{NO_BODY_LINE}\"")
        elif slot == "Body Armour":
            normal = [f"{n} ({h})" if h else n for n, h in _givers(data, NORMAL_BODY_LINE) if n in required]
            maybe = _possible(request, data, _givers(data, NORMAL_BODY_LINE), ascendancies)
            add(slot, why=(f"a Normal Body Armour only: {' and '.join(normal)} is required ('{NORMAL_BODY_LINE}')"
                           if normal else f"(with {' or '.join(maybe)}: a Normal one only)" if maybe else ""))
        else:
            add(slot)
    add("Amulet")
    add("Belt")
    lonely = _with_line(items, OTHER_RINGS_LINE)  # (Thief's Torment: PoB's DisablesItem, Ring 1 <-> Ring 2)
    where = {p.slot: p.unique for p in request.slot_picks if p.unique}
    for slot, other in (("Ring 1", "Ring 2"), ("Ring 2", "Ring 1")):
        if where.get(other) in lonely:
            add(slot, "no", f"{where[other]} in {other}: \"{OTHER_RINGS_LINE}\"")
        elif lonely:
            add(slot, why=f"{' and '.join(lonely)}: \"{OTHER_RINGS_LINE}\" (the other of Ring 1 / Ring 2 does nothing)")
        else:
            add(slot, why="the left ring" if slot == "Ring 1" else "the right ring")
    rings = _givers(data, EXTRA_RING_LINE)
    ring_ok = _possible(request, data, rings, ascendancies)
    if ring_ok:
        add("Ring 3", "if", f"only with {' or '.join(ring_ok)} ('{EXTRA_RING_LINE}'): a pick here makes the build take it")
    else:
        who = ", ".join(f"{n} ({h})" if h else n for n, h in rings) or "a '+1 Ring Slot' passive (none in this data)"
        add("Ring 3", "no", f"a third ring needs {who}, which this request rules out (ascendancy or ban)")
    no_life = _with_line(items, NO_LIFE_FLASKS)
    if no_life:
        add("Flask 1", "no", f"{' and '.join(no_life)}: 'Cannot use Life Flasks'")
    else:
        add("Flask 1", why="a Life flask")
    add("Flask 2", why="a Mana flask")
    no_charms = _with_line(items, NO_CHARMS) + [f"{n} (required)" for n, _ in _givers(data, "Cannot use Charms")
                                                if n in required]
    charm_bans = [n for n, h in _givers(data, "Cannot use Charms") if n not in set(request.forbid.passives or ())]
    givers = [f"{n} ({h})" if h else n for n, h in data_charm_givers(data) if n not in set(request.forbid.passives or ())
              and (h is None or h in ascendancies)]
    for i, slot in enumerate(charm_slots()):
        if no_charms:
            add(slot, "no", f"{' and '.join(no_charms)}: 'Cannot use Charms'")
        elif i == 0:
            add(slot, why="every belt has at least 1 Charm Slot"
                + (f" (none with {' or '.join(charm_bans)}: 'Cannot use Charms')" if charm_bans else ""))
        else:
            add(slot, "if", f"counts only when the belt's 'Has (1-3) Charm Slots' and '+N Charm Slot' sources reach "
                            f"{i + 1} ({', '.join(givers) or 'no passive source possible'}; unique belts, helmets and "
                            "amulets with the line); a charm picked past the count moves to a counted slot")
    notes = [
        "Giant's Blood (keystone; The Bringer of Rain; Treefingers): two-handed axes, maces and swords in one hand",
        "Instruments of Power (Disciple of Varashta): a Focus beside a Staff",
        "Waistgate: 'Life and Mana Flasks can be equipped in either slot' (the tool keeps Life in Flask 1, Mana in 2)",
        "Snakepit and other rings with 'Left ring slot:' / 'Right ring slot:' lines: Ring 1 is the left, Ring 2 the right",
        "Sacred Flow (Shaman) and Magnum Opus (anoint) value EMPTY charm slots: PoB counts them (EmptyCharms)",
        "Hollow Palm Technique (keystone): attacks as a Quarterstaff with both hand slots empty",
        "Martial Master (Martial Artist): Combo kept across weapon sets",
        "Prospero's Blade (Assassin): 'You can equip up to 2 Prospero's Coins', socketed in the ascendancy tree, not an "
        "inventory slot (poe2db Coin / Prosperos_Blade, 11 Dec); with no budget cap the search picks both coins' "
        "modifiers itself (a coin's price is unknown), so there is no coin pick here",
    ]
    return {"slots": out, "notes": notes}


def data_charm_givers(data) -> list[tuple[str, str | None]]:
    """(passive, ascendancy or None) for every tree node with a '+N Charm Slot(s)' line (Hunter's Talisman, Intricate
    Sigils, ...)."""
    return [(n.get("name"), n.get("ascendancy")) for n in data.tree["nodes"]
            if any(CHARM_SLOT_LINE.match(s) for s in n.get("stats") or [])]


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
    if slot in ("Weapon 1", "Weapon 1 Swap", "Weapon 1 Set 3"):
        return main_hand_types(data)
    if slot in ("Weapon 2", "Weapon 2 Swap", "Weapon 2 Set 3"):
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


def pool_rows(data, pool: str) -> list[dict]:
    """(TRAIN179, at the merge of SLOTS2 onto TRAIN178) A mod pool's rows as the search's rare pool reads them
    (rares.AffixPools.mods: items10.mods_10, the 1.0 affix rows under the 1.0 rules over PoB's 0.5 data; as they are
    otherwise), so Check request's best-tier check and the rare fill's minimum see the same ranges the rare is built
    from. Before this, a 1.0 Life roll of 153 (AFFIX_SCALE_10) was refused as past the 0.5 best tier's 149."""
    from builder.search import items10

    return items10.mods_10(data.mods.get(pool, []))


def _rows_key() -> tuple:
    """The rules pool_rows depends on (a cache key): the 1.0 rules and PoB's 0.5-vs-1.0 data."""
    from builder import rules10
    from builder.search import models

    return (rules10.on(), bool(models.pob_data_05()))


def mod_groups(data, slot: str, base: dict | None = None) -> dict[str, dict]:
    """{group: {group, type, line, tags}} for every Prefix / Suffix group a base of this slot can roll (`base`: that base
    only), by the mods' spawn weights against the base's tags (rares.pool_tags, as AffixPools reads them). The line is
    the group's highest-level mod's first line as a template."""
    from builder.search.rares import mod_lines, pool_tags

    bases = [base] if base is not None else slot_bases(data, slot)
    tag_sets = [pool_tags(b) for b in bases]
    found: dict[str, dict] = {}
    for mod in pool_rows(data, _pool(data, slot)):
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
        top = mod_top(mod)
        if known is None or mod.get("level", 0) > known["level"]:
            found[mod["group"]] = {"group": mod["group"], "type": mod["type"], "level": mod.get("level", 0),
                                   "line": " / ".join(template(line) for line in lines),
                                   "top": max((t for t in (top, (known or {}).get("top")) if t is not None), default=None)}
        elif top is not None:
            known["top"] = max(top, known["top"]) if known.get("top") is not None else top
    return found


# (SLOTS2; UI12 c5a99320f sends it) a must-have mod's MINIMUM (schema.PickMod.min): at least this on the line's FIRST
# number. A mod's first number is the first number or range of its first line that has one (a range counts its high end
# for what the mod CAN roll, its rolled value for what an item HAS).
FIRST = re.compile(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)|(-?\d+(?:\.\d+)?)")


def first_number(line: str, high: bool = False) -> float | None:
    """A line's first number (a range: its low end, or with `high` its high end), or None."""
    found = FIRST.search(line)
    if found is None:
        return None
    if found.group(3) is not None:
        return float(found.group(3))
    low, top = float(found.group(1)), float(found.group(2))
    return max(low, top) if high else min(low, top)


def mod_top(mod: dict) -> float | None:
    """The most a mod's first number can roll (its first numbered line's range, high end), or None (no number)."""
    from builder.search.rares import mod_lines

    return next((n for n in (first_number(line, high=True) for line in mod_lines(mod)) if n is not None), None)


def lines_value(lines) -> float | None:
    """An item's (or an affix's) rolled first number: the first number of the first of these lines with one."""
    return next((n for n in (first_number(line) for line in lines) if n is not None), None)


def group_value(ctx, raw: str, group: str) -> float | None:
    """The best first number among an item's lines of this mod group (has_group's template match), or None."""
    has_group(ctx, raw, group)  # (fills the template cache)
    templates = ctx.__dict__["_group_templates"][group]
    values = [first_number(line.strip()) for line in raw.splitlines() if template(line.strip()) in templates]
    values = [v for v in values if v is not None]
    return max(values) if values else None


def meets_pick(ctx, raw: str, rare: dict) -> bool:
    """Whether an item's text carries every picked mod group of a base / rare pick (CompiledRequest.picks["rares"][slot]),
    each at its minimum where the pick has one ("mins")."""
    mins = rare.get("mins") or {}
    for group in rare.get("groups") or ():
        if not has_group(ctx, raw, group):
            return False
        if group in mins:
            value = group_value(ctx, raw, group)
            if value is None or value < mins[group] - 1e-9:
                return False
    return True


def mod_by_id(data, mod_id: str) -> dict | None:
    """An item, flask or charm mod by id."""
    cache = data.__dict__.setdefault("_slots2_mods_any", {}).setdefault(_rows_key(), {})  # (TRAIN179: pool_rows)
    if not cache:
        cache.update({m["id"]: m for pool in ("Item", "Flask", "Charm") for m in pool_rows(data, pool) if m.get("id")})
    return cache.get(mod_id)


def lift_line(line: str, low: float) -> str:
    """A rolled line with its first number raised to at least `low` (an integer line stays an integer)."""
    import math

    def up(match: re.Match) -> str:
        value = float(match.group(0))
        if value >= low - 1e-9:
            return match.group(0)
        return f"{low:.1f}" if "." in match.group(0) else str(int(math.ceil(low - 1e-9)))
    return re.sub(r"-?\d+(?:\.\d+)?", up, line, count=1)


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
    layout = {s["slot"]: s for s in slot_layout(request, data)["slots"]} if request.slot_picks else {}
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
        place = layout[where]
        if place["state"] == "no":  # (the build can't have this slot: slot_layout says why)
            problems.append(f"{where}: this build has no such slot: {place['why']}")
            continue
        if not place["calculated"]:
            problems.append(f"{where}: {place['why']}, so pick it in weapon set 1 or 2")
            continue
        if where == "Body Armour" and place["why"].startswith("a Normal Body Armour only") and what != "base":
            problems.append(f"{where}: {place['why']}, and a {what} pick isn't Normal (pick a base without mods)")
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
                if mod.min is not None:  # (SLOTS2) a minimum the group's best tier can't roll is refused
                    top = found.get("top")
                    line = mod.line or found["line"]
                    if top is None:
                        problems.append(f"{where}: {line} has no number to hold to your minimum {mod.min:g}")
                    elif mod.min > top + 1e-9:
                        problems.append(f"{where}: {line} rolls at most {top:g} (its best tier), below your minimum "
                                        f"{mod.min:g}")
            if len({m.group for m in pick.mods}) < len(pick.mods):
                problems.append(f"{where}: a mod is listed twice (one modifier per group on an item)")
            else:  # (ITEMS17) two PoB groups of one game family (e.g. a Talisman's Endurance and Power charge lines)
                from builder.search.rares import exclusion_group

                by_family: dict[str, list[str]] = {}
                for m in pick.mods:
                    by_family.setdefault(exclusion_group(m.group), []).append(m.line or m.group)
                for lines in by_family.values():
                    if len(lines) > 1:
                        problems.append(f"{where}: {' and '.join(lines)} can't both roll on one item (one modifier "
                                        f"per game family)")
                if all(len(lines) == 1 for lines in by_family.values()):  # (ITEMS18) a two-family hybrid's families
                    from builder.search.rares import exclusion_keys

                    for i, a in enumerate(pick.mods):
                        for b in pick.mods[i + 1:]:
                            if exclusion_group(b.group) in exclusion_keys(a.group):
                                problems.append(f"{where}: {a.line or a.group} and {b.line or b.group} can't both roll "
                                                f"on one item (they share a game family)")
            for side, limit in limits.items():
                if counts[side] > limit:
                    problems.append(f"{where}: {counts[side]} {side.lower()}es asked, and the item holds {limit}")
        else:  # (SLOTS2: a flask or charm too, owned.read_item reads them)
            read = read_item(pick.text, data, slot=read_slot(where))
            if read.error:
                problems.append(f"{where}: the pasted item can't be read: {read.error}")
            elif not fits(data, where, read.type, read.sub_type):
                problems.append(f"{where}: the pasted {read.name or read.base} is a {read.type}, and {where} holds a "
                                f"{holds}")
    return problems


RANGE = re.compile(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)|(-?\d+(?:\.\d+)?)")


def _within(pattern: str, line: str) -> bool:
    """Whether a pasted line's numbers fall in a mod line's ranges ("+(80-89) to maximum Life" holds "+85 to ...")."""
    wants = RANGE.findall(pattern)
    got = re.findall(r"-?\d+(?:\.\d+)?", line)
    if len(wants) != len(got):
        return False
    for (low, high, exact), value in zip(wants, got):
        v = float(value)
        if exact and float(exact) != v:
            return False
        if low and not min(float(low), float(high)) <= v <= max(float(low), float(high)):
            return False
    return True


def paste_affixes(pool, text: str, mods: dict | None = None) -> list:
    """(SLOTS1; THE USER 11 Dec 15:16: a pasted item not marked owned is priced from the market) The affixes of a pasted
    rare or magic item, read from its lines against its base's affix pool (`pool`: AffixPools.pool(base), which keeps
    each group's top two tiers; `mods`: mod id -> the game mod: mods_by_id): every tier of each pool group (the group's
    mods ranked by level, as AffixPools ranks them; tier 1 the best), each line matched to the tier whose ranges hold the
    rolled numbers, else the group's LOWEST tier (the cheaper reading). An implicit line worded like an affix is read as
    one (an overcount, rare)."""
    import dataclasses

    from builder.search.rares import mod_lines

    mods = mods or {}
    groups: dict[tuple, list[dict]] = {}
    for mod in mods.values():
        groups.setdefault((mod.get("group"), mod.get("type")), []).append(mod)
    by_template: dict[str, list] = {}
    for top in pool:
        own = mods.get(top.id)
        ranked = sorted(groups.get((own.get("group"), own.get("type")), []) if own else [],
                        key=lambda m: -m.get("level", 0)) or [None]
        for tier, mod in enumerate(ranked, start=1):
            affix = top if mod is None else dataclasses.replace(top, id=mod["id"], tier=tier, tiers=len(ranked),
                                                               lines=tuple(mod_lines(mod)), lower=None)
            for line in (mod_lines(mod) if mod else top.lines):
                by_template.setdefault(template(line), []).append((line, affix))
    found, seen = [], set()
    for line in (line.strip() for line in text.splitlines()):
        options = by_template.get(template(line)) if line else None
        if not options:
            continue
        hit = next((a for pattern, a in options if _within(pattern, line)), None)
        if hit is None:
            hit = max((a for _, a in options), key=lambda a: a.tier)
        if hit.group in seen:  # (a hybrid's second line, or a group read twice)
            continue
        seen.add(hit.group)
        found.append(hit)
    return found


def mods_by_id(data, pool: str = "Item") -> dict[str, dict]:
    """Every mod of one pool by id (the cache for paste_affixes): "Item", or (SLOTS2) "Flask" / "Charm"."""
    cache = data.__dict__.setdefault("_slots1_mods_by_id", {}).setdefault(pool, {})
    if not cache:
        cache.update({m["id"]: m for m in data.mods.get(pool, []) if m.get("id")})
    return cache


def owned_pick(pick) -> bool:
    """Whether the user has this pick (not priced): as ticked; unset, a pasted item is owned (THE USER 11 Dec 15:16: the
    'owned' box ticked by default), any other pick isn't."""
    return pick.owned if pick.owned is not None else kind(pick) == "exact"


def read_slot(slot: str) -> str | None:
    """The slot owned.read_item checks a paste against (it knows set 1's weapon slots only; a swap slot reads as its set 1
    twin; a flask or charm slot as itself: SLOTS2)."""
    if slot.endswith(" Swap"):
        return slot.removesuffix(" Swap")
    return slot


def compile_picks(request, data, issues: list, owned: list) -> dict:
    """The picks as the search reads them (CompiledRequest.picks), each problem an error Issue on 'slot_picks':
    {"uniques": {slot: name}, "rares": {slot: {"base": name | None, "groups": [group, ...], "mins": {group: min}}},
    "owned": {slot: bool}} ("mins": SLOTS2, each must-have mod's minimum on its first number, PickMod.min).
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
        picks["owned"][pick.slot] = owned_pick(pick)
        if what == "unique":
            picks["uniques"][pick.slot] = pick.unique
        elif what in ("base", "rare"):
            picks["rares"][pick.slot] = {"base": pick.base or None, "groups": [m.group for m in pick.mods],
                                         "mins": {m.group: m.min for m in pick.mods if m.min is not None}}
        else:
            read = read_item(pick.text, data, slot=read_slot(pick.slot))
            read.slot = pick.slot
            read.picked = True  # (a slot pick, not request.owned_items: Gear.setup_owned prices it 0 either way)
            issues.extend(Issue("warning", "slot_picks", f"{pick.slot}, {read.name}: {remark}") for remark in read.remarks)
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
