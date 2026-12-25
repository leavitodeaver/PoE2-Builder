"""COVP2: the coverage lane's passive-line models and ledger entries (engine-free)."""

import math

from builder.ledger import coverage, model_entry, play_row_entry, translate
from builder.search import boss_hits, models, recovery

NO_CRIT = "Cannot be Critically Hit while Parrying"
EVA = "25% increased Evasion Rating while Parrying"
SPRINT_STUN = "Cannot be Heavy Stunned while Sprinting"
SPRINT_WARD = "50% increased Runic Ward Regeneration Rate while Sprinting"
CHILL_ROLL = "Unaffected by Chill during Dodge Roll"


def test_parrying_lines_scale_by_the_share_of_the_fight_spent_parrying():
    plan = models.ParryPlan(0.3, 0.15, "Parry the boss's telegraphed hits ...", parries=0.2)
    mods, notes = models.parrying_defence_model(plan, [NO_CRIT, EVA])
    share = 0.2 * models.PARRY_ACTION
    assert mods == [models.raw_mod("EnemyCritChance", "INC", -100 * share, tag=models.PARRYING_ENTRY),
                    models.raw_mod("Evasion", "INC", 25 * share, tag=models.PARRYING_ENTRY)]
    assert notes[0]["entry"] == models.PARRYING_ENTRY
    # Refutation's plan (not a Parry) or no plan: 0 with a note; no line: nothing; forbidden: nothing
    refute = models.ParryPlan(0.3, 0.1, "Refutation cast on its cooldown ...")
    mods, notes = models.parrying_defence_model(refute, [NO_CRIT])
    assert mods == [] and "doesn't parry" in notes[0]["basis"]
    assert models.parrying_defence_model(plan, ["10% increased Evasion Rating"]) == ([], [])
    assert models.parrying_defence_model(plan, [NO_CRIT], {models.PARRYING_ENTRY}) == ([], [])


def test_sprint_row_values_heavy_stun_immunity_and_ward_regen():
    stats = {"MovementSpeedMod": 1.0, "enemySkillTime": 0.7, "EvadeChance": 0, "EffectiveBlockChance": 0,
             "WardRegenRecovery": 100.0}
    base = ["20% increased Movement Speed while Sprinting"]
    plain = recovery.sprint_row(base, stats, "Xesht, We That Are One")["basis"]
    assert "knocked down when hit while sprinting" in plain
    row = recovery.sprint_row(base + [SPRINT_STUN, SPRINT_WARD], stats, "Xesht, We That Are One")["basis"]
    assert "no fall when hit while sprinting" in row and "knocked down" not in row.split("Costs:")[1]
    each = recovery.SPRINT_GAP / (recovery.SPRINT_BASE_SPEED * (1.0 + 0.7))
    share = min(1.0, 0.1 * each)
    land = boss_hits.landing_hits({**stats, "_boss": "Xesht, We That Are One"})
    gains, costs = models.sprint_line_values([SPRINT_STUN, SPRINT_WARD], each, share, 0.1,
                                             {**stats, "_boss": "Xesht, We That Are One"})
    assert costs == [] and f"{1 - math.exp(-land * each):.0%} of sprints hit" in gains[0]
    assert f"+{100 * 0.5 * share:,.1f} Ward a second" in gains[1]


def test_the_ledger_closes_each_line_as_its_entry_says():
    assert model_entry(NO_CRIT).id == model_entry(EVA).id == "model-covp2-while-parrying"
    assert play_row_entry(SPRINT_STUN).id == play_row_entry(SPRINT_WARD).id == "play-row-covp2-sprint-heavy-stun-ward"
    found = translate(CHILL_ROLL)
    assert found is not None and found[0].id == "no-effect-covp2-chill-during-dodge-roll" and found[1] == []
    assert coverage.ignored_line_status(CHILL_ROLL, True)[0] == "ledger"
    assert coverage.ignored_line_status(NO_CRIT, True)[:2] == ("model", "model-covp2-while-parrying")


def test_armour_and_deflection_against_part_of_the_hits():
    stats = {"EnemyCritChance": 5.0, "DeflectChance": 40.0, "DeflectEffect": 40.0, "_boss": "Olroth, Origin of the Fall"}
    lines = ["Defend with 200% of Armour against Critical Hits", "Defend with 120% of Armour against Projectile Attacks",
             "Defend with 150% of Armour against Hits from Enemies that are further than 6m away",
             "Prevent +15% of Damage from Deflected Critical Hits",
             "15% of Damage taken from Deflected Hits Recouped as Life"]
    mods, notes = models.part_hits_defence_model(lines, stats, 8.0)
    by = {m["name"]: m["value"] for m in mods}
    wide = models.bosses.MELEE_SHARE["Olroth, Origin of the Fall"][1]
    assert math.isclose(by["ArmourDefense"], 100 * 0.05 + 20 * 0.19 + 50 * (1 - wide), abs_tol=1e-3)
    assert math.isclose(by["DeflectEffect"], 15 * 0.05, abs_tol=1e-3)
    share = 0.4 * 0.6 / (0.4 * 0.6 + 0.6)
    assert math.isclose(by["LifeRecoup"], 15 * share, abs_tol=1e-3)
    assert notes[0]["entry"] == models.PART_HITS_ENTRY
    # inside the reach: the far line gives 0; no Deflection: no Recoup; a boss with no Projectile Attacks: 0
    near = {m["name"]: m["value"] for m in models.part_hits_defence_model(lines[2:3], stats, 2.0)[0]}
    assert "ArmourDefense" not in near
    assert models.part_hits_defence_model(lines[4:], {**stats, "DeflectChance": 0}, 2.0)[0] == []
    assert models.part_hits_defence_model(lines[1:2], {**stats, "_boss": "Xesht, We That Are One"}, 2.0)[0] == []
    assert models.part_hits_defence_model(lines, stats, 8.0, {models.PART_HITS_ENTRY}) == ([], [])


def test_echoed_spells_area_goes_to_pob_repeat_area_on_a_spell():
    from builder.search.models import Skill

    line = "Echoed Spells have 25% increased Area of Effect"
    spark = Skill("Spark", spell=True)
    assert models.echoed_area_model([line], spark)[0] == [
        models.raw_mod("RepeatAreaOfEffect", "INC", 25.0, skill="Spark", tag=models.ECHOED_AREA_ENTRY)]
    assert models.echoed_area_model([line], Skill("Boneshatter", attack=True))[0] == []
    assert models.echoed_area_model(["25% increased Area of Effect"], spark) == ([], [])


def test_batch2_ledger_entries():
    for text in ("Defend with 200% of Armour against Critical Hits", "Defend with 120% of Armour against Projectile Attacks",
                 "Defend with 150% of Armour against Hits from Enemies that are further than 6m away",
                 "Prevent +15% of Damage from Deflected Critical Hits",
                 "15% of Damage taken from Deflected Hits Recouped as Life"):
        assert model_entry(text).id == "model-covp2-armour-deflect-part-hits", text
    assert model_entry("Echoed Spells have 25% increased Area of Effect").id == "model-covp2-echoed-spells-area"
    for text in ("50% chance to Knock Back Bleeding Enemies with Hits",
                 "20% chance to Knock Enemies Back with Hits at Close Range"):
        assert model_entry(text).id == "model-cov78-knockback-walk-back", text  # (COV78: now read, the walk back)


def test_banner_lines_sight_and_circular_teachings():
    res = "Banners also grant +25% to all Elemental Resistances affected targets"
    mods, notes = models.banner_res_model([res], True)
    assert mods == [models.line("Banners also grant +25% to all Elemental Resistances", when=[{"pob": "BannerPlanted"}],
                                tag=models.BANNER_RES_ENTRY)]  # (SQUIRE2, U146: PoB puts it on each Banner's aura)
    assert models.banner_res_model([res], False)[0] == [] and "no Banner skill" in models.banner_res_model([res], False)[1][0]["basis"]
    assert models.banner_linger(["Banner Buffs linger on you for 2 seconds after you leave the Area"])[0] == 2.0
    assert models.banner_linger(["10% increased Area of Effect"]) == (0.0, "")
    from builder.search.models import Skill

    sight = ["Projectiles do one of the following at random:", "Fork an additional time", "Cannot collide with targets"]
    mods, row = models.sacrifice_sight_model(sight, Skill("Lightning Arrow", attack=True), True)  # (COVP3: R92-3)
    assert "x0.75" in row[0]["value"] and row[0]["entry"] == models.SIGHT_ENTRY
    assert mods == [models.raw_mod("Damage", "MORE", -25.0, "Lightning Arrow", tag=models.SIGHT_ENTRY)]
    assert models.sacrifice_sight_model(sight, Skill("Boneshatter", attack=True), False)[0] == []
    assert models.sacrifice_sight_model(["Fork an additional time"], None, True) == ([], [])
    assert models.circular_teachings_model(["Gain no inherent bonus from Dexterity"])[0] == [
        models.raw_mod("NoDexterityAttributeBonuses", "FLAG", 1, tag=models.CIRCULAR_ENTRY)]
    for text, entry in ((res, "model-covp2-banner-lines"),
                        ("Banner Buffs linger on you for 2 seconds after you leave the Area", "model-covp2-banner-lines"),
                        ("Chain from Terrain an additional time", "model-covp2-sacrifice-of-sight"),
                        ("Projectiles do one of the following at random:", "model-covp2-sacrifice-of-sight"),
                        ("Gain no inherent bonus from Dexterity", "model-covp2-circular-teachings")):
        assert model_entry(text).id == entry, text


def test_batch3_records():
    found = translate("Your Heavy Stun buildup empties 1% faster per 10 Tribute")
    assert found is not None and found[0].id == "no-effect-covp2-heavy-stun-empties-per-tribute" and found[1] == []
    assert model_entry("+20% to Maximum Quality").id == "model-read-covp2-breach-ring-max-quality"
    from builder.search import rares

    assert rares.catalyst_quality({"implicit": "+20% to Maximum Quality"}) == 40


def test_warlord_berserker_gives_minions_rage_while_you_hold_rage_and_the_boss_is_in_presence():
    line = "Allies in your Presence Regenerate 5 Rage per second if you have gained Rage Recently"
    minions = [("Raise Zombie", 2), ("Skeletal Warriors", 3)]
    mods, notes = models.warlord_ally_rage_model([line], 12.0, True, minions, {("Skeletal Warriors", 3)})
    assert mods == models.in_group([models.line("Minions deal 1% more Attack Damage", 30.0, skill="Raise Zombie")], 2,
                                   {"Raise Zombie"})
    assert "Skeletal Warriors" in notes[0]["basis"] and notes[0]["entry"] == models.WARLORD_ENTRY
    assert models.warlord_ally_rage_model([line], 0.0, True, minions, set())[0] == []
    assert models.warlord_ally_rage_model([line], 12.0, False, minions, set())[0] == []
    assert model_entry(line).id == "model-covp2-warlord-ally-rage"


def test_command_life_loss_costs_the_commanded_minions():
    line = "Minions lose 2% Life per 10 Tribute you have when following Commands"
    lives = {("Skeletal Sniper", 2): 1000.0, ("Raise Zombie", 3): 2000.0}
    out = models.command_life_loss([line], 25.0, {"Command: Skeletal Sniper": (0.5, "press it")}, lives)
    assert set(out) == {("Skeletal Sniper", 2)} and math.isclose(out[("Skeletal Sniper", 2)][0], 0.5 * 4 / 100 * 1000)
    assert models.command_life_loss([line], 5.0, {"Command: Skeletal Sniper": (0.5, "")}, lives) == {}
    assert models.command_life_loss([line], 25.0, {}, lives) == {}
    assert model_entry(line).id == "model-covp2-command-life-loss"


def test_rolling_magma_bounces_land_on_the_boss_within_reach():
    from builder.search.models import Skill

    magma = Skill("Rolling Magma", attack=True)
    # reach 2.9 m: impacts at 0 and 1.6 m (COV77: R93-1's 1.6 m hops; was 0, 1, 2 m at 1 m hops)
    mods, notes = models.rolling_magma_model(magma, 3, 10.0, 1.4, 1.5)
    assert math.isclose(mods[0]["value"], 100 * (1 + 1.1 - 1), abs_tol=1e-3) and mods[0]["name"] == "Damage"
    assert "1 m hops (the bounce stat read literally) x3.30" in notes[0]["basis"]
    assert models.rolling_magma_model(magma, 3, 0.0, 0.2, 0.5)[0] == []  # only the first impact reaches
    assert models.rolling_magma_model(Skill("Spark", spell=True), 3, 10.0, 1.4, 1.5) == ([], [])


def test_gem_stat_records():
    from builder.ledger import entries

    ids = {e.id for e in entries()}
    assert {"gem-covp2-hollow-shell-per-target-cooldown", "gem-covp2-parry-raise-shield-strike-reach",
            "model-covp2-rolling-magma-bounces"} <= ids
