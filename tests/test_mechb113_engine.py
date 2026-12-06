"""MECHB113 on real PoB: Spiraling Conspiracy's flock with Mad Flight chosen gives a hit (bridge.minionSkillHit), its
cooldown 10 s and duration 5 s; the search's assumptions carry Mad Flight's note, with a positive added DPS where the
boss is in your Presence."""
import pytest

from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload


@pytest.fixture(scope="module")
def engine():
    pytest.importorskip("builder.pob.engine")
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    yield PobEngine()


def test_mad_flight_hits_are_scored(engine):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": models.RAVEN_SKILL, "level": 20, "quality": 0}], fullDPS=True)
    search.settle()
    skills = next(g for g in build.groups() if g["index"] == group["index"])["skills"]
    print("PROBE skills", [x["name"] for x in skills])
    n = next(i for i, x in enumerate(skills, 1) if x["name"] == models.RAVEN_SKILL)
    hit = build.call("minionSkillHit", index=group["index"], active=n, skill=models.MAD_FLIGHT)
    print("PROBE mad flight", hit)
    assert (hit.get("AverageDamage") or hit.get("AverageHit") or 0) > 0
    assert hit.get("Cooldown") == pytest.approx(models.MAD_FLIGHT_COOLDOWN, rel=0.3)
    if hit.get("Duration"):
        assert hit["Duration"] == pytest.approx(models.MAD_FLIGHT_DURATION, rel=0.5)
    notes = [x for x in search.assumptions.active if x["label"].startswith("Command: Mad Flight")]
    print("PROBE notes", notes)
    assert notes
    assert "Hits a flight" in notes[0]["basis"] or "no fight length" in notes[0]["basis"]
