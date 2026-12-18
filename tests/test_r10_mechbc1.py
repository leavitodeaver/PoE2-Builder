"""R10 MECHBC1 (MECH-B3): the 1.0 rules for MECH-B's unique / support / ascendancy / item rows (PATCH1's queue MECHB3).

Each test pins the 1.0 behaviour (rules10.on(), the default) and, where kept, the 0.5 path (POE2_RULES=0.5)."""
import pytest

from builder.search import models
from builder.search.models import Skill


@pytest.fixture
def pob05(monkeypatch):
    """(MAINFIX1, AUDIT96 403p) The tests taking this pin MECHBC1's 1.0 corrections over PoB's 0.5 numbers
    (models.pob_data_05()). Since 14 Dec PoB's approved 1.0 data overlay is on by default, and the corrections step aside
    over it by design: the overlay carries the 1.0 numbers itself (checked by AUDIT96: Comet / Lightning Conduit /
    Skyfall 2.4 s, Eye of Winter 2, Snap 0.75, Grim Pillars 1 in game-27404403 Skills/*.lua). So these tests set the 0.5
    data explicitly. test_the_corrections_step_aside_over_the_1_0_overlay pins the overlay side."""
    monkeypatch.setattr(models, "POB_DATA_05", True)



@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(FIXUP8, FIXUP2.txt 07:05 from PARSE15: these tests went STALE under the 1.0.0c overlay) Every 1.0 correction
    here applies only while PoB's data is 0.5's (models.pob_data_05); over the approved 1.0 overlay the data carries the
    1.0 numbers itself (checked in game-27434897: Comet / Lightning Conduit / Skyfall / His Foul Emergence castTime 2.4
    with no total_cast_time stat, Eye of Winter 2, Snap 0.75 and no snap_damage_+%_final_if_created_from_unique in its
    sets, Grim Pillars 1, Burst Nova cooldown 4, Coiling Bolts critChance 9 (0.5: 7), Catalysing Discharge cooldown 0.5,
    Elemental Discharge level 20 Fire 301-451 / Lightning 38-714 / Cold 751-1127), so the code stands down there: right.
    The tests pin the 0.5-data path they test; their own "1.0 data: off" lines still check the stand-down."""
    monkeypatch.setattr(models, "POB_DATA_05", True)

def _mirror_case():
    mirror = Skill(name="Mirror of Refraction", cooldown_recovery=1.0,
                   level_stats={models.REPEAT_STAT: 2000, models.MIRROR_COPIES_STAT: 9})
    spark = Skill(name="Spark", spell=True)
    return [mirror, spark], spark, {"ProjectileCount": 9, "Speed": 2.0}


def test_mirror_of_refraction_makes_no_copies_in_1_0(monkeypatch):
    """1.0.0 line 379: 'The Mirror of Refraction skill can no longer create additional Projectiles from shattering
    Mirrors': no copies' DPS more (so no copies' returns either, which read it); 0.5 keeps the copies."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    skills, spark, stats = _mirror_case()
    mods, notes = models.mirror_of_refraction_model(skills, spark, stats, {"enemyDistance": 50}, loop="test")
    assert mods == [] and notes[0]["value"] == "x1" and "1.0.0" in notes[0]["basis"]
    frost = Skill("Frostbolt", group=1, spell=True)
    gems = [{"name": "Frostbolt"}, {"name": "Breachlord's Amalgam"}]
    _, rnotes = models.return_model([], {"PierceCount": 1}, frost, {"Spell", "Projectile", "Cold"}, gems, set(), mirror=True)
    assert "R64-3" not in rnotes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, _ = models.mirror_of_refraction_model(skills, spark, stats, {"enemyDistance": 50})
    assert old and old[0]["value"] > 0


CADIRO = "Each Arrow fired is a Crescendo, Splinter, Reversing, Diamond, Covetous, or Blunt Arrow"


def test_cadiro_diamond_arrows_crit_chance_is_lucky_in_1_0(monkeypatch):
    """1.0.0 line 388: 'Critical Hit Chance with Diamond Arrows is Lucky' (previously every Diamond hit crit): a Diamond
    arrow crits at 1 - (1 - c)^2; 0.5 keeps always-crit."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    bow = Skill("Lightning Arrow", group=1, attack=True)
    stats = {"MainHand.PhysicalHitAverage": 60.0, "MainHand.LightningHitAverage": 40.0,
             "MainHand.PhysicalCritAverage": 120.0, "MainHand.LightningCritAverage": 80.0, "CritChance": 20.0}
    mods, notes = models.cadiro_model([CADIRO], stats, bow, {"Attack", "Projectile"}, {"Bow"})
    average = 100 * 0.8 + 200 * 0.2
    lucky = 1 - 0.8 ** 2
    factor = 5 / 6 + (1 / 6) * (100 * (1 - lucky) + 200 * lucky) / average
    assert [m["scale"] for m in mods] == [pytest.approx(100 * (factor - 1), abs=0.01)]
    assert "Lucky" in notes[0]["label"] and "1.0.0 line 388" in notes[0]["basis"]
    # no crit chance: a Lucky 0% is still 0%: nothing
    none_mods, none_notes = models.cadiro_model([CADIRO], {**stats, "CritChance": 0.0}, bow, {"Attack", "Projectile"}, {"Bow"})
    assert none_mods == [] and none_notes[0]["value"] == 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = models.cadiro_model([CADIRO], stats, bow, {"Attack", "Projectile"}, {"Bow"})[0][0]["scale"]
    assert old == pytest.approx(100 * (5 / 6 + (1 / 6) * 200 / average - 1), abs=0.01) and old > mods[0]["scale"]
    # the build's crit chance already Lucky (PoB's CritChance holds it): the Diamond's Lucky adds nothing more
    monkeypatch.delenv("POE2_RULES", raising=False)
    both = models.cadiro_model([CADIRO, "Your Critical Hit Chance is Lucky"], stats, bow, {"Attack", "Projectile"}, {"Bow"})
    plain = 5 / 6 + (1 / 6) * (100 * 0.8 + 200 * 0.2) / average  # = 1: a Diamond arrow is then any arrow
    assert both[0] == [] or both[0][0]["scale"] == pytest.approx(100 * (plain - 1), abs=0.01)


def test_hollow_form_gains_no_power_charges_while_channelled_in_1_0(monkeypatch):
    """1.0.0 line 797: 'You cannot gain Power Charges while using this Skill', read through conditions' one rule for
    that line (AUDIT65 A65-15: `_main_no_power`, only the time away from the skill feeds the gains): the images get the
    charges made away from the channel; each image still spends 80% of the cost (MECHC50); 0.5 keeps the old images."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    strike = Skill("Quarterstaff Strike", 2, attack=True, melee=True)
    hollow = Skill("Hollow Form", 2)
    texts = ["Gain a Power Charge every second"]
    stats = {"Speed": 2.0, "PowerChargesMax": 3, "_rolling": 0.1}
    import builder.search.conditions as cond

    def rate(t, kind, st):  # 1 a second, x the time away when the main skill can't gain them (conditions' rule)
        if kind != "Power":
            return None
        return (st["_rolling"], "away") if st.get("_main_no_power") else (1.0, "test")

    monkeypatch.setattr(cond, "_charge_rate", rate)
    mods, notes = models.hollow_model([strike, hollow], stats, texts, strike)
    more = [m for m in mods if m.get("line") == "1% more Damage"]
    assert more and more[0]["scale"] == pytest.approx(100.0 * 2 * 0.1 / 2.0)
    assert notes[0]["value"] == pytest.approx(1.1) and "cannot gain Power Charges" in notes[0]["basis"]
    assert cond.NO_POWER_STAT in notes[0]["basis"] and "A65-15" in notes[0]["basis"]
    cost = [m for m in mods if m.get("name") == "Cost"]
    assert cost and cost[0]["value"] == pytest.approx(100.0 * (0.8 * 1.1 - 1))
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, onotes = models.hollow_model([strike, hollow], stats, texts, strike)
    assert old[0]["scale"] == pytest.approx(100.0) and onotes[0]["value"] == 2.0


def test_unbound_avatar_1_0_buff_and_fury(monkeypatch):
    """1.0.0 line 807: 50% more Elemental Damage while Unbound (was 40%), all damage contributes to Shock / Ignite /
    Chill / Freeze (PoB's Can<Ailment> flags under Condition:Unbound), no more chance or buildup; the Fury (gained only
    while not Unbound) takes the box-on chances back out by the hit's own-type share / 1.5."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.unbound_model(["Grants Skill: Unbound Avatar"])
    assert mods[0]["line"] == "1% more Elemental Damage" and mods[0]["scale"] == 50.0
    assert sorted(m["name"] for m in mods[1:]) == ["CanChill", "CanFreeze", "CanIgnite", "CanShock"]
    assert all(m["type"] == "FLAG" for m in mods[1:]) and "1.0.0 line 807" in notes[0]["basis"]
    assert not any("chance to inflict" in (m.get("line") or "") or "Buildup" in (m.get("line") or "") for m in mods)
    # box off: the chances as PoB gives them
    stats = {"Speed": 4.0, "HitChance": 100.0, "ShockChancePerHit": 50.0, "ChillChanceOnHit": 0.0,
             "LightningHitAverage": 100.0, "PhysicalHitAverage": 50.0}
    assert models.unbound_uptime(stats, 9.9, False)[0] == pytest.approx(9.9 / 59.9)  # 2 Fury/s: 50 s
    # box on: the hit 150 Lightning (100 x 1.5) + 50 Physical, all feeding Shock: off = 75% x (150 / 1.5) / 200 = 37.5%
    on = {**stats, "ShockChancePerHit": 75.0, "LightningHitAverage": 150.0}
    up = models.unbound_uptime(on, 9.9, True)[0]
    fury = 4.0 * 0.75 * (150 / 1.5) / 200
    assert up == pytest.approx(9.9 / (9.9 + 100 / fury))
    # no Lightning in the hit: no Shock once the buff is down
    assert models.unbound_uptime({**on, "LightningHitAverage": 0.0}, 9.9, True)[0] == 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert len(models.unbound_model(["Grants Skill: Unbound Avatar"])[0]) == 4


def test_doom_blast_comes_from_cursed_kills_in_1_0(monkeypatch):
    """1.0.0 line 1273: Impending Doom triggers Doom Blast when Cursed targets are killed, not when the Curse expires:
    0 against a lone boss; with the preset's adds, kills x the curse's share x the share dying within the blast's 2 m
    of the boss's edge (RULING A65-24: bosses.adds_near's placement data, not a flat number); the 0.5 expiry rate
    under POE2_RULES=0.5."""
    from builder.search import bosses

    monkeypatch.delenv("POE2_RULES", raising=False)
    despair = Skill("Despair", group=4, spell=True, cast_time=0.7)
    blast = Skill(models.DOOM_BLAST, group=4, spell=True, triggered=True, cast_time=1.0)
    by_hand = models.CurseUse("Despair", 0.8, "cast by hand every 7.4 s", True)
    rate = lambda mods: next(m for m in mods if m["key"] == "triggerRate")["value"]
    mods, notes, groups = models.doom_blast_model([despair, blast], [by_hand], None, {})
    assert rate(mods) == 0 and groups == set() and "no enemy dies before the boss" in notes[0]["basis"]
    king = {models.ADD_KILLS_STAT: 0.2, "_boss": "The King in the Mists"}
    mods, notes, groups = models.doom_blast_model([despair, blast], [by_hand], None, king)
    # the King's totems stand 2.5-10 m off (R74-1): none within 2 m + his 0.4 m radius; 25% at the +30% row (3.12 m)
    reach = models.DOOM_BLAST_REACH + bosses.hit_radius(king)[0]
    assert rate(mods) == pytest.approx(0.2 * 0.8 * bosses.adds_near("The King in the Mists", reach)[1], abs=1e-3)
    assert rate(mods) == 0 and notes[0]["confidence"] == "LOW"
    assert "every add killed at the boss 0.160/s" in notes[0]["basis"] and "0.040/s" in notes[0]["basis"]
    assert "R74-1" in notes[0]["basis"]
    # Atziri's acolytes: no placement data, 0, said
    atziri = {models.ADD_KILLS_STAT: 0.2, "_boss": "Atziri, the Red Queen"}
    notes = models.doom_blast_model([despair, blast], [by_hand], None, atziri)[1]
    assert notes[0]["value"] == 0 and "no data on where they die" in notes[0]["basis"]
    meta = models.CurseUse("Despair", 0.5, "triggered by Cast on Crit 0.1 times/s")
    assert rate(models.doom_blast_model([despair, blast], [meta], None, king)[0]) == 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert rate(models.doom_blast_model([despair, blast], [by_hand])[0]) == pytest.approx(0.8 / models.CURSE_DURATION, abs=1e-3)


def test_phasing_projectiles_pass_through_a_boss_wholly_within_6_m(monkeypatch):
    """1.0.0 line 1311: Phasing (Projectile Acceleration II's 1.0 name) 'cannot collide with enemies within 6 metres':
    the RULING A65-25 headline is the build standing back past 6 - r (x1, no mod), "at d: x0" a row; part of the boss
    beyond 6 m: x1 too; off under 0.5 and without the support."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    bolt = Skill("Spark", group=1, spell=True)
    types = {"Spell", "Projectile", "Lightning"}
    gems = [{"name": "Spark"}, {"name": "Projectile Acceleration II"}]
    mods, notes = r10_mechb3.phasing_model(bolt, types, gems, 5.0, "test", 0.8)
    assert mods == [] and notes[0]["value"] == "x1 (standing back)" and "5.2 m" in notes[0]["play"]
    assert "x0" in notes[0]["basis"] and "about 5.7 m" in notes[0]["basis"]
    far, fnotes = r10_mechb3.phasing_model(bolt, types, [{"name": "Phasing"}], 5.5, "test", 0.8)
    assert far == [] and fnotes[0]["value"] == "x1"
    assert r10_mechb3.phasing_model(bolt, types, gems[:1], 5.0, "t", 0.8) == ([], [])
    assert r10_mechb3.phasing_model(bolt, {"Spell"}, gems, 5.0, "t", 0.8) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert r10_mechb3.phasing_model(bolt, types, gems, 5.0, "t", 0.8) == ([], [])


def test_slam_aftershock_chance_surpasses_in_1_0(monkeypatch):
    """1.0.0 lines 838 / 617: every Slam Aftershock chance is Surpassing (one per 100%, the rest a chance), the lines'
    'Surpassing' wording read; one Ignite slot: floor(A) sure extra hits and the rest a chance."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    sunder = Skill("Sunder", group=1, attack=True)
    slam = {"Attack", "Slam", "Melee", "Area"}
    both = ["Slam Skills you use yourself cause an additional Aftershock",
            "35% Surpassing chance for Slam Skills you use yourself to cause an additional Aftershock"]
    mods, notes = models.aftershock_model(both, {}, sunder, slam, [], {"Two Hand Mace"}, translate=lambda t: None)
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 135.0, "Sunder"), 2.35)]
    assert notes[0]["value"] == "135%" and "Surpassing" in notes[0]["basis"]
    mods, notes = models.aftershock_model(both, {"IgniteChanceOnHit": 50, "IgniteStacksMax": 1}, sunder, slam, [],
                                          {"Two Hand Mace"}, translate=lambda t: None)
    real = (1 - 0.5 * 0.5 * (1 - 0.35 * 0.5)) / 0.5
    assert mods[1] == models.raw_mod("EnemyIgniteDuration", "MORE", 100 * (real / 2.35 - 1), "Sunder")
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, _ = models.aftershock_model(both, {}, sunder, slam, [], {"Two Hand Mace"}, translate=lambda t: None)
    assert old == [models.with_per_use(models.raw_mod("DPS", "MORE", 100.0, "Sunder"), 2.0)]


def test_mace_implicit_aftershock_only_on_empowered_slams(monkeypatch):
    """1.0.0 line 1497: '20-25% chance for Empowered Slams to cause an Aftershock' (the 1.0 maces' implicit): + share x c
    on the Empowered share only; no Empowered source: nothing; 0.5 rules: nothing."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    sunder = Skill("Sunder", group=1, attack=True)
    slam = {"Attack", "Slam", "Melee", "Area"}
    line = ["25% chance for Empowered Slams to cause an Aftershock"]
    mods, notes = models.aftershock_model(line, {}, sunder, slam, [], {"Two Hand Mace"}, translate=lambda t: None,
                                          empowered=(0.4, "Seismic Cry test"))
    # the Empowered share itself adds one Aftershock each (Seismic Cry, GEM44): 0.4; the implicit 0.4 x 0.25 = 0.1
    assert mods[0]["value"] == pytest.approx(50.0) and "1.0.0 line 1497" in notes[0]["basis"]
    assert models.aftershock_model(line, {}, sunder, slam, [], {"Two Hand Mace"}, translate=lambda t: None) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, _ = models.aftershock_model(line, {}, sunder, slam, [], {"Two Hand Mace"}, translate=lambda t: None,
                                     empowered=(0.4, "Seismic Cry test"))
    assert old[0]["value"] == pytest.approx(40.0)


def test_shock_supports_also_trigger_on_electrocute_in_1_0(monkeypatch):
    """1.0.0 line 1160: Static Shocks / Coursing Current also function when Electrocuting: the main skill's Electrocutes
    a second join their sources (chance 1); a side skill: none (GAP); 0.5 rules: none."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "buildup_rate", lambda st, ailment: 0.2 if ailment == "Electrocute" else 0.0)
    spear = Skill("Lightning Spear", group=1, attack=True)
    src = r10_mechb3.electrocute_source("Lightning Spear", spear, {})
    assert src[1:] == (0.2, 1.0)
    assert r10_mechb3.electrocute_source("Spark", spear, {}) is None
    with_e, _ = models.static_shocks_model([{"sources": [("Lightning Spear", 2.0, 0.0), src], "duration": 4.0,
                                             "pulse": 100.0}])
    assert with_e > 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert r10_mechb3.electrocute_source("Lightning Spear", spear, {}) is None


def test_catalysing_discharge_1_0_damage_more(pob05, monkeypatch):
    """1.0.0 line 1203: 25% more damage (the level-1 figure, a lower bound) and a 0.5 s base cooldown (read by
    Assumptions.catalysing_discharges: CATALYSING_COOLDOWN_10); 0.5 rules: neither."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    name = models.CATALYSING_DISCHARGE
    mods, notes = models.catalysing_discharge_model(2.0, "x", {"Cold": (0.5, "Frost Wall")}, models.CATALYSING_COOLDOWN_10)
    assert {"kind": "Raw", "name": "Damage", "type": "MORE", "value": 25.0, "skill": name} in mods
    assert "1.0.0 line 1203" in notes[0]["basis"] and models.CATALYSING_COOLDOWN_10 == 0.5
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    assert rate == pytest.approx(models.cooldown_trigger_rate(2.0, 0.5, 0.5), abs=1e-3)
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, _ = models.catalysing_discharge_model(2.0, "x", {"Cold": (0.5, "Frost Wall")}, 1.0)
    assert not any(m.get("name") == "Damage" for m in old)


def test_burst_nova_halves_nova_projectiles_ii_cooldown_in_1_0(pob05, monkeypatch):
    """1.0.0 line 1291: Nova Projectiles II renamed Burst Nova with a 4 s cooldown (was 8): PoB 0.5 data's name gets a
    100% MORE CooldownRecovery on the main skill; the 1.0 data name (its 4 s already in) and 0.5 rules get nothing."""
    from builder.search import r10_mechb3

    spark = Skill(name="Spark", spell=True)
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = r10_mechb3.burst_nova_model(spark, [{"name": "Spark"}, {"name": "Nova Projectiles II"}])
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("CooldownRecovery", "MORE", 100.0)]
    assert notes[0]["entry"] == r10_mechb3.BURST_NOVA_ENTRY and "4 s" in notes[0]["label"]
    assert r10_mechb3.burst_nova_model(spark, [{"name": "Burst Nova"}]) == ([], [])
    assert r10_mechb3.burst_nova_model(spark, [{"name": "Nova Projectiles II", "enabled": False}]) == ([], [])
    assert r10_mechb3.burst_nova_model(None, [{"name": "Nova Projectiles II"}]) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert r10_mechb3.burst_nova_model(spark, [{"name": "Nova Projectiles II"}]) == ([], [])


def test_xibaquas_rending_explodes_for_10_percent_of_the_corpses_life_in_1_0(monkeypatch):
    """1.0.0 line 1378: Fiery Reclamation's explosion deals 10% of the corpse's maximum Life as Fire (was 6%)."""
    reclaim = Skill("Fiery Reclamation", group=1, triggered=True, corpses=True)
    monkeypatch.delenv("POE2_RULES", raising=False)
    data = {m["key"]: m["value"] for m in models.corpse_explosion_mods([reclaim])}
    assert data == {"explodeCorpse": True, "corpseExplosionLifeMultiplier": 0.10, "corpseExplosionDamageType": "Fire"}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert {m["key"]: m["value"] for m in models.corpse_explosion_mods([reclaim])}["corpseExplosionLifeMultiplier"] == 0.06


def test_behead_i_steals_a_modifier_for_30_s_in_1_0(monkeypatch):
    """1.0.0 line 1182: Behead I's stolen Rare Modifier lasts 30 s (was 20); Behead II keeps 20 s."""
    strike = Skill("Quarterstaff Strike", 1, attack=True, melee=True)
    monkeypatch.delenv("POE2_RULES", raising=False)
    basis = models.behead_note(strike, ["Behead I"])[0]["basis"]
    assert "one Modifier for 30 s" in basis and "last 30 s" in basis
    assert "two Modifiers for 20 s" in models.behead_note(strike, ["Behead II"])[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "one Modifier for 20 s" in models.behead_note(strike, ["Behead I"])[0]["basis"]


def test_elemental_discharge_keeps_its_0_5_hit_as_a_labelled_low_stand_in_in_1_0(pob05, monkeypatch):
    """1.0.0 line 1234: Elemental Discharge's damage scales with the supported gem's level, not Intelligence; no 1.0
    numbers yet, so PoB 0.5's hit stays as a LOW stand-in (same DPS, labelled), never 0."""
    hits = {"Fire": 0.0, "Cold": 0.0, "Lightning": 1500.0}
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, old_notes = models.elemental_discharge_model(hits, 4.0, {"Shock": 0.5}, spell="Spark")
    monkeypatch.delenv("POE2_RULES", raising=False)
    dps, notes = models.elemental_discharge_model(hits, 4.0, {"Shock": 0.5}, spell="Spark")
    assert dps == pytest.approx(old) and dps > 0  # (the model itself; the hit's 1.0 rescale is discharge_hits_10's)
    assert notes[0]["confidence"] == "MEDIUM" and old_notes[0]["confidence"] == "MEDIUM"
    assert "1.0.0 line 1234" in notes[0]["basis"] and "1.0.0" not in old_notes[0]["basis"]


def test_elemental_discharge_1_0_hit_follows_the_gem_level_not_intelligence(pob05, monkeypatch):
    """AUDIT65 A65-56 / RECHECK3B: 1.0 drops the hit's Intelligence scaling; PoB 0.5's hit (linear in Int) is rescaled per
    element to the 1.0 export's base at the supported gem's level (TriggeredElementalDischargePlayer: level 20 Fire
    301-451, Cold 751-1127, Lightning 38-714): more Int buys nothing; 0.5 and an unread Int leave it as PoB has it."""
    hits = {"Fire": 0.0, "Cold": 0.0, "Lightning": 1500.0}
    monkeypatch.delenv("POE2_RULES", raising=False)
    low, how = models.discharge_hits_10(hits, 100.0, 20)
    high, _ = models.discharge_hits_10({"Lightning": 4500.0}, 300.0, 20)  # three times the Int, three times PoB's hit
    # 0.5's Lightning base at 100 Int: 60.5; 1.0's at level 20: 375.63 x 1.0
    assert low["Lightning"] == pytest.approx(1500.0 * 375.63 / 60.5, rel=1e-3) == pytest.approx(high["Lightning"])
    assert "Intelligence buys nothing" in how and "level 20" in how
    base = models.discharge_base_10(20)
    assert (base["Fire"], base["Cold"]) == (pytest.approx((301 + 451) / 2, abs=1), pytest.approx((751 + 1127) / 2, abs=1))
    assert models.discharge_base_10(1)["Cold"] == pytest.approx(7.77 * 2.5)  # (an OVERCOUNT at low levels before)
    assert models.discharge_hits_10(hits, 100.0)[0] == low  # (level unread: 20)
    assert models.discharge_hits_10(hits, 100.0, 1)[0]["Lightning"] < low["Lightning"] / 40
    assert models.discharge_hits_10(hits, 0.0) == (hits, "")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.discharge_hits_10(hits, 100.0) == (hits, "")


def test_his_foul_emergence_casts_in_2_4_s_with_no_added_time_in_1_0(pob05, monkeypatch):
    """1.0.0 line 524: His Foul Emergence: 2.4 s base cast, no +1 s to Total Cast Time (PoB 0.5 data: 1 s + 1 s). Our
    models read the 1.0 times (Energy 240, was 300) and PoB gets castTimeOverride 2.4 and TotalCastTime -1; data
    already at 2.4 s and the 0.5 rules: unchanged."""
    from builder.search import r10_mechb3

    raw = {"name": "His Foul Emergence", "spell": True, "castTime": 1.0, "totalTimeAdded": 1.0}
    monkeypatch.delenv("POE2_RULES", raising=False)
    hfe = Skill.of(raw)
    assert (hfe.cast_time, hfe.total_time_added, hfe.cast_time_10_from) == (2.4, 0.0, (1.0, 1.0))
    assert models.energy_cost(hfe) == pytest.approx(240.0)
    mods, notes = r10_mechb3.cast_time_10_mods([hfe, Skill(name="Spark", spell=True)])
    assert {"kind": "SkillData", "skill": "His Foul Emergence", "key": "castTimeOverride", "value": 2.4} in mods
    assert [(m["name"], m["type"], m["value"]) for m in mods if m.get("kind") == "Raw"] == [("TotalCastTime", "BASE", -1.0)]
    assert notes[0]["entry"] == r10_mechb3.CAST_TIME_10_ENTRY
    # (PoB already applying the -1: the bridge reads +0 s; the same 1.0 times)
    assert Skill.of({**raw, "totalTimeAdded": 0.0}).total_time_added == 0.0
    assert Skill.of({**raw, "castTime": 2.4, "totalTimeAdded": 0.0}).cast_time_10_from is None  # (1.0 data)
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = Skill.of(raw)
    assert (old.cast_time, old.total_time_added, old.cast_time_10_from) == (1.0, 1.0, None)
    assert models.energy_cost(old) == pytest.approx(300.0) and r10_mechb3.cast_time_10_mods([old]) == ([], [])


def test_voltaic_fulmination_has_no_cooldown_and_takes_15_percent_in_1_0(monkeypatch):
    """1.0.0 line 1241: Voltaic Fulmination: no cooldown, 15% of the corpse's Life at every level (PoB 0.5 data: 5-14%
    by level, a 0.3-0.105 s cooldown)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    dps, notes = models.voltaic_fulmination_model(1000.0, 10.0, 1.0, 0.5, life_percent=5.0)
    assert dps == pytest.approx(10.0 * 1000 * 15 / 5)  # (no 2 a second cap; the blast x3)
    assert "1.0.0 line 1241" in notes[0]["basis"]
    assert models.voltaic_fulmination_model(1000.0, 10.0, 1.0, 0.5)[0] == pytest.approx(10000.0)  # (% unread: hit kept)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.voltaic_fulmination_model(1000.0, 10.0, 1.0, 0.5, life_percent=5.0)[0] == pytest.approx(2000.0)


def test_ruzhans_gambit_grants_the_trap_command():
    """1.0.0 line 781: Ruzhan's Trap renamed Ruzhan's Gambit: a 1.0 grant line gives the same Command (0.5's name kept)."""
    djinn = {models.DJINNS["Ruzhan"]}
    new = {c.name for c in models.djinn_commands_available(djinn, ["Grants Skill: Ruzhan's Gambit"])}
    old = {c.name for c in models.djinn_commands_available(djinn, ["Grants Skill: Ruzhan's Trap"])}
    assert "Ruzhan's Trap" in new and new == old
    assert "Ruzhan's Trap" not in {c.name for c in models.djinn_commands_available(djinn, [])}


def test_ancestral_spirits_1_0_extras_are_a_labelled_zero(monkeypatch):
    """1.0.0 lines 605-607: the Jadecaster's Pin -> 20% increased Physical taken and the Jade Hulk's warcry Aftershock
    chance need rates nothing reads: two labelled 0 notes beside the spirits' DPS, no score change; none under 0.5."""
    types = [{"name": "Ancestral Spirit Turtle", "CombinedDPS": 81.9}, {"name": "Ancestral Jadecaster", "CombinedDPS": 65.5}]
    totem = Skill("Shockwave Totem", group=1, attack=True, totem_limit=2)
    monkeypatch.delenv("POE2_RULES", raising=False)
    dps, notes = models.ancestral_spirits_model(types, totem)
    assert dps == pytest.approx(2 * (81.9 + 65.5) / 2)
    extra = [n for n in notes if "(1.0)" in n["label"]]
    assert len(extra) == 2 and all(n["value"] == 0 and "no flat guess" in n["basis"] for n in extra)
    assert models.ancestral_spirits_model(types, Skill("Spark", group=1, spell=True))[1][1:] == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert len(models.ancestral_spirits_model(types, totem)[1]) == 1


def test_byrnabas_storm_limit_line_is_read_in_either_wording():
    """1.0.0 line 231: Byrnabas "grants +1 to Limit of Storm Skills" (1.0 text not out): read like the soul core's
    "Storm Skills have +1 to Limit", for Storm skills only."""
    from builder.search import assumptions

    for line in ("+1 to Limit of Storm Skills", "Storm Skills have +1 to Limit", "+1 to Limit for Storm Skills"):
        assert assumptions.limit_line_adds([line], {"Storm", "Lightning"}) == 1, line
        assert assumptions.limit_line_adds([line], {"Orb"}) == 0, line


def test_inevitable_attack_critical_hits_is_pobs_flag_on_attacks():
    """1.0.0 line 257: Hinekora's Sight's "Inevitable Attack Critical Hits" -> InevitableCriticalHits FLAG, Attack only."""
    from builder.search import r10_mechb3

    mods, notes = r10_mechb3.inevitable_attack_crits(["+500 to Accuracy Rating", "Inevitable Attack Critical Hits"])
    assert [(m["name"], m["type"], m.get("keywordFlags")) for m in mods] == [("InevitableCriticalHits", "FLAG", ["Attack"])]
    assert notes[0]["entry"] == r10_mechb3.INEVITABLE_ATTACK_ENTRY
    assert r10_mechb3.inevitable_attack_crits(["Inevitable Critical Hits"]) == ([], [])  # (PoB parses that one)


def test_kelaris_malediction_consumes_faster_with_cooldown_recovery_in_1_0(monkeypatch):
    """1.0.0 line 780: Kelari's Malediction's corpse interval scales with Cooldown Recovery (0.9 s / 1.5 = 0.6 s)."""
    stats = {"base_secondary_skill_effect_duration": 900, "skill_specific_stat_description_mode": 2}
    kelari = Skill("Kelari's Malediction", 1, corpses=True, level_stats=stats, cooldown_recovery=1.5)
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.kelari_interval(kelari) == (pytest.approx(0.6), ", x1.5 cooldown recovery (1.0)")
    assert models.kelari_beetle_explosions(kelari, {models.ADD_KILLS_STAT: 5.0})[0] == pytest.approx(2 / 0.6)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.kelari_beetle_explosions(kelari, {models.ADD_KILLS_STAT: 5.0})[0] == pytest.approx(2 / 0.9)


def test_rain_skills_extra_projectile_reaches_a_rain_main_skill_only():
    """1.0.0 line 1460: the 1.0 crossbow implicit "Rain Skills fire an additional Projectile" -> ProjectileCount +1 on
    a Rain main skill; a non-Rain main skill gets a 0 note."""
    from builder.search import r10_mechb3

    rain = Skill("Rain of Arrows", 1, attack=True)
    line = ["Rain Skills fire an additional Projectile"]
    mods, notes = r10_mechb3.rain_projectiles(line, rain, {"Attack", "Projectile", "Rain"})
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("ProjectileCount", "BASE", 1)]
    assert r10_mechb3.rain_projectiles(["Rain Skills fire 2 additional Projectiles"], rain, {"Rain"})[0][0]["value"] == 2
    mods, notes = r10_mechb3.rain_projectiles(line, Skill("Spark", 1, spell=True), {"Spell", "Projectile"})
    assert mods == [] and notes[0]["value"] == 0
    assert r10_mechb3.rain_projectiles(["Skills fire an additional Projectile"], rain, {"Rain"}) == ([], [])


def test_blood_price_adds_physical_equal_to_a_share_of_the_attacks_life_cost():
    """1.0.0 line 220: "Attacks gain added Physical Damage equal to 30% of their Life Cost": PhysicalMin / Max +30% of
    PoB's LifeCost on the main Attack; a spell or no Life cost: nothing."""
    from builder.search import r10_mechb3

    assert r10_mechb3.life_cost_percent(["Attacks gain added Physical Damage equal to 30% of their Life Cost",
                                         "Attacks have Blood Magic"]) == 30
    slam = Skill("Leap Slam", 1, attack=True, melee=True)
    mods, notes = r10_mechb3.life_cost_physical(30, slam, 50.0)
    assert [(m["name"], m["value"], m.get("keywordFlags")) for m in mods] == [("PhysicalMin", 15, ["Attack"]),
                                                                             ("PhysicalMax", 15, ["Attack"])]
    assert r10_mechb3.life_cost_physical(30, slam, 0.0)[0] == []
    assert r10_mechb3.life_cost_physical(30, Skill("Spark", 1, spell=True), 50.0) == ([], [])


def test_unstable_bond_gives_nothing_in_1_0(monkeypatch):
    """1.0.0 line 555: Volatility is no longer obtainable: Unstable Bond's line gives +0 with a note; 0.5 unchanged."""
    bond = "Gain 3 Volatility when an Allied Persistent Reviving Minion is Killed"
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.unstable_bond_model([bond], (0.05, "Sacrifice"))
    assert mods == [] and "line 555" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.unstable_bond_model([bond], (0.05, "Sacrifice"))[0] != []


@pytest.mark.parametrize("name, old, added, new", [
    ("Comet", 1.0, 1.0, 2.4), ("Lightning Conduit", 1.0, 1.0, 2.4), ("Skyfall", 1.0, 1.0, 2.4),
    ("Eye of Winter", 1.4, 0.0, 2.0), ("Snap", 0.5, 0.0, 0.75), ("Grim Pillars", 0.7, 0.0, 1.0)])
def test_the_1_0_base_cast_time_table(pob05, monkeypatch, name, old, added, new):
    """1.0.0 lines 933 / 940 / 1047 (2.4 s, no +1 s), 935 (Eye of Winter 2 s), 944 (Snap 0.75 s), 1042 (Grim Pillars
    1 s): models.CAST_TIME_10 from PoB 0.5 data's times; a TotalCastTime mod only where the 0.5 data had a +s."""
    from builder.search import r10_mechb3

    raw = {"name": name, "spell": True, "castTime": old, "totalTimeAdded": added}
    monkeypatch.delenv("POE2_RULES", raising=False)
    skill = Skill.of(raw)
    assert (skill.cast_time, skill.total_time_added, skill.cast_time_10_from) == (new, 0.0, (old, added))
    mods, notes = r10_mechb3.cast_time_10_mods([skill])
    assert mods[0] == {"kind": "SkillData", "skill": name, "key": "castTimeOverride", "value": new}
    assert [m["value"] for m in mods if m.get("name") == "TotalCastTime"] == ([-added] if added else [])
    assert models.energy_cost(skill) == pytest.approx(100 * new)
    assert Skill.of({**raw, "castTime": new, "totalTimeAdded": 0.0}).cast_time_10_from is None  # (1.0 data: off)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert Skill.of(raw).cast_time == old and r10_mechb3.cast_time_10_mods([Skill.of(raw)]) == ([], [])


def test_lightning_conduit_and_snap_1_0_damage_ride_the_cast_time_tell(pob05, monkeypatch):
    """AUDIT66 A66-20 (1.0.0 lines 940 / 944 whole): Lightning Conduit's damage x531/757 and Snap's lost 50% more vs a
    Unique (x1/1.5, its Cold set only) under the same 0.5-data tell as their cast times; nothing on 1.0 data or 0.5."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    conduit = Skill.of({"name": "Lightning Conduit", "spell": True, "castTime": 1.0, "totalTimeAdded": 1.0})
    more = [m["value"] for m in r10_mechb3.cast_time_10_mods([conduit])[0] if m.get("name") == "Damage"]
    assert more == [pytest.approx(100 * (531 / 757 - 1), abs=0.01)]
    snap = Skill.of({"name": "Snap", "spell": True, "castTime": 0.5, "statSet": "Cold"})
    more = [m["value"] for m in r10_mechb3.cast_time_10_mods([snap])[0] if m.get("name") == "Damage"]
    assert more == [pytest.approx(100 * (1 / 1.5 - 1), abs=0.01)]
    fire = Skill.of({"name": "Snap", "spell": True, "castTime": 0.5, "statSet": "Fire"})
    assert not [m for m in r10_mechb3.cast_time_10_mods([fire])[0] if m.get("name") == "Damage"]
    new = Skill.of({"name": "Lightning Conduit", "spell": True, "castTime": 2.4})
    assert r10_mechb3.cast_time_10_mods([new]) == ([], [])


def test_primal_bounty_with_olroth_and_mhacha_tracks_each_feather_in_1_0(monkeypatch):
    """1.0.0 line 740 (RESEARCH101 R101-45): each feather Empowers 1 + Olroth's 2 = 3 uses; Mhacha's dodge spends 3
    feathers (POBAFIX5: PoB's 0.5 tree text "up to 2" is the stat without the game's add_one; GGG's trees say 3), so
    9 uses, the first 3 at triple effect (+6), the last 6 at +2 (headline +10/3 a use); 0.5: 3 uses at +6 a dodge."""
    mhacha = ["Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3",
              "Dodging can expend up to 2 Owl Feathers, granting Primal Bounty 100% more", "Gain Owl Feathers 50% faster"]
    frag = Skill("Fragmentation Rounds", 1, attack=True)
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.primal_empowerment(mhacha, 2.0)[:5] == (3.0, 9.0, pytest.approx(10 / 3), 6.0, 2)
    assert models.primal_empowerment([t.replace('up to 2', 'up to 3') for t in mhacha], 2.0)[:5] == (
        3.0, 9.0, pytest.approx(10 / 3), 6.0, 2)  # (the 1.0 tree's own text)
    assert models.primal_empowerment(mhacha[:1], 2.0)[:5] == (1.0, 3.0, 2, 2, 2)
    # 0.375 feathers/s / 3 a dodge x 9 uses = 1.125 Empowered uses/s of 1.5 (75%), +10/3 on 10 projectiles
    mods, notes = models.primal_bounty_model(frag, {"Projectile"}, mhacha, 1.5, 10, olroth=2.0)
    assert mods[0]["value"] == pytest.approx(100 * 0.75 * (10 / 3) / 10, abs=0.01)
    assert "R101-45" in notes[0]["basis"] and "all at +6" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.primal_empowerment(mhacha, 2.0)[:5] == (3.0, 3.0, 6.0, 6.0, 6.0)


def test_unique_granted_skills_take_their_1_0_numbers(pob05, monkeypatch):
    """COV75's routed lines (1.0.0 447, 451, 493): Coiling Bolts +2 base crit; Starfall's two sets each their own
    crit / damage / area; Compose Requiem no mana; Embrace The Fall (466) left to MECHBB2's base attack-time table;
    nothing under 0.5."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    skills = [Skill("Coiling Bolts", 1, spell=True), Skill("Starfall", 2, spell=True),
              Skill("Embrace The Fall", 3, attack=True), Skill("Compose Requiem", 4), Skill("Spark", 5, spell=True)]
    mods, notes = r10_mechb3.granted_skills_10(skills)
    by = {}
    for m in mods:
        by.setdefault((m["skill"], m.get("name") or m.get("key"), tuple(m.get("statSets") or ())), []).append(m["value"])
    assert by[("Coiling Bolts", "CritChance", ())] == [2.0]
    assert by[("Starfall", "CritChance", ("Small Star",))] == [3.0]
    assert by[("Starfall", "CritChance", ("Large Star",))] == [2.0]
    assert by[("Starfall", "Damage", ("Large Star",))][0] == pytest.approx(100 * (986 / 1503 - 1), abs=0.01)
    assert by[("Starfall", "Damage", ("Small Star",))][0] == pytest.approx(100 * (613 / 601 - 1), abs=0.01)
    assert by[("Starfall", "AreaOfEffect", ("Small Star",))][0] == pytest.approx(56.25, abs=0.01)
    assert not any(m["skill"] == "Embrace The Fall" for m in mods)
    assert by[("Compose Requiem", "ManaCost", ())] == [-100.0]
    assert not any(m["skill"] == "Spark" for m in mods) and len(notes) == 3
    assert all("PROVISIONAL" in n["label"] for n in notes)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert r10_mechb3.granted_skills_10(skills) == ([], [])


def test_the_corrections_step_aside_over_the_1_0_overlay(monkeypatch):
    """(MAINFIX1, AUDIT96 403p) Over PoB's 1.0 data overlay (models.pob_data_05() False, the default since 14 Dec) the
    0.5-data corrections pinned above add nothing: the overlay's own numbers are 1.0's, so a correction on top would
    count the change twice (an OVERCOUNT)."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", False)
    comet = Skill.of({"name": "Comet", "spell": True, "castTime": 2.4, "totalTimeAdded": 0.0})
    assert (comet.cast_time, comet.cast_time_10_from) == (2.4, None)
    assert r10_mechb3.cast_time_10_mods([comet]) == ([], [])
    spark = Skill(name="Spark", spell=True)
    assert r10_mechb3.burst_nova_model(spark, [{"name": "Spark"}, {"name": "Burst Nova"}]) == ([], [])
    skills = [Skill("Coiling Bolts", 1, spell=True), Skill("Starfall", 2, spell=True), Skill("Compose Requiem", 4)]
    assert r10_mechb3.granted_skills_10(skills) == ([], [])
