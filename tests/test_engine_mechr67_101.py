"""MECHR67 (real PoB, on the 1.0 tree): patch 1.0.1's Cataclysm notable, and its Toxic Residue as PoB applies it.
PoB's data in force (27491293) holds no such gem, so the group list alone says that Gas Arrow has it; the rest is PoB's own."""
from __future__ import annotations

import faulthandler
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import bosses, live_stats, models, r10_patch101
from tests.test_engine_mechr67 import build, item, stats

BOW = item("Crude Bow", "Adds 50 to 60 Physical Damage", "20% chance to Poison on Hit")
MAIN = models.Skill("Lightning Arrow", 1)


@pytest.fixture(scope="module")
def engine():
    if not rules10.on():
        pytest.skip("the 1.0 tree and a 1.0 Support")
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("POE2_TREE", "1.0")  # (the live tool's tree; the engine reads it at boot)
        yield PobEngine()
    if enabled:
        faulthandler.enable()


def chance(engine):
    return engine.call("poisonChanceLeftOut", leaveOut="nothing")["chance"]


@pytest.fixture
def bow(engine, monkeypatch):
    monkeypatch.setattr(live_stats, "_folder", lambda: None)
    build(engine, "Ranger", "Deadeye", "Lightning Arrow 20/0 1", ("Weapon 1", BOW))
    engine.call("addSkillGroup", text="Gas Arrow 20/0 1", main=False, fullDPS=False)

    def groups():
        got = engine.call("groups")["groups"]
        for g in got:
            if any(x.get("name") == "Gas Arrow" for x in g.get("gems") or []):
                g["gems"].append({"name": r10_patch101.TOXIC_RESIDUE, "enabled": True})
        return got

    # Gas Arrow is kept up, a use each 4 s cloud; the time and the Mana pay for 40% of those uses
    monkeypatch.setattr(models, "press_choices", lambda b: models.PressChoices({}, fits={"Gas Arrow": 0.4}))
    monkeypatch.setattr(bosses, "stay_share", lambda s, radius, seconds, *a, **k: (1.0, f"a {radius:g} m area for {seconds:g} s"))
    return SimpleNamespace(call=engine.call, groups=groups, main_group=lambda: next(g for g in groups() if g["index"] == 1), ctx=None)


def test_the_coated_share_reaches_pobs_poison(engine, bow):
    before, dps = chance(engine), stats(engine, "PoisonDPS")[0]
    mods, notes = r10_patch101.toxic_residue(bow, MAIN, {"Speed": 1.0})
    assert "Gas Arrow's clouds lie 40% of the fight (0.10 uses a second x 4.0" in notes[0]["basis"], notes[0]["basis"]
    engine.call("setAssumptions", mods=mods, fields=[])
    assert before == pytest.approx(20, abs=0.5) and chance(engine) == pytest.approx(before + (100 - before) * 0.4, abs=0.5)
    after = stats(engine, "PoisonDPS")[0]
    assert dps > 0 and after > dps * 1.5
    # its own mods are left out of the next pass' reading: the answer doesn't move
    again, _ = r10_patch101.toxic_residue(bow, MAIN, {"Speed": 1.0})
    assert again == mods


def test_an_increased_poison_chance_is_not_counted_twice(engine, bow):
    engine.call("setAssumptions", mods=[models.raw_mod("PoisonChance", "INC", 50)], fields=[])
    left = engine.call("poisonChanceLeftOut", leaveOut="Assumption:ToxicResidue")
    assert left["scale"] == pytest.approx(1.5) and left["chance"] == pytest.approx(30, abs=0.5)
    mods, _ = r10_patch101.toxic_residue(bow, MAIN, {"Speed": 1.0})
    engine.call("setAssumptions", mods=[models.raw_mod("PoisonChance", "INC", 50), *mods], fields=[])
    assert chance(engine) == pytest.approx(30 + 70 * 0.4, abs=0.5)


def test_cataclysm_allocated_on_the_tree_makes_the_fissures_aftershock_by_themselves(engine):
    """MECHR67: the 1.0 notable Cataclysm (node 54603), with no other Slam in the build."""
    from builder.search import models
    from builder.search.assumptions import Assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Volcanic Fissure", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Volcanic Fissure"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build

    def read():
        texts = [e["text"] for e in build.call("sourceLines")["lines"]]
        mods, notes = Assumptions(build).molten_aftershock("Volcanic Fissure", texts)
        return texts, (models.added_total(mods) if mods else 0.0), notes[0]

    texts, before, _ = read()
    assert before == 0 and not models.cataclysm_every(texts)
    build.call("allocate", add=[54603])
    texts, after, note = read()
    assert models.cataclysm_every(texts) == 4.0, texts
    hit = build.call("stats", fields=["AverageDamage"])["AverageDamage"]
    speed = build.call("stats", fields=["Speed"])["Speed"]
    print("Cataclysm:", after, "DPS added beside", hit, "a hit at", speed, "a second;", note)
    assert 0 < after <= speed * 3 * 3 * hit * 1.0001, note  # (12 s: at most 3 each; a use lays at most 3 with its extras)


# --- the Sand Disk where PoB doubles it itself (1.0.1's flag): its hits are counted by weapon, so nothing doubles them again ---
SWORD = item("Shortsword", "Adds 40 to 80 Physical Damage", "Adds 200 to 400 Fire Damage")
DOUBLED = {"kind": "SkillData", "skill": "Sandblast", "key": "doubleHitsWhenDualWielding", "value": 1}  # (as engine/data10_patch.lua's)
DISK_FIELDS = ("TotalDPS", "Speed", "HeavyStunBuildupAvg", "DualWieldDoubleHits", models.SPREAD_HITS)


def disk_line(hits):
    return models.raw_mod("DPS", "MORE", 100 * (hits - 1), "Sandblast")


def test_a_main_sand_disk_reads_the_same_under_both_exports_doubling(engine):
    build(engine, "Warrior", "Titan", "Sandblast 20/0 1", ("Weapon 1", SWORD), ("Weapon 2", SWORD))
    at = next(g["index"] for g in engine.call("groups")["groups"] if any(x.get("name") == "Sandblast" for x in g.get("gems") or []))
    engine.call("setGroup", index=at, mainActiveSkill=1, statSet=2)  # (its Sand Disk; group 1 is the swords' own attack)
    spread = {"kind": "SkillData", "skill": "Sandblast", "key": models.SPREAD_KEY, "value": 40.0}

    def read(*mods):
        engine.call("setAssumptions", mods=list(mods), fields=[])
        row = engine.call("useRates", indices=[at], actives=[1], statSets=[2])["rates"][0]
        disk = next(x for x in engine.call("setRates", index=at, active=1)["sets"] if x["label"] == "Sand Disk")
        return dict(zip(DISK_FIELDS, stats(engine, *DISK_FIELDS))), row["weapons"], disk["IgniteStackPotential"]

    plain, hands, stacks = read()
    twice, both, more = read(DOUBLED)
    if hands == "both":
        pytest.skip("the data in force doubles the disk already (1.0.1)")
    assert (hands, both) == ("alternate", "both") and (plain["DualWieldDoubleHits"], twice["DualWieldDoubleHits"]) == (False, True)
    # PoB's own doubling: the damage, the ailments' stacks and a use's Heavy Stun buildup x2, its Speed as it was
    assert twice["TotalDPS"] == pytest.approx(2 * plain["TotalDPS"], rel=1e-3) and twice["Speed"] == pytest.approx(plain["Speed"])
    assert stacks > 0 and more == pytest.approx(2 * stacks, rel=1e-3)
    assert twice["HeavyStunBuildupAvg"] == pytest.approx(2 * plain["HeavyStunBuildupAvg"], rel=1e-3)
    # a main disk of 20 ticks a use, 40 hits: each reads as one weapon's hit on either data
    old, _, _ = read(disk_line(40.0), spread)
    new, both, _ = read(DOUBLED, disk_line(20.0), spread)
    assert both == "both" and new == {k: pytest.approx(v, rel=1e-3) for k, v in old.items()}
    assert new["DualWieldDoubleHits"] is False and new[models.SPREAD_HITS] == 40.0
