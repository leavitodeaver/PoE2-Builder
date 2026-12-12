"""SEARCH71 (SEARCHD13's 17149 via the manager 9 Dec 20:29): the play guide's press row says the rate the player-time
ledger GRANTS (models.TIME_USES), not the rate the search asked: a press given 0% of the fight reads "not pressed" and
adds nothing; a cut one reads the granted rate. Pure."""
from types import SimpleNamespace


def _rows(monkeypatch, granted):
    from builder.search import inner, models

    monkeypatch.setattr(inner, "press_choices", lambda build: {"Spear Stab": 2.0})
    monkeypatch.setattr(inner, "duration_press_floor", lambda row: 0.0)
    scales = {} if granted is None else {models.TIME_USES + "Spear Stab": granted}
    search = SimpleNamespace(press_rows={"Spear Stab": {"without": 1000.0, "with": 1200.0, "row": {}}},
                             build=SimpleNamespace(objective=SimpleNamespace(press_scales=scales)))
    return inner.Search.press_guide_rows(search)


def test_a_press_the_ledger_gives_no_time_reads_not_pressed(monkeypatch):
    (row,) = _rows(monkeypatch, 0.0)
    assert "not pressed" in row["label"] and "don't spend time pressing Spear Stab" in row["play"]
    assert row["dps_with"] == row["dps_without"] == 1000.0 and row["change"] == 0.0 and row["counted"] is False


def test_a_cut_press_reads_the_granted_rate(monkeypatch):
    (row,) = _rows(monkeypatch, 0.5)
    assert "pressed 0.5 times a second" in row["label"] and "grants 0.5 of the 2 asked" in row["play"]


def test_without_a_ledger_entry_the_asked_rate_stays(monkeypatch):
    (row,) = _rows(monkeypatch, None)
    assert "pressed 2 times a second" in row["label"] and row["dps_with"] == 1200.0
    (full,) = _rows(monkeypatch, 2.0)
    assert "pressed 2 times a second" in full["label"] and "grants" not in full["play"]
