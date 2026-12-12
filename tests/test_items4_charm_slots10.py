"""(R10 ITEMS4, the manager's 11 Dec 18:55 ruling, revised on live evidence) Belts' Charm Slots under 1.0: the headline is
the live game's 'Has (1-2) Charm Slot' (RESEARCH110: 0 of 340 live 1.0 belts show 3; the trade site's stat range is 1-2),
and the 1.0 export's 'Has (1-3) Charm Slot' is a labelled row, never the headline. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import items10


def _belt(*implicits: str) -> SimpleNamespace:
    raw = "\n".join(["Some Belt", "Wide Belt", "LevelReq: 40", f"Implicits: {len(implicits)}", *implicits,
                     "+50 to maximum Life"])
    return SimpleNamespace(raw=raw, type="Belt", sub_type=None)


def test_the_headline_swaps_every_belt_to_one_to_two_slots():
    assert ("Has (1-3) Charm Slot", "Has (1-2) Charm Slot") in items10.BASE_IMPLICITS_10[("*", "Belt")]


def test_a_one_to_two_slot_belt_gets_the_exports_reading_as_a_labelled_unscored_row():
    rows = items10._charm_slot_rows({"Belt": _belt("Has (1-2) Charm Slot")})
    assert len(rows) == 1
    row = rows[0]
    assert row["confidence"] == "LOW" and "not scored" in row["value"]
    assert "Has (1-3) Charm Slot" in row["basis"] and "0 of 340" in row["basis"]
    assert items10.CHARM_SLOTS_OTHER_10 in row["basis"] and "UNVERIFIED" in row["basis"]


def test_no_row_for_a_fixed_slot_belt_or_no_belt():
    assert items10._charm_slot_rows({"Belt": _belt("Has 1 Charm Slot")}) == []
    assert items10._charm_slot_rows({"Belt": None}) == []
    assert items10._charm_slot_rows({}) == []
