"""(MECHR56 row 1) The pressable halves of Persistent gems: buttons and press time (builder/search/persist_press.py)."""

import pytest

from builder.request import constraints
from builder.search import models, persist_press, r10_mechc2
from builder.preview import master_at_arms


class _Build:
    pass


def test_dreamers_wrath_is_one_press_a_fight():
    rate, share, how, row = persist_press.dreamers_wrath_press(1000.0, 1000.0, 20, 0.4, 80.0, "pool / DPS")
    assert rate == pytest.approx(1 / 80)
    assert share == pytest.approx(0.4 / 80)
    assert "one 0.40 s press a fight" in how and "pool / DPS" in how
    # the indicator row: 1000 Decay a second / 1076 at level 20
    assert "1076 Decay at gem level 20" in row and "0.482 presses a second" in row


def test_dreamers_wrath_no_press_without_explosions_or_fight():
    assert persist_press.dreamers_wrath_press(0.0, 0.0, 20, 0.4, 80.0)[:2] == (0.0, 0.0)
    rate, share, how, _row = persist_press.dreamers_wrath_press(500.0, 500.0, 20, 0.4, 0.0)
    assert (rate, share) == (0.0, 0.0) and "no fight length" in how


def test_indicator_table_is_the_gem_data():
    assert len(persist_press.DREAMERS_WRATH_INDICATOR) == 40  # (MECHR66: levels 21-40 too)
    assert persist_press.DREAMERS_WRATH_INDICATOR[19] == 1076
    assert persist_press.DREAMERS_WRATH_INDICATOR[0] == 41 and persist_press.DREAMERS_WRATH_INDICATOR[14] == 580


def test_recorded_presses_are_buttons_on_the_one_list():
    build = _Build()
    persist_press.reset(build)
    persist_press.record(build, persist_press.DREAMERS_WRATH, 0.0125, "once a fight")
    persist_press.record(build, persist_press.BLOOD_RESERVOIR, 0.0, "none")  # (no rate: no button)
    assert persist_press.buttons(build) == ["Dreamer's Wrath"]
    assert persist_press.buttons in master_at_arms.BUTTON_PROVIDERS
    assert "Dreamer's Wrath" in master_at_arms.granted_buttons(build)
    persist_press.reset(build)
    assert persist_press.buttons(build) == []


def test_player_buttons_count_the_granted_press():
    facts = {"skillGroups": [], "grantedButtons": ["Dreamer's Wrath"]}
    assert constraints.player_buttons(facts) == ["Dreamer's Wrath"]


def test_time_mods_player_main_and_minion_main():
    main = models.Skill(name="Cyclone")
    mods = persist_press.time_mods(main, 0.005, "Dreamer's Wrath presses")
    assert len(mods) == 1 and mods[0]["value"] == pytest.approx(-0.5)
    assert mods[0][models.PLAYER_TIME_KEY] == "Dreamer's Wrath presses"
    assert persist_press.time_mods(main, 0.0, "x") == []
    minion = models.Skill(name="Raise Zombie", summon={"limit": 3})
    marker = persist_press.time_mods(minion, 0.01, "Blood Reservoir presses")
    assert marker and marker[0]["value"] == 0.0 and marker[0][models.PLAYER_TIME_SHARE] == pytest.approx(0.01)


@pytest.mark.parametrize("name", ["War Banner", "Defiance Banner", "Dread Banner"])
def test_banners_are_buttons(name):
    gem = {"name": name, "support": False, "skillTypes": ["Persistent", "Buff", "Banner", "HasReservation"]}
    assert constraints.presses(gem)


def test_other_persistent_gems_stay_free():
    for name in ("Blink", "Projected Mirage", "Wind Dancer"):
        assert not constraints.presses({"name": name, "support": False, "skillTypes": ["Persistent", "Buff"]})


def test_blood_reservoir_note_carries_its_presses(monkeypatch):
    monkeypatch.setattr(r10_mechc2.rules10, "on", lambda: True)
    dps, notes = r10_mechc2.blood_reservoir_model(True, 2000.0, 0.0, char_level=90)
    assert dps > 0
    cap = r10_mechc2.blood_reservoir_cap(20)
    active = r10_mechc2.BLOOD_RESERVOIR_SECONDS_10 * (1 + r10_mechc2.BLOOD_RESERVOIR_MORE_DURATION_10 / 100)
    cycle = max(cap / (r10_mechc2.BLOOD_RESERVOIR_STORE_10 * 2000.0), active, r10_mechc2.BLOOD_RESERVOIR_COOLDOWN_10)
    assert notes[0]["presses"] == pytest.approx(1 / cycle)


def test_switch_off_records_nothing(monkeypatch):
    monkeypatch.setattr(persist_press, "PERSIST_PRESS", False)
    build = _Build()
    persist_press.reset(build)
    persist_press.record(build, persist_press.DREAMERS_WRATH, 1.0, "x")
    assert persist_press.buttons(build) == []
    assert persist_press.dreamers_wrath_press(1000.0, 1000.0, 20, 0.4, 80.0)[0] == 0.0
