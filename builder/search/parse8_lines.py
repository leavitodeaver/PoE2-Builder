"""PARSE8: 1.0 item lines with a model of their own (the manager 16 Dec 11:31, from ITEMS21's offered list)."""
from __future__ import annotations

import re

from builder.search.objective import number

# --- Oro's Sacrifice (1.0 unique two-hand sword): Sacrificial Flame --------------------------------------------------
# KeywordPopups SacrificialFlame (1.0, research108 new_keywords_1_0.txt): "Maximum 3 Sacrificial Flame. Sacrificial Flame
# expires if you do not gain any for 12 seconds." (game 27404403 BuffDefinitions sacrificial_flame: BuffLimit 3, no
# duration stat). Gains: Infernal Step's gain_1_sacrificial_flame_on_skill_use (the skill the sword grants; 1.0 PoB
# overlay Skills/other.lua InfernalStepPlayer), one a use (checked: Stats ids holding sacrificial_flame and their users in
# Mods / skills: that stat is the only gain; the two Oro's lines below and Infernal Step's own per-stack stats read it).
# PoB 1.0 reads none of it (no ModParser / ModCache rule names a Sacrificial Flame; PREVIEW3's flames.py counted 0).
# The build's own Flames: Infernal Step's uses a second u (the main skill: its Speed at its share of the fight; beside
# it: its group's rate, conditions.skill_use_rate, the search's chosen press rate where nothing sets it; none: 0, no flat
# rate). Uses g = 1 / u apart: g < 12 s holds them, 1, 2, then 3 Flames from the third use on; g >= 12 s, each Flame
# lives 12 s of each gap: 12 / g on average, never 3. Over the build's fight of T s (its pool / DPS; the Flames start at 0:
# 12 s outlasts no arrival gap, bosses.ARRIVAL), average 3 - 3g / T and at the maximum 1 - 2g / T of it. MEDIUM (uses
# taken as evenly spaced).
# Readers: "Gain 12% of Damage as Extra Fire Damage per Sacrificial Flame" (non_skill_base_all_damage_%_to_gain_as_fire_
# per_sacrificial_flame): DamageGainAsFire BASE 12 x the average (linear in the Flames, so the average is exact), every
# skill; "Gain 1 Frenzy Charge every 1 second while at maximum Sacrificial Flame": the charge model's rate x the share at
# the maximum (an OVERCOUNT before: the charge model's timed-line rule read 1 a second whatever the Flames).
SAC_FLAME_MAX, SAC_FLAME_EXPIRE = 3, 12.0
FLAME_SOURCE = "Infernal Step"
FLAME_KEY = "_sacrificial_flame"
FLAME_FIRE = re.compile(r"^Gain (\d+(?:\.\d+)?)% of Damage as Extra Fire Damage per Sacrificial Flame$", re.I)
FLAME_FRENZY = re.compile(r"^Gain (\d+) Frenzy Charges? every (\d+(?:\.\d+)?) seconds? while at maximum Sacrificial Flame$",
                          re.I)
FLAME_TAG = "SacrificialFlame10"


def has_flame_lines(lines) -> bool:
    return any(p.match((t or "").strip()) for t in lines for p in (FLAME_FIRE, FLAME_FRENZY))


def flames_held(uses: float, fight: float = 0.0) -> tuple[float, float, str]:
    """(average Sacrificial Flames, share of the fight at the maximum, how) from Infernal Step's uses a second and the
    fight's seconds (0: not read, the ramp not taken off) (the note above)."""
    if uses <= 0:
        return 0.0, 0.0, f"{FLAME_SOURCE} isn't used (no cooldown or press rate sets it): 0 Flames"
    gap = 1.0 / uses
    if gap >= SAC_FLAME_EXPIRE:
        avg = SAC_FLAME_EXPIRE / gap
        return avg, 0.0, (f"{FLAME_SOURCE} every {gap:.1f} s, no sooner than its Flame's {SAC_FLAME_EXPIRE:g} s expiry: "
                          f"one Flame {avg:.0%} of the time, never the maximum {SAC_FLAME_MAX}")
    if fight <= 0:
        return float(SAC_FLAME_MAX), 1.0, (f"{FLAME_SOURCE} every {gap:.2f} s, inside the {SAC_FLAME_EXPIRE:g} s expiry: "
                                           f"{SAC_FLAME_MAX} Flames (the fight's length not read: the first uses' ramp not "
                                           "taken off)")
    ramp = (SAC_FLAME_MAX - 1) * gap
    if fight <= ramp:
        avg = (fight / gap + 1) / 2 if fight > 0 else 1.0
        return min(avg, float(SAC_FLAME_MAX)), 0.0, f"a {fight:.1f} s fight ends before the third Flame: {avg:.2f}"
    avg = SAC_FLAME_MAX - SAC_FLAME_MAX * gap / fight
    at_max = 1.0 - ramp / fight
    return avg, at_max, (f"{FLAME_SOURCE} every {gap:.2f} s, inside the {SAC_FLAME_EXPIRE:g} s expiry: 1, 2, then "
                         f"{SAC_FLAME_MAX} Flames over a {fight:.0f} s fight: {avg:.2f} on average, at the maximum "
                         f"{at_max:.0%} of it")


def flame_state(raw) -> tuple[float, float, str]:
    """(average, share at the maximum, how) published on stats[FLAME_KEY] / build.sacrificial_flame; zeros without it."""
    if not isinstance(raw, (tuple, list)) or len(raw) < 3:
        return 0.0, 0.0, ""
    return max(0.0, number(raw[0])), min(1.0, max(0.0, number(raw[1]))), str(raw[2])


def flame_frenzy_rate(text: str, stats: dict) -> tuple[float, str] | None:
    """(Frenzy Charges a second, how) for Oro's "every N seconds while at maximum Sacrificial Flame", or None for
    another line."""
    m = FLAME_FRENZY.match((text or "").strip())
    if not m:
        return None
    _avg, at_max, how = flame_state(stats.get(FLAME_KEY))
    each = float(m.group(1)) / float(m.group(2))
    rate = each * at_max
    return rate, (f"one every {float(m.group(2)):g} s while at the maximum {SAC_FLAME_MAX} Sacrificial Flames, "
                  f"{at_max:.0%} of the fight ({how or 'no Infernal Step use read: 0'}): {rate:.2f} a second")


def flame_mods(lines, raw) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for "Gain N% of Damage as Extra Fire Damage per Sacrificial Flame" at the build's Flames."""
    from builder.search import models

    pct = sum(float(m.group(1)) for t in lines if (m := FLAME_FIRE.match((t or "").strip())))
    if pct <= 0:
        return [], []
    avg, at_max, how = flame_state(raw)
    value = pct * avg
    note = {"label": "Oro's Sacrifice: Sacrificial Flames*", "value": f"{avg:.2f} Flames, +{value:.1f}% Damage as Fire",
            "basis": (f"{pct:g}% of Damage as Extra Fire per Flame x {avg:.2f} ({how or 'not read yet: 0'}; KeywordPopups: "
                      f"at most {SAC_FLAME_MAX}, expiring {SAC_FLAME_EXPIRE:g} s after the last gain; PoB reads none of it)"),
            "confidence": "MEDIUM",
            "play": (f"Use {FLAME_SOURCE} at least every {SAC_FLAME_EXPIRE:g} s to hold {SAC_FLAME_MAX} Flames: without "
                     f"it +0%; with it +{pct * SAC_FLAME_MAX:g}% Damage as Fire (each use costs 400 Fire Damage per Flame)")}
    if value <= 0:
        return [], [note]
    return [models.raw_mod("DamageGainAsFire", "BASE", value, tag=FLAME_TAG)], [note]
