"""PBEXPORT6 (the manager 13 Dec 07:30; RECHECK3E's pre-switch note): Rondel of Fragility's tool_uniques.json entry
RETIRES while PoB's 1.0 data overlay is the data in use (builder.pob.data10.active()): PoB's own 1.0 export then carries
its 1.0 text line for line (data/pob-bb52d6b368-d10-816839df), so the tool's copy would only duplicate it. On PoB's 0.5
data (no overlay in use) the entry still replaces PoB's 0.5 text ((30-50)% Damage, an OVERCOUNT under the 1.0 rules).
(The manager 13 Dec 07:41) 18 more entries retire the same way: every one whose 1.0 text PoB's 1.0 export carries
EXACT-LINE identical (variant / tag prefixes included). Voll's Protector and Bones of Ullr (a line on variants 2,3 in
ours, 2 only in PoB's) and Icefang Orbit (PoB's extra Poison line) differ: kept, for ITEMS14 with the 29 that differ.
Pure: the overlay switch is monkeypatched, no PoB."""
from __future__ import annotations

import pytest

from builder.data import tool_uniques, tool_uniques_for_rules
from builder.pob import data10

RONDEL = "Rondel of Fragility"
RETIRED = {RONDEL, "Seed of Cataclysm", "The Ordained", "Candlemaker", "Tidebreaker", "Ryslatha's Coil", "Glowswarm",
           "Revered Resin", "Surefooted Sigil", "Trampletoe", "Arakaali's Gift", "Enfolding Dawn", "Headhunter",
           "Irongrasp", "Runeseeker's Call", "Immaculate Adherence", "The Adorned", "The Unborn Lich", "Blackflame",
           "Tangletongue", "The Brass Dome", "Splinter of Lorrata", "Apron of Emiran", "Forgotten Warden",
           "Decree of Loyalty", "Foxshade", "Ab Aeterno", "Redemption"}  # (ITEMS17, 16 Dec: the overlay 27404403 carries its 1.0 text and base implicit; POE2T29302)
KEPT_DIFFER = {"Voll's Protector", "Bones of Ullr", "Icefang Orbit"}  # (not exact-line identical: ITEMS14)


def _names(monkeypatch, active: bool, rules: str | None = None) -> set[str]:
    monkeypatch.setattr(data10, "active", lambda: active)
    if rules is None:
        monkeypatch.delenv("POE2_RULES", raising=False)
    else:
        monkeypatch.setenv("POE2_RULES", rules)
    return {row["name"] for row in tool_uniques_for_rules()}


def test_the_marked_entries_are_the_nineteen_checked_ones():
    marked = {row["name"] for row in tool_uniques() if row.get("retire_with_overlay")}
    assert marked == RETIRED and not marked & KEPT_DIFFER
    for row in tool_uniques():
        if row["name"] in RETIRED:
            assert row["replaces"] and row.get("raw_1_0"), row["name"]


def test_each_marked_entry_is_exact_line_identical_to_pobs_1_0_copy():
    """The retirement condition, on the data: PoB's 1.0 overlay export holds every marked entry's 1.0 text line for line
    (variant / tag prefixes included), and nothing more (no line PoB's copy has that ours lacks)."""
    import json

    dump = data10.ROOT / "data" / "pob-bb52d6b368-d10-816839df" / "uniques.json"
    if not dump.is_file():
        pytest.skip("no dump of the 27353744 overlay")
    pob = {u["name"]: u["raw"] for u in json.loads(dump.read_text(encoding="utf-8"))["uniques"]}
    clean = lambda raw: [x.strip() for x in raw.splitlines() if x.strip()]
    for row in tool_uniques():
        if row.get("retire_with_overlay"):
            assert sorted(clean(row["raw_1_0"])) == sorted(clean(pob[row["name"]])), row["name"]
    for name in KEPT_DIFFER:  # (the three kept: they do differ)
        row = next(r for r in tool_uniques() if r["name"] == name)
        assert sorted(clean(row.get("raw_1_0") or row["raw"])) != sorted(clean(pob[name])), name


def test_rondel_replaces_pobs_text_while_no_overlay_is_in_use(monkeypatch):
    monkeypatch.setattr(data10, "active", lambda: False)
    rows = {row["name"]: row for row in tool_uniques_for_rules()}
    assert RONDEL in rows
    assert "(20-30)% increased Damage" in rows[RONDEL]["raw"]  # (the 1.0 text under the default 1.0 rules)
    assert RONDEL in _names(monkeypatch, False, "0.5")  # (and the 0.5 rules keep it too)


def test_the_marked_entries_retire_while_the_overlay_is_in_use(monkeypatch):
    names = _names(monkeypatch, True)
    assert not names & RETIRED and KEPT_DIFFER <= names
    assert _names(monkeypatch, False) - names == RETIRED  # (nothing else leaves)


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
    uniques = GameData().uniques
    rondels = [u for u in uniques if u["name"] == RONDEL]
    assert len(rondels) == 1
    for name in RETIRED:  # (one copy each: ours on 0.5 data, PoB's own over the overlay)
        assert sum(1 for u in uniques if u["name"] == name) == 1, name
    assert "(20-30)% increased Damage" in rondels[0]["raw"] and "(30-50)% increased Damage" not in rondels[0]["raw"]
