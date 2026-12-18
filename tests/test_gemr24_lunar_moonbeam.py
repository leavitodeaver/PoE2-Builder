"""GEMR24 row 4 (GEMR23's merge note): gem-10's Lunar Blessing Moonbeam reader matches its beam by the granted effect id,
as fixup-2's FIXUP6 models.is_lunar_moonbeam does, so a Blessing of Lunaris / Lunar Bombardment / Bloodforged
"Moonbeam" isn't read with Lunar Blessing's rule. Pure."""
from __future__ import annotations

from builder.search import assumptions


def test_only_lunar_blessings_own_beam_matches():
    assert assumptions.lunar_moonbeam({"name": "Moonbeam", "id": "WolfLunarBlessingBeamAttackPlayer"})
    for other in ("BlessingOfLunarisBeamSpellPlayer", "TriggeredLunarBombardmentPlayer",
                  "TriggeredMoonbeamFromPowerChargePlayer"):
        assert not assumptions.lunar_moonbeam({"name": "Moonbeam", "id": other})
    assert assumptions.lunar_moonbeam({"name": "Moonbeam"})  # (an old engine without ids: by name)
    assert not assumptions.lunar_moonbeam({"name": "Lunar Assault"})
