"""(MECHR59 for TRAIN190) WHO CHARGES A PRESSED SKILL'S TIME: the one place that answers it.

A press takes the player's time once. Three kinds of reader can charge it, and before this module each guessed whether
another one did, so a press was charged twice or not at all:
- models.press_model (through Assumptions.rate_presses): every pressed group in Full DPS. MAINRULE2 puts EVERY required
  skill's group there, so a skill meant to stay out of it (Barrage, Ferocious Roar) came in when required;
- a skill's OWN model, which decides how often it is pressed and takes that time off the main skill itself (a
  models.PLAYER_TIME_KEY line, a deducted-time marker, or its own DPS factor: Barrage, Unleash);
- the objective's busy: Search.press_sync (a chosen rate outside Full DPS), upkeep_round (kept-up skills), glory_uses_capped.

THE RULE: a skill whose own model presses it says so HERE, each models pass (note: its presses a second, 0 where the
model decided not to press it). Whoever else would charge that skill asks here first (own / share_of), and charges only the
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

import os
from dataclasses import dataclass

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
