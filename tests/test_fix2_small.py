"""FIX2's small mends of 30 Dec: the Critical Hit in the past 8 seconds (U343), the Glory a banner brings to the fight (U345), Maim and
its like from your other skills' hits (U353), and what holds at once inside an Open Weakness (U354). No Path of Building."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, missing3
from builder.search.conditions import Conditions

# --- U343: "if you've dealt a Critical Hit in the past 8 seconds"

RARE_CRITS = {"Speed": 0.5, "HitChance": 100.0, "CritChance": 2.5}  # a Critical Hit every 80 s


def test_a_critical_hit_in_the_past_8_seconds_has_its_own_share():
    four, eight = conditions.crit_recently_share(RARE_CRITS), conditions.crit_recently_share(RARE_CRITS, 8.0)
    assert 0 < four < conditions.SWITCH_ON < eight < 2 * four + 1e-9  # (the line gave nothing here before)
    assert conditions.crit_in_eight_share({**RARE_CRITS, "_crit_eight_line": True}) == eight
    assert conditions.crit_in_eight_share(RARE_CRITS) == 0.0  # no line of the build asks


def test_another_skills_critical_hits_count_for_the_8_seconds():
    side = {"name": "Bone Cage", "hits": 0.2, "crits": 0.02}
    alone = conditions.crit_recently_share(RARE_CRITS, 8.0)
    assert conditions.crit_recently_share({**RARE_CRITS, "_side_rows": [side]}, 8.0) > alone


@pytest.mark.parametrize("line, asks", [
    ("30% increased Spell Damage if you've dealt a Critical Hit in the past 8 seconds", True),
    ("Skills that have dealt a Critical Hit in the past 8 seconds deal 20% more Damage", True),
    ("20% increased Attack Speed if you've crit in the past 8 seconds", True),
    ("30% increased Spell Damage if you've dealt a Critical Hit Recently", False),
    ("30% increased Damage if you haven't dealt a Critical Hit in the past 4 seconds", False),
])
def test_which_lines_ask_for_the_8_seconds(line, asks):
    assert bool(conditions.CRIT_EIGHT_LINE.search(line)) is asks


def test_the_8_seconds_box_stays_off_beside_a_4_seconds_box():
    """Each of those sets the same condition in Path of Building, so the line comes with it."""
    assert conditions.CRIT_EIGHT_VAR in {c.var for c in conditions.CONDITIONS}
    assert conditions.crit_eight_covered({"conditionCritRecently": (True, "x")})
    assert conditions.crit_eight_covered({"conditionSkillCritRecently": (True, "x")})
    assert not conditions.crit_eight_covered({"conditionCritRecently": (False, "x")})
    assert not conditions.crit_eight_covered({conditions.CRIT_EIGHT_VAR: (True, "x")})
