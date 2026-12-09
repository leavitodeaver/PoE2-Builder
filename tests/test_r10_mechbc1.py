"""R10 MECHBC1 (MECH-B3): the 1.0 rules for MECH-B's unique / support / ascendancy / item rows (PATCH1's queue MECHB3).

Each test pins the 1.0 behaviour (rules10.on(), the default) and, where kept, the 0.5 path (POE2_RULES=0.5)."""
import pytest

from builder.search import models
from builder.search.models import Skill


def _mirror_case():
    mirror = Skill(name="Mirror of Refraction", cooldown_recovery=1.0,
                   level_stats={models.REPEAT_STAT: 2000, models.MIRROR_COPIES_STAT: 9})
    spark = Skill(name="Spark", spell=True)
    return [mirror, spark], spark, {"ProjectileCount": 9, "Speed": 2.0}


def test_mirror_of_refraction_makes_no_copies_in_1_0(monkeypatch):
    """1.0.0 line 379: 'The Mirror of Refraction skill can no longer create additional Projectiles from shattering
    Mirrors': no copies' DPS more (so no copies' returns either, which read it); 0.5 keeps the copies."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    skills, spark, stats = _mirror_case()
    mods, notes = models.mirror_of_refraction_model(skills, spark, stats, {"enemyDistance": 50}, loop="test")
    assert mods == [] and notes[0]["value"] == "x1" and "1.0.0" in notes[0]["basis"]
    frost = Skill("Frostbolt", group=1, spell=True)
    gems = [{"name": "Frostbolt"}, {"name": "Breachlord's Amalgam"}]
    _, rnotes = models.return_model([], {"PierceCount": 1}, frost, {"Spell", "Projectile", "Cold"}, gems, set(), mirror=True)
    assert "R64-3" not in rnotes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, _ = models.mirror_of_refraction_model(skills, spark, stats, {"enemyDistance": 50})
    assert old and old[0]["value"] > 0
