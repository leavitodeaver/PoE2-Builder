"""MECH-D's 1.0 mechanics (R10, MECHD22): new 1.0 rules modelled in our code, never waiting for PoB 1.0.

Each function asks builder.rules10.on() (1.0, the default) and gives 0.5's reading under POE2_RULES=0.5.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from builder import rules10

# 1.0.0 line 550 (UNDERCOUNT of every Bleed build's damage under 1.0): "The base Magnitude of Bleeding is now Physical
# damage per second equal to 30% of the Pre-mitigation Physical damage of the Hit that inflicted it (previously 15%)".
# PoB computes a Bleed as hit x data.misc.BleedPercentBase (Data.lua 270: gameConstants BleedingHitDamagePercentPerMinute
# 900 / 60 / 100 = 15%) x calcLib.mod(..., "AilmentMagnitude") (CalcOffence 5353-5357). The base is a plain factor, so
# 1.0's base is the same as a MORE of (30% / PoB's base - 1) on AilmentMagnitude for Bleed (keyword Bleed), the player's
# and the minions' (their own modDB). PoB's own base is READ from the vendored Data/Misc.lua each time, so when PoB's
# 1.0 data carries 1800 (30%) the factor is 1 and nothing is added (no double count).
# The boss's Bleed on you is boss_hits.bleed_share (same line). Bleed's length on the boss (line 551, 8 s on Monsters) is
# MECH-A's (conditions.AILMENT_DURATION_10, MECH146), not here.
BLEED_PERCENT_PER_MINUTE_10 = 1800  # (1.0.0 line 550: 30% a second)
BLEED_MAGNITUDE_TAG = "r10-bleed-magnitude"
_PER_MINUTE = re.compile(r'\["BleedingHitDamagePercentPerMinute"\]\s*=\s*([\d.]+)')


def pob_bleed_per_minute() -> float | None:
    """PoB's BleedingHitDamagePercentPerMinute (Data/Misc.lua as PoB reads it: the 1.0 overlay's when active, GAP4;
    vendor PoB's otherwise), None if it can't be read."""
    from builder.pob import data10

    return _bleed_per_minute(str(data10.pob_data_file("Misc.lua")))


@lru_cache(maxsize=4)
def _bleed_per_minute(path: str) -> float | None:
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = _PER_MINUTE.search(text)
    return float(m.group(1)) if m else None


def bleed_magnitude_mods() -> tuple[list[dict], list[dict]]:
    """(mods, notes): 1.0's base Bleed magnitude as AilmentMagnitude MORE for Bleed on the player and the minions,
    against PoB's own base; ([], []) under 0.5's rules or once PoB's base is 1.0's."""
    from builder.search import models

    if not rules10.on():
        return [], []
    pob = pob_bleed_per_minute()
    if not pob or pob <= 0:
        return [], [{"label": "1.0 base Bleed magnitude (30%)*", "value": "not applied",
                     "basis": "PoB's BleedingHitDamagePercentPerMinute could not be read from Data/Misc.lua, so the "
                              "factor against it is unknown: left as PoB has it (an UNDERCOUNT of Bleed under 1.0 if PoB "
                              "is still at 15%)", "confidence": "LOW"}]
    factor = BLEED_PERCENT_PER_MINUTE_10 / pob
    if abs(factor - 1) < 1e-9:
        return [], []
    more = 100 * (factor - 1)
    mods = [models.raw_mod("AilmentMagnitude", "MORE", more, tag=BLEED_MAGNITUDE_TAG, keywords=["Bleed"]),
            models.raw_mod("AilmentMagnitude", "MORE", more, tag=BLEED_MAGNITUDE_TAG, keywords=["Bleed"], minion=True)]
    return mods, [{"label": "1.0 base Bleed magnitude*", "value": f"x{factor:g} on your and your minions' Bleeds",
                   "basis": (f"1.0.0 line 550: a Bleed deals 30% of its hit's Physical damage a second (was 15%); PoB "
                             f"still has {pob / 60:g}% (Data/Misc.lua BleedingHitDamagePercentPerMinute {pob:g}), so "
                             f"{more:g}% more Magnitude of Bleeding is added (the base is a plain factor in PoB's "
                             "CalcOffence 5354); 0.5's rules: none"),
                   "confidence": "HIGH (the note's number) / MEDIUM (that minions' Bleeds follow the same base)"}]
