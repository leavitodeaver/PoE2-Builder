"""MECHBB7 (real PoB): AUDIT70 A67-85, a MAIN Spear of Solaris on its Pulse part: PoB counts 5 pulses a second all
fight with no Duration; lingering_main_model cuts it to the beam's 4 s uptime x the boss's stay."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import bosses, models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_main_spear_of_solaris_pulse_takes_its_uptime_and_stay(engine):
    main = "Spear of Solaris"
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle_still()
    build = search.build
    group = build.main_group()
    own = [m for m in search.assumptions.mods if m.get("skill") != main] + models.trigger_rate(main, 0.05)
    build.set_group(index=group["index"], mainActiveSkill=1, statSet=2)  # (the Pulse)
    stats = build.call("setAssumptions", mods=own, fields=["TotalDPS", "Speed", "HitTime", "Duration",
                                                            "AverageDamage"])["stats"]
    sets = build.call("setRates", index=group["index"], active=1).get("sets") or []
    print("PROBE solaris pulse", stats, [s_.get("label") for s_ in sets])
    # (POE2T14459: PoB's Pulse at 5 pulses a second whatever the uses, no Duration)
    assert models.number(stats.get("Duration")) == 0 and stats.get("HitTime") == pytest.approx(0.2)
    assert stats["TotalDPS"] == pytest.approx(5 * stats["AverageDamage"], rel=1e-3)
    boss = {"_boss": bosses.DEFAULT}
    mods, notes = models.lingering_main_model(models.Skill(main, group=group["index"]), {**stats, **boss}, set(), sets)
    stay = bosses.stay_share(boss, 2.0, 4.0)[0]
    assert stay < 1 and mods[0]["value"] == pytest.approx(100 * (0.05 * 4.0 * stay - 1), abs=1e-3)
    assert [n["value"] for n in notes] == ["x0.200", f"x{stay:.3f}"]
