"""(MECHR59 for TRAIN190) WHO CHARGES A PRESSED SKILL'S TIME: the one place that answers it.

A press takes the player's time once. Three kinds of reader can charge it, and before this module each guessed whether
another one did, so a press was charged twice or not at all:
- models.press_model (through Assumptions.rate_presses): every pressed group in Full DPS. MAINRULE2 puts EVERY required
  skill's group there, so a skill meant to stay out of it (Barrage, Ferocious Roar) came in when required;
- a skill's OWN model, which decides how often it is pressed and takes that time off the main skill itself (a
  models.PLAYER_TIME_KEY line, a deducted-time marker, or its own DPS factor: Barrage, Unleash);
- the objective's busy: Search.press_sync (a chosen rate outside Full DPS), upkeep_round (kept-up skills), glory_uses_capped.

THE RULE: a skill whose own model presses it says so HERE, each models pass (note: its presses a second, 0 where the
model decided not to press it). Whoever else would charge that skill asks here first (own / split), and charges only the
presses beyond those. So each press is charged by exactly one reader, whether or not the skill is required.

The build's own item_presses (models.ITEM_PRESSES: "a press a model counts and charges itself") are read as the same
answer, so a model that records its presses there needs no second line. POE2_PRESS_CHARGE=0: nobody is asked (as before).

A Mark carrier (models.MARK_CARRIERS: Pounce) is rated by the Mark model only when it carries the ONE Mark counted. Beside
another Mark nothing rated it: assumptions.pressed_group leaves it out by name, so a required Pounce hit at its full
cooldown rate and took no time (AUDIT96 A67-514). free_carriers names those groups for press_model.

What a press COSTS (Mana, Life) counts at the same presses: rates, read by assumptions.side_mana_spend (POE2T36712: a
Barrage outside Full DPS spent Mana at its cooldown, 0.32 a second, for the 0.085 its cycle makes: 6.8 DPS, not 41.7).

What a press GIVES counts at the same presses: Assumptions.press_share holds a benefit read at the most a skill's Glory
pays for to the presses the build makes (A67-517: Archon of Chayula at 0 presses still gave its 20% more damage).
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

PRESS_CHARGE = os.environ.get("POE2_PRESS_CHARGE", "1") != "0"
OWN = "own_presses"  # (the build attribute: {skill: OwnPress}, set by the models each pass)
LAST = "own_presses_last"  # (the register the pass before left, for a reader that runs before a model has spoken: rates)
ROW = "ownPress"  # (the useRates row's key: its skill's OwnPress, read by models.press_model)
_ITEM_PRESSES = "item_presses"  # (models.ITEM_PRESSES; this module imports no models, which imports it)


@dataclass(frozen=True)
class OwnPress:
    """A skill's own model's presses: `uses` a second, their time already taken by that model (0: it decided not to press
    it). `counted`: the damage of those presses is the model's own add, so PoB's Full DPS entry mustn't give it again.
    `late`: its model runs after press_model in a pass, so the last pass's is kept through the next one."""

    uses: float
    how: str
    counted: bool = False
    late: bool = False
    kept: bool = False


def _number(value) -> float:
    try:
        got = float(value)
    except (TypeError, ValueError):
        return 0.0
    return got if got == got else 0.0


def reset(build) -> None:
    """Clear the register at the start of a models pass; a `late` model's entry is kept for one pass more."""
    held = getattr(build, OWN, None) or {}
    try:
        setattr(build, LAST, {n: p.uses for n, p in held.items()})
        setattr(build, OWN, {n: OwnPress(p.uses, p.how, p.counted, True, True) for n, p in held.items()
                             if p.late and not p.kept})
    except AttributeError:
        pass


def note(build, name: str, uses: float, how: str, counted: bool = False, late: bool = False) -> None:
    """(A skill's own model) it presses `name` `uses` a second and has charged that time itself."""
    if not PRESS_CHARGE or not name:
        return
    held = getattr(build, OWN, None)
    if not isinstance(held, dict):
        held = {}
        try:
            setattr(build, OWN, held)
        except AttributeError:
            return
    held[str(name)] = OwnPress(max(_number(uses), 0.0), how, counted, late)


def own(build, name: str) -> OwnPress | None:
    """The presses the skill's own model makes and charges, or None (nobody but the general readers charges it)."""
    if not PRESS_CHARGE:
        return None
    held = getattr(build, OWN, None)
    if isinstance(held, dict) and isinstance(got := held.get(name), OwnPress):
        return got
    item = getattr(build, _ITEM_PRESSES, None)
    entry = item.get(name) if isinstance(item, dict) else None
    if isinstance(entry, (tuple, list)) and entry:
        return OwnPress(max(_number(entry[0]), 0.0), "its own model's presses")
    return None


def names(build) -> frozenset[str]:
    """The skills whose own model charges their presses now (press rate 0 among them: that model decided)."""
    if not PRESS_CHARGE:
        return frozenset()
    held = getattr(build, OWN, None)
    return frozenset(held) if isinstance(held, dict) else frozenset()


def rates(build) -> dict[str, float]:
    """{skill: presses a second} its own model makes: this pass's, or the last pass's where that model hasn't run yet. Their
    Mana and Life cost comes at the same presses as their time (assumptions.side_mana_spend): Barrage's once a cycle,
    not once a cooldown."""
    if not PRESS_CHARGE:
        return {}
    held, last = getattr(build, OWN, None), getattr(build, LAST, None)
    return {**(last if isinstance(last, dict) else {}),
            **({n: p.uses for n, p in held.items()} if isinstance(held, dict) else {})}


def mark_rows(build, rates: list[dict], main_index: int | None, skip: frozenset[str] = frozenset()) -> list[dict]:
    """Put each non-main row's OwnPress on it (ROW) for models.press_model. `skip`: names shared with a minion's or a
    djinn's Command, whose presses aren't this row's."""
    for row in rates:
        row.pop(ROW, None)
        if row.get("index") == main_index or row.get("name") in skip:
            continue
        got = own(build, str(row.get("name")))
        if got is not None:
            row[ROW] = got
    return rates


def split(row: dict, asked: float, chosen: float | None) -> tuple[float, float, str]:
    """(presses a second in all, those still to be charged, words) of a pressed row: the skill's own model's presses are
    the answer, their time already taken; only a rate the search chose above them (`chosen`) adds presses to charge.
    A row with no own model: all it asks, all to be charged."""
    got = row.get(ROW)
    if not isinstance(got, OwnPress):
        return asked, asked, ""
    extra = max(asked - got.uses, 0.0) if chosen is not None and chosen > 0 else 0.0
    if got.uses <= 0 and extra <= 0:
        return 0.0, 0.0, f"0 times: its own model decided not to press it ({got.how})"
    words = f"{got.uses:.3g} times a second by its own model, which already takes that time ({got.how})"
    if extra > 0:
        words += f", and {extra:.3g} more a second the search chose"
    return got.uses + extra, extra, words


def free_carriers(build, groups: list[dict], main_index: int | None, carriers: tuple[str, ...],
                  disabled: set[tuple] = frozenset()) -> set[int]:
    """The Full DPS groups holding a Mark carrier (Pounce) the Mark model didn't rate this pass (another Mark is the one
    counted): used on its cooldown, its time charged by press_model as any pressed skill's. Not one PoB disables."""
    if not PRESS_CHARGE:
        return set()
    out = set()
    for g in groups:
        if g.get("index") == main_index or not g.get("enabled", True) or not g.get("fullDPS"):
            continue
        for x in g.get("gems") or []:
            name = x.get("name")
            if (name in carriers and x.get("enabled", True) and not x.get("support")
                    and (g["index"], name) not in disabled and own(build, name) is None):
                out.add(g["index"])
    return out


# WHO PAYS FIRST WHEN A POOL (Mana, Life) RUNS SHORT (ROLES17 for TRAIN191; from ROLES16's 7e649536c, THE USER 19 Dec: "a
# support that adds 20% damage ... but increases the skill cost 120%" is no net loss unless the build truly can't pay).
# THE RULE, the player-time ledger's own (models.player_time_ledger: "shared by what each deals per second, the best
# first"), read per Mana instead of per second:
# 1. what nothing slows here (the Commands) and a use made for an effect (a buff, a curse, a Warcry: PoB gives its effect
#    whole, so its cost is paid whole: A67-488): paid first;
# 2. a damage press that deals more per Mana than the main skill: next, the best first (you would rather cast it);
# 3. the main skill, and beside it every REQUIRED press that deals less per Mana: they slow together, one pace. This is
#    what a player does with a skill they asked for when Mana runs short: the same rotation, waiting for Mana between
#    uses (THE USER, 12 Dec: "it's going to regen, you just might need to wait slightly longer"), never at 0;
# 4. every other damage press: what is left. It slows itself before it starves the main skill.
# Before, every press was paid whole before the main skill. ROLES16 paid the main first always, which would starve a press
# worth more than the main (Null Trap beside Boneshatter: 5.9 DPS a Mana against 1.3). POE2_SIDE_YIELDS_MAIN=0: before.
# (ROLES18) NEAR A TIE a press is paid before the main in part (first_share): none of it at half the main's worth per Mana,
# half at a tie, all of it from half as much again. Paying it moves the very worths compared (a side Orb of Storms gets a
# bolt a main cast; Frost Bomb's exposure raises every hit), so a yes or no flipped each pass and no state was ever at
# rest (POE2T37106: Fireball + an Orb, 227 / 248 an Orb about the main's worth; POE2T37108: with Frost Bomb a cycle of
# three, 13 / 58 / 65 DPS). In part, the passes meet at the split whose worths give that split; near a tie either order
# deals about the same, so little is lost: for ONE press near the tie at most 1/16 of the damage the Mana buys. Several near it
# lose more, each taking its own part (AUDIT111's A67-573, the worst of 60,000 random cases each: two 11%, three 15%, four
# 17%; an UNDERCOUNT). (AUDIT110's A67-550, an UNDERCOUNT)
# The part is of the POOL (the press goes first for that part of the time, the main skill for the rest), not of the press's
# own uses: on a pool too small for either, a fifth of an Orb's uses was most of the Mana (Fireball + an Orb at 90% less
# regeneration, the Orb worth 0.72 of the Fireball a Mana: 17% under the Fireball paid first).
PAY_ORDER = os.environ.get("POE2_SIDE_YIELDS_MAIN", "1") != "0"
POOL_FIT = "poolFit"  # (the useRates row's key: the share of its uses the pools pay, read by models.press_model)
# (ROLES18, A67-545's class) the main row's POOL_FIT: the share of its uses its own pools pay (assumptions.charged_use_cut),
# for what its casts feed beside it (a side Orb of Storms' bolts, a side Freezing Salvo's Ice Fragments)
WORTH = "worth"  # (the ledger note's shares key: {models.press_uses_key: the damage one use deals})
# (skill types whose effect PoB applies whole from the enabled skill, whatever its uses a second. Not Shapeshift: Maul,
# Rend, Rolling Magma and 12 more damage skills carry it)
EFFECT_TYPES = frozenset({"Buff", "Aura", "Herald", "Warcry", "Banner", "Mark", "AppliesCurse", "Hex", "Guard", "Blessing",
                          "Link", "ModifiesNextSkill", "EmpowersOtherSkill", "Stance", "Offering"})


def pool_fit(row: dict | None) -> float:
    """(ROLES17 / ROLES18) The share of a useRates row's uses its cost pools pay (POOL_FIT), in [0, 1]; 1.0 with none."""
    return min(max(_number((row or {}).get(POOL_FIT, 1.0)), 0.0), 1.0)


@dataclass(frozen=True)
class Claim:
    """One press on a pool: `spend` a second at the uses it asks, `damage` a second those uses deal (0: made for an
    effect), `required`: the request asks for its skill."""

    spend: float
    damage: float = 0.0
    required: bool = False


@dataclass
class Paid:
    """pay_order's answer: `fits` the share of each claim's uses the pool pays, `first` / `after` the spend taken before /
    after the main, `beside` the claims that share the main's pace: `later[i]` of claim i's uses do, on top of its `fits`
    (the part paid first); the caller reads that pace."""

    fits: list[float]
    first: float = 0.0
    after: float = 0.0
    beside: list[int] = field(default_factory=list)
    later: list[float] = field(default_factory=list)


def first_share(worth: float, bar: float) -> float:
    """The share of the pool a press is paid from before the main skill (NEAR A TIE's note): `worth` its damage per Mana,
    `bar` the main's."""
    return min(max(worth / bar - 0.5, 0.0), 1.0) if 0 < bar < math.inf else 0.0


def pay_order(income: float, main_spend: float, main_damage: float, claims: list[Claim], main_hit: float = 0.0,
              start: float = 0.0) -> Paid:
    """THE RULE above over one pool. `income` a second (what nothing slows already off it), `main_spend` / `main_damage`
    a second at the main's full pace, `main_hit` the part of the income the main's own hits make (gone once it gets 0:
    not counted for what is paid before it), `start` the starting pool a second over the fight (what the main leaves of
    it goes to step 4)."""
    paid = Paid([1.0] * len(claims))
    left = max(income - max(main_hit, 0.0), 0.0) if main_spend > 0 else max(income, 0.0)

    def share(of: list[int], left: float) -> float:
        asked = sum(claims[i].spend for i in of)
        fit = min(left / asked, 1.0) if asked > 0 else 1.0
        for i in of:
            paid.fits[i] = fit
        return asked * fit

    worth = {i: c.damage / c.spend for i, c in enumerate(claims) if c.spend > 0 and c.damage > 0}
    effects = [i for i, c in enumerate(claims) if c.spend > 0 and i not in worth]
    paid.first = share(effects, left)
    if main_spend <= 0:  # (the main pays nothing here: the presses share the pool alike)
        paid.first += share(list(worth), left - paid.first)
        return paid
    bar = main_damage / main_spend if main_damage > 0 else math.inf
    best = sorted(worth, key=lambda i: (-worth[i], i))
    paid.later = [0.0] * len(claims)

    def take(i: int, part: float, left: float) -> float:  # (up to `part` of claim i's uses out of `left`)
        got = min(part, max(left, 0.0) / claims[i].spend)
        paid.fits[i] += got
        return got * claims[i].spend

    for i in best:  # (A67-550: `early` of what the pool pays it when it goes first)
        paid.fits[i], early = 0.0, first_share(worth[i], bar)
        paid.later[i] = 1.0 - early
        paid.first += take(i, early * min(max(left - paid.first, 0.0) / claims[i].spend, 1.0), left - paid.first)
    paid.beside = [i for i in best if claims[i].required and paid.later[i] > 0]
    after = income + max(start, 0.0) - paid.first - main_spend - sum(claims[i].spend * paid.later[i] for i in paid.beside)
    for i in (i for i in best if not claims[i].required):
        paid.after += take(i, paid.later[i], after - paid.after)
    return paid
