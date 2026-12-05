"""MECHB110 on real PoB: the Skeletal Cleric's quality immunity is read from its gem (levelStats with quality) and reaches
the other Skeletons' boss deaths; Tear's chance is read from the main's group (supportStats)."""
import pytest

from builder.request.schema import BuildRequest
from builder.search import assumptions, models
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


def _search(engine, main):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=main, level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_the_clerics_quality_immunity_is_read_and_lowers_the_warriors_deaths(engine):
    search = _search(engine, "Skeletal Warrior")
    build = search.build
    build.call("setGroup", gems=[{"name": "Skeletal Cleric", "support": False, "level": 20, "quality": 20,
                                  "enabled": True}])
    search.settle()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    clerics = [s.name for s in found if models.CLERIC in s.name]
    assert clerics
    level = [r.get("levelStats") or {} for r in build.call("activeSkills", levelStats=clerics)["skills"]
             if r.get("name") in clerics]
    assert max(models.number(x.get(models.CLERIC_IMMUNE_STAT)) for x in level) == pytest.approx(3000)
    rows = search.assumptions.minion_rows(found)
    out = assumptions.minion_boss_kill_rates(build, found, rows, None)
    warrior = next(k for k in out if k[0].startswith("Skeletal Warrior"))  # (PoB: "Skeletal Warrior Minion")
    rate, how, at = out[warrior]
    if at.get(models.MINION_NO_IMMUNE, 0) > 0:
        assert rate < at[models.MINION_NO_IMMUNE] and "Skeletal Clerics" in how
    print(f"MECHB110 Skeletal Warrior deaths/s with the Clerics' immunity {rate:.5f}, without "
          f"{at.get(models.MINION_NO_IMMUNE, rate):.5f}")


def test_tears_chance_is_read_from_the_mains_group(engine):
    search = _search(engine, "Boneshatter")
    build = search.build
    group = build.main_group()
    gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
    build.set_group(index=group["index"], gems=gems + [{"name": "Tear", "level": 1, "quality": 0}])
    search.settle()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Boneshatter" and s.group == group["index"])
    raw = build.call("activeSkills", supportStats=[models.TEAR_STAT])["skills"]
    assert any(models.number((r.get("supportStats") or {}).get(models.TEAR_STAT)) == 50 for r in raw
               if r.get("name") == "Boneshatter")
    extra, how = assumptions.on_kill_twice(build, main)
    assert 0.0 <= extra <= 0.5 and "Tear" in how
