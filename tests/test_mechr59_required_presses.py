"""MECHR59 (TRAIN189A's FIX REQUEST, 21 Dec; an OVERCOUNT): MAINRULE2 puts every REQUIRED skill's group in Full DPS, so
Search.upkeep_candidates left a required Convalescence to press_model, whose rated active is the Persistent half (no use
speed): its press was charged by neither. A pressed Full DPS group is press_model's only when the active it rates has a
use speed. Pure, no PoB."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

import builder.search.inner as inner
from builder.search import conditions, models, persist_press

NAME = "Convalescence"
# (real PoB POE2T36036, MECHR53: the pressable half's useRates row)
PRESS = {"index": 2, "active": 2, "name": NAME, "skillId": "ConvalescenceActivePlayer", "speed": 1.29, "castRate": 1.29,
         "cooldown": 30.03, "duration": 4.455, "cooldownWaitsBuff": True, "repeats": 1}
SELECTED = {"index": 2, "active": 1, "name": NAME, "speed": 0}  # (the Persistent half)
HALVES = [{"name": NAME, "id": "ConvalescencePlayer"}, {"name": NAME, "id": "ConvalescenceActivePlayer"}]


def _search(monkeypatch, full: bool, selected: int = 1, rated: dict | None = None, skills=HALVES):
    groups = [{"index": 1, "main": True, "gems": [{"name": "Spark"}]},
              {"index": 2, "mainActiveSkill": selected, "fullDPS": full, "gems": [{"name": NAME}], "skills": skills}]
    calls = []

    def call(name, **kw):
        if name == "groups":
            return {"mainSocketGroup": 1, "groups": groups}
        if name == "activeSkills":  # (MECHR64: press_places asks which of two skills of one name is triggered: neither)
            return {"skills": []}
        calls.append(kw)
        actives = kw.get("actives") or [selected] * len(kw["indices"])
        return {"rates": [dict(PRESS if a == 2 else SELECTED) for a in actives]}

    search = object.__new__(inner.Search)
    search.build = SimpleNamespace(call=call, objective=SimpleNamespace(), press_actives=rated or {},
                                   ctx=SimpleNamespace(gems={}, any_gems={}, all_gems={}))
    search.gems = SimpleNamespace(buttons=lambda: [NAME])
    monkeypatch.setattr(inner, "upkeep_charged_elsewhere", lambda: set())
    monkeypatch.setattr(inner, "pressed_group", lambda group, gems, granted=None: bool(group.get("fullDPS")))
    return search, calls


@pytest.mark.parametrize("full", [True, False])
def test_its_press_is_a_candidate_required_or_not(monkeypatch, full):
    """`full`: a required skill's group (MAINRULE2: in Full DPS); else one the search or the player added."""
    search, _ = _search(monkeypatch, full)
    assert search.upkeep_candidates()[NAME]["skillId"] == "ConvalescenceActivePlayer"


@pytest.mark.parametrize("selected, rated", [(2, {}), (1, {2: 2})])
def test_a_press_the_press_model_rates_is_not_charged_twice(monkeypatch, selected, rated):
    """The press half selected (or the one rate_presses rated, build.press_actives): press_model charges it."""
    search, _ = _search(monkeypatch, True, selected, rated)
    assert search.upkeep_candidates() == {}


def test_a_full_dps_group_with_no_such_press_costs_no_extra_call(monkeypatch):
    search, calls = _search(monkeypatch, True, skills=[{"name": NAME, "id": "ConvalescencePlayer"}])
    assert search.upkeep_candidates() == {} and calls == []


def test_the_switch_reads_as_before(monkeypatch):
    monkeypatch.setattr(inner, "UPKEEP_HIT_GATED", False)
    search, _ = _search(monkeypatch, True)
    assert search.upkeep_candidates() == {}


# --- Demon Form's entry (models.FORM_STINT): the two places that charge it read the stint -------------------------------

FORM = {"index": 4, "name": "Demon Form", "speed": 1 / 16.27, "castRate": 0.8073, "cooldown": 16.27, "repeats": 1}


def _formed(stint: float, dps: float = 0.0):
    return SimpleNamespace(**{models.FORM_WAITS: {"Demon Form": stint}},
                           objective=SimpleNamespace(dps=lambda stats: dps), stats={"x": 1.0}, ctx=None)


def test_the_entry_is_charged_once_a_cooldown_plus_stint():
    row = models.form_rows(_formed(5.2), [dict(FORM)])[0]
    each = 1 / (16.27 + 5.2)
    assert models.press_group_rate(row)[0] == pytest.approx(each)  # (press_model: a required Demon Form)
    uses, _, seconds = inner.upkeep_use(row)  # (Search.upkeep_round: one that isn't in Full DPS)
    assert uses == pytest.approx(each) and seconds == pytest.approx(1 / 0.8073)
    # (the use-rate readers add the stint once, not a second time on a row that holds it)
    choices = models.PressChoices({}, waits={"Demon Form": 5.2})
    assert conditions.skill_use_rate(row, choices)[0] == pytest.approx(conditions.skill_use_rate(dict(FORM), choices)[0])


def test_a_form_kept_all_fight_is_entered_once(monkeypatch):
    from builder.search import fight_ramp

    monkeypatch.setattr(fight_ramp, "real_fight", lambda build: (120.0, "a 120 s fight"))
    row = models.form_rows(_formed(math.inf), [dict(FORM)])[0]
    assert models.press_group_rate(row)[0] * 120.0 == pytest.approx(1.0)
    monkeypatch.setattr(fight_ramp, "real_fight", lambda build: (0.0, "no DPS"))
    row = models.form_rows(_formed(math.inf), [dict(FORM)])[0]
    assert models.press_group_rate(row)[0] == pytest.approx(0.0, abs=1e-6)


def test_other_rows_and_the_switch_are_untouched(monkeypatch):
    other = dict(FORM, name="Frost Bomb")
    assert models.form_rows(_formed(5.2), [dict(other)]) == [other]
    monkeypatch.setattr(models, "FORM_WAIT", False)
    assert models.form_rows(_formed(5.2), [dict(FORM)]) == [FORM]


# --- a Banner's placing (persist_press.placing_active): the press is the placing's, whichever half is selected ----------

BANNER = [{"id": "WarBannerPlayer", "name": "War Banner"}, {"id": "WarBannerReservationPlayer", "name": "War Banner"}]


@pytest.mark.parametrize("selected, want", [(2, 1), (1, None), (None, None)])
def test_a_banners_press_is_its_placing(selected, want):
    assert persist_press.placing_active({"mainActiveSkill": selected, "skills": BANNER}) == want


@pytest.mark.parametrize("selected, want", [(1, None), (2, None), (3, 2), (4, None)])
def test_another_skill_selected_beside_a_banner_keeps_its_own_row(selected, want):
    """(TRAIN189, AUDIT107 A67-521) a group of another skill and a Banner: with the other one selected the group's press
    is that skill's, so placing_active gives None (it gave the Banner's placing); 4: past the list, no such skill."""
    group = {"mainActiveSkill": selected, "skills": [{"id": "BoneshatterPlayer", "name": "Boneshatter"}, *BANNER]}
    assert persist_press.placing_active(group) == want


def test_other_groups_have_no_placing(monkeypatch):
    assert persist_press.placing_active({"mainActiveSkill": 2, "skills": HALVES}) is None
    assert persist_press.placing_active(None) is None
    monkeypatch.setattr(persist_press, "PERSIST_PRESS", False)
    assert persist_press.placing_active({"mainActiveSkill": 2, "skills": BANNER}) is None


def test_the_press_candidates_rate_the_placing(monkeypatch):
    """The reservation half (no cooldown or duration) was offered at the search's free rates: 0.25/s of 1.49 s each, 37%
    of the fight for a 10 s Banner (real PoB POE2T36703)."""
    groups = [{"index": 1, "main": True, "gems": [{"name": "Boneshatter"}]},
              {"index": 3, "mainActiveSkill": 2, "gems": [{"name": "War Banner"}], "skills": BANNER}]
    asked = []

    def call(name, **kw):
        if name == "groups":
            return {"mainSocketGroup": 1, "groups": groups}
        asked.append(kw)
        half = (kw.get("actives") or [2])[0]
        return {"rates": [{"index": 3, "name": "War Banner", "speed": 1.34 if half == 1 else 0.67,
                           "duration": 10.03 if half == 1 else None}]}

    search = object.__new__(inner.Search)
    search.build = SimpleNamespace(call=call)
    search.gems = SimpleNamespace(buttons=lambda: ["War Banner"])
    found = search.press_candidates()
    assert asked == [{"indices": [3], "actives": [1]}]
    assert found["War Banner"]["speed"] == 1.34 and found["War Banner"]["duration"] == 10.03
    groups[1]["mainActiveSkill"] = 1  # (the placing selected: PoB's own row, no extra argument)
    asked.clear()
    search.press_candidates()
    assert asked == [{"indices": [3]}]
