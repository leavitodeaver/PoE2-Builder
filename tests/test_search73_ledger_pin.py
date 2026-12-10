"""(SEARCH73; GLANCE1's A63-18 / 7504012345 via the manager 10 Dec 10:23, an UNDERCOUNT) The time ledger can have two
self-consistent allocations (the main skill or a pressed side skill takes the contested time), and a run could deliver the
worse. TimeAsks.pin forces the order; Search.ledger_compare (at the end of inner.finish_to_rest) settles and scores the
free ledger and each pin and keeps the best, with a play-guide row. No engine needed."""
from __future__ import annotations

import pytest

from builder.search import inner, models


def _rows(side_dps: float, main_dps: float) -> list[dict]:
    return [{"index": 1, "name": "Glacial Lance", "speed": 1.0, "castRate": 1.0, "totalDPS": main_dps},
            {"index": 9, "name": "Twister", "speed": 1.16, "castRate": 1.0 / 0.862, "totalDPS": side_dps}]


def _note(notes: list[dict]) -> dict:
    return next(n for n in notes if n.get("label") == "The player's time, shared out*")


def _ledger(pin, side_dps=45000.0, main_dps=1000.0):
    asks = models.TimeAsks([("Warcries", 0.5)], 0.0, pin=pin)
    scales, notes = models.press_model(_rows(side_dps, main_dps), 1, {9}, choices={"Twister": 2.0}, asks=asks)
    return scales, _note(notes)


def test_the_pin_puts_the_main_first_or_last_in_a_contested_fight():
    # Twister pays more a second: by pay it takes the 50% the Warcries leave, the main none
    scales, note = _ledger(None)
    assert note["contested"] and note["pin"] is None
    assert note["shares"]["main"] < 1e-9 and scales["Twister"] > 0.4
    # the main first: it takes the 50%, Twister none
    scales, note = _ledger(models.LEDGER_PIN_MAIN)
    assert abs(note["shares"]["main"] - 0.5) < 1e-9 and scales["Twister"] < 1e-9 and note["pin"] == "main"
    # the side first: as by pay here
    scales, note = _ledger(models.LEDGER_PIN_SIDE)
    assert note["shares"]["main"] < 1e-9 and scales["Twister"] > 0.4
    # and where the main pays more, "side" hands the time to Twister
    _, note = _ledger(None, side_dps=100.0, main_dps=50000.0)
    assert abs(note["shares"]["main"] - 0.5) < 1e-9
    _, note = _ledger(models.LEDGER_PIN_SIDE, side_dps=100.0, main_dps=50000.0)
    assert note["shares"]["main"] < 1e-9


def test_not_contested_inside_the_fight():
    rows = [{"index": 1, "name": "Main", "speed": 2.0, "castRate": 2.0, "totalDPS": 1000.0},
            {"index": 2, "name": "Side", "speed": 0.5, "castRate": 1.0 / 0.6, "cooldown": 2.0, "totalDPS": 10.0}]
    _, notes = models.press_model(rows, 1, {2}, asks=models.TimeAsks([("a", 0.2), ("b", 0.1)], 0.0))
    assert _note(notes)["contested"] is False


class _Objective:
    def __init__(self, build):
        self.build = build

    def score(self, stats):
        return {None: 10.0, "main": 10.5, "side": 9.0}[self.build.ledger_pin]

    def dps(self, stats):
        return {None: 38000.0, "main": 55000.0, "side": 30000.0}[self.build.ledger_pin]


class _Build:
    def __init__(self):
        self.ledger_pin, self.stats, self.restores = None, {}, 0
        self.objective = _Objective(self)
        self.score = self.objective.score(None)

    def snapshot(self):
        return {"pin": self.ledger_pin, "score": self.score}

    def restore(self, snap):
        self.ledger_pin, self.score = snap["pin"], snap["score"]
        self.restores += 1


class _Search(inner.Search):
    def __init__(self, contested=True):
        self.build = _Build()
        self.play_notes = {}
        self.settles = 0
        self.contested = contested
        self.assumptions = type("A", (), {})()
        self._note()

    def _note(self):
        main = {None: 0.0, "main": 0.75, "side": 0.0}[self.build.ledger_pin]
        self.assumptions.active = [{"label": "The player's time, shared out*", "contested": self.contested,
                                    "shares": {"main": main}}]

    def settle(self):
        self.settles += 1
        self._note()
        return False


def test_the_compare_keeps_the_best_settled_order_and_says_each(monkeypatch):
    monkeypatch.setattr(inner, "LEDGER_PIN", True)
    search = _Search()
    chosen = search.ledger_compare()
    assert chosen["pin"] == "main" and chosen["changed"]
    assert search.build.ledger_pin == "main" and search.settles == 2
    assert set(chosen["readings"]) == {"None", "main", "side"}
    row = search.play_notes["ledgerOrder"]
    assert row["value"] == "the main skill first" and "55,000 DPS" in row["play"] and "38,000 DPS" in row["play"]


def test_the_compare_does_nothing_uncontested_or_off(monkeypatch):
    monkeypatch.setattr(inner, "LEDGER_PIN", True)
    search = _Search(contested=False)
    assert search.ledger_compare() is None and search.build.ledger_pin is None and not search.play_notes
    monkeypatch.setattr(inner, "LEDGER_PIN", False)
    search = _Search()
    assert search.ledger_compare() is None and search.build.ledger_pin is None


def test_the_finish_runs_one_more_pass_in_the_chosen_order(monkeypatch):
    monkeypatch.setattr(inner, "LEDGER_PIN", True)
    search = _Search()
    passes = []
    inner.finish_to_rest(search, lambda: passes.append(search.build.ledger_pin))
    # the finish rests after its second pass (nothing moves), then the compare picks "main" and one pass runs under it
    assert passes[-1] == "main" and search.finish_passes == len(passes)
    assert search.finish_readings[-1] == pytest.approx(55000.0)


def test_the_pin_is_carried_with_the_build_state():
    assert "ledger_pin" in inner.Search.BUILD_FIELDS
