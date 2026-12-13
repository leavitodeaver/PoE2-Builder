"""RECHECK2 P4 (11 Dec 2026): the tamed swap beasts' 1.0 values, from the installed 1.0 (27312575)."""
from __future__ import annotations

import re
from pathlib import Path

BRIDGE = Path(__file__).resolve().parent.parent / "engine" / "bridge.lua"


def test_the_bridge_swap_values_are_the_installed_1_0_mods():
    """Mods TamedMonsterDamageAsChaos [non_skill_base_all_damage_%_to_gain_as_chaos 50] (Ashar / Akthi / Karash) and
    TamedMonsterMorePhysicalDamage [active_skill_physical_damage_+%_final 30] (Chetza / Scourge of the Skies): both the
    install default and setBeastDamage10's fallback hold 50 / 30 (the 25 / 20 best judgment is gone)."""
    text = BRIDGE.read_text(encoding="utf8")
    found = re.findall(r"BEAST_SWAP_10_VALUE = (?:bridge\.BEAST_SWAP_10_VALUE or )?\{ chaos = (\d+), physical = (\d+) \}", text)
    assert found == [("50", "30"), ("50", "30")]
