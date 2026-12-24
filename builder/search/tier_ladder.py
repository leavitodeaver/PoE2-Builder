"""(ITEMS30, FRESH1 D98) Cheaper tiers of a rare's modifiers, and what a divine is worth, when the request has a budget.

A rare was offered the best tier of each modifier and the next one down. On the trade site a tier 2 line multiplies a
rare's price by about 3, a tier 3 by 1.6 and a tier 4 by 1.05 (data/rare_prices.py, the league's fitted model), so at 5
divines a weapon stopped after two lines, and the first item took all the money. Now, with a budget:
- AffixPools.pool chains each modifier's tiers down to tier 4 (LAST), and a rare takes tier 3 or 4 where tier 2's price is
  what stops the line (fitting, deeper);
- each finished rare is priced over again: every line is scored once at each of its tiers, and the best mix of tiers for
  the money is kept (best_mix, Gear.tier_mix);
- the money's weight starts above 0 (start_weight) and grows with what the missing floors cost the score (weigh).
A request with no budget ("make me the best possible build without looking at costs", THE USER, 22 Nov) and a self-found
one are left as they were."""

from __future__ import annotations

import itertools
import math
from typing import Any, Callable, Iterable

LAST = 4  # the deepest tier offered: the price model has one factor for tier 4 and below (rare_prices.tier_bucket)
# What spending the whole budget has to earn, as a share of the score (the score is the logarithm of the damage, so 0.15 is
# about 16% more damage). A search setting, not a game number: measured at 5 and 50 divines (ITEMS30.report.md, row 2)
WEIGHT = 0.15
MIXES = 3  # the best mixes of tiers scored whole


def on(budget: Any) -> bool:
    """Whether this request pays for its rares: it has a budget and isn't self-found."""
    return getattr(budget, "divines", None) is not None and not getattr(budget, "ssf", False)


def start_weight(divines: float) -> float:
    """The score one divine is worth at the start: never 0 with a budget, or the first item takes everything."""
    return 0.0 if math.isinf(divines) else WEIGHT / max(divines, 1.0)


def next_weight(weight: float, spent: float, divines: float) -> float:
    """The weight after a round: up while the spending presses on the budget, down while there is room (never to 0)."""
    if math.isinf(divines):
        return weight
    if spent > 0.9 * divines:
        return weight * 2.0
    if spent < 0.5 * divines:
        return max(weight / 2.0, start_weight(divines) / 8.0)
    return weight


def scale(floors_cost: float) -> float:
    """How much more a divine has to earn while the build misses floors: their cost to the score, at least 1. Spending the
    whole budget then has to mend WEIGHT of what is missing, whatever its size."""
    return max(1.0, floors_cost)


def weigh(gear: Any) -> None:
    """`gear.lam`, the money's weight for the build as it stands: `gear.money` times scale(what its missing floors cost). A bare
    build's missing floors cost it far more than any one item's damage is worth, so a weight fitted to damage alone lets the
    first item take the whole budget. No budget: left as it is (0)."""
    build, money = gear.build, getattr(gear, "money", 0.0)
    if money > 0.0 and getattr(build, "stats", None):
        gear.lam = money * scale(build.objective.floors_cost(build.stats))


def rungs(affix: Any) -> list:
    """The modifier and its lower tiers, best first."""
    out = [affix]
    while out[-1].lower is not None:
        out.append(out[-1].lower)
    return out


def plain(tiers: list, fits: Callable[[Any], bool]) -> list:
    """Those of `tiers` (AffixPools.choices) the money allows."""
    return [a for a in tiers if fits(a)]


def fitting(tiers: list, fits: Callable[[Any], bool]) -> list:
    """Those of `tiers` (AffixPools.choices) the money allows; where it allows none, the best lower tier it does."""
    ok = [a for a in tiers if fits(a)]
    if ok or not tiers:
        return ok
    return next(([a] for a in rungs(tiers[-1])[1:] if fits(a)), [])


def deeper(tiers: list, fits: Callable[[Any], bool]) -> list:
    """The tiers below `tiers` the money allows: for a line whose dearer tiers aren't worth their price."""
    return [a for a in rungs(tiers[-1])[1:] if fits(a)] if tiers else []


def lowest(tiers: list, fits: Callable[[Any], bool]) -> list:
    """The lowest tier, for a line the score gets nothing from: best_mix raises it where that pays."""
    return [a for a in rungs(tiers[-1])[-1:] if fits(a)] if tiers else []


def best_mix(held: list, options: list[list], gains: list[list[float]], price: Callable[[list], float], left: float,
             weight: float, top_cap: int | None) -> list[list]:
    """The best mixes of tiers for one rare, best first (at most MIXES): `options[i]` are the tiers line i may take
    (its own among them) and `gains[i]` what each is worth against its own, measured one line at a time. A mix is worth
    the sum of its gains less `weight` for each divine; the cheaper of two equals comes first."""
    prices: dict[tuple, float] = {}
    found = []
    for pick in itertools.product(*(range(len(row)) for row in options)):
        mix = [row[i] for row, i in zip(options, pick)]
        if top_cap is not None and sum(1 for a in mix if a.top) > max(top_cap, sum(1 for a in held if a.top)):
            continue
        key = tuple(sorted((a.tier, a.top) for a in mix))
        if key not in prices:
            prices[key] = price(mix)
        cost = prices[key]
        if cost <= left + 1e-9:
            found.append((sum(row[i] for row, i in zip(gains, pick)) - weight * cost, -cost, pick, mix))
    found.sort(key=lambda x: (-round(x[0], 9), -x[1], x[2]))
    return [mix for *_, mix in found[:MIXES]]


def stand_ins(affix: Any, tiers: Iterable, others: Iterable) -> list:
    """The tiers that can take the place of `affix` beside `others` on one item: the same tags given (a caster weapon's
    "no_cold_spell_mods"), and none refused that another line gives."""
    given = {tag for other in others for tag in other.adds}
    return [a for a in tiers if a.adds == affix.adds and not given & a.excluded_by]
