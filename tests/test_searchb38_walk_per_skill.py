"""SEARCHB38 (REFBUILD1's POE2T35207 on THE USER's build, an OVERCOUNT): walking while using skills is one PoB box
(conditionMoving) for the whole build, so a skill that can't be used while moving (Tear Through Reality: no
UsableWhileMoving type, no can_perform_skill_while_moving) got every "while moving" line. With the walking choice made, such
a skill's Full DPS entries (its ailments included) are read standing; triggered skills and skills usable while moving keep
the walking reading. Pure: stand-ins, no PoB."""
from __future__ import annotations

import types

import pytest

from builder.search import inner, objective as objective_mod
from builder.search.objective import Objective


def _objective(**kw):
    o = object.__new__(Objective)
    o.entry_scales, o.press_scales, o.cull_scale = {}, {}, 1.0
    o.base_full, o.extra, o.added_dps, o.life_factor, o.uptime_factor, o.whole_scales = False, False, 0.0, 1.0, 1.0, {}
    o.main_entry, o.main_dot_reach = None, None
    o.moving_scales, o.moving_main = {}, 1.0
    for k, v in kw.items():
        setattr(o, k, v)
    return o


ENTRIES_WALK = [{"name": "Tear Through Reality", "dps": 9756.0, "count": 1},
                {"name": "Best Ignite DPS", "source": "Tear Through Reality", "dps": 63323.0, "count": 1},
                {"name": "Chayula's Will", "dps": 25956.0, "count": 1},
                {"name": "Mystery Thing", "dps": 100.0, "count": 1}]
ENTRIES_STAND = [{"name": "Tear Through Reality", "dps": 7828.0, "count": 1},
                 {"name": "Best Ignite DPS", "source": "Tear Through Reality", "dps": 36263.0, "count": 1},
                 {"name": "Chayula's Will", "dps": 20976.0, "count": 1},
                 {"name": "Mystery Thing", "dps": 80.0, "count": 1}]


def test_rescaled_puts_each_held_entry_back_by_name_and_source():
    o = _objective(moving_scales={("Best Ignite DPS", "Tear Through Reality"): 0.5})
    stats = {"SkillDPS": ENTRIES_WALK}
    assert o.rescaled(stats) == pytest.approx(-63323.0 * 0.5)
    # (another skill's Ignite entry of the same name isn't touched)
    other = {"SkillDPS": [{"name": "Best Ignite DPS", "source": "Flame Wall", "dps": 1000.0, "count": 1}]}
    assert o.rescaled(other) == 0.0


def test_the_main_skill_score_takes_the_main_s_standing_share():
    stats = {"CombinedDPS": 1000.0}
    o = _objective()
    base = o.dps(stats)
    o.moving_main = 0.7
    assert o.dps(stats) == pytest.approx(base * 0.7)


class _Build:
    def __init__(self, stats, active):
        self.stats, self._active = stats, active
        self.objective = _objective(main_entry="Tear Through Reality", base_full=True)
        self.objective.score = lambda stats: 1.0 + self.objective.rescaled(stats)
        self.score = 0.0

    def call(self, name, **kw):
        assert name == "activeSkills"
        return {"skills": self._active}


def _search(monkeypatch, types_of):
    from builder.search import context

    monkeypatch.setattr(context, "skill_types_of", lambda ctx, name: types_of.get(name, []))
    build = _Build({"SkillDPS": ENTRIES_WALK, "CombinedDPS": 73079.0},
                   [{"name": "Tear Through Reality", "triggered": False},
                    {"name": "Chayula's Will", "triggered": True}])
    return types.SimpleNamespace(build=build, ctx=None)


def test_a_skill_that_cant_move_is_read_standing_and_a_triggered_one_walking(monkeypatch):
    s = _search(monkeypatch, {"Tear Through Reality": ["Attack", "Melee"], "Chayula's Will": ["Attack"]})
    held = inner.Search.walk_held(s, {"SkillDPS": ENTRIES_STAND, "CombinedDPS": 44091.0})
    scales = s.build.objective.moving_scales
    assert scales[("Tear Through Reality", None)] == pytest.approx(7828 / 9756)
    assert scales[("Best Ignite DPS", "Tear Through Reality")] == pytest.approx(36263 / 63323)
    assert ("Chayula's Will", None) not in scales  # (triggered: it hits while you walk)
    assert scales[("Mystery Thing", None)] == pytest.approx(0.8)  # (can't tell: the lower reading)
    assert s.build.objective.moving_main == pytest.approx(44091 / 73079)
    assert "Tear Through Reality" in held
    # the score read again: the walking reading less TTR's moving gain
    full = sum(e["dps"] for e in ENTRIES_WALK) + s.build.objective.rescaled(s.build.stats)
    assert full == pytest.approx(7828 + 36263 + 25956 + 80)


def test_a_skill_usable_while_moving_keeps_the_walking_reading(monkeypatch):
    s = _search(monkeypatch, {"Tear Through Reality": ["Attack", "UsableWhileMoving"], "Chayula's Will": ["Attack"],
                              "Mystery Thing": ["Spell", "UsableWhileMoving"]})
    inner.Search.walk_held(s, {"SkillDPS": ENTRIES_STAND, "CombinedDPS": 44091.0})
    assert s.build.objective.moving_scales == {} and s.build.objective.moving_main == 1.0


def test_a_walking_loss_on_a_skill_that_cant_move_is_given_back_too(monkeypatch):
    s = _search(monkeypatch, {"Tear Through Reality": ["Attack"], "Chayula's Will": ["Attack"],
                              "Mystery Thing": ["Spell", "UsableWhileMoving"]})
    stand = [dict(e) for e in ENTRIES_STAND]
    stand[0]["dps"] = 12000.0  # (a "while moving" drawback: standing reads higher)
    inner.Search.walk_held(s, {"SkillDPS": stand, "CombinedDPS": 1.0})
    assert s.build.objective.moving_scales[("Tear Through Reality", None)] == pytest.approx(12000 / 9756)


def test_the_switch_is_on_by_default():
    assert inner.WALK_PER_SKILL is True


def test_the_scales_travel_with_the_line_s_state():
    o = _objective(moving_scales={("Best Ignite DPS", "Tear Through Reality"): 0.57}, moving_main=0.6)
    saved = [[k[0], k[1], v] for k, v in o.moving_scales.items()]
    import json

    back = {(k[0], k[1]): float(k[2]) for k in json.loads(json.dumps(saved))}
    assert back == o.moving_scales
    src = open(inner.__file__, encoding="utf-8").read()
    assert '"moving_scales": [[k[0], k[1], v]' in src and 'state.get("moving_scales")' in src
