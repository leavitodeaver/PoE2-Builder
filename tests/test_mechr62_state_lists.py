"""MECHR62 (AUDIT108 A67-535 / 539, and the class behind them): what a trial, a restore, a line's state, the code and a
re-score must carry was listed by hand in each of those places, so a new field was missing from some of them. Now a
restore carries everything but a short list, the player's choices are one table (play_state.FIELDS) that all of those read,
and an attribute nobody has classed fails here."""
from __future__ import annotations

import copy
import inspect
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.pob import codes
from builder.search import inner, play_state
from builder.search.inner import Search

SEARCH = Path(inner.__file__).resolve().parent
XML = "<PathOfBuilding2><Notes>mine</Notes><Build/>\n</PathOfBuilding2>"
CHOICES = {  # one value beside its default for each of play_state.FIELDS
    "moving_scales": {("Sword Slash", None): 0.8}, "moving_main": 0.7, "curse_lapse": {"Despair"}, "roll_pace": 1.5,
    "remnant_skip": True, "communion_feed": True, "remnant_press": {"Living Bomb": 0.25, "Snap": 0.0},
    "raised_taps": False, "barrier_parry": True, "pool_keep": True, "free_drink": True}


LOOPS = {("inner.py", "k"), ("play_state.py", "name")}  # (a restore's and put_fields' loops over the lists themselves)


def written_on_the_objective() -> dict[str, str]:
    """{attribute: where} written on an objective anywhere in builder/search: `objective.x = ...`, a tuple of them,
    `objective.x[...] = ...`, setattr(objective, "x" or CONSTANT or a variable holding one, ...), and self.x in
    objective.py's class. A name it can't work out comes back with a "?", so it fails the test too."""
    texts = {p.name: p.read_text("utf-8") for p in SEARCH.glob("*.py")}
    names: dict[str, set[str]] = {}
    for text in texts.values():
        for name, value in re.findall(r"^([A-Z][A-Z0-9_]+) = \"(\w+)\"", text, re.M):
            names.setdefault(name, set()).add(value)
    target = re.compile(r"\b(?:objective|ob)\.(\w+)(?:\[[^\]=]*\])?\s*(?:[-+*/|&]?=(?!=)|:[^=()]*=(?!=)|,(?=[^()]*[^=!<>()]=(?!=)))")
    setter = re.compile(r"setattr\((?:[\w.]+\.)?(?:objective|ob), (?:\"(\w+)\"|(?:\w+\.)*([A-Z][A-Z0-9_]+)|([a-z]\w*)),")

    def through(file: str, lines: list[str], at: int, variable: str) -> list[str]:
        """What `variable` holds in setattr(objective, variable, ...): the constants its last assignment above names."""
        if (file, variable) in LOOPS:
            return []
        for line in reversed(lines[max(0, at - 80):at]):
            if m := re.match(rf"\s*(?:\w+, )*{variable}(?:, \w+)* = (.+)", line):
                return sorted({n for c in re.findall(r"\b[A-Z][A-Z0-9_]+\b", m.group(1)) for n in names.get(c, ())}
                              or set(re.findall(r'"(\w+)"', m.group(1)))) or [f"{variable}?"]
        return [f"{variable}?"]

    out: dict[str, str] = {}
    for file, text in texts.items():
        lines = text.splitlines()
        for number, line in enumerate(lines, start=1):
            code = line.split("  #")[0]
            if "objective" not in code and "ob." not in code and "(ob," not in code and file != "objective.py":
                continue
            found = [m.group(1) for m in target.finditer(code)] if re.match(r"\s*[\w.\[\], \"']+\s*(?::[^=]*)?[-+*/|&]?=(?!=)", code) or "for " in code else []
            for literal, constant, variable in setter.findall(code):
                found += ([literal] if literal else through(file, lines, number - 1, variable) if variable else
                          sorted(names.get(constant, {f"{constant}?"})))
            if file == "objective.py":
                found += re.findall(r"^\s+self\.(\w+)(?:\[[^\]]*\])?(?::[^=]+)? [-+*/|&]?= ", code)
            for name in found:
                out.setdefault(name, f"{file}:{number}")
    return out


def test_every_attribute_written_on_the_objective_is_classed():
    found = written_on_the_objective()
    assert {"remnant_press", "main_gem_count", "press_choices", "raised_taps", "barrier_parry", "roll_pace", "moving_scales",
            "flask_uptime_factor", "penalties"} <= set(found)  # (the scan sees each way of writing one)
    missing = {n: w for n, w in found.items() if n not in play_state.FIELDS and n not in play_state.NOT_PLAY}
    assert not missing, (f"{missing}: new on the objective. A choice of the player's (how the build is played) goes in "
                         "play_state.FIELDS, which the snapshots, Search.state, the code and every re-score read; anything "
                         "else in play_state.NOT_PLAY with why.")


def test_no_attribute_is_classed_twice_and_each_choice_has_a_case_here():
    assert not set(play_state.FIELDS) & set(play_state.NOT_PLAY)
    assert set(CHOICES) == set(play_state.FIELDS)
    assert all(CHOICES[n] != default for n, (default, _, _) in play_state.FIELDS.items())


# choose_play's rounds, and the field (of play_state.FIELDS, or of the conditions') each writes
ROUNDS = {"choose_distance": "distance", "choose_stationary": "stationary_off", "choose_moving": "moving",
          "choose_curse_lapse": "curse_lapse", "choose_remnant_walk": "remnant_skip", "choose_remnant_press": "remnant_press",
          "choose_communion_feed": "communion_feed", "choose_free_drink": "free_drink", "choose_pool_keep": "pool_keep", "choose_roll_pace": "roll_pace"}


def test_every_round_that_chooses_the_play_has_its_choice_in_the_code():
    rounds = {*inner.PLAY_CHOICES, *re.findall(r"self\.(choose_\w+)\(\)", inspect.getsource(Search.choose_play))}
    assert rounds == set(ROUNDS), "a new round: put its choice in play_state (FIELDS, or read / put for the conditions') and here"
    source = inspect.getsource(play_state.read)
    for field in ROUNDS.values():
        assert field in play_state.FIELDS or f'"{field}"' in source



def search_with(**objective) -> SimpleNamespace:
    """What _scoring_state / play_state read of a Search."""
    ob = SimpleNamespace(**{k: None for k in Search.SCORING_FIELDS}, **objective)
    ob.press_choices = {}
    build = SimpleNamespace(objective=ob, ledger_pin=None, groups=lambda: [{"gems": [{"name": "Living Bomb"}, {"name": "Snap"}]}])
    conditions = SimpleNamespace(build=build, active={}, distance=None, moving=True, stationary_off=None, uptimes={},
                                 hold_keys={"a": 1})
    assumptions = SimpleNamespace(build=build, **{k: None for k in Search.ASSUMPTION_FIELDS}, bomb_speed=0.5,
                                  commands={"rates": {"Brute": 0.5}, "memo": {"k": 1}, "chosen_key": "k"})
    s = SimpleNamespace(build=build, conditions=conditions, assumptions=assumptions, uptime_cache={}, uptime_floor={},
                        uptime_rows=[], play_notes={}, press_rows={}, upkeep_rows={}, SCORING_FIELDS=Search.SCORING_FIELDS,
                        ASSUMPTION_FIELDS=Search.ASSUMPTION_FIELDS, BUILD_FIELDS=Search.BUILD_FIELDS)
    s.press_candidates, s.press_sync = dict, lambda: None
    return s


@pytest.mark.parametrize("name", sorted(play_state.FIELDS))
def test_a_rejected_trial_gives_every_choice_back(name):
    s = search_with(**copy.deepcopy(CHOICES))
    saved = Search._scoring_state(s)
    setattr(s.build.objective, name, play_state.FIELDS[name][0])  # (the trial's: the default)
    Search._put_scoring_state(s, saved)
    assert getattr(s.build.objective, name) == CHOICES[name]


@pytest.mark.parametrize("name", sorted(play_state.FIELDS))
def test_the_code_a_line_and_a_handed_build_carry_every_choice(name):
    play = play_state.read(search_with(**copy.deepcopy(CHOICES)))
    handed = codes.decode(play_state.code_of_state({"xml": XML, "play": play}))
    assert play_state.of_xml(handed) == play
    fresh = search_with()
    assert play_state.put(fresh, play_state.of_xml(handed)) == []
    assert getattr(fresh.build.objective, name) == CHOICES[name] and play_state.read(fresh) == play
    line = SimpleNamespace()  # (Search.load: those with no key of their own in the state)
    play_state.put_fields(line, play)
    assert getattr(line, name) == CHOICES[name]


def test_a_line_keeps_its_stance():
    s = search_with(moving_scales={("Sword Slash", None): 0.8})
    s.conditions.distance, s.conditions.stationary_off, s.build.ledger_pin = (2.0, "close range"), "moving scored better", "main"
    play, fresh = play_state.read(s), search_with()
    fresh.conditions.moving = False
    play_state.put_stance(fresh, play)
    assert (fresh.conditions.moving, fresh.conditions.stationary_off, fresh.build.ledger_pin) == (True, "moving scored better", "main")
    assert fresh.conditions.distance[0] == 2.0


def test_a_play_without_a_choice_puts_its_default_back():
    s = search_with(**copy.deepcopy(CHOICES))
    play_state.put(s, {"distance": None})
    for name, (default, _, _) in play_state.FIELDS.items():
        assert getattr(s.build.objective, name) == default


def test_a_press_rate_for_a_skill_the_build_lost_is_named_not_kept():
    s = search_with()
    assert play_state.put(s, {"distance": None, "remnant_press": {"Snap": 0.5, "Frost Bomb": 0.1}}) == ["Frost Bomb"]
    assert s.build.objective.remnant_press == {"Snap": 0.5}


def test_the_player_reads_the_new_choices_in_words():
    text = play_state.words({"distance": None, "remnant_press": {"Living Bomb": 0.25, "Snap": 0.0}, "raised_taps": False,
                             "barrier_parry": True})
    assert "press Living Bomb for its Infusions at 25% of the most you can" in text and "don't press Snap for its" in text
    assert "don't tap Raise Shield" in text and "parry" in text


def test_search_state_and_load_move_the_whole_play():
    assert '"play": play_state.read(self)' in inspect.getsource(Search.state)
    source = inspect.getsource(Search.load)
    assert "play_state.put_stance(self" in source
    assert "play_state.put_fields(self.build.objective" in source
    own = {n for n in play_state.FIELDS if f'state.get("{n}"' in source}  # (the ones with an older key of their own)
    assert own == {n for n in play_state.FIELDS if f'"{n}":' in inspect.getsource(Search.state)}


def test_a_restore_carries_what_no_list_names():
    """The next lane's new field, on any of the three."""
    s = search_with(next_lanes_reading=1.0)
    s.assumptions.next_lanes, s.conditions.next_lanes = {"a": [1]}, {"b"}
    saved = Search._scoring_state(s)
    s.build.objective.next_lanes_reading, s.build.objective.trials_only = 2.0, 3.0
    s.assumptions.next_lanes["a"].append(2)
    s.assumptions.bomb_speed, s.conditions.hold_keys, s.conditions.next_lanes = 0.9, {"a": 2}, set()
    Search._put_scoring_state(s, saved)
    assert s.build.objective.next_lanes_reading == 1.0 and not hasattr(s.build.objective, "trials_only")
    assert s.assumptions.next_lanes == {"a": [1]} and s.assumptions.bomb_speed == 0.5
    assert s.conditions.hold_keys == {"a": 1} and s.conditions.next_lanes == {"b"}
    s.assumptions.next_lanes["a"].append(3)
    Search._put_scoring_state(s, saved)  # (the restored copy isn't the snapshot's)
    assert s.assumptions.next_lanes == {"a": [1]}


def test_what_is_not_carried_stays():
    s = search_with(multipliers={"Life": 2.0}, points_slack=0.0)
    s.assumptions.monster_rated = {"k": 1}
    saved = Search._scoring_state(s)
    s.build.objective.multipliers, s.assumptions.monster_rated = {"Life": 4.0}, {"k": 1, "k2": 2}
    Search._put_scoring_state(s, saved)
    assert s.build.objective.multipliers == {"Life": 4.0} and s.assumptions.monster_rated == {"k": 1, "k2": 2}
    assert s.assumptions.build is s.build and s.conditions.build is s.build


def test_the_command_rates_go_back_in_the_dict_their_round_holds():
    s = search_with()
    held = s.assumptions.commands
    saved = Search._scoring_state(s)
    held["rates"]["Brute"], held["memo"]["k2"], held["chosen_key"] = 0.0, 2, None
    Search._put_scoring_state(s, saved)
    assert s.assumptions.commands is held and held["rates"] == {"Brute": 0.5} and held["chosen_key"] == "k"
    assert held["memo"] == {"k": 1, "k2": 2}  # (the builds seen: right for any state)


def test_the_switch_leaves_a_restore_as_it_was(monkeypatch):
    monkeypatch.setattr(inner, "CARRY_PLAY", False)
    s = search_with(next_lanes_reading=1.0)
    saved = Search._scoring_state(s)
    s.build.objective.next_lanes_reading = 2.0
    Search._put_scoring_state(s, saved)
    assert s.build.objective.next_lanes_reading == 2.0
