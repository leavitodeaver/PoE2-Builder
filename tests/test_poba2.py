"""POBA2 (the audit of the gem stats PoB reads): pure tests."""
import pytest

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


def test_incision_chain_takes_the_configured_stacks_chance_off_pobs():
    """POBA2B (conditions.INCISION_PART_FIELD): PoB's BleedChancePerHit already holds the configured Incision stacks'
    chance (CalcOffence 5540 reads the enemy's SelfBleedChance; real PoB POE2T18104); the chain counted it twice."""
    from builder.search.conditions import INCISION_PART_FIELD, incision_state

    clean = {"Speed": 2.0, "HitChance": 100, "BleedChancePerHit": 20, "_incision_per_hit": 1, "_main_types": {"Attack"}}
    five = {**clean, "BleedChancePerHit": 70, INCISION_PART_FIELD: 50}  # (the same build with 5 stacks configured)
    assert incision_state([], five)[0] == pytest.approx(incision_state([], clean)[0])
    assert incision_state([], {**five, INCISION_PART_FIELD: 0})[0] < incision_state([], clean)[0]  # (the old double count)
    side = {"name": "Side", "hits": 1.0, "per_hit": 0, "attack": True, "bleed": 0.7}
    assert incision_state([], {**five, "_incision_others": [side]})[0] == pytest.approx(
        incision_state([], {**clean, "_incision_others": [{**side, "bleed": 0.2}]})[0])


def test_not_poisoned_lines_only_while_the_boss_is_not_poisoned():
    """POBA2B (pob_audit2.not_poisoned_lines): PoB counts the "not Poisoned" lines on every Poison (real PoB
    POE2T18110); PoB's own totals (the bridge's NOT_POISONED_FIELDS) are taken back off for the boss's Poisoned share."""
    mods, notes = pob_audit2.not_poisoned_lines(90, 30, 0.75)
    by = {m["name"]: m for m in mods}
    assert by["AilmentMagnitude"]["value"] == pytest.approx(-67.5) and by["AilmentMagnitude"]["keywordFlags"] == ["Poison"]
    assert by["PoisonChance"]["value"] == pytest.approx(-22.5) and notes
    assert "group" not in by["AilmentMagnitude"]  # (A67-76: as wide as PoB's add, every skill; POE2T18117)
    assert pob_audit2.not_poisoned_lines(90, 0, 0.0) == ([], [])
    assert pob_audit2.not_poisoned_lines(0, 0, 1.0) == ([], [])
    mag = "45% increased Magnitude of Poison you inflict on targets that are not Poisoned"
    gemling = "Gem Quality grants Socketed Skills an additional effect"
    assert pob_audit2.not_poisoned_readers([mag], False)
    assert not pob_audit2.not_poisoned_readers(["45% increased Poison Duration"], True)
    assert not pob_audit2.not_poisoned_readers([], True)  # (Plague Bearer without Advanced Thaumaturgy)
    assert pob_audit2.not_poisoned_readers([gemling], True) and not pob_audit2.not_poisoned_readers([gemling], False)


def test_roar_empowered_lines_at_the_roars_share_of_uses():
    """POBA1 rank 538: Ferocious Roar's 'Attacks Empowered by Socketed Skills deal N% increased damage' (PoB's
    ExertIncrease, read by no damage calculation) on the main attack at the share of its uses the Roar Empowers."""
    from builder.search import pob_audit2
    mods, notes = pob_audit2.roar_empowered_lines(87, 0.5, 2.0, "Boneshatter", "1 Empower a Roar")
    assert len(mods) == 1 and mods[0]["skill"] == "Boneshatter"
    assert mods[0]["line"] == "1% increased Attack Damage" and abs(mods[0]["scale"] - 87 * 0.25) < 1e-6
    assert "25%" in notes[0]["value"]
    capped, _ = pob_audit2.roar_empowered_lines(87, 5.0, 2.0, "Boneshatter")
    assert abs(capped[0]["scale"] - 87) < 1e-6
    assert pob_audit2.roar_empowered_lines(0, 1, 2, "X") == ([], [])
    assert pob_audit2.roar_empowered_lines(87, 0, 2, "X") == ([], [])


def test_breachlords_rift_break_rated_at_freeze_and_electrocute():
    """POBA1 rank 444: Breachlord's Rift's support stat reads as the 'Break N% of Armour when Freezing or Electrocuting'
    line, which _armour_break_source rates at the main skill's Freeze + Electrocute rate."""
    from builder.search import conditions, models
    text = conditions.BREAK_STATS["support_break_%_armour_on_freeze_or_electrocute"].format("50")
    rates = {"Freeze": 0.4, "Electrocute": 0.1}
    orig = models.buildup_rate
    models.buildup_rate = lambda stats, ailment: rates.get(ailment, 0.0)
    try:
        got = conditions._armour_break_source(text, {})
    finally:
        models.buildup_rate = orig
    assert got is not None and got[1] == pytest.approx(0.5 * 0.5) and got[0] == 0 and got[2] == 0


def test_roar_empowered_line_pinned_to_the_main_group():
    """AUDIT70's note on 90433c000: the Roar's line is tagged by skill NAME, so a same-name copy in another socket group
    took it too (PoB tags by name; models.in_group). With the main skill's group it reaches that group only."""
    from builder.search import pob_audit2
    mods, _ = pob_audit2.roar_empowered_lines(87, 0.5, 2.0, "Boneshatter", group=3)
    assert mods[0]["group"] == 3 and mods[0]["skill"] == "Boneshatter"
    loose, _ = pob_audit2.roar_empowered_lines(87, 0.5, 2.0, "Boneshatter")
    assert "group" not in loose[0]  # (no group known: as before)
