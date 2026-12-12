"""(R10 ITEMS4, the manager 12 Dec 05:14 / 05:34) Caged Mammoth, a new 1.0 unique glove (Titan Mitts) from its live trade
listings (RESEARCH111's uniques page, scratch/manager/research/uniques-1-0.json: 10 of 10 listings): in the 1.0 item pool
only, with the listings' lines; the two lines our models read are read, the two nothing reads are gap rows. Pure."""
from __future__ import annotations

import os
import re

import pytest

from builder.data import GameData, new_1_0_uniques

LINES = ["(80-110)% increased Armour", "Adds 10 to 15 Physical Damage to Attacks",
         "Aftershocks of Slam skills have (10-20)% chance to create Jagged Ground", "(20-30)% increased Glory generation",
         "Melee Skills have (25-75)% reduced Detonation Time",
         "10% Surpassing chance for Slam Skills you use yourself to cause an Aftershock"]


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


def test_in_the_1_0_pool_only_with_the_listings_lines():
    ten, five = _uniques("1.0"), _uniques("0.5")
    assert "Caged Mammoth" in ten and "Caged Mammoth" not in five
    assert "Caged Mammoth" in new_1_0_uniques()  # (priced as the 1.0 previews: unpriced, offered with no cap or in SSF)
    raw = ten["Caged Mammoth"]["raw"]
    lines = [re.sub(r"\{[^}]*\}", "", line).strip() for line in raw.splitlines()]
    assert "Titan Mitts" in lines and all(line in lines for line in LINES)


def test_the_glory_and_aftershock_lines_have_readers():
    from builder.search import models

    assert models.GLORY_INC.match("25% increased Glory generation")
    assert any(rx.match("10% Surpassing chance for Slam Skills you use yourself to cause an Aftershock")
               for rx, _, _ in models.AFTERSHOCK_LINES)


def test_the_unread_lines_are_gap_rows():
    from builder.ledger.coverage import tool_unique_gaps

    gaps = tool_unique_gaps()["Caged Mammoth"]
    assert "Aftershocks of Slam skills have (10-20)% chance to create Jagged Ground" in gaps
    # (ITEMS5, probe POE2T15229) PoB DOES read the Detonation line (DetonationTime INC -50 at the midpoint): not a gap
    assert "Melee Skills have (25-75)% reduced Detonation Time" not in gaps
