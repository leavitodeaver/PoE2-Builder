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
