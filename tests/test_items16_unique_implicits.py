"""ITEMS16 (13 Dec 2026; ITEMS14's scratch/items14/stale.md, poe.ninja 13 Dec): under the 1.0 rules a unique whose PoB text
has no "Implicits:" line gets its base's new 1.0 implicit (items10.unique_implicits_10), as its live listings carry it;
Winter's Bite carries its three live lines (unique_lines10). The 0.5 rules: unchanged."""
from __future__ import annotations

import os

import pytest

from builder.data import GameData
from builder.search import items10

NEW = {  # unique -> its base's 1.0 implicit, on every live listing (poe.ninja 13 Dec)
    "Lioneye's Glare": "Mark Skills have +1 to Limit",
    "Matsya": "Freeze you inflict can be Consumed +1 times before being removed",
    "Nebuloch": "Gain 1 Reckoning when Hit by an Enemy",
    "Collapsing Horizon": "You can apply an additional Curse",
    "The Fallen Formation": "(15-20)% increased Cooldown Recovery Rate",
}
WINTER = ["Hits with this Weapon Impale Frozen Enemies 5 times",
          "Treat Cold Damage as though it was Physical for determining Impale Magnitude",
          "(40-50)% less Freeze Duration on Enemies"]  # (ITEMS23: UniqueWintersBiteFreezeDuration1 -50..-40)


def _uniques(rules: str) -> dict[str, dict]:
    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    try:
        return {u["name"]: u for u in GameData().uniques}
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


def test_a_unique_without_an_implicits_line_gets_its_1_0_base_implicit():
    ten, five = _uniques("1.0"), _uniques("0.5")
    for name, line in NEW.items():
        lines = ten[name]["raw"].splitlines()
        k = lines.index("Implicits: 1")
        assert lines[k + 1] == line, name
        assert all(not x.startswith(("Variant:", "League:", "Source:")) for x in lines[k:]), name  # (after the header)
        assert not any(x.startswith("Implicits:") for x in five[name]["raw"].splitlines()), name
        assert line not in five[name]["raw"], name


def test_the_header_end():
    assert items10._header_end(["Lioneye's Glare", "Heavy Bow", "League: x", "Variant: a", "Variant: b", "line"]) == 5
    assert items10._header_end(["Rarity: UNIQUE", "N", "B", "Source: s", "line"]) == 4
    assert items10._header_end(["N"]) is None


def test_winters_bite_carries_its_live_lines():
    """Winter's Bite is a 1.0-only tool_uniques.json entry (the poe2db card's lines + the three live ones)."""
    from builder.ledger.coverage import tool_unique_gaps

    ten, five = _uniques("1.0"), _uniques("0.5")
    assert set(WINTER) <= set(ten["Winter's Bite"]["raw"].splitlines()) and "Winter's Bite" not in five
    gaps = tool_unique_gaps().get("Winter's Bite", frozenset())
    # (the two Impale lines parse under neither data, POE2T26033 / 26034: named gaps; the drawback parses there but isn't
    # measured as applied, so the gap list may name it too)
    assert {WINTER[0], WINTER[1]} <= gaps
