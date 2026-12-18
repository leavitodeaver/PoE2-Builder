"""(MECHR31, ROLLCHECK1's routed OVER) Thunderous Impact hits at the level PoB built it, with that level's numbers."""
from builder.search import mecha2

LINE = "Grants Skill: Level (1-20) Thunderous Impact"


def _groups(level):
    return [{"index": 3, "source": "Item:9:Thunderstep", "gems": [{"name": "Thunderous Impact", "level": level}]}]


def test_level_20_numbers_unchanged():
    assert mecha2.THUNDEROUS_IMPACT_BY_LEVEL[20] == (mecha2.THUNDEROUS_IMPACT_MULT,
                                                     mecha2.THUNDEROUS_IMPACT_DAMAGE["Physical"],
                                                     mecha2.THUNDEROUS_IMPACT_DAMAGE["Lightning"])
    assert sorted(mecha2.THUNDEROUS_IMPACT_BY_LEVEL) == list(range(1, 21))
    mults = [mecha2.THUNDEROUS_IMPACT_BY_LEVEL[lv][0] for lv in range(1, 21)]
    assert mults == sorted(mults)


def test_level_is_pobs_built_level():
    assert mecha2.thunderous_impact_level(_groups(15), [LINE])[0] == 15
    lv, how = mecha2.thunderous_impact_level(_groups(20), ["Grants Skill: Level 12 Thunderous Impact"])
    assert lv == 12
    lv, how = mecha2.thunderous_impact_level([], [LINE])
    assert lv == 20 and "UNVERIFIED" in how
    assert mecha2.thunderous_impact_level(_groups(7), [])[0] == 7


class _Build:
    def __init__(self):
        self.args = None

    def call(self, method, **kw):
        self.args = kw
        return {"AverageDamage": 100.0}


def test_hit_and_basis_at_the_level():
    b = _Build()
    mecha2.thunderous_impact_hit(b, 15)
    assert b.args["mult"] == 3.1 and b.args["damage"] == {"Physical": [99, 149], "Lightning": [25, 472]}
    mecha2.thunderous_impact_hit(b)
    assert b.args["mult"] == 4.87
    dps, notes = mecha2.thunderous_impact_dps(2.0, {"AverageDamage": 100.0}, "x", 15, "level 15, as PoB built it")
    assert dps == 200.0 and "310% Attack Damage, 99-149 Physical + 25-472 Lightning" in notes[0]["basis"]
    assert "level 15, as PoB built it" in notes[0]["basis"]


def test_storm_caster_row_says_a_roll_not_level_5():
    """(MECHR31, ROLLCHECK1 item 2) the GAP row: the grant's level is a roll up to 20; no 'gem level 5'."""
    from builder import rules10
    from builder.search import models
    orig = rules10.on
    rules10.on = lambda: True
    try:
        row = models.storm_caster_gap_row({"Belt": "Rarity: UNIQUE\nByrnabas\nWide Belt\nCannot be Shocked\n"})
    finally:
        rules10.on = orig
    assert row and "Level (1-20) Storm Caster" in row["basis"] and "level 5" not in row["basis"]
    assert "no item line grants it" not in row["basis"]
