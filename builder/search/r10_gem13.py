"""1.0 gem models of the GEM lane's GEM13 (R10; PLAN_R10 rule 4: new 1.0 mechanics in a module of one's own).

Each is on only under the 1.0 rules (builder.rules10.on()).
"""
from __future__ import annotations

from builder import rules10
from builder.search.models import number

# Meginord's Pride (1.0 Lineage support; the overlay game-27404403 sup_str.lua SupportMeginordsPridePlayer, gemFamily
# MeginordsPride): "Supports Melee Attacks you use yourself, causing them to gain a Glory requirement and build Glory when
# Hitting enemies. Supported Skills deal more Damage and inflict Sundered Armour on targets with Fully Broken Armour.
# Cannot support skills which already require Glory." Its stats: active_skill_requires_X_glory 30,
# active_skill_generates_mp_%_glory_per_attack_hit 50, support_meginord_damage_+%_final 20,
# support_hits_inflict_sundered_armour_on_hit. PoB maps none of the last three (checked: vendor PoB's SkillStatMap.lua and
# Modules, grep meginord / glory_per_attack_hit / sundered_armour: none; the overlay carries no SkillStatMap of its own),
# and usage.py read the Glory requirement as "never", so the search never offered it (GEM12's design, report section 9).
# The rules (KeywordPopups Glory, game-27404403): "actions taken against enemies will generate Glory equal to the
# monster's Power"; "Different Skills gain and lose their own Glory separately, and each Skill can only generate Glory
# once every 0.5 seconds per monster"; "Skills lose 2 Glory per second if they haven't gained Glory in the past 15
# seconds"; "different Skills can generate Glory from the same Glorious action". So the supported skill's Glory comes
# from every Attack Hit the player lands on the boss (as the Banners' "attack hit", models.glory_row_events), 50% of the
# boss's Power a gain (10 on a Unique's 20 Power, models.boss_power with the build's Power lines; "increased Glory
# generation" scales it, models.glory_lines), at most one gain each 0.5 s (models.merged_gains), plus the build's flat
# Glory lines for "Skills which require Glory" (glory_lines' flat and Presence), less its chances to not consume Glory.
# A use needs 30, and one use's own Hit gives at most 10: the skill can't pay for itself (net -20 a use), so its uses a
# second u solve cost x u = Glory a second at u (the main skill's own hits at u, the other skills' Attack hits at their
# own rows), capped by the uses the build already makes (PoB's Speed x the main skill's share of the player's time, which
# holds the Mana / Ward cost cap: models.at_paid_share's rule, so the caps take the smaller, never multiply); no other
# source: u = 0 (CLAUDE.md: the rate from the build, never a flat one).
# Whether its own Hit counts: the text says the supported skills "build Glory when Hitting enemies" and a Strike leaves no
# lasting instance (the "no Glory while any instance of that Skill is active" rule), so it counts (MEDIUM); the row
# without it is given. The DPS: x1.20 more Damage (a Damage MORE, so its ailments follow) at the share u / PoB's rate (a
# DPS MORE that cuts its hits a second: assumptions.hit_cut). Not counted: the fight's first 30 Glory (steady state), the
# time the gate frees for other skills (they keep their own rows), Marks' Glory (glory_lines' mark: not read here, LOW).
MEGINORD = "Meginord's Pride"
MEGINORD_STATS = ("active_skill_requires_X_glory", "active_skill_generates_mp_%_glory_per_attack_hit",
                  "support_meginord_damage_+%_final")
MEGINORD_10 = (30.0, 50.0, 20.0)  # (the overlay game-27404403's values; the build's own support stats are read first)
MEGINORD_ENTRY = "model-gem13-meginords-pride"
MEGINORD_SUNDER_CHANCE = 1.0  # (support_hits_inflict_sundered_armour_on_hit: every Hit of the supported skill)


def meginord_in(group: dict | None) -> bool:
    """Is Meginord's Pride an enabled gem of this group (1.0 rules only)?"""
    return bool(rules10.on() and group and any(
        n.get("name") == MEGINORD and n.get("enabled", True) for n in group.get("gems") or []))


def meginord_glory(u: float, side: float, per_gain: float, flat: float, cost: float, own: bool = True) -> float:
    """Glory a second the supported skill keeps at `u` uses a second: per_gain x the gains a second (its own hit each
    use when `own`, the other skills' `side` Attack hits a second at random; the 0.5 s lock, models.merged_gains) + `flat`,
    less the decay when gains are more than 15 s apart (models.glory_after_decay, for a use costing `cost`)."""
    from builder.search import models
    gains = models.merged_gains(u if own else 0.0, u, side)
    glory = per_gain * gains + max(flat, 0.0)
    return models.glory_after_decay(glory, gains, cost) if gains > 0 else glory


def meginord_uses(cap: float, side: float, per_gain: float, flat: float, cost: float, own: bool = True) -> float:
    """The supported skill's uses a second its Glory pays for, at most `cap` (PoB's rate): the u where cost x u meets
    meginord_glory(u) (bisection: Glory a second grows by at most per_gain a use, less than the cost while
    per_gain < cost); `cap` when even that rate is paid."""
    if cost <= 0:
        return cap
    if cap <= 0:
        return 0.0
    if meginord_glory(cap, side, per_gain, flat, cost, own) >= cost * cap - 1e-12:
        return cap
    lo, hi = 0.0, cap
    for _ in range(80):
        mid = (lo + hi) / 2
        if meginord_glory(mid, side, per_gain, flat, cost, own) >= cost * mid:
            lo = mid
        else:
            hi = mid
    return lo


def meginord_values(rows: list[dict], main) -> tuple[float, float, float]:
    """(Glory a use, Glory per Hit as % of the boss's Power, more Damage %) from the build's activeSkills rows' support
    stats on the main skill (MEGINORD_10 where unread)."""
    got = {}
    for r in rows:
        if r.get("name") == getattr(main, "name", None) and r.get("group") == getattr(main, "group", None):
            for k, v in (r.get("supportStats") or {}).items():
                if k in MEGINORD_STATS and number(v) > 0:
                    got[k] = max(got.get(k, 0.0), number(v))
    return tuple(got.get(k) or d for k, d in zip(MEGINORD_STATS, MEGINORD_10))  # type: ignore[return-value]


def meginord_10(main, cap: float, side: float, side_how: str, lines: dict, power: float, power_how: str,
                values: tuple[float, float, float], forbidden=frozenset(), cap_how: str = "PoB's"
                ) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, share of the build's uses paid) for a main skill supported by Meginord's Pride (above). `cap`: the
    uses a second the build makes without the gate (`cap_how` says how); `side`: the other skills' Attack hits a second on the boss; `lines`: models.glory_lines' sums; `power`:
    the boss's Power with the build's lines."""
    from builder.search import models
    if main is None or MEGINORD_ENTRY in forbidden:
        return [], [], 1.0
    need, pct, more = values
    per_gain = pct / 100 * power * (1 + number(lines.get("inc")) / 100)
    flat = number(lines.get("flat")) + number(lines.get("presence"))
    cost = need * (1 - min(number(lines.get("not_consume")), 1.0)) * (1 - 0.4 * min(number(lines.get("retain")), 1.0))
    uses = meginord_uses(cap, side, per_gain, flat, cost)
    low = meginord_uses(cap, side, per_gain, flat, cost, own=False)
    share = uses / cap if cap > 0 else 0.0
    label = f"{main.name}: Meginord's Pride's Glory gate, and its {more:g}% more Damage*"
    basis = (f"Meginord's Pride (1.0): a use needs {need:g} Glory ({cost:.3g} after the build's chances to keep it); "
             f"each gain is {pct:g}% of the boss's {power:g} Power ({power_how or 'a Unique boss'})"
             + (f" x {1 + number(lines.get('inc')) / 100:.2f} (Glory generation)" if number(lines.get("inc")) else "")
             + f" = {per_gain:.3g}, at most one gain each 0.5 s, from every Attack Hit on the boss: its own Hit each use "
               f"and the other skills' {side:.2f} Attack hits/s ({side_how or 'none in the build'})"
             + (f", + {flat:.3g} Glory/s from the build's Glory lines" if flat > 0 else "")
             + f". Its uses: {uses:.3f}/s of {cap_how} {cap:.3f}/s ({share:.0%}); a use's own Hit pays at most "
               f"{per_gain:.3g} of its {cost:.3g}, so it needs other sources. Row, its own Hits not counted: "
               f"{low:.3f}/s ({(low / cap if cap > 0 else 0.0):.0%}). Then {more:g}% more Damage on each use")
    play = (f"Meginord's Pride: {main.name} needs {need:g} Glory a use, built by your Attack Hits ({per_gain:.3g} a Hit, "
            f"one gain each 0.5 s); weave in another Attack skill (without one: {main.name} alone can't refill it, x0; "
            f"with this build's: {share:.0%} of its uses)")
    mods: list[dict] = []
    if share > 0:
        mods.append(models.raw_mod("Damage", "MORE", more, main.name, tag=MEGINORD_ENTRY))
    if share < 1.0 - 1e-9:
        mods.append(models.raw_mod("DPS", "MORE", 100 * (share - 1), main.name, tag=MEGINORD_ENTRY))
    value = f"x{share * (1 + more / 100):.3f}"
    return models.main_group_only(mods, main), [{
        "label": label, "value": value, "entry": MEGINORD_ENTRY, "basis": basis, "play": play,
        "confidence": "MEDIUM (the 1.0 data and the Glory rules; its own Hit feeding it MEDIUM, the row without it)"}], share


def meginord_for(assumptions, main, group: dict | None, stats: dict, texts: list[str],
                 forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of meginord_10 for the main group (Meginord's Pride in it, 1.0), read from the build through
    `assumptions` (Assumptions: glory_stats' rows of the other skills, the build's Glory lines, the boss's Power);
    ([], []) otherwise. Sets build.meginord_share (a round behind for the Sunder-on-Hit reader)."""
    from builder.search import models
    build = assumptions.build
    if main is None or not meginord_in(group):
        build.meginord_share = None
        return [], []
    rows = build.call("activeSkills", supportStats=list(MEGINORD_STATS))["skills"]
    values = meginord_values(rows, main)
    gstats = assumptions.glory_stats(stats, main)
    side_rows = gstats.get(models.GLORY_ROWS) or []
    if not side_rows and models.number((gstats.get(models.OTHER_ATTACK_HITS) or (0.0, ""))[0]) > 0:
        other = gstats[models.OTHER_ATTACK_HITS]
        side_rows = [{"hits": number(other[0]), "attack": True, "how": other[1]}]
    side_rows = [r for r in side_rows if r.get("name") != main.name]
    side = sum(models.glory_row_events(r)["attack hit"] for r in side_rows)
    side_how = "; ".join(str(r.get("how") or r.get("name") or "") for r in side_rows
                         if models.glory_row_events(r)["attack hit"] > 0)
    lines = models.glory_lines(texts, stats)
    power = stats.get("_boss_power")
    power, power_how = (power if isinstance(power, tuple) else (models.BOSS_POWER, ""))
    speed = number(stats.get("Speed"))
    held = gstats.get("_main_share")  # (its share of the player's time, the cost cap in it: models.at_paid_share)
    held = number(held) if held is not None else models.main_paid_cut(build)
    cap_how = f"PoB's {speed:.3f}/s x the {held:.0%} it is used (time share and cost cap) ="
    mods, notes, share = meginord_10(main, speed * held, side, side_how, lines, number(power), power_how,
                                     values, forbidden, cap_how)
    build.meginord_share = share
    return mods, notes


def meginord_sunder(build, main_name: str | None) -> float:
    """The chance a Hit of the main skill Sunders a Fully Broken boss from Meginord's Pride (MEGINORD_SUNDER_CHANCE) x the
    share of its PoB uses its Glory pays (build.meginord_share, a round behind; 1 before the first), 0 without it."""
    group = build.main_group() if hasattr(build, "main_group") else None
    if not main_name or not meginord_in(group):
        return 0.0
    share = getattr(build, "meginord_share", None)
    return MEGINORD_SUNDER_CHANCE * (1.0 if share is None else max(0.0, min(1.0, number(share))))


# Prolonged Electrocution (1.0 support; the overlay game-27404403 sup_int.lua SupportProlongedElectrocutionPlayer):
# "Supports any Skill that Hits, causing Electrocution it inflicts to last longer and apply Jolt stacks on targets,
# increasing the Lightning Damage they take." Stats: active_skill_electrocute_duration_+%_final 25,
# jolt_lightning_damage_taken_+%_per_stack 5, targets_electrocuted_by_you_gain_1_jolt_per_second; its text
# (gem_stat_descriptions 1376): "Targets Electrocuted by Supported Skills gain 1 Jolt each second, up to a maximum of 6.
# After Electrocution ends on the target, Jolts persist for a duration equal to the Electrocution's duration";
# KeywordPopups Jolt: "Each Jolt increases Lightning Damage taken by the target by 5%" ... "refreshed whenever that target
# is Electrocuted". PoB maps none of the three (checked: vendor SkillStatMap.lua / Modules grep electrocute_duration /
# jolt: none; ModParser no "jolt"). It is the only Jolt source in the 1.0 data (checked: every Stats id holding "jolt",
# game-27404403, and every overlay Data file using them: this support's set and its stat description only; the jewel
# affix named "Jolting" is Shock magnitude; poe2db not checked: UNVERIFIED there).
# Model: (a) the longer Electrocution: a skill-scoped EnemyElectrocuteDuration MORE 25 (the bridge's
# ElectrocuteDurationMod multiplies the main skill's MORE of that name, so models.immobilised_share's length reads it,
# a round behind); (b) Jolt: from the boss's Electrocuted share e and one Electrocution's length L
# (models.immobilise_duration), episodes come every T = L / e; Jolts grow one a second while Electrocuted (at most 6)
# and stay L after it ends, so with gaps T - L <= L they carry into the next episode and sit at 6 (the fight's first
# 6 s of Electrocution not counted: steady state), else each episode restarts from 0 (jolt_stacks). Only the supported
# skill's Electrocutions give Jolt: its share of the bar's fill (own_part). Lightning Damage taken INC 5 x the average
# stacks on the boss (an average of an "increased" over the fight: linear in the stacks, MEDIUM).
PROLONGED = "Prolonged Electrocution"
PROLONGED_STATS = ("active_skill_electrocute_duration_+%_final", "jolt_lightning_damage_taken_+%_per_stack")
PROLONGED_10 = (25.0, 5.0)
JOLT_MAX = 6
PROLONGED_ENTRY = "model-gem13-prolonged-electrocution"


def jolt_stacks(share: float, length: float, cap: int = JOLT_MAX) -> float:
    """The boss's average Jolt stacks over the fight from its Electrocuted `share` and one Electrocution's `length` s
    (the note above)."""
    if share <= 0 or length <= 0:
        return 0.0
    share = min(share, 1.0)
    period = length / share
    if period - length <= length + 1e-9:
        return float(cap)
    whole = int(length)  # (the stacks while Electrocuted: floor(t), at most cap)
    during = sum(min(cap, k) for k in range(whole)) + min(cap, whole) * (length - whole)
    return (during + min(cap, whole) * length) / period


def prolonged_10(main, share: float, length: float, own: float, how: str, values: tuple[float, float],
                 forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a main skill supported by Prolonged Electrocution: its duration MORE and the Jolt's Lightning
    Damage taken on the boss (the note above). `own`: the supported skill's share of the Electrocute fill."""
    from builder.search import models
    if main is None or PROLONGED_ENTRY in forbidden:
        return [], []
    more, per = values
    stacks = jolt_stacks(share, length) * max(0.0, min(1.0, own))
    taken = per * stacks
    mods = models.main_group_only(
        [models.raw_mod("EnemyElectrocuteDuration", "MORE", more, main.name, tag=PROLONGED_ENTRY)], main)
    if taken > 0:
        mods.append(models.raw_mod("LightningDamageTaken", "INC", round(taken, 4), tag=PROLONGED_ENTRY, enemy=True))
    basis = (f"Prolonged Electrocution (1.0): {more:g}% more Electrocution duration (PoB maps none of it: an Electrocute "
             f"duration MORE on {main.name}); the boss is Electrocuted {share:.0%} of the fight"
             + (f" ({how})" if how else "") + f", {length:.2f} s each: Jolt (one a second while Electrocuted, at most "
             f"{JOLT_MAX}, lasting the Electrocution's length after it) averages {jolt_stacks(share, length):.2f} stacks"
             + (f" x {own:.0%} (the supported skill's share of the Electrocute buildup)" if own < 1 - 1e-9 else "")
             + f" = +{taken:.3g}% Lightning Damage taken ({per:g}% a stack; the fight's first build-up not counted)")
    play = (f"Prolonged Electrocution: Electrocute the boss with {main.name} to stack Jolt (+{per:g}% Lightning Damage "
            f"taken each, up to {JOLT_MAX}); without Electrocution: only the longer Electrocute, +0 from Jolt")
    return mods, [{"label": f"{main.name}: Prolonged Electrocution's Jolt*", "value": f"+{taken:.3g}% Lightning taken",
                   "entry": PROLONGED_ENTRY, "basis": basis, "play": play,
                   "confidence": "MEDIUM (1.0 data and text; Jolt as an average of its cycle)"}]


def prolonged_for(assumptions, main, group: dict | None, stats: dict,
                  forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of prolonged_10 for the main group (Prolonged Electrocution in it, 1.0), the Electrocuted share and
    length from models.immobilised_share / immobilise_duration on `stats`; ([], []) otherwise."""
    from builder.search import models
    if main is None or not (rules10.on() and group and any(
            n.get("name") == PROLONGED and n.get("enabled", True) for n in group.get("gems") or [])):
        return [], []
    build = assumptions.build
    got = {}
    for r in build.call("activeSkills", supportStats=list(PROLONGED_STATS))["skills"]:
        if r.get("name") == main.name and r.get("group") == main.group:
            for k, v in (r.get("supportStats") or {}).items():
                if k in PROLONGED_STATS and number(v) > 0:
                    got[k] = number(v)
    values = tuple(got.get(k) or d for k, d in zip(PROLONGED_STATS, PROLONGED_10))
    if "ElectrocuteDurationMod" not in stats:  # (the Electrocute length field, as conditions' IMMOBILISE_FIELDS read it)
        stats = {**stats, **build.call("stats", fields=["ElectrocuteDurationMod"])}
    share, how = models.immobilised_share(stats, "Electrocute")
    length = models.immobilise_duration(stats, "Electrocute")
    at = models.at_main_share(stats)
    mine = models.hits_per_second(at) * number(stats.get("ElectrocuteBuildupAvg")) / 100
    every = mine + models.thorns_fill(stats, "Electrocute") + models.others_fill(stats, "Electrocute")
    own = mine / every if every > 0 else 0.0
    return prolonged_10(main, share, length, own, how, values, forbidden)  # type: ignore[arg-type]


# Overpowering Fury (1.0 support; the overlay game-27404403 sup_str.lua SupportOverpoweringFuryPlayer, gemFamily Fury):
# "Supports damaging Skills and Warcries you use or Trigger yourself. Heavily Stunning a target with Supported Skills
# infuses your damage with Physical damage for a short time." Stats and texts (gem_stat_descriptions):
# support_fury_buff_grant_%_added_physical_damage 25 + support_fury_base_buff_duration 5000: "Gain 25% of Damage as
# Physical Damage for 5 seconds on Heavy Stunning an enemy with Supported Skills"; support_fury_hit_damage_stun_
# multiplier_+%_final -50: "Supported Skills have 50% less Stun buildup". PoB maps none of the three (checked: vendor
# SkillStatMap.lua: support_fury_* absent; its active_skill_ / support_brink_hit_damage_stun_multiplier_+%_final map to
# EnemyHeavyStunBuildup MORE, the name used here), so before it was +0 and its less Stun buildup missing (an OVERCOUNT of
# the build's Heavy Stuns, and of every reader of them).
# Model: the less Stun buildup as a skill-scoped EnemyHeavyStunBuildup MORE -50 (PoB's own reading of the sibling stats;
# models.heavy_stun_rate reads the main skill's buildup from PoB, a round behind); the buff: "your damage" (every skill:
# a DamageGainAsPhysical BASE with no skill tag) at its uptime from the build's Heavy Stuns the supported skill lands
# (models.heavy_stun_rate x (1 - stun_landed_by_others): the stuns landed by the other sources' hits aren't "with
# Supported Skills"), each refreshing a 5 s buff: min(1, 5 x stuns a second) (stuns spaced evenly, the upper reading;
# the fight's first stun's wait not counted: steady state). No Heavy Stun: +0 with the note (still 50% less buildup).
FURY = "Overpowering Fury"
FURY_STATS = ("support_fury_buff_grant_%_added_physical_damage", "support_fury_base_buff_duration",
              "support_fury_hit_damage_stun_multiplier_+%_final")
FURY_10 = (25.0, 5000.0, -50.0)
FURY_ENTRY = "model-gem13-overpowering-fury"


def fury_uptime(stuns: float, seconds: float) -> float:
    """The buff's share of the fight from `stuns` Heavy Stuns a second each refreshing `seconds` of it."""
    return max(0.0, min(1.0, stuns * seconds))


def fury_10(main, stuns: float, own: float, how: str, values: tuple[float, float, float],
            forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a main skill supported by Overpowering Fury (the note above). `stuns`: the build's Heavy Stuns
    a second on the boss; `own`: the share of them the supported skill lands."""
    from builder.search import models
    if main is None or FURY_ENTRY in forbidden:
        return [], []
    gain, ms, less = values
    seconds = ms / 1000
    mine = max(0.0, stuns) * max(0.0, min(1.0, own))
    up = fury_uptime(mine, seconds)
    mods = [models.raw_mod("EnemyHeavyStunBuildup", "MORE", less, main.name, tag=FURY_ENTRY)]
    if up > 0:
        mods.append(models.raw_mod("DamageGainAsPhysical", "BASE", round(gain * up, 4), tag=FURY_ENTRY))
    basis = (f"Overpowering Fury (1.0): {main.name} has {-less:g}% less Stun buildup (an EnemyHeavyStunBuildup MORE; PoB "
             f"maps none of the gem's stats); each Heavy Stun it lands gives {gain:g}% of Damage as Physical for "
             f"{seconds:g} s: {stuns:.3f} Heavy Stuns/s" + (f" ({how})" if how else "")
             + (f" x {own:.0%} landed by {main.name}" if own < 1 - 1e-9 else "")
             + f" = {mine:.3f}/s, so up {up:.0%} of the fight (stuns evenly spaced; steady state): +{gain * up:.3g}% of "
               f"Damage as extra Physical on every skill")
    play = (f"Overpowering Fury: Heavy Stun the boss with {main.name} to keep {gain:g}% of Damage as Physical up "
            f"({seconds:g} s a stun); without Heavy Stuns it only costs {-less:g}% of {main.name}'s Stun buildup")
    return models.main_group_only(mods[:1], main) + mods[1:], [{
        "label": f"{main.name}: Overpowering Fury's buff on Heavy Stun*", "value": f"+{gain * up:.3g}% as Physical",
        "entry": FURY_ENTRY, "basis": basis, "play": play,
        "confidence": "MEDIUM (1.0 data and text; the build's Heavy Stun rate, a round behind)"}]


def fury_for(assumptions, main, group: dict | None, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of fury_10 for the main group (Overpowering Fury in it, 1.0): the Heavy Stun rate read as the
    other models.models readers read it (at_paid + dazed_stats + the other groups' buildup); ([], []) otherwise."""
    from builder.search import models
    if main is None or not (rules10.on() and group and any(
            n.get("name") == FURY and n.get("enabled", True) for n in group.get("gems") or [])):
        return [], []
    build = assumptions.build
    got = {}
    for r in build.call("activeSkills", supportStats=list(FURY_STATS))["skills"]:
        if r.get("name") == main.name and r.get("group") == main.group:
            for k, v in (r.get("supportStats") or {}).items():
                if k in FURY_STATS and number(v) != 0:
                    got[k] = number(v)
    values = tuple(got.get(k) or d for k, d in zip(FURY_STATS, FURY_10))
    st = {**models.at_paid(build, build.call("stats", fields=models.MODEL_FIELDS)), **models.dazed_stats(build)}
    if "_buildup_others" not in st and getattr(build, "buildup_others", None):
        st["_buildup_others"] = dict(build.buildup_others)
    st = models.own_stun_cut(st, main.name)
    stuns, how = models.heavy_stun_rate(st)
    own = 1.0 - models.stun_landed_by_others(st) if stuns > 0 else 1.0
    return fury_10(main, stuns, own, how, values, forbidden)  # type: ignore[arg-type]


# Unstable Ground (1.0 support; the overlay game-27404403 sup_str.lua SupportJaggedGroundThreePlayer, gemFamily
# JaggedGround): "Supports Slams, causing Jagged Ground they create to increase the damage taken by enemies standing on
# it"; jagged_ground_enemy_damage_taken_+% 20, "Enemies in Jagged Ground created by Supported Skills take {0}% increased
# Damage" (gem_stat_descriptions). PoB's SkillStatMap maps it to nothing (checked: vendor SkillStatMap.lua). Its other
# carrier is the passive Spike Pit (checked: Mods / BaseItemTypes / PassiveSkills / GrantedEffectStatSets(PerLevel) rows
# holding the stat, game-27404403), whose line the ledger already counts at the same Jagged Ground share
# (`share:JaggedGround`); the gem's is separate and adds to it. It creates no Jagged Ground itself, and it shares the JaggedGround family with
# Jagged Ground and Tectonic Ground, so it can't sit beside them (Gems.families): the Slam's own Jagged Ground comes from
# the skill (Earthquake, Stampede, Furious Slam) or a "chance for Slam Skills to create Jagged Ground" line, which
# Assumptions.jagged_ground_share reads (the boss's share of the fight on the main skill's Jagged Ground; 0 without a
# source). The boss takes 20% increased Damage (DamageTaken INC on the enemy, every source) x that share.
UNSTABLE = "Unstable Ground"
UNSTABLE_STAT = "jagged_ground_enemy_damage_taken_+%"
UNSTABLE_10 = 20.0
UNSTABLE_ENTRY = "model-gem13-unstable-ground"


def unstable_10(main, share: float, how: str, pct: float, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a main Slam supported by Unstable Ground: the boss's DamageTaken INC pct x its Jagged Ground
    share."""
    from builder.search import models
    if main is None or UNSTABLE_ENTRY in forbidden:
        return [], []
    share = max(0.0, min(1.0, share))
    taken = pct * share
    mods = [models.raw_mod("DamageTaken", "INC", round(taken, 4), tag=UNSTABLE_ENTRY, enemy=True)] if taken > 0 else []
    return mods, [{
        "label": f"{main.name}: Unstable Ground's damage taken on its Jagged Ground*", "value": f"+{taken:.3g}% taken",
        "entry": UNSTABLE_ENTRY, "confidence": "MEDIUM (1.0 data; the Jagged Ground share: jagged_ground_share)",
        "basis": (f"Unstable Ground (1.0): enemies in Jagged Ground {main.name} creates take {pct:g}% increased Damage; "
                  f"the boss is on it {share:.0%} of the fight ({how or 'no Jagged Ground source'}); it makes no Jagged "
                  "Ground itself and can't sit beside Jagged Ground / Tectonic Ground (one gem family)"),
        "play": (f"Unstable Ground: keep the boss on {main.name}'s Jagged Ground; without a Jagged Ground source "
                 "(Earthquake, Stampede, Furious Slam, a hammer's Slam line) it adds nothing")}]


def unstable_for(assumptions, main, group: dict | None, main_types: set[str],
                 forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of unstable_10 for the main group (Unstable Ground in it, 1.0); ([], []) otherwise."""
    if main is None or not (rules10.on() and group and any(
            n.get("name") == UNSTABLE and n.get("enabled", True) for n in group.get("gems") or [])):
        return [], []
    pct = 0.0
    for r in assumptions.build.call("activeSkills", supportStats=[UNSTABLE_STAT])["skills"]:
        if r.get("name") == main.name and r.get("group") == main.group:
            pct = max(pct, number((r.get("supportStats") or {}).get(UNSTABLE_STAT)))
    share, how = assumptions.jagged_ground_share(main.name, set(main_types), group)
    return unstable_10(main, share, how, pct or UNSTABLE_10, forbidden)


# Sharpened Blades and Combustion (1.0 supports; the overlay game-27404403): both feed on KILLS, so their rate is the
# build's own kills (build.kills: models.kill_rate, the boss preset's killable adds, or on a mapping request the build's
# own clear, packs.kill_rate; a lone boss: 0, as before, with the note). PoB maps none of their stats (checked: vendor
# SkillStatMap.lua: sharpened_blades_* and support_fiery_demise_* absent).
# - Sharpened Blades (sup_dex.lua SupportSharpenedBladesPlayer; Bladed Melee Attacks): "Gain Honed Edge for {0} seconds
#   when a Supported Skill Dismembers a target" (sharpened_blades_duration_ms 8000) and "Honed Edge grants {0}% of damage
#   Gained as Physical damage" (sharpened_blades_gain_%_of_damage_as_physical_on_slicing 10), at most
#   sharpened_blades_max_stacks 3 (taken as stacks of 10% each, MEDIUM). Dismember happens on a kill (KeywordPopups
#   Dismember: "Some Hits will Dismember Monsters they kill"; Wind Blades always do). Which killing Hits Dismember isn't
#   stated (UNVERIFIED): the support's premise is that its Bladed Melee Attacks do, so every enemy kill is taken as a
#   Dismembering kill by the supported skill (the build plays to land them; LOW-MEDIUM; RESEARCH asked), stacks
#   min(3, 8 s x kills a second) (each lasting 8 s), DamageGainAsPhysical BASE 10 x stacks on every skill.
#   (GEMR31, RESEARCH125 B6(d); an OVERCOUNT before for every other skill) Only killing blows of skills carrying
#   'Killing Blows Dismember targets' Dismember (r10_gemr1.DISMEMBER_SLICERS: Wind Blade's attack, Rending Dash,
#   Eviscerate, Siege of Sands / Time, Tear Through Reality), so the stacks count only when the supported main is one;
#   any other main: 0 in the headline, the every-kill reading a row.
# - Combustion (sup_str.lua SupportCombustionPlayer; Attacks): "Adds {0} to {1} Fire damage to Attacks for {2} seconds on
#   Killing Enemies Ignited by Supported Skills" (support_fiery_demise_buff_grant_minimum / maximum_added_fire_damage by
#   gem level, support_fiery_demise_base_buff_duration 8000). An enemy killed is taken as Ignited by the supported skill
#   at its chance to Ignite on Hit (PoB's IgniteChanceOnHit, capped at 1: one hit before death, the lower reading;
#   MEDIUM-LOW), the buff refreshed by each such kill: up min(1, 8 s x those kills a second); FireMin / FireMax BASE on
#   Attacks x that uptime.
SHARPENED = "Sharpened Blades"
SHARPENED_STATS = ("sharpened_blades_gain_%_of_damage_as_physical_on_slicing", "sharpened_blades_duration_ms",
                   "sharpened_blades_max_stacks")
SHARPENED_10 = (10.0, 8000.0, 3.0)
SHARPENED_ENTRY = "model-gem13-sharpened-blades"
COMBUSTION = "Combustion"
COMBUSTION_STATS = ("support_fiery_demise_buff_grant_minimum_added_fire_damage",
                    "support_fiery_demise_buff_grant_maximum_added_fire_damage", "support_fiery_demise_base_buff_duration")
COMBUSTION_SECONDS_10 = 8.0
COMBUSTION_ENTRY = "model-gem13-combustion"


def _support_values(build, main, name: str, stats: tuple[str, ...]) -> dict[str, float]:
    """{stat: value} of `name`'s support stats on the main skill (its group's activeSkills row)."""
    got: dict[str, float] = {}
    for r in build.call("activeSkills", supportStats=list(stats))["skills"]:
        if r.get("name") == main.name and r.get("group") == main.group:
            for k, v in (r.get("supportStats") or {}).items():
                if k in stats and number(v) != 0:
                    got[k] = number(v)
    return got


def _in_group(group: dict | None, name: str) -> bool:
    return bool(rules10.on() and group and any(n.get("name") == name and n.get("enabled", True)
                                                for n in group.get("gems") or []))


def honed_edge_stacks(kills: float, seconds: float, cap: float) -> float:
    """Average Honed Edge stacks from `kills` Dismembering kills a second, each stack `seconds` long, at most `cap`."""
    return max(0.0, min(cap, kills * seconds))


def sharpened_10(main, kills: float, how: str, values: tuple[float, float, float],
                 forbidden=frozenset(), slices: bool = True) -> tuple[list[dict], list[dict]]:
    """`slices`: the main skill Dismembers on its killing blows (r10_gemr1.DISMEMBER_SLICERS); False: 0, a row."""
    from builder.search import models
    if main is None or SHARPENED_ENTRY in forbidden:
        return [], []
    pct, ms, cap = values
    every = honed_edge_stacks(kills, ms / 1000, cap)
    stacks = every if slices else 0.0
    # (Bladed: "Swords, Axes, and Daggers have blades", KeywordPopups Bladed; PoB's UsingSword / UsingAxe / UsingDagger
    # conditions from the wielded weapons, so another weapon reads 0. GEMR37, AUDIT97 A67-331 (a), an OVERCOUNT: ONE mod
    # under any of the three (raw_mod any_condition, MECHR2; PoB's varList), so an Axe + Dagger pair counts once, not twice)
    mods = [models.raw_mod("DamageGainAsPhysical", "BASE", round(pct * stacks, 4), tag=SHARPENED_ENTRY,
                           any_condition=["UsingSword", "UsingAxe", "UsingDagger"])] if stacks else []
    return mods, [{
        "label": f"{main.name}: Sharpened Blades' Honed Edge on Dismember*", "value": f"+{pct * stacks:.3g}% as Physical",
        "entry": SHARPENED_ENTRY, "confidence": "LOW-MEDIUM (the kill rate LOW; which skills Dismember MEDIUM-HIGH)",
        "basis": (f"Sharpened Blades (1.0): Honed Edge ({pct:g}% of damage as Physical, {ms / 1000:g} s, at most {cap:g} "
                  f"stacks) when {main.name} Dismembers a target, which happens on a kill (KeywordPopups Dismember): "
                  f"{kills:.3f} kills/s ({how or 'no kills'}), "
                  + (f"each a Dismembering kill by {main.name} ('Killing Blows Dismember targets')"
                     if slices else f"but {main.name} doesn't Dismember: only killing blows of skills with 'Killing "
                     "Blows Dismember targets' (Wind Blade's attack, Rending Dash, Eviscerate, Siege of Sands / Time, "
                     "Tear Through Reality) and Wind Blade kills do (RESEARCH125 B6(d), MEDIUM-HIGH); row, if every "
                     f"kill Dismembered (the old reading, an OVERCOUNT): {every:.2f} stacks, +{pct * every:.3g}%")
                  + f"; so {stacks:.2f} stacks on average: +{pct * stacks:.3g}%"),
        "play": (f"Sharpened Blades: kill with {main.name} (a Sword, Axe or Dagger) to keep Honed Edge up; against a "
                 "lone boss (no kills) it adds nothing")}]


def sharpened_for(assumptions, main, group: dict | None, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    if main is None or not _in_group(group, SHARPENED):
        return [], []
    build = assumptions.build
    got = _support_values(build, main, SHARPENED, SHARPENED_STATS)
    if not got:  # (GEMR2, AUDIT97 NIT A67-331 (b): the support's stats aren't on the main skill: 0, as combustion_for)
        return [], []
    values = tuple(got.get(k) or d for k, d in zip(SHARPENED_STATS, SHARPENED_10))
    kills = getattr(build, "kills", None) or (0.0, 0.0, "")
    from builder.search import r10_gemr1
    main_id = next((sk.get("id") or sk.get("skillId") for sk in (group or {}).get("skills") or []
                    if sk.get("name") == main.name), "")
    return sharpened_10(main, number(kills[0]), str(kills[2]), values, forbidden,  # type: ignore[arg-type]
                        slices=main_id in r10_gemr1.DISMEMBER_SLICERS)


def combustion_10(main, kills: float, how: str, ignite: float, low: float, high: float, seconds: float,
                  forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    from builder.search import models
    if main is None or COMBUSTION_ENTRY in forbidden:
        return [], []
    chance = max(0.0, min(1.0, ignite))
    up = max(0.0, min(1.0, seconds * kills * chance))
    mods = ([models.raw_mod(n, "BASE", round(v * up, 4), tag=COMBUSTION_ENTRY, mod_flags=["Attack"])
             for n, v in (("FireMin", low), ("FireMax", high))] if up > 0 and high > 0 else [])
    return mods, [{
        "label": f"{main.name}: Combustion's Fire on killing its Ignited enemies*",
        "value": f"{low * up:.3g}-{high * up:.3g} Fire to Attacks", "entry": COMBUSTION_ENTRY,
        "confidence": "LOW-MEDIUM (the kill rate LOW; Ignited at the chance of one Hit)",
        "basis": (f"Combustion (1.0): Adds {low:g} to {high:g} Fire damage to Attacks for {seconds:g} s on killing an "
                  f"enemy {main.name} Ignited: {kills:.3f} kills/s ({how or 'no kills'}) x {chance:.0%} Ignited (its "
                  f"chance to Ignite on Hit, one Hit before death; PoB reads it against the boss's ailment threshold, an add's is lower: "
                  f"the lower reading) = up {up:.0%} of the fight"),
        "play": (f"Combustion: Ignite and kill enemies with {main.name}; against a lone boss (no kills) it adds nothing")}]


def combustion_for(assumptions, main, group: dict | None, stats: dict,
                   forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    if main is None or not _in_group(group, COMBUSTION):
        return [], []
    build = assumptions.build
    got = _support_values(build, main, COMBUSTION, COMBUSTION_STATS)
    low, high = got.get(COMBUSTION_STATS[0], 0.0), got.get(COMBUSTION_STATS[1], 0.0)
    seconds = got.get(COMBUSTION_STATS[2], COMBUSTION_SECONDS_10 * 1000) / 1000
    kills = getattr(build, "kills", None) or (0.0, 0.0, "")
    # (an Attack's chance is kept per hand by PoB, as its HitAverage: models.glory_events' MECHC43 note; either hand)
    fields = [f"{p}IgniteChanceOnHit" for p in ("", "MainHand.", "OffHand.")]
    got_chance = build.call("stats", fields=fields)
    ignite = max(number(got_chance.get(f)) for f in fields)
    return combustion_10(main, number(kills[0]), str(kills[2]), ignite / 100, low, high, seconds, forbidden)
