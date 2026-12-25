"""SEARCH61 (the manager's approved fix (a), 4 Dec; SEARCH60's POE2T11248: 5f4e2f03ca with Leap Slam at 2/s alternates
58,076.9 / 57,637.8 every settle): with POE2_SEARCH_PRESS_REST a trial read settles to rest through the cycle guard, so
a two-state build reads its LOWER state whatever half one settle would land on, and the build is LEFT in the state it
read (a trial and its re-apply agree). Fake engine, no PoB."""
from __future__ import annotations

import builder.search.inner as inner

from tests.test_press_round import MARK, FakeBuild, fake_search


class CycleBuild(FakeBuild):
    """The Mark: 0.5/s +15%, 1/s +30% (both at rest); at 2/s the models flip every settle between +70% and +20% (two
    model states feeding each other a pass behind, the Heavy Stun <-> consume shape). With its 10 uses/s, 2/s costs
    20% of the fight: 170 x 0.8 = 136 (the high half) or 120 x 0.8 = 96 (the low half) vs 1/s's steady 117."""

    def __init__(self, high_first: bool):
        self.high_next = high_first
        super().__init__(gain=0.3)

    def recalc(self):
        rate = self.objective.press_choices.get(MARK, 0.0)
        if rate >= 2.0:
            gain = 0.7 if self.high_next else 0.2
            self.high_next = not self.high_next
        else:
            gain = 0.3 * min(rate, 1.0)
        self.stats = {"CombinedDPS": 100.0 * (1.0 + gain)}


def _dps(build) -> float:
    return build.objective.dps(build.stats)


def _ready(build):
    """A search whose press rows hold the Mark (press_round's own first step), so a settle keeps its chosen rate."""
    search = fake_search(build)
    search.press_rows = {name: {"row": row} for name, row in search.press_candidates().items()}
    return search


def test_one_settle_reads_either_half_and_the_rest_read_the_lower(monkeypatch):
    monkeypatch.setattr(inner, "CYCLE_GUARD", True)
    for high_first in (True, False):
        monkeypatch.setattr(inner, "PRESS_REST", False)
        build = CycleBuild(high_first)
        search = _ready(build)
        once = search._press(MARK, 2.0)[1]
        assert abs(once - (136.0 if high_first else 96.0)) < 1e-9  # (one settle: whichever half the count lands on)
        monkeypatch.setattr(inner, "PRESS_REST", True)
        build = CycleBuild(high_first)
        search = _ready(build)
        score, dps = search._press(MARK, 2.0)
        assert abs(dps - 96.0) < 1e-9 and abs(_dps(build) - 96.0) < 1e-9  # (the lower half, and the build is in it)
        assert score == build.score
        assert search.rest_cycles == 1 and search.upkeep_rest_log[-1]["cycle"] is True
        # (a re-apply of the same rate reads the same state: the trial / re-apply gap closed)
        assert abs(search._press(MARK, 2.0)[1] - 96.0) < 1e-9


def test_the_press_round_keeps_the_steady_rate_not_the_high_half(monkeypatch):
    monkeypatch.setattr(inner, "CYCLE_GUARD", True)
    monkeypatch.setattr(inner, "PRESS_REST", False)
    for high_first in (True, False):  # (SEARCHB48: the pick checked at rest, then the next best one: the steady 1/s)
        build = CycleBuild(high_first)
        fake_search(build).press_round(float("inf"))
        assert build.objective.press_choices.get(MARK) == 1.0 and abs(_dps(build) - 117.0) < 1e-9
    monkeypatch.setattr(inner, "PRESS_CONFIRM", False)
    chosen_off = set()
    for high_first in (True, False):
        build = CycleBuild(high_first)
        fake_search(build).press_round(float("inf"))
        chosen_off.add(build.objective.press_choices.get(MARK))
    # OFF: what is kept depends on the parity of the settle count (a 2/s pick on its high half's one-settle reading)
    assert 2.0 in chosen_off
    monkeypatch.setattr(inner, "PRESS_REST", True)
    for high_first in (True, False):
        build = CycleBuild(high_first)
        search = fake_search(build)
        search.press_round(float("inf"))
        assert build.objective.press_choices == {MARK: 1.0}
        assert abs(_dps(build) - 117.0) < 1e-9
        assert search.rest_settles >= 2 * search.rest_reads  # (at rest takes two settles: the cost)


def test_a_build_at_rest_reads_as_before(monkeypatch):
    # the plain Mark (no cycle): the same choice and DPS with the switch on, two settles per read
    monkeypatch.setattr(inner, "PRESS_REST", True)
    build = FakeBuild()
    search = fake_search(build)
    search.press_round(float("inf"))
    assert build.objective.press_choices == {MARK: 1.0} and abs(_dps(build) - 117.0) < 1e-9
    assert getattr(search, "rest_cycles", 0) == 0 and getattr(search, "rest_unsettled", 0) == 0


def test_a_slide_is_read_where_its_passes_end(monkeypatch):
    # (69b25958d1's shape: a cost that reaches the check a settle later, the DPS falling each settle) the reading is the
    # state the build is left in, never an earlier, higher settle
    monkeypatch.setattr(inner, "PRESS_REST", True)
    monkeypatch.setattr(inner, "PRESS_REST_PASSES", 4)
    build = FakeBuild()
    search = fake_search(build)
    seq = iter([958.0, 678.0, 206.0, 124.0, 100.0])
    search.assumptions.apply = lambda: build.stats.update({"CombinedDPS": next(seq)}) or True
    _, dps = search._guarded_rest("slide")
    assert abs(dps - _dps(build)) < 1e-9 and abs(dps - 124.0 * 1.0) < 1e-9
    assert search.rest_unsettled == 1 and search.upkeep_rest_log[-1]["at_rest"] is False


def test_a_cycle_only_the_score_shows_is_caught(monkeypatch):
    # (69b25958d1, POE2T11256: DPS 0 every settle, a hard 'not enough Rage' deficit on / off: score -132.67 / -1,000,132.67)
    monkeypatch.setattr(inner, "PRESS_REST", True)
    monkeypatch.setattr(inner, "CYCLE_GUARD", True)
    build = FakeBuild()
    search = fake_search(build)
    flip = {"short": False}
    search.assumptions.apply = lambda: flip.update(short=not flip["short"]) or True
    build.objective.score = lambda stats: -1_000_132.67 if flip["short"] else -132.67
    score, _ = search._guarded_rest("score cycle")
    assert score == -1_000_132.67 and flip["short"] is True  # (the lower state, and the build is left in it)
    assert search.rest_cycles == 1
    assert inner.alternating_scores([7.6, 7.5, 7.6]) and not inner.alternating_scores([7.6, 7.6005, 7.6])


def test_the_switch_defaults_off():
    src = open(inner.__file__, encoding="utf-8").read()
    assert 'os.environ.get("POE2_SEARCH_PRESS_REST", "0") == "1"' in src
