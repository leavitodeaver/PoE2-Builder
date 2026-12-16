"""(ITEMS19) Uniques that roll a few lines from a pool: the search chooses the lines for the build.

PoB writes such a unique as one variant per pool line with a few selections fixed (Selected Variant + Alt Variants), so
every build was offered that one copy. Here (POOLS_10) the plain offer is the item with its kept variants only (no pool
line) and trial() (gear.GearSearch.gear_round's hook, full rounds, after the Cultivation trial) scores every pool line
alone on that bare item in ONE what-if batch, keeps the best `count` that gain (two lines sharing a wording never
together: an UNVERIFIED rule, the cautious side; no live listing fetched shows one), and offers that copy when it beats
the slot's item after its price. Price (rolled_price, AUDIT98 A67-364): the roll's own recorded trade price, else the
feed's any-roll price labelled "estimate (LOW)" and UNKNOWN for this roll, as the jewel lane's chosen versions.
Under POE2_RULES=0.5, or POE2_POOL_UNIQUES=0: nothing changes (PoB's fixed copy).

Grip of Kulemak (Abyssal Signet). PoB (Data/Uniques/Special/Generated.lua) fixes variants 1-4 (double Power, Hindered,
Abyssal Wasting magnitude, Infinite Duration). 1.0's game data (27404403 Mods) has the same 92 PassageUnique* rows
(Amanamu / Kurgal / Ulaman; 11 hybrids of two lines), no spawn weights. Live (trade, Conquerors of Wraeclast, 16 Dec
~06:15, scratch/items19/tradegrip*.py): 20 listings fetched (the 10 dearest + 10 from the middle): 17 carry EXACTLY FOUR
pool mods (a hybrid counts once; lords mixed on one ring), 3 carry none (checked: scratch/items19/gripcount.py maps
every live line onto the 92 mods, all matched); every listing carries "(20-30)% reduced Presence Area of Effect" /
"(20-30)% reduced Light Radius", which PoB's text lacks (items10.UNIQUE_TEXT_10's added lines). Pool: every
PassageUnique mod but "Amanamu Reduced Movement Penalty" (0.4.0 notes line 619 "can no longer roll reduced Movement Speed
Penalty"; live trade: 0 Grips with the stat). "Abyssal Wasting you inflict has Infinite Duration" IS in the pool: 1,795
live Grips carry it (trade count search; 3 fetched show it), although poe.ninja's line list omits it (that list is
incomplete: it also lacks the live Rage and Blinded lines).

Morior Invictus (Grand Regalia). PoB fixes Spirit, Life and Mana per Socket filled (Selected Alt Variant 3 / 6 / 9) with
the current defences line (variant "Current"). Live (trade, 16 Dec ~07:30, scratch/items19/tradepools.py): 10 listings
fetched (5 dearest + 5 middle), each with EXACTLY THREE per-socket lines; 1,581 of 2,403 listings have no Spirit line
(trade count search), so Spirit is a pool line, not a fixed one. Its 14 per-socket game mods share ONE family (3981)
although three stand on one item: a unique's lines don't follow the one-per-family rule here (checked: the 10 fetched
listings). Pool: the ten current lines poe.ninja lists as optional (Conquerors 13 Dec, 54 listings), PoB's
non-"(Pre ...)" variants; the four older game rows (% Life / % Mana / Rarity / % Attributes, PoB's "Pre 0.2.0") are on no
live listing. Its Runemastered copy (base_variants) is offered bare (no per-socket line: an UNDERCOUNT, the cautious side;
the trial upgrades the plain copy only).

The Unborn Lich (Ravenous Staff). PoB's text selects FOUR of its six desecrated pairs (Selected Variant 7 and Alt Variants
8-10: Elemental Damage + Ailment Duration, Spirit + Spirit Reservation Efficiency, Chaos Damage + Curse Chaos Resistance,
Spell Physical Damage + Pin Buildup) at once. Live (trade, 16 Dec ~08:05, scratch/items19/tradepools2.py: 10 listings of
10,000, 5 dearest + 5 middle): each carries the "(60-80)% increased Desecrated Modifier magnitudes" line, EXACTLY ONE of
the six pairs, and two other desecrated lines from the ordinary Abyss staff rows (Domain 28 AbyssModStaff* /
AbyssModFocus*: Gain % of Damage as Extra Chaos, Spell Projectiles, Archon, Puppet Master stacks, Spell Mana Cost
Converted to Life, ...). So PoB's fixed copy holds three pairs too many (an OVERCOUNT: e.g. both (100-160)% Chaos Damage
and (100-160)% Elemental Damage, before the x1.6-1.8 magnitudes). Pool: one pair, chosen per build. The two Abyss staff
mods are NOT offered (an UNDERCOUNT, named; FOR the desecrated owner: the Lich's rows are the bone pool's staff rows).
(ITEMS20) Now offered: EXTRA_10 gives the Lich a second pool, the bone route's lord rows a Ravenous Staff rolls
(ctx.data.mods["Desecrated"], PoB's ModVeiled under the 1.0 rules, route "bone", the first of the row's weightKey tags the
base carries weighing > 0: 14 rows, Amanamu / Kurgal / Ulaman, 2 prefixes and 2-3 suffixes each), of which the trial
keeps the best TWO that gain, beside the one pair. Every extra line of the 10 fetched listings is one of those 14 rows
(checked: scratch/items19/tradepools2.json against scratch/items20/staffrows.py's list); 2 of the 10 carry two
suffixes, so "one prefix + one suffix" is not the rule: any two. Each line is written "{desecrated}" so PoB's Item.lua
raises it by the magnitudes line as it does the pair (modMagnitudeMods, Item.lua 1649 on a "Crafted: true" item; COV83's
probe POE2T17414: ITEMS19's "PoB counts the pairs at x1" was wrong). Like the pair and Grip's lines, each is scored
alone on the bare staff and the best two summed (no pair-and-extra interaction scored together). Price: the chosen
roll's (rolled_price, LOW / UNKNOWN for this roll).
"""
from __future__ import annotations

import dataclasses
import os
import re
import time
from dataclasses import dataclass
from functools import lru_cache

from builder import clock, rules10
from builder.search.radius import compact, variants_of

GRIP = "Grip of Kulemak"
MORIOR = "Morior Invictus"
LICH = "The Unborn Lich"
MAGEBLOOD = "Mageblood"
ATZIRI = "Atziri's Splendour"


@dataclass(frozen=True)
class Pool:
    count: int  # pool lines one item carries
    keep: tuple[str, ...] = ()  # variants every copy keeps (PoB's names)
    only: tuple[str, ...] = ()  # the pool's variants (PoB's names); empty: every usable variant not kept or excluded
    excluded: frozenset = frozenset()


POOLS_10 = {
    GRIP: Pool(4, excluded=frozenset({"Amanamu Reduced Movement Penalty"})),  # (17 of 20 live: four; 3 none)
    MORIOR: Pool(3, keep=("Current",), only=(  # (10 of 10 live: three)
        "Spirit", "Life", "Mana", "Global Defences", "All Resistances", "Attributes", "Chaos Resistance",
        "Stun Threshold", "Life Regeneration", "Reduced Crit Damage")),
    # (10 of 10 live: ONE of PoB's six pairs, plus two ordinary Abyss staff desecrated mods, not offered here)
    LICH: Pool(1, only=("Elemental Damage and Ailment Duration", "Spirit and Spirit Reservation Efficiency",
                        "Chaos Damage and Curse", "Spell Physical Damage and Bleed Chance", "Chaos Damage and Explode",
                        "Unholy Might")),
}
# Uniques rolling ONE of a few variants, PoB's text selecting one (Selected Variant): the plain offer keeps PoB's choice,
# one_of_copies offers each other variant (context.item_options), each priced by one_of_price (AUDIT99 A67-375: its own
# recorded trade price, else the feed's any-variant price labelled "estimate (LOW)", UNKNOWN for this variant). One line
# per item, as PoB's text has it (one Selected Variant line; UNVERIFIED on live items: no per-item trade fetch yet); before
# this the search saw PoB's default only (an UNDERCOUNT where another variant suits the build). Live (poe.ninja Conquerors 13 Dec, optional lines): Cursecarver's five "+4 to Level of
# <curse> Skills" (1,034 listings), Rite of Passage's nine Spirits (86), The Vertex's two "no Attribute Requirements"
# lines (63), Darkness Enthroned's "as though it was" Shield / Gloves / Boots (1,385; the Helmet and Body Armour ones,
# PoB's variants 1-2, are on no poe.ninja line: offered, UNVERIFIED, poe.ninja's lists are not complete pools: Grip above).
ONE_OF_10 = {
    "Cursecarver": ("Elemental Weakness", "Vulnerability", "Despair", "Enfeeble", "Temporal Chains"),
    "Rite of Passage": ("Owl", "Serpent", "Primate", "Bear", "Boar", "Ox", "Wolf", "Stag", "Cat"),
    "The Vertex": ("Equipment", "Skill Gems"),
    "Darkness Enthroned": ("Helmet", "Body Armour", "Gloves", "Boots", "Shield"),
}
# (AUDIT99 A67-375) variants no live listing was seen for: offered only once a Trade search has priced them as listed
ONE_OF_UNSEEN_10 = {"Darkness Enthroned": frozenset({"Helmet", "Body Armour"})}
ONE_OF_LABEL = "Variant"
# (ITEMS20) a second pool: (the base whose Desecrated bone rows it rolls, lines per item), see the Lich above
EXTRA_10 = {LICH: ("Ravenous Staff", 2)}
EXTRA_LABEL = "Abyss"
# (ITEMS20) Uniques whose pool lines PoB counts from the SELECTIONS (Variant / Alt Variants), the same variant allowed in
# more than one ("Allow Duplicate Variants: true"; Item.lua GetModLineVariantCount, Mageblood's "per duplicate Mage's
# Legacy" reads the count): name -> selections per item. The copy is PoB's own text with the selections changed
# (radius.with_variants), never repeated lines (PoB would count a written-out duplicate once). See _trial_select.
# Live (trade 16 Dec ~08:53, scratch/items20/tradepools20.json: 10 of 499 fetched): every Mageblood carries four Legacies
# and the per-duplicate line; 6 of 10 repeat a Legacy (one Sulphur x3; one Silver x2 + Sulphur x2).
SELECT_POOLS_10 = {MAGEBLOOD: 4}
SELECT_ROUNDS = 4  # one-slot swap rounds after the best "all one variant" start
# (ITEMS20) Uniques whose text picks ONE variant per {group:N} ("Selected Variant Group: N=v": Atziri's Splendour's Soul
# Core slot line, group 1, and its defence line, group 2; Item.lua CheckModLineVariant). PoB's text keeps one pair
# (Helmet + Armour/Evasion/Energy Shield); every pair is scored here in one what-if batch (4 x 7 = 28). Before this the
# search saw only PoB's pair (an UNDERCOUNT where another suits the build). Live (same fetch, 10 of 3,036): 9 carry
# one slot line + one defence line (one listing shows no slot line, one came back empty). Their other three lines
# are drawn from a pool too (all res / no Attribute Requirements / Corrupted Gems' life cost / Soul Core effect / flat
# ES or Armour) where PoB fixes three: NOT modelled here (the ITEMS20 report). radius.with_variants can't write these
# (it sets "Selected Variant", which PoB ignores on a grouped item: probe POE2T29314, every choice scored the same).
GROUP_POOLS_10 = frozenset({ATZIRI})
_GROUP_SELECTION = re.compile(r"^Selected Variant Group: (\d+)=(\d+)$")
_TAG = re.compile(r"\{(variant|group):([\d,]+)\}")
LABEL = "Pool lines"


def enabled() -> bool:
    return rules10.on() and os.environ.get("POE2_POOL_UNIQUES", "1") != "0"


def is_pool_unique(name: str) -> bool:
    return name in POOLS_10


def _kept(name: str, raw: str) -> tuple[int, ...] | None:
    """The kept variants' indices, or None when the text isn't as expected (not a variant text, a name missing)."""
    variants = variants_of(raw)
    spec = POOLS_10.get(name)
    if variants is None or spec is None or any(n not in variants.names for n in spec.keep + spec.only):
        return None
    return tuple(variants.names.index(n) + 1 for n in spec.keep)


def plain_raw(name: str, raw: str) -> str:
    """The unique as the plain offer: for a pool unique under 1.0, its kept variants only (no pool line); else `raw`."""
    if not enabled() or not is_pool_unique(name):
        return raw
    keep = _kept(name, raw)
    return raw if keep is None else compact(raw, keep)


def one_of_copies(name: str, raw: str) -> list[dict]:
    """{"version", "raw"} per variant of a one-of unique (ONE_OF_10) other than the one PoB's text selects, under 1.0;
    [] otherwise or where the text isn't as expected (a variant name missing, more than one selection)."""
    from builder.search.radius import with_variants

    if not enabled() or name not in ONE_OF_10:
        return []
    variants = variants_of(raw)
    if variants is None or len(variants.slots) != 1 or any(n not in variants.names for n in ONE_OF_10[name]):
        return []
    out = []
    for label in ONE_OF_10[name]:
        index = variants.names.index(label) + 1
        if index != variants.selected[0]:
            out.append({"version": f"{ONE_OF_LABEL}: {label}", "raw": with_variants(raw, variants, (index,)),
                        "variants": (label,), "unseen": label in ONE_OF_UNSEEN_10.get(name, ())})
    return out


_NUMBER = re.compile(r"[+-]?\(?[\d.]+(?:-[\d.]+)?\)?")


def wording(line: str) -> str:
    return _NUMBER.sub("#", line).strip().lower()


@lru_cache(maxsize=8)
def pool(name: str, raw: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """(variant name, its lines) per pool line a real item can roll; a line PoB writes over two rows (the second starting
    with a space) is kept as its two rows, as PoB's text has them."""
    keep = _kept(name, raw)
    if keep is None:
        return ()
    variants, spec = variants_of(raw), POOLS_10[name]
    names = spec.only or tuple(variants.names[i - 1] for i in variants.usable)
    return tuple((n, variants.lines[variants.names.index(n)]) for n in names
                 if n not in spec.keep and n not in spec.excluded and variants.lines[variants.names.index(n)])


def extra_pool(ctx, name: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """(ITEMS20) EXTRA_10's second pool of `name`: ("Abyss <lord>: <group>", ("{desecrated}<line>", ...)) per bone-route
    Desecrated row its base rolls; () when it has none, or the context lacks the base or the rows."""
    spec = EXTRA_10.get(name)
    if spec is None or not enabled():
        return ()
    cache = ctx.__dict__.setdefault("_pool_extra", {})
    if name in cache:
        return cache[name]
    from builder.search import desecrated, items10
    from builder.search.rares import pool_tags

    base = (getattr(ctx, "bases_by_name", None) or {}).get(spec[0])
    rows = (getattr(getattr(ctx, "data", None), "mods", None) or {}).get("Desecrated") or []
    out = []
    if base is not None:
        tags = pool_tags(base)
        for mod in items10.mods_10(rows):
            if mod.get("type") not in ("Prefix", "Suffix") or desecrated.route_of(mod) != "bone":
                continue
            weight = next((v for t, v in zip(mod.get("weightKey") or [], mod.get("weightVal") or []) if t in tags), 0)
            lines = tuple("{desecrated}" + str(mod[k]) for k in sorted((k for k in mod if str(k).isdigit()), key=int))
            if weight > 0 and lines:
                out.append((f"{EXTRA_LABEL} {desecrated.lord(mod)}: {mod.get('group')}", lines))
    cache[name] = tuple(out)
    return cache[name]


def _words(lines: tuple[str, ...]) -> set[str]:
    return {wording(line) for line in lines if not line.startswith(" ")}


def with_lines(bare: str, chosen: list[tuple[str, tuple[str, ...]]]) -> str:
    return bare.rstrip("\n") + "\n" + "\n".join(line for _, lines in chosen for line in lines)


def pick(gains: list[tuple[float, str, tuple[str, ...]]], count: int,
         seen: set[str] | None = None) -> list[tuple[str, tuple[str, ...]]]:
    """The best `count` lines that gain, best first, none sharing a line's wording with one already taken (or with
    `seen`: the wordings another pool's lines took)."""
    taken: list[tuple[str, tuple[str, ...]]] = []
    seen = set(seen or ())
    for gain, name, lines in sorted(gains, key=lambda g: -g[0]):
        if len(taken) >= count or gain <= 0:
            break
        words = _words(lines)
        if words & seen:
            continue
        taken.append((name, lines))
        seen |= words
    return taken


def trial(gear, slot: str, target, deadline: float):
    """A pool unique with the lines the build wants, in place of the slot's item when it beats it after its price."""
    if not enabled() or target is None:
        return target
    best = target
    for plain in [o for o in gear.options(slot) if o.unique and not o.version
                  and (is_pool_unique(o.name) or o.name in SELECT_POOLS_10 or o.name in GROUP_POOLS_10)]:
        if clock.now() > deadline:
            break
        if plain.name in SELECT_POOLS_10:
            best = _trial_select(gear, slot, best, plain, deadline)
        elif plain.name in GROUP_POOLS_10:
            best = _trial_groups(gear, slot, best, plain, deadline)
        else:
            best = _trial_one(gear, slot, best, plain, deadline)
    return best


def rolled_price(ctx, option, feed: float | None):
    """(AUDIT98 A67-364; as jewels.Jewels.rolled_price) The chosen roll's price: its own trade price when a Trade click
    or the version job recorded one (unique_versions, per name and chosen lines), plus the runes the trial socketed; else
    the feed's any-roll price, labelled "estimate (LOW)" with a note that this roll's price is UNKNOWN (no flat premium:
    no data gives one). SSF: as it is."""
    from builder.data import unique_versions

    if getattr(ctx, "ssf", False) or option.price is None:
        return option
    runes = option.price - (feed or 0.0)  # (what gear.socketed added)
    priced = unique_versions.lookup(getattr(ctx, "unique_versions", None), option.name, option.variants)
    if priced is not None and priced.get("listed") and priced.get("price") is not None:
        day = time.strftime("%Y-%m-%d", time.localtime(priced["priced_at"]))
        return dataclasses.replace(option, price=priced["price"] + runes, price_note="",
                                   confidence=f"trade, this version ({priced['listed']} listed, {day})")
    return dataclasses.replace(option, confidence="estimate (LOW)", price_note=(
        f"price UNKNOWN for this roll ({', '.join(option.variants)}): the price feed's {feed or 0.0:g} div is any "
        f"{option.name}'s floor, one with these lines may cost far more; the Trade button prices this roll"))


def one_of_price(ctx, option, unseen: bool = False):
    """(AUDIT99 A67-375) A one-of copy's price, as rolled_price; None (not offered) for a variant no live listing was
    seen for (ONE_OF_UNSEEN_10) unless a Trade search recorded it as listed. SSF: as it is."""
    from builder.data import unique_versions

    if getattr(ctx, "ssf", False):
        return option
    priced = unique_versions.lookup(getattr(ctx, "unique_versions", None), option.name, option.variants)
    if unseen and not (priced and priced.get("listed")):
        return None
    return rolled_price(ctx, option, option.price)


def _trial_one(gear, slot: str, target, plain, deadline: float):
    from builder.search.gems import RETRY_MOVE
    from builder.search.state import EPSILON

    tried = gear.__dict__.setdefault("_pool_tried", {})
    key = (slot, plain.name)
    if key in tried and abs(gear.build.score - tried[key]) <= RETRY_MOVE:
        return target
    tried[key] = gear.build.score
    original = next((u["raw"] for u in gear.ctx.data.uniques if u["name"] == plain.name), None)
    mods = pool(plain.name, original) if original else ()
    if not mods:
        return target
    # Its sockets filled first (Morior's lines count per Socket filled: PoB's RunesSocketedIn<slot>), the runes' cost in
    # its price; an item with no socket (Grip) comes back as it was
    feed = plain.price
    socketed = getattr(gear, "socketed", None)
    if socketed is not None:
        plain = socketed(slot, plain, deadline)
    bare = plain.raw
    extra = extra_pool(gear.ctx, plain.name)  # (ITEMS20: the Lich's two Abyss staff rows)
    every = tuple(mods) + extra
    scored = [s for s, _ in gear.deltas(slot, [target.raw, bare] + [with_lines(bare, [m]) for m in every])]
    base, empty = scored[0], scored[1]
    gains = [(s - empty, name, lines) for s, (name, lines) in zip(scored[2:], every)]
    chosen = pick(gains[:len(mods)], POOLS_10[plain.name].count)
    if extra:
        chosen += pick(gains[len(mods):], EXTRA_10[plain.name][1],
                       seen={w for _, lines in chosen for w in _words(lines)})
    if not chosen or clock.now() > deadline:
        return target
    if (plain.price or 0.0) > gear.left_for(slot) + 1e-9:
        return target
    option = rolled_price(gear.ctx, dataclasses.replace(
        plain, raw=with_lines(bare, chosen), version=f"{LABEL}: " + " / ".join(name for name, _ in chosen),
        variants=tuple(name for name, _ in chosen)), feed)
    (score, _), = gear.deltas(slot, [option.raw])
    if gear.adjusted(score, option) > gear.adjusted(base, target) + EPSILON:
        return option
    return target


def select_text(name: str, raw: str):
    """(variants, writer) for a SELECT_POOLS_10 unique's text, or None when it isn't as expected (no duplicate switch,
    another number of selections)."""
    from builder.search.radius import with_variants

    variants = variants_of(raw)
    want = SELECT_POOLS_10.get(name)
    if variants is None or want is None or len(variants.slots) != want or "Allow Duplicate Variants: true" not in raw:
        return None
    return variants, (lambda choice: with_variants(raw, variants, choice))


def select_label(variants, choice: tuple[int, ...]) -> tuple[str, ...]:
    """The chosen variants' names, a duplicate written once with its count ("Legacy of Ruby x2")."""
    names = variants.label(tuple(sorted(choice)))
    return tuple(f"{n} x{names.count(n)}" if names.count(n) > 1 else n for n in dict.fromkeys(names))


def _trial_select(gear, slot: str, target, plain, deadline: float):
    """(ITEMS20) A SELECT_POOLS_10 unique with the selections the build wants: the best "every selection the same
    variant" start, then one-slot swaps while one gains (SELECT_ROUNDS), each round one what-if batch. A local search:
    a far better mix reached only by changing two selections at once can be missed (an UNDERCOUNT, the cautious side)."""
    from builder.search.gems import RETRY_MOVE
    from builder.search.state import EPSILON

    tried = gear.__dict__.setdefault("_pool_tried", {})
    key = (slot, plain.name)
    if key in tried and abs(gear.build.score - tried[key]) <= RETRY_MOVE:
        return target
    tried[key] = gear.build.score
    found = select_text(plain.name, plain.raw)
    if found is None or (plain.price or 0.0) > gear.left_for(slot) + 1e-9:
        return target
    variants, text = found
    n = len(variants.slots)
    starts = [(i,) * n for i in variants.usable]
    scored = [s for s, _ in gear.deltas(slot, [target.raw] + [text(c) for c in starts])]
    base = scored[0]
    best_score, best = max(zip(scored[1:], starts))
    for _ in range(SELECT_ROUNDS):
        if clock.now() > deadline:
            break
        swaps = sorted({tuple(sorted(best[:at] + (j,) + best[at + 1:])) for at in range(n) for j in variants.usable
                        if j != best[at]})
        if not swaps:
            break
        top_score, top = max(zip((s for s, _ in gear.deltas(slot, [text(c) for c in swaps])), swaps))
        if top_score <= best_score + EPSILON:
            break
        best_score, best = top_score, top
    if tuple(sorted(best)) == tuple(sorted(variants.selected)):
        return target if plain.raw == target.raw else _better(gear, target, base, plain, best_score)
    names = select_label(variants, best)
    option = rolled_price(gear.ctx, dataclasses.replace(plain, raw=text(best), version=f"{LABEL}: " + " / ".join(names),
                                                        variants=names), plain.price)
    return _better(gear, target, base, option, best_score)


def _better(gear, target, base: float, option, score: float):
    from builder.search.state import EPSILON

    return option if gear.adjusted(score, option) > gear.adjusted(base, target) + EPSILON else target


def group_choices(raw: str) -> tuple[dict[int, int], dict[int, tuple[int, ...]], tuple[str, ...]] | None:
    """(the text's selection per group, each group's variants in line order, the variant names) for a grouped unique's
    text, or None when it has no "Selected Variant Group" line or a group has fewer than two variants."""
    lines = raw.split("\n")
    selected = {int(m.group(1)): int(m.group(2)) for line in lines if (m := _GROUP_SELECTION.match(line))}
    names = tuple(line[len("Variant: "):].strip() for line in lines if line.startswith("Variant: "))
    groups: dict[int, list[int]] = {}
    for line in lines:
        tags = {}
        for kind, ids in _TAG.findall(line):
            tags[kind] = [int(i) for i in ids.split(",")]
        for g in tags.get("group", []):
            for v in tags.get("variant", []):
                if v not in groups.setdefault(g, []):
                    groups[g].append(v)
    if not selected or set(selected) != set(groups) or any(len(v) < 2 for v in groups.values()):
        return None
    return selected, {g: tuple(v) for g, v in groups.items()}, names


def with_groups(raw: str, choice: dict[int, int]) -> str:
    """`raw` with each group's selection set to `choice`."""
    out = []
    for line in raw.split("\n"):
        m = _GROUP_SELECTION.match(line)
        out.append(f"Selected Variant Group: {m.group(1)}={choice[int(m.group(1))]}"
                   if m and int(m.group(1)) in choice else line)
    return "\n".join(out)


def _trial_groups(gear, slot: str, target, plain, deadline: float):
    """(ITEMS20) A GROUP_POOLS_10 unique with the pair of group selections the build wants: every combination scored in
    one what-if batch, the best taken when it beats the slot's item after its price (rolled_price: LOW / UNKNOWN for
    this pair unless a Trade search priced it)."""
    from itertools import product

    tried = gear.__dict__.setdefault("_pool_tried", {})
    key = (slot, plain.name)
    from builder.search.gems import RETRY_MOVE

    if key in tried and abs(gear.build.score - tried[key]) <= RETRY_MOVE:
        return target
    tried[key] = gear.build.score
    found = group_choices(plain.raw)
    if found is None or (plain.price or 0.0) > gear.left_for(slot) + 1e-9 or clock.now() > deadline:
        return target
    selected, groups, names = found
    order = sorted(groups)
    combos = [dict(zip(order, c)) for c in product(*(groups[g] for g in order))]
    scored = [s for s, _ in gear.deltas(slot, [target.raw] + [with_groups(plain.raw, c) for c in combos])]
    base = scored[0]
    best_score, at = max((s, i) for i, s in enumerate(scored[1:]))
    best = combos[at]
    if best == selected:
        return target if plain.raw == target.raw else _better(gear, target, base, plain, best_score)
    label = tuple(names[best[g] - 1] for g in order if 0 < best[g] <= len(names))
    option = rolled_price(gear.ctx, dataclasses.replace(plain, raw=with_groups(plain.raw, best),
                                                        version=f"{ONE_OF_LABEL}: " + " / ".join(label),
                                                        variants=label), plain.price)
    return _better(gear, target, base, option, best_score)


# (ITEMS20) Unique jewels whose four selections are two prefixes and two suffixes: Heart of the Well (Diamond; its
# variants are named "Prefix ..." / "Suffix ...", PoB's own text selects two of each: variants 1, 2 / 40, 41). The jewel
# code (jewels.Jewels.version) re-chooses only tree-changing jewels' variants, so the search saw PoB's four lines only
# (a wrong offer: those four, whatever the build). sided_best scores every variant alone in one batch and keeps the best
# of each side. Live (same fetch, 10 of 7,347): 7 carry four lines (two prefixes, two suffixes where the lines are
# PoB's variants), 3 carry five, and some lines are no PoB variant (Critical Hit Chance for Spells, Cast Speed, Critical
# Damage Bonus: PoB's 73 variants are not the whole pool, UNDER, named). Two of each side: the cautious side.
HEART = "Heart of the Well"
SIDED_10 = {HEART: (2, 2)}  # name -> (prefix selections, suffix selections)


def sided_best(name: str, raw: str, score) -> tuple[int, ...] | None:
    """The selections (prefixes first) whose variants score best alone (`score`: texts -> scores, one batch), or None
    when `name` isn't a SIDED_10 unique, the rules are 0.5 or the text isn't as expected."""
    spec = SIDED_10.get(name)
    variants = variants_of(raw) if spec is not None and enabled() else None
    if variants is None or len(variants.slots) != sum(spec):
        return None
    sides = [[i for i in variants.usable if variants.names[i - 1].startswith(f"{side} ")] for side in ("Prefix", "Suffix")]
    if any(len(ids) < want for ids, want in zip(sides, spec)):
        return None
    singles = sides[0] + sides[1]
    scored = dict(zip(singles, score([compact(raw, (i,)) for i in singles])))
    # (ITEMS21, AUDIT99 A67-383, an OVERCOUNT) one line per stat across the sides: Cooldown Recovery and Skill Effect
    # Duration are both a prefix and a suffix, each pair ONE ModFamily (checked: RESEARCH116 E3 over all 73
    # UniqueHeartPrefix* / UniqueHeartSuffix* Mods, 27404403; 10 live listings, none with both), and the game never puts
    # two mods of one family on an item. Best single first, each side up to its count, a wording already taken skipped.
    taken: dict[int, list[int]] = {0: [], 1: []}
    words: set[str] = set()
    for i in sorted(singles, key=lambda i: -scored[i]):
        side = 0 if i in sides[0] else 1
        mine = _words(variants.lines[i - 1])
        if len(taken[side]) >= spec[side] or mine & words:
            continue
        taken[side].append(i)
        words |= mine
    if any(len(taken[s]) < spec[s] for s in (0, 1)):
        return None
    return tuple(taken[0] + taken[1])
