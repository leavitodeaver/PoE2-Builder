"""(ITEMS30, FRESH1 D45) Whether the search may set a build up around a unique at all, by what it costs.

A main skill can come from a unique, and the setup then wears that unique from the start, locked. Its price was thrown away
when it was over the budget or not known, and a missing price counts as 0 (Build.spent): FRESH1 asked for a level 30 bow for
5 divines and got a 9.16 divine bow (The Flame of Hope) with "5.00 of 5" beside it. At 5 divines 8 such uniques cost more
than the whole budget and 12 have no price; at 20 divines 2 and 12 (scratch/items30/out/before_1.txt, 23 Dec).

- One the search picks by itself must fit the budget. With no price it can't be shown to fit, so it isn't picked: the rule the
  rest of the gear already has (Context.unique_price: no price, no offer; preview.unique_price: "unpriced is never free").
- One THE USER requires stays, whatever it costs: by name, as a pick for a slot, or as the one thing that gives a skill they
  require. Dearer than the whole budget it counts as already owned (THE USER, 24 Dec; missing9.settle), else at its price.
- No budget: nothing is left out (THE USER, 22 Nov: "the best possible build without looking at costs").
"""

from __future__ import annotations

import math
from typing import Any

NO_PRICE = "no price known"  # an ItemOption's confidence: its price is None, and budget_verdict says so in the Budget row


def money(divines: float) -> str:
    return f"{divines:.2f}".rstrip("0").rstrip(".")


def users_own(ctx: Any) -> frozenset[str]:
    """The uniques the request itself puts on the build, and those the user says they own (they cost nothing more)."""
    found = ctx.__dict__.get("_users_own_uniques")
    if found is None:
        pasted = {read.name for read in getattr(ctx.compiled, "owned", None) or []}
        found = ctx.__dict__["_users_own_uniques"] = frozenset(ctx.named_uniques | set(ctx.owned_counts["uniques"]) | pasted)
    return found


def too_dear(ctx: Any, name: str) -> str | None:
    """Why the search may not set a build up around the unique `name` by itself, in plain words; None when it may."""
    if ctx.ssf or math.isinf(ctx.budget) or name in users_own(ctx):
        return None
    cache = ctx.__dict__.setdefault("_too_dear", {})
    if name not in cache:
        cost = ctx.unique_cost(name)
        if cost is None:
            cache[name] = None
        elif cost[0] is None:
            cache[name] = f"{name} has no known price"
        elif cost[0] > ctx.budget + 1e-9:
            cache[name] = f"{name} costs about {money(cost[0])} divines, more than the budget of {money(ctx.budget)}"
        else:
            cache[name] = None
    return cache[name]


def dear_sources(ctx: Any, skill: str) -> dict[str, str]:
    """{unique: why} of the uniques giving `skill` that a setup may not be built round. Empty for a skill the request
    requires when nothing else gives it: then the user asked for that unique, and it stays."""
    found = {source: why for kind, source, _ in ctx.granted_by.get(skill, [])
             if kind == "unique" and (why := too_dear(ctx, source))}
    if found and skill in ctx.request.require.skills and not other_source(ctx, skill, found):
        return {}
    return found


def other_source(ctx: Any, skill: str, dear: dict[str, str]) -> bool:
    """Whether something besides the uniques in `dear` gives `skill` (a gem, an item base, a passive, another unique)."""
    if skill in ctx.gems or any(kind != "unique" or source not in dear for kind, source, _ in ctx.skill_sources(skill)):
        return True
    banned = ctx.compiled.filters.forbidden_item_classes
    return any(kind in ("base", "bases") and source not in banned for kind, source, _ in ctx.granted_by.get(skill, []))


def out_of_reach(ctx: Any, skill: str) -> str | None:
    """Why the budget leaves nothing that gives `skill`, or None when something does."""
    dear = dear_sources(ctx, skill)
    if not dear or other_source(ctx, skill, dear):
        return None
    return "; ".join(dict.fromkeys(dear[source] for _, source, _ in ctx.skill_sources(skill) if source in dear)) or None


def screen_note(skills: dict[str, str]) -> str:
    """The result's line on the skills the open screen left out for their unique's price ({skill: why})."""
    names = sorted(skills)
    shown = "; ".join(f"{name} ({skills[name]})" for name in names[:4])
    return (f"Not tried as the main skill, because the unique that gives it doesn't fit the budget or has no known price: "
            f"{len(names)} skill{'s' if len(names) != 1 else ''}. {shown}{'; ...' if len(names) > 4 else ''}. Require the "
            "unique to have it tried (and mark it as owned if you have it).")


def unlisted_notes(ctx: Any) -> list[str]:
    """(MISSING10) Said at the start: the supports the user asks for that nobody lists in the league (they stay in the build)."""
    from builder.search.context import unlisted
    from builder.search.missing9 import wanted

    return [f"You ask for {name}: {why}. It stays in the build, but you may have no way to get one."
            for name, why in sorted(unlisted(wanted(ctx)["gems"]).items()) if not ctx.owned_counts["gems"][name]]


def required_notes(ctx: Any) -> list[str]:
    """Said at the start: what the user requires that the budget can't pay for, or that has no price (it stays either way)."""
    if ctx.ssf or math.isinf(ctx.budget):
        return []
    from builder.search.missing9 import beyond_note, wanted

    have = ctx.owned_counts["uniques"]
    priced = [(n, cost[0]) for n in sorted(ctx.named_uniques) if not have.get(n) and (cost := ctx.unique_cost(n)) is not None]
    notes = [beyond] if (beyond := beyond_note(ctx.beyond_budget, ctx.budget)) else []
    unpriced, named = [n for n, p in priced if p is None], wanted(ctx)
    lineage = {g["name"] for g in ctx.data.gems if g.get("lineage")}  # (MISSING9: gems and augments too, not only uniques)
    unpriced += [n for n in sorted(named["gems"]) if n in lineage and n not in ctx.gem_prices and not ctx.owned_counts["gems"][n]]
    unpriced += [n for n in sorted(named["augments"]) if n not in ctx.augment_market and not ctx.owned_counts["augments"][n]]
    notes += [f"You require {n}, which has no known price: it isn't counted in the budget." for n in unpriced]
    known = [(n, p) for n, p in priced if p]
    if sum(p for _, p in known) > ctx.budget + 1e-9:
        what = ", ".join(f"{n} (about {money(p)} divines)" for n, p in known)
        notes.append(f"What you require costs more than the budget of {money(ctx.budget)} divines together: {what}. It stays in the "
                     "build, nothing else that costs money is added, and the Budget row says how far over it is.")
    return notes
