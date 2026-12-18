"""MECHR34: "Generate N Glory when you kill an enemy" (Weapon Mastery: Ruin; Jade / Akoyan Club) feeds every Glory skill at
the enemies the build kills a second (a lone boss: 0)."""
from builder.search import models

LINE = "Generate 1 Glory when you kill an enemy"


def test_line_read():
    assert models.glory_lines([LINE])["kill"] == 1
    assert models.glory_lines(["Generate 1 Glory when Hit by an Enemy"])["kill"] == 0
    assert models.glory_lines(["Supported Skills generate 1 Glory when you kill an enemy"])["kill"] == 0


def _plan(kills):
    stats = {"Speed": 1.0, "TotalDPS": 100.0, "AverageHit": 100.0}
    if kills is not None:
        stats[models.GLORY_KILLS_KEY] = (kills, "adds")
    name = next(n for n, v in models.GLORY_SKILLS.items() if n not in models.GLORY_FROM_LIFE)
    return name, models.glory_plan([name], stats, None, [], [LINE])


def test_no_kills_no_glory_said():
    name, (plan, how) = _plan(0.0)
    assert "when you kill an enemy': 0" in how
    name, (plan_none, how_none) = _plan(None)
    assert "kill rate wasn't read" in how_none


def test_kills_feed_glory():
    name, (plan0, _h0) = _plan(0.0)
    name, (plan1, how1) = _plan(2.0)
    assert plan1.get(name, (0.0, 0))[0] > plan0.get(name, (0.0, 0))[0]
    assert "from kills (2.00 enemies killed/s" in how1
