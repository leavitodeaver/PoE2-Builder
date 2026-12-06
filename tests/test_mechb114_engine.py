"""MECHB114 on real PoB: Umbral Well's correction of PoB's minion counts (models.umbral_presence_mods) lands on the same
multiplier PoB's own Skeletons add to: a "per Minion" line reads the Skeletons, and the correction takes them back off."""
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


def _search(engine, main):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=main, level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_umbral_presence_mods_take_the_skeletons_off_a_per_minion_line(engine):
    search = _search(engine, "Boneshatter")
    build = search.build
    per_minion = models.line("1% increased Damage per Minion", 8.0)
    bare = build.call("setAssumptions", mods=[], fields=["AverageDamage"])["stats"]["AverageDamage"]
    alone = build.call("setAssumptions", mods=[per_minion], fields=["AverageDamage"])["stats"]["AverageDamage"]
    build.call("setGroup", gems=[{"name": "Skeletal Warrior", "support": False, "level": 20, "quality": 0,
                                  "enabled": True}])
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    warriors = [s for s in found if s.name.startswith("Skeletal Warrior") and s.summon]
    assert warriors
    count = sum(models.number(s.summon.get("limit")) for s in {s.name: s for s in warriors}.values())
    assert count > 0
    with_skel = build.call("setAssumptions", mods=[per_minion], fields=["AverageDamage"])["stats"]["AverageDamage"]
    notes = [{models.UMBRAL_COUNT_KEY: count}]
    # (MECHB115: POE2T12736 read PoB counting 0 here, 49.20 with or without them, while the old correction took 2 off:
    # 40.89. The correction now takes PoB's own ActiveSkeletonLimit off, never more.)
    counted = models.number(build.call("stats", fields=[models.UMBRAL_LIMIT_FIELD]).get(models.UMBRAL_LIMIT_FIELD))
    fixed = build.call("setAssumptions", mods=[per_minion, *models.umbral_presence_mods(notes, counted)],
                       fields=["AverageDamage"])["stats"]["AverageDamage"]
    print(f"MECHB114 per-Minion line: bare {bare:.2f}, line alone {alone:.2f}, + {count:g} Skeletal Warriors "
          f"{with_skel:.2f} (PoB's ActiveSkeletonLimit {counted:g}), corrected {fixed:.2f}")
    assert with_skel >= alone  # PoB counts the Skeletons for the line where it counts them at all
    assert fixed == pytest.approx(alone, rel=1e-6)  # the correction takes exactly PoB's count back off, never more
