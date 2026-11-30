"""MECHB82 (real PoB): the bridge's useRates reports a minion group's Life regeneration (minionLifeRegen) beside its Life,
for Minion Pact's uses per Kill (models.pact_uses_per_kill, minion_regen)."""
from __future__ import annotations

from tests.test_gem41 import engine  # noqa: F401


def test_use_rates_reports_a_minion_groups_life_regeneration(engine):
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Raise Zombie 20/0 1")
    group = next(g for g in build.groups() if any(s["name"] == "Raise Zombie" for s in g["skills"]))
    rate = build.call("useRates", indices=[group["index"]])["rates"][0]
    assert rate.get("minionLife", 0) > 0 and "minionLifeRegen" in rate and rate["minionLifeRegen"] >= 0
    spark = build.call("useRates", indices=[build.main_group()["index"]])["rates"][0]
    assert "minionLifeRegen" not in spark
    # Sacred Flame's line on top of PoB's own (PoB never applies it)
    life, pob = rate["minionLife"], rate["minionLifeRegen"]
    regen, _ = models.minion_regen(pob, life, 3000.0,
                                   ["Allies in your Presence Regenerate 3% of their Maximum Life per second"])
    assert regen == pob + 0.03 * life
