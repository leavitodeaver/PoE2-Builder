"""META1 (R10 1.0): the companion Meta gems that use their socketed skills (models.socket_companions, companion_uses,
spirit_vessel_groups / spirit_vessel_notes). Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.search import models


def gem(name, *types, weapons=(), support=False):
    return {"name": name, "skillTypes": list(types), "weaponTypes": list(weapons), "support": support}


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


def test_the_1_0_companions_are_modelled_not_left_out():
    for name in ("Demon Magus", "Keeper of the Flame"):
        assert name in models.OTHER_METAS and name not in models.NOT_MODELED_YET
        assert name in models.GRANTED_FILLED and name in models.SOCKET_COMPANIONS_10
    assert "Summon Squire" in models.NOT_MODELED_YET  # (its own equipment: not here yet, said)
    assert models.SPIRIT_VESSEL in models.socket_companions()


def test_under_0_5_only_spirit_vessel(rules05):
    assert set(models.socket_companions()) == {models.SPIRIT_VESSEL}


def test_the_demon_magus_uses_spells_but_not_triggered_persistent_or_meta_ones():
    uses = lambda g: models.companion_uses("Demon Magus", g)
    assert uses(gem("Fireball", "Spell", "Projectile", "Area"))
    assert not uses(gem("Cast on Critical", "Spell", "Meta"))
    assert not uses(gem("Spark", "Spell", "Triggered"))
    assert not uses(gem("Raise Zombie", "Spell", "CreatesMinion"))
    assert not uses(gem("Arc Bolt", "Spell", "Persistent"))
    assert not uses(gem("Falling Thunder", "Attack", "Melee", weapons=["Staff"]))
    assert not uses(gem("Spell Echo", "Spell", support=True))


def test_the_keeper_uses_quarterstaff_melee_skills_only():
    uses = lambda g: models.companion_uses("Keeper of the Flame", g)
    assert uses(gem("Falling Thunder", "Attack", "Melee", weapons=["Staff"]))
    assert not uses(gem("Boneshatter", "Attack", "Melee", weapons=["One Hand Mace", "Two Hand Mace"]))
    assert not uses(gem("Fireball", "Spell"))


def test_spirit_vessel_keeps_its_own_rule():
    uses = lambda g: models.companion_uses(models.SPIRIT_VESSEL, g)
    assert uses(gem("Maul", "Attack", "Bear", "Persistent"))  # (only Meta is excluded for it, as before)
    assert not uses(gem("Rampage", "Bear", "Meta"))


def test_a_magus_group_counts_in_full_dps_and_says_what_it_rests_on():
    skills = [{"name": "Summon Demon Magus", "group": 3, "disabled": False},
              {"name": "Fireball", "group": 3, "disabled": True},
              {"name": "Keeper of the Flame", "group": 4, "disabled": False},
              {"name": "Spark", "group": 5, "disabled": False}]
    assert models.spirit_vessel_groups(skills) == {3}
    notes = models.spirit_vessel_notes(skills)
    assert [n["label"] for n in notes] == ["Summon Demon Magus's companion uses Fireball*"]
    assert "NOT yet charged" in notes[0]["basis"] and "first" in notes[0]["basis"].lower()


def test_under_0_5_a_magus_group_is_not_read(rules05):
    skills = [{"name": "Summon Demon Magus", "group": 3, "disabled": False},
              {"name": "Fireball", "group": 3, "disabled": True}]
    assert models.spirit_vessel_groups(skills) == set() and models.spirit_vessel_notes(skills) == []


SHARED = "You and your Keeper of the Flame Melee Hits grant the other Flame Training"


def test_flame_training_needs_shared_teachings_and_keeper_hits():
    main = models.Skill(name="Falling Thunder", attack=True, melee=True)
    assert models.flame_training_model([], 2.0, main) == ([], [])  # no Shared Teachings: max 0
    mods, notes = models.flame_training_model([SHARED], 0.0, main)
    assert mods == [] and notes[0]["value"].startswith("0.00 stacks")
    mods, notes = models.flame_training_model([SHARED], 0.5, main)  # 0.5 hits/s x 4 s = 2 stacks = 8%
    assert mods[0]["line"] == "Gain 1% of Damage as Extra Chaos Damage" and mods[0]["scale"] == pytest.approx(8.0)
    assert mods[0]["skill"] == "Falling Thunder" and notes[0]["confidence"] == "LOW"
    mods, _ = models.flame_training_model([SHARED], 10.0, main)  # capped at 5 stacks
    assert mods[0]["scale"] == pytest.approx(20.0)


def test_flame_training_is_for_attacks():
    mods, notes = models.flame_training_model([SHARED], 2.0, models.Skill(name="Fireball", spell=True))
    assert mods == [] and "isn't an Attack" in notes[0]["basis"]
