"""(MISSING10) Rows of scratch/manager/MISSING_LIST.md that had no reader. Each section is headed with its row.

Every section says what it reads and what it leaves out. Rates come from the build; no source gives 0 with a note.
"""

from __future__ import annotations

import math
import re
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


# --- U72: Thunderstorm's quality makes Drenched stronger ------------------------------------------------------------------------
#
# The game (27643583): ThunderstormPlayer's quality gives active_skill_drenched_magnitude_+%_final, 1 for each 1% (20 at 20%).
# KeywordPopups Drenched: 50% more chance to Shock, 25% more Freeze buildup. PoB maps the two and not the magnitude (checked:
# SkillStatMap.lua and git grep of the stat over builder, engine and ledger; poe2db not read). Read into models.drenched_model,
# which already holds Drenched to the share of the fight a storm is on the boss. Not counted: packs and adds in the storm, and
# Tasalio's Charge's own Drenched.
DRENCHED_MAGNITUDE = "active_skill_drenched_magnitude_+%_final"


def drenched_stronger(level_stats: dict | None) -> float:
    """% more effect of Drenched from the skill's own stats, its quality in."""
    from builder.search import models

    return max(models.number((level_stats or {}).get(DRENCHED_MAGNITUDE)), 0.0)


# --- U63: Liberator's Chariot's own Banner ----------------------------------------------------------------------------------------
#
# The game (MountedChargeBannerAuraPlayer, 27643583): mounted_charge_banner_stun_threshold_+% 50, ..._base_movement_velocity_+% 10,
# ..._hit_damage_stun_multiplier_+% 50; 4.5 m, 10 s once placed. The skill's text: "Provides a Banner Aura while Channelling which is
# placed when the charge ends". Counted for you over the charges and the time each placed Banner stands where you fight
# (knight.standard_sources: the Chariot's own charges, a melee main following the boss out of its area). Left out: your minions
# in it, and a Chariot that is the main skill (its charges aren't read here).
CHARIOT_ENTRY = "model-missing10-chariot-banner"
CHARIOT_BANNER_SET = "MountedChargeBannerAuraPlayer"
CHARIOT_BANNER = (("mounted_charge_banner_hit_damage_stun_multiplier_+%", 50.0, "increased Stun Buildup"),
                  ("mounted_charge_banner_stun_threshold_+%", 50.0, "increased Stun Threshold"),
                  ("mounted_charge_banner_base_movement_velocity_+%", 10.0, "increased Movement Speed"))


def chariot_banner(source: dict | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `source` = knight.standard_sources' row of the Chariot ({uses, stands, charging}); None: it isn't used."""
    from builder.search import live_stats, models

    if not source:
        return [], []
    uses, stands, charging = (max(models.number(source.get(k)), 0.0) for k in ("uses", "stands", "charging"))
    up = min(uses * (stands + charging), 1.0)
    each = [(live_stats.value(CHARIOT_BANNER_SET, stat, typed), what) for stat, typed, what in CHARIOT_BANNER]
    mods = [models.line(f"1% {what}", n * up, tag=CHARIOT_ENTRY) for n, what in each if n * up > 0]
    said = ", ".join(f"{n:g}% {what}" for n, what in each)
    return mods, [{
        "label": "Liberator's Chariot's Banner*", "value": f"{up:.0%} of the fight", "entry": CHARIOT_ENTRY, "confidence": "MEDIUM-LOW",
        "basis": f"{said} in its Banner's area, at {up:.0%}: {uses:.3f} charges a second, the Banner with you for the {charging:.2f} s "
                 f"charge and then {stands:.1f} s where you fight. Your minions in it aren't counted",
        "play": "Charge as soon as Glory is full and stay near the Banner the charge leaves behind"}]


# --- U62: Dart Traps Maim the boss, and their quality makes that Maim stronger ----------------------------------------------------
#
# The game (ReleaseDartsPlayer, 27643583): global_maim_on_hit; quality maim_effect_+%, 1 for each 1%. KeywordPopups Maim: 30%
# slower Movement Speed, 15% reduced Evasion, 4 s. infiltrator.labyrinth_model counted the darts' damage and named the Maim as not
# counted; it is entered as an Infiltrator node's skill, so conditions' reader of a skill's own Maim (models.more_maim) has no
# group to read it from (checked: labyrinth_model's own note and infiltrator.NODES' lines; poe2db not read).
# Counted: the share of the fight the boss is Maimed by the darts that hit him, at the build's detonations, each 4 s; the
# quality's extra Evasion at the same share. Left out: the slower boss (no reader of his walking speed takes Maim: UNVERIFIED),
# the darts that hit adds and packs, and their Poison.
MAIM_SECONDS, MAIM_EVASION, MAIM_ENTRY = 4.0, 15.0, "model-missing10-dart-maim"


def dart_maim(darts_a_second: float, quality_effect: float = 0.0) -> tuple[tuple[float, str] | None, list[dict]]:
    """((share of the fight the boss is Maimed, how) or None, mods for the part beyond a plain Maim)."""
    from builder.search import models

    if darts_a_second <= 0:
        return None, []
    up = min(darts_a_second * MAIM_SECONDS, 1.0)
    how = f"Dart Traps Maim: {darts_a_second:.2f} darts a second on the boss, {MAIM_SECONDS:g} s each: {up:.0%} up"
    extra = MAIM_EVASION * max(quality_effect, 0.0) / 100 * up
    if extra <= 0:
        return (up, how), []
    return ((up, how + f"; quality makes it {quality_effect:g}% stronger"),
            [models.raw_mod("Evasion", "INC", -extra, tag=MAIM_ENTRY, enemy=True)])


def dart_quality(build: Any) -> float:
    """% stronger Maim from Dart Traps' own quality; 0 where the build holds them as a passive's line and not as a skill."""
    from builder.search import models

    try:
        rows = build.call("activeSkills", levelStats=["Dart Traps"])["skills"]
    except Exception:  # noqa: BLE001 (a stand-in build)
        return 0.0
    return max((models.number((r.get("levelStats") or {}).get("maim_effect_+%")) for r in rows
                if r.get("name") == "Dart Traps" and not r.get("disabled")), default=0.0)


def dart_maim_of(build: Any) -> tuple[float, str] | None:
    """The share infiltrator.labyrinth_model published for this build (it clears it when the node isn't taken)."""
    return getattr(build, "dart_maim", None)


# --- U78, U75: skills whose extra Projectiles become Stages ----------------------------------------------------------------------
#
# The game (27643583). ShardOfWinterPlayer / ArohonguiBloodMoonPlayer: "grows each time you recast this spell", 10 Stages at most,
# "Modifiers to number of Projectiles instead apply to number of Stage accumulated", radius 1.2 / 1.0 m and 0.1 / 0.2 m more a Stage
# (winter_fusillade_*). Arohongui's: 10% chance to Bleed a Stage; its Freeze Buildup line reads "50% increased ... per Stage" while
# the stat is named ..._while_at_maximum_stages: the lower reading is scored (only at the maximum), the text's is a row.
# CrushingEarthPlayer: crushing_earth_max_stages_per_additional_projectile 1, 15% more area and 20% more Stun Buildup a Stage.
#
# Before: the Shard's impact kept its first size whatever the recasts (an UNDERCOUNT on packs), and PoB gave it one more projectile
# for each extra Projectile, which the clear score took as that many more impacts (an OVERCOUNT on packs). Crushing Earth's
# maximum stayed 4, and its larger, harder hit was named and not counted (checked: r10_gemr1.crushing_earth_for's own "Not
# counted" line and models.ember_fusillade_model's "no damage" one; git grep winter_fusillade / crushing_earth over builder).
#
# The recasts are the build's own: those that end within the hover at PoB's cast speed. They cost nothing PoB hasn't counted: its
# mana reads a cast at every use. The first cast is taken as no Stage (the lower reading).
STAGE_ENTRY = "model-missing10-stages-from-projectiles"
SHARD_SETS = {"Shard of Winter": "ShardOfWinterPlayer", "Arohongui's Bloodmoon": "ArohonguiBloodMoonPlayer"}
BLOODMOON_BLEED = "arohongui_blood_moon_bleed_chance_%_per_stage"
BLOODMOON_FREEZE = "arohongui_blood_moon_hit_damage_freeze_multiplier_+%_while_at_maximum_stages"


def grown_shard(name: str, speed: float, hover: float, added: float) -> tuple[list[dict], str, int]:
    """(mods, text, Stages) of the shard `name` recast through its `hover` (s) at `speed` casts a second, with `added` extra
    Projectiles in the build. ([], "", 0) for another skill."""
    from builder.search import live_stats, models

    stat_set = SHARD_SETS.get(name)
    if stat_set is None:
        return [], "", 0
    base = live_stats.value(stat_set, "active_skill_base_area_of_effect_radius", 12.0)
    each = live_stats.value(stat_set, "winter_fusillade_radius_+_per_stage", 1.0)
    most = int(live_stats.value(stat_set, "winter_fusillade_maximum_number_of_stages", 10.0) + max(added, 0.0) + 1e-9)
    stages = min(int(max(speed, 0.0) * max(hover, 0.0) + 1e-9), most)
    mods = []
    if added > 0:  # (its extra Projectiles are Stages, not impacts)
        mods.append(models.raw_mod("NoAdditionalProjectiles", "FLAG", 1, name, tag=STAGE_ENTRY))
    if stages <= 0 or base <= 0:
        return mods, "No recast fits its hover: no Stage", 0
    wide = 1 + each * stages / base
    mods.append(models.raw_mod("AreaOfEffect", "MORE", 100 * (wide ** 2 - 1), name, tag=STAGE_ENTRY))
    text = (f"{stages} recasts in its {hover:.2f} s hover: {stages} of {most} Stages, its impact {wide:.2f}x as wide "
            f"({base / 10:.1f} m + {each / 10:.1f} m a Stage): more of a pack or of the boss's adds in it, nothing on a lone boss")
    if name == "Arohongui's Bloodmoon":
        bleed = live_stats.value(stat_set, BLOODMOON_BLEED, 10.0)
        freeze = live_stats.value(stat_set, BLOODMOON_FREEZE, 50.0)
        mods.append(models.raw_mod("BleedChance", "BASE", bleed * stages, name, tag=STAGE_ENTRY))
        if stages >= most:
            mods.append(models.raw_mod("EnemyFreezeBuildup", "INC", freeze, name, tag=STAGE_ENTRY))
        text += (f". {bleed * stages:g}% chance to Bleed. Freeze Buildup {freeze:g}% higher only at all {most} Stages; row: the "
                 f"text's \"per Stage\", {freeze * stages:g}% here")
    return mods, text, stages


def crushing_top(top: int, added: float) -> int:
    """Crushing Earth's maximum Stages with the build's `added` extra Projectiles."""
    from builder.search import live_stats

    each = live_stats.value("CrushingEarthPlayer", "crushing_earth_max_stages_per_additional_projectile", 1.0)
    return top + int(max(added, 0.0) * each + 1e-9)


def crushing_stage_mods(name: str, stages: int) -> tuple[list[dict], str]:
    """(mods, text): Crushing Earth's area and Stun Buildup at the `stages` it is released at."""
    from builder.search import live_stats, models

    if stages <= 0:
        return [], "no Stage, so no larger area or Stun Buildup"
    area = stages * live_stats.value("CrushingEarthPlayer", "crushing_earth_area_of_effect_+%_final_per_stage", 15.0)
    stun = stages * live_stats.value("CrushingEarthPlayer", "crushing_earth_stun_buildup_+%_final_per_stage", 20.0)
    return ([models.raw_mod("AreaOfEffect", "MORE", area, name, tag=STAGE_ENTRY),
             models.raw_mod("EnemyHeavyStunBuildup", "MORE", stun, name, tag=STAGE_ENTRY)],
            f"{area:g}% more area and {stun:g}% more Stun Buildup a hit")


# --- U71: Volt's Chains ----------------------------------------------------------------------------------------------------------
#
# SupportVoltPlayer (27643583): "Supported Skills Chain 1 time per 40 Voltaic Charge consumed" (support_static_charge_X_chains_per_
# 40_charge 1), 4 Charge a metre, 40 at most: a use Chains once after 10 m. models.volt_model counts the extra Lightning; this
# stat had no reader (checked: git grep static_charge over builder, engine and ledger: volt_model's own three stats).
#
# When a use holds 40: every use, where the build's moves in the fight fill it (volt_model's Charge a use); on a map also a pack's
# first use, where the walk to it does. The clear score's walk is a mean of about 7 m (LOW), so most builds read 0; the row
# gives the first use with a full 10 m. On a lone boss a Chain finds nobody; with adds it reaches one of them, not the boss.
VOLT_CHAIN_STAT = "support_static_charge_X_chains_per_40_charge"
VOLT_CHAIN_KEY = "volt_chain"  # (volt_model's note: (Charge a use, Charge a metre, the most, Chains for each 40))
VOLT_CHAIN_ENTRY = "model-missing10-volt-chains"
VOLT_CHAIN_LABEL = "Volt: Chains once for each 40 Voltaic Charge a use spends*"


def volt_chains(charge: float, metre: float, most: float, each: float, walk: float = 0.0, uses: float = 0.0
                ) -> tuple[float, float]:
    """(Chains a use on average, the same with a full Charge at each pack's first use): `charge` a use in the fight, `walk` metres
    to the next pack, `uses` a pack takes (0: no map)."""
    steady = int(min(charge, most) / 40 + 1e-9) * each
    full = int(most / 40 + 1e-9) * each
    if uses <= 0:
        return steady, steady
    first = max(int(min(metre * max(walk, 0.0), most) / 40 + 1e-9) * each, steady)
    share = min(1 / max(uses, 1.0), 1.0)
    return steady + (first - steady) * share, steady + (full - steady) * share


def volt_on_packs(build: Any, notes: list[dict], forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(Chains a projectile to add to the clear score, notes); takes volt_model's key off its note."""
    from builder.search import missing6, objective, packs
    from builder.search.models import number

    seen = next((n.pop(VOLT_CHAIN_KEY) for n in notes if isinstance(n, dict) and VOLT_CHAIN_KEY in n), None)
    if not seen or VOLT_CHAIN_ENTRY in forbidden or not missing6.clears(build):
        return 0.0, []
    charge, metre, most, each = seen
    kills = packs.kill_stats(build)
    stats = build.call("stats", fields=["Speed", objective.USE_SHARE])
    speed = (number(stats.get("Speed")) or 1.0) * objective.use_share(stats)
    from builder.search import usage

    walk = number(kills.get("_map_walk")) or objective.TRAVEL_SECONDS * usage.BASE_RUN  # (the clear score's own walk)
    uses = max(number(kills.get("_map_fight")) * speed, 1.0)
    got, full = volt_chains(charge, metre, most, each, walk, uses)
    return got, [{"label": VOLT_CHAIN_LABEL, "value": f"{got:.2f} Chains a use on packs", "confidence": "LOW",
                  "entry": VOLT_CHAIN_ENTRY,
                  "basis": (f"{charge:.0f} Charge a use in the fight, {min(metre * walk, most):.0f} from the {walk:.1f} m to the next "
                            f"pack; a Chain needs 40 in one use. Row: each pack's first shot with a full {most:g}: {full:.2f}. "
                            "0 on a lone boss"),
                  "play": f"Walk or roll {40 / metre:.0f} m before the first shot at a pack: it Chains to one more monster"}]


# --- U73: Blade Plunge's charged explosions --------------------------------------------------------------------------------------
#
# BladePlungePlayer (27643583; the text in blade_plunge_statset_1): "Charged Blade explosions Convert 60% of Physical damage to
# Lightning damage and fire lightning bolts at nearby enemies" (plunging_blade_physical_damage_%_to_convert_to_lightning_when_blade_
# is_charged 60; the "Lightning Bolts" set, 100% converted, blade_pillar_number_of_beams_to_create 5).
#
# Before: builder/preview/plunge.py named the bolts and counted neither (an UNDERCOUNT), and the search could pick the bolts' set as
# the skill's own damage, a bolt at every plunge with every Blade charged and no plunge hit (an OVERCOUNT, mechr1.charged_set_note's
# own LOW). Now that set is never the choice, and the bolts are added to the plunge.
#
# The conversion's worth is PoB's own: its two sets are the same attack, one all Physical and one all Lightning, so their damage over
# their multipliers says what 100% is worth on this build, up or down; 60% is that share of it. A Blade is charged when a beam of
# the build's other skills has reached it since it was made (mechr1.blade_beam_rate); no beam maker: 0.
# A lone boss takes one bolt an explosion (the lower reading: "at nearby enemies", 5 at most); all five are a row.
PLUNGE_BOLTS = (0.22, 0.24, 0.27, 0.29, 0.32, 0.34, 0.37, 0.39, 0.41, 0.43, 0.46, 0.49, 0.52, 0.55, 0.58, 0.62, 0.66, 0.7, 0.75, 0.8,
                0.85, 0.91, 0.97, 1.03, 1.1, 1.17, 1.25, 1.33, 1.42, 1.52, 1.62, 1.73, 1.84, 1.97, 2.1, 2.24, 2.39, 2.54, 2.71, 2.89)


def charged_share(charges: float, seconds: float, taken: float = 0.0) -> float:
    """Of Blades made evenly over `seconds`, those charged at the end: a beam reached them, at `charges` a Blade a second (evenly
    spread), and nothing took the charge since (`taken` a second: slash_beams)."""
    both = max(charges, 0.0) + max(taken, 0.0)
    x = both * max(seconds, 0.0)
    return max(charges, 0.0) / both * (1 - (1 - math.exp(-x)) / x) if x > 1e-9 else 0.0


def charged_plunge(sets: dict[str, float], level: int | None, share: float, dps: float, booms: float) -> tuple[float, str]:
    """(added DPS, how) of `share` of the explosions charged: `dps` theirs uncharged, `booms` on the boss a second; `sets` = PoB's
    average damage of the "Explosion" and "Lightning Bolts" sets."""
    from builder.preview import plunge
    from builder.search import live_stats

    i = min(max(int(level or 20), 1), len(PLUNGE_BOLTS)) - 1
    plain, bolt = max(sets.get("Explosion", 0.0), 0.0), max(sets.get("Lightning Bolts", 0.0), 0.0)
    if share <= 0 or plain <= 0:
        return 0.0, ""
    pct = live_stats.value("BladePlungeFinalExplosionPlayer", "plunging_blade_physical_damage_%_to_convert_to_lightning_when_blade_is_"
                           "charged", 60.0) / 100
    whole = (bolt / PLUNGE_BOLTS[i]) / (plain / plunge.EXPLOSION_MULT[i])
    turned, bolts = share * dps * pct * (whole - 1), share * booms * bolt
    return turned + bolts, (f"{share:.0%} of them charged by the build's beams: {pct:.0%} of their Physical damage as Lightning is "
                            f"worth x{1 + pct * (whole - 1):.3f} here ({turned:+,.0f} DPS), and one bolt each on the boss "
                            f"({bolts:,.0f} DPS; row: all 5 bolts, {5 * bolts:,.0f})")


# --- U57: Charged Slash and the Blades' charge -----------------------------------------------------------------------------------
#
# ChargedSlashPlayer (27643583): "Charges Buried Blades on Hit"; its Readied Spin carries lightning_assault_consume_charged_from_
# buried_blade_if_have_been_charged_for_duration_ms 1000. No text says what the spin gets for a charge (checked: the export's
# StatDescriptions hold neither the id nor a line for it; poe2db's Charged_Slash page shows the bare id, 25 Dec 2026): not counted.
#
# Before: a side Charged Slash charged no Blade at all, since PoB gives its slash no Chain (an UNDERCOUNT). Now its plain slashes
# charge every Blade they hit (the Blades stand at the boss it strikes: LOW), and its Readied Spins take the charge off instead: the
# lower reading twice, as the spin may charge them again and leaves a charge younger than 1 s alone.
CHARGED_SLASH = "Charged Slash"


def slash_beams(beams: list[tuple], readied: Any, blades: float) -> tuple[list[tuple], float]:
    """(`beams` with Charged Slash's plain slashes reaching all `blades`, the times a second its Readied Spins take a Blade's
    charge); `readied(uses)` = the share of its uses made from Ready Stance."""
    out, taken = [], 0.0
    for name, uses, reach, why in beams:
        if name == CHARGED_SLASH and uses > 0:
            r = min(max(float(readied(uses)), 0.0), 1.0)
            taken += uses * r
            reach, why = blades, f"{why}; its slash charges each Blade it hits" + (
                f"; {r:.0%} of its uses are Readied Spins, which take the charge" if r > 0 else "")
            uses *= 1 - r
        out.append((name, uses, reach, why))
    return out, taken


def charged_time(life: float, charge: float, charges: float, taken: float) -> float:
    """mechr1.blade_charged_time where something also takes the charge `taken` times a second."""
    from builder.search import mechr1

    both = max(charges, 0.0) + max(taken, 0.0)
    return max(charges, 0.0) / both * mechr1.blade_charged_time(life, charge, both) if both > 0 else 0.0


# --- U65: Soul Extraction slows what it channels at --------------------------------------------------------------------------------
#
# SoulExtractionPlayer (27643583): blight_movement_speed_+%_final_per_sec -5, ..._cap -30. No description line shows it, in the export
# or on poe2db (its Soul_Extraction page lists the bare ids, 25 Dec 2026), so that it is the target's speed is read from the name:
# yours has its own stat there, movement_speed_+%_final_while_performing_action (LOW). Entered as the other movement Slows on the
# boss are (models.MOVE_SLOWS), at its mean over a hold: 5% more each second, 30% from the sixth.
SOUL_SLOW, SOUL_SLOW_MOST = 5.0, 30.0


def soul_slow(held: float) -> float:
    """The mean Slow (%) of a Soul Extraction channel held `held` seconds."""
    full = SOUL_SLOW_MOST / SOUL_SLOW
    if held <= 0:
        return 0.0
    return SOUL_SLOW * held / 2 if held <= full else SOUL_SLOW_MOST * (1 - full / (2 * held))


# --- U69: a Charge for each enemy the skill itself kills -----------------------------------------------------------------------------
#
# Rending Dash and Cull the Weak (Frenzy), Killing Palm (Power): "Each enemy killed by this dash / strike grants a ... Charge, with
# higher Rarity monsters granting additional Charges": 1 / 2 / 3 on a Normal or Magic / a Rare / a Unique (their
# skill_grant_X_..._charges_against_..., 27643583; Boneshatter's are on a Heavy Stun: r10_mechc2). The reader gave Rending Dash
# none: its text's "Blood Loss lose extra life" met the filter for lines that lose Charges (an UNDERCOUNT). The other two took EVERY
# kill of the build, whatever skill made it (an OVERCOUNT beside another main skill), and 1 for a Rare. Now: a main skill has the
# build's kills, on a map its own share of them (every_kill's; TRAIN194, A67-628, an OVERCOUNT); beside another main one kill a use
# at most (the lower reading: Killing Palm and Cull The Weak go on to "other Cullable targets in range", the row). A boss's own
# death ends the fight, and its adds are Normal (bosses.kill_stats).
KILLER_KEY = "_killer_uses"  # Conditions' stats key: {name: its uses a second, None as the main skill}
KILLERS = {"Rending Dash": ("Frenzy", "RendingDashPlayer", r"each enemy killed by this dash"),
           "Cull The Weak": ("Frenzy", "CullTheWeakPlayer",
                             r"(?:each enemy killed by this strike|if this attack kills at least one enemy,) (?:it )?grants (?:you )?a frenzy"),
           "Killing Palm": ("Power", "KillingPalmPlayer", r"each enemy killed by this strike grants a power")}


def killer_of(text: str) -> str | None:
    """The skill whose own kills the description pays for, None for any other line."""
    return next((n for n, (_, _, words) in KILLERS.items() if re.search(words, str(text), re.I)), None)


def killer_uses(conditions: Any, texts: list[str]) -> dict[str, float | None]:
    """{name: uses a second} of the KILLERS among the build's descriptions; None for the main skill."""
    names = {n for t in texts if (n := killer_of(t))}
    side = names - {conditions.main_skill}
    uses = conditions._group_uses(conditions.build.call("groups")["groups"], side) if side else {}
    return {n: uses.get(n, conditions._chosen_use(n)) if n in side else None for n in names}


def killer_charges(name: str, kills: float, how: str, stats: dict) -> tuple[float, str]:
    """(Charges a second, how) from the `kills` a second the build makes."""
    from builder.search import live_stats, missing4, models

    kind, stat_set, _ = KILLERS[name]

    def grants(rarity: str, typed: float) -> float:
        return models.number(live_stats.value(stat_set, f"skill_grant_X_{kind.lower()}_charges_against_{rarity}_monsters", typed))

    each, tail = grants("normal_and_magic", 1.0), ""
    if m4_map := stats.get(missing4.MAP_KEY):
        rare = min(max(models.number(m4_map.get("rare")), 0.0), 1.0)
        each = each * (1 - rare) + grants("rare", 2.0) * rare
        tail = f" x {each:.2f} Charges a kill ({rare:.0%} of a map's monsters are Rare: {grants('rare', 2.0):g} each)"
    uses = (stats.get(KILLER_KEY) or {}).get(name)
    if uses is None or kills <= 0:
        own = min(max(models.number((m4_map or {}).get("main_share", 1.0)), 0.0), 1.0)
        part = f", {own:.0%} of them by {name} itself (its share of the damage, LOW)" if own < 1 else ""
        return kills * own * each, f"{how}{part}{tail}"
    made = min(kills, uses)
    size = models.number((m4_map or {}).get("size")) if m4_map else 0.0
    row = f"; row: every monster of a pack of {size:.1f}: {min(kills, uses * size) * each:.2f}/s" if size > 1 else ""
    return made * each, (f"{made:.3f}/s by {name} itself: one a use at most ({uses:.3f} uses/s), of the build's {how}{tail}{row} "
                         "(LOW: it's pressed on an enemy low enough to Cull)")


# --- U74: Parry's Light Stuns --------------------------------------------------------------------------------------------------------
#
# Every Parry carries always_light_stun (ParryPlayer, ParrySwordPlayer, ParrySwordTwoHandPlayer, ParryDaggerPlayer, 27643583), and
# models.bash_light_stuns (MECHD15) stops the boss with the buckler's. New: 1.0's dual-sword Parry too (mechr1.sword_parry; an
# UNDERCOUNT); "if you've Stunned an Enemy Recently" reads these Stuns (conditions._stunned_enemy_recently; an UNDERCOUNT: only the
# main skill's hits before); and the buckler's Parry from Ready Stance ("causes you to dash to the target before Parrying them": its
# second set, ParryDashPlayer) ignores always_light_stun for light_stun_on_hit_once_every_X_ms_per_target 6000, so a build with a
# Ready Stance skill Light Stuns the boss once in 6 s at most (an OVERCOUNT of one in 5 s; how many of its parries come from the
# stance isn't read, so all do: the lower reading).
BASH_KEY = "_bash_light_stuns"  # Conditions' stats key: models.bash_light_stuns' answer
PARRY_DASH_EVERY = 6.0
PARRY_DASH_WHY = f"from Ready Stance it dashes and Light Stuns a target once every {PARRY_DASH_EVERY:g} s"


def ready_enters() -> tuple[str, ...]:
    """The skills that enter Ready Stance."""
    from builder.search import r10_models10

    return r10_models10.READY_ENTERS


# --- U77: Whispers of the Damned's shared fate on a map's packs ------------------------------------------------------------------------
#
# WhispersOfTheDamnedPlayer (27643583; the text in whispers_of_the_damned): "Links enemies' fates for 8 second duration", "Chaos damage
# taken by a linked target causes other linked targets to lose Life equal to 25% of damage taken", "10% less life loss per linked
# target, up to 50%", 6 m, cooldown 6 s. builder/preview/whispers.py counts its Empowered Attacks; the links counted 0 everywhere.
#
# A lone boss has no one to share with. An add linked to a boss loses Life when he does, which is no damage to him. On a pack each
# monster your Chaos damage reaches costs every other linked one that share of it: a clear-only credit (objective.CLEAR_ADDED_NOTE).
# Chaos damage here is the main skill's own (its hits' Chaos part, its Poison, its Chaos damage over time). Left out, the lower
# reading: a minion main's, other skills', and what the lost Life saves on a Rare.
FATE_ENTRY = "model-missing10-shared-fate"
FATE_SHARE, FATE_LESS, FATE_MOST, FATE_SECONDS, FATE_METRES = 0.25, 0.10, 0.50, 8.0, 6.0


def fate_share(linked: float) -> float:
    """What each other linked monster loses of one's Chaos damage, with `linked` alive."""
    return FATE_SHARE * (1 - min(FATE_LESS * linked, FATE_MOST))


def fate_gain(linked: float, targets: float) -> float:
    """The Life the others lose per Chaos damage on one, at its mean while a pack of `linked` dies `targets` at a time."""
    step, left, got = max(targets, 1.0), linked, []
    while left > 0:
        got.append(max(left - 1, 0.0) * fate_share(left))
        left -= step
    return sum(got) / len(got) if got else 0.0


def within(pack: float, reach: float, away: float) -> float:
    """The part of a circle of radius `pack` inside one of radius `reach` whose centre is `away` from its own."""
    if away + pack <= reach:
        return 1.0
    if away >= pack + reach:
        return 0.0
    rows, inside = 200, 0
    seen = 0
    for i in range(rows):
        y = pack * (2 * (i + 0.5) / rows - 1)
        for j in range(rows):
            x = pack * (2 * (j + 0.5) / rows - 1)
            if x * x + y * y <= pack * pack:
                seen += 1
                inside += (x + away) ** 2 + y * y <= reach * reach
    return inside / seen


def chaos_dps(stats: dict) -> float:
    """The Chaos part of the main skill's DPS on one target: its hits', its Poison and its Chaos damage over time."""
    from builder.search import models

    hits = models.typed_averages(stats)
    total = sum(h for h, _ in hits.values())
    part = hits["Chaos"][0] / total if total > 0 else 0.0
    return (models.number(stats.get("TotalDPS")) * part
            + models.chaos_dot_share(stats) * models.number(stats.get("CombinedDPS")))


def shared_fate(build: Any, main: Any, forbidden=frozenset()) -> list[dict]:
    """The note (with its clear-only credit) of the links on the clear score's pack; [] without the skill or a pack."""
    from builder import rules10
    from builder.preview import whispers
    from builder.search import conditions, missing6, models, objective, packs

    if main is None or FATE_ENTRY in forbidden or not rules10.on() or not missing6.clears(build):
        return []
    if (group := whispers._group(build)) is None:
        return []
    rate = next((r for r in build.call("useRates", indices=[group["index"]])["rates"] if r.get("name") == whispers.WHISPERS), None)
    cries, why, _ = conditions.skill_use_rate(rate, models.press_choices(build)) if rate else (0.0, "no rate read", True)
    stats = build.call("stats", fields=[*dict.fromkeys((*packs.KILL_FIELDS, *objective.CLEAR_PARTS, *models.VOLATILITY_STATS, *models.TYPED_FIELDS,
                                                        "TotalDPS", "EffectiveMovementSpeedMod", packs.USE_SHARE))])
    stats = {**stats, **packs.own_chains(build)}
    damage, chaos = objective.main_dps(stats), chaos_dps(stats)
    note = {"label": "Whispers of the Damned: a pack shares its Chaos damage*", "confidence": "LOW", "entry": FATE_ENTRY}
    if damage <= 0 or chaos <= 0 or cries <= 0:
        return [{**note, "value": "0", "basis": (f"it isn't cried ({why})" if cries <= 0 else
                                                 f"{main.name} deals no Chaos damage, so linked monsters share nothing"),
                 "play": "Cry it beside a pack and deal Chaos damage: without either the links do nothing"}]
    chaos = min(chaos, damage)
    got = objective.clear_estimate(stats, damage)
    targets, uses = got["targets"], max(models.number(got["uses_per_second"]), 1e-3)
    size, radius = objective.PACK_SIZE, objective.PACK_RADIUS / 10
    fight = size / targets * (objective.MONSTER_LIFE / damage + 1 / uses)
    every = objective.MONSTER_LIFE * size / got["score"]
    linked = size * within(radius, FATE_METRES, radius)  # (cried from the pack's edge)
    packs_cried, held = min(cries * every, 1.0), min(FATE_SECONDS / fight, 1.0)
    added = chaos * fate_gain(linked, targets) * linked / size * packs_cried * held
    return [{**note, "value": f"+{added:,.0f} DPS while clearing", objective.CLEAR_ADDED_NOTE: added,
             "basis": (f"cried from the edge of a pack of {size:g} it links {linked:.1f} within {FATE_METRES:g} m for {FATE_SECONDS:g} s; "
                       f"each loses {FATE_SHARE:.0%} of the others' Chaos damage taken, {FATE_LESS:.0%} less a linked monster (at most "
                       f"{FATE_MOST:.0%} less): {fate_gain(linked, targets):.2f} x {main.name}'s {chaos:,.0f} Chaos DPS on average as the pack "
                       f"dies {targets:.1f} at a time, on {packs_cried:.0%} of the packs ({cries:.3f} cries/s, a pack every {every:.1f} s) and "
                       f"{held:.0%} of each fight. 0 on a lone boss"),
             "play": f"Cry it as you reach a pack, then deal Chaos damage: +{added:,.0f} DPS' worth of clearing, without it 0"}]


# --- A67-615: Poisons against a Slowed boss, with more than one Slow on him ------------------------------------------------------------------
#
# "% increased Duration of Poisons you inflict against Slowed Enemies" (models.POISON_VS_SLOWED): Path of Building's Slowed is on or
# off, so each timed Slow the tool enters takes the line back to its OWN share of the fight (models.slowed_take_back, the Bitter Dead
# rune, Herald of Plague's Hinder, Reprieve). Two of them took it back twice (Reprieve 10% and a rune 50%: below 0), and one beside a
# Slow that stays took it down to its own share (AUDIT112's A67-615: too low). The boss is Slowed while ANY of them holds, so the
# line gets one share, 1 - (1 - a) x (1 - b) ..., each on its own clock. The Slows Path of Building enters itself count at their
# shares too: the Chilled, Maimed and Hindered boxes (conditions publishes them as Build.slow_shares), Temporal Chains while he is
# Cursed, and Slows with no take-back (all fight, a tamed beast's Hinder aura its share alive). The Hindered box already holds the
# Herald's share. A build with one of those boxes alone and part of the fight had the whole line (too HIGH): its share now.
SLOWED_ENTRY = "model-missing10-slowed-poisons"
SLOWED_BY = {"TornadoSlow": "the Tornado", "MoveSlow": "your main skill's ground", "SporeSlow": "the Cultist Archer's pods",
             "BitterRune": "Bitter Dead's runes", "HeraldHinder": "Herald of Plague's Hinder", "model-missing9-reprieve": "Reprieve"}
IN_PRESENCE_SLOWED = re.compile(r"^Enemies in your Presence are Slowed by \d+(?:\.\d+)?%$", re.I)


def slow_shares(build: Any, texts: list[str]) -> dict[str, float]:
    """The share of the fight each Slow Path of Building enters itself is on the boss."""
    from builder.search import conditions, models

    shares = {name: up for name, up in (getattr(build, "slow_shares", None) or {}).items() if up > 0}
    if any(g.get("name") == "Temporal Chains" and g.get("enabled", True) for grp in build.groups() or [] if grp.get("enabled") is not False
           for g in grp.get("gems") or []):
        shares["Temporal Chains"] = models.number((getattr(build, "enemy_shares", None) or {}).get("Cursed", 1.0))
    if any(IN_PRESENCE_SLOWED.match(str(t).strip()) for t in texts) and conditions.boss_in_presence(build, None).get("_boss_in_presence"):
        shares["your Presence"] = 1.0
    return {name: min(max(up, 0.0), 1.0) for name, up in shares.items() if up > 0}


def one_slow(mods: list[dict], texts: list[str], own: dict[str, float]) -> tuple[list[dict], list[dict]]:
    """(mods, notes): one share for the line above in place of each Slow's own; as they were with one Slow (or no line)."""
    from builder.search import models

    line = sum(float(m.group(1)) for t in texts if (m := models.POISON_VS_SLOWED.match(str(t).strip())))
    if line <= 0:
        return mods, []
    shares, backs = dict(own), {}
    for m in mods:
        if m.get("name") == "EnemyPoisonDuration" and m.get("tag") in SLOWED_BY:
            backs[m["tag"]] = models.number(m.get("value"))
    for m in mods:
        if not m.get("enemy") or m.get("name") not in ("ActionSpeed", "MovementSpeed") or models.number(m.get("value")) >= 0:
            continue
        tag = m.get("tag")
        if tag == "HeraldHinder" and "Hindered" in own:  # (the box holds it)
            continue
        if tag == models.BEAST_TAG:  # (entered x its share alive)
            up = -models.number(m["value"]) / (models.BEAST_HINDER[0] * models.TORNADO_SLOW_UNIQUE)
        else:
            up = 1.0 + backs.get(tag, 0.0) / line
        name = SLOWED_BY.get(tag, "a tamed beast" if tag == models.BEAST_TAG else str(tag or "a Slow"))
        shares[name] = max(shares.get(name, 0.0), min(max(up, 0.0), 1.0))
    if not shares or (len(shares) == 1 and not own):
        return mods, []
    off = math.prod(1.0 - up for up in shares.values())
    kept = [m for m in mods if not (m.get("name") == "EnemyPoisonDuration" and m.get("tag") in SLOWED_BY)]
    if off > 0:
        kept.append(models.raw_mod("EnemyPoisonDuration", "INC", -line * off, tag=SLOWED_ENTRY))
    return kept, [{
        "label": "Poisons last longer on a Slowed boss*", "value": f"+{line * (1 - off):.1f}% Poison duration", "confidence": "MEDIUM-LOW",
        "entry": SLOWED_ENTRY,
        "basis": f"your +{line:g}% against Slowed Enemies x the {1 - off:.0%} of the fight at least one Slow is on him: "
                 + ", ".join(f"{name} {up:.0%}" for name, up in sorted(shares.items(), key=lambda x: -x[1]))
                 + ". Each on its own clock; this replaces the share given in each Slow's own row",
        "play": "Spread your Slows out: one that lands while another holds adds nothing here"}]


# --- U164: what a Puppet's or a visage's cast leaves on the boss ----------------------------------------------------------------------------
#
# Idle Hands' Puppets (missing6.idle_hands) and Align Fate's visages (models.align_fate_model) cast your damaging Spells for free; the
# tool counted each cast's HIT. A Spell's damage over time was left out: Contagion has no hit at all (read "its hit not read, 0") and
# Essence Drain's debuff is most of it (gem level 20: a 138-257 hit, then 454.8 a second for 4 s; EssenceDrainPlayer /
# EssenceDrainDotPlayer, 27643583). Now: the debuff's damage a second x the share of the fight one from them is on the boss. One is
# cast each interval, a Spell at random (their models' reading, LOW), a new one only refreshes the last (no stacking read: the lower
# reading). A ground (Flame Wall, Profane Ritual) also needs the boss to stay in it (bosses.stay_share). With damage over the whole
# build scored (Full DPS) and the Spell's group in it, its debuff is already counted at all times: 0. The main skill's own: 0 (your
# casts keep it up).
#
# Their DECAY (Contagion 47, Essence Drain 227 a second at 20) is a row, not scored: the game calls what a Clone performs a skill
# "performed for you" (KeywordPopups Remote) and names no owner in Decay's text, but nothing read says that Dreamer's Wrath or Soul
# Extraction takes a Puppet's (UNVERIFIED); and soul.decay_sources already has your own casts keep a socketed one up.
COPIES_DOT_ENTRY = "model-missing10-copies-dots"
CARRIED_DOTS = ("Contagion", "Essence Drain", "Soulrend")  # (on the enemy, not on the ground)


def copies_up(spells: int, interval: float, seconds: float) -> float:
    """The share of the fight one Spell's `seconds`-long effect is on, when each `interval` one of `spells` Spells is cast at random."""
    if spells <= 0 or interval <= 0 or seconds <= 0:
        return 0.0
    whole, part = divmod(seconds / interval, 1.0)
    return 1.0 - (1.0 - 1.0 / spells) ** whole * (1.0 - part / spells)


def copies_dots(search: Any, build: Any, main: Any, found: list, owner: str, valid: list[str], level: dict, recovery: float,
                forbidden=frozenset(), counted: dict[str, float] | None = None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the damage over time `owner`'s copies of you leave on the boss (the note above); `valid`, `level` and `recovery`
    from missing6.copies_cast. `counted` {Spell: the share of the fight its debuff is on already}, filled here: Idle Hands' and Align
    Fate's copies put ONE debuff on him, 1 - (1 - a) x (1 - b) of the fight (A67-620, an OVERCOUNT)."""
    from builder import rules10
    from builder.preview import soul
    from builder.search import bosses, fight_ramp, live_stats, missing6, models
    from builder.search.context import skill_types_of

    if not rules10.on() or COPIES_DOT_ENTRY in forbidden or main is None or not valid:
        return [], []
    if owner == missing6.IDLE_HANDS:  # (its own numbers where the skill's stats aren't read, as idle_hands)
        level = {models.ALIGN_INTERVAL_STAT: live_stats.value(missing6.IDLE_SET, models.ALIGN_INTERVAL_STAT, missing6.IDLE_INTERVAL, 20),
                 models.ALIGN_PER_SPELL_STAT: live_stats.value(missing6.IDLE_SET, models.ALIGN_PER_SPELL_STAT, missing6.IDLE_PER_SPELL),
                 **{k: v for k, v in level.items() if models.number(v)}}
    interval = models.align_fate_rate(level, len(valid), recovery)[1]
    groups = {g["index"]: g for g in build.groups() or []}
    full = bool(getattr(getattr(build, "objective", None), "full", False))
    mods, parts, decays, added, seen = [], [], [], 0.0, {main.name}
    for spell in found:
        if spell.name not in valid or spell.name in seen or "DamageOverTime" not in skill_types_of(build.ctx, spell.name):
            continue
        seen.add(spell.name)
        spot = (search.skill_spot(spell.group, spell.name) or (None, 1))[1]
        sets = build.call("setRates", index=spell.group, active=spot)["sets"]
        used = {spell.stat_set, "Damage over Time", *fight_ramp.BANK_USE_SETS.get(spell.name, ())}
        row = max([x for x in sets if x.get("label") in used] or sets[:1], key=lambda x: models.number(x.get("TotalDot")), default={})
        dot, seconds = models.number(row.get("TotalDot")), models.number(row.get("Duration"))
        up, stays = copies_up(len(valid), interval, seconds), ""
        if counted is not None:
            was = counted.get(spell.name, 0.0)
            counted[spell.name] = 1 - (1 - was) * (1 - up)
            up, stays = up * (1 - was), f" beside the {was:.0%} your other clones keep it on" if was > 0 else ""
        if spell.name not in CARRIED_DOTS and up > 0:
            share = bosses.stay_share(build.call("stats", fields=list(models.MODEL_FIELDS)),
                                      models.number(row.get("AreaOfEffectRadius")) / 10, seconds)[0]
            up, stays = up * share, f"{stays}, the boss in it {share:.0%} of that"
        group = groups.get(spell.group) or {}
        if up <= 0 or dot <= 0:
            parts.append(f"{spell.name}: no damage over time read, 0")
            continue
        if (decay := models.decay_per_second_10(spell.name, soul._gem_level(group, spell.name, build=build))) > 0:
            decays.append(f"{spell.name} {decay * soul.decay_support_more(group):,.0f} Decay a second")
        if full and group.get("fullDPS"):
            parts.append(f"{spell.name}: its debuff is in your Full DPS at all times already, 0")
            continue
        added += dot * up
        mods.append(models.added_input(f"CopiesDot{re.sub(r'[^A-Za-z]', '', owner + spell.name)}", dot * up))
        parts.append(f"{spell.name}: {dot:,.0f} a second, {seconds:g} s a cast, on him {up:.0%} of the fight{stays} = {dot * up:,.0f} DPS")
    if not parts:
        return [], []
    who = "Puppets" if owner == missing6.IDLE_HANDS else "visages"
    return mods, [{
        "label": f"{owner}: your {who}' damage over time*", "value": f"{added:,.0f} DPS", "confidence": "LOW", "entry": COPIES_DOT_ENTRY,
        "basis": (f"one of your {len(valid)} Spells they may cast, at random, every {interval:.1f} s. " + "; ".join(parts)
                  + (f". While it's on him it also puts on him: {', '.join(decays)}. Not counted: nothing read says your own skills can use "
                     "a clone's Decay (the lower reading), and your own casts are taken to keep it up" if decays else "")),
        "play": ""}]


# --- U76: the Standards' buffs on your minions -----------------------------------------------------------------------------------------
#
# Four of Bannerlord's Standards buff Allies ("You do not count as your own Ally"; builder/preview/knight.py named them, 0). Their
# damage part as the 1.0.1 export has it (checked: every stat set, level row and Mods row carrying a cultural_banner_*_buff / _ground
# stat, 27643583; the Lua of the 1.0 overlay the same):
# - Kalguuran Runemark: 10% of Damage as extra Lightning, 4 s, Allies within 1.4 m of an explosion (+0.5% a quality).
# - Maraketh Whirlwind (Cold), Karui Protrusion (Fire), Vaal Blood Field (Physical): ONLY their quality gives it, 0.5% each. A skill
#   the tree grants has quality 0 here (whether "Quality of all Skills" reaches it: UNVERIFIED), so 0, not the 10% of a 20% quality.
# The Armour, Evasion, Guard and Recoup are your minions' defence: not scored, named in the row.
#
# Counted: a Runemark goes off where the boss sets it off, within his radius + 0.5 m of his middle (evenly spread); a minion that
# fights at him stands at his edge, so it's inside 1.4 m of the part `within` gives. Other minions (ranged): 0. MEDIUM-LOW.
RUNEMARK_BUFF, RUNEMARK_SECONDS, RUNEMARK_REACH, RUNEMARK_TRIGGER = 10.0, 4.0, 1.4, 0.5
RUNEMARK_ENTRY = "model-missing10-runemark-allies"


def buffed_share(rate: float, boss_radius: float, stands: float) -> float:
    """The share of the fight a minion `stands` metres from the boss's edge holds the Runemarks' buff, at `rate` explosions a second."""
    caught = within(boss_radius + RUNEMARK_TRIGGER, RUNEMARK_REACH, boss_radius + max(stands, 0.0))
    return 1 - math.exp(-max(rate, 0.0) * caught * RUNEMARK_SECONDS)


def runemark_allies(build: Any, rate: float) -> tuple[list[dict], str]:
    """(mods on each minion group at the boss, what the Standard's note says of it)."""
    from builder.search import bosses, models

    if rate <= 0:
        return [], "No Runemark is set off, so your minions get none of its buff"
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    radius = bosses.hit_radius({"_boss": boss})[0]
    mods, said = [], []
    for row in build.call("activeSkills")["skills"]:
        place = row.get("summon")
        if row.get("disabled") or not place or row.get("group") is None:
            continue
        near, how = models.minion_near(place if place.get("range") else None, RUNEMARK_REACH * 10, place.get("minion") or row["name"])
        if not near:
            said.append(f"{row['name']} 0 ({how})")
            continue
        up = buffed_share(rate, radius, models.number(place.get("range")) / 10)
        mods.append({**models.raw_mod("DamageGainAsLightning", "BASE", RUNEMARK_BUFF * up, tag="Knight", minion=True),
                     "group": row["group"]})
        said.append(f"{row['name']} +{RUNEMARK_BUFF * up:.1f}% of Damage as Lightning ({up:.0%} of the fight buffed)")
    return mods, ("Its buff (Allies within 1.4 m of an explosion: 10% of Damage as extra Lightning for 4 s): "
                  + ("; ".join(said) if said else "no minion of yours to take it: 0"))


# --- U79: Viper's Bite's serpent grows with its kills ----------------------------------------------------------------------------------
#
# "Serpent gains 5% more area of effect for each enemy it has killed in this area, up to 50%" (viper_bite_serpent_area_on_kill_+%_final_
# magnitude 5, a constant of its Serpent set, 27643583: the skill's own, no alternate quality, and a WIDER bite, not a stronger one).
# "This area" is read as the map you're in (MEDIUM), so after ten kills it holds 50% for the rest of the map: counted in full for the
# clear score of a main Viper's Bite. A boss alone gives it none, and a wider bite does nothing more to one target.
SERPENT_ENTRY = "model-missing10-serpent-grows"
SERPENT_SKILL, SERPENT_EACH, SERPENT_MOST = "Viper's Bite", 5.0, 50.0


def serpent_area(build: Any, main: Any, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the serpent's area on a map."""
    from builder import rules10
    from builder.search import missing6, models

    if main is None or main.name != SERPENT_SKILL or SERPENT_ENTRY in forbidden or not rules10.on() or not missing6.clears(build):
        return [], []
    return [models.raw_mod("AreaOfEffect", "MORE", SERPENT_MOST, main.name)], [{
        "label": "Viper's Bite: the serpent grows as it kills*", "value": f"{SERPENT_MOST:g}% more area on maps", "confidence": "MEDIUM-LOW",
        "entry": SERPENT_ENTRY,
        "basis": (f"{SERPENT_EACH:g}% more area for each enemy it has killed in this area, up to {SERPENT_MOST:g}%: held from its tenth "
                  "kill on a map (the first ten not taken off, LOW). A lone boss: 0, and a wider bite does nothing more to one target"),
        "play": "Let the serpent land its kills early in a map: ten of them and its bite stays 50% wider, 0 before the first"}]


# --- U161: skills that throw one projectile whatever the build adds ---------------------------------------------------------------------
#
# 27643583, their own lines. Graven Stakes (Penance): "Modifiers to number of Projectiles instead apply to the number of Impales
# inflicted" (base_modifiers_to_number_of_projectiles_instead_apply_to_number_of_impales_inflicted), read as one Impale more a hit for
# each (r10_models10.graven_stakes_mods). Soaring Midnight (Nightfall): "... instead apply to number of targets Pierced".
# Path of Building maps neither stat (checked: SkillStatMap.lua and both skills' own stat maps, 27643583; no stat map of the tool names
# them either), so it gave both that many more projectiles, and the clear score took each as another set of targets: an OVERCOUNT on
# packs. A lone boss: one projectile hit him before too.
# Left out, the lower reading: Graven Stakes Pierces every Normal and Magic monster, but only its Projectile part reaches those, and
# the clear score knows one damage a use. A request that weighs a boss and clearing still clears with the boss's Impales (too high).
ONE_ENTRY = "model-missing10-one-projectile"
ONE_PROJECTILE = {"Graven Stakes": "an Impale more a hit", "Soaring Midnight": "a target more Pierced"}


def one_projectile(main: Any, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a main skill whose extra Projectiles are something else."""
    from builder import rules10
    from builder.search import models

    added = models.number(getattr(main, "projectiles_added", 0.0))
    if main is None or main.name not in ONE_PROJECTILE or added <= 0 or ONE_ENTRY in forbidden or not rules10.on():
        return [], []
    mods = [models.raw_mod("NoAdditionalProjectiles", "FLAG", 1, main.name, tag=ONE_ENTRY)]
    if main.name == "Soaring Midnight":
        mods.append(models.raw_mod("PierceCount", "BASE", added, main.name, tag=ONE_ENTRY))
    return mods, [{"label": f"{main.name}: extra Projectiles*", "value": f"{added:g}, each {ONE_PROJECTILE[main.name]}",
                   "confidence": "MEDIUM", "entry": ONE_ENTRY,
                   "basis": f"its own line: it throws one projectile, and each of the {added:g} the build adds is {ONE_PROJECTILE[main.name]}"}]


# --- U162: the Impales a map monster holds ------------------------------------------------------------------------------------------------
#
# The lines "per Impale on target" (Poison, Curses, Path of Building's own wording) read the boss's stack: the limit of 20 wherever more is
# inflicted than Extracted. A map monster is dead long before: an OVERCOUNT for a mapping request. Now at most the mean over its life:
# half of what the build inflicts while it lives, the first Impale itself taken off (it is there from the first hit on, not before it).
def impales_on_packs(build: Any, inflow: float) -> float | None:
    """The most Impales a map monster holds on average before it dies at `inflow` a second; None where a boss is fought."""
    from builder.search import models, objective, packs

    if not packs.is_mapping_build(build):
        return None
    damage = objective.main_dps(build.call("stats", fields=[p + f for p in ("", "Minion.") for f in packs.KILL_FIELDS]))
    return max(max(inflow, 0.0) * objective.MONSTER_LIFE / damage - 1, 0.0) / 2 if models.number(damage) > 0 else 0.0


# --- U54: Thunderous Impact after a sprint ----------------------------------------------------------------------------------------------
#
# Thunderstep's Thunderous Impact (TriggeredThunderousImpactPlayer, 27643583): "Causes {0} additional Aftershocks if you've Sprinted
# Recently" (slam_aftershocks_+_if_sprinted_recently: 1 to level 10, 2 from 11) and "{0}% more Area of Effect if you've Sprinted
# Recently" (32 at level 1, 70 at 20). builder/search/mecha2.py scores its hit at the build's own landings, without either.
#
# On a map you sprint from pack to pack (the patch 0.3.0 use: recovery.sprint_row's note), so the landings of a pack's first 4 s have
# both: a clear-only credit of the Aftershocks, each worth the hit (PoB counts an Aftershock so). In a boss fight the tool holds no time
# sprinting, any skill ends it: 0, with what a sprint in every 4 s would give as a row. Left out, the lower reading: the wider area's
# further monsters and wider Shocked Ground, and a Queen's Procession build's own sprints in a boss fight.
SLAM_ENTRY = "model-missing10-sprint-slam"
SLAM_SET, SLAM_RECENT = "TriggeredThunderousImpactPlayer", 4.0


def pack_fight(build: Any) -> float:
    """The seconds the clear score's own fight with a pack takes; 0 where the build deals nothing."""
    from builder.search import models, objective, packs

    stats = build.call("stats", fields=[*dict.fromkeys((*packs.KILL_FIELDS, *objective.CLEAR_PARTS, "EffectiveMovementSpeedMod",
                                                        packs.USE_SHARE))])
    stats = {**stats, **packs.own_chains(build)}
    damage = objective.main_dps(stats)
    if damage <= 0:
        return 0.0
    got = objective.clear_estimate(stats, damage)
    return objective.PACK_SIZE / got["targets"] * (objective.MONSTER_LIFE / damage + 1 / max(models.number(got["uses_per_second"]), 1e-3))


def sprint_slam(build: Any, impact: float, level: int, texts: list[str], forbidden=frozenset()) -> list[dict]:
    """The note (with its clear-only credit) for a Thunderous Impact worth `impact` DPS at `level`."""
    from builder import rules10
    from builder.search import live_stats, missing6, objective, recovery

    if impact <= 0 or SLAM_ENTRY in forbidden or not rules10.on():
        return []
    typed = (1.0 if level <= 10 else 2.0, 30.0 + 2 * level)
    more = live_stats.value(SLAM_SET, "slam_aftershocks_+_if_sprinted_recently", typed[0], level)
    area = live_stats.value(SLAM_SET, "skill_area_of_effect_+%_final_if_sprinted_recently", typed[1], level)
    note = {"label": "Thunderous Impact after a sprint*", "confidence": "LOW-MEDIUM", "entry": SLAM_ENTRY}
    if any(recovery.CANNOT_SPRINT.match(t.strip()) for t in texts):
        return [{**note, "value": "0", "basis": f"you can't sprint, so never its {more:g} more Aftershocks"}]
    row = f"Row: sprinting once every {SLAM_RECENT:g} s of a boss fight, +{impact * more:,.0f} DPS less what the sprints cost"
    if not missing6.clears(build):
        return [{**note, "value": "0", "basis": (f"{more:g} more Aftershocks and {area:g}% more area if you've Sprinted Recently: no time "
                                                 f"sprinting is held in a boss fight, any skill ends it. {row}")}]
    fight = pack_fight(build)
    share = min(SLAM_RECENT / fight, 1.0) if fight > 0 else 0.0
    added = impact * more * share
    return [{**note, "value": f"+{added:,.0f} DPS while clearing", objective.CLEAR_ADDED_NOTE: added,
             "basis": (f"{more:g} more Aftershocks, each worth its hit, if you've Sprinted Recently: you sprint from pack to pack, so on "
                       f"the landings of a pack's first {SLAM_RECENT:g} s, {share:.0%} of its {fight:.1f} s. Its {area:g}% more area isn't "
                       f"counted (an undercount). 0 in a boss fight. {row}"),
             "play": f"Sprint to the next pack and leap in: +{added:,.0f} DPS' worth of clearing; walking there, 0"}]


# --- U152: an Echo's hits are yours ---------------------------------------------------------------------------------------------------
#
# KeywordPopups Echo (27643583, row 1151; poe2db Echoing_Skills the same): clones of you "can Echo Skills you are performing. The Echo
# deals 50% less damage, but is otherwise identical to the portion of the Skill you perform and is part of the same Skill use. Any damage
# dealt is dealt by you, not the clone." AncestralBoost (row 172): "Ancestrally Boosted Strikes summon two ancestral spirits that Echo
# the Strike". 1.0.0's notes: they are "always created" and attack "shortly after the player"; channelled Strikes too, "for as long as
# the player did, capped by the skill's sustain time for sustained skills"; none for a skill with a usage condition. 1.0.1: spirits
# appear "using the same behaviour as Echoing Strikes, reducing cases where a spirit spawns in a location where they cannot hit".
#
# (a) THE SPIRITS' DAMAGE from four sources had no reader: Ancestral Call I / II, Ancestral Crescendo's Final Strike, the Akoyan /
# Seaglass Spear's "Strikes are Ancestrally Boosted, no more than once every 6 seconds" (checked: git grep at 7108ed2f2 over builder,
# engine and ledger for "ancestral call" / "ancestral_call", "ancestral crescendo", "spirit_strike", "akoyan", "seaglass" and
# BOOST_NO_MORE: readers of how OFTEN alone, conditions.py's MECHD35, r10_models10.boosted_share, models.py's Boosted lines, and
# gems-gem69.yaml "no damage on a lone boss"; second source: Path of Building's CalcOffence.lua 3713-3728 sets an uptime and
# AncestralCallDamageEffect = 1). The Kaom form, the Shapeshift unique (models.ancestral_boost_model), Guided Hand and Ancestral
# Advantage had theirs. One boost a use: only the uses no other source boosts count here, and Guided Hand's come last (guided_union).
# (b) HOW MANY of the two reach the boss: models.ANCESTOR_HITS_BOSS, both (the manager's decision, 25 Dec 2026), one as a row.
# (c) WHAT EACH ECHO HIT GIVES whatever its size: flat Decay, Life / Mana / Energy Shield on Hit, Charges and debuffs with a chance on
# Hit (`add_echo`, `echo_factor`). By the game's own words nothing more of: Rage and Glory (one gain each 0.5 s, and a spirit strikes just
# after you), Combo and anything once a use (the Echo is part of your use). Stun, Freeze and Electrocute buildup follow the damage.
# An Echo's Ignite, Bleeding and Poison are half yours and only the strongest deals damage, so they add none (`spirit_mods`); a build
# whose Poisons stack gets more than this (an undercount).
#
# Left out, all the lower reading: Tempest Bell (Ancestral Call takes it, but what a boosted Bell does isn't written), a Final Strike
# used straight from Ready Stance, and meta-gem Energy from the Echo's crits.
SPIRITS_ENTRY = "model-missing10-ancestral-spirits"
ECHO_KEY = "_echo_hits"  # (stats: the Echo hits a use of the main skill, last pass)
CALLS = {"Ancestral Call I": ("SupportAncestralCallPlayer", 5.0), "Ancestral Call II": ("SupportAncestralCallPlayerTwo", 3.0)}
CRESCENDO = "Ancestral Crescendo"
SUSTAINED = {"Cyclone": ("CyclonePlayer", 500.0), "Arctic Cyclone": ("ArcticCyclonePlayer", 600.0)}
SUSTAIN_STAT = "main_channelling_action_sustains_every_%_of_attack_time"
THREE_STEPS = ("Haemorrhage", "Perforate", "Shadow Assault")  # ("a series of three", "three times": the third is the Final Strike)
NO_SPIRITS = ("HasUsageCondition", "CannotSpiritStrike", "Triggered", "UsedByProxy")
ECHO_SIZE = 0.5
ECHO_INCOME = "missing10-echo"  # (build.extra_income's owner)
WEAPON_LINE = "the weapon's own line"


def boosted_uses(every: float, uses: float) -> float:
    """The share of a skill's uses boosted "once every `every` seconds": the next use after the timer takes it."""
    if uses <= 0 or every <= 0:
        return 0.0
    return 1.0 if every * uses <= 1 else 1 / (every * uses + 0.5)


def sustained_share(every: float, spins: float, sustain: float, window: float = 0.0) -> float:
    """The share of a held Strike's hits its spirits repeat: `sustain` hits of each channel, started anew once every `every` seconds
    (or each `window`, where the skill's own play holds it longer); `spins` its hits a second."""
    held = max(every, window) * spins
    return min(1.0, sustain / held) if held > 0 else 0.0


def final_step(name: str, sets: list[dict] | None) -> tuple[float, float]:
    """(the Final Strike's share of a combo's damage, of its uses); (0, 0) for a skill with none."""
    from builder.search import models

    steps = models.COMBO_SEQUENCES.get(name)
    if not steps:
        return (1 / 3, 1 / 3) if name in THREE_STEPS else (0.0, 0.0)
    each = {s.get("label"): models.number(s.get("TotalDPS")) / models.number(s.get("Speed")) * models.COMBO_STRIKES.get((name, s.get("label")), 1)
            for s in sets or () if models.number(s.get("Speed")) > 0}
    whole = sum(each.get(label, 0.0) for label in steps)
    return (each.get(steps[-1], 0.0) / whole if whole > 0 else 1 / len(steps)), 1 / len(steps)


def weapon_timer(texts: list[str]) -> float:
    """The seconds between two boosts of the spear's own line; 0 without one."""
    from builder.search import r10_models10

    return next((float(m.group(1)) for t in texts if (m := r10_models10.BOOST_NO_MORE.match(t.strip()))), 0.0)


def timer_grants(wants: list[tuple[float, float]], every: float) -> list[float]:
    """(A67-619) How ONE timer, ready once every `every` seconds, shares its boosts: [(boosts a second a Strike would take alone, what one
    boosted use of it is worth)] -> the part of its own each one gets. The Strike worth most first (you hold it for the timer), the rest
    to the others; as listed where they are worth the same."""
    left, out = 1 / every if every > 0 else 0.0, [1.0] * len(wants)
    for i in sorted(range(len(wants)), key=lambda i: -wants[i][1]):
        want = wants[i][0]
        got = min(want, left)
        left, out[i] = left - got, got / want if want > 0 else 1.0
    return out


def spirit_sources(name: str, gems: set[str], texts: list[str], uses: float, sets: list[dict] | None = None, weapon: float = 1.0
                   ) -> list[tuple[str, float, float]]:
    """[(source, share of the skill's damage boosted, share of its uses)] for a Strike `name` used `uses` times a second; `weapon`: the
    part of the spear's boosts it gets beside your other Strikes (timer_grants)."""
    from builder.search import live_stats, mechr1

    timers = [(call, live_stats.value(at, "ancestral_call_spirit_strike_interval_ms", every * 1000) / 1000)
              for call, (at, every) in CALLS.items() if call in gems]
    timers += [(WEAPON_LINE, every)] if (every := weapon_timer(texts)) > 0 else []
    out = []
    for source, every in timers:
        if name in SUSTAINED:
            sustain = live_stats.value(SUSTAINED[name][0], SUSTAIN_STAT, SUSTAINED[name][1]) / 100
            share = sustained_share(every, uses, sustain, mechr1.CHANNEL_WINDOW.get(name) or 0.0)
        else:
            share = boosted_uses(every, uses)
        what = f"{source}, once every {every:g} s"
        if source == WEAPON_LINE and weapon < 1:
            share, what = share * weapon, f"{what} for all your Strikes together, {weapon:.0%} of what it would take alone"
        out.append((what, share, share))
    if CRESCENDO in gems and (final := final_step(name, sets))[0] > 0:
        out.append((f"{CRESCENDO}, the Final Strike", *final))
    return [x for x in out if x[1] > 0]


def spirit_mods(name: str, more: float, tag: str = SPIRITS_ENTRY) -> list[dict]:
    """A Strike's Damage `more` % for its Echoes, with its damaging Ailments held at your own hit's."""
    from builder.search import models

    if more <= 0:
        return []
    return [models.raw_mod("Damage", "MORE", more, name, tag=tag),
            models.raw_mod("AilmentMagnitude", "MORE", 100 * (1 / (1 + more / 100) - 1), name, tag=tag,
                           keywords=["Ignite", "Bleed", "Poison"])]


BOOST_SPIRITS = "ancestral-boost"  # (models.ancestral_boost_model's own spirit_mods line)
# (MISSING12, U203 / A67-646) the parts a stance or a Frenzy Charge adds to a use as such: Sword Slash "Fires a shockwave if used in Ready
# Stance, a blood wave from Blood Stance, or a sand disk from Sand Stance"; Sand Scour "Consumes a Frenzy Charge if possible to additionally
# fire Sand Disks"; Worldcutter "Using this Skill from Blood or Sand Stances creates ... a damaging wall of wind". One use, one of them.
# (TRAIN195, A67-661, an OVERCOUNT of up to x1.67 on that part) Cyclone and Arctic Cyclone in Worldcutter's own words: "Using this Skill from
# Blood or Sand Stances causes blood waves or sand disks to fly out for the first few seconds of Channelling" (27643583; poe2db the same).
# Left as they are: Perforate's ("the drill's first Hit against each enemy") and Charged Slash's ("a spinning slash that creates" them): the
# texts give them to the Hit or the slash, and the spirits have theirs (EITHER_WAY). The other reading is a row, both ways.
ONCE_A_USE = {"Sword Slash": frozenset({"Shockwave", "Blood Wave", "Sand Disk"}), "Sand Scour": frozenset({"Sand Disks"}),
              "Gladiator's Prowess": frozenset({"Sand Disks"}), "Worldcutter": frozenset({"Sand-Enhanced"}),
              **{name: frozenset({"Blood-Enhanced", "Sand-Enhanced"}) for name in ("Cyclone", "Arctic Cyclone")}}
EITHER_WAY = {"Perforate": frozenset({"Blood Waves", "Sand Disks"}), "Charged Slash": frozenset({"Projectiles"})}


def spirits_held(mods: list[dict] | None, name: str, group: int | None = None) -> float:
    """What spirit_mods' own line in `mods` (the last pass's) multiplies `name`'s Hits by: for a reader of a part the spirits don't repeat.
    (TRAIN194A) Gladiator's Prowess "send[s] out Sand Disks on use", and an Echo "is part of the same Skill use" (KeywordPopups Echo): one use,
    one set of disks, as added_hits counts them for the Decay. Its Blood explosions come "on Hit", and an Echo's Hits are yours: doubled.
    (MISSING12) The spirits of an Ancestral Boost and of Ancestral Advantage too: their lines come with spirit_mods' Ailment line (a
    boosted Slam's own "more" doesn't)."""
    from builder.search import r10_gemr1

    mine = [m for m in mods or () if m.get("type") == "MORE" and m.get("skill") == name and m.get("group") in (None, group)
            and m.get("tag") in (SPIRITS_ENTRY, BOOST_SPIRITS, r10_gemr1.ADVANTAGE_ENTRY)]
    echoes = {SPIRITS_ENTRY} | {m["tag"] for m in mine if m.get("name") == "AilmentMagnitude"}
    return math.prod(1 + float(m.get("value") or 0.0) / 100 for m in mine if m.get("name") == "Damage" and m["tag"] in echoes)


def spirits_for(name: str, sources: list[tuple[str, float, float]], already: float = 0.0
                ) -> tuple[float, float, dict | None]:
    """(Damage more %, share of the uses newly boosted, the note) at the sources' own shares less what `already` boosts. The more is worked
    out beside the one `already` gives, so the two multiply to one boost a use."""
    from builder.search import models

    if not sources:
        return 0.0, 0.0, None
    free = 1 - min(max(already, 0.0), 1.0)
    damage, uses = (free * (1 - math.prod(1 - min(s[at], 1.0) for s in sources)) for at in (1, 2))
    reach, most = models.ANCESTOR_HITS_BOSS, models.ANCESTOR_COUNT
    more, one = (100 * damage * n * ECHO_SIZE / (1 + min(max(already, 0.0), 1.0) * n * ECHO_SIZE) for n in (reach, 1))
    return more, uses, {
        "label": f"{name}: its ancestral spirits' Echoes*", "value": f"+{more:.1f}% damage", "confidence": "LOW", "entry": SPIRITS_ENTRY,
        "basis": (f"{'; '.join(f'{s} ({share:.0%})' for s, share, _ in sources)}"
                  + (f", less the {already:.0%} of its uses boosted already" if already > 0 else "")
                  + f": {damage:.0%} of its damage boosted. Each boost makes {most} spirits that repeat the Strike at 50% less; {reach:g} of "
                    "them taken to reach a lone boss (1.0.0: \"often allowing you to hit the same target\"; 1.0.1: they appear as Echoing "
                    f"Strikes' do; the count on one boss is UNVERIFIED). Row: one reaches it, +{one:.1f}%. An Echo's Ignite, Bleeding and "
                    "Poison are weaker than yours and add nothing"),
        "play": f"Stand close: the spirits strike just after you. Without the boost 0, with it +{more:.1f}%"}


def spirits(build: Any, main: Any, found: list, texts: list[str], uses: float, already: float, forbidden=frozenset()
            ) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, the share of the main's uses boosted now) for every Strike of the build that these sources boost."""
    from builder import rules10
    from builder.search import assumptions, models
    from builder.search.context import is_strike, skill_types_of

    if not rules10.on() or SPIRITS_ENTRY in forbidden:
        return [], [], already
    mods, notes, seen, share, strikes, every = [], [], set(), already, [], weapon_timer(texts)
    press = getattr(getattr(build, "objective", None), "press_scales", None) or {}
    groups = {g["index"]: g for g in build.groups() if g.get("enabled") is not False}
    for s in found:
        group = groups.get(s.group)
        if (group is None or (s.group, s.name) in seen or not s.attack or s.triggered or s.wrong_weapon or not is_strike(build.ctx, s.name)
                or set(NO_SPIRITS) & set(skill_types_of(build.ctx, s.name) or ()) or models.cast_by_totem(found, s)):
            continue
        seen.add((s.group, s.name))
        mine = main is not None and s.group == main.group and s.name == main.name
        gems = {g["name"] for g in group.get("gems") or [] if g.get("enabled", True)}
        if not (gems & {*CALLS, CRESCENDO}) and every <= 0:
            continue
        at = next((i for i, x in enumerate(group.get("skills") or [], 1) if x.get("name") == s.name), None)
        if mine:
            rate = uses
        elif at is None:
            continue
        else:
            hits, row = assumptions._skill_hits(build, group, at, press, per_hit=False)
            chance = models.hit_fraction(row)
            rate = models.number(row.get("speed")) if s.name in SUSTAINED else hits / chance if chance > 0 else 0.0
        strikes.append((s, mine, gems, at or 1, rate))
    grants = [1.0] * len(strikes)
    if every > 0 and len(strikes) > 1:  # (A67-619: the spear has one timer for all your Strikes)
        grants = timer_grants([_timer_want(build, s, at, rate, every) for s, _, _, at, rate in strikes], every)
    for (s, mine, gems, at, rate), weapon in zip(strikes, grants):
        sets = (build.call("setRates", index=s.group, active=at)["sets"]
                if CRESCENDO in gems and s.name in models.COMBO_SEQUENCES else None)
        more, boosted, note = spirits_for(s.name, spirit_sources(s.name, gems, texts, rate, sets, weapon), already if mine else 0.0)
        if note is None:
            continue
        mods += models.in_group(spirit_mods(s.name, more), s.group, {s.name})
        notes.append(note)
        add_echo(build, s.group, s.name, boosted * models.ANCESTOR_HITS_BOSS)
        share = share + boosted if mine else share
    return mods, notes, share


def _timer_want(build: Any, s: Any, at: int, rate: float, every: float) -> tuple[float, float]:
    """timer_grants' row of one Strike: the spear's boosts a second it would take alone, and what the spirits of one boost repeat."""
    from builder.search import live_stats, mechr1, models

    row = next(iter(build.call("useRates", indices=[s.group], actives=[at])["rates"]), None) or {}
    hit = models.number(row.get("AverageHit")) * models.hit_fraction(row)
    if s.name in SUSTAINED:
        hits = live_stats.value(SUSTAINED[s.name][0], SUSTAIN_STAT, SUSTAINED[s.name][1]) / 100
        return (1 / max(every, mechr1.CHANNEL_WINDOW.get(s.name) or 0.0) if rate > 0 else 0.0), hit * hits
    return boosted_uses(every, rate) * rate, hit


def guided_union(build: Any, main: Any, mods: list[dict], notes: list[dict], others: float) -> tuple[list[dict], list[dict]]:
    """(A67-621) Guided Hand's more on the main (models.guided_hand_model) once `others`, the share of its uses every other source boosts,
    is known: a use is boosted once, so it counts on the rest; a Strike's Ignite, Bleeding and Poison held at your own hit's, and its
    spirits' hits counted (add_echo). As they came without Guided Hand's more. Its small "increased Damage" for boosted Attacks stays on
    its whole share."""
    from builder.search import models

    at = next((i for i, m in enumerate(mods) if m.get("per") == models.GUIDED_HAND and m.get("line") == "1% more Damage"), None)
    share = next((m["value"] / models.UNIT for m in mods if m.get("kind") == "Derived" and m.get("name") == models.GUIDED_HAND), 0.0)
    if at is None or main is None:
        return mods, notes
    others, each = min(max(others, 0.0), 1.0), mods[at]["scale"] * models.UNIT / 100
    left = each * (1 - others) / (1 + others * each)
    mods = [*mods[:at], {**mods[at], "scale": models._round(left * 100 / models.UNIT)}, *mods[at + 1:]]
    # (a Strike's spirits; any other boosted Attack has 30% more, its Ailments too)
    if math.isclose(each, models.ANCESTOR_HITS_BOSS * ECHO_SIZE, rel_tol=1e-4):
        when = next((c["var"] for c in mods[at].get("when") or () if not c.get("neg")), None)
        if share * left > 0:
            mods.append(models.raw_mod("AilmentMagnitude", "MORE", 100 * (1 / (1 + share * left) - 1), main.name,
                                       condition=f"Ledger{when}" if when else None, keywords=["Ignite", "Bleed", "Poison"]))
        add_echo(build, main.group, main.name, share * (1 - others) * models.ANCESTOR_HITS_BOSS)
    if others > 0:
        notes = [{**n, "basis": f"{n['basis']}; {others:.0%} of its uses are boosted by other sources, and a use is boosted once: the more "
                                f"counts on the other {1 - others:.0%}"}
                 if n.get("entry") == "guided-hand-boost" else n for n in notes]
    return mods, notes


def start_echoes(build: Any) -> None:
    """At a pass's start: the last pass's Echo hits are what the readers take; this pass counts its own anew."""
    build.echo_hits, build.echo_next = dict(getattr(build, "echo_next", None) or {}), {}
    build.added_hits, build.added_next = dict(getattr(build, "added_next", None) or {}), {}


def add_echo(build: Any, group: int | None, name: str, hits_a_use: float) -> None:
    """Count `hits_a_use` more Echo hits for each use of a skill (a mean over its uses)."""
    if hits_a_use <= 0:
        return
    try:
        next_ = build.__dict__.setdefault("echo_next", {})
    except AttributeError:  # (a stand-in build)
        return
    next_[(group, name)] = next_.get((group, name), 0.0) + hits_a_use


def echo_a_use(build: Any, group: int | None, name: str | None) -> float:
    return (getattr(build, "echo_hits", None) or {}).get((group, name), 0.0)


def main_echo(build: Any, name: str | None) -> float:
    """The main skill's Echo hits a use."""
    if not getattr(build, "echo_hits", None):
        return 0.0
    return echo_a_use(build, (build.main_group() or {}).get("index"), name)


def echo_factor(stats: dict) -> float:
    """What a reader that counts each Hit, whatever its size, multiplies the main skill's hits by."""
    from builder.search import models

    return 1 + max(models.number(stats.get(ECHO_KEY)), 0.0)


def echo_income(build: Any, name: str | None, stats: dict, share: float) -> list[dict]:
    """build.extra_income's rows: PoB's Life / Mana / Energy Shield gained on Hit, once more for each Echo hit."""
    from builder.search import models

    echo = main_echo(build, name)
    return [{"pool": pool, "per_second": echo * models.number(stats.get(f"{pool}OnHitRate")) * share, "owner": ECHO_INCOME,
             "main": 1.0, "label": f"{pool} gained on Hit from your Echoes' hits ({echo:.2f} a use)"}
            for pool in ("Life", "Mana", "EnergyShield") if echo * models.number(stats.get(f"{pool}OnHitRate")) * share > 0]


def channel_boost(build: Any, name: str | None, uses: float) -> list[tuple[float, str]]:
    """[(share, how)] of a CHANNELLED Strike's uses Ancestral Call boosts (1.0.0: they can be; PoB gives a channel none)."""
    from builder import rules10
    from builder.search import live_stats
    from builder.search.context import is_strike, skill_types_of

    group = build.main_group() if callable(getattr(build, "main_group", None)) else None
    if not rules10.on() or not name or not group or "Channel" not in (skill_types_of(build.ctx, name) or ()) or not is_strike(build.ctx, name):
        return []
    gems = {g.get("name") for g in group.get("gems") or [] if g.get("enabled", True)}
    out = []
    for call, (at, every) in CALLS.items():
        if call in gems:
            every = live_stats.value(at, "ancestral_call_spirit_strike_interval_ms", every * 1000) / 1000
            share = 1.0 if name in SUSTAINED else boosted_uses(every, uses)  # (a held channel started anew as each boost is ready)
            out.append((share, f"{call}: once every {every:g} s: {share:.0%}"))
    return out


# What a stance or a Frenzy Charge adds to a use, as HITS for the readers that count each hit (decay_hits): a blood wave, a shockwave, a
# sand disk, a sandstorm are the Skill's own Attack hits. A main's Sand Disks had a rate (build.sand_disks); its waves, and all of these
# beside another main, had none. One hit a wave (the lower reading), a flying disk at its path's hits, as their damage is read.
def stance_adds(name: str, shares: dict[str, float], speed: float, path_hits: dict[str, int] | None = None, disks: bool = False,
                wave_speed: dict | None = None) -> float:
    """Hits a use (a channel: a hit of its own) that `shares` of its uses by stance add; `disks`: with a main's Sand Disks too;
    `wave_speed` (TRAIN195 U213): mechr1.add_every's useRates row."""
    from builder.search import mechr1

    every, total = mechr1.add_every(name, wave_speed), 0.0
    for kind, (_, adds) in (mechr1.STANCE_VARIANTS.get(name) or {}).items():
        if kind == "sand" and not disks and (name in mechr1.VARIANT_DISKS or name in mechr1.WINDOW_DISK_S):
            continue
        share = shares.get(kind, 0.0) + (shares.get("both", 0.0) if kind != "ready" else 0.0)
        for a in adds:
            uses = (1 / (every[a] * speed) if speed > 0 else 0.0) if a in every else 1.0
            total += share * uses * max((path_hits or {}).get(a, 1), 1)
    return total


def note_added(build: Any, group: int | None, name: str, hits_a_use: float) -> None:
    """Publish stance_adds for the next pass (start_echoes hands it over)."""
    if hits_a_use > 0:
        build.__dict__.setdefault("added_next", {})[(group, name)] = hits_a_use


def added_hits(build: Any, group: int | None, name: str, uses: float, side: bool = False) -> float:
    """The added hits a second at `uses` hitting uses a second: the published ones, else a Frenzy use's disks, else (beside another
    main) the disks from the Sand Stance entries it left."""
    from builder.search import conditions, mechr1, missing6, r10_models10

    rate = uses * (getattr(build, "added_hits", None) or {}).get((group, name), 0.0)
    if rate > 0 or uses <= 0:
        return rate
    left = getattr(build, "sand_left", None)
    if name in mechr1.FRENZY_DISKS:
        got = mechr1.frenzy_disks(name, uses, *conditions.charges_reaching(build, "Frenzy", name)[:2], missing6.more_disks(build, name))
    elif side and left and name in mechr1.SIDE_STANCE_DISKS:
        got = mechr1.side_stance_disks(name, uses, *left)
    else:
        return 0.0
    return mechr1.path_disk_hits(got, name, r10_models10.build_lines(build), mechr1.boss_hit_radius(build))[0]


# --- U160 and U112: the Decay an enemy holds when it dies --------------------------------------------------------------------------------
#
# Herald of Chayula (27643583, its description): "when your Attacks land Killing Blows on targets, will Consume Decay on those targets to
# cause explosions of Chaos damage" (1 Chaos a Decay before the build's modifiers, 2 m). Only Dreamer's Wrath on the boss was counted.
# Necrolyte (tree node decay1; inflict_%_of_killed_targets_decay_to_another_target 20): "Enemies you Kill inflict 20% of their Decay on
# another enemy within 3 metres". Nothing read it.
# - The Decay an enemy holds at its death: the build's Decay a second on it x the seconds it lives under your damage.
# - A lone boss: 0. A boss with adds: those that die near enough to reach him (bosses.adds_near, the preset's own places).
# - Packs: each kill's explosion reaches the pack's living neighbours; a clear-only credit. Necrolyte's part there helps the explosions
#   alone: a remover (Soul Extraction, Soulrend) has either used a monster's Decay up when it dies, or had enough of it all along.
# - Both at once: whether an Attack's Killing Blow leaves Necrolyte any Decay to pass isn't written (UNVERIFIED), so it passes none there
#   (the lower reading), the other as a row. Kills by Spells and damage over time pass it on.
BLAST_ENTRY, BLAST_METRES = "model-missing10-herald-killing-blows", 2.0  # (active_skill_base_area_of_effect_radius 20)
NECROLYTE_ENTRY = "model-missing10-necrolyte"
NECROLYTE_LINE = re.compile(r"^(?:Enemies|Targets) you Kill inflict (\d+)% of their Decay on another (?:enemy|target) within (\d+) metres$", re.I)


def held_at_death(rate: float, life: float, damage: float) -> float:
    """The Decay on an enemy of `life` as `damage` a second kills it, at `rate` Decay a second."""
    return max(rate, 0.0) * max(life, 0.0) / damage if damage > 0 else 0.0


def living_near(size: float, targets: float, pack_radius: float, reach: float) -> float:
    """How many living pack monsters a dying one has within `reach`, on average as the pack dies `targets` at a time."""
    return max(size - targets, 0.0) / 2 * within(pack_radius, reach, 2 / 3 * pack_radius)


def necrolyte(build: Any) -> tuple[float, float]:
    """(the part of its Decay a killed enemy passes on, metres) from the build's own lines; (0, 0) without it."""
    try:
        texts = [str(e["text"]).strip() for e in build.call("sourceLines")["lines"]]
    except Exception:  # (a stand-in build)
        return 0.0, 0.0
    got = [m for t in texts if (m := NECROLYTE_LINE.match(t))]
    return (sum(float(m.group(1)) for m in got) / 100, max(float(m.group(2)) for m in got)) if got else (0.0, 0.0)


def _dying_adds(build: Any, metres: float) -> tuple[float, float, str]:
    """(adds that die within `metres` of the boss a second, an add's Life, how); 0 for a mapping request."""
    from builder.search import bosses, packs

    if packs.is_mapping_build(build):
        return 0.0, 0.0, "map packs: no boss"
    name = bosses.of({"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None)}).name
    near, _, how = bosses.adds_near(name, metres)
    return near, bosses.add_life(name)[0], how


def passed_decay(build: Any, sources: list[tuple[str, float, float]]) -> tuple[float, str]:
    """(Decay a second Necrolyte moves from dying adds to the boss, how; "" without it) for soul.decay_sources' list."""
    from builder import rules10
    from builder.search import models, objective, packs
    from builder.search.context import skill_types_of

    share, metres = necrolyte(build)
    if share <= 0 or not rules10.on() or not sources:
        return 0.0, ""
    near, life, how = _dying_adds(build, metres)
    damage = objective.main_dps(build.call("stats", fields=[p + f for p in ("", "Minion.") for f in packs.KILL_FIELDS]))
    rate = share * near * held_at_death(sum(r * u for _, r, u in sources), life, damage)
    group = build.main_group() or {}
    skills, at = group.get("skills") or [], int(group.get("mainActiveSkill") or 1)
    name = skills[at - 1].get("name") if 0 < at <= len(skills) else None
    text = f"Necrolyte: {share:.0%} of a dying add's Decay, {near:.3f} adds a second dying within {metres:g} m of the boss ({how}): {rate:,.1f} Decay/s"
    if any(n == models.HERALD_OF_CHAYULA for n, _, _ in sources) and "Attack" in (skill_types_of(build.ctx, name) or ()):
        return 0.0, f"{text}, not counted: your Attack's Killing Blow has the Herald Consume it first (the lower reading, UNVERIFIED)"
    return rate, text


def herald_blasts(build: Any, main: Any, hits: float, level: int, inflicted: float, worth: float, forbidden=frozenset()
                  ) -> tuple[float, list[dict]]:
    """(added DPS on the boss, the note with its clear-only credit) of the Killing Blows' explosions: `hits` the main's Attack hits a
    second, `worth` the damage of one Decay with the build's modifiers."""
    from builder.search import bosses, missing6, models, objective, packs

    if BLAST_ENTRY in forbidden or hits <= 0 or worth <= 0 or main is None:
        return 0.0, []
    stats = build.call("stats", fields=[*dict.fromkeys((*packs.KILL_FIELDS, *objective.CLEAR_PARTS, "EffectiveMovementSpeedMod", packs.USE_SHARE))])
    damage = objective.per_second(stats)
    if damage <= 0:
        return 0.0, []
    by_hit = min(models.number(stats.get("TotalDPS")) / damage, 1.0)  # (damage over time lands no Killing Blow)
    decay = models.decay_from_hits(models.HERALD_OF_CHAYULA, hits, level) * max(0.0, 1 + inflicted / 100)
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    near, life, how = _dying_adds(build, BLAST_METRES + bosses.hit_radius({"_boss": boss})[0])
    added = near * by_hit * held_at_death(decay, life, damage) * worth
    note = {"label": "Herald of Chayula: its explosions at your Killing Blows*", "confidence": "LOW", "entry": BLAST_ENTRY}
    parts, cleared = [f"on the boss {added:,.1f} DPS ({near:.3f} adds a second die within its reach: {how})"], 0.0
    if missing6.clears(build):
        got = objective.clear_estimate({**stats, **packs.own_chains(build)}, damage)
        caught = living_near(objective.PACK_SIZE, got["targets"], objective.PACK_RADIUS / 10, BLAST_METRES)
        cleared = min(decay * worth, damage) * by_hit * caught
        note[objective.CLEAR_ADDED_NOTE] = cleared
        parts.append(f"on packs +{cleared:,.0f} DPS of clearing ({caught:.2f} living neighbours within {BLAST_METRES:g} m of a kill on average)")
    share, _ = necrolyte(build)
    if share > 0:
        parts.append(f"with Necrolyte passing on {share:.0%} of that Decay too (UNVERIFIED: the Herald Consumes it at the same Killing Blow): "
                     f"+{share * (added + cleared):,.0f} more")
    if added <= 0 and cleared <= 0:
        return 0.0, []
    return added, [{**note, "value": f"{added:,.0f} DPS on the boss, +{cleared:,.0f} while clearing",
                    "basis": (f"a dying enemy holds the Decay {main.name} put on it ({decay:,.0f} a second while it lives), and {by_hit:.0%} of its "
                              f"damage is hits, which can land the Killing Blow; {worth:.2f} damage a Decay; " + "; ".join(parts)),
                    "play": "Kill with your Attack: each kill explodes its own Decay. A lone boss with no adds gives none of it"}]


# --- U127: what your other skills kill on a map --------------------------------------------------------------------------------------------
#
# packs.kill_stats worked a map's kills a second out from the main skill's (or its Minions') own DPS, at its full pace. The clear score
# itself reads the whole build's DPS (Objective.clear_damage), with the main at the time your other presses leave it. So everything that is
# paid by a kill saw too few kills where side skills deal much of the damage, and too many where pressing them takes much of the time.
# Now: the main at its share of your time (a Minion main fights on by itself: whole), and every other Full DPS entry at its own scale,
# hitting ONE monster at a time (the lower reading; as first_kills has it). Not in: damage worked out outside Path of Building (part of it
# is paid by kills, which would feed itself) and the monsters' hits on you, whose pack fight still lasts as long as the main alone needs.
MAIN_KILLS = "_map_main_share"  # kill_stats' key on a map: the main skill's share of the damage the kills take


def every_kill(build: Any, stats: dict, main: Any) -> tuple[dict, str]:
    """(`stats` with the damage and pace the kills are worked out from, how; as they were where nothing changes)."""
    from builder.search import assumptions, missing6, models, objective

    goal, own, minions = getattr(build, "objective", None), objective.per_second(stats), objective.per_second(stats, "Minion.")
    if main is None or goal is None:
        return stats, ""
    prefix, share = ("Minion.", 1.0) if minions > own else ("", 1.0)
    try:
        share = share if prefix else min(max(assumptions.main_time_share(build, main, hits=False, cost=False), 0.0), 1.0)
        rest = missing6.other_damage(build, stats, main.name) if getattr(goal, "full", False) else 0.0
    except (AttributeError, KeyError, TypeError):  # (a stand-in build)
        return stats, ""
    if share >= 1 and rest <= 0:
        return stats, ""
    targets = objective.clear_estimate(stats, 1.0)["targets"]
    off = "" if prefix else "Minion."
    mine, others = max(own, minions) * share, rest / targets
    seen = {**stats, f"{prefix}CombinedDPS": mine + others, f"{prefix}ShowAverage": 0,
            f"{off}CombinedDPS": 0.0, f"{off}ShowAverage": 0, f"{prefix}Speed": models.number(stats.get(f"{prefix}Speed")) * share,
            MAIN_KILLS: mine / (mine + others) if mine + others > 0 else 1.0}  # (killer_charges)
    return seen, (f"; {main.name} at {share:.0%} of your time" + (f", and {rest:,.0f} DPS of your other skills on one monster at a time (LOW)"
                                                                 if rest > 0 else ""))
