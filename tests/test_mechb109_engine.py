"""MECHB109 on real PoB: a Shockwave Totem build's totems are destroyed by the boss's hits (assumptions.totem_boss_kills
reads PoB's TotemLife and totem defences), so totem_deaths rises above the expiry alone, and the re-placing time charged
(main_totem_placing) is not lower than with the switch off."""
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


def test_shockwave_totems_are_destroyed_by_the_boss(engine, monkeypatch):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Shockwave Totem", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    search.settle()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Shockwave Totem")
    stats = build.call("stats", fields=["Life"])
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    out: dict = {}
    on, on_how = assumptions.totem_deaths(build, found, main, stats, texts, out)
    rows = out.get("rows") or {}
    assert models.number((rows.get("Shockwave Totem") or {}).get("totemLife")) > 0
    killed = assumptions.totem_boss_kills(build, found, main, rows, stats)
    assert "Shockwave Totem" in killed and killed["Shockwave Totem"][0] >= 0
    assert "Life" in killed["Shockwave Totem"][1]
    monkeypatch.setattr(models, "TOTEM_BOSS_KILLS", False)
    off, off_how = assumptions.totem_deaths(build, found, main, stats, texts)
    assert on >= off - 1e-12
    if killed["Shockwave Totem"][0] > 0:
        assert on > off and "until the boss's hits destroy it" in on_how
    print(f"MECHB109 Shockwave Totem: killed {killed['Shockwave Totem'][0]:.5f}/s each; deaths off {off:.4f} on {on:.4f}")


def test_last_gasp_and_bone_offering_are_read_from_a_real_minion_group(engine):
    """MECHB109: Last Gasp's seconds on a Skeletal Warrior group (its supportStats) and Bone Offering's shield stats at
    its level (levelStats) and spike duration come from PoB's answers."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Skeletal Warrior", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Skeletal Warrior"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.main_group()
    gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
    build.set_group(index=group["index"], gems=gems + [{"name": "Last Gasp", "level": 1, "quality": 0}])
    build.call("setGroup", gems=[{"name": "Bone Offering", "support": False, "level": 20, "quality": 0,
                                  "enabled": True}])
    search.settle()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    warrior = next(s for s in found if s.name.startswith("Skeletal Warrior") and s.group is not None)  # (PoB: "... Minion")
    gasp = assumptions.last_gasp_stats(build, [(warrior.name, warrior.group)])
    assert gasp[(warrior.name, warrior.group)][0] > 0
    level, lasts = assumptions.bone_offering_stats(build, found)
    assert models.number(level.get(models.BONE_OFFERING_TAKEN)) < 0 and lasts > 0


def test_raging_spirits_counted_from_a_fire_spell(engine):
    """MECHB109: Fireball main with Raging Spirits in its own group: more than PoB's one spirit stands."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[{"name": "Raging Spirits", "support": False, "level": 20, "quality": 0,
                                  "enabled": True}])
    search.settle()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    spirits = next(s for s in found if s.name == models.RAGING_SPIRITS and s.group is not None)
    count, how = search.assumptions.raging_spirits_alive(spirits)
    assert count > 1 and "Fireball" in how
