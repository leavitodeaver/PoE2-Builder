"""META1 on real PoB (1.0 overlay): Weaver's Trap. The socketed throws cost 70% of their base cost (bridge
installWeaverTrapCost; PoB alone charged each in full: probe POE2T24420), the socketed traps keep their throw rate with
the hidden support's cooldown speed, and the Weaver's own Throw set is a no-damage set (SEARCH35). Skipped without the
1.0 overlay folder."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27335028"


@pytest.fixture(scope="module")
def engine10():
    if not (OVERLAY / "Data" / "Skills" / "act_dex.lua").exists():
        pytest.skip("no 1.0 PoB data overlay")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        from builder.preview import traps

        traps.install(engine)
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _rows(engine, text):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw="Rarity: Normal\nSpike Trap\n")
    engine.call("addSkillGroup", text=text, main=True)
    group = next(g for g in engine.call("groups")["groups"] if g.get("main"))
    skills = group.get("skills") or []
    actives = list(range(1, len(skills) + 1))
    rates = engine.call("useRates", indices=[group["index"]] * len(actives), actives=actives)["rates"]
    return {r.get("skillId"): r for r in rates}, {s.get("id"): s for s in skills}


def test_weaver_s_socketed_throws_cost_70_percent_and_keep_their_rate(engine10):
    plain, _ = _rows(engine10, "Fire Trap 20/0 1")
    woven, skills = _rows(engine10, "Weaver's Trap 20/0 1\nFire Trap 20/0 1")
    cost, cost_woven = (float(r["FireTrapThrowPlayer"].get("manaCost") or 0) for r in (plain, woven))
    assert cost > 0 and cost_woven == pytest.approx(0.7 * cost, rel=0.03)  # (PoB rounds costs)
    # the hidden support's +10% cooldown speed at level 20: 6 s -> 5.45 s (POE2T24420)
    assert float(woven["FireTrapPlayer"]["speed"]) == pytest.approx(1.1 * float(plain["FireTrapPlayer"]["speed"]), rel=1e-3)
    assert skills["WeaverTrapThrowPlayer"].get("noDamageSets") == [1]  # (never the calculated skill: SEARCH35)
