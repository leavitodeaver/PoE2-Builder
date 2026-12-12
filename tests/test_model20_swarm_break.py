"""R10 MODEL20: Ravenous Swarm's 1.0 Armour Break (models.swarm_breaks), pure."""
from __future__ import annotations

from pathlib import Path

import pytest

from builder.search import conditions, models

NEAR = {"enemyDistance": 10}  # (1 m from the boss: within the swarms' 4 m)
ROW = {"index": (2, "minions"), "name": "Ravenous Swarm" + conditions.SIDE_MINION_LABEL, "hits": 1.43}


def _swarm(level=20, limit=1, stats=None):
    return models.Skill.of({"name": "Ravenous Swarm", "group": 2, "gemLevel": level, "disabled": False,
                            "summon": {"duration": 0, "limit": limit, "persistent": True},
                            "levelStats": stats or {}})


def test_swarms_break_at_the_gem_level_times_the_cap(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    got = models.swarm_breaks([ROW], [_swarm()], None, {}, NEAR)
    assert len(got) == 1
    name, rate, how = got[0]
    # 5 swarms at gem 20 (swarm_cap_1_0) x 1.43 hits x 127 Armour a hit
    assert rate == pytest.approx(5 * 1.43 * 127)
    assert "UNVERIFIED" in how and "500" in how and "= 23" in how  # (the two rows: PoB's level 40, the actor-level fit)


def test_the_row_counts_pobs_limit_once(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    row = {**ROW, "hits": 1.43 * 2}  # (PoB's limit 2: the row holds two swarms' hits)
    assert models.swarm_breaks([row], [_swarm(limit=2)], None, {}, NEAR)[0][1] == pytest.approx(5 * 1.43 * 127)


def test_out_of_reach_breaks_nothing(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rate, how = models.swarm_breaks([ROW], [_swarm()], None, {}, {"enemyDistance": 200})[0][1:]
    assert rate == 0 and "beyond" in how


def test_none_under_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.swarm_breaks([ROW], [_swarm()], None, {}) == []


def test_the_table_is_pobs_1_0_data():
    path = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27335028" / "Data" / "Skills" / "minion.lua"
    if not path.exists():
        pytest.skip("no 1.0 overlay")
    text = path.read_text(encoding="utf-8")
    block = text[text.index('skills["RavenousSwarmAttack"]'):]
    block = block[:block.index("\nskills[")]
    assert '"apply_X_armour_break_on_hit"' in block
    import re
    values = [int(m.group(2)) for m in re.finditer(r"\[(\d+)\] = \{ (\d+), statInterpolation", block)]
    assert tuple(values) == models.SWARM_BREAK_10


def test_beast_break_others_adds_the_swarms(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    from types import SimpleNamespace

    class B:
        monster_skill_index = None

        def call(self, name, **kw):
            if name == "groups":
                return {"groups": [{"index": 2, "skills": [{"name": "Ravenous Swarm", "id": None}]}]}
            if name == "getConfig":
                return {"input": {"enemyDistance": 10}}
            if name == "useRates":
                return {"rates": [{"minion": {"AverageHit": 45.0}}]}
            raise AssertionError(name)

    me = SimpleNamespace(build=B(), live_beast_entries=lambda kind: [],
                         _minion_inputs=lambda: ([_swarm()], None, {}))
    got = conditions.Conditions.beast_break_others(me, {"_side_minion_rows": [ROW]})
    assert [g[0] for g in got] == ["Ravenous Swarm's swarms"] and got[0][1] == pytest.approx(5 * 1.43 * 127)
