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


def test_limit_lines_are_not_cooldown_uses():
    bomb = ("Frost Bomb", {"Spell", "Limit", "Cold", "Area"}, ["Overabundance I"])
    mods, notes = pob_audit2.limit_not_cooldown_uses([bomb], [])
    assert [(m["name"], m["value"]) for m in mods] == [("AdditionalCooldownUses", -1.0)]
    # an item "+1 to Limit for Elemental Skills" stacks with the support; a Storm line doesn't reach a non-Storm skill
    mods, _ = pob_audit2.limit_not_cooldown_uses([bomb], ["+1 to Limit for Elemental Skills", "Storm Skills have +1 to Limit"])
    assert mods[0]["value"] == -2.0
    # Morgana's Tempest only on a Storm skill; Overabundance only on a Limit skill
    tempest = ("Mana Tempest", {"Spell", "Storm", "Buff"}, ["Morgana's Tempest", "Overabundance I"])
    assert pob_audit2.limit_not_cooldown_uses([tempest], [])[0][0]["value"] == -1.0
    # nothing to take off
    assert pob_audit2.limit_not_cooldown_uses([("Frost Bomb", {"Limit"}, [])], []) == ([], [])
