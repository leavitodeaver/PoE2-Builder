"""FIX3: U612 (Ambrosia and Concoct at the charges the flask really has), U614 (Flame Breath's one cycle). Pure: no PoB."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import assumptions as a
from builder.search import conditions, flasks, models

MANA, LIFE = models.FLASK_FED_STATS["Mana"], models.FLASK_FED_STATS["Life"]
FLASK = {"kind": "Flask", "chargesMax": 75, "chargesUsed": 10, "gainBase": 0.0, "gainMod": 1}


def test_ambrosia_gets_what_the_flask_makes():
    mods, notes, eaten = models.flask_fed_model("Ball Lightning", "Mana", 35, 1, [75], 5.25, 0.8)
    assert eaten == pytest.approx(5.25)  # (0.8 uses a second x 26.25 charges ask 21)
    assert mods[0]["name"] == "DamageGainAsLightning" and mods[0]["value"] == pytest.approx(-26 * 0.75)
    assert mods[0]["skill"] == "Ball Lightning" and "6.5% of damage gained as Lightning, of 26%" in notes[0]["value"]


def test_concoct_is_a_more_multiplier_on_bleeding_alone():
    mods, _, eaten = models.flask_fed_model("Rake", "Life", 30, 3, [75], 11.25, 1.0)
    assert eaten == pytest.approx(11.25) and mods[0]["keywordFlags"] == ["Bleed"]
    assert (1 + 66 / 100) * (1 + mods[0]["value"] / 100) == pytest.approx(1 + 33 / 100, rel=1e-4)  # (half of PoB's 22 charges)


def test_a_flask_that_pays_for_every_use_changes_nothing():
    mods, notes, eaten = models.flask_fed_model("Rake", "Life", 20, 3, [75], 40.0, 1.0)
    assert mods == [] and eaten == pytest.approx(15.0) and "45.0% more magnitude of Bleeding, of 45%" in notes[0]["value"]
    assert models.flask_fed_model("Rake", "Life", 20, 3, [75], 40.0, 0.0) == ([], [], 0.0)


def test_no_charges_no_bonus():
    mods, _, eaten = models.flask_fed_model("Ball Lightning", "Mana", 14, 2, [75], 0.0, 1.0)
    assert mods[0]["value"] == pytest.approx(-20.0) and eaten == 0.0


def test_what_they_eat_is_not_drunk():
    gain = flasks.Charges(flask=2.0)
    made = flasks.charges_per_second(FLASK, gain, "Mana")
    assert made > 0 and flasks.drink_charges(FLASK, gain, "Mana") == pytest.approx(made)
    from dataclasses import replace

    fed = replace(gain, fed=(("Mana", 0.5 * made),))
    assert flasks.drink_charges(FLASK, fed, "Mana") == pytest.approx(0.5 * made)
    assert flasks.drink_charges(FLASK, fed, "Life") == pytest.approx(flasks.charges_per_second(FLASK, gain, "Life"))
    assert flasks.unfed_charges(FLASK, fed, "Mana") == pytest.approx(made)
    assert flasks.drink_charges(FLASK, replace(gain, fed=(("Mana", 2 * made),)), "Mana") == 0.0
    assert hash(fed.fed) is not None


def _build(monkeypatch, slots=("Flask 2",)):
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, build, *x: cls(flask=4.0)))
    monkeypatch.setattr(a, "main_time_share", lambda build, main, hits=True: 0.5)
    monkeypatch.setattr(flasks, "slot_pool", lambda slot, raw=None: "Mana" if slot == "Flask 2" else "Life")
    return SimpleNamespace(equipped={s: SimpleNamespace(raw=s) for s in slots},
                           call=lambda what, **kw: {"results": [FLASK for _ in kw["raws"]]})


def test_the_main_skills_uses_are_its_real_ones(monkeypatch):
    build = _build(monkeypatch)
    main = SimpleNamespace(name="Ball Lightning", triggered=False, support_stats={MANA[0]: 14, MANA[1]: 2})
    mods, notes, eaten = a.flask_fed(build, main, {"Speed": 2.0})
    made = flasks.charges_per_second(FLASK, flasks.Charges(flask=4.0), "Mana")
    assert mods[0]["value"] == pytest.approx(-20 * (1 - made / 10.5), rel=1e-4) and eaten == {"Mana": pytest.approx(made)}
    assert a.flask_fed(build, SimpleNamespace(name="x", triggered=False, support_stats={}), {"Speed": 2.0}) == ([], [], {})
    assert a.flask_fed(build, None, {"Speed": 2.0}) == ([], [], {})
    monkeypatch.setattr(models, "FLASK_FED", False)
    assert a.flask_fed(build, main, {"Speed": 2.0}) == ([], [], {})


def test_concoct_without_a_life_flask_says_nothing(monkeypatch):
    main = SimpleNamespace(name="Rake", triggered=False, support_stats={LIFE[0]: 20, LIFE[1]: 3})
    assert a.flask_fed(_build(monkeypatch), main, {"Speed": 2.0}) == ([], [], {})


def test_the_engine_is_asked_for_the_numbers():
    assert {*MANA, *LIFE} <= set(models.gem_stat_support_stats())


def _breath(monkeypatch, cooldown=6.0, paid=0.0):
    monkeypatch.setattr(rules10, "on", lambda: True)
    breath = models.Skill("Flame Breath", 1, attack=True)
    return models.flame_breath_model(breath, 4 / 0.55, cooldown, 4.0, paid, "no Rage")


def test_flame_breaths_two_rules_read_one_cycle(monkeypatch):
    mods, notes = _breath(monkeypatch)
    share = 1 + mods[0]["value"] / 100
    assert share == pytest.approx(4.0 / 6.55, abs=1e-4) and "6.5 s cycle" in notes[0]["label"] or "6.6 s cycle" in notes[0]["label"]
    channel, gap, _ = conditions.flame_breath_cycle(4.0, 6.0, 4 / 0.55, share)
    assert channel == pytest.approx(4.0, abs=1e-3) and channel + gap == pytest.approx(6.55)
    assert f"x{4 / 10.55:.3f}" in notes[0]["basis"]  # (the row: the cooldown from the channel's end)
    assert 1 + _breath(monkeypatch, paid=1.0)[0][0]["value"] / 100 == pytest.approx(1 - 0.55 / 6.55, abs=1e-4)
    assert models.flame_breath_every(0.55, 4.0, 2.0) == pytest.approx(4.55)


def test_flame_breath_as_before(monkeypatch):
    monkeypatch.setattr(models, "FLAME_BREATH_CYCLE", False)
    mods, notes = _breath(monkeypatch)
    assert 1 + mods[0]["value"] / 100 == pytest.approx(4.0 / 6.0, abs=1e-4) and "6.0 s cooldown" in notes[0]["label"]
    assert "UNVERIFIED" not in notes[0]["basis"]
