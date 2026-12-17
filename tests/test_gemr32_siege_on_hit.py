"""GEMR32 (the manager's A67-430 decision, 17 Dec 15:11): Siege of Sands' Sand Mirage hits trigger NO on-hit effect in
the headline (the low side; RESEARCH125 A4 leans yes, MEDIUM-LOW): the mirages' DPS MORE is damage a hit only (hit_cut
1, no hits a use for the hit readers); the on-hit reading (1 + n hits a use) is the labelled row. Pure."""
from builder.search import models
from builder.search import r10_gemr1 as g
from tests.test_gemr27_siege import _Build, _run


def test_headline_mirage_hits_feed_no_hit_reader(monkeypatch):
    assert g.SIEGE_MIRAGE_ON_HIT is False
    mods, notes = _run(monkeypatch, _Build("Siege of Sands"))
    more = next(m for m in mods if m["name"] == "DPS" and m["value"] > 0)
    assert models.HIT_CUT_PER_USE not in more and more["hit_cut"] == 1.0
    # (the readers: no hits-a-use factor, and the damage MORE is not read as a time change)
    assert models.hits_per_use_of(mods, None, "Siege of Sands") is None
    cut = models.hit_cut_of(mods, None, "Siege of Sands")
    time_part = [m for m in mods if m is not more]
    assert cut == (models.hit_cut_of(time_part, None, "Siege of Sands") or 1.0)
    basis = notes[0]["basis"]
    assert "trigger NO on-hit effect" in basis and "Row, their hits as yours for on-hit effects" in basis


def test_row_reading_gives_the_hits_a_use(monkeypatch):
    monkeypatch.setattr(g, "SIEGE_MIRAGE_ON_HIT", True)
    mods, notes = _run(monkeypatch, _Build("Siege of Sands"))
    more = next(m for m in mods if m["name"] == "DPS" and m["value"] > 0)
    stages = int(notes[0]["label"].split(": ")[1].split(" ")[0])
    assert more[models.HIT_CUT_PER_USE] == 1 + stages and "hit_cut" not in more
    assert "counted as yours for on-hit effects" in notes[0]["basis"]


def test_damage_is_the_same_both_ways(monkeypatch):
    a, _ = _run(monkeypatch, _Build("Siege of Sands"))
    monkeypatch.setattr(g, "SIEGE_MIRAGE_ON_HIT", True)
    b, _ = _run(monkeypatch, _Build("Siege of Sands"))
    assert [m["value"] for m in a] == [m["value"] for m in b]
