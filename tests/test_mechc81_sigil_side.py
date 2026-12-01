"""MECHC81 (AUDIT44 A44-23; conditions.SIGIL_SIDE's note): Sigil of Power's and Rite of Restoration's stages count the
side groups' Mana spent too (any skill's Mana while in the Sigil), the Sigils' own groups left out."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models


def fake_build():
    groups = [{"index": 1, "gems": [{"name": "Main", "support": False}]},
              {"index": 2, "gems": [{"name": "Cry", "support": False}]},
              {"index": 3, "gems": [{"name": conditions.SIGIL, "support": False}]},
              {"index": 4, "gems": [{"name": "Pressed", "support": False}]}]
    asked = []

    def call(name, **kw):
        asked.append(kw.get("indices"))
        rates = {2: {"index": 2, "name": "Cry", "manaCost": 30.0, "cooldown": 6.0},
                 4: {"index": 4, "name": "Pressed", "manaCost": 20.0, "speed": 2.0}}
        return {"rates": [rates[i] for i in kw.get("indices") or [] if i in rates]}

    return SimpleNamespace(main_group=lambda: groups[0], groups=lambda: groups, call=call), asked


def test_side_spend_skips_the_sigil_and_reads_chosen_presses(monkeypatch):
    build, asked = fake_build()
    total, how = assumptions.side_mana_spend(build, None, (conditions.SIGIL,))
    assert asked == [[2, 4]] and total == pytest.approx(5.0)  # (the press without a chosen rate: 0)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices=None: (
        (1.0 / 6.0, "cooldown", False) if rate["name"] == "Cry" else ((choices or {}).get("Pressed", 0.0), "chosen", False)))
    total, _ = assumptions.side_mana_spend(build, {"Pressed": 0.5}, (conditions.SIGIL,))
    assert total == pytest.approx(5.0 + 10.0)
    assert assumptions.side_mana_spend(build)[0] == pytest.approx(5.0)  # (the Maelstrom reader unchanged)


def test_sigil_stages_say_the_side_part_and_stage_faster():
    main_only = conditions.sigil_stages([], {"_sigil": (10.0, 1000.0, 50.0, 1.0, False, 0.0, "")})
    with_side = conditions.sigil_stages([], {"_sigil": (10.0, 1000.0, 250.0, 1.0, False, 200.0, "Cry ...")})
    assert with_side[0] > main_only[0]
    assert "200.0/s from the other skills" in with_side[1] and "main skill's alone" in main_only[1]


def test_rite_reads_the_whole_spend():
    level = {models.RITE_REGEN: 600.0, models.RITE_DEFENCE: 5.0}
    low = models.rite_of_restoration(level, 10.0, 1000.0, 20.0, 0.75)
    high = models.rite_of_restoration(level, 10.0, 1000.0, 220.0, 0.75, side=(200.0, "Cry ..."))
    assert high[0] and (not low[0] or high[0][0]["value"] > low[0][0]["value"])
    assert "200.0/s of it from the other skills" in high[1][0]["basis"]


def test_side_spend_capped_at_the_mana_income(monkeypatch):
    from builder.search import objective

    build, _ = fake_build()
    _cost, fields = objective.SUSTAIN_POOLS["Mana"]
    build.stats = {fields[0]: 8.0}
    monkeypatch.setattr(models, "press_choices", lambda b: None)
    side, how = assumptions.sigil_side_spend(build, main_spend=5.0)
    assert side == pytest.approx(3.0) and "pays 3.0/s" in how  # (5 asked by Cry, 8 income less the main's 5)
    build.stats = {fields[0]: 100.0}
    assert assumptions.sigil_side_spend(build, main_spend=5.0)[0] == pytest.approx(5.0)


def test_no_mana_and_pact_messages():
    assert "no maximum Mana" in conditions.sigil_stages([], {"_sigil": (10.0, 0.0, 50.0, 1.0, False, 0.0, "")})[1]
    pact = conditions.sigil_stages([], {"_sigil": (10.0, 1000.0, 0.0, 1.0, False, 0.0, "Pyromantic Pact: skills spend no Mana")})
    assert pact[0] == 0.0 and "Pyromantic Pact" in pact[1]
