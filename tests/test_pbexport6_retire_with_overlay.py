"""PBEXPORT6 (the manager 13 Dec 07:30; RECHECK3E's pre-switch note): Rondel of Fragility's tool_uniques.json entry
RETIRES while PoB's 1.0 data overlay is the data in use (builder.pob.data10.active()): PoB's own 1.0 export then carries
its 1.0 text line for line (data/pob-bb52d6b368-d10-816839df), so the tool's copy would only duplicate it. On PoB's 0.5
data (no overlay in use) the entry still replaces PoB's 0.5 text ((30-50)% Damage, an OVERCOUNT under the 1.0 rules).
Pure: the overlay switch is monkeypatched, no PoB."""
from __future__ import annotations

import pytest

from builder.data import tool_uniques, tool_uniques_for_rules
from builder.pob import data10

RONDEL = "Rondel of Fragility"


def _names(monkeypatch, active: bool, rules: str | None = None) -> set[str]:
    monkeypatch.setattr(data10, "active", lambda: active)
    if rules is None:
        monkeypatch.delenv("POE2_RULES", raising=False)
    else:
        monkeypatch.setenv("POE2_RULES", rules)
    return {row["name"] for row in tool_uniques_for_rules()}


def test_rondel_is_the_only_entry_marked_to_retire_with_the_overlay():
    marked = [row["name"] for row in tool_uniques() if row.get("retire_with_overlay")]
    assert marked == [RONDEL]
    row = next(row for row in tool_uniques() if row["name"] == RONDEL)
    assert row["replaces"] and row.get("raw_1_0")


def test_rondel_replaces_pobs_text_while_no_overlay_is_in_use(monkeypatch):
    monkeypatch.setattr(data10, "active", lambda: False)
    rows = {row["name"]: row for row in tool_uniques_for_rules()}
    assert RONDEL in rows
    assert "(20-30)% increased Damage" in rows[RONDEL]["raw"]  # (the 1.0 text under the default 1.0 rules)
    assert RONDEL in _names(monkeypatch, False, "0.5")  # (and the 0.5 rules keep it too)


def test_rondel_retires_while_the_overlay_is_in_use(monkeypatch):
    names = _names(monkeypatch, True)
    assert RONDEL not in names
    every = {row["name"] for row in tool_uniques()}
    assert names == {n for n in every if n != RONDEL} & names  # (nothing else leaves)
    assert _names(monkeypatch, False) - names == {RONDEL}


OVERLAY = data10.OUT_DIR / "game-27353744"


@pytest.mark.parametrize("active", [False, True])
def test_gamedata_offers_one_rondel_either_way(monkeypatch, active):
    """The real switch: with the overlay forced on GameData reads the overlay's dump, whose Rondel is PoB's own 1.0
    copy (the entry retired); off, the 0.5 dump with the entry's 1.0 text. Exactly one Rondel, with the 1.0 Damage line."""
    if active and not (OVERLAY / "manifest.json").is_file():
        pytest.skip("no 1.0 overlay game-27353744")
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setenv("POE2_POB_DATA", "1.0" if active else "off")
    monkeypatch.setenv("POE2_POB_DATA_DIR", str(OVERLAY) if active else "off")
    assert data10.active() is active
    from builder.data import GameData, data_dir

    if not (data_dir() / "uniques.json").is_file():
        pytest.skip(f"no game-data dump {data_dir().name}")
    rondels = [u for u in GameData().uniques if u["name"] == RONDEL]
    assert len(rondels) == 1
    assert "(20-30)% increased Damage" in rondels[0]["raw"] and "(30-50)% increased Damage" not in rondels[0]["raw"]
