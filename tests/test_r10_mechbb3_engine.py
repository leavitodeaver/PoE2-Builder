"""R10 MECHBB3 (MECH-B2), on real PoB: AUDIT66 A66-9 (1.0.0 line 854), a cooldown starts when the effect begins: the
useRates fields cooldown_at_effect_1_0 reads, and its CooldownRecovery BASE lengthening PoB's Cooldown by one use."""
import faulthandler

import pytest

from builder.search import models


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _gem(name, level=20):
    return {"name": name, "support": False, "level": level, "quality": 0, "enabled": True}


def test_854_cooldown_at_effect_on_real_pob(engine, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    for name in ("Frost Bomb", "Infernal Cry"):
        build.call("setGroup", gems=[_gem(name)])
    build.call("setAssumptions", mods=[], fields=[])
    skills = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s.get("disabled")]
    cd = {s.name: s for s in skills if s.name in ("Frost Bomb", "Infernal Cry")}
    groups = sorted(s.group for s in cd.values())
    before = {r["name"]: r for r in build.call("useRates", indices=groups)["rates"]}
    print({k: {f: v.get(f) for f in ("cooldown", "castRate", "speed", "cooldownRecoveryMod", "cooldownAdded10",
                                      "storedUses", "cooldownTriggered", "cooldownChannel", "cooldownNoLimit", "warcry")}
           for k, v in before.items()})
    for name in cd:
        assert before[name]["cooldown"] > 0 and before[name]["castRate"] > 0
        assert before[name]["cooldownRecoveryMod"] == pytest.approx(1.0)
        assert not before[name].get("cooldownAdded10") and not before[name].get("cooldownTriggered")
    mods, notes = models.cooldown_at_effect_mods(build.call, skills)
    print(mods, notes)
    # (a Warcry gets no line: PoB already times its Empower share as cooldown + cast; warcry_cooldown_cycle instead)
    assert {m["skill"] for m in mods} == {"Frost Bomb"}
    assert models.warcry_cooldown_cycle(before["Infernal Cry"]) == pytest.approx(
        before["Infernal Cry"]["cooldown"] + 1 / before["Infernal Cry"]["castRate"])
    build.call("setAssumptions", mods=mods, fields=[])
    after = {r["name"]: r for r in build.call("useRates", indices=groups)["rates"]}
    print({k: {f: v.get(f) for f in ("cooldown", "castRate", "speed", "cooldownAdded10")} for k, v in after.items()})
    assert after["Infernal Cry"]["cooldown"] == pytest.approx(before["Infernal Cry"]["cooldown"])
    for name in ("Frost Bomb",):
        use = 1 / before[name]["castRate"]
        # (PoB rounds a cooldown up to server ticks: within one tick)
        assert after[name]["cooldown"] == pytest.approx(before[name]["cooldown"] + use, abs=0.04)
        assert after[name]["cooldownAdded10"] == pytest.approx(use, rel=0.01)
        assert after[name]["castRate"] == pytest.approx(before[name]["castRate"], rel=1e-6)
    # Frost Bomb's own PoB rate (its group as main) now one use per cooldown + use time
    fb = after["Frost Bomb"]
    assert fb["speed"] == pytest.approx(1 / fb["cooldown"], rel=0.01)
    # a later pass gives the same seconds (no feedback)
    again, _ = models.cooldown_at_effect_mods(build.call, skills)
    assert [round(m["value"], 4) for m in again] == [round(m["value"], 4) for m in mods]
    build.call("setAssumptions", mods=[], fields=[])


def test_r101_56_impale_takes_the_bosss_damage_taken(engine, monkeypatch):
    """RESEARCH101 R101-56: the Impale explosion (1.0.0 line 564) and Extraction take the boss's damage-TAKEN modifiers
    besides Armour. impale_parts' magnitude is PoB's Physical hit average, which carries the enemy's DamageTaken /
    PhysicalDamageTaken (CalcOffence 4290-4391; Fully Broken Armour is one, CalcPerform 727-731): +25% Physical damage
    taken on the boss (Sundered's / 1.0's Fully Broken size) gives x1.25 on one Impale, Armour unchanged."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Ruby Ring", "Item Level: 82", "Implicits: 0",
                         "100% chance to Impale Enemies on Hit with Attacks"])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    build.call("setAssumptions", mods=[], fields=[])
    before = models.impale_parts(build.call("stats", fields=models.IMPALE_FIELDS))
    taken = models.raw_mod("PhysicalDamageTaken", "INC", 25, enemy=True, hit_only=True)
    build.call("setAssumptions", mods=[taken], fields=[])
    after = models.impale_parts(build.call("stats", fields=models.IMPALE_FIELDS))
    build.call("setAssumptions", mods=[], fields=[])
    print(before, after)
    assert before["magnitude"] > 0
    assert after["magnitude"] == pytest.approx(before["magnitude"] * 1.25, rel=0.01)
    assert models.impale_explosion_factor(1.0) == pytest.approx(1.2)  # (RECHECK6: 20% of the stored damage: x1.25 too)


def test_908_background_reload_on_real_pob(engine, monkeypatch):
    """1.0.0 line 908 (crossbow ammo reloads in the background while another ammo skill fires): the bridge's useRates rows
    carry PoB's EffectiveReloadTime as `reloadTime`, and assumptions.background_reload gives the main ammo skill one
    BackgroundReload10 DPS MORE when a side ammo skill is pressed (none without presses)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    from types import SimpleNamespace

    from builder.request.schema import BuildRequest
    from builder.search import assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Permafrost Bolts", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Permafrost Bolts"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[_gem("Fragmentation Rounds")])
    build.call("setAssumptions", mods=[], fields=[])
    skills = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s.get("disabled")]
    main = next(s for s in skills if s.name == "Permafrost Bolts")
    side = next(s for s in skills if s.name == "Fragmentation Rounds")
    rows = {r["name"]: r for r in build.call("useRates", indices=sorted({main.group, side.group}))["rates"]}
    print({k: {f: v.get(f) for f in ("speed", "reloadTime", "castRate")} for k, v in rows.items()})
    assert rows["Fragmentation Rounds"]["reloadTime"] > 0
    monkeypatch.setattr(build, "objective", SimpleNamespace(press_scales={}), raising=False)
    assert assumptions.background_reload(build, skills, main) == ([], [])
    monkeypatch.setattr(build, "objective", SimpleNamespace(press_scales={"Fragmentation Rounds": 0.3}), raising=False)
    mods, notes = assumptions.background_reload(build, skills, main)
    print(mods, notes)
    assert len(mods) == 1 and mods[0]["value"] > 0 and mods[0]["skill"] == "Permafrost Bolts"
    assert notes[0]["confidence"] == "MEDIUM"


def test_shattering_roar_hit_on_real_pob(engine, monkeypatch):
    """Shattering Roar's own hit (provisional; 1.0.0 line 984): the bridge's minionSkillHit scores the Skeletal Brute with
    the Roar chosen, and assumptions.shattering_roar_hit adds it at the boss's Frozen share (0 when never Frozen)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.request.schema import BuildRequest
    from builder.search import assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[_gem("Skeletal Brute")])
    build.call("setAssumptions", mods=[], fields=[])
    skills = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s.get("disabled")]
    main = next(s for s in skills if s.name == "Fireball")
    group = next(g for g in build.groups() if any(models.SKELETAL_BRUTE in s["name"] for s in g["skills"]))
    n = next(i for i, s in enumerate(group["skills"], 1) if models.SKELETAL_BRUTE in s["name"])
    roar = build.call("minionSkillHit", index=group["index"], active=n, skill=models.SHATTERING_ROAR_ID)
    print(roar)
    assert isinstance(roar, dict) and not roar.get("reason")
    assert (roar.get("AverageDamage") or roar.get("AverageHit") or 0) > 0
    # PoB reads the level table's row 1 (6-9 on the live 1.0.1 data; 0.5's 5-7, POE2T14313); the bridge's levelBase is the
    # minion level's row (gem 20: minion level 40; 257-385 at actor level 36.3 and 357-536 at 41.4: 329-494; 0.5's 188-282)
    print("PROBE roar", {k: roar.get(k) for k in ("level", "skillBaseMin", "skillBaseMax", "levelBaseMin", "levelBaseMax")})
    assert (roar["skillBaseMin"], roar["skillBaseMax"]) == (6, 9)
    if roar.get("level") == 40:
        assert roar["levelBaseMin"] == pytest.approx(329, abs=2) and roar["levelBaseMax"] == pytest.approx(494, abs=2)
    monkeypatch.setattr(build, "ailment_uptimes", {"Frozen": 0.0}, raising=False)
    dps0, mods0, notes0 = assumptions.shattering_roar_hit(build, main)
    assert dps0 == 0.0 and mods0 == []
    monkeypatch.setattr(build, "ailment_uptimes", {"Frozen": (1.0, "test")}, raising=False)
    dps, mods, notes = assumptions.shattering_roar_hit(build, main)
    print(dps, notes)
    assert notes and notes[-1]["confidence"] == "LOW" and "first row" in notes[-1]["basis"]


def test_915_explosive_shot_cannot_ignite_on_real_pob(engine, monkeypatch):
    """1.0.0 line 915: Explosive Shot can no longer Ignite: lost_abilities_1_0's CannotIgnite on it zeroes PoB's
    Ignite chance for it (CalcOffence 5532 / 5584)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Explosive Shot", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Explosive Shot"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setAssumptions", mods=[], fields=[])
    fields = ["IgniteChanceOnHit", "IgniteDPS", "TotalDPS"]
    before = build.call("stats", fields=fields)
    skill = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"] if s["name"] == "Explosive Shot")
    mods, _ = models.lost_abilities_1_0(skill)
    build.call("setAssumptions", mods=mods, fields=[])
    after = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=[], fields=[])
    print(before, after)
    assert not after.get("IgniteChanceOnHit") and not after.get("IgniteDPS")
    assert after.get("TotalDPS") == pytest.approx(before.get("TotalDPS"), rel=1e-6)  # (the hit itself unchanged)
