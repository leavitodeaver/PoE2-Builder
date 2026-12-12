"""(MECHD34; the manager 10 Dec 13:35 (6)) real PoB: a Disciple of Varashta with Kelari and "Grants Skill: Kelari's
Judgment" (node 25653). Where djinn_commands_model presses Judgment (build.item_presses "Kelari's Judgment"), press_mana
charges it by the minute channelled: CostTypes 9 = PoB's ManaPerMinute, 2371 a minute at level 20 x its 2 s channel."""
from __future__ import annotations

import pytest

from builder.search import models
from tests.test_covp1_engine import engine  # noqa: F401 (the module fixture)

NODES = [13289, 25653]  # Barya of Kelari; Kelari's Judgment (TreeData 0_5)


def test_kelaris_judgment_presses_are_charged_by_the_minute(engine):  # noqa: F811
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Disciple of Varashta"], level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("allocate", add=NODES)
    search.settle()
    presses = getattr(build, models.ITEM_PRESSES, None) or {}
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s.get("disabled")]
    spend, how = search.assumptions.press_mana(None, found)
    print("PROBE presses", {k: v[0] for k, v in presses.items()}, "| spend", spend, "|", how)
    rate = models.number((presses.get("Kelari's Judgment") or (0.0,))[0])
    if rate <= 0:
        assert "Kelari's Judgment" not in how  # (not pressed: not charged)
        pytest.skip("djinn_commands_model doesn't press Judgment on this build")
    level = next((s.level for s in found if "Kelari" in s.name and s.level), None)
    want = models.command_mana("Kelari's Judgment", level) * rate
    assert "Kelari's Judgment" in how and spend >= want - 1e-6
