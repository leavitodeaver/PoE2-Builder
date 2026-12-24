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

import re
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
    "Shard of Winter": ("ShardOfWinterIceFragmentsPlayer", (1.0, 40.0)),
    "Arohongui's Bloodmoon": ("ArohonguiBloodMoonIceFragmentsPlayer", (1.0, 40.0)),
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


# --- Glory and Rage from your Warcries (MISSING_LIST U22, U23; UNDERCOUNTS) ---------------------------------------------
# "Skills generate N Glory when you Warcry" (glory_skills_generate_X_glory_when_you_warcry 3-5: the Glorious Plate's implicit
# and the Bloodforged one) feeds every Glory skill at each Warcry you use. "Warcries grant N Rage per 5 Power of Enemies in
# range" (warcry_grant_X_rage_per_5_power 1-2: the Roaring Talisman's implicit) is Raging Cry's own stat on an item, so every
# Warcry grants it, not just a supported one. Both come from the build's own Warcries at their real rates; none used: 0.
GLORY_WARCRY = re.compile(r"^Skills generate (\d+(?:\.\d+)?) Glory when you Warcry$", re.I)
GLORY_WARCRIES = "_glory_warcries"  # (stats key: {Warcry: uses a second})
WARCRY_RAGE = re.compile(r"^Warcries grant (\d+(?:\.\d+)?) Rage per 5 Power of Enemies in range$", re.I)
WARCRY_RAGE_TAG = "MISSING3WarcryRage"
WARCRY_RAGE_SAID = "of it from your items' 'Warcries grant Rage' line"


def is_warcry(gems: dict, name: str) -> bool:
    return "Warcry" in ((gems.get(name) or {}).get("skillTypes") or ())


def warcry_uses(build: Any) -> dict[str, float]:
    """{Warcry: uses a second} of the Warcries you press. Left out: a triggered one (triggering isn't using it: KeywordPopups
    Trigger), and one that costs Glory (its rate waits on the Glory this would feed)."""
    from builder.search import conditions, models

    ctx = getattr(build, "ctx", None)
    gems = getattr(ctx, "all_gems", None) or getattr(ctx, "gems", None) or {}
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    triggered = {x["name"] for g in groups for x in g.get("skills") or [] if x.get("triggered")}
    where = {n["name"]: g["index"] for g in groups for n in g.get("gems") or [] if n.get("enabled", True)
             and is_warcry(gems, n["name"]) and n["name"] not in triggered and n["name"] not in models.GLORY_SKILLS}
    if not where:
        return {}
    choices = models.press_choices(build)
    rates = {r.get("index"): conditions.skill_use_rate(r, choices)[0]
             for r in build.call("useRates", indices=sorted(set(where.values())))["rates"]}
    return {n: rates[i] for n, i in where.items() if rates.get(i, 0.0) > 0}


def glory_warcries(build: Any, texts: Iterable[str]) -> dict:
    """{GLORY_WARCRIES: warcry_uses} for models.glory_plan; {} (no bridge call) without the Glory line."""
    return {GLORY_WARCRIES: warcry_uses(build)} if any(GLORY_WARCRY.match(t.strip()) for t in texts) else {}


def glory_from_warcries(name: str, each: float, stats: dict) -> tuple[float, float, str]:
    """(Glory a second, gains a second, how): `each` Glory a Warcry gives the Glory skill `name`."""
    cries = {n: float(u) for n, u in (stats.get(GLORY_WARCRIES) or {}).items() if n != name and u > 0}
    rate = sum(cries.values())
    said = f"'Skills generate {each:g} Glory when you Warcry'"
    if rate <= 0:
        return 0.0, 0.0, f"{said}: 0 (no Warcry of the build is used)"
    return each * rate, rate, (f"+{each * rate:.2f}/s from your Warcries ({said}: "
                               + ", ".join(f"{n} {u:.3f}/s" for n, u in sorted(cries.items())) + ")")


def warcry_rage(texts: Iterable[str]) -> float:
    """The Rage per 5 Power each Warcry grants from your items' lines (0: none)."""
    return sum(float(m.group(1)) for t in texts if (m := WARCRY_RAGE.match(t.strip())))


def cry_with(said: str) -> str:
    """What to name beside a Warcry's Rage row: Raging Cry, or nothing where your items' line grants (part of) it."""
    return "" if WARCRY_RAGE_SAID in said else " with Raging Cry"


def warcry_rage_mods(texts: Iterable[str], names: Iterable[str], gems: dict) -> list[dict]:
    """[PoB's Condition:CanGainRage] for a build with the line and a Warcry, else []. PoB needs it before Rage held reaches the
    damage, and its ModParser reads only this line's older wordings (checked: vendor ModParser "warcries grant ...")."""
    from builder.search import models

    if warcry_rage(texts) <= 0 or not any(is_warcry(gems, n) for n in names):
        return []
    return [models.raw_mod("Condition:CanGainRage", "FLAG", 1, tag=WARCRY_RAGE_TAG)]


# --- Redbeak: "You count as on Low Life if you reached Low Life in the past 20 seconds" (U20; an UNDERCOUNT) -------------
# unique_count_as_low_life_for_X_ms_on_reaching_low_life 20000. Each skill use that takes Life to Low Life starts the 20 s
# again, so spending Life there once in 20 s keeps it all fight. The boss's hits taking you there aren't counted (0, said).
LOW_LIFE_LINGERS = re.compile(r"^You count as on Low Life if you reached Low Life in the past (\d+(?:\.\d+)?) seconds?$", re.I)


def low_life_lingers(seconds: float, share: float, how: str, uses: float) -> tuple[float, str]:
    """(share of the fight you count as on Low Life, how): `share` of it your Life is really that low, reached at each of
    `uses` a second."""
    if share <= 0:
        return 0.0, (f"your line counts {seconds:g} s after reaching Low Life, which spending never does ({how}; the boss's "
                     "hits taking you there not counted)")
    up = min(1.0, max(share, seconds * max(uses, 0.0)))
    return up, (f"your line counts {seconds:g} s after each time you reach Low Life, {uses:.2f} times a second: {up:.0%} "
                f"({how}; the boss's hits taking you there not counted)")


# --- Guard on entering Ready Stance (Defensive Stance, U29) and from Darkness (Cloak of Darkness, U30) -------------------
DEFENSIVE_STANCE, DEFENSIVE_SET = "Defensive Stance", "SupportDefensiveStancePlayer"
CLOAK_SET, CLOAK_STAT = "CloakOfDarknessPlayer", "skill_buff_grants_gain_X_guard_per_darkness_consumed"
CLOAK_SECONDS_STAT = "skill_buff_grants_guard_on_darkness_consumed_duration_ms"


def defensive_guard(level: float, life: float) -> tuple[float, float, str]:
    """(Guard, seconds, how) one entry to Ready Stance grants: "gain Guard equal to 5% of maximum Life plus N" (N by the
    supported skill's level: 100 at 20), for 4 s."""
    pct = live_stats.value(DEFENSIVE_SET, "gain_%_of_maximum_life_as_guard_on_entering_readied_stance", 5.0)
    flat = live_stats.value(DEFENSIVE_SET, "gain_X_guard_on_entering_readied_stance", 5.0 * level, level)
    seconds = live_stats.value(DEFENSIVE_SET, "entering_readied_stance_guard_duration_X_ms", 4000.0) / 1000
    return pct / 100 * life + flat, seconds, f"{pct:g}% of your {life:,.0f} maximum Life plus {flat:g} (level {level:g})"


def defensive_stances(groups: Iterable[dict], enters: Iterable[str]) -> list[tuple[str, float]]:
    """[(the skill that enters Ready Stance, its gem level)] of each enabled group holding Defensive Stance."""
    names, out = tuple(enters), []
    for g in groups:
        held = [n for n in g.get("gems") or [] if n.get("enabled", True)]
        if g.get("enabled") is not False and any(n.get("name") == DEFENSIVE_STANCE for n in held):
            out += [(n["name"], float(n.get("level") or 1)) for n in held if n.get("name") in names]
    return out


def cloak_per_darkness(level: float | None) -> tuple[float, float]:
    """(Guard a Darkness consumed, seconds) of Cloak of Darkness at its gem level (22 at 20, for 4 s; no level: 13's 10)."""
    return (live_stats.value(CLOAK_SET, CLOAK_STAT, 10.0, level or 13),
            live_stats.value(CLOAK_SET, CLOAK_SECONDS_STAT, 4000.0) / 1000)


# --- Shard of Winter's and Arohongui's Bloodmoon's Ice Fragments (an OVERCOUNT) ------------------------------------------
# "Consumes a Cold Infusion if possible to create Chilled Ground and Trigger Ice Fragments": the gem's second skill, five
# Fragments thrown 0.1-4 m (ShardOfWinterIceFragmentsPlayer), comes from an impact that consumed an Infusion. PoB's Full DPS
# scores that skill as if cast nonstop (castTime 1), Infusion or not. Now: the impacts a second (a cast, then the 1.3 s hover:
# models.ember_fusillade_model's rhythm) x the share of them the build's Cold Infusions pay for x the share of groups with a
# Fragment on the boss, one hit a group (KeywordPopups IceFragment). No Infusion source: none.
SHARDS = {"Shard of Winter": 1.3, "Arohongui's Bloodmoon": 1.3}  # {skill: its hover, s, where PoB gives no Duration}


def shard_impacts(speed: float, share: float, hover: float) -> float:
    """Impacts a second of a shard cast at `speed` for `share` of the player's time: a cast, its hover, one impact."""
    return max(share, 0.0) / (1 / speed + max(hover, 0.0)) if speed > 0 else 0.0
