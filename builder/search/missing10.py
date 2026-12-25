"""(MISSING10) Rows of scratch/manager/MISSING_LIST.md that had no reader. Each section is headed with its row.

Every section says what it reads and what it leaves out. Rates come from the build; no source gives 0 with a note.
"""

from __future__ import annotations

import math
from typing import Any

# --- U56: Encroaching Ground (a support): the supported skill's ground keeps growing ------------------------------------------
#
# The game (SupportEncroachingGroundPlayer, 27643583): support_ground_effect_radius_+%_final_per_second 10, ..._max 50. The
# patch notes say the same (1.0.0 line 1242: "now grants 10% more radius per second up to a maximum of 50% (previously 20%
# increased area of effect up to a maximum of 100%)"). It is no damage of its own: a wider ground holds a walking boss longer,
# so it is read where the boss's stay is worked out (conditions.ground_stay), as the clouds' growth is (models.CLOUD_GROWTH).
#
# Counted: the supported skill's own Ignited, Shocked and Jagged Ground. Left out, all the lower reading: grounds an item line
# or another support makes on that skill's Freeze or Shock, Poison Clouds (whether they are Ground Surfaces: UNVERIFIED), you
# standing on your own grown ground, and the adds or packs a wider ground covers.
ENCROACHING_GROUND = "Encroaching Ground"
ENCROACHING_SET = "SupportEncroachingGroundPlayer"
GROWTH_KEY = "_ground_growth"  # (stats: (% a second, % at most, "radius" or "area") of the ground being read)


def ground_growth() -> tuple[float, float, str]:
    """(% a second, % at most, what grows) of Encroaching Ground under the rules in force."""
    from builder import rules10
    from builder.search import live_stats

    if not rules10.on():
        return 20.0, 100.0, "area"
    return (live_stats.value(ENCROACHING_SET, "support_ground_effect_radius_+%_final_per_second", 10.0),
            live_stats.value(ENCROACHING_SET, "support_ground_effect_radius_+%_final_per_second_max", 50.0), "radius")


def encroached(groups: list[dict] | None) -> set[str]:
    """The enabled skills an enabled Encroaching Ground supports."""
    out: set[str] = set()
    for group in groups or []:
        gems = [g for g in group.get("gems") or [] if g.get("enabled", True)]
        if group.get("enabled") is not False and any(g.get("name") == ENCROACHING_GROUND for g in gems):
            out |= {g["name"] for g in gems if not g.get("support") and g.get("name")}
    return out


def growing(stats: dict, supported: bool) -> dict:
    """`stats` for reading one ground: with the growth when its skill is `supported`, else as it came."""
    return {**stats, GROWTH_KEY: ground_growth()} if supported else stats


def grown_stay(stats: dict, radius: float, seconds: float, growth: tuple[float, float, str], moves: str = "exponential",
               age: float = 0.0) -> tuple[float, str]:
    """bosses.stay_share for a ground that grows: `age` = how long it has been down when the window starts."""
    from builder.search import bosses, models

    per_s, cap, mode = growth
    rate, metres, how = bosses.relocations(stats, "headline", gain=False)
    body = bosses.hit_radius(stats)[0]
    if rate <= 0 or metres <= 0 or seconds <= 0:
        return 1.0, f"the boss taken to stay in it ({how})"
    steps, gone, inside = models.CLOUD_GROWTH_STEPS, 0.0, 0.0
    each = seconds / steps
    for i in range(steps):
        reach = models.cloud_grown_radius(radius, age + (i + 0.5) * each, per_s, cap, mode) + body
        k = rate * (math.exp(-reach / metres) if moves == "exponential" else float(metres > reach))
        inside += math.exp(-(gone + k * each / 2)) / steps
        gone += k * each
    return inside, (f"{inside:.0%} of {seconds:g} s inside a {radius:.3g} m ground that grows {per_s:g}% {mode} a second, at most "
                    f"{cap:g}% ({ENCROACHING_GROUND}; the boss's {rate * 60:.1f} moves a minute, {metres:g} m each, LOW; {how})")


def encroached_of(build: Any) -> set[str]:
    """`encroached` of a build; none for a stand-in without groups."""
    try:
        return encroached(build.groups())
    except Exception:  # noqa: BLE001 (a stand-in build without groups)
        return set()


# --- U59: Volatile Sparks and Volatile Ice fill the boss's Electrocute and Freeze bars ------------------------------------------
#
# The game (27643583): TriggeredChargedflameLightningHitPlayer base_lightning_damage_can_electrocute, a hit every 500 ms on the
# Ignited boss, active_skill_hit_damage_electrocute_multiplier_+permyriad_final_per_1%_of_target_ailment_threshold_being_dealt_
# by_ignite_per_second 500: 5% more buildup for each 1% of his Ailment Threshold the Ignite deals a second. Frostflame's ice (the
# bracers') has the same stat for Freeze. The hits' damage was counted (r10_gemr1.ignite_latch_for), their buildup wasn't: the
# hidden skill has no rate of its own, so conditions.buildup_others never sees it (checked: that function's rows and
# ignite_latch_for's own "not counted" note; poe2db's Chargedflame page as GEMR9 quoted it, 16 Dec).
#
# The rate is the build's own: 2 hits a second over the share of the fight the boss is Ignited under the lock. The Ignite's DPS
# is the mean of the build's Ignites by how often each lands (one lands and blocks the others). Left out: an add's or a pack
# monster's own bars. Frostflame Nova's ice has its own reader (assumptions.frostflame_freeze).
LATCH_BARS = {"Frostflame": ("Freeze", "TriggeredFrostfireColdHitPlayer",
                             "active_skill_hit_damage_freeze_multiplier_+permyriad_final_per_1%_of_target_ailment_threshold_"
                             "being_dealt_by_ignite_per_second"),
              "Chargedflame": ("Electrocute", "TriggeredChargedflameLightningHitPlayer",
                               "active_skill_hit_damage_electrocute_multiplier_+permyriad_final_per_1%_of_target_ailment_"
                               "threshold_being_dealt_by_ignite_per_second")}


def latch_fill(res: str, row: dict | None, hits: float, ignites: list[tuple[float, float]], threshold: float) -> dict:
    """{bar: bars a second at PoB's threshold, "how": text} of the hidden hit `row` (its useRates row) at `hits` a second;
    `ignites` = (applications a duration, Ignite DPS) of each skill that Ignites the boss. {} when it fills nothing."""
    from builder.search import live_stats, models

    if res not in LATCH_BARS:
        return {}
    bar, stat_set, stat = LATCH_BARS[res]
    each = models.number((row or {}).get(f"{bar}BuildupAvg")) / 100
    landed = sum(p for p, _ in ignites if p > 0)
    if each <= 0 or hits <= 0 or landed <= 0:
        return {}
    burn = sum(p * max(dps, 0.0) for p, dps in ignites if p > 0) / landed
    share = 100 * burn / threshold if threshold > 0 else 0.0
    more = 1 + live_stats.value(stat_set, stat, 500.0) / 10000 * share
    return {bar: hits * each * more,
            "how": f"{res}'s hidden hit {hits:.2f} a second while the boss is Ignited x {bar} {each:.2%} of the bar a hit x {more:.3f} "
                   f"(5% more for each 1% of his Ailment Threshold the Ignite deals a second: {share:.2f}%)"}
