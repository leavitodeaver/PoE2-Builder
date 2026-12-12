"""SEARCH69 (MECHD22's "+0.019 taken back", the manager 9 Dec 04:45): the small gains MECHD22 saw taken back in a meta
round were Gems.discover's / energy_trials' scouts (committed, read, always taken back by design). What was lost: a
scout's real reading sat beside the move's what-if and the higher ranked it, so a scout that lost for real still took a
real trial. With POE2_SEARCH_SCOUT_REAL (ON) a scouted move ranks on its real reading and a lost scout is remembered as
failed. Pure: the fake build of test_speed9_no_repeat (Spark's shape)."""
import pytest

from builder.search import gems as gems_mod
from tests.test_speed9_no_repeat import fake_gems


class Sources:
    """Biting Frost II 'turns a condition on', so discover scouts it (its what-if is the screen's top: +0.48)."""

    @staticmethod
    def would_enable(description):
        return description == "src"


def _scouting(monkeypatch, switch):
    # one slot for Biting Frost II, as a meta group's empty socket (a scout reads one move: the name's other slots keep
    # their what-ifs; SPEED9's NO_REPEAT is the rule for a family)
    from tests import test_speed9_no_repeat as base

    monkeypatch.delitem(base.SCREEN, (3, "Biting Frost II"))
    monkeypatch.delitem(base.SCREEN, (4, "Biting Frost II"))
    monkeypatch.setenv(gems_mod.SCOUT_REAL_SWITCH, switch)
    monkeypatch.delenv("POE2_SEARCH_NO_REPEAT", raising=False)
    g, build = fake_gems(monkeypatch)
    g.conditions = Sources()
    g.ctx = type("Ctx", (), {"gems": {"Biting Frost II": {"description": "src"}}})()
    return g, build


def test_on_a_scout_that_lost_for_real_takes_no_real_trial_again(monkeypatch):
    g, build = _scouting(monkeypatch, "1")
    assert g.supports_round(full_sweep=True) is True
    # one scout of Biting Frost II (real -0.14); the round's real trials skip it: Biting Frost I (what-if +0.45, real
    # -0.20), then Mana Flare (+0.21), one trial sooner than the old ranking (below)
    assert build.committed == [("Biting Frost II",), ("Biting Frost I",), ("Mana Flare",)]
    assert g.failed[1][1][(2, "Biting Frost II")] == 1.0


def test_off_the_what_if_still_ranks_the_lost_scout_first(monkeypatch):
    g, build = _scouting(monkeypatch, "0")
    assert g.supports_round(full_sweep=True) is True
    # the old ranking: the scout, then a real trial on Biting Frost II again (its what-if +0.48), then Biting Frost I
    # (-0.20) and only then Mana Flare
    assert build.committed == [("Biting Frost II",), ("Biting Frost II",), ("Biting Frost I",), ("Mana Flare",)]


def test_on_a_scout_that_gained_is_still_tried_and_kept(monkeypatch):
    from tests import test_speed9_no_repeat as base

    monkeypatch.setitem(base.OURS, "Biting Frost II", 0.6)  # (the scout gains more than its what-if showed)
    g, build = _scouting(monkeypatch, "1")
    assert g.supports_round(full_sweep=True) is True
    assert build.committed == [("Biting Frost II",), ("Biting Frost II",)]
    assert build.score == pytest.approx(1.6)


def test_the_next_rounds_scout_skips_a_move_that_lost_at_this_state(monkeypatch):
    g, build = _scouting(monkeypatch, "1")
    g.supports_round(full_sweep=True)
    build.committed.clear()
    build.score = 1.0  # (back at the same state: the group as before)
    monkeypatch.setattr(g.build, "groups", build.groups)
    skip = {m for m in g.failed[1][1]}
    assert g.discover(1, ["Spark"], [(1.48, (2, "Biting Frost II"))], skip=skip) == []
    assert build.committed == []
