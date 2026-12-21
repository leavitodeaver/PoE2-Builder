"""(R10 GEMB1, the GEM2 lane) Effects of the 1.0 support gems in supports_gem2.json that PoB can't score from their stats
(every number '1.0 preview, subject to change', from poe2db's 1.0 pages read 8 Dec 2026; the 11 Dec export replaces
them: one constant each).

- Open Wound / Open Wound II (1.0.0 lines 1132-1133): "Targets take 15% increased Physical Damage while they are Bleeding
  from Supported Skills". A debuff on the boss: PhysicalDamageTaken INC on the ENEMY under its Bleeding condition
  (models.raw_mod enemy=True, enemy_condition="Bleeding": PoB's enemy Bleeding condition, the one the build's other
  while-Bleeding lines and conditions.py's Bleed uptime use). Once, however many groups carry it (one debuff; same
  family). Only if a group carrying it is enabled (a disabled or unsocketed one: nothing). Gap (LOW): counted while the
  boss Bleeds from ANY source, not only the supported skill's (an OVERCOUNT where another skill makes the Bleed).
- Amplification's Shock magnitude and Open Wound II's Bleed duration are PoB's own stats (the rows' constantStats);
  From the Icy Brink's three lines are the ledger's (ledger/entries/supports-gemb1.yaml, Crazed Minions' share).
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

from builder.preview import ASTERISK

OPEN_WOUNDS = ("Open Wound", "Open Wound II")
OPEN_WOUND_TAKEN = 15.0  # (poe2db Open_Wound / Open_Wound_II, 8 Dec 2026, provisional)
OPEN_WOUND_TAG = "GEMB1OpenWound"


def open_wound_taken() -> float:
    """OPEN_WOUND_TAKEN, or the 1.0 export's value once it holds Open Wound (support10_data: the 11 Dec fill)."""
    from builder.search.support10_data import newest_game_dir

    try:
        folder = str(newest_game_dir())
    except OSError:
        return OPEN_WOUND_TAKEN
    return _open_wound_taken(folder)


@functools.cache
def _open_wound_taken(folder: str) -> float:
    """(GEMR37, SEARCHB37's POE2T35002: ~0.26 s a call uncached, ~41 s of a 90 s task) open_wound_taken read once per
    export folder (the newest folder itself comes from newest_game_dir's stamped cache)."""
    from builder.search.support10_data import game_value, is_1_0_export

    try:
        if is_1_0_export(Path(folder)):
            return game_value("Open Wound", r"physical_damage_taken", OPEN_WOUND_TAKEN, Path(folder))[0]
    except (OSError, ValueError, KeyError):
        pass
    return OPEN_WOUND_TAKEN


def support_model(build: Any) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the supports above in the build's enabled groups."""
    from builder.search import models

    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    carriers = sorted({gem.get("name") for g in groups for gem in g.get("gems") or []
                       if gem.get("enabled", True) and gem.get("name") in OPEN_WOUNDS})
    if not carriers:
        return [], []
    taken = open_wound_taken()
    mod = models.raw_mod("PhysicalDamageTaken", "INC", taken, tag=OPEN_WOUND_TAG, enemy=True,
                         enemy_condition="Bleeding")
    return [mod], [{
        "label": f"Open Wound: the boss takes {taken:g}% increased Physical Damage while Bleeding{ASTERISK}",
        "value": taken, "confidence": "MEDIUM (numbers); LOW (any Bleed counts)",
        "basis": (f"{' and '.join(carriers)} in the build: 'Targets take {taken:g}% increased Physical Damage "
                  f"while they are Bleeding from Supported Skills' (poe2db, 1.0): on the boss while it Bleeds (PoB's "
                  f"enemy Bleeding condition, at the build's Bleed uptime), once. Counted while it Bleeds from any "
                  f"source (an overcount where another skill makes the Bleed){ASTERISK}"),
        "play": f"Keep the boss Bleeding with the supported attack: every Physical hit on it takes {taken:g}% "
                f"more while it Bleeds{ASTERISK}"}]
