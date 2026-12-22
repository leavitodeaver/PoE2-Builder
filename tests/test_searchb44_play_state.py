"""SEARCHB44: a delivered build's play (press rates, boss distance ...) is carried in its PoB code's Notes and read back.
Before: run1fixed's three delivered builds (93,988 / 93,916 / 93,390) settled to 77,626 / 78,402 / 76,833 from their codes
(SEARCHB42), as the code held neither Archon of Chayula's press rate nor the 2 m stance; with both put back seed 1 reads
94,438.5, the finish's own in-memory re-settle to the digit (POE2T36731)."""
from __future__ import annotations

import inspect
import json
from types import SimpleNamespace

import pytest

from builder.pob import codes
from builder.search import inner, models, play_state

XML = "<PathOfBuilding2><Notes>my &amp; notes\nline 2</Notes><Build/>\n</PathOfBuilding2>"


class Search:
    """A stand-in: press_candidates knows `rows`; press_sync keeps the choices with a row (or a bookkeeping key), as inner's."""

    def __init__(self, rows=("Archon of Chayula",), press=None):
        self.build = SimpleNamespace(objective=SimpleNamespace(press_choices=dict(press or {})), ledger_pin=None)
        self.conditions = SimpleNamespace(distance=None, stationary_off=None, moving=False)
        self.press_rows, self.rows = {}, rows

    def press_candidates(self):
        return {n: {"speed": 1.0} for n in self.rows}

    def press_sync(self):
        o = self.build.objective
        o.press_choices = {k: v for k, v in o.press_choices.items() if k in self.press_rows or k.startswith("_")}


def delivered():
    s = Search(press={"Archon of Chayula": 0.25, models.BYPASS_CUT: 0.5})
    s.conditions.distance = (2.0, "close range")
    s.conditions.moving, s.conditions.stationary_off = True, "moving scored better"
    o = s.build.objective
    o.moving_scales, o.moving_main = {(3, "Sandblast"): 0.8}, 0.9
    o.curse_lapse, o.roll_pace, o.remnant_skip, o.communion_feed = {"Despair"}, 1.5, True, True
    s.build.ledger_pin = "main"
    return s


def test_every_choice_goes_through_the_code_and_back():
    play = play_state.read(delivered())
    assert json.loads(json.dumps(play)) == play
    code = codes.encode(play_state.write(XML, play))
    back = play_state.of_xml(codes.decode(code))
    assert back == play
    fresh = Search()
    assert play_state.put(fresh, back) == []
    assert play_state.read(fresh) == play  # (nothing lost, nothing added)
    assert fresh.conditions.distance[0] == 2.0


def test_the_choices_search_state_carries_are_all_here():
    """Search.state carries the play between tasks; a play flag added there must reach the code too."""
    src = inspect.getsource(inner.Search.state)
    for key in ("curse_lapse", "moving_scales", "moving_main", "remnant_skip", "communion_feed", "press_choices"):
        assert f'"{key}"' in src
    play = play_state.read(delivered())
    assert set(play) == {"distance", "press", "stationary_off", "moving", "moving_scales", "moving_main", "curse_lapse",
                         "roll_pace", "remnant_skip", "communion_feed", "ledger_pin"}


def test_a_natural_distance_is_said_and_resets_a_stale_one():
    play = play_state.read(Search())
    assert play == {"distance": None}
    other = delivered()
    play_state.put(other, play)
    assert play_state.read(other) == play  # (the loaded play replaces what was there, press rates too)


def test_a_press_the_build_cannot_make_is_dropped_and_named():
    s = Search(rows=("Sandblast",))
    assert play_state.put(s, {"distance": 2.0, "press": {"Archon of Chayula": 0.25, "Sandblast": 0.05}}) == ["Archon of Chayula"]
    assert s.build.objective.press_choices == {"Sandblast": 0.05}


def test_no_line_changes_nothing():
    s = delivered()
    before = play_state.read(s)
    for xml in (None, "", XML, "<PathOfBuilding2><Notes/></PathOfBuilding2>"):
        assert play_state.of_xml(xml) is None and play_state.put(s, play_state.of_xml(xml)) == []
    assert play_state.read(s) == before
    assert play_state.without(XML) == XML


def test_the_notes_are_kept_and_an_older_line_is_replaced():
    first = play_state.write(XML, {"distance": 2.0, "press": {"A": 1.0}})
    second = play_state.write(first, {"distance": None})
    assert second.count("play data for the builder") == 1 and play_state.of_xml(second) == {"distance": None}
    assert "my &amp; notes\nline 2" in second and "<Build/>" in second
    noted = codes.with_note(first, "another note")
    assert play_state.of_xml(noted) == {"distance": 2.0, "press": {"A": 1.0}}
    assert "another note" in play_state.without(noted) and "my &amp; notes" in play_state.without(noted)
    empty = play_state.write("<PathOfBuilding2>\n</PathOfBuilding2>", {"distance": 5.0})
    assert play_state.of_xml(empty) == {"distance": 5.0}


def test_a_broken_line_loads_as_no_line():
    bad = play_state.write(XML, {"distance": 2.0}).replace("2.0}", "2.0,}")
    assert play_state.of_xml(bad) is None


def test_the_words_say_what_the_player_does():
    text = play_state.words({"distance": 2.0, "press": {"Archon of Chayula": 0.25, models.BYPASS_CUT: 0.5, "Fireball@3": 1.0}})
    assert text == ("stand 2 m from the boss; press Archon of Chayula when it is ready, up to 0.25 times a second; "
                    "press Fireball when it is ready, up to 1 times a second.")


def test_the_switch_writes_and_reads_nothing(monkeypatch):
    written = play_state.write(XML, {"distance": 2.0})
    monkeypatch.setattr(play_state, "CODE_PLAY", False)
    assert play_state.write(XML, {"distance": 2.0}) == XML and play_state.of_xml(written) is None


def test_apply_press_choices_puts_the_whole_play_on_before_it_settles():
    s = Search()
    calls = []
    s.settle = lambda: calls.append(s.conditions.distance) or False
    s.weigh_life = s.weigh_uptimes = lambda: None
    s.gems = SimpleNamespace(refresh_infused=lambda: False)
    dropped = inner.apply_press_choices(s, {"Archon of Chayula": 0.25, "Gone": 1.0}, {"distance": 2.0, "press": {"Gone": 1.0}})
    assert dropped == ["Gone"] and calls[0][0] == 2.0 and s.build.objective.press_choices == {"Archon of Chayula": 0.25}


@pytest.mark.parametrize("function, before, after", [
    (inner.finalize_task, "play_state.write(xml, play_state.read(search))", "code = codes.encode(xml)"),
    (inner.Search.setup_seed, "play_state.put(self, play)", "self.gems.choose_active_skill()"),
    (inner.fresh_score, "fresh.press_round(", "play_state.of_xml(xml)"),
])
def test_each_reload_path_reads_it(function, before, after):
    src = inspect.getsource(function)
    assert 0 < src.index(before) < src.index(after)


def test_gate4_scores_a_delivered_code_as_it_was_played():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
    import gate4

    src = inspect.getsource(gate4.fair_reference)
    assert src.index("play_state.put(search, play_state.of_xml(xml))") < src.index("_score_finished(search)")


def test_an_older_results_code_gets_the_choices_the_result_kept():
    old = {"code": codes.encode(XML), "press_choices": {"Archon of Chayula": 0.25},
           "conditions": [{"var": "conditionMoving", "value": True}, {"var": "enemyDistance", "value": 20}]}
    code = play_state.code_of(old)
    assert play_state.of_xml(codes.decode(code)) == {"distance": 2.0, "press": {"Archon of Chayula": 0.25}}
    assert play_state.code_of({**old, "code": code, "press_choices": {}}) == code  # (its own line is never overwritten)
    assert play_state.code_of({"code": "NOT READ"}) == "NOT READ"  # (before FINALIZE5: nothing known, loads as before)
    assert play_state.code_of({"code": "NOT READ", "press_choices": {"A": 1.0}}) == "NOT READ"
