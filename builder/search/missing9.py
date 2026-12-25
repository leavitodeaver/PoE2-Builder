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
