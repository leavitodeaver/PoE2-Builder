"""(MISSING9) Rows of scratch/manager/MISSING_LIST.md that had no reader. Each section is headed with its row.

Every section says what it reads and what it leaves out. Rates come from the build; no source gives 0 with a note.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

# --- O10: a required item dearer than the whole budget -------------------------------------------------------------------
#
# THE USER, 24 Dec 2026 (card): "Treat it as already owned": when one required item alone costs more than the budget, the rest
# of the build gets the FULL budget, and the result says what the item costs on top. Before (ITEMS30): it counted at its price,
# so nothing else that costs money fitted. A required lineage support dearer than the budget had no price at all
# (Context.gem_price returns None above the budget, and Build.spent counts None as 0) and nothing said so.
#
# It works through the request's own "owned" lists (THE USER, 22 Nov and 10 Dec), so whatever reads those follows: Context
# puts the names into its copy of the request (`settle`), the user's own request stays as typed. One entry frees one copy,
# as many as are required. Priced one by one: two required items that only TOGETHER cost more than the budget still count
# (the user's words are "alone costs more"), and afford.required_notes says so.

OWNED_KINDS = ("uniques", "gems", "augments")  # (the request's owned_uniques / owned_gems / owned_augments)


def wanted(ctx: Any) -> dict[str, Counter]:
    """{kind: {name: copies the request puts on the build}}, by the game data's own spelling."""
    request, require = ctx.request, ctx.request.require
    uniques = Counter(require.uniques)
    if request.weapon_unique:
        uniques[request.weapon_unique] = max(uniques[request.weapon_unique], 1)
    for name, copies in Counter(pick.unique for pick in request.slot_picks if pick.unique).items():
        uniques[name] = max(uniques[name], copies)
    gems = Counter(name for pin in request.skill_supports for name in pin.supports)
    for name in (*require.supports, *require.skills):
        gems[name] = max(gems[name], 1)
    found = {"uniques": uniques, "gems": gems, "augments": Counter(set(require.augments))}
    rows = {"uniques": ctx.data.uniques, "gems": ctx.data.gems, "augments": ctx.data.runes}
    for kind, names in found.items():
        known = {row["name"].casefold(): row["name"] for row in rows[kind]} if names else {}
        found[kind] = Counter({known.get(name.casefold(), name): copies for name, copies in names.items()})
    return found


def price_of(ctx: Any, kind: str, name: str) -> float | None:
    """The least one copy costs, whatever the budget; None when no price is known (or it isn't sold: an ordinary gem)."""
    if kind == "uniques":
        cost = ctx.unique_cost(name)
        return cost[0] if cost else None
    if kind == "gems":
        return ctx.gem_prices.get(name)
    from builder.search.rares import masterwork_enabled, upgrade_price

    prices = getattr(ctx, "augment_market", None) or ctx.augment_prices
    return upgrade_price(name, prices)[0] if masterwork_enabled() else prices.get(name)


def beyond_budget(ctx: Any) -> list[dict]:
    """What the request requires that alone costs more than the whole budget and isn't marked owned: rows {kind, name, price
    (one copy), copies, why}. A required skill that only uniques give, all of them too dear, counts too: by its cheapest."""
    if ctx.ssf or math.isinf(ctx.budget):
        return []
    rows = []
    for kind, names in wanted(ctx).items():
        have = Counter(getattr(ctx.request, f"owned_{kind}", None) or ())
        if kind == "uniques":  # (a slot pick ticked 'owned' is that copy's own tick)
            have.update(pick.unique for pick in ctx.request.slot_picks if pick.unique and pick.owned)
        for name, copies in sorted(names.items()):
            price = price_of(ctx, kind, name) if copies > have[name] else None
            if price is not None and price > ctx.budget + 1e-9:
                rows.append({"kind": kind, "name": name, "price": price, "copies": copies - have[name], "why": ""})
    named = {row["name"] for row in rows}
    for skill in ctx.request.require.skills:
        if skill in ctx.gems:
            continue
        from builder.search import afford

        sources = {source for kind, source, _ in ctx.granted_by.get(skill, []) if kind == "unique"}
        dear = {source: why for source in sources if (why := afford.too_dear(ctx, source))}
        if not dear or sources & named or afford.other_source(ctx, skill, dear):
            continue
        priced = sorted((price, source) for source in dear if (price := price_of(ctx, "uniques", source)) is not None)
        if priced:
            way = "the only way" if len(sources) == 1 else "the cheapest way"
            rows.append({"kind": "uniques", "name": priced[0][1], "price": priced[0][0], "copies": 1,
                         "why": f"{way} to get {skill}, which you require"})
            named.add(priced[0][1])
    return rows


def settle(ctx: Any) -> None:
    """(Context.__init__) `ctx.beyond_budget`, and those copies marked owned in the context's copy of the request."""
    ctx.beyond_budget = []
    if ctx.data is None or ctx.ssf or math.isinf(ctx.budget):
        return
    rows = beyond_budget(ctx)
    if not rows:
        return
    ctx.beyond_budget, request = rows, ctx.request
    update: dict[str, Any] = {}
    for kind in OWNED_KINDS:
        extra = [row["name"] for row in rows if row["kind"] == kind for _ in range(row["copies"])]
        if extra:
            update[f"owned_{kind}"] = [*(getattr(request, f"owned_{kind}", None) or ()), *extra]
    dear = {row["name"].casefold() for row in rows if row["kind"] == "uniques"}
    if any(pick.unique and pick.unique.casefold() in dear for pick in request.slot_picks):
        update["slot_picks"] = [pick.model_copy(update={"owned": True}) if pick.unique and pick.unique.casefold() in dear
                                else pick for pick in request.slot_picks]
    ctx.request = request.model_copy(update=update)
    for name in ("compiled", "owned_counts", "_users_own_uniques", "_too_dear"):  # (read from the request before this)
        ctx.__dict__.pop(name, None)


def on_top(rows: list[dict]) -> float:
    return sum(row["price"] * row["copies"] for row in rows)


def beyond_note(rows: list[dict], budget: float) -> str | None:
    """Said by the form's check, and at the start of a search."""
    if not rows:
        return None
    from builder.search.afford import money

    def named(row: dict) -> str:
        each = f" each, {row['copies']} copies" if row["copies"] > 1 else ""
        return f"{row['name']} (about {money(row['price'])} divines{each}{'; ' + row['why'] if row['why'] else ''})"

    one = len(rows) == 1 and rows[0]["copies"] == 1
    costs, it, counts = ("costs", "it", "it counts") if one else ("each cost", "them", "they count")
    return (f"{', '.join(map(named, rows))} {costs} more than your whole budget of {money(budget)}, so {counts} as already yours: "
            f"the rest of the build gets the full {money(budget)} divines. If you still have to buy {it}, that is about "
            f"{money(on_top(rows))} divines on top.")


def form_note(request: Any, data: Any, prices: dict) -> str | None:
    """The same note for the form's check, without a search context's other work (`prices`: context.market_prices')."""
    from builder.search.context import Context

    if data is None:
        return None
    ctx = Context.__new__(Context)  # (its price rules only: Context.__init__ also sets the process's rare price model)
    ctx.request, ctx.data, ctx.payload = request, data, prices
    for name in ("unique_prices", "gem_prices", "augment_prices", "unique_versions"):
        setattr(ctx, name, prices.get(name) or {})
    return beyond_note(beyond_budget(ctx), ctx.budget)


def in_build(rows: list[dict], final: dict) -> list[dict]:
    """The rows whose item the finished build holds, and its pasted items dearer than the budget (ItemOption.beyond)."""
    gear = final.get("gear") or {}
    worn = Counter(item.get("name") for item in gear.values())
    worn.update(rune for item in gear.values() for rune in item.get("runes") or [])
    worn.update(gem["name"] for group in final.get("groups") or [] for gem in group.get("gems") or [])
    found = [{**row, "copies": min(row["copies"], worn[row["name"]])} for row in rows if worn[row["name"]]]
    return found + [{"kind": "pasted", "name": item.get("name") or slot, "price": item["beyond"], "copies": 1, "why": ""}
                    for slot, item in sorted(gear.items()) if item.get("beyond") is not None]


def budget_words(rows: list[dict]) -> str:
    """The Budget row's words for what counts as already owned."""
    from builder.search.afford import money

    names = ", ".join(dict.fromkeys(row["name"] for row in rows))
    return f"on top: about {money(on_top(rows))} divine for {names}, dearer than the whole budget and counted as already yours"


def owned_of(result: dict, kind: str) -> Counter:
    """The copies of each name a result counts as owned: the request's own entries, and what is dearer than the budget."""
    have = Counter((result.get("request") or {}).get(f"owned_{kind}") or ())
    for row in (result.get("beyond_budget") or {}).get("items") or []:
        if row["kind"] == kind:
            have[row["name"]] += row["copies"]
    return have


# --- U60: Heart of Ice (a sceptre's aura) ----------------------------------------------------------------------------------
#
# The game (HeartOfIcePlayer, 27643583): enemies_in_presence_freeze_threshold_+%_final, -20 at level 20. Its Chill was read
# (conditions.heart_of_ice, MECH105), this wasn't: PoB lists the stat in its skill data and maps it to nothing (checked: git
# grep of the stat over builder, engine and ledger, and PoB's SkillStatMap; the skill's own words on poe2db not read). A Freeze
# Threshold of 80% fills in 80% of the hits, so every hit builds 1 / 0.8 = 25% more. It lowers the ENEMY'S threshold, so your
# minions' hits gain it too. It counts while the boss is in your Presence (conditions.boss_in_presence: the distance the search
# chose); a boss's adds and a map's packs near you get the same.
HEART_OF_ICE, HEART_OF_ICE_STAT = "Heart of Ice", "enemies_in_presence_freeze_threshold_+%_final"
HEART_OF_ICE_ENTRY = "model-missing9-heart-of-ice-freeze"


def heart_of_ice_freeze(level_stats: dict | None, presence: dict, minions: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `level_stats` the skill's own numbers at its level (the bridge's levelStats; None: not in the build)."""
    from builder.search import models

    less = -models.number((level_stats or {}).get(HEART_OF_ICE_STAT))
    if not 0 < less < 100:
        return [], []
    more = 100.0 * (1.0 / (1.0 - less / 100.0) - 1.0)
    inside, where = bool(presence.get("_boss_in_presence")), presence.get("_boss_presence_how") or "the boss's distance isn't read"
    mods = []
    if inside:
        mods.append(models.raw_mod("EnemyFreezeBuildup", "MORE", more, tag=HEART_OF_ICE_ENTRY))
        if minions:
            mods.append(models.line("Minions have 1% more Freeze Buildup", more))
    return mods, [{
        "label": "Heart of Ice: enemies near you Freeze sooner*", "entry": HEART_OF_ICE_ENTRY, "confidence": "MEDIUM-HIGH",
        "value": f"{more:.0f}% more Freeze Buildup" if inside else f"0 (it would be {more:.0f}% more Freeze Buildup)",
        "basis": f"{less:g}% less Freeze Threshold on enemies in your Presence, so a hit fills 1 / {1 - less / 100:.2f} as much of it: "
                 f"{where}" + ("; your minions' hits too" if minions and inside else ""),
        "play": "Always on. Stay close enough that the boss is in your Presence" + ("" if inside else "; from here it isn't")}]


# --- U61: Reprieve (a support) ---------------------------------------------------------------------------------------------
#
# The game (27643583): SupportReprievePlayer skill_triggers_reprieve_on_skill_use; TriggeredReprievePlayer slows Action Speed by
# 40% (time_reprieve_debuff_action_speed_+%_final) for 1 s, 3.5 m round you, on a 10 s cooldown. Read from the supported
# skill's own uses: the first use at or after the cooldown's end triggers it. Entered as the other timed Slows on the boss are
# (models.bitter_rune_slow_mods): the bridge halves it on a Unique (KeywordPopups Slow) and multiplies it with the others. It
# makes the boss hit less often. Left out, both the lower reading: your Cooldown Recovery on the trigger, and the boss's own
# width when he stands just outside. The boss's adds and packs round you are slowed too; no survival number reads that yet
# (UNVERIFIED), so the row says it.
REPRIEVE, REPRIEVE_ENTRY = "Reprieve", "model-missing9-reprieve"
REPRIEVE_SLOW, REPRIEVE_SECONDS, REPRIEVE_COOLDOWN, REPRIEVE_RADIUS = -40.0, 1.0, 10.0, 3.5


def reprieve(uses: list[tuple[str, float, str]], metres: float, texts: list[str] = ()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `uses` = (supported skill, its uses a second, how) for each Reprieve in the build; `metres` = you to the boss."""
    from builder.search import models

    if not uses:
        return [], []
    rates = []
    for skill, rate, how in uses:
        every = max(1, math.ceil(REPRIEVE_COOLDOWN * rate - 1e-9)) / rate if rate > 0 else math.inf
        rates.append((1.0 / every if math.isfinite(every) else 0.0, skill, rate, how, every))
    near = metres <= REPRIEVE_RADIUS + 1e-9
    up = min(sum(each for each, *_ in rates) * REPRIEVE_SECONDS, 1.0) if near else 0.0
    said = "; ".join(f"{skill} at {rate:.2f} uses a second ({how}) triggers it " + (f"every {every:.1f} s" if each > 0 else "never")
                     for each, skill, rate, how, every in rates)
    mods = [models.raw_mod("ActionSpeed", "INC", REPRIEVE_SLOW * up, tag=REPRIEVE_ENTRY, enemy=True)] if up > 0 else []
    slowed = sum(float(m.group(1)) for t in texts or () if (m := models.POISON_VS_SLOWED.match(t.strip())))
    if up > 0 and slowed > 0:  # (PoB's Slowed condition is on or off: the line at its share, as Bitter Dead's rune does)
        mods.append(models.raw_mod("EnemyPoisonDuration", "INC", -slowed * (1 - up), tag=REPRIEVE_ENTRY))
    return mods, [{
        "label": "Reprieve slows the boss*", "value": f"{REPRIEVE_SLOW * up:+.1f}% action speed over the fight",
        "entry": REPRIEVE_ENTRY, "confidence": "MEDIUM",
        "basis": f"{-REPRIEVE_SLOW:g}% slower for {REPRIEVE_SECONDS:g} s within {REPRIEVE_RADIUS:g} m of you, at most every "
                 f"{REPRIEVE_COOLDOWN:g} s: {said}; the boss is {metres:.1f} m away" + ("" if near else ", out of its reach: 0")
                 + ". Before the 50% less a Unique boss takes from Slows. Adds and packs round you are slowed too, which isn't counted",
        "play": f"Use the supported skill within {REPRIEVE_RADIUS:g} m of the boss when a hit is coming; it can trigger again after "
                f"{REPRIEVE_COOLDOWN:g} s"}]


def boss_metres(build: Any) -> float:
    """You to the boss, as conditions.boss_in_presence reads it."""
    from builder.search import conditions, models

    config = build.call("getConfig") or {}
    return models.number((config.get("input") or {}).get("enemyDistance")) / 10 or conditions.RANGED_DISTANCE


def supported_uses(build: Any, support: str, main: Any, speed: float) -> list[tuple[str, float, str]]:
    """(skill, uses a second, how) of each enabled skill `support` supports: the main at its paid Speed, a side skill at its own."""
    from builder.search import conditions, models

    found: list[tuple[str, float, str]] = []
    sides: dict[int, str] = {}
    for group in build.groups() or []:
        gems = [g for g in group.get("gems") or [] if g.get("enabled", True)]
        name = next((g["name"] for g in gems if not g.get("support")), None)
        if group.get("enabled") is False or name is None or not any(g.get("name") == support for g in gems):
            continue
        if main is not None and main.group == group.get("index"):
            found.append((main.name, speed, "the main skill"))
        else:
            sides[group["index"]] = name
    rates = build.call("useRates", indices=sorted(sides))["rates"] if sides else []
    for index, name in sorted(sides.items()):
        row = next((r for r in rates if r.get("index") == index), None)
        uses, how = (conditions.skill_use_rate({**row, "repeats": 1}, models.press_choices(build))[:2] if row
                     else (0.0, "no use rate read"))
        found.append((name, uses, how))
    return found
