"""SQUIRE2 (U144, 25 Dec 2026): what your Squire wears, in the search.

He is a second geared character: six slots of his own (builder/request/squire_items.py), read by the bridge on his own stats
(bridge.setSquireGear / squireOwnStats). Before, the search bought his gloves alone (ITEMS22) and his weapon was a copy of
yours, paid a second time, or none: with a sceptre in your hand he dealt 0.

Now:
- what the user says he wears (CompiledRequest.squire_owned) is put on him, free and kept;
- what an earlier result gave him (Origin.squire_items) is put on him at the price it had, and may be replaced;
- the search chooses the rest, his weapon first: rares built line by line and sockets filled as yours are (Gear._build_rare,
  Gear.socketed), plain bases and uniques, each scored on HIS damage (Build.squire_gear_deltas) after its price;
- pairs: an item that carries one bonus over to another ("Increases and Reductions to Spell damage also apply to Attacks",
  Crown of Eyes) is worth nothing alone, nor is what it needs (Irongrasp's Iron Will: Spell damage from Strength), so each
  such item is put on and his other slots are judged beside it (carrier_trials; the real Squire of SQUIRE1's report wears
  that pair, and slot by slot the search didn't find it);
- HIS OTHER HAND (FIX1, U311; an UNDERCOUNT: it took a shield or nothing): a second weapon beside a one-handed one, and with
  Giant's Blood on an item of his own (Treefingers; seen in game, 30 Dec 2026) two two-handed ones. A slot at a time never finds
  either (Treefingers alone are poor gloves, and two one-handed weapons only beat a two-hander together), so two_weapons puts
  the whole of it on him and keeps it when the settled build scores more after its price;
- a copy of your weapon stays a candidate where he may wield it: it is what he holds while nothing beats it;
- with neither, he starts with a plain white weapon (setup), so a build made around him isn't scored 0 before his turn comes.

Said, not hidden:
- his items are chosen for damage. His Life and defences decide how long he lives (assumptions.minion_alive_model), which a
  what-if doesn't see: a slot where nothing adds damage stays free, and the result says to wear Life and Resistances there;
- item requirements: his level (yours - 1) is kept to. Whether he must meet an item's Attributes is in no text we hold
  (UNVERIFIED; his gem gives him Attributes per socketed gem, so it is likely): the result says to check his panel;
- limits on augments ("one per character") are counted on his own items, apart from yours (READING: he is another character)."""
from __future__ import annotations

import math
import re
from collections import Counter

from builder import clock
from builder.request import squire_items
from builder.request.squire_items import SHIELD_SLOT, SLOTS
from builder.search.context import ItemOption

# (the order his slots are searched in, for a round whose time runs out: gloves gave 40 to 52% more damage in each first round,
# boots 0 to 2%, POE2T38416 and 38422; the 600 s run POE2T38423 ended before his gloves)
ROUND_SLOTS = ("Weapon 1", "Gloves", "Body Armour", "Helmet", "Boots", SHIELD_SLOT)
WEAPON = "Weapon 1"
PLAIN_WEAPONS = 8  # normal bases tried a weapon class, highest level first (a search-effort setting)
GAIN = 1e-6
FINISH_SECONDS, FINISH_LEAST = 150.0, 90.0  # (search-effort settings: `finish`; a first round takes 75 to 160 s)
FIRST_SHARE = 0.5  # the most of a gear round's time his gear gets before your own slots (a search-effort setting)
# Items that carry one bonus over to another. Of the 284 uniques in his slots two have such a line, Crown of Eyes and Radiant
# Grief (Light Radius to Ignite Magnitude) (checked: every unique's text in the 1.0 data for "also appl", "instead appl" and
# the two Iron keystones; the others with "also applies" turn Armour against a damage type. No second source: UNVERIFIED there)
CARRIES = re.compile(r"Increases and Reductions to (.+?) also apply to", re.I)
FEEDS = {"spell damage": ("iron will",)}  # keystones that give what is carried (Iron Will: Spell damage from Strength)


def feeds(carrier: ItemOption, option: ItemOption) -> bool:
    """Whether `option` gives what `carrier` carries over: a line with its words, or a keystone that grants it."""
    wanted = CARRIES.search(carrier.raw).group(1).lower()
    lines = [line.lower() for line in option.raw.splitlines()]
    return any(all(word in line for word in wanted.split()) for line in lines) or any(
        name in line for name in FEEDS.get(wanted, ()) for line in lines)
KEPT = "kept from your earlier result"
WHERE = "Skills Panel: open your Summon Squire gem and put these in his own gear slots"
PASTED = ("The build you pasted came without your Squire's gear (a Path of Building code can't hold it), so its own number was "
          "too low. The items here are the search's choice, not what he wears now: paste his under \"Your own items\" to keep them.")
PLAIN_ONLY = ("Your Squire holds only a plain white weapon: the search had no time left to choose his gear, so this number is too "
              "low. A longer search chooses it.")
PLAIN_BEST = "Your Squire holds only a plain white weapon: nothing better was worth its price within what your budget leaves for him."
NONE_FOUND = "The search found no gear for your Squire in the time it had, so this number is too low."
COPY_ONLY = "Your Squire holds a second copy of your own weapon. The search bought him nothing else."


# What he is ------------------------------------------------------------------------------------------------------------

def squire_group(groups: list[dict]) -> dict | None:
    """The enabled group that holds Summon Squire and a skill of his (gear.squire_in's test), or None."""
    from builder.search.gear import squire_in

    return next((g for g in groups if squire_in([g])), None)


def his_skills(groups: list[dict]) -> list[str]:
    group = squire_group(groups)
    return [] if group is None else [g["name"] for g in group["gems"]
                                     if g.get("enabled", True) and not g["support"] and g["name"] != squire_items.GEM]


def weapon_types(skills: list[str], gems: dict[str, dict]) -> set[str]:
    """The weapon classes his skills need: those the most of them can use (a skill that names none, a Warcry or a Mark, has
    no say)."""
    from builder.search.models import SQUIRE_WEAPONS

    needs = [set((gems.get(n) or {}).get("weaponTypes") or []) & SQUIRE_WEAPONS for n in skills]
    counts = Counter(t for need in needs for t in need)
    if not counts:
        return set(SQUIRE_WEAPONS)
    return {t for t, n in counts.items() if n == max(counts.values())}


def copy_of_yours(build) -> ItemOption | None:
    """Your main-hand weapon where he would wield a copy of it: a class he may use, and no weapon of his own on him."""
    own = getattr(build, "squire_gear", None) or {}
    option = (getattr(build, "equipped", None) or {}).get(WEAPON)
    if option is None or own.get(WEAPON) or not squire_items.weapon_kind(option.type, option.sub_type):
        return None
    return option


def two_handed(ctx, option: ItemOption | None) -> bool:
    base = ctx.bases_by_name.get(option.base) if option is not None else None
    return bool({"two_hand_weapon", "twohand"} & set((base or {}).get("tags") or []))


def gives_giants(ctx, option: ItemOption | None) -> bool:
    """(FIX1, U311) Whether this item of his gives him Giant's Blood ("You can wield Two-Handed Axes, Maces and Swords in one
    hand"): its own lines (required_items.gives_effect), and not a copy the game made without it (COPY_LACKS)."""
    from builder.search import required_items

    if option is None or not option.unique or not hasattr(ctx.data, "tree"):
        return False
    return (required_items.gives_effect(ctx, squire_items.GIANTS_BLOOD, option.raw)
            and not required_items.copy_lacks(option.name, option, squire_items.GIANTS_BLOOD))


def giants_blood(ctx, worn: dict) -> bool:
    return any(gives_giants(ctx, o) for o in worn.values())


def barred(worn: dict) -> set[str]:
    """(FIX1) The slots an item of his leaves unusable: "Can't use Body Armour" (The Bringer of Rain)."""
    from builder.search.rares import active_lines

    return {s for o in worn.values() if "Can't use " in o.raw for line in active_lines(o.raw) for s in SLOTS
            if line.strip().lower() == f"can't use {s.lower()}"}


def second_hand(ctx, weapon: ItemOption | None, worn: dict) -> frozenset[str]:
    """(FIX1, U311) The item classes that can stand in his other hand beside `weapon`, with what else he wears; empty: none. The
    pairs are your own hands' (game_rules.yaml off_hand and its Giant's Blood rows), those he may use."""
    from builder.data.rules import rules as game_rules
    from builder.search.models import SQUIRE_WEAPONS

    if weapon is None:
        return frozenset({"Shield"})
    rules, big = game_rules(), two_handed(ctx, weapon)
    if big and not (weapon.type in squire_items.GIANTS and giants_blood(ctx, worn)):
        return frozenset()
    pairs = {r["off_hand"] for r in rules.passive_exceptions
             if r["main_hand"] == weapon.type and r.get("passive") == squire_items.GIANTS_BLOOD} if big else set(
                 rules.off_hands(weapon.type))
    return frozenset({"Shield"} | (pairs & SQUIRE_WEAPONS))


# His options -----------------------------------------------------------------------------------------------------------

def plain_weapons(ctx, kinds: set[str]) -> dict[str, ItemOption]:
    """The highest-level normal base he may hold of each weapon class."""
    from builder.data.rules import rules as game_rules
    from builder.search.context import normal_item

    rules, plain = game_rules(), {}
    for base in ctx.data.bases:
        kind, need = squire_items.weapon_kind(base["type"], base.get("subType")), (base.get("req") or {}).get("level") or 0
        if kind in kinds and need <= ctx.level - 1 and ctx._base_ok(base) and rules.normal_base_ok(base) and (
                kind not in plain or need > plain[kind].level):
            plain[kind] = ItemOption(base["name"], base["name"], base["type"], base.get("subType"), normal_item(base), False,
                                     0.0, "found", need)
    return plain


def options_for(gear, slot: str) -> list[ItemOption]:
    """What he may wear in `slot`: normal bases (the rares' too) and the uniques on offer, at his level. The request's
    weapon type and defence style are yours, not his."""
    from builder.data.rules import rules as game_rules
    from builder.search.context import crafted_base_unpriced, normal_item
    from builder.search.gear import BASES_PER_SUBTYPE

    ctx = gear.ctx
    worn = getattr(gear.build, "squire_gear", None) or {}
    usable = weapon_types(his_skills(gear.build.groups()), ctx.gems) if slot in (WEAPON, SHIELD_SLOT) else set()
    if slot == WEAPON:
        kinds = usable & only if (only := getattr(gear, "_squire_kinds", None)) else usable  # (two_weapons' trial)
    elif slot == SHIELD_SLOT:
        kinds = second_hand(ctx, worn.get(WEAPON) or copy_of_yours(gear.build), worn) & {"Shield", *usable}
        kinds -= {"Shield"} if getattr(gear, "_squire_kinds", None) else set()
    else:
        kinds = {slot}
    store = gear.__dict__.setdefault("_squire_options", {})
    # (you say what he holds in his other hand: no weapon that leaves it no room)
    one_hand = slot == WEAPON and SHIELD_SLOT in owned(gear) and not giants_blood(ctx, worn)
    key = (slot, frozenset(kinds), one_hand)
    if key not in store:
        rules, level = game_rules(), ctx.level - 1
        plain: dict[tuple, list[ItemOption]] = {}
        for base in ctx.data.bases:
            need = (base.get("req") or {}).get("level") or 0
            if (base["type"] in kinds and slot in squire_items.slots_of(base["type"], base.get("subType")) and need <= level
                    and ctx._base_ok(base) and rules.normal_base_ok(base) and not crafted_base_unpriced(base["name"], ctx.ssf)):
                plain.setdefault((base["type"], base.get("subType")), []).append(ItemOption(
                    base["name"], base["name"], base["type"], base.get("subType"), normal_item(base), False, 0.0, "found", need))
        found = [o for (kind, _), row in plain.items() for o in sorted(row, key=lambda o: -o.level)[
            :BASES_PER_SUBTYPE if kind in SLOTS or kind == "Shield" else PLAIN_WEAPONS]]
        found += [o for kind in sorted(kinds) for o in ctx.item_options.get(kind, []) if o.unique and o.level <= level
                  and slot in squire_items.slots_of(o.type, o.sub_type)]
        store[key] = [o for o in found if not (one_hand and two_handed(ctx, o))]
    return store[key]


# What he already has --------------------------------------------------------------------------------------------------

def owned(gear) -> dict[str, ItemOption]:
    """The items the user says he wears, free and kept."""
    from builder.search.gear import OWNED

    return {r.slot: ItemOption(r.name, r.base, r.type, r.sub_type, r.text, r.unique, 0.0, OWNED, r.level,
                               rare=r.rarity in ("RARE", "MAGIC"))
            for r in getattr(gear.ctx.compiled, "squire_owned", None) or []}


def kept(gear) -> dict[str, ItemOption]:
    """What the earlier result this run goes on from gave him, at its price there."""
    origin = getattr(getattr(gear.ctx, "request", None), "origin", None)
    found = {}
    for slot, item in (getattr(origin, "squire_items", None) or {}).items():
        if slot not in SLOTS or not item.get("raw"):
            continue
        label = str(item.get("confidence") or "")
        found[slot] = ItemOption(
            item.get("name") or item.get("base") or "", item.get("base") or "", item.get("type") or "", item.get("sub_type"),
            item["raw"], bool(item.get("unique")), None if gear.ctx.ssf else float(item.get("price") or 0.0),
            label if label.startswith((KEPT, "owned")) else f"{KEPT} ({label})" if label else KEPT, int(item.get("level") or 0),
            rare=bool(item.get("rare")), affixes=tuple(item.get("affixes") or ()), runes=tuple(item.get("runes") or ()))
    return found


def setup(gear) -> None:
    """Put on him what he has, at the start of a build that holds him: the user's own word first; and a plain white weapon
    when he would stand there with empty hands (his gear round buys the real one)."""
    build = gear.build
    if not hasattr(build, "squire_gear") or not hasattr(build, "groups") or squire_group(build.groups()) is None:
        return
    for slot, option in {**kept(gear), **owned(gear)}.items():
        if slot not in build.squire_gear:
            build.set_squire_gear(slot, option)
    if build.squire_gear.get(WEAPON) or copy_of_yours(build):
        return
    other = build.squire_gear.get(SHIELD_SLOT)
    plain = [o for o in plain_weapons(gear.ctx, weapon_types(his_skills(build.groups()), gear.ctx.gems)).values()
             if other is None or other.type in second_hand(gear.ctx, o, build.squire_gear)]
    if plain:
        build.set_squire_gear(WEAPON, max(plain, key=lambda o: (o.level, o.name)))


# His gear round -------------------------------------------------------------------------------------------------------

def held_price(gear, slot: str) -> float:
    """What the slot costs now: his item, or the second copy of your weapon."""
    build = gear.build
    held = build.squire_gear.get(slot)
    if held is not None:
        return held.price or 0.0
    return build.squire_weapon_price(build.groups()) if slot == WEAPON and hasattr(build, "squire_weapon_price") else 0.0


def first_share(gear) -> float:
    """How much of a gear round's time his gear gets before your own slots: FIRST_SHARE of it times his share of the build's
    damage; 0 without him. (Real run POE2T38419: his round stood behind your slots on the same clock, which they use up, so an
    ordinary search never reached it, on a build whose damage is 96% his.)"""
    from builder.search.models import entry_count, number

    build = gear.build
    if squire_group(build.groups()) is None:
        return 0.0
    dealt = [(number(e.get("dps")) * entry_count(e.get("count")), squire_items.GEM in (e.get("name"), e.get("source")))
             for e in build.call("stats", fields=["SkillDPS"]).get("SkillDPS") or []]
    total = sum(d for d, _ in dealt)
    return FIRST_SHARE * sum(d for d, his in dealt if his) / total if total > 0 else 0.0


def finish(gear, clamp) -> float | None:
    """The finish's own step for his gear (inner.finalize_task): the seconds it took, or None when there was nothing to do.
    Only while some of his slots were never looked through (a short or crowded run: POE2T38420 screened, probed its starts and
    finished without one gear round, 15,712 where his gear is worth x20 and more), and for as long as his share of the damage
    earns: FINISH_SECONDS of it inside the run's hard end (`clamp`), FINISH_LEAST even past it, as the other steps a finish is
    never without. The share is measured again after each round: with a plain weapon he deals half of what he deals with a real
    one (POE2T38421: 45 s, the weapon alone, on a build that was 95% his by then)."""
    build = getattr(gear, "build", None)
    if not hasattr(build, "squire_gear"):
        return None
    start = end = clock.now()
    for _ in ROUND_SLOTS:
        weapon = build.squire_gear.get(WEAPON) or copy_of_yours(build)
        left = {s for s in ROUND_SLOTS if s not in owned(gear)
                and not (s == SHIELD_SLOT and not second_hand(gear.ctx, weapon, build.squire_gear))} - barred(build.squire_gear)
        if judged(build) >= left:
            break
        share, before = first_share(gear) / FIRST_SHARE, end
        end = max(start + FINISH_LEAST * share, clamp(start + FINISH_SECONDS * share))
        if share <= 0 or end <= max(before, clock.now()) + 1.0:
            break
        gear.squire_gear_round(end)
    return clock.now() - start if end > start else None


def judged(build) -> set[str]:
    """His slots the search has looked through to the end (Search.state carries it): an empty one of them is a free choice."""
    return build.__dict__.setdefault("squire_judged", set())


def round_(gear, deadline: float) -> bool:
    """Choose his gear, slot by slot (his weapon first: his skills need it). A slot is tried again only when his gems, his
    weapon or the money left changed. Without him in the build his items come off (they'd cost, and score nothing)."""
    build = gear.build
    if squire_group(build.groups()) is None:
        for slot in list(build.squire_gear):
            build.set_squire_gear(slot, None)
        return False
    his = owned(gear)
    improved = False
    for slot, option in his.items():
        if slot not in build.squire_gear:
            build.set_squire_gear(slot, option)
            improved = True
    tried = gear.__dict__.setdefault("_squire_tried", {})
    before, worn, spent = getattr(build, "score", 0.0), dict(build.squire_gear), build.spent()
    changed = False
    for slot in ROUND_SLOTS:
        if clock.now() > deadline:
            break
        if slot in his:
            continue
        if slot in barred(build.squire_gear):
            if build.squire_gear.get(slot):
                build.set_squire_gear(slot, None)
            continue
        if slot == SHIELD_SLOT:
            fits = second_hand(gear.ctx, build.squire_gear.get(WEAPON) or copy_of_yours(build), build.squire_gear)
            if (held := build.squire_gear.get(slot)) is not None and held.type not in fits:
                build.set_squire_gear(slot, None)
            if not fits:
                continue
        now = state_of(gear, slot)
        if tried.get(slot) == now:
            continue
        bought = one_slot(gear, slot, deadline)
        changed = changed or bought
        if bought and slot == WEAPON:  # (his skills at their own pace, his Rage: models that read his weapon; his other
            gear.settle()  # pieces are judged on what he really does with it)
        if clock.now() <= deadline:  # (cut short: tried again)
            tried[slot] = state_of(gear, slot)
            judged(build).add(slot)
    if clock.now() <= deadline and tried.get("pairs") != (now := state_of(gear, None)):
        pair = carrier_trials(gear, deadline, his) | two_weapons(gear, deadline, his)
        changed = changed or bool(pair)
        if pair:  # (his other pieces were chosen without it: judged again in the next round)
            for slot in set(tried) - pair:
                tried.pop(slot)
        if clock.now() <= deadline:
            tried["pairs"] = now
    if changed:
        gear.settle()
        if spent <= gear.ctx.budget + GAIN and (  # (over the budget before: what he has now is what the money pays for)
                gear.lam * (build.spent() - spent) > getattr(build, "score", 0.0) - before + GAIN):  # (the what-ifs promised more
            for slot in SLOTS:  # than the settled build gives: as he was)
                if build.squire_gear.get(slot) is not worn.get(slot):
                    build.set_squire_gear(slot, worn.get(slot))
            gear.settle()
            return improved
    return improved or changed


def carrier_trials(gear, deadline: float, his: dict) -> set[str]:
    """Each item that carries a bonus over (CARRIES) put on him for real, his other slots' uniques judged beside it, and the
    lot kept when the settled build scores more after its price. The slots it changed (empty: none)."""
    build = gear.build
    changed: set[str] = set()
    for slot in ROUND_SLOTS:
        if slot in his or slot == WEAPON:
            continue
        for carrier in [o for o in options_for(gear, slot) if o.unique and CARRIES.search(o.raw)]:
            held = build.squire_gear.get(slot)
            if clock.now() > deadline or (held is not None and held.name == carrier.name) or (
                    (carrier.price or 0.0) > gear_left(gear, slot) + GAIN):
                continue
            gear.settle()
            worn, worth = dict(build.squire_gear), build.score - gear.lam * build.spent()
            build.set_squire_gear(slot, carrier)
            for other in ROUND_SLOTS:
                if other in his or other in (slot, WEAPON, SHIELD_SLOT) or clock.now() > deadline:
                    continue
                now, left = build.squire_gear.get(other), gear_left(gear, other)
                trials = [o for o in options_for(gear, other)
                          if o.unique and (o.price or 0.0) <= left + GAIN and feeds(carrier, o)]
                if not trials:
                    continue
                scored = [s for s, _ in build.squire_gear_deltas(other, [now.raw if now else None] + [o.raw for o in trials])]
                value, best = max((s - gear.lam * (o.price or 0.0), -i) for i, (s, o) in enumerate(zip(scored[1:], trials)))
                if value > scored[0] - gear.lam * ((now.price or 0.0) if now else 0.0) + GAIN:
                    build.set_squire_gear(other, trials[-best])
            gear.settle()
            if build.score - gear.lam * build.spent() > worth + GAIN:
                changed |= {s for s in SLOTS if build.squire_gear.get(s) is not worn.get(s)}
                continue
            for s in SLOTS:
                if build.squire_gear.get(s) is not worn.get(s):
                    build.set_squire_gear(s, worn.get(s))
            gear.settle()
    return changed


def two_weapons(gear, deadline: float, his: dict) -> set[str]:
    """(FIX1, U311) A weapon in each of his hands, put on him for real and kept when the settled build scores more after its price:
    - with each item that gives him Giant's Blood (gives_giants) a second two-handed axe, mace or sword beside his own, which is
      looked for again if it is none of those;
    - where he holds a two-hander and his skills can use one-handed ones: the best of those, and one beside it.
    The slots it changed (empty: none). What you say he wears stays."""
    build, ctx = gear.build, gear.ctx
    if WEAPON in his or SHIELD_SLOT in his or not hasattr(ctx.data, "tree"):
        return set()
    usable = weapon_types(his_skills(build.groups()), ctx.gems)
    plans: list[tuple[str | None, ItemOption | None, frozenset[str]]] = []
    if (big := frozenset(usable & squire_items.GIANTS)) and not giants_blood(ctx, build.squire_gear):
        plans += [(slot, o, big) for slot in ROUND_SLOTS if slot not in his and slot not in (WEAPON, SHIELD_SLOT)
                  for o in options_for(gear, slot) if gives_giants(ctx, o)]
    small = frozenset(k for k in usable - squire_items.TWO_HANDED if k != "Spear")
    if small and two_handed(ctx, build.squire_gear.get(WEAPON) or copy_of_yours(build)):
        plans.append((None, None, small))
    changed: set[str] = set()
    for slot, source, kinds in plans:
        if clock.now() > deadline or (source is not None and (source.price or 0.0) > gear_left(gear, slot) + GAIN):
            continue
        gear.settle()
        worn, worth = dict(build.squire_gear), build.score - gear.lam * build.spent()
        gear._squire_kinds = kinds  # (options_for: weapons of these classes alone, in both hands)
        try:
            if source is not None:
                build.set_squire_gear(slot, source)
            if (held := build.squire_gear.get(WEAPON) or copy_of_yours(build)) is None or held.type not in kinds:
                one_slot(gear, WEAPON, deadline, anew=True)
            held = build.squire_gear.get(WEAPON) or copy_of_yours(build)
            if held is not None and held.type in kinds and second_hand(ctx, held, build.squire_gear) & kinds:
                one_slot(gear, SHIELD_SLOT, deadline, anew=build.squire_gear.get(SHIELD_SLOT) is not None)
        finally:
            gear._squire_kinds = None
        gear.settle()
        second = build.squire_gear.get(SHIELD_SLOT)
        if second is not None and second.type in kinds and build.score - gear.lam * build.spent() > worth + GAIN:
            changed |= {s for s in SLOTS if build.squire_gear.get(s) is not worn.get(s)}
            continue
        for s in SLOTS:
            if build.squire_gear.get(s) is not worn.get(s):
                build.set_squire_gear(s, worn.get(s))
        gear.settle()
    return changed


def state_of(gear, slot: str | None) -> tuple:
    """What decides his best item for a slot: his gems, his weapon (or the copy), whether both hands take a two-hander, and the
    money, in steps of a tenth."""
    build = gear.build
    group = squire_group(build.groups()) or {"gems": []}
    weapon = build.squire_gear.get(WEAPON) or copy_of_yours(build)
    left = gear_left(gear, slot or WEAPON)
    return (tuple((g["name"], g.get("level")) for g in group["gems"]), weapon.raw if weapon and slot != WEAPON else None,
            slot in (WEAPON, SHIELD_SLOT) and giants_blood(gear.ctx, build.squire_gear),
            left if math.isinf(left) else round(math.log1p(left) * 10))


def gear_left(gear, slot: str) -> float:
    """Divines one of his slots may spend (Gear.left_for, as its what-ifs read it)."""
    return max(0.0, gear.ctx.budget - gear.build.spent() + held_price(gear, slot))


def twin(gear, slot: str) -> list[ItemOption]:
    """(FIX1, U311) For his other hand: a second weapon like the one he holds, at its price (a rare's twin is as dear as itself;
    an item of yours or of an earlier result that costs nothing is there once: no twin)."""
    held = gear.build.squire_gear.get(WEAPON) if slot == SHIELD_SLOT else None
    if held is None or held.type not in {o.type for o in gear.options(slot)} or not (held.unique or held.rare) or not (
            held.price or gear.ctx.ssf) or str(held.confidence).startswith("owned"):
        return []
    return [held]


def one_slot(gear, slot: str, deadline: float, anew: bool = False) -> bool:
    """The best item for `slot`, put on him when it beats what he has. `anew`: whatever he has there makes way (two_weapons)."""
    build = gear.build
    held, cost = build.squire_gear.get(slot), held_price(gear, slot)
    gear._squire_slot = slot  # (Gear.options / deltas / left_for / restriction / socketed read HIS slot while it is set)
    try:
        rare = gear._build_rare(slot, deadline)
        if rare is not None and hasattr(gear, "runes"):
            rare = gear.socketed(slot, rare, deadline)
        left = gear.left_for(slot)
        late = clock.now() > deadline  # (out of time: the rare it just built is still compared, two what-ifs)
        trials = [] if late else [o for o in gear.options(slot)
                                  if (o.unique or squire_items.weapon_kind(o.type, o.sub_type)) and (o.price or 0.0) <= left + GAIN]
        trials += [o for o in twin(gear, slot) if (o.price or 0.0) <= left + GAIN]
        trials += [rare] if rare is not None and (rare.price or 0.0) <= left + GAIN else []
        if not trials:
            return False
        scored = [s for s, _ in build.squire_gear_deltas(slot, [held.raw if held else None] + [o.raw for o in trials])]
        value, best = max(((s - gear.lam * (o.price or 0.0), -i) for i, (s, o) in enumerate(zip(scored[1:], trials))))
        option = trials[-best]
        if option.unique and hasattr(gear, "runes") and clock.now() <= deadline:  # (its sockets too)
            filled = gear.socketed(slot, option, deadline)
            if filled is not option:
                again = build.squire_gear_deltas(slot, [filled.raw])[0][0] - gear.lam * (filled.price or 0.0)
                value, option = (again, filled) if again > value else (value, option)
    finally:
        gear._squire_slot = None
    if not anew and value <= scored[0] - gear.lam * cost + GAIN and cost <= left + GAIN:  # (A67-610: a copy of your weapon the money
        return False  # doesn't cover makes way for the best one it does)
    build.set_squire_gear(slot, named(option))
    return True


def named(option: ItemOption) -> ItemOption:
    import dataclasses

    return option if option.unique or not option.rare or option.name.startswith("Squire's ") else dataclasses.replace(
        option, name=f"Squire's {option.name}")


# A weapon to start with ------------------------------------------------------------------------------------------------

def arm(gems, companion: str, deadline: float) -> bool:
    """Before his skills are chosen (GemRounds.spirit_vessel_round): a plain white weapon in his hand, when he has none and
    yours is none he may wield, so the skills are judged at all. The class whose best skill scores most (PoB's what-if);
    his gear round buys the real one. True when it put one on him (the round takes it off again if no skill pays)."""
    build, ctx = gems.build, gems.ctx
    if companion != squire_items.GEM or not hasattr(build, "squire_gear") or build.squire_gear.get(WEAPON):
        return False
    from builder.search import missing9, models

    if copy_of_yours(build) and missing9.squire_copy(build) <= gems.budget_left() + GAIN:
        return False  # (A67-610: a copy your money doesn't pay for is none)

    group = next((g for g in build.groups() if any(x["name"] == companion for x in g["gems"])), None)
    if group is None:
        return False
    has = [g["name"] for g in group["gems"] if not g["support"] and g["name"] != companion]
    plain = plain_weapons(ctx, weapon_types(has, ctx.gems))
    present = {g["name"] for grp in build.groups() for g in grp["gems"]}
    left, usage = gems.budget_left(), gems.usage_stats()
    best: tuple[float, str] | None = None
    for kind in sorted(plain):
        if clock.now() > deadline:
            break
        build.set_squire_gear(WEAPON, plain[kind])
        score = build.score
        if not has:
            skills = [n for n, gem in ctx.gems.items() if not gem["support"] and n not in present
                      and kind in (gem.get("weaponTypes") or []) and models.companion_uses(companion, gem)
                      and gems._offered(n, left, usage)]
            if not skills:
                continue
            at = next((i for i, g in enumerate(group["gems"]) if g["support"]), len(group["gems"])) + 1
            score = max(s for s, _ in build.gem_deltas([{"group": group["index"], "slot": at, "gem": n} for n in skills]))
        if best is None or score > best[0]:
            best = (score, kind)
    build.set_squire_gear(WEAPON, plain[best[1]] if best else None)
    return best is not None


# The result ------------------------------------------------------------------------------------------------------------

def describe(build, data=None) -> dict[str, dict]:
    """The result's `squire_gear`: his slot -> the item, its text kept (`raw`: a Continue puts it on him again) and its card;
    a second copy of your weapon, when that is what he holds, as `copy_of_yours`."""
    worn = dict(getattr(build, "squire_gear", None) or {})
    copied = copy_of_yours(build) if hasattr(build, "groups") and squire_group(build.groups()) is not None else None
    out = {}
    for slot, option in {**worn, **({WEAPON: copied} if copied is not None else {})}.items():
        entry = {**option.describe(), "sub_type": option.sub_type, "level": option.level, "raw": option.raw}
        if copied is not None and slot == WEAPON:
            entry["copy_of_yours"] = True
        if data is not None and (card := card_of(option.raw, data)) is not None:
            entry["card"] = card
        out[slot] = entry
    return {slot: out[slot] for slot in SLOTS if slot in out}


def card_of(raw: str, data) -> dict | None:
    from builder.request.itemtext import parse

    try:
        parsed = parse(raw, data)
        return None if parsed.error else parsed.card()
    except Exception:  # noqa: BLE001 (a card is a picture of the item: the entry's own words stay)
        return None


# (FIX2, U339) The keystone's own words: "Triple Attribute requirements of Martial Weapons". Whether it holds for him: UNVERIFIED.
GIANT_ASKS = (" With Giant's Blood from an item of his, each of his weapons probably asks for three times the Attributes it shows "
              "(the keystone's words; not proven for him).")


def panel(build, request=None) -> dict | None:
    """The result's `squire` (null without him): his skills and supports, where his items go, the slots left free, what is
    missing, and (`pasted`) that a pasted build came without his gear: its own number was too low, and what he wears here is
    the search's choice."""
    unsaid = bool(getattr(request, "seed_code", None)) and not squire_items.given(request)
    groups = build.groups() if hasattr(build, "groups") else []
    group = squire_group(groups)
    if group is None:
        return None
    worn = getattr(build, "squire_gear", None) or {}
    copied = copy_of_yours(build)
    empty = [s for s in ROUND_SLOTS if s not in worn and not (s == WEAPON and copied is not None)
             and not (s == SHIELD_SLOT and (worn.get(WEAPON) or copied) is not None)]
    free = [s for s in empty if s in judged(build)]
    weapon, note = worn.get(WEAPON), None
    if weapon is not None and not (weapon.unique or weapon.rare) and weapon.confidence == "found":
        note = PLAIN_BEST if WEAPON in judged(build) else PLAIN_ONLY
    if not worn:
        note = squire_items.MISSING if unsaid else COPY_ONLY if copied is not None else NONE_FOUND
    return {"skills": his_skills(groups), "supports": [g["name"] for g in group["gems"] if g["support"] and g.get("enabled", True)],
            "where": WHERE, "free_slots": free, "untried": [s for s in empty if s not in free], "note": note, "pasted": PASTED if unsaid and worn else None,
            "check": "He is one level lower than you. His Attributes must probably meet each item's requirements (not proven): "
                     "his panel shows them before you buy." + (GIANT_ASKS if giants_blood(getattr(build, "ctx", None), worn) else "")}
