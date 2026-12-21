"""MECHR55 row 3 on real PoB (boots an engine): with Demon Form beside a Spark main, the settled build carries the stint
(models.FORM_WAITS) and conditions.skill_use_rate reads Demon Form once each cooldown + stint, not each cooldown."""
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


def test_demon_forms_use_rate_waits_out_its_stint(engine):
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.call("addSkillGroup", text="Demon Form 20/0 1")
    search.settle()
    state = assumptions.demon_form_state(build, build.call("activeSkills")["skills"], search.skeleton.main_skill)
    print("PROBE demon state", {k: state[k] for k in ("share", "stint", "cooldown")}, getattr(build, models.FORM_WAITS))
    index = next(g["index"] for g in build.call("groups")["groups"]
                 if any(x.get("name") == "Demon Form" for x in g.get("gems") or []))
    row = next(r for r in build.call("useRates", indices=[index])["rates"] if r.get("name") == "Demon Form")
    used, why, _ = conditions.skill_use_rate(row, models.press_choices(build))
    print("PROBE demon rate", used, why, row.get("cooldown"), group)
    cooldown = float(row["cooldown"])
    assert state["cooldown"] == pytest.approx(cooldown, rel=1e-6)
    if state["share"] <= 0:
        assert getattr(build, models.FORM_WAITS) == {}
        return
    stint = getattr(build, models.FORM_WAITS)["Demon Form"]
    if stint == math.inf:
        assert used == 0.0
    else:
        assert stint > 0 and used == pytest.approx(min(1 / (cooldown + stint), used), rel=1e-6)
        assert used <= 1 / (cooldown + stint) + 1e-9 and "in the form" in why
