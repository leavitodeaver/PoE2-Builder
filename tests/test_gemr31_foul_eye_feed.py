"""GEMR31 (RESEARCH125 B1, the manager 14:05): Foul Eye's headline has the eyes' own beams summoning eyes under the
Watcher's Gaze (from the Stalker's Hits only), the oldest eye replaced at the Limit; the no-self-feed reading a row."""
from __future__ import annotations

import pytest

from builder.search import r10_gemr1 as g


def test_gaze_share_from_the_stalker_hits():
    assert g.foul_eye_gaze_share(1 / 1.5) == 1.0
    assert g.foul_eye_gaze_share(1 / 12.0) == pytest.approx(0.5)
    assert g.foul_eye_gaze_share(0.0) == 0.0


class _Build:
    def __init__(self, rows):
        self.rows = rows

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": self.rows}
        if name == "getConfig":
            return {"input": {}}
        return {}


class _A:
    def __init__(self, b):
        self.build = b


class _Main:
    name = "Spark"
    group = 1


def test_headline_self_feeds_and_rows_carry_the_old_reading(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.search import fight_ramp, models
    monkeypatch.setattr(fight_ramp, "real_fight", lambda b: (0.0, "none"))
    monkeypatch.setattr(models, "hits_per_second", lambda s: 2.0)
    monkeypatch.setattr(models, "at_main_share", lambda s, **k: s)
    rows = [{"name": "Lightless Stalker", "gemLevel": 16, "minionHitMore": 1.0},
            {"name": "Foul Eye", "gemLevel": 16, "minionHitMore": 1.0}]
    mods, notes = g.foul_eye_for(_A(_Build(rows)), _Main(), {"Speed": 1})
    fed, fed_eyes = g.foul_eye_fight(2.0 + g.FOUL_EYE_STALKER_HITS, 0.0, 1.0, self_feed=True)
    lone, _ = g.foul_eye_fight(2.0 + g.FOUL_EYE_STALKER_HITS, 0.0, 1.0, self_feed=False)
    assert fed > lone and fed_eyes == pytest.approx(12.0, abs=0.01)
    rows_text = " | ".join(notes[0]["rows"])
    assert "summoning none" in rows_text and "failing at the Limit" not in rows_text and "poe2db's slowest" in rows_text
    assert "oldest eye going at the Limit" in notes[0]["basis"]
    # the headline's DPS is the self-fed beams; the row the unfed ones (ratio of beams)
    head = float(notes[0]["value"].strip("+ DPS").replace(",", ""))
    row = float(notes[0]["rows"][0].rsplit("+", 1)[1].split(" DPS")[0].replace(",", ""))
    assert head / row == pytest.approx(fed / lone, rel=0.02)
