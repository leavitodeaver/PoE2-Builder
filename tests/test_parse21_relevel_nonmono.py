"""PARSE21 (FIX186B's uncovered branch, an UNDERCOUNT of gem levels): Gems._relevel_paid's RELEVEL_NONMONO bisection (ON by
default) put back every level judged "worse" against the score from BEFORE its trial, with no settle check. FIX186B gave
only the non-bisecting "worse" branch (NONMONO off) the settle-then-compare rule. Now a "worse" top or bisection level is
put back, the old level resolved the same way, and the level is kept when the old one settles no better
(gems.RELEVEL_SAME_SETTLE). Pure: a stand-in build."""
from types import SimpleNamespace

import pytest

from builder.search import gems, state

SETTLE = [-96.577567, -96.593614, -96.598231, -96.599239, -96.598052]  # (POE2T33984's resolve rounds, FIX186B)


class Stand:
    """A build whose score walks SETTLE down at every resolve (`drift`), or else is `by_level(level)`."""

    def __init__(self, drift=True, by_level=None, settle=SETTLE):
        self.drift, self.by_level, self.settle = drift, by_level, settle
        self.round, self.level = 0, 1
        self.score = SETTLE[0] if drift else by_level(1)
        self.phase, self.reverts, self.stats = "relevel", {}, {}
        self.objective = SimpleNamespace(deficits=lambda stats: [])

    def judging_keeps(self):
        return False

    worse = state.Build.worse

    def groups(self):
        return [{"index": 2, "gems": [{"name": "Ferocious Roar", "level": self.level, "quality": 0, "enabled": True}]}]

    def set_group(self, index, gems):
        self.level = gems[0]["level"]

    def resolve(self):
        if self.drift:
            self.round = min(self.round + 1, len(self.settle) - 1)
            self.score = self.settle[self.round]
        else:
            self.score = self.by_level(self.level)
        return True


def relevel(monkeypatch, build, same_settle=True, top=5):
    monkeypatch.setattr(gems, "RELEVEL_SAME_SETTLE", same_settle)
    monkeypatch.setenv(gems.RELEVEL_NONMONO_SWITCH, "1")
    owner = object.__new__(gems.Gems)
    owner.build, owner.resolve, owner.relevel_notes = build, build.resolve, []
    owner.usable_level = lambda name: top
    owner.ctx = SimpleNamespace(gems={"Ferocious Roar": {}})
    group = build.groups()[0]
    owner._relevel_paid(group, [0], 0.0)
    return build.level, owner.relevel_notes


def test_a_top_level_the_settle_alone_pulls_down_is_kept(monkeypatch):
    level, notes = relevel(monkeypatch, Stand())
    assert level == 5 and notes[0]["kept"] == 5
    assert "level 5's drop was the settle's" in notes[0]["why"]


def test_the_old_rule_bisects_down_to_the_gems_own_level(monkeypatch):
    level, notes = relevel(monkeypatch, Stand(), same_settle=False)
    assert level == 1 and notes[0]["kept"] == 1  # (the UNDER: every level read against the unsettled score)


def test_a_real_loss_at_the_top_still_bisects_to_the_highest_level_that_does_not_lose(monkeypatch):
    by_level = lambda lv: -50.0 if lv >= 5 else -10.0  # (level 5 a real loss; 1-4 equal, no drift)
    level, notes = relevel(monkeypatch, Stand(drift=False, by_level=by_level))
    assert level == 4 and notes[0]["kept"] == 4
    assert "settles as low" not in notes[0]["why"]


def test_a_bisection_level_the_settle_alone_pulls_down_is_kept(monkeypatch):
    """Top unpaid (a deficit), then the levels below judged against the unsettled score: the drift ones are kept."""
    build = Stand(settle=SETTLE[:3] + [-96.599239] * 3)  # (walks down, then rests: SETTLE's round 3 lies below its
    # rest, so on SETTLE itself level 3 reads as a real loss against the rested old level, rightly)
    build.objective = SimpleNamespace(deficits=lambda stats: [("Skill costs", 1.0, "")] if build.level >= 5 else [])
    level, notes = relevel(monkeypatch, build)
    assert level == 4 and notes[0]["kept"] == 4
    assert notes[0]["why"].startswith("level 5: unpaid")
