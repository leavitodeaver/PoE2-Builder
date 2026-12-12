"""(MECHD35; AUDIT78 A67-139) real PoB, a default-boss build (the worst-case pinnacle, which carries the Fell Serpent's
Corrupted Blood share): its recovery share with 1.0's Corrupted Blood on you (LOW), without it, and under the 0.5 rules,
and the Recovery row naming the reading."""
from tests.test_pobafix3_doubt_engine import engine  # noqa: F401


def test_a_default_boss_build_shows_the_corrupted_blood_reading(engine, monkeypatch):  # noqa: F811
    from builder.request.schema import BuildRequest
    from builder.search import bosses, objective, run
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.setenv("POE2_RULES", "1.0")
    payload = make_payload(BuildRequest(main_skill="Spark"))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    for _ in range(2):
        search.settle()
    live = dict(search.build.stats)
    got = objective.boss_recovery(live)
    text = run.recovery_text(got)
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = objective.boss_recovery(live)
    print("PROBE", objective.__file__, "| boss", live.get("_boss"), "Life", live.get("Life"), "ES", live.get("EnergyShield"),
          "| 1.0 incoming", round(got["incoming"], 1), "CB", round(got["corrupted_blood"], 1), "share",
          round(got["share"], 4), "without", round(got.get("no_blood_share", -1), 4), "| 0.5 incoming",
          round(old["incoming"], 1), "share", round(old["share"], 4), "| row:", text)
    assert (live.get("_boss") or bosses.DEFAULT) == bosses.WORST
    assert got["corrupted_blood"] > 0 and got["no_blood_share"] > got["share"]
    assert "ASSUMPTION (LOW)" in text and "Atziri, the Fell Serpent" in text
    assert old["corrupted_blood"] == 0 and "ASSUMPTION" not in run.recovery_text(old)
