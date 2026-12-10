"""Contingency Plan (NEWS1; 1.0.0 line 91 "New Skill: Contingency Plan."; RESEARCH101 R101-32).

poe2db 1.0 (read 8 Dec 2026, provisional; text paraphrased): Buff, level 13, 57 Mana, Cooldown 50 s, "Requires: Dagger".
"Refresh all your Traps' cooldowns, and Empower the next few Traps you throw to deal more damage. Does not break
Stealth." Level 13: "36% increased Cooldown Recovery Speed"; "Empowered Traps deal 22% increased Damage".

Readings (best judgment, each RE-CHECK at 1.0: scratch/manager/r10/recheck/NEWS1.md):
- It is cast from the OTHER weapon set, holding a Dagger, while the Trap (two-handed) sits in the first (R101-32,
  MEDIUM: PoE2 swaps sets for a skill of the other set). Its row keeps the card's weaponTypes (Dagger only), so the
  search treats it as a set-2 skill: a required Contingency Plan makes the skeleton hold a Dagger in weapon set 2
  (skeletons.with_swap), which the gear search places and prices like any item (a play strategy, its cost counted), and
  its group goes on set 2 (inner.py's swap_locked). This model scores it only when the build's set 2 (Weapon 1 Swap /
  Weapon 2 Swap) holds a Dagger; without one, 0 with a note saying what to equip (AUDIT67 A67-33 corrected cc835dfc,
  which assumed the Dagger: an OVERCOUNT). The two swaps a cast (~0.1% of the time): not counted.
- Each cast refreshes the main trap skill's cooldown: its stored uses come back at once, so a trap skill thrown on its
  cooldown gains its stored uses as extra throws a cast (PoB's sustained rate is one throw a cooldown). Refreshed side
  trap skills: not counted (an UNDERCOUNT).
- "The next few Traps": taken as the refreshed throws (the main's stored uses; rows: 1 and 3).
- "36% increased Cooldown Recovery Speed": taken as its own cooldown's (gems.json constantStats, PoB applies it; row:
  a buff on the traps' cooldowns, not counted).
How often it is cast: the build's own use rate (conditions.skill_use_rate: its cooldown, the fight ramp); none in the
build or a main skill that isn't a trap: 0, with a note.
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

CONTINGENCY = "Contingency Plan"
CONTINGENCY_EMPOWER_INC = 22.0  # (poe2db 1.0, 8 Dec, provisional: "Empowered Traps deal 22% increased Damage", lvl 13)
TRAP_WEAPON = "TrapTool"
LABEL = f"Contingency Plan's trap refresh{ASTERISK}"


def extra_throws(casts: float, stored: float) -> float:
    """Extra throws a second: each cast gives back the main trap skill's stored uses at once."""
    return max(0.0, casts) * max(1.0, stored)


def empowered_share(casts: float, empowered: float, throws: float) -> float:
    """Share of the main trap skill's throws that are Empowered (`empowered` a cast)."""
    return min(1.0, max(0.0, casts) * max(0.0, empowered) / throws) if throws > 0 else 0.0


def _group(build: Any) -> dict | None:
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    return next((g for g in groups for gem in g.get("gems") or []
                 if gem.get("name") == CONTINGENCY and gem.get("enabled", True)), None)


SWAP_SLOTS = ("Weapon 1 Swap", "Weapon 2 Swap")
DAGGER = "Dagger"


def swap_dagger(build: Any) -> str | None:
    """The name of a Dagger the build holds in weapon set 2, or None."""
    items = build.call("facts", fields=[]).get("items") or []
    return next((str(i.get("name") or DAGGER) for i in items
                 if i.get("slot") in SWAP_SLOTS and i.get("type") == DAGGER), None)


def _row(name: str) -> dict:
    from builder.preview import gem_rows

    return next((r for r in gem_rows() if r.get("name") == name), {})


def contingency_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods on the main skill, notes) for the build's Contingency Plan."""
    from builder.search import conditions, models

    if main is None or main.name == CONTINGENCY:
        return [], []
    group = _group(build)
    if group is None:
        return [], []
    row = _row(main.name)
    if TRAP_WEAPON not in (row.get("weaponTypes") or []):
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": f"it refreshes Traps' cooldowns and {main.name} isn't a trap skill: 0{ASTERISK}"}]
    dagger = swap_dagger(build)
    if dagger is None:
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"Contingency Plan requires a Dagger and {main.name}'s Trap is two-handed: it is cast "
                               f"from weapon set 2, which holds no Dagger here: 0 (R101-32){ASTERISK}"),
                     "play": (f"Equip any Dagger in weapon set 2 (a cheap one does: only the skill needs it) and put "
                              f"Contingency Plan on that set: it then refreshes {main.name}'s cooldown{ASTERISK}")}]
    model = row.get("model") or {}
    stored, cooldown = models.number(model.get("storedUses")) or 1.0, models.number(model.get("cooldown"))
    from builder.preview.infiltrator import extra_cooldown_uses  # (NEWS1: Expert Planning's +1 Cooldown Use, provisional)

    stored += extra_cooldown_uses(build)
    rates = build.call("useRates", indices=[group["index"]])["rates"]
    rate = next((r for r in rates if r.get("name") == CONTINGENCY), None)
    casts, why, _ = conditions.skill_use_rate(rate, models.press_choices(build)) if rate else (0.0, "no rate read", True)
    uses = models.number(models.at_main_share(stats).get("Speed"))
    if casts <= 0 or uses <= 0 or cooldown <= 0:
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"Contingency Plan is in the build but isn't cast ({why}), or {main.name} has no "
                               f"cooldown to refresh: 0{ASTERISK}")}]
    extra = extra_throws(casts, stored)
    throws = uses + extra
    share = empowered_share(casts, stored, throws)
    more = extra / uses
    inc = CONTINGENCY_EMPOWER_INC * share
    rows = ", ".join(f"{n} Empowered a cast +{CONTINGENCY_EMPOWER_INC * empowered_share(casts, n, throws):.1f}%"
                     for n in (1, 3))
    basis = (f"{casts:.4f} casts a second ({why}; from weapon set 2's {dagger}, R101-32), each refreshing "
             f"{main.name}'s cooldown ({cooldown:g} s): its {stored:g} stored use(s) come back at once, +{extra:.4f} "
             f"throws a second on {uses:.4f} = x{1 + more:.3f}; 'the next few Traps' Empowered, read as those "
             f"{stored:g} throw(s): {share:.1%} of throws at +{CONTINGENCY_EMPOWER_INC:g}% increased damage, on "
             f"average +{inc:.1f}% (rows: {rows}). Not counted: refreshed side traps (an UNDERCOUNT), the two weapon "
             f"swaps a cast. RE-CHECK at 1.0: the Dagger requirement, how many traps are Empowered, what the 36% "
             f"Cooldown Recovery applies to{ASTERISK}")
    return ([models.raw_mod("DPS", "MORE", 100 * more, main.name),
             models.raw_mod("Damage", "INC", inc, main.name)],
            [{"label": LABEL, "value": f"x{1 + more:.3f} throws, +{inc:.1f}% damage", "confidence": "LOW",
              "basis": basis,
              "play": (f"Keep {dagger} in weapon set 2 and cast Contingency Plan when {main.name}'s uses are "
                       f"spent: it refreshes them ({stored:g} more throw(s)) and Empowers them. Without it: "
                       f"{main.name} at one throw a cooldown{ASTERISK}")}])
