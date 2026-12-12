"""SEARCH69 (COV78's bt01 F2 via the manager 9 Dec 05:37): PoB's "You cannot pay Life costs of skills while You have
Energy Shield and have Eternal Life allocated" (output.EternalLifeWarning) is a hard limit, as an unpayable cost is.
bt01 carried The Covenant ("Skills Gain 100% of Mana Cost as Extra Life Cost") beside Lich's Eternal Life and 2,967 ES.
Real PoB: POE2T16926 (bt01 reads the deficit), POE2T16927 (The Covenant as a what-if carries it: bridge setCostShort)."""
from types import SimpleNamespace

from builder.request.schema import DefenceStyle
from builder.search.objective import ETERNAL_LIFE_WARNING, Objective

LABEL = "Skill costs: Life costs can't be paid with Eternal Life and Energy Shield"


def limits(stats):
    o = SimpleNamespace(penalties=[], points_slack=0, groups_enforced=False, style=DefenceStyle.ANY)
    return [d for d in Objective._deficits(o, stats) if d[2] is True]


def test_the_eternal_life_warning_is_a_hard_limit():
    assert (LABEL, 1.0, True) in limits({ETERNAL_LIFE_WARNING: True})


def test_no_warning_or_no_field_is_no_limit():
    assert not [d for d in limits({ETERNAL_LIFE_WARNING: False}) if d[0] == LABEL]
    assert not [d for d in limits({}) if d[0] == LABEL]
