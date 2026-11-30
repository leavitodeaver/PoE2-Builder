"""MECHC80: a flask that applies constantly is never used (flasks.NEVER_USED_WHY's note; RESEARCH74 R74-6): its "Removes
N% of <pool> Recovered from <other> when used" costs nothing, and its on-use gains read no uses."""
from types import SimpleNamespace

import pytest

from builder.search import flasks

LIFE_SLOT = next(k for k, v in flasks.FLASK_SLOTS.items() if v == "Life")
MANA_SLOT = next(k for k, v in flasks.FLASK_SLOTS.items() if v == "Mana")
SAPPING_LIFE = "Sapping Ultimate Life Flask\n40% increased Life Recovered\nRemoves 15% of Life Recovered from Mana when used"
SAPPING_MANA = "Sapping Ultimate Mana Flask\n40% increased Mana Recovered\nRemoves 15% of Mana Recovered from Life when used"


def build(raws: dict, infos: dict):
    equipped = {slot: SimpleNamespace(name=raw.splitlines()[0], raw=raw) for slot, raw in raws.items()}
    return SimpleNamespace(equipped=equipped, call=lambda name, raws: {"results": [infos[raws[0]]]})


@pytest.fixture(autouse=True)
def _rates(monkeypatch):
    monkeypatch.setattr(flasks, "recovery_per_second", lambda info, gain, pool, raw="", own=False: 1000.0)


def test_a_usable_flask_still_pays_its_removal():
    b = build({LIFE_SLOT: SAPPING_LIFE}, {SAPPING_LIFE: {"kind": "Flask"}})
    cost, how = flasks.flask_cross_cost(b, flasks.Charges())
    assert cost == {"Mana": pytest.approx(150.0)}
    assert "removed from Mana" in how


def test_reveries_constant_life_flask_removes_nothing():
    b = build({LIFE_SLOT: SAPPING_LIFE}, {SAPPING_LIFE: {"kind": "Flask"}})
    gain = flasks.Charges(life_flask_unusable=True, life_flask_constant=True)
    cost, how = flasks.flask_cross_cost(b, gain)
    assert cost == {}
    assert "costs nothing" in how and "150.0/s from Mana" in how  # the "if it fired" row


def test_a_constant_flask_removes_nothing_but_the_other_still_pays():
    b = build({LIFE_SLOT: SAPPING_LIFE, MANA_SLOT: SAPPING_MANA},
              {SAPPING_LIFE: {"kind": "Flask", "constant": True}, SAPPING_MANA: {"kind": "Flask"}})
    cost, how = flasks.flask_cross_cost(b, flasks.Charges())
    assert cost == {"Life": pytest.approx(150.0)}


def test_never_used_covers_the_three_cases():
    plain = flasks.Charges()
    reverie = flasks.Charges(life_flask_unusable=True, life_flask_constant=True)
    assert flasks.never_used({"kind": "Flask", "constant": True}, plain, "Mana")  # Lavianga's Spirits
    assert flasks.never_used({"kind": "Flask"}, reverie, "Life")  # a non-unique Life flask under Reverie
    assert flasks.never_used({"kind": "Flask", "unique": True}, reverie, "Life")  # a unique one: can't be used
    assert not flasks.never_used({"kind": "Flask"}, reverie, "Mana")
    assert not flasks.never_used({"kind": "Flask"}, plain, "Life")


def test_on_use_gains_read_no_uses_on_a_constant_flask():
    """Every on-use reader takes its uses from uses_per_second: 0 on a never-used flask."""
    reverie = flasks.Charges(life_flask_unusable=True, life_flask_constant=True, fight=60.0)
    assert flasks.uses_per_second({"kind": "Flask", "charges": 10}, reverie, "", "Life")[0] == 0.0
    assert flasks.uses_per_second({"kind": "Flask", "constant": True}, flasks.Charges(fight=60.0), "", "Mana")[0] == 0.0


def test_the_never_used_row_is_shown_with_no_income():
    from builder.search import recovery

    income = recovery.Income()
    income.parts.append("not lost to flasks: Sapping: its \"when used\" removal costs nothing")
    notes = recovery.note(income)
    assert notes and "costs nothing" in notes[0]["basis"]
