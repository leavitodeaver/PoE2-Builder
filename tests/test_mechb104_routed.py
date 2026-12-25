"""MECHB104 (BEAST7's note): damage the build moves from you to a Companion's Life (Forgotten Warden's Deflected share,
"N% of Damage from Hits is taken from your Damageable Companion's Life before you") counts in the Companion's deaths
(models.COMPANION_ROUTED, minion_boss_kills' `routed`, assumptions.companion_routed)."""
import pytest

from builder.search import assumptions as amod, models


def test_routed_damage_adds_deaths_and_none_is_the_old_reading():
    plain, _ = models.minion_boss_kills({}, 20000.0, 0.0, None, "Companion: Bear", None)
    routed, how = models.minion_boss_kills({}, 20000.0, 0.0, None, "Companion: Bear", None, routed=(0.6, 3000.0))
    assert routed > plain and "of your hit on the 60% of uses that land on you" in how
    same, _ = models.minion_boss_kills({}, 20000.0, 0.0, None, "Companion: Bear", None, routed=(0.0, 3000.0))
    assert same == pytest.approx(plain)
    # its regeneration still outruns a small routed share between the boss's uses
    healed, _ = models.minion_boss_kills({}, 20000.0, 1e7, None, "Companion: Bear", None, routed=(0.6, 300.0))
    assert healed <= routed


class FakeBuild:
    def __init__(self, share, spectre=0.0):
        self.share, self.spectre = share, spectre

    def call(self, name, **kw):
        if name == "stats":
            return {"CompanionAllyDamageMitigation": self.share, "SpectreAllyDamageMitigation": self.spectre,
                    "PhysicalTakenHit": 10000.0, "FireTakenHit": 10000.0,
                    "ColdTakenHit": 10000.0, "LightningTakenHit": 10000.0, "ChaosTakenHit": 10000.0,
                    "DeflectChance": 0.0, "DeflectEffect": 40.0, "EvadeChance": 0.0, "EffectiveBlockChance": 0.0,
                    "enemySkillTime": 0.7}
        assert name == "activeSkills"
        return {"skills": [{"name": "Companion: Bear", "companion": True}, {"name": "Raise Zombie"}]}


def test_companion_routed_reads_pobs_share_and_splits_it_over_the_companions(monkeypatch):
    wanted = [("Companion: Bear", 3), ("Companion: Bear", 4), ("Raise Zombie", 5)]
    got = amod.companion_routed(FakeBuild(12.0), wanted)
    assert set(got) == {("Companion: Bear", 3), ("Companion: Bear", 4)}
    land, each = got[("Companion: Bear", 3)]
    assert 0 < land <= 1 and each == pytest.approx(0.12 * 10000.0 / 2)  # every type 10,000 after mitigation
    assert amod.companion_routed(FakeBuild(0.0), wanted) == {}
    monkeypatch.setattr(models, "COMPANION_ROUTED", False)
    assert amod.companion_routed(FakeBuild(12.0), wanted) == {}


def test_the_spectres_share_goes_to_the_spectres():
    # (MISSING7 6, an OVERCOUNT before: "5% of Damage from Hits is taken from your Spectres' Life before you" cost them nothing)
    wanted = [("Companion: Bear", 3), ("Spectre: Quill Crab", 4), ("Spectre: Quill Crab", 5), ("Raise Zombie", 6)]
    got = amod.companion_routed(FakeBuild(0.0, spectre=5.0), wanted)
    assert set(got) == {("Spectre: Quill Crab", 4), ("Spectre: Quill Crab", 5)}
    assert got[("Spectre: Quill Crab", 4)][1] == pytest.approx(0.05 * 10000.0 / 2)
    both = amod.companion_routed(FakeBuild(12.0, spectre=5.0), wanted)
    assert both[("Companion: Bear", 3)][1] == pytest.approx(0.12 * 10000.0) and len(both) == 3
    assert amod.companion_routed(FakeBuild(0.0, spectre=5.0), [("Raise Zombie", 6)]) == {}
