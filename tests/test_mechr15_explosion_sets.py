"""MECHR15 row 1: Fireball's / Ember Fusillade's Explosion set is a plain hit of the Infusion-gated model (POE2T31221:
PoB scores it whenever Area Damage applies, and the model returned nothing, so the Infused part was never added)."""
import pytest

from builder.search import models
from builder.search.models import Skill


def _factor(mods):
    return 1 + sum(m["value"] for m in mods if m["name"] in ("DPS", "Damage")) / 100


def test_explosion_scored_adds_the_infused_part():
    fb = Skill("Fireball", 1, stat_set="Explosion")
    sets = [{"label": "Projectile", "TotalDPS": 36.7}, {"label": "Explosion", "TotalDPS": 146.7},
            {"label": "Firebolts", "TotalDPS": 36.7}]
    mods, notes = models.gated_set_model(fb, "Explosion", sets, 0.5, "test")
    assert _factor(mods) == pytest.approx((146.7 + 36.7 * 0.5) / 146.7, abs=1e-3)
    assert notes[0]["set_shares"] == {"Explosion": 1.0, "Firebolts": 0.5}
    assert "Row: the Projectile hit instead, x0.250" in notes[0]["basis"]


def test_explosion_scored_no_infusion_moves_nothing():
    ef = Skill("Ember Fusillade", 1, stat_set="Explosion")
    sets = [{"label": "Projectile", "TotalDPS": 73.3}, {"label": "Explosion", "TotalDPS": 293.6},
            {"label": "Beam", "TotalDPS": 48.8}]
    mods, notes = models.gated_set_model(ef, "Explosion", sets, 0.0, "test")
    assert _factor(mods) == pytest.approx(1.0, abs=1e-9)
    assert "set_shares" not in notes[0]  # (left exactly as PoB scores it, as the Projectile set was: GEM34)


def test_gated_set_steers_to_the_strongest_plain_set():
    ef = Skill("Ember Fusillade", 1, stat_set="Beam")
    sets = [{"label": "Projectile", "TotalDPS": 73.3}, {"label": "Explosion", "TotalDPS": 293.6},
            {"label": "Beam", "TotalDPS": 195.4}]
    mods, _ = models.gated_set_model(ef, "Beam", sets, 0.0, "test")
    # (no Infusion: the Beam scored is held at 90% of the Explosion's, not the Projectile's 73.3 -> capped x1.0 before)
    assert _factor(mods) == pytest.approx(1.0, abs=1e-9)  # (293.6 x 0.9 / 195.4 > 1: only ever down)
    sets[2]["TotalDPS"] = 400.0
    mods, _ = models.gated_set_model(ef, "Beam", sets, 0.0, "test")
    assert _factor(mods) == pytest.approx(293.6 * models.FIRESTORM_BOLTS_MARGIN / 400.0, abs=1e-6)


def test_other_gated_skills_unchanged():
    gl = Skill("Glacial Lance", 1, stat_set="Explosion")
    sets = [{"label": "Spear", "TotalDPS": 100.0}, {"label": "Explosion", "TotalDPS": 50.0}]
    mods, _ = models.gated_set_model(gl, "Explosion", sets, 0.5, "test")
    assert _factor(mods) == pytest.approx((100 + 25) / 50, abs=1e-3)


def test_gated_set_never_a_choice_without_its_resource():
    # (POE2T31230: the chooser's balanced value kept the Beam on its chains' clear with no Infusion)
    ef = Skill("Ember Fusillade", 1, stat_set="Explosion")
    sets = [{"label": "Projectile", "TotalDPS": 73.3}, {"label": "Explosion", "TotalDPS": 73.6},
            {"label": "Beam", "TotalDPS": 48.8}]
    _, notes = models.gated_set_model(ef, "Explosion", sets, 0.0, "test")
    assert notes[0]["set_never"] == ["Beam"]
    _, notes = models.gated_set_model(ef, "Explosion", sets, 0.3, "test")
    assert "set_never" not in notes[0]
    fs = Skill("Furious Slam", 1, stat_set="Base")
    _, notes = models.gated_set_model(fs, "Base", [{"label": "Base", "TotalDPS": 10.0},
                                                   {"label": "Enraged", "TotalDPS": 20.0}], 0.0, "test")
    assert notes[0]["set_never"] == ["Enraged"]
