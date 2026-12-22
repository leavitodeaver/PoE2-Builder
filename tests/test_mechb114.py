"""MECHB114: engine-free tests (TRAIN 168 rebase: MECHB107's pre-mitigation crit reading on a shield attack's hand)."""
import pytest

from builder.search import models


def test_premit_reads_the_offhand_of_a_shield_attack(monkeypatch):
    # (RAMP12 x MECHB107) a shield attack hits with the OFF hand only: its pre-mitigation crit is OffHand.<Type>StoredCritAvg
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", True)
    stats = {"OffHand.PhysicalStoredHitAvg": 2_500.0, "OffHand.PhysicalStoredCritAvg": 6_000.0,
             "OffHand.PhysicalHitAverage": 2_000.0, "OffHand.PhysicalCritAverage": 5_000.0}
    typed, premit = models.premit_averages(stats)
    assert premit
    assert typed["Physical"] == pytest.approx((2_500.0, 6_000.0))


def test_splinter_life_stages_read_the_life_stat_and_time(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR60: 0.5's numbers; 1.0's: test_mechr60_numbers10)
    support = {models.TOTEM_SPLINTER_STAT: 2, models.SPLINTER_ACTIONS_STAT: 1, models.SPLINTER_SPEED_STAT: -10,
               models.SPLINTER_DAMAGE_STAT: -20, models.SPLINTER_LIFE_STAT: -20}
    stages = models.splinter_life_stages(support)
    assert [m for m, _ in stages] == pytest.approx([1.0, 0.8, 0.64])
    span = [1.0, 2 / 0.9, 4 / 0.81]
    assert [s for _, s in stages] == pytest.approx([t / sum(span) for t in span])


def test_splinter_life_falls_back_to_the_damage_stat_and_none_without_the_support(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR60: 0.5's numbers; 1.0's: test_mechr60_numbers10)
    stages = models.splinter_life_stages({models.TOTEM_SPLINTER_STAT: 2, models.SPLINTER_DAMAGE_STAT: -15,
                                          models.SPLINTER_SPEED_STAT: -7})
    assert [m for m, _ in stages] == pytest.approx([1.0, 0.85, 0.85 ** 2])
    assert models.splinter_life_stages({}) == []


def test_totem_boss_kills_weights_the_splinters_life(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR60: 0.5's numbers; 1.0's: test_mechr60_numbers10)
    from builder.search import assumptions
    seen = []

    def fake(defence, life, *a, **k):
        seen.append(life)
        return 1000.0 / life, "how"
    monkeypatch.setattr(assumptions, "boss_kills", fake)

    class Build:
        ctx = None
        def call(self, what, **kw):
            return {"input": {}} if what == "getConfig" else {}
    totem = models.Skill.of({"name": "Shockwave Totem", "group": 1, "totemLimit": 1,
                             "supportStats": {models.TOTEM_SPLINTER_STAT: 2, models.SPLINTER_LIFE_STAT: -20,
                                              models.SPLINTER_SPEED_STAT: -10, models.SPLINTER_ACTIONS_STAT: 1}})
    out = assumptions.totem_boss_kills(Build(), [totem], None, {"Shockwave Totem": {"totemLife": 1000.0}}, {"_boss": "x"})
    rate, how = out["Shockwave Totem"]
    stages = models.splinter_life_stages(totem.support_stats)
    assert rate == pytest.approx(sum(sh * 1000.0 / (1000.0 * m) for m, sh in stages))
    assert rate > 1.0 and "Splinter Totem" in how
    monkeypatch.setattr(models, "TOTEM_SPLINTER_LIFE", False)
    assert assumptions.totem_boss_kills(Build(), [totem], None, {"Shockwave Totem": {"totemLife": 1000.0}},
                                        {"_boss": "x"})["Shockwave Totem"][0] == pytest.approx(1.0)


def test_an_imported_fen_toad_tick_is_taken_off():
    from types import SimpleNamespace

    from builder.search import assumptions
    sets = []

    class Build:
        def groups(self):
            return [{"index": 3, "fullDPS": True, "label": "", "skills": [{"name": "Bursting Fen Toad"}]},
                    {"index": 4, "fullDPS": True, "label": "", "skills": [{"name": "Lightning Arrow"}]}]

        def set_group(self, **kw):
            sets.append(kw)
    me = SimpleNamespace(build=Build(), extra_groups=set(), UNTICK_SKILLS=assumptions.Assumptions.UNTICK_SKILLS,
                         UNTICK_WHY=assumptions.Assumptions.UNTICK_WHY)
    assert assumptions.Assumptions.untick_imported(me)
    assert sets == [{"index": 3, "fullDPS": False}]
    assert "on a Kill" in me.untick_notes[0]["basis"]


def _fsets(**dps):
    return [{"label": k.replace("_", " "), "DPS": v, "TotalDPS": v, "AverageDamage": v} for k, v in dps.items()]


def test_branch_reach_geometry():
    import math
    # a nova starts at the boss
    assert models.fissure_branch_reach("nova", 0.3, 2.0)[0] == 1.0
    # a 0.4 m boss 2 m off: reach 1.4 m, asin(0.7) / 180 deg of the directions
    share, how = models.fissure_branch_reach("line", 0.4, 2.0)
    assert share == pytest.approx(math.degrees(math.asin(0.7)) / 180.0)
    assert "A61-7" in how
    # R93-8's seen angles only: (44.4 - 40) / 140
    assert models.fissure_branch_reach("line", 0.4, 2.0, seen=True)[0] == pytest.approx(
        (math.degrees(math.asin(0.7)) - 40.0) / 140.0)
    # the support's -35% area narrows the branch: reach 0.4 + sqrt(0.65)
    assert models.fissure_branch_reach("line", 0.4, 2.0, -35)[0] == pytest.approx(
        math.degrees(math.asin((0.4 + math.sqrt(0.65)) / 2.0)) / 180.0)
    # a boss as big as the distance stands on the start: every branch; no distance -> 2 m
    assert models.fissure_branch_reach("slam", 1.0, None)[0] == 1.0
    assert models.fissure_branch_reach("line", 0.4, None)[0] == share


def test_volcanic_fissure_branches_per_fissure_at_reach(monkeypatch):
    monkeypatch.setattr(models, "FISSURE_BRANCHES", "reach")  # (MECHB115: any direction is a row now)
    from builder.search.models import Skill
    vf = Skill("Volcanic Fissure", 1, attack=True, melee=True)
    level = {models.FISSURE_BASE_STAT: 1, "number_of_branching_fissures": 2}
    upheaval = {models.FISSURE_EXTRA_STAT: 1}
    reach = models.fissure_branch_reach("line", 0.4, 2.0)[0]
    mods, notes = models.fissure_count_model(vf, "Volcanic Fissure", _fsets(Volcanic_Fissure=100.0), level, upheaval,
                                             [], 0.4, distance=2.0)
    # 2 Fissures (Upheaval I) + 2 branches from each at the reach share
    assert mods[0]["value"] == pytest.approx(100 * (2 + 4 * reach - 1), abs=0.01)
    basis = notes[0]["basis"]
    assert "R95-18" in basis and "every branch at the boss" in basis and "one set of branches a use" in basis
    monkeypatch.setattr(models, "FISSURE_BRANCHES", "start")
    assert models.fissure_count_model(vf, "Volcanic Fissure", _fsets(Volcanic_Fissure=100.0), level, upheaval, [], 0.4,
                                      distance=2.0)[0][0]["value"] == pytest.approx(100 * (2 + 4 - 1), abs=0.01)
    monkeypatch.setattr(models, "FISSURE_BRANCHES", "use")
    assert models.fissure_count_model(vf, "Volcanic Fissure", _fsets(Volcanic_Fissure=100.0), level, upheaval, [], 0.4,
                                      distance=2.0)[0][0]["value"] == pytest.approx(
        100 * (2 + 2 * models.fissure_branch_reach("line", 0.4, 2.0, seen=True)[0] - 1), abs=0.01)  # (MECHB115: seen)


WELL = ["Skeletal Minions you would create instead grant you Umbral Souls for each Minion you would have created"]


def _skel(name="Skeletal Warrior", limit=4):
    return models.Skill(name, group=3, summon={"limit": limit, "duration": 0, "persistent": True, "skeleton": True})


def test_umbral_well_leaves_offerings_no_target(monkeypatch):
    pain = models.Skill("Pain Offering", group=1)
    skel = _skel()
    assert models.offering_untargeted([pain, skel], []) is None
    why = models.offering_untargeted([pain, skel], WELL)
    assert why and "R95-2" in why
    # a Skeleton Spectre stays a target; Unearth's Bone Constructs and the Culling-range line keep PoB's Offering
    spectre = models.Skill("Bind Spectre", group=4, summon={"limit": 1, "duration": 0, "persistent": True, "skeleton": True})
    assert models.offering_untargeted([pain, skel, spectre], WELL) is None
    assert models.offering_untargeted([pain, skel, models.Skill("Unearth", group=5)], WELL) is None
    assert models.offering_untargeted([pain, skel], WELL + ["Your Offerings can target Enemies in Culling range"]) is None
    monkeypatch.setattr(models, "UMBRAL_OFFERINGS", False)
    assert models.offering_untargeted([pain, skel], WELL) is None


def test_umbral_well_offering_casts_and_impales_none():
    pain = models.Skill("Pain Offering", group=1)
    skel = _skel()
    assert models.offering_casts([pain, skel])[0] > 0
    casts, how, _ = models.offering_casts([pain, skel], WELL)
    assert casts == 0.0 and "Umbral" in how
    assert [k.name for k in models.offering_skeletons([pain, skel], WELL)] == ["Pain Offering"]


def test_spike_model_takes_an_untargeted_offering_off():
    mods, notes = models.offering_spike_model({"Bone Offering": {"up": 0.0, "none": "no target (R95-2)", "rows": {}}})
    assert mods[0]["name"] == "BuffEffect" and mods[0]["value"] == -100.0
    assert notes[0]["value"] == "0%" and "R95-2" in notes[0]["basis"]


def test_hollow_shell_presses_take_the_players_time(monkeypatch):
    main = models.Skill("Spark", group=1)
    mods, notes = models.hollow_shell_time(0.6, main)
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(-10.0)
    assert mods[0][models.PLAYER_TIME_KEY].startswith("Hollow Shell")
    assert "A61-11" in notes[0]["basis"] and "without it" in notes[0]["play"]
    # a minion main: a marker the ledger charges with no add-back
    minion = models.Skill("Raise Zombie", group=1, summon={"limit": 3})
    marker = models.hollow_shell_time(0.6, minion)[0][0]
    assert marker[models.TIME_DEDUCTED] and marker[models.TIME_TAKEN] is False
    assert marker[models.PLAYER_TIME_SHARE] == pytest.approx(0.1)
    assert models.hollow_shell_time(0.0, main) == ([], [])
    monkeypatch.setattr(models, "HOLLOW_SHELL_TIME", False)
    assert models.hollow_shell_time(0.6, main) == ([], [])


def test_umbral_well_makes_no_skeletal_minion(monkeypatch):
    skel, reaver = _skel(), _skel("Skeletal Reaver", 2)
    zombie = models.Skill("Raise Zombie", group=5, summon={"limit": 3, "duration": 0, "persistent": True})
    spark = models.Skill("Spark", group=1)
    found = [spark, skel, reaver, zombie]
    assert models.umbral_gone(found, [])[0] == found
    kept, notes = models.umbral_gone(found, WELL)
    assert [k.name for k in kept] == ["Spark", "Raise Zombie"]
    assert "Skeletal Warrior" in notes[0]["value"] and "Skeletal Reaver" in notes[0]["value"]
    # the main skill's own copy stays
    assert [k.name for k in models.umbral_gone(found, WELL, skel)[0]] == ["Spark", "Skeletal Warrior", "Raise Zombie"]
    monkeypatch.setattr(models, "UMBRAL_GONE", False)
    assert models.umbral_gone(found, WELL) == (found, [])


def test_umbral_well_takes_the_skeletons_off_pobs_minion_counts():
    found = [_skel(), _skel("Skeletal Reaver", 2), _skel("Skeletal Reaver", 2)]
    found[2] = models.Skill("Skeletal Reaver", group=6, summon={"limit": 2, "duration": 0, "persistent": True})
    _, notes = models.umbral_gone(found, WELL)
    mods = models.umbral_presence_mods(notes)
    assert {m["name"] for m in mods} == {"Multiplier:MinionPresenceCount", "Multiplier:SummonedMinion"}
    assert all(m["value"] == -6.0 for m in mods)  # 4 Warriors + 2 Reavers (one limit a kind)
    assert models.umbral_presence_mods([]) == []


def test_mad_flight_presses_feed_the_command_readers():
    extra = {models.MAD_FLIGHT_COMMAND: 0.08}
    assert models.command_uses([], extra)[0] == pytest.approx(0.08)
    assert "Mad Flight" in models.command_uses([], extra)[1][0]
    assert models.command_uses([], None) == (0.0, [])
    puppet = ["20% Surpassing chance to gain a Puppet Master stack whenever you use a Command Skill"]
    assert models.puppet_master_model([], puppet)[0] == []
    mods, notes = models.puppet_master_model([], puppet, extra)
    assert mods and "Mad Flight" in notes[0]["basis"]
    belt = ["10% increased Minion Damage per different Command Skill used in the past 15 seconds"]
    mods, notes = models.different_commands_model([], belt, extra)
    assert notes[0]["value"] == "+10%"  # (one press every 12.5 s: every 15 s window holds one)
    horde = ["25% Chance to revive a random Permanent Minion whenever you use a Command Skill"]
    assert models.forced_revives([], horde, 0.0, None, extra)[0] == pytest.approx(0.25 * 0.08)
    assert models.forced_revives([], horde, 0.0, None)[0] == 0.0
