"""MECHD19: coverage templates of MECH-D's slices (pure: no PoB engine)."""
import math

from builder.ledger import coverage
from builder.search import models


def _skeletons(n=2, group=4):
    return models.Skill("Skeletal Warrior", group, summon={"persistent": True, "duration": 0, "limit": n})


def test_tithe_slots_loss_and_replace_readings():
    assert models.tithe_slots(0.0) == (0.0, 0.0)
    lost, kept = models.tithe_slots(0.05)  # a = 1 gain in 20 s
    terms = [1, 1, 0.5, 1 / 6]
    assert math.isclose(lost, 1 - (1 / 6) / sum(terms))
    assert lost <= kept <= 3
    assert models.tithe_slots(10.0)[0] > 2.9 and models.tithe_slots(10.0)[1] > 2.99


def test_tithe_values_read_the_twins_daemons():
    from builder.search import bosses
    there = bosses.still_there({}, 1.9, 0.099)[0]  # (MECHD22: placed on the boss, landing 0.099 s later in 1.9 m)
    assert 0.95 < there < 1.0
    dps, speed, how = models.tithe_mod_value("MonsterAbyssalCrystalMineWall1", {}, 10.0)
    assert math.isclose(dps, 272.5 / 15 * there) and speed == 0 and "15 s" in how and "0.099 s later" in how
    assert math.isclose(models.tithe_mod_value("MonsterAbyssalCrystalMineWall1", {}, 10.0, 3)[0], 3 * 272.5 / 15 * there)
    # (MECHD19 fix, R96: two rings about you, 2.2-3.2 m and 5.0-6.2 m; a melee player misses both)
    assert models.tithe_mod_value("MonsterAbyssSiphonAura1", {}, 1.0)[0] == 0  # (the default boss 0.3 m across)
    assert models.tithe_mod_value("MonsterAbyssSiphonAura1", {}, 4.0)[0] == 0  # (between the rings)
    assert math.isclose(models.tithe_mod_value("MonsterAbyssSiphonAura1", {}, 2.7)[0], 145.7)
    assert math.isclose(models.tithe_mod_value("MonsterAbyssSiphonAura1", {}, 5.6)[0], 145.7)
    assert models.tithe_mod_value("MonsterAbyssSiphonAura1", {}, 30.0)[0] == 0
    assert math.isclose(models.tithe_mod_value("MonsterAbyssalCrystalMineWall1", {}, 10.0, 12)[0], 12 * 272.5 / 15 * there)
    dps, speed, _ = models.tithe_mod_value(models.AMANAMU_SHADE, {}, 10.0)
    assert dps == 0 and math.isclose(speed, 10.0)  # +20% for 3 s of each 6 s
    for mod in ("MonsterAbyssMeteor", "MonsterAbyssImmuneAura1", "MonsterAbyssLightlessFaction1"):
        assert models.tithe_mod_value(mod, {}, 1.0)[:2] == (0.0, 0.0)


def test_tithe_model_feeds_on_the_supported_minions_deaths(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5's trigger; 1.0 line 1170's Cull: test_mechd22)
    skel, offering = _skeletons(), models.Skill("Pain Offering", 3)
    supports = {4: [models.AMANAMU]}
    mods, notes = models.amanamu_tithe_model([skel, offering], None, {}, supports, {}, 10.0)
    deaths = models.minion_died_rate([skel, offering], None, {}, supports, 0.0, {})[0]
    held = models.tithe_slots(0.5 * deaths)[0]
    values = [models.tithe_mod_value(x, {}, 10.0) for x in models.AMANAMU_POOL]
    assert deaths > 0 and notes[0]["entry"] == models.AMANAMU_ENTRY
    assert mods[0] == models.added_input("AmanamuTithe", held * sum(v[0] for v in values) / 15)
    assert mods[1]["line"] == "1% increased Movement Speed" and math.isclose(mods[1]["scale"], round(held * 10 / 15, 4),
                                                                             abs_tol=1e-3)
    replace = models.amanamu_tithe_model([skel, offering], None, {}, supports, {}, 10.0, "replace")[0]
    assert replace[0]["value"] >= mods[0]["value"]


def test_tithe_without_support_or_deaths(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5's trigger)
    skel = _skeletons()
    assert models.amanamu_tithe_model([skel], None, {}, {4: ["Other"]}, {}, 2.0) == ([], [])
    mods, notes = models.amanamu_tithe_model([skel], None, {}, {4: [models.AMANAMU]}, {}, 2.0)
    assert mods == [] and notes[0]["value"] == "0 held"
    # an unsupported group's minions don't feed it
    other = _skeletons(group=5)
    mods, _ = models.amanamu_tithe_model([other, skel, models.Skill("Pain Offering", 3)], None, {},
                                         {4: ["Other"], 5: [models.AMANAMU]}, {}, 2.0)
    assert mods  # group 5's skeletons are impaled too (the Offering takes any skeleton)


def test_mechd19_ledger_marks_its_stats():
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, models.AMANAMU_STAT, models.AMANAMU) == ("model", models.AMANAMU_ENTRY)


def test_persistent_ground_three_slows_the_boss_cooldown_moves():
    from builder.search import bosses
    slow, notes = models.ground_cooldown_slow(-30.0, 0.5, 4.0, "Gas Arrow", ["Spark"])
    assert slow[0] == 0.3 and notes[0]["entry"] == models.PG_SLOW_ENTRY and "Spark" in notes[0]["basis"]
    half, _ = models.ground_cooldown_slow(-30.0, 0.1, 5.0, "Gas Arrow")
    assert abs(half[0] - 0.15) < 1e-12
    assert models.ground_cooldown_slow(-30.0, 0.0, 5.0, "")[0] is None
    base = {"_boss": "The Aberration"}
    rate, metres, _ = bosses.relocations(base)
    slowed, metres2, how = bosses.relocations({**base, bosses.COOLDOWN_SLOW_INPUT: slow})
    assert rate > 0 and abs(slowed - rate * 0.7) < 1e-12 and metres2 == metres and "Persistent Ground III" in how
    assert bosses.relocations({**base, bosses.COOLDOWN_SLOW_INPUT: slow}, "skills") == bosses.relocations(base, "skills")


def test_held_boss_passes_the_cooldown_slow():
    from types import SimpleNamespace

    from builder.search import bosses
    build = SimpleNamespace(boss_cooldown_slow=(0.3, "x"))
    assert bosses.held_boss(build)[bosses.COOLDOWN_SLOW_INPUT] == (0.3, "x")
    assert bosses.COOLDOWN_SLOW_INPUT not in bosses.held_boss(SimpleNamespace())


def test_mechd19_persistent_ground_entry():
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, models.PG_SLOW_STAT, models.PG_SLOW_GEM) == ("model", models.PG_SLOW_ENTRY)


def test_mechd19_beast_entries_name_their_mods():
    from builder.ledger import entries
    raw = {e.id: str(e.raw) for e in entries()}
    assert "MonsterAbyssImmuneAura1" in raw["model-mechd19-beast-undying-will-zero"]
    assert "MonsterMinionsTakeLifeInstead1" in raw["model-mechd19-beast-minions-take-life-reported"]


def test_movement_slows_make_the_boss_slowed_with_their_skill_the_main():
    mods, notes = models.move_slow_mods("Oil Grenade", ["Oil Grenade", "Vine Arrow"])
    assert mods == [models.raw_mod("MovementSpeed", "INC", -20.0, tag="MoveSlow", enemy=True)]
    assert notes[0]["entry"] == models.MOVE_SLOW_ENTRY and notes[1]["value"] == "not counted"
    assert models.move_slow_mods("Entangle")[0][0]["value"] == -7.5
    assert models.move_slow_mods("Spark", ["Whirling Slash"])[0] == []
    assert models.move_slow_mods("Spark") == ([], [])


def test_mechd19_movement_slow_entry():
    covered = coverage.stat_entries()
    for stat, skill in (("skill_base_oil_movement_speed_+%_final_to_apply", "Oil Grenade"),
                        ("active_skill_base_slow_debuff_movement_speed_+%_final", "Vine Arrow"),
                        ("entangle_base_movement_speed_+%_final_per_applied_stack", "Entangle")):
        assert coverage.stat_covered(covered, stat, skill) == ("model", models.MOVE_SLOW_ENTRY)


def test_beast_object_auras_read_r96():
    # Invulnerability: you within 5 m: 4.9 / 12 less damage taken, x alive
    mods, how = models.beast_object_lines("MonsterImmuneAura1", 3, True, (1.0, True), 0.3, 0.5)
    assert mods[0]["line"] == "1% less Damage taken" and math.isclose(mods[0]["scale"], round(100 * 4.9 / 12 * 0.5, 4),
                                                                      abs_tol=1e-3)
    assert models.beast_object_lines("MonsterImmuneAura1", 3, False, (1.0, True), 0.3)[0] == []
    assert len(models.beast_object_lines("MonsterImmuneAura2", 3, True, (1.0, True), 0.3)[0]) == 2
    heal = models.beast_object_lines("MonsterHealingNova1", 3, True, None, 0.3)[0]
    assert math.isclose(heal[0]["scale"], 2.75, abs_tol=1e-3)
    assert models.beast_object_lines("MonsterHealingNova1", 3, True, None, 0.3, roles=("offence",))[0] == []
    # Hinder: a melee beast (1 m) within 3 m of the boss: its Slow; a far one (8 m) not
    hinder = models.beast_object_lines("MonsterHinderAura1", 3, False, (1.0, True), 0.3)[0]
    assert hinder == [models.raw_mod("MovementSpeed", "INC", -15.0, tag=models.BEAST_TAG, enemy=True)]
    assert models.beast_object_lines("MonsterHinderAura1", 3, False, (8.0, False), 0.3)[0] == []
    # Siphon ring 2.8-3.8 m: a melee beast misses, a beast at 2.6 m attack range hits
    assert models.beast_object_lines("MonsterManaSiphonAura1", 3, False, (1.0, True), 0.3)[0] == []
    ring = models.beast_object_lines("MonsterManaSiphonAura1", 3, False, (2.6, False), 0.3)[0]
    assert ring and ring[0]["fn"] in models.ADDED_FNS
