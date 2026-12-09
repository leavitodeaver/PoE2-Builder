"""COV78 on real PoB: a totem's regeneration lowers its boss deaths (assumptions.totem_boss_kills with
models.totem_regen_percent), and the knockback walk back reads PoB's own fields for a melee main skill."""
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


def _settled(engine, skill: str):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=skill, level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    return search.build


def test_totem_regeneration_lowers_its_boss_deaths(engine):
    build = _settled(engine, "Shockwave Totem")
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Shockwave Totem")
    stats = build.call("stats", fields=["Life"])
    out: dict = {}
    assumptions.totem_deaths(build, found, main, stats, [], out)
    rows = out.get("rows") or {}
    plain = assumptions.totem_boss_kills(build, found, main, rows, stats, [])
    regen = assumptions.totem_boss_kills(build, found, main, rows, stats,
                                         ["Totems Regenerate 3% of maximum Life per second"])
    assert regen["Shockwave Totem"][0] <= plain["Shockwave Totem"][0] + 1e-12
    assert "regenerating 3% of its Life a second" in regen["Shockwave Totem"][1]
    print(f"COV78 Shockwave Totem: {plain['Shockwave Totem'][0]:.5f} -> {regen['Shockwave Totem'][0]:.5f} deaths/s")


def test_knockback_walk_back_on_a_real_melee_build(engine):
    build = _settled(engine, "Boneshatter")
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Boneshatter")
    assert main.melee
    stats = build.call("stats", fields=["KnockbackChanceOnHit", "Speed", "MovementSpeedMod", "CritChance",
                                        "BleedChancePerHit"])
    assert models.number(stats.get("Speed")) > 0
    mods, notes = models.knockback_model(main, set(assumptions.skill_types_of(build.ctx, main.name)), 0.0,
                                         ["20% chance to Knock Enemies Back with Hits at Close Range"], stats)
    assert mods and mods[0]["value"] < 0 and notes[0]["entry"] == models.KNOCKBACK_ENTRY
    print(f"COV78 Boneshatter: {notes[0]['value']} ({notes[0]['basis'][:160]})")
