"""(MECHD34) real PoB, 1.0 rules: a Spark build fought against Atziri, the Red Queen counts 1.0's Corrupted Blood as
extra Life loss in the recovery share (objective.boss_recovery's "corrupted_blood"), and no longer as a damage over time
holding Energy Shield Recharge off; under 0.5 the old reading stays."""
import pytest

from tests.test_pobafix3_doubt_engine import engine  # noqa: F401


def test_corrupted_blood_on_you_under_1_0(engine, monkeypatch):  # noqa: F811
    from builder.request.schema import BuildRequest
    from builder.search import boss_hits, objective
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.setenv("POE2_RULES", "1.0")
    payload = make_payload(BuildRequest(main_skill="Spark", boss="Atziri, the Red Queen", floors={"recovery": 1.0}))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    for _ in range(2):
        search.settle()
    live = dict(search.build.stats)
    got = objective.boss_recovery(live)
    print("PROBE boss", live.get("_boss"), "Life", live.get("Life"), "ES", live.get("EnergyShield"), "hits", got["hits"],
          "| 1.0 incoming", round(got["incoming"], 1), "CB", round(got["corrupted_blood"], 1), got["corrupted_blood_how"],
          "| share", round(got["share"], 4), "| es_dot", boss_hits.es_dot(live, land=got["hits"]))
    assert live.get("_boss") == "Atziri, the Red Queen"
    assert got["corrupted_blood"] > 0 and "Corrupted Blood (1.0)" in got["corrupted_blood_how"]
    assert "Corrupted Blood" not in [w for _, _, w in boss_hits.es_dot(live, land=got["hits"])]
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = objective.boss_recovery(live)
    print("PROBE 0.5 incoming", round(old["incoming"], 1), "CB", old["corrupted_blood"], "share", round(old["share"], 4))
    assert old["corrupted_blood"] == 0.0
    assert got["incoming"] == pytest.approx(old["incoming"] + got["corrupted_blood"], rel=1e-6)
