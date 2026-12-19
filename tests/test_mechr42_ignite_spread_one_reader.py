"""MECHR42: the Ignite-spread lines on a mapping request have ONE reader (PARSE17's models.ignite_spread_model; MECHR35's
mechr1.ignite_spread_model stands down for a line it reads: both credited the pack before, an OVERCOUNT), and MECHR35's
own reading weighs the Ignited sources by the main's Ignite chance (AUDIT106 A67-447) and credits the clear score only
(objective.CLEAR_ADDED_NOTE)."""
import re

import pytest

from builder.search import mechr1, models, objective, recovery

LINE = "Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds"
STATS = {"CombinedDPS": 1000.0, "TotalDPS": 400.0, "IgniteDPS": 600.0, "Speed": 2.0, "HitChance": 100.0}


class _Build:
    def __init__(self, lines):
        self._lines = lines
        self.boss_stats = {recovery.MAPPING_KEY: 80.0}

    def call(self, method, **_):
        assert method == "sourceLines"
        return {"lines": self._lines}


class _Main:
    name = "Flame Wall"


@pytest.fixture(autouse=True)
def _mapping(monkeypatch):
    from builder.search import packs

    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)


@pytest.mark.parametrize("text", [LINE, LINE.replace("Enemies", "Targets"),
                                  "Ignites inflicted with this Weapon spread to other Enemies that stay within 2 metres "
                                  "for 0.5 seconds"])
def test_every_line_parse17_reads_is_left_to_it(text):
    assert models.IGNITE_SPREAD.match(text)
    mods, notes, added = mechr1.ignite_spread_model(_Build([{"source": "item:Cracklecreep", "text": text}]), _Main(),
                                                    {**STATS, "IgniteChancePerHit": 100.0})
    if mechr1.IGNITE_SPREAD.match(text):  # (a line both regexes take: a 0 row naming PARSE17)
        assert notes and notes[0]["value"] == 0 and "PARSE17" in notes[0]["basis"]
        assert objective.CLEAR_ADDED_NOTE not in notes[0]
    assert mods == [] and added == 0.0


def test_the_ignited_share_weighs_the_sources(monkeypatch):
    monkeypatch.setattr(models, "IGNITE_SPREAD", re.compile(r"(?!x)x"))  # (PARSE17's reader off: this model's own)
    build = _Build([{"source": "passive:From the Ashes", "text": LINE}])
    full = mechr1.ignite_spread_model(build, _Main(), {**STATS, "IgniteChancePerHit": 100.0})[1][0]
    low = mechr1.ignite_spread_model(build, _Main(), {**STATS, "IgniteChancePerHit": 20.0})[1][0]
    none = mechr1.ignite_spread_model(build, _Main(), {**STATS, "IgniteChancePerHit": 0.0})[1][0]
    targets = objective.clear_estimate(STATS, 1.0)["targets"]
    caught = mechr1.ignite_spread_caught(1.5, targets, objective.PACK_SIZE, objective.PACK_RADIUS, 0.2)
    assert low[objective.CLEAR_ADDED_NOTE] == pytest.approx(600.0 * caught / targets)
    assert 0 < low[objective.CLEAR_ADDED_NOTE] < full[objective.CLEAR_ADDED_NOTE]
    assert objective.CLEAR_ADDED_NOTE not in none and "Ignite chance" in none["basis"]
    half_hit = mechr1.ignite_spread_model(build, _Main(), {**STATS, "IgniteChancePerHit": 40.0, "HitChance": 50.0})[1][0]
    assert half_hit[objective.CLEAR_ADDED_NOTE] == pytest.approx(low[objective.CLEAR_ADDED_NOTE])


def test_caught_at_chance_one_is_the_old_reading():
    assert mechr1.ignite_spread_caught(1.5, 2.0, 8, 40.0, 1.0) == pytest.approx(mechr1.ignite_spread_caught(1.5, 2.0, 8, 40.0))
    assert mechr1.ignite_spread_caught(1.5, 2.0, 8, 40.0, 0.0) == 0.0


def test_the_credit_reaches_the_clear_score_only():
    notes = [{"label": "x", objective.CLEAR_ADDED_NOTE: 12.5}]
    assert objective.pop_clear_added(notes) == {"x": 12.5} and objective.CLEAR_ADDED_NOTE not in notes[0]
