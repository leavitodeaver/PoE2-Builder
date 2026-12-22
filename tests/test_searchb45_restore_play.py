"""SEARCHB45: a restore puts back the state's OWN play and condition record, not the rejected trial's. THE USER's build
(POE2T36735): a finish step stopped inside its 5 m distance trial; the 2 m build came back with "the boss 5 m away, outside
your Presence" and without what Withered holds while the Archon is down (8 stacks), so the next weighing measured the whole
box off: x0.9218 for x0.9914, and the finish delivered the lower reading."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, inner
from builder.search.conditions import Conditions
from builder.search.inner import Search

WITHERED = "multiplierWitheredStackCount"


def conds(config, active=None, distance=None):
    build = SimpleNamespace(call=lambda method, **kw: {"input": dict(config)})
    return SimpleNamespace(build=build, active=dict(active or {}), distance=distance, main_types={"Spell", "Projectile"},
                           main_skill="Spark", nova_reach=(None, ""), uptimes={}, moving=True, stationary_off=None)


def search_of(c, **objective):
    ob = SimpleNamespace(**{k: None for k in Search.SCORING_FIELDS}, **objective)
    return SimpleNamespace(build=SimpleNamespace(objective=ob), assumptions=SimpleNamespace(**{k: None for k in Search.ASSUMPTION_FIELDS}),
                           conditions=c, uptime_cache={}, uptime_floor={}, uptime_rows=[], play_notes={}, press_rows={}, upkeep_rows={},
                           SCORING_FIELDS=Search.SCORING_FIELDS, ASSUMPTION_FIELDS=Search.ASSUMPTION_FIELDS, BUILD_FIELDS=Search.BUILD_FIELDS)


NEAR = {WITHERED: {"label": "Withered", "value": 9.0, "off": 8.0, "evidence": "Withering Presence: the boss in your Presence"}}


def test_sync_keeps_what_the_box_holds_while_the_effect_is_off():
    c = conds({WITHERED: 9}, NEAR)
    Conditions.sync(c)
    assert c.active[WITHERED]["off"] == 8.0 and c.active[WITHERED]["value"] == 9


def test_sync_drops_an_off_value_that_belongs_to_another_value():
    c = conds({WITHERED: 4}, NEAR)
    Conditions.sync(c)
    assert "off" not in c.active[WITHERED]


def test_a_restore_after_a_stopped_distance_trial_reads_the_restored_state():
    c = conds({WITHERED: 9, "enemyDistance": 20}, NEAR, distance=(2.0, "close range"))
    s = search_of(c, moving_scales={("Sword Slash", None): 0.8}, moving_main=0.7, curse_lapse={"Despair"}, roll_pace=1.5,
                  remnant_skip=True, communion_feed=False)
    saved = Search._scoring_state(s)
    # the trial: the natural 5 m, walking off, other scales, and a stop before anything is put back
    c.distance, c.moving, c.stationary_off = None, False, "trial"
    c.active = {WITHERED: {"label": "Withered", "value": 9, "evidence": "not counted: Withering Presence (the boss 5 m away)"}}
    ob = s.build.objective
    ob.moving_scales, ob.moving_main, ob.curse_lapse, ob.roll_pace, ob.remnant_skip = {}, 1.0, set(), None, False
    Search._put_scoring_state(s, saved)
    Conditions.sync(c)  # (Build.restore's after_load hook)
    assert c.active[WITHERED] == {"label": next(x.label for x in conditions.CONDITIONS if x.var == WITHERED), "value": 9,
                                  "off": 8.0, "evidence": NEAR[WITHERED]["evidence"]}
    assert c.distance == (2.0, "close range") and c.moving is True and c.stationary_off is None
    assert ob.moving_scales == {("Sword Slash", None): 0.8} and ob.moving_main == 0.7 and ob.curse_lapse == {"Despair"}
    assert ob.roll_pace == 1.5 and ob.remnant_skip is True


def test_a_field_the_state_never_had_is_dropped():
    c = conds({})
    s = search_of(c, moving_scales={}, moving_main=1.0)
    saved = Search._scoring_state(s)
    s.build.objective.roll_pace, c.freeze_share = 1.0, 0.2
    Search._put_scoring_state(s, saved)
    assert not hasattr(s.build.objective, "roll_pace") and not hasattr(c, "freeze_share")


def test_the_saved_record_is_a_copy():
    c = conds({WITHERED: 9}, NEAR)
    s = search_of(c, moving_scales={}, moving_main=1.0)
    saved = Search._scoring_state(s)
    c.active[WITHERED]["off"] = 0.0
    Search._put_scoring_state(s, saved)
    assert c.active[WITHERED]["off"] == 8.0
    c.active[WITHERED]["off"] = 1.0
    assert saved["conditions"]["active"][WITHERED]["off"] == 8.0


@pytest.mark.parametrize("name", ["distance", "press", "stationary_off", "moving", "moving_scales", "moving_main",
                                  "curse_lapse", "roll_pace", "remnant_skip", "communion_feed", "ledger_pin"])
def test_every_play_choice_the_code_carries_is_restored_too(name):
    """play_state.read's list and the snapshot's stay one list."""
    where = {"press": "press_choices"}.get(name, name)
    assert where in (*Search.PLAY_FIELDS, *Search.CONDITION_FIELDS, *Search.SCORING_FIELDS, *Search.BUILD_FIELDS)


def test_the_switch_leaves_a_restore_as_it_was(monkeypatch):
    monkeypatch.setattr(inner, "CARRY_PLAY", False)
    c = conds({WITHERED: 9}, NEAR)
    s = search_of(c, moving_scales={("A", None): 0.5}, moving_main=0.5)
    saved = Search._scoring_state(s)
    s.build.objective.moving_scales = {}
    Search._put_scoring_state(s, saved)
    assert saved["play"] is None and s.build.objective.moving_scales == {}


class Arm:
    """A search whose DPS reaches its fixed point over a few settles: `readings` per arm, one per settle."""

    def __init__(self, readings, settles=1):
        self.readings, self.n, self.distance_settles = list(readings), 0, settles
        self.build = SimpleNamespace(stats={}, objective=SimpleNamespace(dps=lambda stats: self.now))
        self.now = 0.0

    def settle(self):
        self.now = self.readings[min(self.n, len(self.readings) - 1)]
        self.n += 1
        return self.n < len(self.readings)


def test_an_arm_is_read_at_rest_not_after_one_settle():
    # THE USER's build standing (POE2T36741): 106,992 after one settle, then 114,338 / 114,257 / 114,350
    a = Arm([106_991.8, 114_338.1, 114_257.3, 114_350.2, 114_299.8], settles=inner.DISTANCE_SETTLES)
    Search.settle_arm(a)
    assert a.now == 114_257.3 and a.n == 3  # (moved by under 0.1%: at rest, no more settles)
    b = Arm([168_789.0, 155_423.0, 155_406.0, 155_387.0])
    Search.settle_arm(b)
    assert b.now == 155_423.0 and b.n == 2  # (mid-search: two)


def test_an_arm_at_rest_costs_one_settle():
    a = Arm([100.0], settles=4)
    Search.settle_arm(a)
    assert a.n == 1
