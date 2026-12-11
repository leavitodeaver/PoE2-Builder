"""Soul Extraction (1.0 preview; R10 NEWD3, coverage row 972; the manager 10 Dec 03:31). 1.0.0 line 119 "New Occult Skill:
Soul Extraction"; line 972 "Tear the souls of enemies in front of you, dealing Chaos Damage. Removes Decay on the enemy
to do massively increased Damage." poe2db (read 10 Dec 03:40, level 9 only): a channelled Spell, 18.1 Chaos damage a
second, "+334.5 Chaos damage per second if target has Decay", "Removes 334.5 Decay from targets per second". New in 1.0:
not in the 0.5 game files nor PoB (checked: ActiveSkills / GrantedEffects / GrantedEffectStatSets / Stats for
soul_?extraction; PoB src/Data). No other lane models it (checked: git grep of every local branch's builder/ and tests/;
r10/shared_functions.tsv).

The gem (builder/preview/gems.json, installed by lua.py) is a Chaos damage-over-time channel at 18.1 a second, PoB
scaling it with the build's modifiers. The Decay part is here, through MECH147's one Decay reader (models.decay_on_target):
the boss holds Decay a share of the channel from the build's OWN Decay sources (no flat rate) against the Decay this
skill removes; while it does, the skill deals +334.5 a second, a MORE on the skill of 334.5 x share / 18.1 (the two
parts are the same skill's Chaos damage over time, scaled by the same modifiers: MEDIUM). Every level follows
Contagion's Chaos-DoT level curve (PoB ContagionPlayer; LOW: poe2db shows level 9 only), the bonus and the removal
with it (best judgment; the removal at its level-9 334.5 is a row).

The build's Decay sources (decay_sources): each other enabled group's Contagion / Profane Ritual at its gem level
(models.decay_per_second_10), at the share of the fight its debuff is on the boss (its uses a second,
conditions.skill_use_rate: its cooldown, else once a duration, else the search's press choice, x its duration, capped
at 1); and the per-hit sources the 1.0 nodes set this pass (build.decay_sources: Herald of Chayula). Profane Decay
(Decaying Hex) is not counted here (its rate lives in MECH's support_dots: an UNDERCOUNT, said in the row).
"""

from __future__ import annotations

import re
from typing import Any

from builder.preview import ASTERISK

SOUL_EXTRACTION = "Soul Extraction"
SHOWN_LEVEL = 9
BASE_PER_S, DECAY_BONUS_PER_S, DECAY_REMOVED_PER_S = 18.1, 334.5, 334.5
# PoB ContagionPlayer's base_chaos_damage_to_deal_per_minute, levels 1-40 (vendor/PathOfBuilding-PoE2 act_int.lua)
CONTAGION_CURVE = (117, 169, 245, 332, 431, 544, 674, 822, 991, 1184, 1405, 1658, 1949, 2282, 2664, 3103, 3608, 4190,
                   4861, 5635, 6529, 7564, 8763, 10154, 11769, 13647, 15835, 18386, 21366, 24850, 28932, 33719, 39344,
                   45961, 53760, 62964, 73844, 86728, 102007, 120158)


# (RECHECK2, 11 Dec: the INSTALLED 1.0, snapshot-27312575) GrantedEffectStatSetsPerLevel of SoulExtractionPlayer: the
# float base_chaos_damage_to_deal_per_minute_if_target_has_decay is 10x base_chaos_damage_to_deal_per_minute at EVERY level
# (the bonus = 10x the base: poe2db's preview card 334.5 / 18.1 = 18.5x was an OVERCOUNT of the Decay bonus x1.85), and
# base_decay_to_consume_per_minute is DECAY_REMOVED_RATIO[level - 1] x the base (10 at level 1, +0.4 a level to 17.6 at 20,
# +0.2 a level to 19.6 at 30, then flat): 13.2x at level 9 = 239 a second against the card's 18.1 (the card's 334.5: more
# Decay removed than the files say, an UNDERCOUNT of the boss's Decay share). The ratios are exact (the floats share one
# effectiveness); the absolute base stays the card's 18.1 at level 9 on Contagion's curve, as the gem row installs it in
# PoB (lua.py): the stat set's own effectiveness (BaseEffectiveness 2.4, DIE 0.0126; Contagion 1.8 / 0.0106) grows it x6.48
# from 9 to 20, not x5.69 (an UNDERCOUNT at level 20 of ~14%, NOT changed here: the gem row's curve, gems.json / lua.py).
DECAY_BONUS_RATIO = 10.0
DECAY_REMOVED_RATIO = tuple(round(10 + 0.4 * (lv - 1), 1) if lv <= 20 else round(min(19.6, 17.6 + 0.2 * (lv - 20)), 1)
                            for lv in range(1, 41))


def removed_ratio(level: float) -> float:
    """The Decay removed a second over the base Chaos damage a second at `level` (the 1.0 files)."""
    return DECAY_REMOVED_RATIO[min(max(int(round(level or 20)), 1), len(DECAY_REMOVED_RATIO)) - 1]


def level_ratio(level: float) -> float:
    """Contagion's curve at `level` over its level 9 (the card's level)."""
    at = min(max(int(round(level or 20)), 1), len(CONTAGION_CURVE))
    return CONTAGION_CURVE[at - 1] / CONTAGION_CURVE[SHOWN_LEVEL - 1]


def _gem_level(group: dict | None, name: str, default: float = 20.0) -> float:
    for gem in (group or {}).get("gems") or []:
        if gem.get("name") == name:
            return float(gem.get("level") or default)
    return default


def decay_sources(build: Any) -> tuple[list[tuple[str, float, float]], list[str]]:
    """([(name, Decay a second, share of the fight on the boss)], how) of the build's Decay sources (the note above)."""
    from builder.search import conditions, models

    out = list(getattr(build, "decay_sources", None) or [])
    how = [f"{n} {r:,.1f}/s (the 1.0 node, its hits)" for n, r, _ in out]
    main = (build.main_group() or {}).get("index")
    choices = models.press_choices(build)
    for group in build.groups():
        if not group.get("enabled", True) or group.get("index") == main:
            continue
        skills = [s.get("name") for s in group.get("skills") or []]
        for at, name in enumerate(skills, start=1):
            if name not in models.DECAY_PER_SECOND_10 or name == models.PROFANE_DECAY:
                continue
            level = _gem_level(group, name)
            per = models.decay_per_second_10(name, level)
            rate = (build.call("useRates", indices=[group["index"]], actives=[at])["rates"] or [{}])[0]
            uses, why, _low = conditions.skill_use_rate(rate, choices)
            seconds = models.number(rate.get("duration"))
            up = min(1.0, uses * seconds) if seconds > 0 else 0.0
            if per > 0 and up > 0:
                out.append((name, per, up))
            how.append(f"{name} level {level:g}: {per:,.1f} Decay/s x {up:.0%} on the boss ({uses:.3f} uses/s: {why}; "
                       f"{seconds:g} s each)")
    inc, inc_how = decay_inflicted(build)  # (TREAD4: the 1.0 tree's "N% increased Decay inflicted")
    if inc and out:
        out = [(n, r * max(0.0, 1 + inc / 100), s) for n, r, s in out]
        how.append(inc_how)
    return out, how


# (R10 TREAD4, 1.0 PREVIEW tree GGG 73854d1; CLAIMS part D) The 1.0 tree's Decay smalls "N% increased Decay inflicted" (nine
# "Decay" nodes at 17%; 1.0.0 line 824 "12 new Decay Passive Skills"): more Decay a second from each of the build's sources
# above, so the boss holds Decay a larger share against the Decay a channel removes (models.decay_on_target). Read from
# the build's own passive and item lines (bridge.sourceLines); "per 100 maximum Life" forms are not this line.
DECAY_INFLICTED = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Decay inflicted$", re.I)


def decay_inflicted(build: Any) -> tuple[float, str]:
    """(summed % increased Decay inflicted, how) from the build's lines (the note above); 0 when they can't be read."""
    try:
        texts = [str(e["text"]) for e in build.call("sourceLines")["lines"]]
    except Exception as error:  # (said in the row, not silent)
        return 0.0, f"increased Decay inflicted not read ({type(error).__name__})"
    total = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                for t in texts if (m := DECAY_INFLICTED.match(t.strip())))
    return total, f"x{max(0.0, 1 + total / 100):.2f} on each: {total:+g}% increased Decay inflicted (the build's lines)"


def soul_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, 0) for Soul Extraction as the main skill: its Decay bonus as a MORE at the boss's Decay share."""
    from builder import rules10
    from builder.search import models

    if main is None or getattr(main, "name", None) != SOUL_EXTRACTION or not rules10.on():
        return [], [], 0.0
    level = _gem_level(build.main_group(), SOUL_EXTRACTION)
    ratio = level_ratio(level)
    base = BASE_PER_S * ratio
    bonus, removed = DECAY_BONUS_RATIO * base, removed_ratio(level) * base
    try:
        sources, how = decay_sources(build)
    except Exception as error:  # (said in the row, not silent)
        sources, how = [], [f"the build's Decay sources not read ({type(error).__name__})"]
    share, share_how = models.decay_on_target(sources, removed)
    more = bonus * share / base if base > 0 else 0.0
    mods = [models.raw_mod("Damage", "MORE", round(100 * more, 3), main.name, tag="SoulExtraction")] if more > 0 else []
    fixed, _ = models.decay_on_target(sources, DECAY_REMOVED_PER_S * ratio)  # (the card's removal, a row)
    notes = [{
        "label": f"Soul Extraction: Decay removed for more damage{ASTERISK}", "value": f"x{1 + more:.2f}",
        "confidence": "LOW",
        "basis": (f"level {level:g} (Contagion's curve x{ratio:.2f} over the card's level 9): {base:,.1f} Chaos a second, "
                  f"the 1.0 files' {DECAY_BONUS_RATIO:g}x and {removed_ratio(level):g}x of it: "
                  f"+{bonus:,.1f} while the boss has Decay, {removed:,.1f} Decay removed a second. Sources: "
                  + ("; ".join(how) if how else "none")
                  + f". {share_how}. So x{1 + more:.2f} on its damage over time (both parts the same skill's Chaos DoT). "
                  f"Rows: Decay held all channel x{1 + bonus / base:.2f}; no Decay source x1.00; the removal at its "
                  f"card's {DECAY_REMOVED_PER_S:g} a second at level 9 x{1 + bonus * fixed / base:.2f}; the card's bonus "
                  f"({DECAY_BONUS_PER_S:g} at level 9, 18.5x the base; the 1.0 files say 10x) "
                  f"x{1 + DECAY_BONUS_PER_S / BASE_PER_S * share:.2f}. Not counted: Profane Decay "
                  f"(Decaying Hex) and the Decay support (no numbers / MECH's rate: an UNDERCOUNT)"
                  f"{ASTERISK}"),
        "play": (f"Keep Decay on the boss (Contagion, Profane Ritual, Herald of Chayula's hits) while you channel Soul "
                 f"Extraction: without Decay x1.00; with your sources x{1 + more:.2f}{ASTERISK}")}]
    return mods, notes, 0.0
