"""RECHECK2 package P1 (11 Dec 2026): the TREAD3 / TREAD4 re-check fixes read against the installed 1.0 build 27312575."""
from __future__ import annotations

import re

import pytest

from builder import ledger
from builder.search import assumptions, conditions, models

SHIELD_10 = ("Shield Charge", "Tempest Shield", "Shield Crush", "Shield Throw", "Raise Shield", "Resonating Shield",
             "Magma Barrier", "Magma Spray", "Arcane Parry", "Arcane Wave", "Shield Wall", "Fortifying Cry", "Shield Wave",
             "Parry", "Soaring Midnight", "Embrace The Fall")


def test_shield_skills_take_1_0_s_type_and_members():
    """1.0 renamed the type ShieldSkill (ActiveSkillType has no RequiresShield): either type, or the 16 by name."""
    line = "50% increased Damage with Shield Skills"
    assert conditions.qualifies(line, {"ShieldSkill", "Attack"}) and conditions.qualifies(line, {"RequiresShield"})
    assert not conditions.qualifies(line, {"Attack", "Melee"})
    shield = {c["id"]: c for c in ledger.conditions()}["TreadShieldSkillMain"]
    assert shield["skill_types_any"] == ["RequiresShield", "ShieldSkill"] and "skill_types" not in shield
    assert all(re.search(shield["main_skills"], n, re.I) for n in SHIELD_10)
    assert not re.search(shield["main_skills"], "Shield Bash", re.I)  # (a DNT-UNUSED row)
    from builder.request import mechanics_catalog

    assert any(e[0] == "shield" and "ShieldSkill" in e[4] for e in mechanics_catalog.ENTRIES)


def test_fissure_skills_gain_1_0_s_members():
    fissure = {c["id"]: c for c in ledger.conditions()}["TreadFissureMain"]
    assert fissure["skill_types"] == ["CreatesFissure"]
    assert all(re.search(fissure["main_skills"], n) for n in ("Earthrend", "Blade Plunge", "Entangling Fissures"))
    ok, why = assumptions.mountain_splitter_slam("Earthrend", {"Slam", "Attack"}, {"attack": True}, [], None)
    assert not ok and "creates Fissures" in why


def test_melee_totem_is_shockwave_totem():
    """Shockwave Totem carries base_skill_summons_melee_attacking_totems; Ancestral Warrior Totem's limit can't change
    (non_modifiable_totem_limit): an OVERCOUNT before."""
    totem = {c["id"]: c for c in ledger.conditions()}["TreadMeleeTotem"]
    assert re.search(totem["skills"], "Shockwave Totem") and not re.search(totem["skills"], "Ancestral Warrior Totem")


@pytest.mark.parametrize("text,mace,value", [
    ("20% Surpassing chance for Mace Slam Skills you use yourself to cause an Aftershock", True, 20.0),  # mace15 (1.0)
    ("20% Surpassing chance for Mace Slam Skills you use yourself to cause an Aftershock", False, 0.0),
    ("5% Surpassing chance for Slam Skills to cause an Aftershock", False, 5.0),  # fire76 Rhythm of Fire (1.0)
    ("10% Surpassing chance for Mace Slams to cause an Aftershock", True, 10.0),  # mace_slam_aftershock_chance_%
    ("10% Surpassing chance for Mace Slams to cause an Aftershock", False, 0.0),
    ("10% chance for Mace Slam Skills you use yourself to cause an additional Aftershock", True, 10.0),  # 0.5 words
    ("10% chance for Slam Skills to cause an additional Aftershock", False, 10.0),  # 0.5 words
])
def test_aftershock_lines_read_1_0_s_words(text, mace, value):
    total, _ = models.aftershock_chance([text], [], True, mace, False)
    assert total == pytest.approx(value)


def test_fissure_plain_chance_capped_beside_surpassing():
    """The plain skill_additional_fissure_chance_% stays a capped chance; the Surpassing one adds uncapped (the lower
    reading, UNVERIFIED how the game combines them)."""
    plain = "Skills which create Fissures have a 80% chance to create an additional Fissure"
    surp = "30% Surpassing Chance to create an additional Fissure"
    assert models.fissure_extra_chance([plain, surp], 40.0) == pytest.approx(1.3)  # min(1, 1.2) + 0.3; before 1.5
    assert models.fissure_extra_chance([plain], 40.0) == pytest.approx(1.0)  # 0.5's reading unchanged
