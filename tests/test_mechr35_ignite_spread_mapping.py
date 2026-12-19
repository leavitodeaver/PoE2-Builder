"""MECHR35 (row 2): "Ignites you inflict spread to other Enemies that stay within N metres" credits the CLEAR score on a
mapping request (the main's Ignite reaching pack members near an Ignited one); a boss fight keeps 0."""
import pytest

from builder.search import mechr1, objective, recovery

LINE = "Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds"


class _Build:
    def __init__(self, lines, mapping=True):
        self._lines = lines
        self.boss_stats = {recovery.MAPPING_KEY: 80.0} if mapping else {}

    def call(self, method, **_):
        assert method == "sourceLines"
        return {"lines": self._lines}


class _Main:
    name = "Flame Wall"


STATS = {"CombinedDPS": 1000.0, "TotalDPS": 400.0, "IgniteDPS": 600.0, "Speed": 2.0, "IgniteChancePerHit": 100.0,
         "HitChance": 100.0}


@pytest.fixture(autouse=True)
def _no_parse17_reader(monkeypatch):
    """(MECHR42) PARSE17's models.ignite_spread_model reads these lines on main, so this model stands down for them (one
    reader, tests/test_mechr42_ignite_spread_one_reader.py); here its own reading is tested with that reader off."""
    import re

    from builder.search import models

    monkeypatch.setattr(models, "IGNITE_SPREAD", re.compile(r"(?!x)x"))


def test_caught_geometry():
    # one target: 7 others, each within 1.5 m of it with (15 / 40)^2
    assert mechr1.ignite_spread_caught(1.5, 1.0, 8, 40.0) == pytest.approx(7 * (15 / 40) ** 2)
    assert mechr1.ignite_spread_caught(1.5, 8.0, 8, 40.0) == 0.0  # (the use reached the whole pack)
    assert mechr1.ignite_spread_caught(0.0, 1.0, 8, 40.0) == 0.0


@pytest.mark.parametrize("text", [LINE, LINE.replace("Enemies", "Targets")])
def test_mapping_credit_is_ignite_times_caught_over_targets(monkeypatch, text):
    from builder.search import packs

    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    mods, notes, added = mechr1.ignite_spread_model(_Build([{"source": "passive:From the Ashes", "text": text}]),
                                                    _Main(), STATS)
    targets = objective.clear_estimate(STATS, 1.0)["targets"]
    caught = mechr1.ignite_spread_caught(1.5, targets, objective.PACK_SIZE, objective.PACK_RADIUS)
    credit = notes[0][objective.CLEAR_ADDED_NOTE]
    assert mods == [] and added == 0.0 and credit == pytest.approx(600.0 * caught / targets) and credit > 0
    assert notes[0]["entry"] == mechr1.IGNITE_SPREAD_ENTRY and "One hop" in notes[0]["basis"]


def test_boss_fight_reads_zero(monkeypatch):
    from builder.search import packs

    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    _, notes, added = mechr1.ignite_spread_model(_Build([{"source": "x", "text": LINE}], mapping=False), _Main(), STATS)
    assert added == 0.0 and notes[0]["value"] == 0


def test_no_ignite_or_no_line_reads_zero(monkeypatch):
    from builder.search import packs

    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    assert objective.CLEAR_ADDED_NOTE not in mechr1.ignite_spread_model(_Build([{"source": "x", "text": LINE}]), _Main(),
                                                                        {**STATS, "IgniteDPS": 0.0})[1][0]
    assert mechr1.ignite_spread_model(_Build([{"source": "x", "text": "nothing"}]), _Main(), STATS) == ([], [], 0.0)


def test_a_trap_gems_own_line_reads_on_that_main_only(monkeypatch):
    from builder.search import packs

    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    lines = [{"source": "gem:Brazier Trap", "text": LINE}]
    assert mechr1.ignite_spread_model(_Build(lines), _Main(), STATS) == ([], [], 0.0)
    trap = type("M", (), {"name": "Brazier Trap"})()
    assert mechr1.ignite_spread_model(_Build(lines), trap, STATS)[1][0][objective.CLEAR_ADDED_NOTE] > 0


def test_the_line_routes_to_the_model_and_stays_no_effect_for_pob():
    from builder.ledger import model_entry, translate

    assert model_entry(LINE).id == mechr1.IGNITE_SPREAD_ENTRY
    assert translate(LINE, tree=True)[0].id == "no-effect-spread-to-other-enemies"
