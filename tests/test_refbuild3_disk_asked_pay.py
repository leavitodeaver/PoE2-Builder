"""REFBUILD3 (POE2T35541 / 35542 on a private build, an UNDERCOUNT of some 4% of it): assumptions.sandblast_disk's ledger pay
reads the ASKED uses even after the player-time ledger granted the press 0 (MECHR11's fits dropped), and names the
keep-up uses as the add's fed piece (models.LEDGER_FED_PIECES). Pure: a stub build."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, mechr1, models

DURATION = 20.0


class B(SimpleNamespace):
    def groups(self):
        return [{"index": 1, "enabled": True, "skills": [{"name": "Tear Through Reality"}]},
                {"index": 10, "enabled": True, "mainActiveSkill": 1,
                 "skills": [{"name": mechr1.SANDBLAST, "statSets": ["Base", "Sand Disk"]}]}]

    def call(self, method, **kw):
        if method == "groups":
            return {"mainSocketGroup": 1}
        if method == "useRates":
            return {"rates": [{"name": mechr1.SANDBLAST, "speed": 1.44, "totalDPS": 900.0, "duration": DURATION,
                               "hitChance": 100}]}
        if method == "setRates":
            return {"sets": [{"label": "Sand Disk"}]}
        if method == "stats":
            return {"SkillDPS": [{"name": mechr1.SANDBLAST, "dps": 27.0}]} if kw.get("fields") == ["SkillDPS"] else {}
        return {}


def _run(monkeypatch, switch: bool):
    monkeypatch.setattr(models, "PLAYER_TIME", True)
    monkeypatch.setattr(assumptions, "DISK_ASKED_UNGRANTED", switch)
    # the search chose 2 presses a second; the ledger granted none of them (POE2T35542's press round)
    monkeypatch.setattr(models, "press_choices",
                        lambda build: models.PressChoices({mechr1.SANDBLAST: 2.0}, fits={mechr1.SANDBLAST: 0.0}))
    b = B(objective=SimpleNamespace(press_scales={mechr1.SANDBLAST: 0.0}))
    total, notes = assumptions.sandblast_disk(b, None, {})
    return b, total, notes


def test_a_press_granted_nothing_still_offers_the_ledger_its_disk(monkeypatch):
    b, total, notes = _run(monkeypatch, True)
    assert total == pytest.approx(0.0)  # (the headline: not used, so no disk)
    pay = b.__dict__["press_adds_next"][(10, "SandblastDisk")]
    assert pay > 1000.0  # (one disk up all fight at the asked 2/s, less PoB's own entry at that rate)
    assert b.__dict__["press_add_uses_next"][(10, "SandblastDisk")] == pytest.approx(1.0 / DURATION)


def test_switch_off_reads_the_granted_zero_as_before(monkeypatch):
    b, _total, _notes = _run(monkeypatch, False)
    assert b.__dict__["press_adds_next"][(10, "SandblastDisk")] == pytest.approx(0.0)
    assert (10, "SandblastDisk") not in b.__dict__.get("press_add_uses_next", {})


def test_the_ledger_prices_the_keep_up_uses_with_the_disk_first():
    """models._time_pieces: the fed piece (the keep-up uses) pays the disk, the spare presses only PoB's entry. (Needs
    mech-r1's MECHR49 LEDGER_FED_PIECES: skipped on a branch without it, where the fed uses are recorded unread.)"""
    if not getattr(models, "LEDGER_FED_PIECES", False):
        pytest.skip("no models.LEDGER_FED_PIECES on this branch (mech-r1's MECHR49)")
    g = {"time": 0.2, "uses": 2.0, "add": 3000.0, "ratio": 0.02, "weight": 900.0, "full": 900.0, "fed": (3000.0, 1 / DURATION),
         "pay": (0.02 * 900.0 + 3000.0) / 0.2}
    pieces = models._time_pieces(g)
    assert len(pieces) == 2 and pieces[0]["pay"] > 100 * pieces[1]["pay"]
    assert pieces[0]["time"] == pytest.approx(0.2 * (1 / DURATION) / 2.0)
