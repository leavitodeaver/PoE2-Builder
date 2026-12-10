"""POBA2 (the audit of the gem stats PoB reads): pure tests."""
from builder.search import models, pob_audit2


def test_usable_while_moving_type_or_stat():
    assert pob_audit2.usable_while_moving("Reap", {"Spell", "UsableWhileMoving"})  # the type, no stat: kept
    assert pob_audit2.usable_while_moving("Toxic Growth", {"Attack", "Bow", "Projectile"})  # the stat, no type
    assert pob_audit2.usable_while_moving("Grim Pillars", ["Spell"])
    assert not pob_audit2.usable_while_moving("Boneshatter", {"Attack", "Melee"})
    assert not pob_audit2.usable_while_moving(None, None)


def test_momentum_counts_a_stat_only_skill():
    # Toxic Growth: can_perform_skill_while_moving on both stat sets, no UsableWhileMoving type (game 26650308)
    growth = models.Skill(name="Toxic Growth", attack=True)
    types = {"Attack", "Bow", "Projectile", "Area"}
    mods, notes = models.momentum_model(growth, types, ["Momentum"], {"Speed": 0.343, "MovementSpeedMod": 1.25}, -70)
    assert mods and mods[0]["value"] == models.MOMENTUM_MORE
    # a skill with neither stays at x1
    strike = models.Skill(name="Boneshatter", attack=True, melee=True)
    mods, notes = models.momentum_model(strike, {"Attack", "Melee"}, ["Momentum"], {"Speed": 0.343}, 0)
    assert mods == [] and "can_perform_skill_while_moving" in notes[0]["basis"]
