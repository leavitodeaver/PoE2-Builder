"""MECHR17: (A67-407 b, an UNDERCOUNT) a SIDE Shadow Extraction's Consume explosions leave Darkness Remnants for the
Ambush (side_engulf_darkness); (MECHR16's open / A67-404, an OVERCOUNT) Duplicity's Darkness reader takes off the
Engulfs a side Shadow Extraction Consumes first (duplicity_darkness). Pure: a stub build, the rates patched."""
from types import SimpleNamespace

import pytest

from builder.preview import duplicity as dup
from builder.preview import skills as ps
from builder.search import conditions, models
from tests.test_mechr16_engulf_side import _Build, _g, _live_ratios


@pytest.fixture(autouse=True)
def _rates(monkeypatch):
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices=None: (row.get("rate", 0.0), "stub", False))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    monkeypatch.setattr(models, "immobilise_rate", lambda stats, events: (stats.get("_imm", 0.1), "stub Immobilise"))
    monkeypatch.setattr(dup, "_group", lambda build, name: next(
        (g for g in build.groups if any(x["name"] == name for x in g["gems"])), None))


STATS = {"Speed": 2.0}
NULL = [_g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])]
NULL_ROWS = {(2, "Null Trap"): {"rate": 0.2}, (2, "Grasp of Darkness"): {"speed": 1.0, "totalDPS": 100.0}}
EXTRACTION = [_g(3, ["Shadow Extraction"], ["Shadow Extraction", "Backstab"])]


def test_side_extraction_consume_explosions_feed_the_darkness():
    # Null Trap 0.2 Engulfs/s; a side Shadow Extraction 0.3 uses/s: every use finds an Engulf (0.2 x 3 Consumes >= 0.3),
    # 0.3 Consume explosions/s (+3 Darkness each = 0.9); Null Trap's Engulfs left (0.1/s, 60% Engulfed) explode on the
    # Immobilises 0.06/s (+3 each = 0.18)
    rows = {**NULL_ROWS, (3, "Shadow Extraction"): {"rate": 0.3, "speed": 2.0, "totalDPS": 200.0}}
    b = _Build([_g(1, ["Earthquake"]), *NULL, *EXTRACTION], 1, rows)
    booms, gain, how = ps.side_engulf_darkness(b, "Earthquake", STATS)
    assert booms == pytest.approx(0.36) and gain == pytest.approx(1.08)
    assert "Consume explosions" in how and "Null Trap" in how
    assert ps.side_extraction_booms(b, SimpleNamespace(name="Earthquake"), STATS)[0] == pytest.approx(0.3)


def test_side_extraction_without_an_engulf_makes_no_remnant():
    rows = {(3, "Shadow Extraction"): {"rate": 0.3, "speed": 2.0, "totalDPS": 200.0}}
    b = _Build([_g(1, ["Earthquake"]), *EXTRACTION], 1, rows)
    assert ps.side_engulf_darkness(b, "Earthquake", STATS) == (0.0, 0.0, "")


def test_an_extraction_main_is_its_own_notes():
    rows = {**NULL_ROWS, (3, "Shadow Extraction"): {"rate": 0.3}}
    b = _Build([*EXTRACTION, *NULL], 3, rows)
    assert ps.side_extraction_booms(b, SimpleNamespace(name="Shadow Extraction"), STATS) == (0.0, "")


def test_duplicity_darkness_unchanged_without_a_side_extraction():
    b = _Build([_g(1, ["Earthquake"]), _g(4, ["Duplicity"])], 1, {})
    got = ps.duplicity_darkness(b, "Earthquake", STATS, 0.1)
    explosions, boom = dup.engulf_explosions(STATS, "Earthquake", 0.1)
    assert got == (explosions, boom, *dup.darkness_gain(STATS, "Earthquake", 0.1, explosions))
    assert explosions == pytest.approx(0.06)


def test_duplicity_darkness_takes_off_what_a_side_extraction_consumes(monkeypatch):
    # half the Engulfs go to the side Shadow Extraction: Duplicity's 0.1 triggers/s -> 0.05 left, 30% Engulfed:
    # 0.1 Immobilises/s x 30% = 0.03 explosions/s, +3 Darkness each
    monkeypatch.setattr(ps, "engulfs_left", lambda build, main, stats: (0.5, 0.2, "half Consumed (A67-404)"))
    b = _Build([_g(1, ["Earthquake"]), _g(4, ["Duplicity"])], 1, {})
    explosions, boom, gain, _gained = ps.duplicity_darkness(b, "Earthquake", STATS, 0.1)
    assert explosions == pytest.approx(0.03) and gain == pytest.approx(0.09) and "A67-404" in boom


def test_a67_407_a_ratios_follow_the_gem_levels():
    # (A67-407 a) Shadow Extraction at 11 and Null Trap at 20: Backstab 1.81 / 1.21, explosion 1.02 / 1.21 (1.0 data)
    def grp(i, name, level):
        g = _g(i, [name])
        g["gems"][0]["level"] = level
        return g
    b = _Build([grp(1, "Earthquake", 20), grp(2, "Shadow Extraction", 11), grp(3, "Null Trap", 20)], 1, {})
    back, boom, how = ps.extraction_ratios(b)
    # (REL11: against the live build's own multipliers; the numbers above are 1.0.0's, held by its typed tables)
    want = _live_ratios(11)
    assert back == pytest.approx(want[0]) and boom == pytest.approx(want[1]) and "level 11" in how
    assert (ps.BACKSTAB_MULT[10], ps.EXTRACTION_MULT[10], ps.GRASP_MULT[19]) == (1.81, 1.21, 1.02)
    # no gem level read: level 20 for both
    back20, boom20, how20 = ps.extraction_ratios(_Build([_g(1, ["Earthquake"])], 1, {}))
    want = _live_ratios(20)
    assert back20 == pytest.approx(want[0]) and boom20 == pytest.approx(want[1]) and "none read" in how20
    assert (ps.BACKSTAB_MULT[19], ps.EXTRACTION_MULT[19]) == (2.81, 1.87)
    assert len(ps.EXTRACTION_MULT) == len(ps.BACKSTAB_MULT) == len(ps.GRASP_MULT) == 40
    assert ps._at(ps.GRASP_MULT, 99) == ps.GRASP_MULT[-1] and ps._at(ps.GRASP_MULT, 1) == ps.GRASP_MULT[0]


def test_main_extraction_consume_explosions_feed_the_darkness(monkeypatch):
    # (the manager 04:40 item 2) a MAIN Shadow Extraction at 2 uses/s; Null Trap 0.2 Engulfs/s x 3 Consumes = 0.6
    # Backstabs/s (30% of uses), each exploding: +3 Darkness each = 1.8 a second
    b = _Build([*EXTRACTION, *NULL], 3, NULL_ROWS)
    booms, gain, how = ps.side_engulf_darkness(b, "Shadow Extraction", STATS)
    assert booms == pytest.approx(0.6) and gain == pytest.approx(1.8) and "the main skill" in how
    assert ps.main_extraction_booms(b, SimpleNamespace(name="Earthquake"), STATS) == (0.0, "")
