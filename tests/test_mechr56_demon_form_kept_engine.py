"""(MECHR56 row 2) MECHR55 58fc5fffd's Demon Form cycle on real PoB, on a build that KEEPS the form (share > 0):
the Spark + Demon Form build of test_mechr55_demon_form_engine, with Life regeneration added through PoB's custom
modifiers so Life refills out of the form. The settled build carries the stint (models.FORM_WAITS) and
conditions.skill_use_rate reads Demon Form once each cooldown + stint (a stint lasting the whole fight: 0 a second)."""
from __future__ import annotations

import faulthandler
import math

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import assumptions, conditions, models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

# Life regeneration so the form can be kept; two wordings (PoB parses the one it knows, the other is ignored)
REGEN = ("Regenerate {0} Life per second\n{0} Life Regeneration per second")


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


def _settled(engine, regen: float):
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Demon Form 20/0 1")
    build.call("setConfig", vars={"customMods": REGEN.format(int(regen))}, fields=[])
    search.settle()
    return search, build


# (the boss preset's landed hits take ~10,300 Life/s from this 1,309-Life skeleton, POE2T36181: the regeneration
# must outpace them for the form to be kept; PoB parses BOTH wordings of REGEN, so the regeneration is twice the value)
@pytest.mark.parametrize("regen", [5600.0, 7000.0])
def test_kept_demon_form_cycles_cooldown_plus_stint(engine, regen):
    search, build = _settled(engine, regen)
    life = build.call("stats", fields=["Life", "LifeRegenRecovery"])
    state = assumptions.demon_form_state(build, build.call("activeSkills")["skills"], search.skeleton.main_skill)
    waits = dict(getattr(build, models.FORM_WAITS) or {})
    index = next(g["index"] for g in build.call("groups")["groups"]
                 if any(x.get("name") == "Demon Form" for x in g.get("gems") or []))
    row = next(r for r in build.call("useRates", indices=[index])["rates"] if r.get("name") == "Demon Form")
    used, why, _ = conditions.skill_use_rate(row, models.press_choices(build))
    print("PROBE regen", regen, life, {k: state[k] for k in ("share", "stint", "cooldown")}, waits, used, why)
    cooldown = float(row["cooldown"])
    assert state["cooldown"] == pytest.approx(cooldown, rel=1e-6)
    assert state["share"] > 0, f"the form isn't kept with {regen} Life/s: {state['how']}"
    stint = waits["Demon Form"]
    if stint == math.inf:  # (kept all fight: one entry)
        assert used == 0.0
    else:
        assert stint > 0 and stint == pytest.approx(state["stint"], rel=1e-6)
        assert used <= 1 / (cooldown + stint) + 1e-9 and "in the form" in why
        assert used < 1 / cooldown  # (before 58fc5fffd: once each cooldown)


def test_a_finite_stint_cycles_cooldown_plus_stint(engine):
    """Walk the regeneration up from just above the boss's landed hits (POE2T36183: 11,015 Life/s already kept the form
    all fight) until a stint ends inside the fight: there the use rate is 1 / (cooldown + stint), below 1 / cooldown."""
    seen = []
    for value in range(5170, 5600, 30):  # (x2: PoB parses both wordings)
        search, build = _settled(engine, float(value))
        state = assumptions.demon_form_state(build, build.call("activeSkills")["skills"], search.skeleton.main_skill)
        seen.append((value, state["share"], state["stint"]))
        if not 0 < state["share"] < 1 or state["stint"] == math.inf:
            continue
        waits = dict(getattr(build, models.FORM_WAITS) or {})
        index = next(g["index"] for g in build.call("groups")["groups"]
                     if any(x.get("name") == "Demon Form" for x in g.get("gems") or []))
        row = next(r for r in build.call("useRates", indices=[index])["rates"] if r.get("name") == "Demon Form")
        used, why, _ = conditions.skill_use_rate(row, models.press_choices(build))
        cooldown, stint = float(row["cooldown"]), waits["Demon Form"]
        print("PROBE finite", value, {k: state[k] for k in ("share", "stint", "cooldown")}, used, why)
        assert stint == pytest.approx(state["stint"], rel=1e-6) and stint > 0
        assert used == pytest.approx(1 / (cooldown + stint), rel=1e-3) and "in the form" in why
        assert used < 1 / cooldown
        return
    pytest.fail(f"no finite stint found: {seen}")
