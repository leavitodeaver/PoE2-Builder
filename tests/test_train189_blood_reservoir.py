"""TRAIN189 (AUDIT107 A67-520, a CRASH): Assumptions.wanted() handed persist_press.time_mods the main skill's NAME where it
reads the main's Skill, so every 1.0 build with Sanguine Tides fed by Leech or Life Remnants stopped with an
AttributeError. The whole of wanted() runs here with that node and that income, pure (no PoB)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import models, persist_press, r10_mechc2
from builder.search.assumptions import Assumptions

WHAT = "Blood Reservoir presses"


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


def _wanted(main: dict | None, leech: float = 500.0, node: bool = True):
    """wanted() of a build whose main group holds `main` (an activeSkills row), leeching `leech` Life a second."""
    class Build:
        def call(self, method, **_):
            return {"activeSkills": {"skills": [main] if main else []}, "sourceLines": {"lines": []},
                    "stats": {"LifeLeechRate": leech}, "getConfig": {"input": {"enemyDistance": 20}}, "useRates": {"rates": []},
                    "groups": {"mainSocketGroup": 1, "groups": []},
                    "facts": {"passives": [{"name": r10_mechc2.SANGUINE_TIDES}] if node else []}}[method]

        def main_group(self):
            return {"index": 1, "mainActiveSkill": 1, "skills": [{"name": main["name"]}]} if main else None

        def groups(self):
            return []

    build = Build()
    build.ctx = SimpleNamespace(gems={}, any_gems={}, all_gems={}, level=90)
    a = Assumptions(build)
    a.models = lambda skills: ([], [], {})
    a.ledger_conditions = lambda skills: ([], [])
    a.life_mana_income = lambda skills, main: []  # (needs a whole build: the real-PoB test runs it)
    mods, notes = a.wanted()
    return build, [m for m in mods if m.get(models.PLAYER_TIME_KEY) == WHAT], notes


SPARK = {"name": "Spark", "group": 1, "disabled": False, "spell": True}


def test_wanted_runs_with_sanguine_tides_and_leech_and_charges_the_press_once(rules10):
    build, charged, notes = _wanted(dict(SPARK))
    rate = getattr(build, persist_press.PRESSES)[persist_press.BLOOD_RESERVOIR][0]
    assert rate > 0
    assert len(charged) == 1 and charged[0]["skill"] == "Spark"  # (the player main's time, once)
    assert charged[0]["value"] == pytest.approx(-100.0 * min(1.0, rate * persist_press.BLOOD_RESERVOIR_CAST_S), abs=1e-3)
    assert sum(n.get("label") == r10_mechc2.BLOOD_RESERVOIR_LABEL for n in notes) == 1


def test_a_minion_main_and_no_main_get_the_zero_effect_marker(rules10):
    """time_mods' other branch: the main's own casts lose nothing, the ledger still sees the player's time."""
    zombies = {"name": "Raise Zombie", "group": 1, "disabled": False, "minions": True,
               "summon": {"limit": 6, "duration": 0, "persistent": True, "undead": True}}
    for main in (zombies, None):
        build, charged, _ = _wanted(main)
        rate = getattr(build, persist_press.PRESSES)[persist_press.BLOOD_RESERVOIR][0]
        assert len(charged) == 1 and charged[0]["value"] == 0.0 and charged[0][models.TIME_DEDUCTED]
        assert charged[0][models.PLAYER_TIME_SHARE] == pytest.approx(min(1.0, rate * persist_press.BLOOD_RESERVOIR_CAST_S))


@pytest.mark.parametrize("leech, node", [(0.0, True), (500.0, False)])
def test_nothing_stored_or_no_node_charges_nothing(rules10, leech, node):
    build, charged, _ = _wanted(dict(SPARK), leech, node)
    assert charged == [] and persist_press.BLOOD_RESERVOIR not in getattr(build, persist_press.PRESSES)
