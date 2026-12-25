"""MECHR10 (the manager 16 Dec 19:48, row 1; real PoB POE2T30183 / 30184): a named main fed ONLY by a press (Incinerate's
fuel from Fireball's Mana) kept no press under the Full DPS objective. At rate 0 it deals nothing, which
Search.named_main_starved read as "not under the share floor", so _press_one dropped every rate above 0 as one that
starves the main where the lowest didn't: the finalist scored 0 (-1e6). No damage at all now counts as under. Pure."""
from __future__ import annotations

import math
from types import SimpleNamespace

from builder.search import inner, involvement


class FakeIncinerate:
    """Incinerate's DoT x the fuel Fireball's presses give (0 without them); Fireball's own hits in Full DPS dwarf it,
    so the main is under half at every rate above 0 (POE2T30184: 0.25/s 49 DPS, 0.5/s 109, Incinerate ~8 of it)."""

    def __init__(self):
        self.rate = 0.0
        self.press_rows = {"Fireball": {}}
        self.ctx = SimpleNamespace(request=SimpleNamespace(main_skill="Incinerate"))
        self.last_press_over = -1.0
        self.build = SimpleNamespace(groups=lambda: [], stats={}, snapshot=lambda: {"rate": self.rate},
                                     objective=SimpleNamespace(full=True, involvement={"main": "Incinerate"},
                                                               involved_rows=lambda stats: self.rows()))

    def ledger_note(self):
        return None

    def rows(self):
        own = 110.8 * min(self.rate * 104 * 0.002, 1.0)  # (2 ms of fuel per Mana, Fireball 104 Mana a cast)
        return [{"dps": own, "weight": 1.0}, {"dps": 196.0 * self.rate, "weight": 0.0}]

    def named_main_starved(self):
        return inner.Search.named_main_starved(self)

    def named_main_share(self):
        return involvement.share(self.rows())

    def _press(self, name, rate):
        self.rate = rate
        dps = sum(r["dps"] for r in self.rows())
        short = involvement.deficit(self.named_main_share())
        return (math.log1p(dps) - 6.0 * short if dps > 0 else -1e6), dps


def test_no_damage_at_all_counts_as_under_the_share_floor():
    fake = FakeIncinerate()
    assert inner.Search.named_main_starved(fake) == (False, True)
    fake.build.objective.involvement = None  # (no named main: nothing read)
    assert inner.Search.named_main_starved(fake) == (False, False)


def test_a_press_only_fed_main_keeps_its_press_under_full_dps(monkeypatch):
    monkeypatch.setattr(inner, "NAMED_MAIN_TIME", True)
    monkeypatch.setattr(inner, "NAMED_LINE", True)
    monkeypatch.setattr(inner, "PRESS_KEEP_TRIAL", False)
    fake = FakeIncinerate()
    inner.Search._press_one(fake, "Fireball", {"index": 2}, 0.0)
    assert fake.rate > 0.0  # (before: 0, every rate dropped as starving the main)
    assert "starves_main" not in fake.press_rows["Fireball"]
    assert "named_line" not in fake.press_rows["Fireball"]  # (no line to find: the main is under at every rate)
    assert fake.press_rows["Fireball"]["without"] == 0.0 and fake.press_rows["Fireball"]["with"] > 0.0


def test_a_main_with_damage_of_its_own_is_still_kept_over_half(monkeypatch):
    """The FINALIZE4 guard still holds where the lowest rate leaves the main over half (SEARCHB32's bt8 shape), under the
    A/B half floor it was made for. (MAINRULE5, FIX FOR TRAIN188 (f): THE USER 19 Dec retired the share requirement;
    MAINRULE2 keeps these press rules only under POE2_SEARCH_MAIN_RULE=half|outdamage; by default no rate is dropped.)"""
    monkeypatch.setenv("POE2_SEARCH_MAIN_RULE", "half")
    monkeypatch.setattr(inner, "NAMED_MAIN_TIME", True)
    monkeypatch.setattr(inner, "NAMED_LINE", False)
    monkeypatch.setattr(inner, "FINER_PRESS", False)  # (SEARCHB50: at 0.125 a second the main is over half, so that rate is kept)
    monkeypatch.setattr(inner, "PRESS_KEEP_TRIAL", False)
    fake = FakeIncinerate()
    fake.rows = lambda: [{"dps": 378.0 * (1 - 0.92 * fake.rate), "weight": 1.0}, {"dps": 2000.0 * 0.92 * fake.rate, "weight": 0.0}]
    inner.Search._press_one(fake, "Fireball", {"index": 2}, 0.0)
    assert fake.rate == 0.0 and 0.25 in fake.press_rows["Fireball"]["starves_main"]
