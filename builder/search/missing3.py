"""(MISSING3, 24 Dec 2026) Mechanics from scratch/manager/MISSING_LIST.md that nothing read, and what could still read too high
on patch 1.0.1. Every number is the game's own, named by its stat id and read from the newest export (live_stats) where it can
be, so the next patch replaces it in one place; the typed value beside it is the older export's (27491293) unless said.

HOW FAR A FRAGMENT IS THROWN (A67-594 and Scattered Fragments' leftovers; OVERCOUNTS). Each Fragment skill has its own
skill_fragment_min / max_firing_distance. 1.0.1 shortened Dismember's (3.5 -> 2.5 m: r10_gemr1.dismember_land_max), Ice-Tipped
Arrows' (3.5 -> 2.5 m) and Shred's (4 -> 1.2 m). THROWS / throw() hold each. With Scattered Fragments in the maker's group the
Fragments go 0.1-9 m instead (r10_patch101); it was read by seven models and is now read by these too:
- Shred: its three Fragments are made on the boss it hit, so at their own 1.2 m throw one always reaches it (a 1.8 m blast);
  thrown out to 9 m often none does.
- Frozen Spite: a slain add's three Fragments; that model counts the adds that die within 1.5 m of the boss. The same scale,
  with the add taken at the boss, as that model's own reach does (LOW).
- Freezing Salvo: the Fragments lying in its area come from the build's makers, each at its maker's own throw.
From the Grave is left out: it isn't in the game (checked: its GemEffects text says "[DNT-UNUSED] From the Grave Support" in
27643583, and live.json calls it deprecated; poe2db not looked up)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from builder.search import live_stats, r10_patch101

# {skill: (its Fragments' stat set, how far it threw them on 27491293, in tenths of a metre)}
THROWS = {
    "Ice-Tipped Arrows": ("IceTippedArrowsIceFragmentPlayer", (1.0, 35.0)),
    "Escape Shot": ("EscapeShotIceFragmentPlayer", (1.0, 35.0)),
    "Fragments of the Past": ("FragmentsOfThePastFragmentPlayer", (1.0, 35.0)),
    "Shred": ("IceFragmentsPlayer", (1.0, 40.0)),
    "Frozen Spite": ("TriggeredSupportFrozenSpiteIceFragmentPlayer", (1.0, 35.0)),
}
SHRED_FRAGMENTS, SHRED_BLAST = 3.0, 1.8  # IceFragmentsPlayer: base_number_of_projectiles; active_skill_base_area_of_effect_radius
SPITE_FRAGMENTS, SPITE_BLAST = 3.0, 1.5  # TriggeredSupportFrozenSpiteIceFragmentPlayer: the same two stats


def throw(skill: str) -> tuple[float, float]:
    """The metres a Fragment of `skill` lands from where it is made (THROWS), from the newest export."""
    stat_set, (lo, hi) = THROWS[skill]
    return (live_stats.value(stat_set, "skill_fragment_min_firing_distance", lo) / 10,
            live_stats.value(stat_set, "skill_fragment_max_firing_distance", hi) / 10)


def maker_throw(skill: str, group: dict | None) -> tuple[float, float]:
    """throw(), or Scattered Fragments' when the maker's group holds it."""
    return r10_patch101.scattered_land(group) or throw(skill)


def shred_spread(build: Any, group: dict | None, row: dict | None) -> tuple[float, str]:
    """(what Scattered Fragments leaves of Shred's Fragment hits, its words); (1.0, "") without it."""
    return r10_patch101.made_at_the_boss(build, group, row, SHRED_FRAGMENTS, throw("Shred"), SHRED_BLAST)


def spite_spread(build: Any) -> tuple[float, str]:
    """(what Scattered Fragments leaves of Frozen Spite's hits, its words): the best of the build's groups that hold Frozen
    Spite (a kill's Fragments are its killer's, and Frozen Spite's own model takes every kill as a supported one)."""
    held = [r10_patch101.made_at_the_boss(build, g, None, SPITE_FRAGMENTS, throw("Frozen Spite"), SPITE_BLAST)
            for g in build.groups() if r10_patch101.holds(g, "Frozen Spite")]
    return max(held, default=(1.0, ""))


# A STANCE ENTRY'S MOST FOR THE MAIN SKILL (AUDIT112's A67-584; see assumptions.stance_for_main). An entry spent by a side Cyclone
# isn't spent by the main skill, so the player gives it to the one that gains more. What one Readied use can add to the main
# skill is at most one use's damage x every Readied line in full: increased Damage, Critical Damage Bonus, Bleeding, Area and
# "Gain as Extra Physical" as if each were "more", and an Echo at 50% less. An upper reading on purpose: the side channel takes
# the entries only where it is sure to gain more. The "used a skill from Ready Stance Recently" line is left out: the side skill's
# use from the stance starts it as well.
def readied_worth(lines: Iterable[str], sword: bool, dps: float, uses: float) -> float:
    """The most DPS one Ready Stance entry a second is worth to a main skill of `dps` at `uses` a second."""
    from builder.search import r10_models10 as r10

    lines = [t.strip() for t in lines if t]
    if uses <= 0 or dps <= 0:
        return 0.0
    most = 1.0
    for pattern, _ in r10.READIED_PLAIN.values():
        most *= 1 + max(r10._signed(pattern, lines), 0.0) / 100
    most *= 1 + r10._sum(r10.READIED_PHYS, lines) / 100
    if sword:
        most *= 1 + r10.ECHO_LESS * min(100.0, r10._sum(r10.READIED_ECHO, lines)) / 100
    return dps / uses * (most - 1)


# QUEEN'S PROCESSION AND THE MAIN SKILL'S EXTRACTIONS (AUDIT112's leftover on 1.0.1; an OVERCOUNT). The swarm runs only while you
# sprint, and nothing else of yours is used then. MECHR67 took the main skill's damage off for that time, but counted its hits
# at their full rate as what Extracts the swarm's (and the other skills') Impales. Now they are held to the rest of the fight,
# in what the sprint is worth and, when the play sprints, in every reader of the Impale flow. The other side skills' presses
# are not (they are planned inside the main skill's time already: LOW, a small OVERCOUNT where one Extracts).
def main_beside_sprint(row: dict, share: float) -> dict:
    """The main skill's stats row with its hits a second held to the 1 - `share` of the fight you don't sprint."""
    keep = 1.0 - min(max(float(share or 0.0), 0.0), 1.0)
    if keep >= 1.0:
        return row
    return {k: v * keep if k in ("TotalDPS", "MainHand.TotalDPS", "OffHand.TotalDPS") and isinstance(v, (int, float)) else v
            for k, v in row.items()}
