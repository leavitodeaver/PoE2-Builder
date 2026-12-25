"""MECHB118's R10 models (MECH-B1: minions, companions, spectres, Ancestors, totems): the 1.0 rules (rules10.on())."""
import pytest

from builder.search import models

NOTABLE = "15% chance to gain Archon of Undeath when you use a Command skill"


def _up(rate: float) -> float:
    return 10 / (10 + 20 + 1 / rate)


def test_archon_of_undeath_1_0_more_damage_reaches_undead_minions_only(monkeypatch):
    """1.0.0 line 571 / 873: 25% more Undead Minion Damage; a Skeletal Reaver is Undead, a tamed beast is not."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    reaver = models.Skill(name="Skeletal Reaver", group=1, summon={"limit": 2, "persistent": True})
    beast = models.Skill(name="Tamed Companion", group=2, summon={"limit": 1, "persistent": True})
    mods, notes = models.archon_of_undeath_model([reaver, beast], [NOTABLE])
    up = _up(0.15 * 2 / 4)  # (MECHD28, R102-8: the 2 Reavers' Enrage in turn, 2 presses a 4 s; TRAIN173 re-pin, as 655d819a4)
    dealt = [m for m in mods if m.get("line") == "Minions deal 1% more Damage"]
    assert [(m["skill"], m["group"]) for m in dealt] == [("Skeletal Reaver", 1)]
    assert dealt[0]["scale"] == pytest.approx(25 * up, rel=1e-3)
    assert "Tamed Companion (not Undead)" in notes[0]["basis"]


def test_archon_of_undeath_1_0_a_soul_crystal_group_is_undead(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    reaver = models.Skill(name="Skeletal Reaver", group=1, summon={"limit": 2, "persistent": True})
    soul = models.Skill(name="Tamed Companion", group=3, summon={"limit": 1, "persistent": True})
    beast = models.Skill(name="Tamed Companion", group=2, summon={"limit": 1, "persistent": True})
    mods, _ = models.archon_of_undeath_model([reaver, beast, soul], [NOTABLE], soul_groups=[3])
    assert sorted((m["skill"], m["group"]) for m in mods if m.get("line")) == [("Skeletal Reaver", 1),
                                                                                ("Tamed Companion", 3)]


def test_archon_of_undeath_1_0_no_undead_minion_no_damage(monkeypatch):
    """A Command source but only living minions (the Azmerian Wolf): no damage and no Command speed-up in 1.0."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    wolf = models.Skill(name="Azmerian Wolf", group=1, summon={"limit": 1, "persistent": True})
    mods, notes = models.archon_of_undeath_model([wolf], [NOTABLE])
    assert mods == [] and notes[0]["value"] == 0 and "no Undead minions" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5: every minion, and its Command 200% more)
    mods, notes = models.archon_of_undeath_model([wolf], [NOTABLE])
    assert {m.get("type") for m in mods if m.get("name") == "CooldownRecovery"} == {"MORE"} and notes[0]["value"] > 0


def test_archon_of_undeath_1_0_commands_100_increased_on_undead_and_taken_back_off(monkeypatch):
    """100% increased Cooldown Recovery at the Archon's average (100 x up, an INC) on the Undead commander; the gains
    read the Commands with that increase taken back off (c - a)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    reaver = models.Skill(name="Skeletal Reaver", group=1, summon={"limit": 2, "persistent": True})
    mods, notes = models.archon_of_undeath_model([reaver], [NOTABLE])
    up = _up(0.15 * 2 / 4)  # (MECHD28, R102-8: the 2 Reavers' Enrage in turn, 2 presses a 4 s; TRAIN173 re-pin, as 655d819a4)
    speed = next(m for m in mods if m.get("name") == "CooldownRecovery")
    assert speed["type"] == "INC" and speed["skill"] == "Skeletal Reaver"
    assert speed["value"] == pytest.approx(100 * up, rel=1e-3)
    assert notes[0][models.UNDEATH_COMMAND_STAT] == pytest.approx(1 + up, rel=1e-3)
    sped = models.Skill(name="Skeletal Reaver", group=1, summon=reaver.summon, cooldown_recovery=1 + up)
    _, again = models.archon_of_undeath_model([sped], [NOTABLE], command_prior=1 + up)
    assert again[0]["value"] == notes[0]["value"]


def test_undead_minion_names_follow_the_1_0_list():
    undead = ["Raise Zombie", "Skeletal Arsonist", "Skeletal Brute", "Skeletal Cleric", "Skeletal Frost Mage",
              "Skeletal Reaver", "Skeletal Sniper", "Skeletal Storm Mage", "Skeletal Warrior", "Summon Spectre",
              "Unearth", "Summon Skeleton Warrior"]
    for name in undead:
        assert models.undead_minion(models.Skill(name=name, summon={"limit": 1}))
    for name in ["Azmerian Wolf", "Tamed Companion", "Summon Infernal Hound", "Mist Raven"]:
        assert not models.undead_minion(models.Skill(name=name, summon={"limit": 1}))
    assert not models.undead_minion(models.Skill(name="Skeletal Warrior"))  # (not a minion skill)


def test_companions_revive_after_15_s_in_1_0(monkeypatch):
    """1.0.0 line 589: a Companion's Revival Timer is 15 s, other minions 7.5 s; the count-weighted mean; revival speed
    divides it too (UNVERIFIED); the Infernal Hound is no Companion in 1.0 (line 754)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    beast = models.Skill.of({"name": "Tamed Companion", "group": 1, "companion": True,
                             "summon": {"limit": 1, "persistent": True, "reviveBase": 12.0}})
    skel = models.Skill(name="Skeletal Warrior", group=2, summon={"limit": 3, "persistent": True})
    assert models.companion_revive(beast) and not models.companion_revive(skel)
    t, how = models.revive_seconds([beast])
    assert t == pytest.approx(15.0) and "the Companions' 15 s timer" in how and "instead" not in how
    assert models.revive_seconds([beast, skel])[0] == pytest.approx((15 + 3 * 7.5) / 4)
    fast = models.Skill.of({"name": "Tamed Companion", "group": 1, "companion": True,
                            "summon": {"limit": 1, "persistent": True, "reviveSpeed": 1.5}})
    t, how = models.revive_seconds([fast])
    assert t == pytest.approx(10.0) and "revival speed x1.50" in how
    hound = models.Skill.of({"name": "Summon Infernal Hound", "group": 3, "companion": True,
                             "summon": {"limit": 1, "persistent": True}})
    assert not models.companion_revive(hound) and models.revive_seconds([hound])[0] == pytest.approx(7.5)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.revive_seconds([beast])[0] == pytest.approx(7.5)


def _plague(cap=15257.0, gain=4.0):
    buff = models.Skill("Plague Bearer", group=3, level_stats={models.PLAGUE_GAIN: gain, models.PLAGUE_CAP: cap,
                                                               "base_deal_no_damage": 1})
    nova = models.Skill("Plague Bearer", group=3, cast_time=1.0, level_stats={models.PLAGUE_AREA: 6})
    return buff, nova


def test_plague_bearer_1_0_unscalable_hit_beside_pob(monkeypatch):
    """1.0.0 line 1063: 6% stored, cap 22886 at level 20, the hit unscalable: PoB's nova at 0, the stored amount beside
    PoB's total following the what-if's PoisonDPS, through the boss's Armour."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)  # (MECHR64: the note's numbers over PoB's 0.5 data only)
    buff, nova = _plague()
    mods, notes = models.plague_bearer_model(buff, nova, 10_000.0, radius=1.8, distance=2.0, boss_radius=1.0,
                                             boss_armour=8000.0)
    data = {m["key"]: m["value"] for m in mods if m["kind"] == "SkillData"}
    assert data["PhysicalMin"] == data["PhysicalMax"] == 0
    cap = 15257 * 22886 / 15257
    assert data["cooldown"] == pytest.approx(cap / 600, rel=1e-4)  # (6% of 10,000 a second)
    cut = 8000 / (8000 + 10 * cap)
    added = next(m for m in mods if m.get("kind") == "Derived")
    assert added["fn"] == models.ADDED_FN and added["args"]["field"] == "PoisonDPS"
    poison = models.POISON_MAGNITUDE * models.conditions_ailment_seconds("Poison")  # (its Necrotic Poison, MECH147)
    assert added["args"]["factor"] == pytest.approx(0.06 * ((1 - cut) + poison))
    assert models.added_total(mods) == pytest.approx(600 * ((1 - cut) + poison), rel=1e-3)
    assert "Unscalable" in notes[0]["basis"] and "Necrotic Poison" in notes[0]["basis"]
    # (RESEARCH101 R101-56: the boss's damage taken still applies; its Chaos resistance cuts the Poison)
    mods, notes = models.plague_bearer_model(buff, nova, 10_000.0, radius=1.8, distance=2.0, boss_radius=1.0,
                                             boss_armour=8000.0, taken=(1.25, 1.1), chaos_resist=20.0)
    added = next(m for m in mods if m.get("kind") == "Derived")
    assert added["args"]["factor"] == pytest.approx(0.06 * ((1 - cut) * 1.25 + poison * 0.8 * 1.1))
    assert "x1.250 on the hit" in notes[0]["basis"] and "RE-CHECK at 1.0" in notes[0]["basis"]


def test_plague_bearer_1_0_capped_by_cast_time_is_fixed(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)  # (MECHR64: the note's numbers over PoB's 0.5 data only)
    buff, nova = _plague(cap=100.0)
    mods, _ = models.plague_bearer_model(buff, nova, 1e6, radius=1.8, distance=1.0)
    added = next(m for m in mods if m.get("kind") == "Derived")
    poison = models.POISON_MAGNITUDE * models.conditions_ailment_seconds("Poison")
    assert "fixed" in added["args"] and models.added_total(mods) == pytest.approx(150.0 * (1 + poison), rel=1e-3)
    mods, notes = models.plague_bearer_model(buff, nova, 10_000.0, radius=1.8, distance=6.0, boss_radius=1.0)
    assert models.added_total(mods) == 0 and "out of reach" in notes[0]["value"]


def test_muster_1_0_counts_undead_reviving_kinds_and_supports_undead_only(monkeypatch):
    """1.0.0 line 1288: 7% more per different Undead Reviving kind, on Undead minions only: the hound neither counts
    nor gains; a Muster-supported Azmerian Wolf gets its more taken back off."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    warriors = models.Skill("Skeletal Warrior", 1, summon={"persistent": True, "limit": 2, "reviveSpeed": 1.0},
                            support_stats={models.MUSTER_STAT: 7})
    mages = models.Skill("Skeletal Frost Mage", 4, summon={"persistent": True, "limit": 2, "reviveSpeed": 1.0})
    hound = models.Skill("Summon Infernal Hound", 2, summon={"persistent": True, "limit": 1, "reviveSpeed": 1.0})
    wolf = models.Skill("Azmerian Wolf", 3, summon={"persistent": True, "limit": 1, "reviveSpeed": 1.0},
                        support_stats={models.MUSTER_STAT: 7})
    mods, notes = models.muster_kinds_model([warriors, mages, hound, wolf])
    assert {"kind": "Raw", "name": models.MUSTER_MULTIPLIER, "type": "OVERRIDE", "value": 2} in mods
    less = [m for m in mods if m.get("kind") == "Line"]
    assert [(m["skill"], m["group"]) for m in less] == [("Azmerian Wolf", 3)]
    assert less[0]["scale"] == pytest.approx(100 * (1 - 1 / 1.14), abs=1e-3)
    assert "Azmerian Wolf gives nothing" in notes[0]["basis"]


def test_spell_totem_1_0_twenty_percent_more_per_power_charge(monkeypatch):
    """1.0.0 line 1000: 20% more damage per Power Charge consumed (was 10%): a Power Charge every 2 s, 3 a totem."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    totem = models.Skill("Spell Totem", group=1)
    fireball = models.Skill("Fireball", group=1, spell=True, cast_time=0.75)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PowerChargesMax": 3, "EnduranceChargesMax": 3}
    mods, notes = models.totem_model([totem, fireball], stats, ["Gain a Power Charge every 2 seconds"],
                                     {"Spell Totem": 20}, fireball)
    assert {m["line"]: m["scale"] for m in mods}["1% more Damage"] == pytest.approx(60.0)
    assert "20% each" in notes[0]["basis"]


def test_explosive_demise_detonations_are_detonators_in_1_0(monkeypatch):
    """1.0.0 line 983: each Explosive Demise detonation is a Detonation, at the Command's press rate (on its cooldown
    without a chosen rate; none when chosen unpressed); 0.5: none."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    arsonist = models.Skill("Skeletal Arsonist", 1, summon={"persistent": True, "limit": 2})
    rate, how = models.demise_detonations(arsonist)
    assert rate == pytest.approx(1 / models.EXPLOSIVE_DEMISE_COOLDOWN) and "on its cooldown" in how
    chosen = models.Skill("Skeletal Arsonist", 1, summon={"persistent": True, "limit": 2, "pressRate": 0.1})
    assert models.demise_detonations(chosen)[0] == pytest.approx(0.1)
    off = models.Skill("Skeletal Arsonist", 1, summon={"persistent": True, "limit": 2, "pressRate": 0})
    assert models.demise_detonations(off)[0] == 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.demise_detonations(arsonist) == (0.0, "")


def test_skittering_stones_1_0_come_from_shattered_formations(monkeypatch):
    """1.0.0 lines 1345-1346: a stone per shattered formation, 20 s, 1 a formation (I and II), on a lone boss too."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    notes = models.skittering_stone_note({4: ["Earthshatter", "Skittering Stone I"]}, 0.0, "", {4: 0.25})
    assert notes[0]["value"] == "0" and "5.00 Skittering Stones" in notes[0]["label"]
    notes = models.skittering_stone_note({4: ["Earthshatter", "Skittering Stone II"]}, 0.0, "", {4: 2.0})
    assert "12.00 Skittering Stones" in notes[0]["label"]  # (the limit)
    notes = models.skittering_stone_note({5: ["Shield Wall", "Skittering Stone I"]}, 0.0)
    assert "0.00 Skittering Stones" in notes[0]["label"] and "a GAP" in notes[0]["basis"]


def test_ancestrally_boosted_strikes_1_0_make_two_ancestors_at_half_damage(monkeypatch):
    """1.0.0 line 864: a boosted Strike makes 2 Ancestors at 50% less, both taken to reach the boss (the manager's R101-55
    ruling and his decision of 25 Dec 2026; rows 1 / 0): at a 40% boosted share, x(1 + 0.4 x 2 x 0.5) = x1.4, its Ailments held at your own
    hit's; a Glory-conditioned skill gets none (line 866)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    strike = models.Skill("Mace Strike", group=1, attack=True, melee=True)
    mods, notes = models.ancestral_boost_model([], {"Speed": 1.12}, [strike], strike, {"Strike", "Attack", "Melee"},
                                               (0.0, ""), (0.4, "glory"))
    more = next(m for m in mods if m.get("name") == "Damage")
    assert more["type"] == "MORE" and more["value"] == pytest.approx(40.0, abs=1e-3)
    held = next(m for m in mods if m.get("name") == "AilmentMagnitude")
    assert (1 + more["value"] / 100) * (1 + held["value"] / 100) == pytest.approx(1.0, abs=1e-5)
    assert "x1.400" in notes[0]["value"] and "1 reaching it x1.200" in notes[0]["basis"] and "0 reaching it x1.000" in notes[0]["basis"]
    assert notes[0]["confidence"] == "LOW"
    mods, notes = models.ancestral_boost_model([], {"Speed": 1.12}, [strike], strike,
                                               {"Strike", "Attack", "Melee", "HasUsageCondition"}, (0.0, ""),
                                               (0.4, "glory"))
    assert not any(m.get("name") == "Damage" for m in mods) and "no Ancestor" in notes[0]["basis"]


def test_primal_bounty_1_0_empowered_uses_gain_extra_cold(monkeypatch):
    """1.0.0 line 739: Empowered uses gain 8% (level 20 taken) of Damage as Extra Cold, at the Empowered share."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    lines = ["Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3"]
    arrow = models.Skill("Lightning Arrow", 1, attack=True)
    mods, notes = models.primal_bounty_model(arrow, {"Projectile"}, lines, 1.0, 1)
    cold = [m for m in mods if m.get("line") == "Gain 1% of Damage as Extra Cold Damage"]
    assert cold and cold[0]["scale"] == pytest.approx(8.0 * 0.25) and cold[0]["skill"] == "Lightning Arrow"
    assert "Extra Cold" in notes[0]["basis"]


def test_umbilicus_1_0_undead_minions_cannot_be_killed_pooled_share():
    """1.0.0 line 354: "Undead Minions Cannot be Killed": the count-weighted Undead share of the Reviving minions; the
    damage penalty a named GAP."""
    belt = "Minions have 25% increased maximum Life\nUndead Minions Cannot be Killed"
    skel = models.Skill("Skeletal Warrior", 1, summon={"persistent": True, "limit": 3})
    wolf = models.Skill("Azmerian Wolf", 2, summon={"persistent": True, "limit": 1})
    share, how = models.undead_unkillable_share([belt], [skel, wolf])
    assert share == pytest.approx(0.75) and "undead_floor_model" in how and "Skeletal Warrior" in how
    assert models.undead_unkillable_share(["Minions have 25% increased maximum Life"], [skel]) == (0.0, "")
    assert models.undead_unkillable_share([belt], [])[0] == 0


def test_adhesive_grenades_ii_1_0_more_per_whole_stationary_second(monkeypatch):
    """1.0.0 line 1167: 10% more a second stationary, at most 40%: a 2.6 s fuse gives 20% (whole seconds; 26% the
    row); a 5 s fuse the 40% cap; not a grenade / not supported: nothing; 0.5: nothing."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    nade = models.Skill("Explosive Grenade", 1, attack=True)
    mods, notes = models.adhesive_stationary_model(nade, {"Grenade", "Projectile"}, ["Adhesive Grenades II"], 2.6)
    assert mods[0]["line"] == "1% more Damage" and mods[0]["scale"] == pytest.approx(20.0)
    assert "x1.260" in notes[0]["basis"]
    assert "upper reading within one step" in notes[0]["basis"] and "one step less" in notes[0]["basis"]
    assert "x1.100" in notes[0]["basis"]  # (AUDIT65 A65-46 (b): the row one step less)
    cluster = models.Skill(models.CLUSTER_GRENADE, 1, attack=True)
    _, c_notes = models.adhesive_stationary_model(cluster, {"Grenade"}, ["Adhesive Grenades II"], 2.0)
    assert "minis take the same more" in c_notes[0]["basis"] and "minis" not in notes[0]["basis"]  # (A65-46 (a))
    assert models.adhesive_stationary_model(nade, {"Grenade"}, ["Adhesive Grenades II"], 5.0)[0][0]["scale"] == 40
    assert models.adhesive_stationary_model(nade, {"Grenade"}, ["Adhesive Grenades I"], 2.6) == ([], [])
    assert models.adhesive_stationary_model(nade, {"Projectile"}, ["Adhesive Grenades II"], 2.6) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.adhesive_stationary_model(nade, {"Grenade"}, ["Adhesive Grenades II"], 2.6) == ([], [])


def test_umbilicus_1_0_counts_a_soul_crystal_companion_as_undead():
    """AUDIT65 A65-44: a Soul Crystal companion (found by its group, line 873) is Undead, so "Undead Minions Cannot be
    Killed" takes its deaths off too; without the group it counts as killable."""
    belt = "Undead Minions Cannot be Killed"
    skel = models.Skill("Skeletal Warrior", 1, summon={"persistent": True, "limit": 2})
    beast = models.Skill("Tamed Beast", 3, summon={"persistent": True, "limit": 2})
    assert models.undead_unkillable_share([belt], [skel, beast])[0] == pytest.approx(0.5)
    share, how = models.undead_unkillable_share([belt], [skel, beast], [3])
    assert share == pytest.approx(1.0) and "Tamed Beast" in how


def test_umbilicus_1_0_undead_less_damage_per_missing_life_follows_the_drain_and_the_flask():
    """RESEARCH101 R101-35: x(1 - 0.05 x floor(missing% / 5)), floor 1 Life (x0.05); the Life is the boss's drain against
    the shared Life flask: no drain x1; drain and no drink x0.05; a big drink often enough hovers near full; a small one
    lifts it off the floor for a while."""
    assert models.undead_floor_more(1.0) == 1.0 and models.undead_floor_more(0.0) == pytest.approx(0.05)
    assert models.undead_floor_more(0.9) == pytest.approx(0.9) and models.undead_floor_more(0.89) == pytest.approx(0.9)
    assert models.undead_floor_factor(0.0, 500, 0, 0)[0] == 1.0
    assert models.undead_floor_factor(0.1, 500, 0, 0)[0] == pytest.approx(0.05)
    near, how = models.undead_floor_factor(0.01, 500, 1000, 0.2)  # (drains 5% a 5 s cycle, a drink refills it)
    assert 0.95 <= near <= 1.0 and "near full" in how
    low, how = models.undead_floor_factor(0.1, 1000, 500, 0.05)  # (a 50% lift, gone in 5 s of a 20 s cycle)
    mean = models._floor_mean(0.5, 0.0)
    assert low == pytest.approx((5 * mean + 15 * 0.05) / 20) and "floor" in how
    belt = "Undead Minions Cannot be Killed"
    skel = models.Skill("Skeletal Warrior", 1, summon={"persistent": True, "limit": 2})
    wolf = models.Skill("Azmerian Wolf", 2, summon={"persistent": True, "limit": 1})
    mods, notes = models.undead_floor_model([belt], [skel, wolf], (), {"Skeletal Warrior": 0.1, "Azmerian Wolf": 0.1},
                                            {"Skeletal Warrior": 500, "Azmerian Wolf": 500}, 0.0, 0.0)
    assert len(mods) == 1 and mods[0]["skill"] == "Skeletal Warrior" and mods[0]["group"] == 1
    assert mods[0]["scale"] == pytest.approx(-95.0) and "Drink your Life flask" in notes[0]["play"]
    assert models.undead_floor_model(["Minions have 10% increased maximum Life"], [skel], (), {}, {}, 0, 0) == ([], [])
    assert models.undead_floor_model([belt], [skel], (), {}, {"Skeletal Warrior": 500}, 0, 0)[0] == []  # (no drain)
