"""MECHR21: Eviscerate's "You cannot gain Frenzy Charges while using this Skill" (cannot_gain_frenzy_charges_during_skill)
is applied as Ferocity's _main_no_frenzy: the main's own hits feed no Frenzy line, the build's other skills' hits
(_side_hit_gains) and timed gains still do. Pure: no PoB."""
import pytest

from builder.search import conditions as c

HIT = "20% chance to gain a Frenzy Charge on Hit"
SIDE = {"name": "Side", "hits": 2.0, "crits": 0.5, "melee": True, "flagged": False, "how": "Side 2.00 hits/s"}


def test_the_stat_is_read_into_the_main_bar():
    assert c.NO_FRENZY_DURING_STAT == "cannot_gain_frenzy_charges_during_skill"


def test_eviscerate_own_hits_make_none_but_side_hits_feed_it():
    stats = {"Speed": 1.5, "HitChance": 100.0, "CritChance": 10.0, "_side_rows": [SIDE],
             "_main_no_frenzy": c.NO_FRENZY_DURING_STAT}
    own = c._charge_rate(HIT, "Frenzy", stats)
    assert own[0] == 0.0 and c.NO_FRENZY_DURING_STAT in own[1]
    side = c._side_hit_gains([(HIT, "Frenzy", own)], stats)
    assert len(side) == 1 and side[0][2][0] == pytest.approx(0.2 * 2.0)
    # (without a side hitter: nothing reaches it, so r10_gemr1.eviscerate_for scores x0: it can't be used)
    assert c._side_hit_gains([(HIT, "Frenzy", own)], {**stats, "_side_rows": []}) == []


def test_timed_gains_still_count():
    stats = {"Speed": 1.5, "HitChance": 100.0, "_main_no_frenzy": c.NO_FRENZY_DURING_STAT}
    assert c._charge_rate("Gain a Frenzy Charge every 4 seconds", "Frenzy", stats)[0] == pytest.approx(0.25)
