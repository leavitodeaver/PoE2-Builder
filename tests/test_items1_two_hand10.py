"""R10 ITEMS1: two-hand weapons' added damage rows ~9% lower in 1.0 (1.0.0 line 1435)."""
from __future__ import annotations

import pytest

from builder.search import items10


def test_scale(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    line = "Adds (40-55) to (80-95) Fire Damage"
    assert items10.scale_added_10("LocalAddedFireDamageTwoHand8", line) == "Adds (36-50) to (73-86) Fire Damage"
    assert items10.scale_added_10("LocalAddedFireDamageTwoHand8+Passion", "Adds 1 to 2 Cold Damage") == \
        "Adds 1 to 2 Cold Damage"
    assert items10.scale_added_10("LocalAddedFireDamage8", line) == line  # (one-hand / bow rows: as they are)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.scale_added_10("LocalAddedFireDamageTwoHand8", line) == line


def test_pool_rows(monkeypatch):
    from builder.data import GameData

    try:
        mods = GameData().mods["Item"]
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    monkeypatch.delenv("POE2_RULES", raising=False)
    old = {m["id"]: m["1"] for m in mods if items10.two_hand_added(m["id"])}
    new = {m["id"]: m["1"] for m in items10.mods_10(mods) if items10.two_hand_added(m["id"])}
    assert len(old) >= 36 and old.keys() == new.keys() and all(old[k] != new[k] for k in old if "(" in old[k])


def test_the_cut_stops_once_the_rows_read_as_10(monkeypatch):
    """(AUDIT67 A67-22) data whose fingerprint row isn't 0.5's (the 1.0 export, already cut) isn't cut again."""
    from builder.search import items10

    monkeypatch.delenv("POE2_RULES", raising=False)
    row = {"id": "LocalAddedFireDamageTwoHand5", "type": "Prefix", "1": "Adds (20-30) to (40-50) Fire Damage"}
    old = {"id": items10.TWO_HAND_05[0], "type": "Prefix", "1": items10.TWO_HAND_05[1]}
    new = {**old, "1": "Adds (34-50) to (57-86) Physical Damage"}
    try:
        assert items10.mods_10([old, row])[1]["1"] != row["1"]
        assert items10.mods_10([new, row])[1]["1"] == row["1"]
        assert items10.scale_added_10(row["id"], row["1"]) == row["1"]
    finally:
        items10.mods_10([old])
    assert items10._TWO_HAND_CUT is True
    assert "items10.TWO_HAND_ADDED_10 (guarded: TWO_HAND_05)" in items10.DROP_AT_EXPORT_10
