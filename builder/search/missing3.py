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
from builder.search.traced import number_cache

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
# (A67-600, AUDIT112; wrong both ways) As a SIDE skill its Infusions were read as if it were the main skill: the main skill's
# own Cold Infusions weren't taken off the supply, the shard's casts were counted a second time among the others, and the
# Inhibitor was looked for on the main skill's group. Now conditions._skill_infused shares them among every skill that
# consumes them, each shard at its impacts. And a side shard's hover passes while you use other skills, so presses further
# apart than a cast and the hover each make an impact (side_impacts); the main skill's rhythm (shard_impacts) waits it out.
SHARDS = {"Shard of Winter": 1.3, "Arohongui's Bloodmoon": 1.3}  # {skill: its hover, s, where PoB gives no Duration}
SHARD_CAST = 0.4  # s: its cast time (act_int.lua ShardOfWinterPlayer / ArohonguiBloodMoonPlayer, 1.0), before cast speed


def shard_impacts(speed: float, share: float, hover: float) -> float:
    """Impacts a second of a shard cast at `speed` for `share` of the player's time: a cast, its hover, one impact."""
    return max(share, 0.0) / (1 / speed + max(hover, 0.0)) if speed > 0 else 0.0


def side_impacts(casts: float, hover: float, cast: float = SHARD_CAST) -> float:
    """Impacts a second of a shard pressed `casts` a second between other skills: one a press, at most one a cast and its
    hover (a press during the hover grows the same shard)."""
    return min(max(casts, 0.0), 1 / (max(cast, 0.0) + max(hover, 0.0)))


def shard_uses(uses: dict[str, float], main: str | None, duration: Any) -> None:
    """`uses` ({skill: casts a second}) with each shard at its impacts, the uses that take an Infusion; `duration(skill)`: its
    hover, 0 where none is read."""
    for shard in set(uses) & set(SHARDS):
        hover = duration(shard) or SHARDS[shard]
        uses[shard] = shard_impacts(uses[shard], 1.0, hover) if shard == main else side_impacts(uses[shard], hover)


# --- Inner Rage: "Supported Skills grant Rage equal to 100% of Darkness Consumed" (U24; an UNDERCOUNT) --------------------
# support_deaths_fury_gain_x%_of_darkness_consumed_as_rage 100 (SupportDeathsFuryPlayer; "Supports Attacks"). The Darkness is
# the main skill's own Ambushes' (stealth.ambush_model publishes build.darkness_spent, read a round behind); none: 0.
INNER_RAGE, INNER_RAGE_SET = "Inner Rage", "SupportDeathsFuryPlayer"
INNER_RAGE_TAG = "MISSING3InnerRage"


def inner_rage(build: Any, main: str | None, main_gems: Iterable[str]) -> list[tuple[str, float, float, str]]:
    """[(the main skill, its Ambushes a second, the Rage each grants, how)], as conditions' roar rows; [] without both."""
    spent = getattr(build, "darkness_spent", None)
    if not main or INNER_RAGE not in set(main_gems) or not spent or spent[0] <= 0 or spent[1] <= 0:
        return []
    pct = 100 * inner_rage_pct(main_gems)
    return [(main, spent[1], spent[0] * pct / 100,
             f"{INNER_RAGE}: {pct:g}% of the {spent[0]:.3g} Darkness each Ambush consumes, {spent[1]:.3f} Ambushes/s")]


@number_cache(maxsize=512)
def ambush_space(dark: float, entry: float, cycle: float, most: float = 30.0, dark_most: float = 30.0, share: float = 1.0,
                 net: float = 0.0, net_to: float = 0.0, pause: float = 4.0, loss: float = 5.0) -> tuple[float, float]:
    """(A67-601, AUDIT112) (Rage held on average, the Darkness each Ambush finds) where Inner Rage's Rage, the build's other
    Rage and its Darkness share one space, the larger maximum (KeywordPopups: "Gaining Rage while you have Darkness will
    cause you to lose Darkness if there isn't space for both, and vice versa"), stepped to the cycle that ends where it
    starts. Over `cycle` s come `dark` Darkness a second and `net` other Rage a second (up to `net_to`, what it holds alone),
    each taking the other's place once the space is full; at the end `entry` Darkness at the Stealth entry, then the Ambush
    spends it all and `share` Rage a point arrives, WITH the Darkness gone. Without other Rage the loss, `loss` a second,
    runs from `pause` s after the Ambush. (Read as a steady flow, that Rage pushed out the very Darkness it is made from.)"""
    if cycle <= 0:
        return 0.0, 0.0
    room, steps = max(most, dark_most), 200
    dt, rage, level, found = cycle / steps, most, 0.0, 0.0
    for _ in range(150):  # (to settle)
        start, held, level = rage, 0.0, 0.0
        for i in range(1, steps + 1):
            up = net * dt if rage < net_to else 0.0
            fill = dark * dt if held < dark_most else 0.0
            over = max(rage + held + up + fill - room, 0.0)
            pushed = over * fill / (up + fill) if up + fill > 0 else 0.0
            rage = min(max(rage + up - pushed, 0.0), most)
            held = min(max(held + fill - (over - pushed), 0.0), dark_most, room - rage)
            if net <= 0 and i * dt > pause:
                rage = max(0.0, rage - loss * dt)
            level += rage / steps
        found = min(dark_most, held + entry)
        rage = min(most, min(rage, room - found) + share * found)
        if abs(rage - start) < 1e-4:
            break
    return level, found


def inner_rage_pct(main_gems: Iterable[str]) -> float:
    """Rage a point of Darkness consumed (1.0) where Inner Rage supports the main skill, else 0."""
    if INNER_RAGE not in set(main_gems):
        return 0.0
    return live_stats.value(INNER_RAGE_SET, "support_deaths_fury_gain_x%_of_darkness_consumed_as_rage", 100.0) / 100


def inner_rage_flow(build: Any) -> tuple[float, float, float, float] | None:
    """(steady Darkness a second, its part at the Stealth entry, maximum Darkness, Darkness consumed a point held) from
    stealth.ambush_model's build.darkness_spent, a round behind; None where it isn't there."""
    spent = getattr(build, "darkness_spent", None)
    return spent[2] if spent and len(spent) > 2 else None


def inner_rage_held(stats: dict, held: float, basis: str, most: float, other: tuple | None, pause: float = 4.0,
                    loss: float = 5.0) -> tuple[float, str]:
    """(Rage held, basis) of a build whose Rage counts Inner Rage's, beside the Darkness it comes from: ambush_space. `other`:
    (net Rage a second, maximum, held) of the build's other Rage alone (conditions.RAGE_NET_KEY), None without any."""
    _, uses, amount, _ = (stats.get("_inner_rage") or ((None, 0.0, 0.0, ""),))[0]
    if uses <= 0 or amount <= 0 or most <= 0 or held <= 0:
        return held, basis
    # (a row without the Ambush model's flow, a test's: its Darkness taken to come evenly)
    dark, entry, dark_most, share = stats.get("_inner_rage_space") or (amount * uses, 0.0, 30.0, 1.0)
    net, _, alone = other or (0.0, most, 0.0)
    level, _ = ambush_space(round(dark, 4), round(entry, 3), round(1 / uses, 3), most, dark_most, round(share, 4),
                            round(max(net, 0.0), 4), round(alone, 3), pause, loss)
    if level >= held - 1e-9:
        return held, basis
    return level, (f"{basis}; but the Darkness that refills takes the same space and pushes Rage out (Inner Rage's comes as "
                   f"the Ambush spends the Darkness): {level:.1f} on average, not {held:.1f}")


def inner_rage_mods(build: Any, main: str | None, main_gems: Iterable[str]) -> list[dict]:
    """[PoB's Condition:CanGainRage] while inner_rage grants any (PoB needs it before Rage held reaches the damage)."""
    from builder.search import models

    return [models.raw_mod("Condition:CanGainRage", "FLAG", 1, tag=INNER_RAGE_TAG)] if inner_rage(build, main, main_gems) else []


# --- Punch Through: "Supported Skills apply Easy Target on Knockback", 15% (U45; an UNDERCOUNT) ---------------------------
# apply_attack_projectile_weakness_%_on_knockback 15 (SupportPunchThroughPlayer; before 1.0 it was 3% a metre of Knockback,
# counted as nothing: ledger gem71-punch-through-easy-target). KeywordPopups EasyTargetDebuff: the next Projectile Attack Hit
# against the target deals increased Damage, and the debuff is consumed. So: a Melee side skill it supports, used K times a
# second, each Hit knocking back at that skill's chance, against a Projectile Attack main's H hits a second: 15% increased Hit
# Damage on min(1, K / H) of them. A boss is taken as Knocked Back like any target (MEDIUM: knockback_model reads it so; a
# shorter push is still a Knockback). The other way round (the main skill Melee, a side skill's Projectile Hits):
# punch_through_main (A67-603).
PUNCH_THROUGH, PUNCH_SET, PUNCH_ENTRY = "Punch Through", "SupportPunchThroughPlayer", "model-missing3-punch-through"
LAND_KNOCKBACK = "leap_slam_always_knockback_within_range"
KNOCKS_BACK = {  # {Melee Attack whose own Hits Knock Back (global_knockback, or LAND_KNOCKBACK): its stat set}
    # (A67-603, AUDIT112: Rapid Assault's last stab, Leap Slam and Pounce where they land)
    "Rapid Assault": "RapidAssaultFinalHitPlayer", "Leap Slam": "LeapSlamPlayer", "Pounce": "WolfPouncePlayer",
    "Armour Breaker": "ArmourBreakerPlayer", "Engage": "EngagePlayer", "Wind Blast": "GaleStrikePlayer",
    "Siphoning Strike": "SiphoningStrikePlayer", "Whirling Slash": "WhirlingSlashPlayer", "Wing Blast": "WingBlastPlayer"}


def knocks(skill: str, supports: Iterable[str], texts: Iterable[str]) -> tuple[float, str]:
    """(the chance a Hit of a side skill Knocks Back, why): its own flag, a Knockback support, else your items' lines."""
    from builder.search import models

    if skill in KNOCKS_BACK and any(live_stats.flag(KNOCKS_BACK[skill], s, True) for s in ("global_knockback", LAND_KNOCKBACK)):
        return 1.0, f"{skill}'s Hits Knock Back"
    if "Knockback" in set(supports):
        return 1.0, "its Knockback support"
    chance, said = models.knockback_chance(0.0, texts)
    return chance, "; ".join(said) or "no source of Knockback"


def punch_through(main: str, types: Iterable[str], hits: float, sides: Iterable[tuple[str, list[str], float]],
                  texts: list[str], forbidden: Iterable[str] = ()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a Projectile Attack `main` landing `hits` a second; `sides`: [(skill, its supports, uses a second)]
    of the other groups Punch Through supports."""
    from builder.search import models

    sides = list(sides)
    if not sides or PUNCH_ENTRY in set(forbidden) or not {"Projectile", "Attack"} <= set(types):
        return [], []
    size = live_stats.value(PUNCH_SET, "apply_attack_projectile_weakness_%_on_knockback", 15.0)
    pushes, parts = 0.0, []
    for skill, supports, uses in sides:
        chance, why = knocks(skill, supports, texts)
        pushes += max(uses, 0.0) * chance
        parts.append(f"{skill} {uses:.3f} uses/s x {chance:.0%} ({why})")
    share = min(1.0, pushes / hits) if hits > 0 else 0.0
    mods = [models.raw_mod("Damage", "INC", size * share, skill=main, mod_flags=["Hit"])] if share > 0 else []
    return mods, [{
        "label": f"{PUNCH_THROUGH}: Easy Target on the boss*", "value": f"{size * share:.1f}% increased Hit Damage",
        "confidence": "MEDIUM", "entry": PUNCH_ENTRY,
        "basis": (f"each Knockback makes the next Projectile Attack Hit deal {size:g}% increased Damage: " + "; ".join(parts)
                  + f" = {pushes:.3f} a second against {main}'s {hits:.2f} hits/s: {share:.0%} of them (a boss is Knocked Back "
                  "like any target, MEDIUM)"),
        "play": f"Hit the boss with {', '.join(s for s, *_ in sides)} between shots: without it 0%, with it "
                f"{size * share:.1f}% increased Hit Damage on average" if share > 0 else ""}]


def punch_through_main(main: str, main_types: Iterable[str], supports: Iterable[str], hits: float,
                       sides: Iterable[tuple[str, float]], texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(A67-603, U45's other half; an UNDERCOUNT) (mods, notes) for a Melee `main` that Punch Through supports, landing `hits`
    a second: its Knockbacks help the Projectile Attacks among `sides` [(skill, uses a second)]. One Hit a use takes the
    debuff, so a skill whose projectiles all hit one target is left out (how many land isn't read for a side skill: 0)."""
    from builder.search import models

    supports = set(supports)
    if PUNCH_THROUGH not in supports or not {"Melee", "Attack"} <= set(main_types) or hits <= 0:
        return [], []
    chance, why = knocks(main, supports, texts)
    size = live_stats.value(PUNCH_SET, "apply_attack_projectile_weakness_%_on_knockback", 15.0)
    mods, notes, pushes = [], [], hits * chance
    for skill, uses in sides:
        if uses <= 0 or skill in models.SHOTGUN_SKILLS | models.SEQUENCE_SKILLS:
            continue
        share = min(1.0, pushes / uses)
        pushes = max(0.0, pushes - uses * share)  # (each Knockback helps one Hit)
        if share <= 0:
            continue
        mods.append(models.raw_mod("Damage", "INC", size * share, skill=skill, mod_flags=["Hit"]))
        notes.append({"label": f"{PUNCH_THROUGH}: Easy Target for {skill}*", "entry": PUNCH_ENTRY, "confidence": "MEDIUM",
                      "value": f"{size * share:.1f}% increased Hit Damage",
                      "basis": f"{main}'s {hits:.2f} hits/s x {chance:.0%} ({why}) Knock the boss Back; {skill} is used "
                               f"{uses:.3f} times a second: {share:.0%} of its uses find the boss an Easy Target",
                      "play": f"Hit the boss with {main} before each {skill}: without it 0%, with it {size * share:.1f}%"})
    return mods, notes


# --- Stone Ward (Titanrot Cataphract; U21; an UNDERCOUNT, a row) ---------------------------------------------------------
# "While active, stores a portion of Physical Damage you prevent from Hits you take. Using this skill ... grant[s] Guard":
# stone_ward_gains_%_of_mitigated_physical_damage_as_guard 30, stone_ward_maximum_stored_mitigated_physical_damage 1158 at
# level 20; Guard for 6 s (stone_ward_guard_duration_ms), and none is stored while that Guard is up. The most Guard over a
# fight comes from using it once full: a cycle is the time to fill it + 6 s.
STONE_WARD, STONE_SET, STONE_ACTIVE = "Stone Ward", "StoneWardPlayer", "StoneWardActivePlayer"
STONE_PCT, STONE_CAP = "stone_ward_gains_%_of_mitigated_physical_damage_as_guard", "stone_ward_maximum_stored_mitigated_physical_damage"


def stone_ward(prevented: float, pct: float = 0.0, cap: float = 0.0) -> tuple[float, float, float, str]:
    """(Guard a use, uses a second, its seconds, how) from `prevented` Physical damage a second; `pct` / `cap`: the build's
    own copy's (quality, level), else the level 20 ones."""
    pct = pct or live_stats.value(STONE_SET, STONE_PCT, 30.0)
    cap = cap or live_stats.value(STONE_SET, STONE_CAP, 1158.0, 20)
    seconds = live_stats.value(STONE_ACTIVE, "stone_ward_guard_duration_ms", 6000.0) / 1000
    if prevented <= 0:
        return cap, 0.0, seconds, "no Physical damage prevented from the boss's Hits: nothing stored"
    fill = cap / (pct / 100 * prevented)
    return cap, 1 / (fill + seconds), seconds, (f"{pct:g}% of the {prevented:,.0f} Physical damage a second you prevent, up to "
                                                f"{cap:,.0f}: full after {fill:.1f} s, none stored while the Guard is up; "
                                                "used each time it is full")


# --- Stormshroud's buff while you stand in the storm (Zalatl's Ire's Stormhunt; U44; an UNDERCOUNT) -----------------------
# StormshroudPlayer: physical_damage_taken_%_as_lightning 30 ("of Physical damage from Hits taken as Lightning damage"),
# hit_damage_electrocute_multiplier_+%_final_granted_while_within_stormshroud 30. The storm stands where you landed: you are in
# it while it is up and the boss hasn't walked off with you after it (Assumptions.linger_child's own two shares).
SHROUD_SET, SHROUD_TAG = "StormshroudPlayer", "model-missing3-stormshroud"


def storm_buff(share: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes): both parts at the `share` of the fight you stand in the storm."""
    from builder.search import models

    share = min(max(share, 0.0), 1.0)
    if share <= 0:
        return [], []
    taken = live_stats.value(SHROUD_SET, "physical_damage_taken_%_as_lightning", 30.0) * share
    build_up = live_stats.value(SHROUD_SET, "hit_damage_electrocute_multiplier_+%_final_granted_while_within_stormshroud", 30.0) * share
    return [models.raw_mod("PhysicalDamageFromHitsTakenAsLightning", "BASE", taken, tag=SHROUD_TAG),
            models.raw_mod("EnemyElectrocuteBuildup", "MORE", build_up, tag=SHROUD_TAG)], [{
                "label": "Stormshroud: standing in the storm*", "entry": SHROUD_TAG, "confidence": "LOW-MEDIUM",
                "value": f"{taken:.0f}% of Physical Hits taken as Lightning, {build_up:.0f}% more Electrocute buildup",
                "basis": f"30% each while you stand in it, {share:.0%} of the fight: {how}",
                "play": "Fight from inside the storm: without it 0%, with it 30% while you stand there"}]


# --- Blazing Vortex's copied arrows (The Flame of Hope; U32; an UNDERCOUNT) -----------------------------------------------
# "Arrows, thrown Spears and Crossbow bolts fired at the Vortex are sucked into it, causing the Vortex to spit out a ring of
# copied Projectiles ... Returning Projectiles cannot be copied." A use (8 s cooldown) lands 8 Vortices (BlazingVortexPlayer:
# number_of_additional_projectiles 7, base_number_of_tornado_shots_allowed 8), each taking tornado_shot_number_of_hits_allowed
# 3 projectiles and lasting 15 s; a ring is 7 copies (BlazingVortexNovaPlayer base_number_of_projectiles) at
# tornado_shot_projectile_damage_+%_final -13 (level 20), flying 6 m. It is Tornado Shot's Tornado with other numbers
# (models.tornado_copy_model), so read the same way: one copy of a ring hits a target once; a copy hits by the ring's angular
# share where the boss stands. The Vortices are taken as landing evenly within the skill's 4 m secondary radius of the boss
# (LOW-MEDIUM: active_skill_base_secondary_area_of_effect_radius 40; the game's own scatter isn't in the export).
VORTEX, VORTEX_SET, VORTEX_NOVA, VORTEX_TAG = ("Blazing Vortex", "BlazingVortexPlayer", "BlazingVortexNovaPlayer",
                                               "model-missing3-blazing-vortex")


def scattered_ring(boss_radius: float, spread: float, ring: int, reach: float) -> float:
    """models.tornado_ring_share averaged over Vortices lying evenly in a circle of `spread` m around the boss."""
    from builder.search import models

    steps = 40
    at = [(i + 0.5) / steps * spread for i in range(steps)]
    return sum(d * models.tornado_ring_share(boss_radius, d, ring, reach) for d in at) / sum(at)


def vortex_copy_model(main: Any, main_types: Iterable[str], stats: dict, own: dict, sets: list[dict] | None = None,
                      weapons: Iterable[str] = (), boss: dict | None = None, returning: float = 0.0,
                      return_more: float = 0.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the main skill's arrows fired into Blazing Vortex's Vortices, when that out-damages shooting the boss.
    `own`: the Vortex's {hits, penalty, seconds, cooldown, use} (vortex_copies); the rest as models.tornado_copy_model."""
    from builder.search import bosses, models

    label = f"{VORTEX}: {main.name}'s arrows fired into the Vortices*"
    note = {"label": label, "entry": VORTEX_TAG, "confidence": "LOW-MEDIUM"}
    if (not main.attack or "Projectile" not in set(main_types) or main.triggered
            or (set(weapons) and not set(weapons) & models.TORNADO_WEAPONS)):
        return [], [{**note, "value": 0, "basis": f"{main.name} isn't a projectile attack you fire (arrows, thrown spears, "
                                                  "bolts), so the Vortices copy nothing of it"}]
    speed = models.number(stats.get("Speed"))
    hits, cooldown, use = own["hits"], own["cooldown"], own["use"]
    if speed <= 0 or hits <= 0 or cooldown <= 0 or use <= 0 or use >= cooldown:
        return [], [{**note, "value": 0, "basis": "no use rate read from PoB: not counted"}]
    count, fired_how = models.tornado_fired_count(main.stat_set, sets or [],
                                                  max(models.number(stats.get("ProjectileCount")), 1.0))
    vortices = min(1 + live_stats.value(VORTEX_SET, "number_of_additional_projectiles", 7.0),
                   live_stats.value(VORTEX_SET, "base_number_of_tornado_shots_allowed", 8.0))
    ring = int(live_stats.value(VORTEX_NOVA, "base_number_of_projectiles", 7.0))
    reach = live_stats.value(VORTEX_NOVA, "tornado_shot_projectile_range", 60.0) / 10
    spread = live_stats.value(VORTEX_SET, "active_skill_base_secondary_area_of_effect_radius", 40.0) / 10
    uses = min(vortices * hits / count, speed * min(cooldown - use, own["seconds"]))  # (main skill uses a cooldown)
    boss = boss or {}
    radius = bosses.hit_radius(boss)[0]
    stay, stay_how = bosses.stay_share(boss, spread, uses / speed)
    near = scattered_ring(radius, spread, ring, reach)
    away = max(bosses.relocations(boss, gain=False)[1], spread + radius)
    far = models.tornado_ring_share(radius, away, ring, reach)
    share = stay * near + (1 - stay) * far
    direct = count if main.name in models.SHOTGUN_SKILLS | models.SEQUENCE_SKILLS else 1.0
    # (HOTMECH1, 1.0.0b line 26) a Returning arrow's copies deal nothing, and a copy doesn't return as a direct shot does
    kept = (1 - min(max(returning, 0.0), 1.0)) / (1 + max(return_more, 0.0) / 100)
    each = count * (1 + own["penalty"] / 100) / direct * share * kept
    factor = 1 + (uses * (each - 1) - speed * use) / (speed * cooldown)
    how = (f"{vortices:g} Vortices every {cooldown:.1f} s, {hits:g} projectiles each; {main.name} fires {count:g} a use"
           + (f" ({fired_how})" if fired_how else "") + f", so {uses:.1f} of its {speed * cooldown:.1f} uses go into them. Each "
           f"projectile becomes a ring of {ring} at {own['penalty']:+g}% damage, one copy a target, and {share:.2f} of the rings "
           f"reach the boss ({near:.2f} around it, {far:.2f} once it walks off; {stay_how}): x{each:.2f} a use against "
           f"{direct:g} direct hit(s)" + (f", x{kept:.2f} of it because Returning projectiles aren't copied" if kept < 1 else "")
           + f"; less the {use:.2f} s each Vortex use takes")
    if factor <= 1:
        return [], [{**note, "value": "x1 (shoot the boss directly)",
                     "basis": f"{how}: x{factor:.3f}, below shooting the boss, so not counted"}]
    return [{**models.line("1% more Damage", 100 * (factor - 1), skill=main.name)}], [{
        **note, "value": f"x{factor:.3f}",
        "basis": f"{how}: x{factor:.3f}. Not counted: copies that another Vortex copies again (an undercount). LOW: every "
                 "projectile taken as reaching a Vortex, each projectile's ring its own group",
        "play": f"Use {VORTEX} on the boss each time it is ready and fire {main.name} into the Vortices until they are gone. "
                f"Without it: x1; with it: x{factor:.3f}"}]


def vortex_copies(assume: Any, found: list, main: Any, stats: dict, returning: float = 0.0,
                  return_more: float = 0.0) -> tuple[list[dict], list[dict]]:
    """vortex_copy_model with the build's own Blazing Vortex: its level stats, its cooldown and its use time from PoB."""
    from builder.search import bosses, models

    build = assume.build
    vortex = next((s for s in found if s.name == VORTEX and s.group is not None), None)
    if vortex is None or main is None or main.name == VORTEX:
        return [], []
    raw = build.call("activeSkills", levelStats=[VORTEX])["skills"]
    level = next((s["levelStats"] for s in raw if s["name"] == VORTEX and s.get("levelStats")), {})
    groups = {g["index"]: g for g in build.groups()}

    def active(skill: Any) -> int:
        skills = (groups.get(skill.group) or {}).get("skills") or []
        return next((i for i, s in enumerate(skills, start=1) if s["name"] == skill.name), 0)

    rows = build.call("useRates", indices=[vortex.group], actives=[active(vortex)])["rates"] if active(vortex) else []
    row = rows[0] if rows else {}
    own = {
        "hits": (models.number(level.get(models.TORNADO_HITS_STAT))
                 or live_stats.value(VORTEX_SET, models.TORNADO_HITS_STAT, 3.0, 20))
        + models.number(vortex.support_stats.get(models.DURABILITY_STAT)),
        "penalty": models.number(level.get(models.TORNADO_DAMAGE_STAT))
        or live_stats.value(VORTEX_NOVA, models.TORNADO_DAMAGE_STAT, -13.0, 20),
        "seconds": models.number(row.get("duration"))
        or live_stats.value(VORTEX_NOVA, models.TORNADO_DURATION_STAT, 15000.0, 20) / 1000,
        "cooldown": models.number(row.get("cooldown")) or 8.0,  # (the level table's, 27491293)
        "use": models.press_action(row) if row else 0.0,
    }
    from builder.search.context import gem_named

    gem = gem_named(build.ctx, main.name)
    sets: list[dict] = []  # (as Assumptions.tornado_copies: the fired set's count)
    if main.group is not None and main.stat_set and main.stat_set not in models.TORNADO_FIRED_VARIANTS and active(main):
        sets = build.call("setRates", index=main.group, active=active(main))["sets"]
    boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT}
    return vortex_copy_model(main, gem.get("skillTypes") or [], stats, own, sets, gem.get("weaponTypes") or [], boss,
                             returning, return_more)


# --- Perfect Draw's Critical Hits (Makoto; U19; an UNDERCOUNT) ------------------------------------------------------------
# PerfectDrawSlashPlayer: attack_speed_+%_applies_to_critical_bonus, "Increases to Attack Speed apply to Critical Damage Bonus"
# (PoB's name for the slash: the "Perfect Dash" set; no reader of the stat in PoB's SkillStatMap or the bridge). Read one for
# one, as "increased Critical Damage Bonus" (MEDIUM: "Increases ... apply to" gives no other rate).
# (MISSING11 U165, AUDIT112's two questions) Only the increases: a "reduced Attack Speed" line takes nothing off. The text says
# "Increases to Attack Speed"; every other stat text of this shape (25 of them, "also apply to" / "also affect") says "Increases
# and Reductions to" (checked: every stat_descriptions file of 27643583 for "increases to" and "increases and reductions to";
# second source: poe2db's Perfect Draw page has the same line), MEDIUM. Before, the sum of both: too low with a reduced line.
# The sword's own increased Attack Speed line (Makoto's 13-23%) stays out: it is local_attack_speed_+%, another stat than the
# attack_speed_+% this one names, and changes the sword's own attacks a second (Stats 27643583), MEDIUM; with it the slash
# would have that much more "increased Critical Damage Bonus": the note says so.
PERFECT_DRAW, PERFECT_DRAW_SET = "Perfect Draw", "Perfect Dash"
PERFECT_DRAW_TAG = "model-missing3-perfect-draw"
MAIN_SPEED_INC = "MainSkillIncreases:Speed"  # (a bridge stats field: the main skill's own increases to Attack Speed)


def perfect_draw(name: str, stat_set: str | None, increased: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the main skill `name` scored at `stat_set`, with `increased` % increased Attack Speed on it."""
    from builder.search import models

    if name != PERFECT_DRAW or stat_set != PERFECT_DRAW_SET or increased <= 0:
        return [], []
    return [models.raw_mod("CritMultiplier", "INC", increased, skill=PERFECT_DRAW, tag=PERFECT_DRAW_TAG)], [{
        "label": "Perfect Draw: increased Attack Speed also raises Critical Damage Bonus*", "entry": PERFECT_DRAW_TAG,
        "confidence": "MEDIUM", "value": f"{increased:.0f}% increased Critical Damage Bonus",
        "basis": f"its {increased:.0f}% increased Attack Speed, one for one, on the slash (reductions take nothing off: the text "
                 "names increases alone). The sword's own Attack Speed line isn't counted: it changes the sword, not you; if the "
                 "game counts it, the slash has that much more"}]


# --- Open Weakness: its own 20% more damage, and Skewer's Inflicted Weaknesses (U31; UNDERCOUNTS) -------------------------
# 1.0's KeywordPopups (27491293 and 27643583 alike). Weakness: "While the enemy's current Life is within a highlighted segment of
# any Weakness, they are considered to have an Open Weakness. Enemies with an Open Weakness you can see take 20% more damage
# from you. Overlapping Weaknesses do not confer additional benefits." (the same 20 in the game's constants:
# OpenWeaknessInherentDamageBonus, the 1.0 overlay's Data/Misc.lua; nothing read it: git grep of builder, engine and ledger for
# the constant, "more damage from you" and InflictWeakness). So every build that Reveals Weaknesses (Predatory Instinct, The
# Master's Reach) was short of it. "From you": given to the player's damage, not to minions' (the text's words).
# InflictWeakness: "up to 6 Inflicted Weaknesses at a time. While enemies are Bleeding, all their Inflicted Weaknesses grow at a
# rate of 2% of the enemy's maximum Life per second." Skewer inflicts one of 8% of the boss's maximum Life, 16% if it is Heavy
# Stunned, one more while dual wielding; the boss then takes no more until it is Heavy Stunned (its ActiveSkills text). So: one
# at the first use and one at each Heavy Stun, as far as its uses a second reach.
# Readings, LOW-MEDIUM: the segments taken as lying anywhere (so two may overlap: the lower reading; the text says "you
# can see", not where); half of the growth taken as going down, the way the boss's Life moves (nothing says which way).
WEAKNESS_TAG, SKEWER, SKEWER_SET = "model-missing3-open-weakness", "Skewer", "SkewerPlayer"
OPEN_WEAKNESS_DAMAGE = 20.0  # (OpenWeaknessInherentDamageBonus)
WEAKNESS_STUNNED = 8.0  # (AppliedOpenWeaknessExtraPercentageOfMaxLifeWhenHeavyStunned)
WEAKNESS_GROWTH = 0.02  # (AppliedOpenWeaknessExpandWhenBleedingPercentagePerSecond)


def open_weakness_bonus() -> float:
    """The % more damage an Open Weakness itself gives (0 under the 0.5 rules, whose popup hasn't it)."""
    from builder import rules10

    return OPEN_WEAKNESS_DAMAGE if rules10.on() else 0.0


def inflicted_life(uses: float, stuns: float, bleeding: float, seconds: float, dual: bool) -> tuple[float, str]:
    """(the share of the boss's Life inside Skewer's Weaknesses over the fight, how), from its uses and the boss's Heavy Stuns
    a second, the share of the fight it Bleeds and the fight's `seconds`."""
    total = uses * seconds
    if total <= 0:
        return 0.0, ""
    size = live_stats.value(SKEWER_SET, "apply_weakness_for_%_of_max_health_on_hit", 8.0) / 100
    first, later = min(1.0, total), min(stuns * seconds, max(total - 1, 0.0))
    left = 1 - WEAKNESS_GROWTH / 2 * min(max(bleeding, 0.0), 1.0) * seconds  # (each stretches while Life runs through it)
    plain, stunned = (min(1.0, s / left) if left > 0 else 1.0 for s in (size, size + WEAKNESS_STUNNED / 100))
    each = 2 if dual else 1
    share = 1 - (1 - plain) ** (each * first) * (1 - stunned) ** (each * later)
    return share, (f"{SKEWER} inflicts {'two Weaknesses' if dual else 'a Weakness'} of {plain:.0%} of its Life at the start and "
                   f"of {stunned:.0%} at each of {later:.1f} Heavy Stuns in a {seconds:.0f} s fight"
                   + (f" (grown while it Bleeds, {bleeding:.0%} of the fight)" if bleeding > 0 else "")
                   + f": {share:.0%} of its Life")


def skewer_weakness(build: Any, main: str | None, stats: dict, seconds: float) -> tuple[float, str]:
    """inflicted_life for the build's own Skewer, the main skill or a pressed side skill; (0.0, "") without one."""
    from builder.search import assumptions, conditions, models

    if main == SKEWER:
        uses = models.number(stats.get("Speed"))
    else:
        uses = (assumptions.group_uses(build, SKEWER) or (0.0, ""))[0]
    if uses <= 0 or seconds <= 0:
        return 0.0, ""
    bleeds = conditions.ailment_uptime(stats, "Bleed")
    dual = bool(build.call("stats", fields=["Flag:Condition:DualWielding"]).get("Flag:Condition:DualWielding"))
    return inflicted_life(uses, models.heavy_stun_rate(stats)[0],
                          models.number(bleeds[0] if isinstance(bleeds, tuple) else bleeds), seconds, dual)


def open_weakness_damage(share: float, how: str, joint: float = 1.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the 20% more damage at the `share` of the fight's time the boss has an Open Weakness. `joint` (FIX2, U354):
    conditions.weakness_joint, what your own lines against such an enemy add by holding at the same time."""
    from builder.search import models

    more = open_weakness_bonus() * min(max(share, 0.0), 1.0)
    if more <= 0:
        return [], []
    if joint > 1.0 + 1e-6:
        more = ((1 + more / 100) * joint - 1) * 100
        how += f"; your own lines against an enemy with an Open Weakness hold at the same time (x{joint:.3f})"
    return [models.raw_mod("Damage", "MORE", more, tag=WEAKNESS_TAG)], [{
        "label": "The boss's Open Weakness: 20% more damage from you*", "entry": WEAKNESS_TAG, "confidence": "MEDIUM",
        "value": f"{more:.1f}% more damage",
        "basis": f"20% more while its Life is inside a Weakness, {share:.0%} of the fight: {how}. Minions' damage isn't raised"}]


# --- "+N to maximum Life per Charm" (Elevore; part of U40; an UNDERCOUNT) -------------------------------------------------
# maximum_life_+_per_charm, on Elevore's 1.0 text (unique_lines10). PoB has no "per Charm" (ModParser has no such text), so it
# gave 0. Counted per Charm equipped (MEDIUM: the line says only "per Charm"). (TRAIN193, on real PoB: an UNDERCOUNT to 0) A
# plain Charm has no modifier line, so sourceLines never names it: a Ruby and a Sapphire Charm read as "0 equipped". The build's
# own worn slots, up to its Charm limit, count too.
LIFE_PER_CHARM = re.compile(r"^\+?(\d+(?:\.\d+)?) to maximum Life per Charm$", re.I)
LIFE_PER_CHARM_TAG = "model-missing3-life-per-charm"


def charms_worn(build: Any) -> int:
    """The Charms in the build's open Charm slots, whether they carry a line or not."""
    from builder.search import flasks, models

    worn = getattr(build, "equipped", None) or {}
    limit = int(models.number(build.call("stats", fields=["CharmLimit"]).get("CharmLimit")))
    return sum(1 for slot in flasks.CHARM_SLOTS[:max(limit, 0)] if worn.get(slot) is not None)


def life_per_charm(lines: Iterable[dict], worn: int = 0) -> tuple[list[dict], list[dict]]:
    """(mods, notes) from the build's own lines ({"text", "source"}: sourceLines) and the Charms `worn` (charms_worn)."""
    from builder.search import models

    lines = list(lines)
    each = sum(float(m.group(1)) for e in lines if (m := LIFE_PER_CHARM.match(e["text"].strip())))
    charms = max(worn, len({e["source"] for e in lines if e["source"].startswith("item:Charm")}))
    if each <= 0:
        return [], []
    return ([models.raw_mod("Life", "BASE", each * charms, tag=LIFE_PER_CHARM_TAG)] if charms else []), [{
        "label": "Elevore: maximum Life per Charm*", "entry": LIFE_PER_CHARM_TAG, "confidence": "MEDIUM",
        "value": f"+{each * charms:g} maximum Life", "basis": f"+{each:g} for each of your {charms} equipped Charms"}]
