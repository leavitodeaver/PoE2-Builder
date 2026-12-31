"""(U309, an UNDERCOUNT) A press that pays only once it is used a lot (Graven Stakes: its Explosion grows with the Impales its own uses
put on the boss) got little of a contested fight, for good: 1,257 where the same build with its presses first reads 12,035. The press
round compares the orders now, as the finish does. No PoB."""
import copy
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.inner import Search

STAKES = "Graven Stakes"


class Build:
    """`side` pays 12,000 with the presses first, 1,200 by what each paid last round; without a press the main deals 1,500."""
    def __init__(self, press=1.0, side=12000.0, free=1200.0):
        self.objective = SimpleNamespace(**{inner.PRESS_CHOICES: {STAKES: press} if press else {}}, dps=lambda stats: self.read(),
                                         score=lambda stats: self.read() / 100)
        self.side, self.free, self.ledger_pin, self.snapshot_state, self.stats = side, free, None, True, {}
        self.score = self.read() / 100

    def read(self):
        if not inner.press_choices(self).get(STAKES):
            return 1500.0
        return self.side if self.ledger_pin == "side" else self.free

    def snapshot(self):
        return {"score": self.score, "pin": self.ledger_pin, "press": copy.deepcopy(getattr(self.objective, inner.PRESS_CHOICES))}

    def restore(self, snap):
        self.score, self.ledger_pin = snap["score"], snap["pin"]
        setattr(self.objective, inner.PRESS_CHOICES, copy.deepcopy(snap["press"]))


def search(build, contested=True):
    s = Search.__new__(Search)
    s.build, s.press_rows, s.play_notes, s.asked = build, {STAKES: {"row": {}}}, {}, []

    def note():
        return {"contested": contested and bool(inner.press_choices(build).get(STAKES)), "shares": {"main": 0.1}}

    def press_one(name, row, start):
        s.asked.append((name, start, build.ledger_pin))
        best = None
        for rate in (0.0, 1.0):
            setattr(build.objective, inner.PRESS_CHOICES, {name: rate} if rate else {})
            if rate and (Search.ledger_note(s) or {}).get("contested") or rate and contested:
                s.press_rows[name]["contested"] = True
            if best is None or build.read() > best[0]:
                best = (build.read(), rate)
        setattr(build.objective, inner.PRESS_CHOICES, {name: best[1]} if best[1] else {})
        build.score = build.read() / 100

    s.ledger_note, s._press_one, s.settle = note, press_one, lambda: False
    return s


@pytest.fixture(autouse=True)
def _choices(monkeypatch):
    monkeypatch.setattr(inner, "press_choices", lambda build: getattr(build.objective, inner.PRESS_CHOICES))


def test_a_contested_round_ends_in_the_order_that_scores_best_and_chooses_the_rates_in_it():
    s = search(Build(press=1.0))
    assert s.press_order_round({STAKES: {}}, float("inf"))
    assert s.build.ledger_pin == "side" and s.build.score == 120.0
    assert s.asked == [(STAKES, 1.0, "side")] and "12,000 DPS" in s.play_notes["ledgerOrder"]["play"]


def test_a_press_left_at_nothing_by_a_contested_trial_is_tried_with_the_presses_first():
    s = search(Build(press=0.0))
    s.press_rows[STAKES]["contested"] = True
    s.press_order_round({STAKES: {}}, float("inf"))
    assert s.build.ledger_pin == "side" and inner.press_choices(s.build) == {STAKES: 1.0} and s.build.score == 120.0


def test_a_press_that_does_not_pay_either_way_stays_at_nothing():
    s = search(Build(press=0.0, side=900.0))
    s.press_rows[STAKES]["contested"] = True
    assert not s.press_order_round({STAKES: {}}, float("inf"))
    assert s.build.ledger_pin is None and not inner.press_choices(s.build) and s.build.score == 15.0


def test_nothing_is_tried_where_the_time_is_enough_or_gone():
    s = search(Build(press=1.0), contested=False)
    assert not s.press_order_round({STAKES: {}}, float("inf")) and not s.asked and s.build.ledger_pin is None
    s = search(Build(press=1.0))
    assert not s.press_order_round({STAKES: {}}, -1.0) and not s.asked and s.build.ledger_pin is None
