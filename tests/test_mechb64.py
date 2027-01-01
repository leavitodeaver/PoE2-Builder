"""MECHB64 (MECH-B): RESEARCH60 R60-1, Bonestorm's spike explosions with Pierce / Chain / Fork on the skill."""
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


def test_pierce_chain_or_fork_on_bonestorm_moves_its_explosion_off_the_struck_boss():
    """R60-1: with Pierce, Chain or Fork on Bonestorm the spike explodes at the end of its flight: the headline counts
    the spikes alone (MEDIUM-LOW); the explosion on the struck boss is the row."""
    plain = [{"label": "Projectile", "TotalDPS": 1000.0}, {"label": "Explosion", "TotalDPS": 500.0}]
    assert models.bonestorm_flight_moves(plain[0]) == []
    for field, name in (("PierceCount", "Pierce"), ("ChainMax", "Chain"), ("ForkCountMax", "Fork")):
        sets = [{**plain[0], field: 1}, plain[1]]
        assert models.bonestorm_flight_moves(sets[0]) == [name]
        mods, notes = models.multi_set_model("Bonestorm", "Projectile", sets)
        assert mods == [] and name in notes[0]["basis"] and "x1.500" in notes[0]["basis"]
        assert notes[0]["confidence"].startswith("MEDIUM-LOW") and "R60-1" in notes[0]["basis"]
        mods, notes = models.multi_set_model("Bonestorm", "Explosion", sets)  # (PoB scoring the explosion: spikes only)
        assert mods[0]["value"] == pytest.approx(100.0) and notes[0]["value"] == "x2.000"
    mods, notes = models.multi_set_model("Bonestorm", "Projectile", plain)
    assert mods[0]["value"] == pytest.approx(50.0) and notes[0]["confidence"].startswith("MEDIUM (R60-1")


def test_a_bonestorm_feeder_with_pierce_counts_its_own_hit_and_shows_the_explosion_as_a_row(monkeypatch):
    """R60-1 for Cast on Critical: "beside_off" (Pierce / Chain / Fork) adds no Energy; its reading is the row.
    (TRAIN 169 merge, as MECHB115 pinned test_mechb63's twin) Pinned to k = 1, the live threshold and post-mitigation
    averages: its numbers predate MECHB107's k."""
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)
    stats = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, "")}
    spike = {"HitChance": 100.0, "CritChance": 50.0, "PhysicalCritAverage": 2000.0}
    blast = {"HitChance": 100.0, "CritChance": 50.0, "PhysicalCritAverage": 500.0}
    feeder = {"name": "Bonestorm", "uses": 0.0, "speed": 8.0, "why": "", "final": 0.0, "row": spike}
    alone, crits_alone, _ = models.energy_feed("crit", [feeder], stats)
    off, crits, how = models.energy_feed("crit", [{**feeder, "beside_off": ("Pierce", [blast])}], stats)
    assert off == pytest.approx(alone) and crits == pytest.approx(crits_alone)
    row = (alone + 8.0 * 0.5 * 20 * 0.5) / 8.0
    assert "Pierce on it moves the explosion" in how and f"{row:.2f} Energy a use" in how and "R60-1" in how


def test_energy_past_the_maximum_is_lost_in_the_headline():
    """RESEARCH60 R60-5 (HIGH): Energy past Cast on Critical's maximum is lost, so a round takes the next whole number
    of crit hits (build 4's shape: 3.18 a round -> 4, x0.796); carried is the row."""
    assert models.energy_lost(11.038, 35.15) == pytest.approx(35.15 / 4)
    assert models.energy_lost(10.0, 30.0) == pytest.approx(10.0)  # (a whole 3 hits a round: nothing lost)
    assert models.energy_lost(5.0, 0.0) == 5.0  # (no crits counted one by one: unchanged)
    row = models.energy_overflow_row(11.038, 35.15, 35.15 / 4)
    assert "R60-5" in row and "4 of your Energy-giving hits a round" in row and "carried: 11.038" in row and "x0.796" in row
    assert models.energy_overflow_row(10.0, 30.0, 10.0) == ""
    assert models.energy_overflow_row(0.0, 30.0, 0.0) == ""


def test_skyfall_makes_six_comet_spawn_on_its_verisium_infused_share():
    """MECHB63's next (c): 3 a cast, 6 when the cast consumes a Verisium Infusion: 3 + 3 x the share of casts finding one
    (Assumptions.skyfall_infused); no share, 3 a cast as before."""
    plain, _ = models.skyfall_minion_model(0.05, "Glory", 12.0, 20.0, 0.0)
    half, notes = models.skyfall_minion_model(0.05, "Glory", 12.0, 20.0, 0.0, None, "", (0.5, "x"))
    assert plain == pytest.approx(3 * 0.05 * 20) and half == pytest.approx(4.5 * 0.05 * 20)
    assert "50% of casts Verisium-Infused" in notes[0]["basis"]
    capped, _ = models.skyfall_minion_model(1.0, "Glory", 12.0, 20.0, 0.0, None, "", (1.0, "x"))
    assert capped == pytest.approx(12.0)  # (the Limit binds: the share moves nothing)


def test_skyfall_takes_the_builds_verisium_infusions_first(engine):
    """Assumptions.skyfall_infused on real PoB: Powered by Verisium's Ward-paid uses make the Verisium Infusions (its
    count a cast from the gem); the main Fireball, with no Fire Infusion of its own, competes for them (R60-7)."""
    from builder.request.schema import BuildRequest
    from builder.search import assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball"))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Skyfall 20/0 1")
    texts = [line["text"] for line in build.call("sourceLines")["lines"]]
    a = search.assumptions
    assert a.skyfall_infused(0.1, texts) == (0.0, "the build makes no Verisium Infusion")
    build.call("addSkillGroup", text=f"{assumptions.VERISIUM} 20/0 1")
    build.ward_sustain = {assumptions.VERISIUM: (1.0, 0.5)}  # (0.5 Ward-paid uses a second)
    count = assumptions.verisium_infusions(build)[0]
    share, how = a.skyfall_infused(0.1, texts)
    print(count, share, how)
    assert count > 0 and 0 < share <= 1 and "R60-7" in how and "Skyfall's 0.100 casts/s" in how
    alone = assumptions.infusion_found(count, 0.1, 0.0, assumptions.infusion_cap(texts, "Fire", True)
                                       - assumptions.infusion_cap(texts, "Fire"))
    # (MECHD26, R60-7 "only uncovered uses compete with Skyfall", MEDIUM: Fireball has no Fire Infusion source here, so
    # its casts take Verisium ones too; before, Skyfall had them all: share == alone)
    # (U445: its four Infusions come at once, 0.5 times a second, so here there are enough for both: share == alone == 1)
    assert share <= alone and "Fireball" in how and "R60-7" in how
    build.ward_sustain = {assumptions.VERISIUM: (1.0, 0.05)}  # (few: 0.2 Infusions a second, and Fireball takes its part)
    scarce, how = a.skyfall_infused(0.1, texts)
    print(scarce, how)
    assert 0 < scarce < 0.9 and "shared with Fireball" in how


def test_the_cost_cap_scales_the_main_skill_and_its_feeders_together():
    """R60-4 (HIGH: meta-triggered spells pay their own costs): each pool's income over the main skill's and its meta
    feeders' spend; the tighter pool's share scales the main skill's DPS (the headline); none when every pool pays."""
    feeder = {"name": "Bonestorm", "used": 9.0, "speed": 18.0, "row": {"manaPerSecond": 600.0}}
    scale, row = models.mana_cap_row({"Mana": (390.0, "ManaRegenRecovery 390.0", 1000.0)}, "Bone Cage", [feeder], True)
    assert scale == pytest.approx(0.3) and row["label"] == models.MANA_CAP_LABEL and row["value"].startswith("x0.300")
    assert "1,300.0 Mana a second" in row["basis"] and "R60-4" in row["basis"] and "50% of the time" in row["basis"]
    assert models.mana_cap_row({"Mana": (2000.0, "", 1000.0)}, "Bone Cage", [feeder], True) == (1.0, None)
    assert models.mana_cap_row({"Mana": (10.0, "", 0.0)}, "Bone Cage", [], True) == (1.0, None)
    # Blood Magic: the Life pool binds, the Mana one pays nothing
    blood = {"name": "Bonestorm", "used": 18.0, "speed": 18.0, "row": {"lifePerSecond": 100.0}}
    scale, row = models.mana_cap_row({"Mana": (50.0, "", 0.0), "Life": (150.0, "LifeRegenRecovery 150.0", 200.0)},
                                     "Spark", [blood], False)
    assert scale == pytest.approx(0.5) and row["label"].startswith("Life paid") and "R60-4" not in row["basis"]


def test_a_meta_fed_main_loses_its_warcry_time_from_the_feeder_used_at_will():
    """MECHB63's leftover (a small OVERCOUNT): a triggered main's Warcry time comes off its meta's feeders: energy_feed
    starts its busy time from stats["_warcry_busy"] (Assumptions.warcry_presses), so the at-will filler gets the rest."""
    stats = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, "")}
    spike = {"HitChance": 100.0, "CritChance": 50.0, "PhysicalCritAverage": 2000.0}
    feeder = {"name": "Bonestorm", "uses": 0.0, "speed": 8.0, "why": "", "final": 0.0, "row": spike}
    full, _, _ = models.energy_feed("crit", [dict(feeder)], stats)
    less, _, how = models.energy_feed("crit", [dict(feeder)], {**stats, "_warcry_busy": 0.25})
    assert less == pytest.approx(0.75 * full) and "Warcries take 25.0% of the time" in how


def test_warcry_time_goes_to_the_feeders_when_the_main_is_meta_fed(engine):
    """Infernal Cry beside a main taken as triggered and fed by its meta's feeders (energy_fed): no "less speed" on the
    main; build.warcry_feed_busy carries the same share for energy_feed. Triggered but not fed: the LOW note as before."""
    import dataclasses

    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Infernal Cry 20/0 1")
    group = next(g for g in build.groups() if any(x["name"] == "Infernal Cry" for x in g["gems"]))
    build.set_group(index=group["index"], fullDPS=False)
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s.get("disabled")]
    main = next(s for s in found if s.name == "Boneshatter")
    own_mods, _ = search.assumptions.warcry_presses(found, main)
    share = -own_mods[0]["scale"] / 100
    assert share > 0
    triggered = dataclasses.replace(main, triggered=True)
    found = [triggered if s is main else s for s in found]
    build.energy_fed = True
    mods, notes = search.assumptions.warcry_presses(found, triggered)
    assert mods == [] and "feeders" in notes[0]["label"]
    assert build.warcry_feed_busy == pytest.approx(share, abs=1e-3)
    build.energy_fed = False
    mods, notes = search.assumptions.warcry_presses(found, triggered)
    assert mods == [] and notes[0]["confidence"] == "LOW" and build.warcry_feed_busy == 0.0
