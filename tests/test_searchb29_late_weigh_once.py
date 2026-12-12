"""(SEARCHB29, gear.LATE_WEIGH_ONCE's note) with the switch, the late fill's weigh is one reweigh: no settle and second
reweigh; off, reweigh-settle-reweigh as before. Pure."""
from __future__ import annotations

from builder import clock
from builder.search import gear as gear_module
from tests.test_searchb16_late_fill import fake_gear, item


def _run(monkeypatch, on):
    monkeypatch.setenv(gear_module.SWITCH_LATE_WEIGH_ONCE, "1" if on else "0")
    ring = item("Rare Ring", "RARE", rare=True)
    gear = fake_gear(monkeypatch, {}, {"Ring 1": (ring, 5.5, 0.0)})
    calls = {"reweigh": 0, "settle": 0}

    def reweigh():
        calls["reweigh"] += 1

    def settle():
        calls["settle"] += 1

    gear.settle = settle
    gear.late_fill(clock.now() + 60.0, reweigh)
    return gear, calls


def test_on_one_reweigh_a_weigh_and_the_keep_test_unchanged(monkeypatch):
    gear, calls = _run(monkeypatch, True)
    assert calls == {"reweigh": 2, "settle": 0}  # (the start, then after Ring 1's try)
    assert gear.late_rows[0]["kept"] and gear.build.equipped["Ring 1"].name == "Rare Ring"


def test_off_reweigh_settle_reweigh_as_before(monkeypatch):
    gear, calls = _run(monkeypatch, False)
    assert calls == {"reweigh": 4, "settle": 2}
    assert gear.late_rows[0]["kept"]


def test_the_switch_reads_off_unless_1(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_LATE_WEIGH_ONCE, raising=False)
    assert gear_module.late_weigh_once_on() is False
