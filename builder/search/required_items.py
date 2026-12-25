"""(SEARCHD3) Required items come before the skeleton's weapons (THE USER, 27 Nov 2026: "the very first rule is 'use what I
tell you I want in the build'"; memory poe2-build-priorities: "never silently relax a constraint").

A required unique or item class that goes in a hand (a weapon, a Shield, a Focus, a Quiver) decides which skeletons are
legal: one whose hands can't hold it is never searched while another one can. In order:
1. weapon set 1 holds every required hand item (a required Wand: a Wand main hand);
2. else weapon set 2 holds what set 1 can't, ONLY for an item the user ticked "may go in weapon swap"
   (request.weapon_swap_items), or the unique a required skill comes from (that skill is then used from set 2);
3. else no legal arrangement exists, and `no_arrangement` says which rule of the game stops it.
(SLOTS1; THE USER 11 Dec 2026, of a required Benevolence put in weapon swap: "it put it in as a weapon swap instead of the
primary". Rule 2 used to take ANY required hand item to set 2 whenever the request allowed a swap: the letter of the
requirement, not its intent, since an item in set 2 does nothing for a main skill used from set 1.)
Rings: a third required ring needs the ascendancy passive that adds a ring slot (gear.extra_ring_passive).
Before this, Gear.setup and Search.setup_seed placed each required unique into whatever skeleton the search happened to pick
and logged "fits no slot of this skeleton" when it didn't fit (THE USER's Liminal Coil beside a Sceptre + Focus,
data/results/20261127-134254-run2.json).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from typing import Iterable

from builder.data.rules import OFF_HAND_ITEMS, rules as game_rules
from builder.request.constraints import OFFHAND_TYPES
from builder.request.schema import Offhand, WeaponSwap
from builder.search import afford  # (ITEMS30)

RING_SLOTS = 2  # Ring 1 and Ring 2; a third from a "+1 Ring Slot" passive (checked: stat enable_ring_slot_3 in game 26650308 Stats; its users in Mods.json and PassiveSkills.json: Unfurled Finger (Ritualist) alone; PoB ModCache "+1 Ring Slot" -> AdditionalRingSlot)

_GRANTS = re.compile(r"^((?:\{[^}]*\})*)Grants Skill: (?:Level \S+ )?(.+?)\s*$")


def granting_version(raw: str, skills: Iterable[str]) -> str:
    """(SEARCHB49; SEARCHB48's "an item with a choice, taken with the wrong one") The unique's text with the version chosen that grants
    the first of `skills` only some of its versions grant: PoB's own text selects one for everybody (Guiding Palm's Lightning; none of
    The Unborn Lich's six skills), so a required Purity of Fire came with a Purity of Lightning. A version PoB marks as the item
    before a patch isn't taken while another grants it. Unchanged when the selected version grants it, or none has to be chosen."""
    from builder.search.radius import TAG, variants_of, with_variants

    if "Grants Skill: " not in raw or (variants := variants_of(raw)) is None:
        return raw
    granted: dict[str, set[int]] = {}
    for line in raw.split("\n"):
        if m := _GRANTS.match(line):
            tag = TAG.search(m.group(1))
            granted.setdefault(m.group(2), set()).update(int(i) for i in tag.group(1).split(",")) if tag else granted.setdefault(m.group(2), {0})
    for skill in skills:
        own = granted.get(skill) or {0}
        if 0 in own:
            continue  # (not this item's, or on every version)
        if own & set(variants.selected):
            return raw
        return with_variants(raw, variants, (max(own & set(variants.usable) or own), *variants.selected[1:]))
    return raw


def _hand_types(ctx) -> set[str]:
    return set(ctx.data.weapon_types) | set(OFF_HAND_ITEMS)


def required_hand_items(ctx, sources: bool = True) -> list[tuple[str, str, str | None]]:
    """(what, item type, sub-type) for each required thing that sits in a hand: required uniques (and the request's weapon
    unique, and a unique a required skill comes from) that are weapons, Shields, Foci or Quivers, and required item classes
    of those kinds. A unique of a class also required counts once for both. (MECHR64) `sources` False: without the uniques
    required skills come from (sources_fit, which chooses them)."""
    from builder.search.skeletons import required_holders

    hands = _hand_types(ctx)
    names = list(ctx.compiled.request.require.uniques)
    if ctx.request.weapon_unique:
        names.insert(0, ctx.request.weapon_unique)
    names += [unique for _, unique in required_holders(ctx)] if sources else []
    found: list[tuple[str, str, str | None]] = []
    for name in dict.fromkeys(names):
        option = ctx.unique_option(name)
        if option is not None and option.type in hands:
            found.append((name, option.type, option.sub_type if option.type == "Staff" else None))
    # (SLOTS1) every pick in a weapon slot (a unique, a base, a pasted item): slot_picks.pick_problem checks its hand
    from builder.request.slot_picks import picked_hand_items

    listed = {name for name, _, _ in found}
    found += [(name, kind, sub) for name, kind, sub, _ in picked_hand_items(ctx) if name not in listed]
    held = Counter(kind for _, kind, _ in found)
    for kind in getattr(ctx.compiled.request.require, "item_classes", None) or []:
        if kind in hands and not held[kind]:
            found.append((f"a {kind}", kind, None))
        held[kind] -= 1
    return found


def _set_hands(weapon, sub, offhand) -> list[tuple[str | None, str | None]]:
    return [(weapon, sub), (offhand, None)]


def swap_ok(ctx, name: str, kind: str) -> bool:
    """(SLOTS1) Whether a required hand item may sit in weapon set 2: the user ticked "may go in weapon swap" on it
    (request.weapon_swap_items: its unique name or its item class), or it is the unique a required skill comes from
    (skeletons.required_holders: the skill is used from set 2, so the item does its job there)."""
    from builder.search.skeletons import required_holders

    from builder.request.slot_picks import picked_hand_items

    ticked = set(getattr(ctx.request, "weapon_swap_items", None) or [])
    ticked |= {n for n, _, _, slot in picked_hand_items(ctx) if slot.endswith(" Swap")}  # (a swap-slot pick: chosen)
    return (name in ticked or kind in ticked or name.removeprefix("a ") in ticked
            or name in {unique for _, unique in required_holders(ctx)})


def _body_slots_left(ctx) -> list[str]:
    """(MECHR64) The slots outside the hands that the request itself leaves free on every build of it: the inventory
    screen's sure ones (slot_picks.slot_layout "yes": a third ring or a second charm isn't sure), without its picks, the
    user's own items and its required uniques."""
    if (found := ctx.__dict__.get("_body_slots_left")) is not None:
        return found
    from builder.request import slot_picks

    request, picks = ctx.compiled.request, getattr(ctx.compiled, "picks", None) or {}
    layout = slot_picks.slot_layout(request, ctx.data)["slots"]
    taken = {*(picks.get("uniques") or {}), *(picks.get("rares") or {})}
    taken |= {read.slot for read in getattr(ctx.compiled, "owned", None) or []}
    normal = {n["name"] for n in ctx.data.tree["nodes"] if slot_picks.NORMAL_BODY_LINE in (n.get("stats") or [])}
    if normal & set(request.require.passives):  # (Smith's Masterwork: no unique Body Armour)
        taken.add("Body Armour")
    free = [s["slot"] for s in layout if s["state"] == "yes" and s["slot"] not in slot_picks.WEAPON_SLOTS
            and s["slot"] not in taken]
    picked = list((picks.get("uniques") or {}).values())
    for name in request.require.uniques:
        if name in picked:
            picked.remove(name)
        elif (option := ctx.unique_option(name)) is not None:
            _wear(ctx, free, option)
    ctx.__dict__["_body_slots_left"] = free
    return free


def _wear(ctx, free: list[str], option) -> bool:
    from builder.request.slot_picks import fits

    slot = next((s for s in free if fits(ctx.data, s, option.type, option.sub_type)), None)
    if slot is not None:
        free.remove(slot)
    return slot is not None


def sources_fit(ctx, sources: list[tuple[str, bool]]) -> bool:
    """(MECHR64, A67-546) Whether these uniques, each the source of a required skill, can all be worn beside what the
    request itself puts on the build (its required uniques and item classes, the weapon unique, slot picks, the user's own
    items) and beside each other. `sources`: (unique, whether its skill is Persistent: weapon set 2 can't carry it,
    skeletons.set_one_skills). A source the request already names has its place."""
    hands, named = _hand_types(ctx), ctx.named_uniques
    free, held = list(_body_slots_left(ctx)), []
    for name, persistent in dict(sorted(sources)).items():  # (one unique for two skills: once, Persistent if either is)
        if name in named:
            continue
        option = ctx.unique_option(name)
        if option is None:
            return False
        if option.type in hands:
            held.append((name, option.type, option.sub_type if option.type == "Staff" else None, not persistent))
        elif option.type != "Jewel" and not _wear(ctx, free, option):
            return False
    return not held or _hands_fit(ctx, held)


def _hands_fit(ctx, held: list[tuple[str, str, str | None, bool]]) -> bool:
    """(MECHR64) Whether one legal weapon setup of the request holds its own hand items and `held`: (name, type, sub-type,
    may go in weapon set 2). Without the pairs only a passive allows: a source that needs one gives way to one that doesn't."""
    from types import SimpleNamespace

    from builder.request.slot_picks import WEAPON_SLOTS, picked_hand_items

    request = ctx.request
    ticked = set(getattr(request, "weapon_swap_items", None) or [])
    picked = {slot: (name, kind) for name, kind, _, slot in picked_hand_items(ctx)}
    two = {name for slot, (name, _) in picked.items() if slot.endswith(" Swap")}  # (picked for weapon set 2 itself)
    ticked |= two
    items = [(n, k, s, bool({n, k, n.removeprefix("a ")} & ticked)) for n, k, s in required_hand_items(ctx, sources=False)]
    items += [(f"your {r.name}", r.type, r.sub_type if r.type == "Staff" else None, False)
              for r in getattr(ctx.compiled, "owned", None) or [] if r.slot in WEAPON_SLOTS and not getattr(r, "picked", False)]
    items = sorted(items + held, key=lambda i: i[3])  # (set-1-only items first)
    swap = WeaponSwap(request.weapon_swap) != WeaponSwap.NEVER
    # (no swap: the main hand is one every required skill that lists weapon types can use)
    lists = [] if swap else [set(gem["weaponTypes"]) for name in request.require.skills
                             if (gem := ctx.gems.get(name)) and gem.get("weaponTypes")]
    choice = Offhand(request.offhand)
    for main, off in _pairs(ctx):
        if (request.weapon_type and main != request.weapon_type) or any(main not in kinds for kinds in lists):
            continue
        if (choice == Offhand.NONE and off is not None) or (choice == Offhand.WEAPON and (off is None or off in OFF_HAND_ITEMS)) \
                or (choice in OFFHAND_TYPES and off not in OFFHAND_TYPES[choice]):
            continue
        if any(slot in picked and picked[slot][1] != hand for slot, hand in (("Weapon 1", main), ("Weapon 2", off))):
            continue
        one = [h for h in _set_hands(main, None, off) if h[0] is not None]
        left = [i for i in items if i[0] in two or not _take(one, i[:3])]
        if not left or (swap and all(i[3] for i in left) and swap_set(
                ctx, SimpleNamespace(weapon=main, weapon_sub=None, offhand=off), [i[:3] for i in left]) is not None):
            return True
    return False


def _take(free: list, item) -> bool:
    _, kind, sub = item
    at = next((i for i, (t, s) in enumerate(free) if t == kind and (sub is None or s in (None, sub))), None)
    if at is None:
        return False
    free.pop(at)
    return True


def unheld(ctx, skeleton, items: list | None = None) -> list[tuple[str, str, str | None]]:
    """The required hand items this skeleton's hands can't hold (each hand holds one item; a Staff's sub-type must match).
    (SLOTS1) Weapon set 2's hands hold only items allowed there (swap_ok); every other one needs a set 1 hand, and is
    placed first so an allowed item never takes its set 1 hand."""
    items = required_hand_items(ctx) if items is None else items
    one = [h for h in _set_hands(skeleton.weapon, skeleton.weapon_sub, skeleton.offhand) if h[0] is not None]
    two = ([h for h in _set_hands(skeleton.swap_weapon, skeleton.swap_sub, skeleton.swap_offhand) if h[0] is not None]
           if skeleton.swap else [])
    ok = [swap_ok(ctx, name, kind) for name, kind, _ in items]
    left = set()
    for index in sorted(range(len(items)), key=lambda i: ok[i]):  # (set-1-only items first)
        if not _take(one, items[index]) and not (ok[index] and _take(two, items[index])):
            left.add(index)
    return [item for index, item in enumerate(items) if index in left]


def line_uniques(ctx, passive: str) -> list[str]:
    """(SEARCHD3 / SEARCHD4, A42-7) Uniques whose active lines (rares.active_lines: PoB's variant rule) give this passive's
    effect, read from the data: a line equal to one of the passive's own lines, or, for a keystone, a line equal to its
    name (the keystone granted whole: PoB ModCache "Giant's Blood" -> Keystone LIST). For Giant's Blood: The Bringer of
    Rain ("You can wield Two-Handed Axes, Maces and Swords in one hand": mod UniqueUseTwoHandedWeaponOneHand1, stat
    can_wield_2h_axe_sword_mace_in_one_hand) and Treefingers ("Giant's Blood": mod UniqueGiantsBlood1, stat
    keystone_giants_blood, the keystone's own stat). (checked: game 26650308 Stats.json ids holding "giant"; every Mods.json
    row using stat 18858 / 21132; PassiveSkills.json; PoB ModItemExclusive / ModCache / ModParser 2619 and every
    Uniques/*.lua line "in one hand" or exactly "Giant's Blood": these two alone. HandWrapsUniqueGiantsBlood1 is Hollow Palm
    Technique despite its id. Decree of Acuity carries neither line.)"""
    cache = ctx.__dict__.setdefault("_line_uniques", {})
    if passive not in cache:
        cache[passive] = sorted({u["name"] for u in ctx.data.uniques if gives_effect(ctx, passive, u["raw"])})
    return cache[passive]


def effect_lines(ctx, passive: str) -> set[str]:
    """The lines that give a passive's effect on an item (line_uniques): its own stat lines and, for a keystone, its name."""
    cache = ctx.__dict__.setdefault("_effect_lines", {})
    if passive not in cache:
        nodes = [n for n in ctx.data.tree["nodes"] if n.get("name") == passive]
        lines = {s.strip().lower() for n in nodes for s in n.get("stats") or []}
        if any(str(n.get("type", "")).lower() == "keystone" for n in nodes):
            lines.add(passive.strip().lower())
        cache[passive] = lines
    return cache[passive]


def gives_effect(ctx, passive: str, raw: str) -> bool:
    """Whether an item's ACTIVE lines (rares.active_lines: its selected variant and base variant) give the passive's
    effect: a copy's own text, never its name. (SEARCHD4: Treefingers' Runemastered copy carries Hollow Palm Technique
    instead of Giant's Blood: poe2db's Treefingers page, mod HandWrapsUniqueGiantsBlood1 = stat
    keystone_hollow_palm_technique in game 26650308.)"""
    from builder.search.rares import active_lines

    lines = effect_lines(ctx, passive)
    return bool(lines) and bool(lines & {line.strip().lower() for line in active_lines(raw)})


def route_passives(ctx, name: str) -> list[str]:
    """The off-hand rules' passives (game_rules.yaml off_hand.passive_exceptions) a unique stands in for (line_uniques)."""
    from builder.search.skeletons import game_rules

    return [p for p in dict.fromkeys(r["passive"] for r in game_rules().passive_exceptions) if name in line_uniques(ctx, p)]


# (SEARCHD4) Copies whose GAME lines differ from our copy's text for a route's effect. Our data layer's Treefingers lists
# "Base Variant: Runemastered" (PoB's own file never names Runemastered) and puts the unique's ordinary lines, "Giant's
# Blood" included, on that base, so our copy keeps the keystone; the game's Runemastered Riveted
# Mitts (FourGlovesStr2VerisiumUnique1) carry HandWrapsUniqueGiantsBlood1, whose stat is keystone_hollow_palm_technique
# ("Hollow Palm Technique"), beside the rest of Treefingers' lines re-made (HandWrapsUniqueAddedPhysicalDamage4,
# IncreasedAttackSpeed7, StunDamageIncrease2, Strength47), and poe2db's current Treefingers page shows the Runemastered
# copy with Hollow Palm Technique, not Giant's Blood. The game files don't link a unique to its mods, so the match is
# by those mod ids and poe2db (two sources), not a table join. {(unique, copy version): (passive it lacks, why)}
COPY_LACKS = {("Treefingers", "Runemastered"): ("Giant's Blood", "its Runemastered copy carries Hollow Palm Technique "
                                                "instead (poe2db; game mod HandWrapsUniqueGiantsBlood1)")}


def copy_version(option) -> str | None:
    """A worn copy's version ("Runeforged" / "Runemastered"): its ItemOption.version, else its base's prefix (a pasted
    code's item carries only its base name)."""
    version = (getattr(option, "version", None) or "").split(",")[0].strip()
    if version:
        return version
    base = getattr(option, "base", None) or ""
    return next((v for v in ("Runemastered", "Runeforged") if base.startswith(v + " ")), None)


def copy_lacks(name: str, option, passive: str) -> str | None:
    """Why this copy of a unique lacks the passive's effect though our copy's text has it (COPY_LACKS), else None."""
    found = COPY_LACKS.get((name, copy_version(option)))
    return found[1] if found and found[0] == passive else None


def wears_route(ctx, name: str, option) -> bool:
    """(SEARCHD4) A worn item is the skeleton's route unique only if it is that unique AND its own lines carry the effect
    the route stands for (a same-named copy whose variant lacks the line doesn't hold the pair)."""
    if option is None or option.name != name:
        return False
    passives = route_passives(ctx, name)
    return not passives or any(gives_effect(ctx, p, option.raw) and not copy_lacks(name, option, p) for p in passives)


def can_wear(ctx, name: str) -> bool:
    """Whether a unique may be added as a required one: allowed, known, and its slot not taken by a required unique of the
    request (a required helmet leaves no room for The Bringer of Rain)."""
    option = ctx.unique_option(name)
    if option is None or name in ctx.compiled.filters.forbidden_uniques:
        return False
    if option.type in _hand_types(ctx) or option.type in ("Ring", "Jewel", "Flask", "Charm"):
        return True
    return not any((o := ctx.unique_option(n)) is not None and o.type == option.type and n != name
                   for n in ctx.compiled.request.require.uniques)


def names_pair(ctx, main: str, offhand: str) -> bool:
    """Whether the required hand items include both a `main` and an `offhand` (a passive pair they name)."""
    kinds = [kind for _, kind, _ in required_hand_items(ctx)]
    if main == offhand:
        return kinds.count(main) >= 2
    return main in kinds and offhand in kinds


def rings_needed(ctx) -> int:
    """Ring slots the request fills: its required ring uniques, its ring picks (SLOTS1), and 3 for a pick in Ring 3."""
    count = 0
    picked = picked_ring_slots(ctx)
    named = [n for s, n in ((getattr(ctx.compiled, "picks", None) or {}).get("uniques") or {}).items() if s in picked]
    for name in ctx.compiled.request.require.uniques:
        if name in named:  # (also picked for a ring slot: counted there)
            named.remove(name)
            continue
        option = ctx.unique_option(name)
        count += bool(option is not None and option.type == "Ring")
    count += len(picked)
    return max(count, 3) if "Ring 3" in picked else count


def picked_ring_slots(ctx) -> set[str]:
    """(SLOTS1) The ring slots a slot pick takes (a unique, a base / rare, or a pasted ring)."""
    picks = getattr(ctx.compiled, "picks", None) or {}
    found = {s for s in (*(picks.get("uniques") or {}), *(picks.get("rares") or {})) if s.startswith("Ring")}
    found |= {r.slot for r in getattr(ctx.compiled, "owned", None) or [] if getattr(r, "picked", False)
              and str(r.slot).startswith("Ring")}
    return found


def ring_problem(ctx, ascendancy: str) -> str | None:
    """Why this ascendancy can't wear the required rings, or None."""
    from builder.search.gear import extra_ring_passive

    need = rings_needed(ctx)
    if need <= RING_SLOTS:
        return None
    passive = extra_ring_passive(ctx, ascendancy)
    if need == RING_SLOTS + 1 and passive and passive not in ctx.compiled.filters.forbidden_passives:
        return None
    givers = ring_givers(ctx)
    return (f"{need} required rings need {need} ring slots; a character has {RING_SLOTS}, and a third comes from a passive "
            f"with '+1 Ring Slot' (the tree data has: {', '.join(givers) or 'none'})"
            + (f"; {passive} is banned by the request" if passive else f"; {ascendancy} has none"))


def ring_givers(ctx) -> list[str]:
    """'<passive> (<ascendancy>)' for every tree node whose stats hold '+1 Ring Slot' (read from the tree data)."""
    return [f"{n.get('name')} ({n.get('ascendancy') or 'main tree'})" for n in ctx.data.tree["nodes"]
            if "+1 Ring Slot" in (n.get("stats") or [])]


def _pairs(ctx) -> list[tuple[str | None, str | None]]:
    """Every (main hand, off hand) the game allows without a passive (game_rules.yaml off_hand), off hand None included,
    under the request's item-class bans."""
    rules = game_rules()
    banned = ctx.compiled.filters.forbidden_item_classes
    pairs = []
    for main in ctx.data.weapon_types:
        if main in banned or not rules.weapon_in_game(main) or main in OFF_HAND_ITEMS:
            continue
        pairs.append((main, None))
        pairs += [(main, off) for off in rules.off_hands(main) if off not in banned]
    return pairs


def swap_set(ctx, skeleton, left: list[tuple[str, str, str | None]]) -> tuple[str | None, str | None, str | None] | None:
    """(weapon, sub-type, off hand) of a weapon set 2 that holds `left`, the items set 1 can't; None when no legal pair holds
    them. A set 2 off hand beside a one-handed weapon copies set 1's off hand when the game allows it (one more slot the gear
    round fills); an off-hand-only item takes set 1's main hand when that holds it, else the first main hand that does."""
    if not left or len(left) > 2:
        return None
    kinds = [kind for _, kind, _ in left]
    sub = next((s for _, kind, s in left if kind == "Staff" and s is not None), None)
    pairs = _pairs(ctx)
    rules = game_rules()
    if len(kinds) == 2:
        for main, off in ((kinds[0], kinds[1]), (kinds[1], kinds[0])):
            if (main, off) in pairs:
                return main, sub if main == "Staff" else None, off
        return None
    kind = kinds[0]
    if kind in OFF_HAND_ITEMS:
        mains = [m for m, o in pairs if o == kind]
        if not mains:
            return None
        main = skeleton.weapon if skeleton.weapon in mains else mains[0]
        return main, skeleton.weapon_sub if main == skeleton.weapon else None, kind
    if (kind, None) not in pairs:
        return None
    off = skeleton.offhand if skeleton.offhand in rules.off_hands(kind) and (kind, skeleton.offhand) in pairs else None
    return kind, sub, off


def fit(ctx, skeleton) -> tuple[object | None, str | None]:
    """(the skeleton as it holds every required hand item, None) or (None, why it can't). Set 1 first; then weapon set 2 when
    the request allows a swap and the skeleton's set 2 is free (or already holds them)."""
    if problem := ring_problem(ctx, skeleton.ascendancy):
        return None, problem
    items = required_hand_items(ctx)
    left = unheld(ctx, skeleton, items)
    if not left:
        return skeleton, None
    policy = WeaponSwap(ctx.request.weapon_swap)
    what = ", ".join(f"{name} ({kind})" for name, kind, _ in left)
    rule = rules_text(ctx, [kind for _, kind, _ in left] + [skeleton.weapon])
    if policy != WeaponSwap.NEVER and (unticked := [f"{n} ({k})" for n, k, _ in left if not swap_ok(ctx, n, k)]):
        return None, (f"{', '.join(unticked)} can't go beside {_hands_text(skeleton)} ({rule}); a required item goes in "
                      "weapon set 1, where the main skill uses it (tick 'may go in weapon swap' on it to allow weapon "
                      "set 2, where it does nothing for the main skill)")
    if policy == WeaponSwap.NEVER:
        return None, f"{what} can't go beside {_hands_text(skeleton)} ({rule}), and the request forbids weapon swap"
    if skeleton.swap:
        return None, (f"{what} can't go beside {_hands_text(skeleton)} ({rule}), and its weapon set 2 holds the weapons "
                      "required skills need")
    hands = swap_set(ctx, skeleton, left)
    if hands is None:
        return None, f"{what} can't go beside {_hands_text(skeleton)}, nor in one weapon set 2 ({no_pair(ctx, left)})"
    weapon, sub, offhand = hands
    return replace(skeleton, swap=True, swap_weapon=weapon, swap_sub=sub, swap_offhand=offhand), None


def _hands_text(skeleton) -> str:
    from builder.search.skeletons import _hands

    return f"the main skill's {_hands(skeleton.weapon, skeleton.weapon_sub, skeleton.offhand)}"


def where(ctx, kind: str) -> str:
    """Where the game lets an item of this type go (game_rules.yaml off_hand, patch rules)."""
    rules = game_rules()
    if kind in OFF_HAND_ITEMS:
        mains = sorted(m for m, o in _pairs(ctx) if o == kind)
        return f"a {kind} goes only in the off hand, beside a {' or '.join(mains) or 'nothing the request allows'}"
    if not rules.off_hands(kind):
        off = [p["off_hand"] for p in rules.passive_exceptions if p["main_hand"] == kind]
        passive = sorted({p["passive"] for p in rules.passive_exceptions if p["main_hand"] == kind})
        text = f"a {kind} is two-handed: the off hand holds nothing beside it"
        if passive:
            text += f" except with {' / '.join(passive)} ({', '.join(sorted(set(off)))})"
        return text
    beside = [m for m in ctx.data.weapon_types if kind in rules.off_hands(m)]
    if beside:
        return f"a {kind} goes in the main hand, or in the off hand beside a {' or '.join(sorted(beside))}"
    return f"a {kind} goes only in the main hand (never in the off hand)"


def rules_text(ctx, kinds) -> str:
    """The game's placement rule for each of these item types (deduplicated), with the patch the rules are for."""
    return "; ".join(dict.fromkeys(where(ctx, k) for k in kinds if k)) + f" (patch {game_rules().patch} rules)"


def no_pair(ctx, left) -> str:
    """Why no one weapon set holds these items, from the game's rules."""
    if len(left) > 2:
        return f"one weapon set has two hands, so it can't hold {len(left)} items"
    return rules_text(ctx, [kind for _, kind, _ in left])


def no_arrangement(ctx, skeletons: list, items: list) -> str:
    """The problem a run reports when no legal skeleton holds every required item: the items, the setups the main skill
    allows, the game's rule for each item type involved, a banned passive that would allow it, and whether weapon set 2
    would hold the rest (forbidden by the request) or can't either."""
    from builder.search.skeletons import _hands

    rules = game_rules()
    kinds = list(dict.fromkeys([kind for _, kind, _ in items] + [s.weapon for s in skeletons if s.weapon]))
    setups = " or ".join(dict.fromkeys(_hands(s.weapon, s.weapon_sub, s.offhand) for s in skeletons))
    text = (f"no legal weapon setup holds every required item ({', '.join(f'{n} ({k})' for n, k, _ in items)}) with "
            f"{skeletons[0].main_skill}, which the game and the request allow on {setups}: {rules_text(ctx, kinds)}")
    banned = sorted({p["passive"] for p in rules.passive_exceptions if p["main_hand"] in kinds and p["off_hand"] in kinds
                     and p["passive"] in ctx.compiled.filters.forbidden_passives})
    if banned:
        text += f"; {', '.join(banned)}, which would allow it, is banned by the request"
        givers = sorted({u for p in banned for u in line_uniques(ctx, p)})
        for unique in givers:  # (A42-7: a unique with the passive's own line, and why it can't be worn here)
            option = ctx.unique_option(unique)
            holder = next((n for n in ctx.compiled.request.require.uniques if n != unique and option is not None
                           and (o := ctx.unique_option(n)) is not None and o.type == option.type), None)
            why = ("is banned by the request" if unique in ctx.compiled.filters.forbidden_uniques
                   else f"can't be worn: the required {holder} takes its {option.type} slot" if holder
                   else f"isn't picked: {dear}" if (dear := afford.too_dear(ctx, unique))  # (ITEMS30, A67-592)
                   else "isn't in the data")
            text += f"; {unique}, which carries the same line, {why}"
    if any(ring_problem(ctx, s.ascendancy) for s in skeletons):
        text += "; " + ring_problem(ctx, skeletons[0].ascendancy)
    swap = [s for s in skeletons if not s.swap and swap_set(ctx, s, unheld(ctx, s, items)) is not None]
    if WeaponSwap(ctx.request.weapon_swap) == WeaponSwap.NEVER:
        text += ("; weapon set 2 would hold the rest, but the request forbids weapon swap" if swap
                 else "; the request forbids weapon swap")
    elif swap and (unticked := sorted({n for s in swap for n, k, _ in unheld(ctx, s, items) if not swap_ok(ctx, n, k)})):
        text += (f"; weapon set 2 would hold the rest, but a required item goes in weapon set 1, where the main skill "
                 f"uses it: tick 'may go in weapon swap' on {', '.join(unticked)} to allow set 2 (there it does nothing "
                 "for the main skill)")
    else:
        text += "; weapon set 2 can't hold the rest either"
    return text + ". The closest build is delivered: it holds as many of them as one setup can"


def choose(ctx, skeletons: list) -> tuple[list, list[str]]:
    """The skeletons that hold every required item (set 1 first, else with set 2), or, when none can, those that hold
    the most, with the game rule that stops the rest (no_arrangement)."""
    items = required_hand_items(ctx)
    if not items and rings_needed(ctx) <= RING_SLOTS:
        return skeletons, []
    from builder.request.slot_picks import pick_problem

    first = [s for s in skeletons if not unheld(ctx, s, items) and not ring_problem(ctx, s.ascendancy)
             and not pick_problem(ctx, s)]
    if first:
        return first, []
    fitted = [found for found, _ in (fit(ctx, s) for s in skeletons) if found is not None and not pick_problem(ctx, found)]
    if fitted:
        return list({s.label: s for s in fitted}.values()), []
    if not skeletons:
        return skeletons, []
    fewest = min(len(unheld(ctx, s, items)) for s in skeletons)
    closest = [s for s in skeletons if len(unheld(ctx, s, items)) == fewest]
    if any(unheld(ctx, s, items) for s in closest) or not any(pick_problem(ctx, s) for s in closest):
        return closest, [no_arrangement(ctx, skeletons, items)]
    # (SLOTS1) every item is held, but not each pick in its own slot: the closest, and which pick sits where
    return closest, [f"no legal weapon setup for {skeletons[0].main_skill} puts each picked weapon in its slot: "
                     f"{pick_problem(ctx, closest[0])}. The closest build is delivered"]


def carries(gem: dict | None, mechanic: str) -> bool:
    """Whether a gem carries a mechanic: one of its tags or PoB skill types, case-insensitive (the same reading as the
    request's banned mechanics, constraints.compile_request)."""
    from builder.request.mechanics_catalog import carries as catalog_carries  # (UI6: a curated entry = any of its raw names)

    return bool(gem) and catalog_carries({t.lower() for t in (gem.get("tags") or []) + (gem.get("skillTypes") or [])}, mechanic)


def mechanics_missing(ctx, groups: list[dict]) -> list[str]:
    """The required mechanics no enabled gem of the build carries."""
    used = [ctx.gems.get(g["name"]) or ctx.all_gems.get(g["name"]) for group in groups if group.get("enabled", True)
            for g in group["gems"] if g.get("enabled", True)]
    return [m for m in ctx.compiled.request.require.mechanics if not any(carries(gem, m) for gem in used)]


def mechanic_gems(ctx, mechanic: str) -> tuple[list[str], list[str]]:
    """(active skills, supports) a level-N character may socket that carry the mechanic, allowed by the request."""
    actives, supports = [], []
    for name, gem in ctx.gems.items():
        if not carries(gem, mechanic) or not ctx.allowed_gem(name):
            continue
        (supports if gem["support"] else actives).append(name)
    return sorted(actives), sorted(supports)


def no_slot(gear, name: str, option) -> str:
    """Why a required unique has no slot in this skeleton's gear (Gear.slot_for found none), in the game's terms."""
    if option is None:
        return f"required unique {name} isn't a unique the game data has a base for"
    kind = option.type
    slots = [slot for slot, spec in gear.slots.items() if kind in spec.types]
    holders = [f"{gear.build.equipped[s].name} ({s})" for s in slots
               if s in gear.build.locked_slots and gear.build.equipped.get(s) is not None]
    if kind == "Jewel":
        return f"required unique {name} is a Jewel: it goes in a passive-tree socket (Search.place_required_jewel)"
    if kind == "Ring":
        return (f"required unique {name} needs a ring slot: {', '.join(holders) or 'other items'} hold this skeleton's "
                f"{len(slots)}; a third comes from a passive with '+1 Ring Slot' (the tree data has: "
                f"{', '.join(ring_givers(gear.ctx)) or 'none'})")
    if slots and holders:
        return (f"required unique {name} needs the {kind} slot, which {', '.join(holders)} holds (required or yours): a "
                f"character wears {len(slots)} {kind}{'s' if len(slots) > 1 else ''}")
    if kind in _hand_types(gear.ctx):
        hands = " + ".join(f"{s}: {'/'.join(spec.types)}" for s, spec in gear.slots.items() if s.startswith("Weapon"))
        return (f"required unique {name} ({kind}) can't go in this skeleton's hands ({hands or 'none'}): "
                f"{rules_text(gear.ctx, [kind])}; the run's other skeletons hold it where the game allows")
    return f"required unique {name} ({kind}) fits none of this skeleton's slots"
