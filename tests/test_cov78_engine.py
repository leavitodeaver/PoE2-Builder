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


def test_a_maimed_boss_is_slowed_in_pob(engine):
    """(COV78, R101-80: Maimed counts as Slowed) PoB's CalcSetup 70 gives a Maimed enemy MovementSpeed INC -30, and
    CalcPerform 847-856 turns a negative MovementSpeed into Condition:Slowed: ticking the Maimed box alone lengthens a
    Poison by "N% increased Duration of Poisons you inflict against Slowed Enemies"."""
    raw = ("Rarity: Rare\nCOV78 Test\nGold Amulet\n"
           "20% chance to Poison on Hit\n40% increased Duration of Poisons you inflict against Slowed Enemies\n")
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=raw)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    off = engine.call("setConfig", vars={"conditionEnemyMaimed": False}, fields=["PoisonDuration"])["stats"]
    on = engine.call("setConfig", vars={"conditionEnemyMaimed": True}, fields=["PoisonDuration"])["stats"]
    print("COV78 Maimed -> Slowed:", off, on)
    assert models.number(off.get("PoisonDuration")) > 0
    assert models.number(on.get("PoisonDuration")) == pytest.approx(1.4 * models.number(off.get("PoisonDuration")), rel=0.02)


def test_a_hindered_boss_is_slowed_in_pob(engine):
    """(COV78, the manager 9 Dec 01:59) CalcSetup 72 gives a Hindered enemy MovementSpeed INC -30: ticking only the
    Hindered box turns on 'against Slowed Enemies' lines, as Maimed does."""
    raw = ("Rarity: Rare\nCOV78 Test\nGold Amulet\n"
           "20% chance to Poison on Hit\n40% increased Duration of Poisons you inflict against Slowed Enemies\n")
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=raw)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    off = engine.call("setConfig", vars={"conditionEnemyHindered": False}, fields=["PoisonDuration"])["stats"]
    on = engine.call("setConfig", vars={"conditionEnemyHindered": True}, fields=["PoisonDuration"])["stats"]
    print("COV78 Hindered -> Slowed:", off, on)
    assert models.number(off.get("PoisonDuration")) > 0
    assert models.number(on.get("PoisonDuration")) == pytest.approx(1.4 * models.number(off.get("PoisonDuration")), rel=0.02)


def test_shared_leech_share_on_a_real_build(engine):
    """COV78-V12 on real PoB: a settled build with a Life leech line leeches only the share its Life is below full
    (assumptions.life_leech_running = conditions.leeching_shares' Life share), inside (0, 1]."""
    from builder.search import conditions

    build = _settled(engine, "Boneshatter")
    build.call("addItem", raw="Rarity: Rare\nCOV78 Leech\nIron Ring\nLeeches 8% of Physical Damage as Life\n")
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    rate = models.number(build.call("stats", fields=["LifeLeechRate"]).get("LifeLeechRate"))
    share, how = assumptions.life_leech_running(build, texts)
    print("COV78-V12:", rate, share, how)
    assert rate > 0 and 0.0 < share <= 1.0 and "Life below full" in how
    assert "stand-in" not in how
