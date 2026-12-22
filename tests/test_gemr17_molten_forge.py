"""GEMR17: Molten Forge's anvil shockwaves and Forged in Flame from the build's hits (r10_gemr1.molten_forge_model)."""
import pytest

from builder.search import r10_gemr1 as g


def test_anvil_shockwaves_gate_and_limit():
    # 2 hits/s: 0.5 s apart, every hit past the 0.3 s gate; 6 hits break it: 6 shockwaves
    assert g.anvil_shockwaves(2.0, 10.0, 6.0) == (6.0, 6.0)
    # 5 hits/s: 0.2 s apart, every 2nd hit makes one (hits 1, 3, 5): 3 shockwaves from the 6 hits
    assert g.anvil_shockwaves(5.0, 10.0, 6.0) == (3.0, 6.0)
    # 8 with quality: 4 of 8
    assert g.anvil_shockwaves(5.0, 10.0, 8.0) == (4.0, 8.0)
    # a slow hitter in a short life: 0.25 hits/s x 4 s = 1 hit, 1 shockwave
    assert g.anvil_shockwaves(0.25, 4.0, 6.0) == (1.0, 1.0)
    # nothing hits it: none
    assert g.anvil_shockwaves(0.0, 10.0, 6.0) == (0.0, 0.0)


def H(name, rate, strike, loss=0.0, area=True):
    return g.AnvilHitter(name, rate, strike, area, loss)


def test_only_a_strike_makes_a_shockwave():
    # (GEMR44, A67-519 (b): "Striking the Anvil creates a damaging shockwave"; a Slam isn't a Strike)
    added, share, notes = g.molten_forge_model(0.125, 8.0, 6.0, [H("Earthquake", 2.0, False)], 100.0, True, 1.0,
                                               False, main_name="Earthquake")
    assert added == 0.0 and share == 0.0 and "+0" in notes[1]["value"]
    assert "every Attack Hit makes one (before 22 Dec): +75.0 DPS" in notes[0]["basis"]  # (0.125 x 6 x 100: the row)
    # a Strike with nothing to lose on the boss: 6 a life
    added, _, _ = g.molten_forge_model(0.125, 8.0, 6.0, [H("Boneshatter", 2.0, True)], 100.0, True, 0.0, False)
    assert added == pytest.approx(0.125 * 6 * 100)
    # the group isn't scored: no shockwave damage added
    added, _, notes = g.molten_forge_model(0.125, 8.0, 6.0, [H("Boneshatter", 2.0, True)], 100.0, False, 0.0, False)
    assert added == 0.0 and "isn't in Full DPS" in notes[0]["basis"]
    # nothing hits the anvil: 0, said
    added, share, notes = g.molten_forge_model(0.125, 8.0, 6.0, [], 100.0, True, 1.0, False)
    assert added == 0.0 and share == 0.0 and "none" in notes[0]["basis"]


def test_a_strike_is_aimed_at_the_anvil_only_where_it_pays():
    # (GEMR44, A67-519 (a)) each Strike at the anvil loses its hit on the boss
    pays, _, notes = g.molten_forge_model(0.125, 8.0, 6.0, [H("A", 2.0, True, 40.0)], 100.0, True, 0.0, False)
    assert pays == pytest.approx(0.125 * 6 * 60) and "A aimed at the anvil 6.00 times a life" in notes[0]["basis"]
    none, _, notes = g.molten_forge_model(0.125, 8.0, 6.0, [H("A", 2.0, True, 140.0)], 100.0, True, 0.0, False)
    assert none == 0.0 and "none" in notes[0]["basis"]
    assert "hits the anvil beside it too" in notes[0]["basis"] and "+75.0 DPS" in notes[0]["basis"]  # (the Bell's reading)
    # the best Strike is taken, one every 0.3 s at most
    who, n = g.aimed_at_anvil([H("A", 9.0, True, 40.0), H("B", 9.0, True, 10.0), H("Slam", 9.0, False)], 0.5, 1.5, 6.0,
                              100.0, 0.0, 0.0)
    assert who.name == "B" and n == pytest.approx(6.0 * (1 / 0.3) / (1 / 0.3 + 9.0))  # (MECHR64: the Slam's Hits, below)
    who, n = g.aimed_at_anvil([H("A", 9.0, True, 40.0), H("B", 9.0, True, 10.0)], 0.5, 1.5, 6.0, 100.0, 0.0, 0.0)
    assert who.name == "B" and n == pytest.approx(1.5 / 0.3)


def test_the_slams_hits_use_up_the_anvil():
    # (MECHR64, AUDIT108 A67-543) an Area Slam at the boss hits the anvil beside it: 6 Hits in all, 1 Strike to 2 Slams
    strike, slam = H("Boneshatter", 1.0, True), H("Slam", 2.0, False)
    assert g.aimed_at_anvil([strike, slam], 0.125, 8.0, 6.0, 100.0, 0.0, 0.0)[1] == pytest.approx(2.0)
    # where they don't reach the limit together nothing changes, nor for a Slam with no Area type
    assert g.aimed_at_anvil([strike, slam], 0.125, 1.5, 6.0, 100.0, 0.0, 0.0)[1] == pytest.approx(1.5)
    assert g.aimed_at_anvil([strike, H("Slam", 2.0, False, area=False)], 0.125, 8.0, 6.0, 100.0, 0.0, 0.0)[1] == pytest.approx(6.0)
    added, _, notes = g.molten_forge_model(0.125, 8.0, 6.0, [strike, slam], 100.0, True, 0.0, False)
    assert added == pytest.approx(0.125 * 2 * 100) and "use up its Hits too, 2.00 a second" in notes[0]["basis"]


def test_the_row_where_both_are_hit_shares_the_anvils_hits():
    # a Slam beside it uses up its Hits and makes no shockwave: 2 of 6 Hits a Strike's
    waves, strikes = g.anvil_beside([H("Slam", 2.0, False), H("Boneshatter", 1.0, True)], 8.0, 6.0)
    assert (waves, strikes) == (2.0, 2.0)
    assert g.anvil_beside([H("Slam", 2.0, False), H("Boneshatter", 1.0, True)], 8.0, 6.0, any_hit=True)[0] == 6.0
    assert g.anvil_beside([], 8.0, 6.0) == (0.0, 0.0)
    # a Strike with no Area type isn't in that row
    _, _, notes = g.molten_forge_model(0.125, 8.0, 6.0, [H("Skewer", 2.0, True, 140.0, area=False)], 100.0, True, 0.0, False)
    assert "0.00 shockwaves a life, +0.0 DPS" in notes[0]["basis"]


def test_model_forged_in_flame_share():
    hit = [H("Slam", 1.0, False), H("Boneshatter", 1.0, True)]
    # a main Slam 1 use/s + the Forge Slam 0.125/s spend; the side Strike aimed 3 times a life (MECHR64: the Slam's own Hits
    # take the other 3 of its 6) x 0.125 = 0.375 gained/s
    _, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, hit, 50.0, True, 1.0, False, main_name="Slam")
    assert share == pytest.approx(0.375 / 1.125)
    # Stunforged already claimed 80%: at most the 20% left
    _, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, [H("Boneshatter", 3.0, True)], 50.0, True, 1.0, False, 0.8)
    assert share == pytest.approx(0.2)
    # Molten Forge is the main Slam: only its own uses spend
    _, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, [H("Boneshatter", 3.0, True)], 50.0, True, 0.125, True)
    assert share == pytest.approx(1.0)
    # a main that isn't a Slam: no share (its payoff would be the Forge Slam's own, not counted)
    _, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, [H("Boneshatter", 3.0, True)], 50.0, True, 0.0, False)
    assert share == 0.0


def test_forged_in_flame_can_pay_a_strike_its_shockwave_does_not():
    side = [H("Slam", 1.0, False), H("Perfect Strike", 1.0, True, 80.0)]
    # the shockwave alone loses 30 a Strike: no play
    added, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, side, 50.0, True, 1.0, False, main_name="Slam", slam_use=0.0)
    assert (added, share) == (0.0, 0.0)
    # 25% of a 400-damage Slam pays it: the Strikes' loss is taken off, the Slams get their charges
    added, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, side, 50.0, True, 1.0, False, main_name="Slam", slam_use=400.0)
    assert added == pytest.approx(0.125 * 3 * -30) and share == pytest.approx(0.375 / 1.125)  # (MECHR64: 3 of its 6 Hits are the Slam's)
