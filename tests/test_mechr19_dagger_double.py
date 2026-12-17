"""MECHR19 (17 Dec 2026): "Dagger Skills have N% chance to double number of Projectiles fired" (1.0 Sharpened Storm and the
Ulaman dagger prefix; PoB drops the line: POE2T31417 / 31418). mechr1.dagger_double_model gives each Dagger Skill of the
build that fires Projectiles a ProjectileCount MORE of the chance, as its crossbow twin merging_double_model does."""
from __future__ import annotations

from builder.search import mechr1

LINE = "Dagger Skills have 20% chance to double number of Projectiles fired"
DAGGER = {"weaponTypes": ["Dagger"]}
MANY = {"weaponTypes": ["Bow", "Claw", "Dagger", "OneHandSword"]}


def test_line_matches():
    assert mechr1.DAGGER_DOUBLE.match(LINE).group(1) == "20"


def test_dagger_projectile_skill_gets_the_more():
    mods, notes = mechr1.dagger_double_model([LINE], [("Ethereal Knives", {"Projectile", "Attack"}, DAGGER)])
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("ProjectileCount", "MORE", 20.0)]
    assert notes[0]["value"] == "x1.20 projectiles"


def test_lines_sum_and_cap_at_double():
    mods, _ = mechr1.dagger_double_model([LINE] * 6, [("Cobra Lash", {"Projectile"}, DAGGER)])
    assert mods[0]["value"] == 100.0


def test_no_dagger_projectile_skill_scores_nothing():
    skills = [("Blade Vortex", {"Attack"}, DAGGER),            # a Dagger Skill without Projectiles
              ("Fragments of the Past", {"Projectile"}, MANY)]  # Projectiles, but not a Dagger Skill
    mods, notes = mechr1.dagger_double_model([LINE], skills)
    assert mods == [] and notes[0]["value"] == "+0"


def test_no_line_nothing():
    assert mechr1.dagger_double_model(["20% increased Projectile Speed"], [("Ethereal Knives", {"Projectile"}, DAGGER)]) == ([], [])
