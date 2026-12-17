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


def test_model_shockwave_dps_from_hitters():
    # one anvil every 8 s, a 2 hits/s main: 6 shockwaves of 100 a life
    added, share, notes = g.molten_forge_model(0.125, 8.0, 6.0, [("Earthquake", 2.0, False)], 100.0, True, 1.0,
                                               False, main_name="Earthquake")
    assert added == pytest.approx(0.125 * 6 * 100)
    # no Strike hit the anvil: no Forged in Flame
    assert share == 0.0 and "+0" in notes[1]["value"]
    # the group isn't scored: no shockwave damage added
    added, _, notes = g.molten_forge_model(0.125, 8.0, 6.0, [("Earthquake", 2.0, False)], 100.0, False, 1.0, False)
    assert added == 0.0 and "isn't in Full DPS" in notes[0]["basis"]
    # nothing hits the anvil: 0, said
    added, share, notes = g.molten_forge_model(0.125, 8.0, 6.0, [], 100.0, True, 1.0, False)
    assert added == 0.0 and share == 0.0 and "nothing hits it" in notes[0]["basis"]


def test_model_forged_in_flame_share():
    # a main Slam 1 use/s + the Forge Slam 0.125/s spend; a side Strike 1 hit/s: 6 a life x 0.125 = 0.75 gained/s
    _, share, notes = g.molten_forge_model(0.125, 8.0, 6.0, [("Slam", 1.0, False), ("Boneshatter", 1.0, True)], 50.0,
                                           True, 1.0, False, main_name="Slam")
    # 2 hits/s fill the 6-hit limit; the Strike's half of them gains: 0.125 x 6 x 0.5 = 0.375/s over 1.125 uses/s
    assert share == pytest.approx(0.375 / 1.125)
    # Stunforged already claimed 80%: at most the 20% left
    _, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, [("Boneshatter", 3.0, True)], 50.0, True, 1.0, False, 0.8)
    assert share == pytest.approx(0.2)
    # Molten Forge is the main Slam: only its own uses spend
    _, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, [("Boneshatter", 3.0, True)], 50.0, True, 0.125, True)
    assert share == pytest.approx(1.0)
    # a main that isn't a Slam: no share (its payoff would be the Forge Slam's own, not counted)
    _, share, _ = g.molten_forge_model(0.125, 8.0, 6.0, [("Boneshatter", 3.0, True)], 50.0, True, 0.0, False)
    assert share == 0.0

