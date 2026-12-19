"""GEMR34 (AUDIT106 A67-458, an UNDERCOUNT): TRAIN186 kept mech-r1's mechr1.dash_blood_loss as the one reader of
Rending Dash's Blood Loss as Life Loss, and it reads SIDE dashes only, so a MAIN Rending Dash read nothing once gem-10's
rending_dash_for call was dropped. r10_gemr1.main_rending_dash hands the main to that one reader as one more dash.
Real PoB POE2T34600 (the Rending Dash skeleton + a ring '30% of Physical damage dealt by your Hits causes Blood Loss'):
weighed DPS 11.02 -> 11.89 (x1.079). Pure: a stand-in build."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import mechr1, models, r10_gemr1

LEVEL = {"sword_dash_%_consumed_blood_loss_to_deal_as_life_loss": 50, "sword_dash_consume_%_of_blood_loss": 100}


class FakeBuild:
    def call(self, what, **kw):
        if what == "stats":
            return {"Speed": 0.25, "HitChance": 100.0}
        if what == "activeSkills":
            return {"skills": [{"name": "Rending Dash", "levelStats": LEVEL}]}
        raise AssertionError(what)


@pytest.fixture(autouse=True)
def _paid(monkeypatch):
    monkeypatch.setattr(models, "at_paid_share", lambda build, stats: stats)


def test_a_main_rending_dash_is_one_more_dash_for_the_one_reader():
    dashes = r10_gemr1.main_rending_dash(FakeBuild(), SimpleNamespace(name="Rending Dash", group=1))
    assert dashes == [("Rending Dash", pytest.approx(0.25), LEVEL)]
    dps, notes = mechr1.dash_blood_loss("Rending Dash", dashes, 0.0, 100.0, 0.3)
    assert dps == pytest.approx(100.0 * 0.3 * 0.5)  # (30% of its Physical hit DPS as Blood Loss, 50% of it as Life Loss)
    assert notes and notes[0]["entry"] == mechr1.DASH_BLOOD_ENTRY


def test_another_main_or_none_adds_no_dash():
    assert r10_gemr1.main_rending_dash(FakeBuild(), SimpleNamespace(name="Sword Slash", group=1)) == []
    assert r10_gemr1.main_rending_dash(FakeBuild(), None) == []


def test_a_main_that_never_dashes_reads_zero():
    class Still(FakeBuild):
        def call(self, what, **kw):
            return {"Speed": 0.0} if what == "stats" else super().call(what, **kw)

    dashes = r10_gemr1.main_rending_dash(Still(), SimpleNamespace(name="Rending Dash", group=1))
    assert mechr1.dash_blood_loss("Rending Dash", dashes, 500.0, 100.0, 0.3)[0] == 0.0
