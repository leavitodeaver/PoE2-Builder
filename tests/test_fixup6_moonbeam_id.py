"""FIXUP6 (16 Dec 2026; GEMR11's find): four 1.0 skills are named "Moonbeam" (Lunar Blessing's
WolfLunarBlessingBeamAttackPlayer, Lunar Bombardment's TriggeredLunarBombardmentPlayer, Blessing of Lunaris'
BlessingOfLunarisBeamSpellPlayer, the Conquerors affix's TriggeredMoonbeamFromPowerChargePlayer). Lunar Blessing's reader
(assumptions.moonbeam) now finds its group by the granted effect id, never by the name alone."""
from __future__ import annotations

from builder.search import assumptions, models


def test_only_lunar_blessings_id_matches():
    assert models.is_lunar_moonbeam({"name": "Moonbeam", "id": "WolfLunarBlessingBeamAttackPlayer"})
    for other in ("TriggeredLunarBombardmentPlayer", "BlessingOfLunarisBeamSpellPlayer",
                  "TriggeredMoonbeamFromPowerChargePlayer"):
        assert not models.is_lunar_moonbeam({"name": "Moonbeam", "id": other})
    assert models.is_lunar_moonbeam({"name": "Moonbeam"})  # (no id from an old engine: the name)


class FakeBuild:
    def __init__(self, sid: str):
        self.sid = sid

    def groups(self):
        return [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": "Lunar Assault", "id": "X"}]},
                {"index": 2, "enabled": True, "fullDPS": True,
                 "skills": [{"name": "Lunar Bombardment", "id": "Y"}, {"name": "Moonbeam", "id": self.sid}]}]

    def call(self, *a, **k):
        raise AssertionError("a group without Lunar Blessing's Moonbeam is read")


def test_a_lunar_bombardment_group_is_not_read_as_lunar_blessings():
    main = models.Skill("Lunar Assault", 1)
    for sid in ("TriggeredLunarBombardmentPlayer", "BlessingOfLunarisBeamSpellPlayer"):
        assert assumptions.moonbeam(FakeBuild(sid), main, {}) == (0.0, [])
