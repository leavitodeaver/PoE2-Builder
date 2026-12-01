"""(MECHC82; AUDIT48 A48-17, an UNDERCOUNT) The charge, Rage, Mark and Glory readers take a side row's hits a use
(MECH-A's "per_use" on side_hit_rows' rows; conditions.SIDE_PER_USE's note). Pure: no PoB."""
import pytest

from builder.search import conditions as c
from builder.search import models

SIDE = {"name": "Side", "hits": 2.0, "crits": 0.5, "melee": False, "flagged": False, "how": "Side 2.00 hits/s"}


def test_side_sum_modes():
    """'one' keeps the rows' figures; 'hit' counts each of a use's hits; 'use' one event a use, crits at its chance."""
    row = {**SIDE, "per_use": 3.0}
    stats = {"_side_rows": [row]}
    assert c._side_sum(stats)[:2] == (2.0, 0.5)
    assert c._side_sum(stats, per="hit")[:2] == (pytest.approx(6.0), pytest.approx(1.5))
    hits, crits, *_ = c._side_sum(stats, per="use")
    assert hits == pytest.approx(2.0) and crits == pytest.approx(2.0 * (1 - 0.75 ** 3))
    # without MECH-A's field every mode reads the rows as before (nothing moves until MECH124 lands)
    plain = {"_side_rows": [SIDE]}
    assert c._side_sum(plain, per="hit")[:4] == c._side_sum(plain, per="use")[:4] == c._side_sum(plain)[:4]


def test_unflagged_charge_lines_take_the_uses_chance_and_flagged_each_hit():
    """An unflagged side skill gains one charge a use at most: its k hits raise the chance (1 - (1 - p)^k), never the
    count; a flagged skill's every hit may grant (x k)."""
    hit = "20% chance to gain a Frenzy Charge on Hit"
    crit = "20% chance to gain a Power Charge on Critical Hit"
    base = {"Speed": 1.0, "HitChance": 100.0, "CritChance": 10.0, "_side_rows": [SIDE]}
    three = {**base, "_side_rows": [{**SIDE, "per_use": 3.0}]}
    one = c._side_hit_gains([(hit, "Frenzy", c._charge_rate(hit, "Frenzy", base))], base)[0][2][0]
    got = c._side_hit_gains([(hit, "Frenzy", c._charge_rate(hit, "Frenzy", three))], three)[0]
    assert one == pytest.approx(0.2 * 2.0)
    assert got[2][0] == pytest.approx(2.0 * (1 - 0.8 ** 3)) and "x2.44" in got[2][1]
    got = c._side_hit_gains([(crit, "Power", c._charge_rate(crit, "Power", three))], three)[0][2][0]
    assert got == pytest.approx(2.0 * (1 - (1 - 0.2 * 0.25) ** 3))
    # two joined lines: still at most one a use: 2 uses/s x (1 - (0.5 x 0.5)^3)
    two = ["50% chance to gain a Frenzy Charge on Hit", "50% chance to gain a Frenzy Charge on Hit "]
    got = c._side_hit_gains([(t, "Frenzy", c._charge_rate(t, "Frenzy", three)) for t in two], three)
    assert sum(g[2][0] for g in got) == pytest.approx(2.0 * (1 - 0.25 ** 3))
    # a flagged side skill: each of its 3 hits a use may grant, the lines added: 2 x 3 x (0.5 + 0.5)
    flag = {**base, "_side_rows": [{**SIDE, "flagged": True, "per_use": 3.0}]}
    got = c._side_hit_gains([(t, "Frenzy", c._charge_rate(t, "Frenzy", flag)) for t in two], flag)
    assert sum(g[2][0] for g in got) == pytest.approx(6.0)


def test_glory_counts_a_use_once_with_its_ailment_chances_raised():
    """Glory's 0.5 s lock: a use's hits are one event; its Ignite / Shock / Chill / Poison chances the use's."""
    row = {**SIDE, "types": ["Fire"], "ignite": 0.3, "shock": 0.0, "chill": 0.1, "poison": 0.0, "per_use": 2.0}
    used = c._glory_use(row)
    assert used["ignite"] == pytest.approx(1 - 0.7 ** 2) and used["chill"] == pytest.approx(1 - 0.9 ** 2)
    events = models.glory_row_events({**used, "attack": True})
    assert events["attack hit"] == pytest.approx(2.0) and events["elemental hit"] == pytest.approx(2.0)
    assert events["ignite"] == pytest.approx(2.0 * 0.51)
    assert c._glory_use({**row, "per_use": 1.0}) == {**row, "per_use": 1.0}  # (one hit a use: unchanged)


def test_mark_activation_counts_each_crit_of_a_use():
    """A Mark's activation ("The next Critical Hit the target receives") reads each crit (x k), still capped at the
    Mark's re-applications."""
    row = {**SIDE, "per_use": 3.0}
    assert c._side_sum({"_side_rows": [row]}, per="hit")[1] == pytest.approx(1.5)


def test_rage_counts_a_use_once_under_its_lock():
    """"Only one Hit every 0.5 seconds can cause you to gain Rage": a use's hits are one gain; a crit line takes the
    use's chance to crit."""
    side = {**SIDE, "hits": 0.5, "crits": 0.1}
    for k, on_hit, on_crit in ((1.0, 0.5, 0.1), (3.0, 0.5, 0.5 * (1 - 0.8 ** 3))):
        stats = {"Speed": 0.0, "HitChance": 100.0, "CritChance": 0.0, "MaximumRage": 30,
                 "_side_rows": [{**side, "per_use": k}]}
        assert c._rage_gain("Gain 5 Rage on Hit", dict(stats), True)[1] == pytest.approx(on_hit)
        assert c._rage_gain("Gain 5 Rage on Critical Hit", dict(stats), True)[1] == pytest.approx(on_crit)
