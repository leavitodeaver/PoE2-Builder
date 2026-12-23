"""(ROLES18 for TRAIN191; A67-545 and its class, OVERCOUNTS) A pressed skill whose Mana or Life pays only part of its uses
gives only that part: a side Orb of Storms' bolts, the bolts the main skill's own unpaid casts fired, and every reader of what
a skill's uses give (models.granted_use_rate). No PoB."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, press_charge

ORB = {"index": 2, "name": "Orb of Storms", "speed": 1.25, "duration": 12.0, "castTime": 0.8, "orbMaxHits": 6,
       "orbBoltFrequency": 4000}
SPARK = {"index": 1, "name": "Spark", "speed": 0.2, "spell": True}
MACE = {"index": 1, "name": "Boneshatter", "speed": 1.5}


def test_a_held_orb_fires_the_bolts_of_the_orbs_it_pays_for():
    # beside an attack: timer bolts, 3 an Orb of 12 s + 0.8 s; 47% of the Orbs paid = 47% of the bolts (before: all)
    whole, _ = models.press_model([MACE, ORB], 1, {2})
    held, notes = models.press_model([MACE, {**ORB, press_charge.POOL_FIT: 0.47}], 1, {2})
    assert whole["Orb of Storms"] == pytest.approx(3 / 12.8 / 1.25)
    assert held["Orb of Storms"] == pytest.approx(0.47 * whole["Orb of Storms"])
    # once, not twice: its time follows the same share
    assert 1 - held["Boneshatter"] == pytest.approx(0.47 * (1 - whole["Boneshatter"]))
    note = next(n for n in notes if n["label"].startswith("Orb of Storms: bolts"))
    assert "held to x0.470" in note["value"] and "fires no bolts" in note["basis"]


def test_every_reader_of_the_orb_sees_the_held_orb():
    rows = [MACE, {**ORB, press_charge.POOL_FIT: 0.5}]
    presses, bolts, _ = models.side_orbs(rows, 1, {2})[2]
    assert presses == pytest.approx(0.5 / 12.8) and bolts == pytest.approx(0.5 * 3 / 12.8)
    assert models.orbs_per_second(rows, 1, {2}) == {2: pytest.approx(0.5 / 12.8)}


def test_the_mains_unpaid_casts_fire_no_bolts():
    # Spark at 0.2 casts a second fires 2.4 of the 5.4 bolts; its Mana pays a quarter of its casts: 0.6 + 3 (before: 5.4)
    _, whole, _ = models.orb_cycle(ORB, SPARK, 0.0)
    _, held, _ = models.orb_cycle(ORB, {**SPARK, press_charge.POOL_FIT: 0.25}, 0.0)
    assert whole == pytest.approx(5.4 / 12.8) and held == pytest.approx(3.6 / 12.8)
    assert models.orb_cycle(ORB, {**SPARK, press_charge.POOL_FIT: 0.0}, 0.0)[1] == pytest.approx(3 / 12.8)


def test_another_held_spell_fires_the_bolts_of_its_paid_casts():
    bomb = {"index": 3, "name": "Frost Bomb", "speed": 1.0, "cooldown": 6.0, "castTime": 0.5, "spell": True}
    whole = models.side_orbs([MACE, ORB, bomb], 1, {2, 3})[2][1]
    held = models.side_orbs([MACE, ORB, {**bomb, press_charge.POOL_FIT: 0.5}], 1, {2, 3})[2][1]
    assert whole == pytest.approx((2 + 3) / 12.8) and held == pytest.approx((1 + 3) / 12.8)


@pytest.mark.parametrize("fit,want", [(None, 1.0), (0.25, 0.25), (0, 0.0), (-1, 0.0), (3, 1.0)])
def test_pool_fit_is_a_share(fit, want):
    assert press_charge.pool_fit({} if fit is None else {press_charge.POOL_FIT: fit}) == want
    assert press_charge.pool_fit(None) == 1.0


def test_granted_uses_are_the_asked_uses_at_the_share_granted():
    row = {"index": 3, "name": "Frost Bomb", "speed": 1.0, "cooldown": 6.0, "castTime": 0.5}
    asked = models.press_use_rate(row, None)[0]
    assert models.granted_use_rate(row, models.PressChoices({}))[0] == models.granted_use_rate(row, None)[0] == asked > 0
    uses, how, _ = models.granted_use_rate(row, models.PressChoices({}, fits={"Frost Bomb": 0.25}))
    assert uses == pytest.approx(asked / 4) and "held to 25%" in how
    # the search's own rate and its fit together, each once
    uses = models.granted_use_rate(row, models.PressChoices({"Frost Bomb": 0.1}, fits={"Frost Bomb": 0.5}))[0]
    assert uses == pytest.approx(models.press_use_rate(row, 0.1)[0] / 2)


def test_a_held_infusion_or_remnant_source_makes_what_it_pays_for():
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={models.PRESS_FIT + "Siphon Elements": 0.8}))
    assert assumptions.source_fit(build, "Siphon Elements") == 0.8
    setattr(build, assumptions.PRESS_MANA_HELD_ATTR, {"Siphon Elements": 0.3})  # (the ledger's 0.8 is in it already)
    assert assumptions.source_fit(build, "Siphon Elements") == 0.3
    assert assumptions.source_fit(build, "Frost Bomb") == 1.0
    setattr(build, assumptions.REMNANT_PART, {"Siphon Elements": 0.2})  # the player's own smaller choice
    assert assumptions.source_fit(build, "Siphon Elements") == 0.2


def test_the_mains_row_carries_its_paid_share_and_loses_it_again(monkeypatch):
    monkeypatch.setattr(press_charge, "PAY_ORDER", True)
    me = SimpleNamespace(build=SimpleNamespace(objective=SimpleNamespace(entry_scales={}), main_cost_cut=0.2,
                                               main_cost_cut_charged=0.175), pool_held={"Orb of Storms": 0.47}, pool_entries={})
    rows = [{**SPARK}, {**ORB}]
    assumptions.Assumptions.hold_pressed_rows(me, rows, 1, {1, 2})
    assert rows[0][press_charge.POOL_FIT] == 0.175 and rows[1][press_charge.POOL_FIT] == 0.47
    me.build.main_cost_cut = me.build.main_cost_cut_charged = None  # (the Mana pays everything again)
    me.pool_held = {}
    assumptions.Assumptions.hold_pressed_rows(me, rows, 1, {1, 2})
    assert press_charge.POOL_FIT not in rows[0] and press_charge.POOL_FIT not in rows[1]



@pytest.mark.parametrize("worth,early", [(0.4, 0.0), (0.5, 0.0), (0.8, 0.3), (1.0, 0.5), (1.5, 1.0), (4.0, 1.0)])
def test_a_press_near_a_tie_with_the_main_is_paid_first_in_part(worth, early):
    """The main asks 100 and deals 1 a Mana; the press asks 10. Not required, its rest waits for what the main leaves."""
    press = press_charge.Claim(10.0, 10.0 * worth)
    paid = press_charge.pay_order(30.0, 100.0, 100.0, [press])
    assert paid.fits == [pytest.approx(early)] and paid.first == pytest.approx(10.0 * early) and paid.after == 0.0
    paid = press_charge.pay_order(200.0, 100.0, 100.0, [press])  # (enough for both: whole, either way)
    assert paid.fits == [pytest.approx(1.0)] and paid.first + paid.after == pytest.approx(10.0)
    # required: its rest runs at the main's pace, which the caller reads
    paid = press_charge.pay_order(30.0, 100.0, 100.0, [press_charge.Claim(10.0, 10.0 * worth, True)])
    assert paid.fits == [pytest.approx(early)] and paid.later == [pytest.approx(1.0 - early)]
    assert paid.beside == ([0] if early < 1 else [])


def test_the_better_press_is_paid_first_where_even_the_first_parts_outrun_the_pool():
    paid = press_charge.pay_order(10.0, 100.0, 100.0, [press_charge.Claim(10.0, 11.0), press_charge.Claim(10.0, 12.0)])
    # (A67-550) the better one goes first for 0.7 of the pool, the other for 0.6 of what that leaves
    assert paid.fits == [pytest.approx(0.6 * 0.3), pytest.approx(0.7)] and paid.first == pytest.approx(8.8)


@pytest.mark.parametrize("income", [1.0, 5.2, 14.0, 60.0])
@pytest.mark.parametrize("worth", [0.5, 0.6, 0.72, 0.75, 0.9, 1.0, 1.1, 1.25, 1.4])
def test_paying_in_part_costs_at_most_a_sixteenth_of_the_damage(worth, income):
    """A67-550 (an UNDERCOUNT): an Orb asking 14 Mana, worth 0.72 of a Fireball asking 43: paid 0.22 of its uses first it took
    3.1 of 5.2 Mana, 17% less damage than the Fireball alone."""
    asks, main = 14.0, 43.0
    paid = press_charge.pay_order(income, main, main, [press_charge.Claim(asks, asks * worth)])
    left = min(income - paid.first, main)
    best = max(min(income, main) + worth * min(max(income - main, 0.0), asks),
               worth * min(income, asks) + min(max(income - asks, 0.0), main))
    assert left + worth * asks * paid.fits[0] >= best * (1 - 1 / 16) - 1e-9
    if (worth, income) == (0.72, 5.2):
        assert paid.first == pytest.approx(0.22 * 5.2)


def test_who_pays_first_settles_where_paying_moves_the_worths_compared():
    """POE2T37108: Fireball, Frost Bomb and an Orb: the more the presses are paid first, the less they are worth beside the
    main (its exposure raises the main's hits; the main's casts feed the Orb), 1.3 times the main's to 0.8. A yes or no
    went round for ever; in part, the passes meet."""
    share, seen = 0.0, []
    for _ in range(12):
        worth = 1.3 - 0.5 * share  # (the last pass's payment sets this pass's worth)
        share = press_charge.pay_order(30.0, 100.0, 100.0, [press_charge.Claim(10.0, 10.0 * worth)]).fits[0]
        seen.append(share)
    assert seen[-1] == pytest.approx(seen[-2], abs=1e-3) and seen[-1] == pytest.approx(0.8 / 1.5, abs=1e-3)


def test_a_required_press_near_a_tie_gets_its_first_part_and_the_mains_pace_on_the_rest(monkeypatch):
    """mana_cap whole: 100 for the main (100 DPS), 20 for a required Orb of the same worth, 40 a second."""
    monkeypatch.setattr(press_charge, "PAY_ORDER", True)
    monkeypatch.setattr(assumptions.Assumptions, "press_mana", lambda self, main, found=None, skip=None: (20.0, "p"))
    monkeypatch.setattr(assumptions, "named_mains", lambda request: ["Orb of Storms"])
    build = SimpleNamespace(
        stats={"ManaPerSecondCost": 100.0, "ManaRegenRecovery": 40.0, "CombinedDPS": 100.0}, call=lambda m, **kw: {"lines": []},
        objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0), ctx=SimpleNamespace(gems={}, request=None),
        player_time_shares={press_charge.WORTH: {models.press_uses_key(2, "Orb of Storms"): 200.0}},
        press_mana_rows=[("Orb of Storms", 20.0)], press_mana_uses=[0.1], press_mana_infos=[{"index": 2, "name": "Orb of Storms"}])
    out, _ = assumptions.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), models.Skill("Fireball", group=1), {})
    pace = 1 + out[0]["value"] / 100
    assert pace == pytest.approx((40 - 10) / 110, rel=1e-3)  # (half the Orb first; the other half and the main share the rest)
    held = build.press_mana_held["Orb of Storms"]
    assert held == pytest.approx(0.5 + 0.5 * pace, rel=1e-3) and 100 * pace + 20 * held == pytest.approx(40.0, rel=1e-3)
