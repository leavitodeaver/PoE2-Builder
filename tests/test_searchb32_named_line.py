"""SEARCHB32 (the manager 13 Dec 15:26, bt8): a named main need only stay ABOVE HALF the damage, so a side press is tuned up
to that line (inner.NAMED_LINE: a bisection between the plain PRESS_RATES that keep / break the rule, each scored for
real, kept only if it scores higher). Pure: a modelled bt8 (Toxic Growth 378 DPS played alone, Bow Shot ~2,000).
(MAINRULE2: THE USER 19 Dec retired the main-skill category and every share rule: the line runs only under the A/B switch
POE2_SEARCH_MAIN_RULE=outdamage, set in run(); test_no_line_without_the_switch pins the default.)"""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import inner


class FakeBt8:
    """Bow Shot at r presses a second takes 0.92 r of the time (0.25/s: 23%, POE2T24600); Toxic Growth 378 x the rest,
    Bow Shot 2,000 x its share; failing the named-main rule (share <= 0.5) costs the score a lot, as its deficit does."""

    def __init__(self):
        self.rate = 0.0
        self.press_rows = {"Bow Shot": {}}
        self.ctx = SimpleNamespace(request=SimpleNamespace(main_skill="Toxic Growth"))
        self.last_press_over = -1.0
        self.pressed: list[float] = []
        self.build = SimpleNamespace(groups=lambda: [], objective=SimpleNamespace(full=True),
                                     snapshot=lambda: {"rate": self.rate})

    def parts(self, rate):
        t = 0.92 * rate
        return 378.0 * (1 - t), 2000.0 * t

    def named_main_share(self):
        main, side = self.parts(self.rate)
        return main / (main + side)

    def named_main_headroom(self):
        """(MAINRULE1: THE USER's 19 Dec rule) Toxic Growth over Bow Shot, the only skill not named, as a share of the
        boss DPS (with one other source, the same line as over half)."""
        main, side = self.parts(self.rate)
        return (main - side) / (main + side)

    def named_main_starved(self):
        return False, self.named_main_headroom() <= 0.0

    def _press(self, name, rate):
        self.rate = rate
        self.pressed.append(rate)
        main, side = self.parts(rate)
        score = math.log1p(main + side) - (10.0 if self.named_main_headroom() <= 0.0 else 0.0)
        return score, main + side


def run(monkeypatch, on=True, rule="outdamage"):
    from builder.search import involvement

    if rule:
        monkeypatch.setenv(involvement.MAIN_RULE_SWITCH, rule)
    else:
        monkeypatch.delenv(involvement.MAIN_RULE_SWITCH, raising=False)
    monkeypatch.setattr(inner, "NAMED_LINE", on)
    monkeypatch.setattr(inner, "NAMED_MAIN_TIME", True)
    monkeypatch.setattr(inner, "PRESS_KEEP_TRIAL", False)
    fake = FakeBt8()
    inner.Search._press_one(fake, "Bow Shot", {"index": 2}, 0.0)
    return fake


def test_the_plain_rates_leave_bow_shot_off(monkeypatch):
    monkeypatch.setattr(inner, "FINER_PRESS", False)  # (SEARCHB50's finer rates find 0.125 a second here)
    fake = run(monkeypatch, on=False)
    assert fake.rate == 0.0 and fake.press_rows["Bow Shot"]["with"] == pytest.approx(378.0)
    assert 0.25 in fake.press_rows["Bow Shot"]["starves_main"]


def test_the_line_rate_keeps_the_main_over_half_and_scores_higher(monkeypatch):
    fake = run(monkeypatch)
    row = fake.press_rows["Bow Shot"]
    assert 0.0 < fake.rate < 0.25  # (between the plain rate that keeps the rule and the one that breaks it)
    assert fake.named_main_headroom() >= inner.NAMED_LINE_MARGIN  # (MAINRULE1: was the share >= 0.5 + the margin)
    dps = sum(fake.parts(fake.rate))
    assert dps > 1.5 * 378.0  # (the rough line ~630: t <= 378 / 2,378 less the margin)
    assert row["with"] == pytest.approx(dps) and row["named_line"]["kept_rates"]
    assert all(r < 0.25 for r in row["named_line"]["tried"])


def test_no_line_search_without_a_named_main(monkeypatch):
    monkeypatch.setattr(inner, "NAMED_LINE", True)
    fake = FakeBt8()
    fake.ctx.request.main_skill = None
    inner.Search._press_one(fake, "Bow Shot", {"index": 2}, 0.0)
    assert "named_line" not in fake.press_rows["Bow Shot"]
    finer = {0.25 / 2 ** k for k in range(1, inner.FINER_STEPS + 1)}  # (SEARCHB50: halves of the lowest rate, no line)
    assert set(fake.pressed) <= {*inner.PRESS_RATES, *(round(r, 4) for r in finer)}


def test_no_line_without_the_switch(monkeypatch):
    """(MAINRULE2) By default no share rule: the press round keeps the plain rate that scores highest (Bow Shot pressed,
    the score's own fake penalty aside), and no starve reading is taken."""
    fake = run(monkeypatch, rule=None)
    assert "starves_main" not in fake.press_rows["Bow Shot"]
