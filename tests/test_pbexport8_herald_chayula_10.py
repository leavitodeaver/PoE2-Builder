"""PBEXPORT8 (the manager 16 Dec 05:13 item 2): a Herald of Chayula main's Explosion set, which PoB scores as a weapon
hit (POE2T29507: 2.56 DPS on a Normal Crude Bow, 84.9 on a strong one, Speed 1.2), is scaled to the game's 1 Chaos per
Decay consumed from the build's own Decay on the boss; held at 1% without Decay. Pure."""
import pytest

from builder.search import models

SETS = [{"label": "Buff", "AverageDamage": 48.38, "Speed": 1.2}, {"label": "Explosion", "AverageDamage": 70.75, "Speed": 1.2}]
HERALD = models.Skill(models.HERALD_OF_CHAYULA, 2, attack=True)


def _factor(mods):
    return 1 + mods[0]["value"] / 100 if mods else 1.0


def test_the_explosion_is_scaled_to_the_decay_it_consumes():
    pob = 70.75 * 1.2
    mods, notes = models.herald_of_chayula_model(HERALD, "Explosion", SETS, 47.0, "Contagion 47.0/s", chaos_resist=20)
    assert _factor(mods) == pytest.approx(47.0 * 0.8 / pob, abs=1e-4)  # (raw_mod rounds the value)
    assert "not weapon damage" in notes[0]["label"] and notes[0]["confidence"] == "LOW"
    assert "POE2T29507" in notes[0]["basis"]


def test_no_decay_holds_it_at_the_floor():
    mods, notes = models.herald_of_chayula_model(HERALD, "Explosion", SETS, 0.0, "none")
    assert _factor(mods) == pytest.approx(models.AILMENT_FLOOR) and "held at 1%" in notes[0]["basis"]


def test_other_mains_sets_and_rules_are_untouched(monkeypatch):
    other = models.Skill("Lightning Arrow", 1, attack=True)
    assert models.herald_of_chayula_model(other, "Explosion", SETS, 10.0, "x") == ([], [])
    assert models.herald_of_chayula_model(HERALD, "Buff", SETS, 10.0, "x") == ([], [])
    assert models.herald_of_chayula_model(HERALD, "Explosion", SETS, 10.0, "x",
                                          forbidden={models.HERALD_CHAYULA_ENTRY}) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.herald_of_chayula_model(HERALD, "Explosion", SETS, 10.0, "x") == ([], [])


def test_a_herald_mains_explosion_takes_the_builds_modifiers():  # (MECHR65 row 3)
    pob = models.set_dps_unscaled(SETS)["Explosion"]
    mods, notes = models.herald_of_chayula_model(HERALD, "Explosion", SETS, 47.0, "x", 20, frozenset(), 5.0, "With them")
    assert mods[0]["value"] == pytest.approx(100 * (47.0 * 5.0 / pob - 1), rel=1e-3) and "With them" in notes[0]["basis"]
