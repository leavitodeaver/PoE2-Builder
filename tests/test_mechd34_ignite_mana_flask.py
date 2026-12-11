"""(MECHD34) "Remove Ignite on you when you use a Mana Flask" (Blackfire Brew / Tempered Chalice, the 1.0 tree) ends the
boss's Ignite on you at the build's Mana Flask uses a second (assumptions.ignite_removals)."""
import pytest

from builder.search import assumptions, boss_hits

LINE = "Remove Ignite on you when you use a Mana Flask"


def test_the_mana_flask_line_joins_the_removals():
    warcry = lambda: (0.25, "w")  # noqa: E731
    rate, how = assumptions.ignite_removals(warcry, [], [LINE], lambda: 0.2)["Ignite"]
    assert rate == pytest.approx(0.2) and how.startswith("your next Mana Flask use")
    rate, how = assumptions.ignite_removals(warcry, [], [LINE, "Remove Ignite when you Warcry"], lambda: 0.2)["Ignite"]
    assert rate == pytest.approx(0.45) and "Mana Flask" in how and "Warcry" in how
    rate, how = assumptions.ignite_removals(warcry, [], [LINE], lambda: 0.0)["Ignite"]
    assert rate == 0.0 and "no Mana Flask use, 0" in how
    # without the line the Mana Flask isn't asked
    assert assumptions.ignite_removals(warcry, [], ["+10 to Strength"], lambda: 1 / 0) is None
    assert boss_hits.REMOVE_IGNITE_ON_MANA_FLASK.match("Remove Ignite when you use a Mana Flask")


def test_the_removal_shortens_the_bosss_ignite_on_you(monkeypatch):
    stats = {"_boss": "Arbiter of Ash", "AilmentThreshold": 1000, "FireTakenHit": 3000, "enemySkillTime": 1.0}
    plain = boss_hits.boss_ailments_on_you(stats)
    cut = boss_hits.boss_ailments_on_you(stats, removals={"Ignite": (0.5, "your next Mana Flask use (0.5 a second)")})
    assert 0 < cut["ignited"] < plain["ignited"]
    assert "removed by your next Mana Flask use" in cut["notes"][0]["basis"]


def test_the_chill_line_cuts_the_bosss_chill_on_you():
    """(TREAD3 CLAIMS row 405, Deep Chalice) the Chill on you, cut at the Mana Flask's uses."""
    assert boss_hits.REMOVE_CHILL_ON_MANA_FLASK.match("Remove Chill on you when you use a Mana Flask")
    stats = {"_boss": "Olroth, Origin of the Fall", "AilmentThreshold": 300, "ColdTakenHit": 3000,
             "enemySkillTime": 1.0, "Life": 600}
    plain, rows = boss_hits.boss_chill_on_you(dict(stats), [])
    cut, cut_rows = boss_hits.boss_chill_on_you({**stats, boss_hits.CHILL_REMOVAL_KEY: 2.0}, [])
    print(plain, cut, cut_rows[0]["basis"][:300])
    assert plain < 0 and plain < cut < 0  # (a slowdown: smaller with the removal)
    assert "removed by your next Mana Flask use" in cut_rows[0]["basis"]
