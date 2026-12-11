"""MODEL12 (BUILDTEST5 bt28 (b), an UNDERCOUNT): a main held by Combo / walking (Assumptions.main_cap) AND short of its
cost (Assumptions.mana_cap) was cut by the PRODUCT of the two, the cost cap reading PoB's at-will cost a second. Now the
cost cap charges the main's cost at the pace main_cap holds it to, so together they give the binding cut. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import MAIN_PRESS_TAG, Assumptions, main_press_share

STATS = {"ManaPerSecondCost": 154.8, "ManaRegenRecovery": 28.5}  # (at will the pools pay 28.5 / 154.8 = x0.184)


def _cap(press: float | None):
    build = SimpleNamespace(stats=dict(STATS), call=lambda method, **kw: {"lines": []})
    mods = ([models.raw_mod("DPS", "MORE", 100 * (press - 1), "Spark", tag=MAIN_PRESS_TAG)]
            if press is not None else [])
    mods_out, _ = Assumptions.mana_cap(SimpleNamespace(build=build, mods=mods), models.Skill("Spark", group=1, spell=True),
                                       {})
    return 1 + (mods_out[0]["value"] / 100 if mods_out else 0.0)


def test_the_press_share_and_the_cost_cap_give_the_binding_cut_not_their_product():
    alone = _cap(None)
    assert alone == pytest.approx(28.5 / 154.8, rel=1e-3)                # no press cap: as before
    # held to half its at-will uses: its spend is half, the pools pay 0.368 of that pace: 0.5 x 0.368 = 0.184 overall
    assert 0.5 * _cap(0.5) == pytest.approx(min(0.5, 28.5 / 154.8), rel=1e-3)
    # held to a tenth: the pools pay it all, the press share binds alone
    assert _cap(0.1) == pytest.approx(1.0) and 0.1 * _cap(0.1) == pytest.approx(min(0.1, 28.5 / 154.8))


def test_main_press_share_reads_only_the_mains_own_line():
    line = models.raw_mod("DPS", "MORE", -60, "Spark", tag=MAIN_PRESS_TAG)
    assert main_press_share([line], "Spark") == pytest.approx(0.4)
    assert main_press_share([line], "Fireball") == 1.0
    assert main_press_share([models.raw_mod("DPS", "MORE", -60, "Spark")], "Spark") == 1.0
    assert main_press_share(None, "Spark") == 1.0
