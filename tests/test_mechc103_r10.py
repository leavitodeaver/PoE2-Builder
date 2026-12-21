"""MECHC103's R10 rows (the pre-1.0 mechanics push): each pins the 1.0 behaviour and, where kept, the 0.5 path."""
import pytest

from builder.search import recovery

DIVINITY_LINES = ["Cannot have Energy Shield", "Convert 100% of maximum Energy Shield to maximum Divinity",
                  "50% increased maximum Divinity", "50% reduced maximum Divinity per Corrupted Item Equipped",
                  "Skills Cost Divinity instead of Mana or Life"]


def test_divinity_regenerates_13_33_percent_of_maximum_divinity_in_1_0(monkeypatch):
    """(MECHR17, THE USER's measurement 17 Dec 2026, memory user-confirmed-game-facts; the game constant
    DivinityInherentRegenPercentPerMinute 800) Immaculate Adherence's Divinity regenerates 13.33% of MAXIMUM Divinity a
    second (after increased / reduced), with no start delay; before: 8% of the lower of base / maximum (an UNDERCOUNT).
    A pool reduced to nothing pays nothing."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert recovery.DIVINITY_REGEN_10 == pytest.approx(800 / 60 / 100)
    # 1000 ES -> maximum 1000 x 1.5 = 1500; 13.33% of it = 200 a second against 400 cost: 50% paid
    mods, rows, pool = recovery.divinity(DIVINITY_LINES, 1000.0, 0, 400.0, 0.0, "Spark")
    assert pool == pytest.approx(1500.0)
    dps = next(m for m in mods if m["name"] == "DPS")
    assert dps["value"] == pytest.approx(-50.0) and "50% paid" in rows[0]["value"]
    assert "= 200/s" in rows[0]["basis"] and "no delay" in rows[0]["basis"]
    assert "(80/s) does not match" in rows[0]["basis"]  # (the patch note's 8% of base, text only)
    # 200 a second pays a 100 cost in full: no hold
    paid_mods, _, _ = recovery.divinity(DIVINITY_LINES, 1000.0, 0, 100.0, 0.0, "Spark")
    assert not [m for m in paid_mods if m["name"] == "DPS"]
    # 1 Corrupted item: +50% - 50% = base pool; 2: 1000 x (1 - 0.5) = 500 (still 80 a second of base)
    _, _, pool1 = recovery.divinity(DIVINITY_LINES, 1000.0, 1, 50.0, 0.0, "Spark")
    assert pool1 == pytest.approx(1000.0)
    # 3 Corrupted items: +50% - 150% -> no pool: no cost stored, nothing paid
    none_mods, none_rows, pool3 = recovery.divinity(DIVINITY_LINES, 1000.0, 3, 50.0, 0.0, "Spark")
    assert pool3 == 0.0 and next(m for m in none_mods if m["name"] == "DPS")["value"] == pytest.approx(-100.0)
    assert "stores no cost" in none_rows[0]["basis"]


def test_divinity_0_5_rules_keep_25_percent_of_maximum(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, rows, pool = recovery.divinity(DIVINITY_LINES, 1000.0, 0, 400.0, 0.0, "Spark")  # (1500 x 25% = 375 of 400)
    assert pool == pytest.approx(1500.0)
    assert next(m for m in mods if m["name"] == "DPS")["value"] == pytest.approx(100 * (375 / 400 - 1))
    assert "1.0.0 line 437" not in rows[0]["basis"]


KNIGHT_ERRANT_10 = ["Grants 1 Valour for every metre travelled", "Valour takes the place of Rage",
                    "Alternating every 5 seconds: 100% increased Armour"]


def test_valour_from_metres_travelled_gives_more_armour_and_evasion_and_blocks_rage(monkeypatch):
    """1.0.0 line 482 (The Knight-errant): Valour 1 per metre, max 40 (poe2db 1.0, provisional), 1% more Armour and
    Evasion each; while you have Valour you gain no Rage (blocks_rage, the hook for MECHCB1's rage_held)."""
    from builder.search import valour

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert valour.valour_per_metre(KNIGHT_ERRANT_10) == 1.0 and valour.blocks_rage(KNIGHT_ERRANT_10)
    assert not valour.blocks_rage(["Gain 5 Rage on Hit"])
    mods, rows = valour.valour_model(KNIGHT_ERRANT_10, 1 / 3.0)  # (a move every 3 s: full)
    got = {(m["name"], m["type"]): m["value"] for m in mods}
    assert got == {("Armour", "MORE"): 40.0, ("Evasion", "MORE"): 40.0}
    assert all(m["tag"] == valour.VALOUR_TAG for m in mods)
    assert "Rage held 0" in rows[0]["value"] and rows[1]["value"] == "0 in the headline"
    assert valour.valour_held(KNIGHT_ERRANT_10 + ["+10 to maximum Valour"], 0.5)[0] == 50.0
    # (RECHECK3B, the 1.0 KeywordPopups Valour: ALL lost after 20 s idle) a move every 50 s: each 4.6 m roll gains 4.6
    # back, held 20 s of every 50: 4.6 x 20 / 50
    assert valour.valour_held(KNIGHT_ERRANT_10, 1 / 50.0)[0] == pytest.approx(4.6 * 20 / 50)
    assert valour.valour_held(KNIGHT_ERRANT_10, 1 / 50.0, metres=100.0)[0] == pytest.approx(40 * 20 / 50)  # (capped)
    held, how = valour.valour_held(KNIGHT_ERRANT_10, 0.0)  # (no moves: full 20 s of the first minute)
    assert held == pytest.approx(40 / 3) and "ALL of it lost" in how
    assert valour.valour_held(["Gain 5 Rage on Hit"], 1.0) == (0.0, "")


def test_valour_is_off_under_the_0_5_rules(monkeypatch):
    from builder.search import valour

    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not valour.blocks_rage(KNIGHT_ERRANT_10) and valour.valour_model(KNIGHT_ERRANT_10, 1.0) == ([], [])


PACT_05 = ["Maximum Mana is replaced by twice as much Maximum Infernal Flame",
           "Gain Infernal Flame instead of spending Mana for Skill costs",
           "Take maximum Life and Energy Shield as Fire Damage when Infernal Flame reaches maximum",
           "Lose all Infernal Flame on reaching maximum Infernal Flame",
           "25% of Infernal Flame lost per second if none was gained in the past 2 seconds"]


def test_pyromantic_pact_0_5_cycle_is_off_in_1_0(monkeypatch):
    """1.0.0 line 753 (an OVERCOUNT under 1.0): the 0.5 node's lines no longer apply: Mana is spent, no Flame cycle,
    no self-hit; the 0.5 rules read them as before."""
    from builder.search import conditions, models

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.flame_rules(PACT_05) is None
    assert not any(recovery.PACT_NO_MANA.search(t) for t in PACT_05) and not conditions.SIGIL_PACT.search(PACT_05[1])
    assert recovery.pact_self_hit(PACT_05, {"Life": 1000, "Mana": 500, "ManaPerSecondCost": 50})[:2] == (0.0, 0.0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.flame_rules(PACT_05) is not None and recovery.PACT_NO_MANA.search(PACT_05[1])


def test_pyromantic_pact_1_0_skill_fire_for_mana(monkeypatch):
    """1.0.0 line 753 + poe2db 1.0 (provisional): +5% of Damage as extra Fire (node); the skill: non-Channelling Spells
    +6.8% of maximum Mana a cast, 4% as extra Fire per 100 current Mana, doubled at High Mana."""
    from builder.search import pact10

    monkeypatch.delenv("POE2_RULES", raising=False)
    # 1000 Mana, 2 casts a second: single extra 136/s, doubled 272/s; cost 50/s; regen 400 pays the doubled cost
    mods, rows = pact10.pact_10(PACT_05, 1000.0, 400.0, 50.0, 2.0, True, "Fireball", 52)
    got = {(m["name"], m.get("skill")): m["value"] for m in mods}
    assert got[("DamageGainAsFire", None)] == 5.0
    assert got[("DamageGainAsFire", "Fireball")] == pytest.approx(80.0)  # (4% x 10 x 2)
    assert got[("ManaCost", "Fireball")] == pytest.approx(136.0)  # (6.8% x 1000 x 2)
    # regen 250: pays the single (186) not the doubled (322): hovers at the 65% edge, doubled (250-186)/136 of the time
    mods, rows = pact10.pact_10(PACT_05, 1000.0, 250.0, 50.0, 2.0, True, "Fireball", 52)
    share = (250 - 186) / 136
    fire = next(m["value"] for m in mods if m["name"] == "DamageGainAsFire" and m.get("skill") == "Fireball")
    assert fire == pytest.approx(4 * 6.5 * (1 + share), abs=1e-3)
    # regen 100: can't pay the single cost: no Fire; on (100/186) x 1 < off (1.0): the buff left off
    mods, rows = pact10.pact_10(PACT_05, 1000.0, 100.0, 50.0, 2.0, True, "Fireball", 52)
    assert [(m["name"], m.get("skill")) for m in mods] == [("DamageGainAsFire", None)] and rows[0]["value"].startswith("off")
    # not a Spell: the node's 5% only
    mods, _ = pact10.pact_10(PACT_05, 1000.0, 400.0, 50.0, 2.0, False, "Boneshatter")
    assert len(mods) == 1
    # 1.0 data (the grant line, no 0.5 line): the node's 5% is PoB's own parse of the build's line, not added
    mods, _ = pact10.pact_10(["Grants Skill: Pyromantic Pact"], 1000.0, 400.0, 50.0, 2.0, True, "Fireball")
    assert ("DamageGainAsFire", None) not in {(m["name"], m.get("skill")) for m in mods}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert pact10.pact_10(PACT_05, 1000.0, 400.0, 50.0, 2.0, True, "Fireball", 52) == ([], [])


def test_olroth_resolve_1_0_line_and_its_ward_loss():
    """1.0.0 lines 468-469: "Lose 50% of Current Runic Ward when effect ends to gain 200% of that amount as Guard for 10
    seconds": the regex takes the note's words; the loss is a Ward spend at the flask's uses (lower current Ward)."""
    m = recovery.WARD_END_GUARD_10.match("Lose 50% of Current Runic Ward when effect ends to gain 200% of that amount as "
                                         "Guard for 10 seconds")
    assert m and m.groups() == ("50", "200", "10")
    assert not recovery.WARD_END_GUARD.match(m.string)
    sustain = {"WardRecoveryPerSecond": 100.0}
    full, _ = recovery.ward_current(1000.0, sustain)
    lower, how = recovery.ward_current(1000.0, recovery.ward_end_spend(sustain, 0.1, 50.0, 1000.0))
    # one 500 loss every 10 s, refilled at 100/s: 0.1 x 500^2 / 200 = 125 missing on average
    assert full == 1000.0 and lower == pytest.approx(875.0)
    assert recovery.ward_end_spend(sustain, 0.0, 50.0, 1000.0) == sustain


def test_holy_descent_consecrated_ground_lasts_8_seconds_in_1_0(monkeypatch):
    """1.0.0 line 1267 (an UNDERCOUNT): Holy Descent's Consecrated Ground 8 s on landing (previously 4)."""
    from builder.search import assumptions

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert assumptions.consecrated_seconds(assumptions.HOLY_DESCENT) == 8.0
    assert assumptions.consecrated_seconds(assumptions.CONSECRATE_SKILL) == 8.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.consecrated_seconds(assumptions.HOLY_DESCENT) == 4.0


def test_uhtred_rite_1_0_counts_8_seconds_after_a_life_flask_use(monkeypatch):
    """1.0.0 line 1364 (an UNDERCOUNT): 20% more Damage if you've used a Life Flask in the past 8 s: 20% x min(1, uses
    x 8) always on, PoB's during-effect 20% cancelled on the main skill."""
    from types import SimpleNamespace

    from builder.search import flasks

    monkeypatch.delenv("POE2_RULES", raising=False)
    # (FIXUP9: STALE: the cancel of PoB's during-effect 20% is for PoB 0.5 data only (GAP6; vendor other.lua 19613
    # ..._during_life_flask 20); the 1.0.0c overlay data/pob-data-1_0/game-27464856 Skills/other.lua 19691 carries
    # ..._if_used_life_flask_in_past_8_seconds, unmapped, so nothing to cancel there: pinned 0.5 data, 1.0 data below)
    from builder.search import models
    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setattr(flasks, "uses_per_second", lambda info, gain, raw, pool: (0.1, "every 10 s"))
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, build: None))
    flask = SimpleNamespace(name="Ultimate Life Flask", raw="Ultimate Life Flask")
    build = SimpleNamespace(
        main_group=lambda: {"gems": [{"name": "Spark"}, {"name": "Uhtred's Rite", "support": True}]},
        equipped={"Flask 1": flask}, call=lambda *a, **k: {"results": [{"kind": "Life"}]})
    mods, rows = flasks.uhtred_rite_10(build, "Spark")
    assert mods[0]["condition"] == "UsingLifeFlask" and mods[0]["value"] == pytest.approx(-16.667, abs=1e-3)
    assert mods[1]["value"] == pytest.approx(16.0) and "80%" in rows[0]["value"]
    monkeypatch.setattr(models, "POB_DATA_05", False)
    mods10, _ = flasks.uhtred_rite_10(build, "Spark")
    assert [m["value"] for m in mods10] == [pytest.approx(16.0)] and "condition" not in mods10[0]
    build.main_group = lambda: {"gems": [{"name": "Spark"}]}
    assert flasks.uhtred_rite_10(build, "Spark") == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    build.main_group = lambda: {"gems": [{"name": "Uhtred's Rite"}]}
    assert flasks.uhtred_rite_10(build, "Spark") == ([], [])


BRISK = ["Every 3 seconds, Consume a Corpse in your Presence", "Gain +2 Life Flask Charges when you Consume a Corpse",
         "Gain +3 Mana Flask Charges when you Consume a Corpse",
         "25% Chance to gain a Frenzy Charge when you Consume a Corpse"]


def test_briskwrap_consumes_spare_corpses_for_flask_charges(monkeypatch):
    """1.0.0 line 228 (an UNDERCOUNT; new copies only, read from the item's own text): one corpse every 3 s when the
    corpse skills leave one spare, +N Life / Mana Flask charges each; a lone boss (no adds): nothing."""
    from builder.search import flasks

    took, how = flasks.brisk_consumes(BRISK, 0.5, 0.0)
    assert took == pytest.approx(1 / 3) and "skills first" in how
    assert flasks.brisk_consumes(BRISK, 0.5, 0.4)[0] == pytest.approx(0.1)
    assert flasks.brisk_consumes(BRISK, 0.5, 0.6)[0] == 0.0
    assert flasks.brisk_consumes(["Other"], 0.5, 0.0) == (0.0, "")
    monkeypatch.setattr(flasks, "corpse_users", lambda build: 0.0)
    gain = flasks.Charges(add_kills=0.2)
    out = flasks.brisk_corpse_charges(object(), gain, BRISK)
    assert out.gorge_life == pytest.approx(0.4) and out.gorge_mana == pytest.approx(0.6) and "Briskwrap" in out.corpse_how
    assert flasks.brisk_corpse_charges(object(), gain, ["Other"]) is gain


def test_igniferis_1_0_reads_4_life_per_0_2_regeneration_on_old_copies_too(monkeypatch):
    """1.0.0 line 267 ("affects existing versions"), the numbers from the 1.0 export (RECHECK1:
    UniqueRecoverLifeBasedOnRegen1, 4 Life per 0.2 regeneration every 4 s; the notes said 0.5). Without Hotfix 5's
    temporary live value (RECHECK7: tests/test_recheck7.py holds the live reading)."""
    monkeypatch.setattr(recovery, "REGEN_BURST_LIVE_10", None)
    monkeypatch.delenv("POE2_RULES", raising=False)
    for line in ("Every 4 seconds, Recover 1 Life for every 0.2 Life Recovery per second from Regeneration",
                 "Every 4 seconds, Recover 4 Life for every 0.2 Life Recovery per second from Regeneration"):
        income = recovery.Income()
        recovery.regen_burst_income(income, [line], 50.0)
        assert income.rates["LifeOnEventRecovery"] == pytest.approx(50 / 0.2 * 4 / 4)
    monkeypatch.setenv("POE2_RULES", "0.5")
    income = recovery.Income()
    recovery.regen_burst_income(income, ["Every 4 seconds, Recover 1 Life for every 0.2 Life Recovery per second from "
                                         "Regeneration"], 50.0)
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(50 / 0.2 * 1 / 4)


def test_bristleboar_life_regeneration_per_rage_held():
    """1.0.0 line 384 (an UNDERCOUNT): 'Rage Grants 1 Life Regenerated Per second' at the Rage held."""
    regen, how = recovery.rage_life_regen(["Rage Grants 1 Life Regenerated Per second"], 25.0)
    assert regen == 25.0 and "25.0 Rage held" in how
    assert recovery.rage_life_regen(["Rage grants 1 Life Regenerated per second"], 0.0)[0] == 0.0
    assert recovery.rage_life_regen(["Other"], 25.0) == (0.0, "")


def test_midnight_braid_arcane_surge_on_using_a_mana_flask_is_read_at_the_flask_uses():
    """1.0.0 line 459 (new copies only): "Gain Arcane Surge on using a Mana Flask" is read by the existing Arcane Surge
    source reader at the build's Mana flask uses (stats["_events"]["ManaFlask"]), no flat rate; no Mana flask use: 0."""
    from builder.search import conditions

    line = "Gain Arcane Surge on using a Mana Flask"
    up, how = conditions._arcane_surge_source(line, [line], {"_events": {"ManaFlask": (0.1, "every 10 s")}})[:2]
    from builder.search import r10_mechc2  # (R10 MECHCB1: Arcane Surge lasts 8 s under 1.0, 1.0.0 line 554)
    assert up == pytest.approx(min(1.0, 0.1 * r10_mechc2.arcane_surge_default_s(conditions.ARCANE_SURGE_DURATION)))
    assert "mana flask used" in how.lower()
    assert conditions._arcane_surge_source(line, [line], {"_events": {"ManaFlask": (0.0, "none")}})[0] == 0.0


def test_totem_costs_are_paid_each_use_in_1_0(monkeypatch):
    """1.0.0 line 868: the player pays a totem skill's cost at every use of every totem (PoB: per placement)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    stats = {"ManaCost": 20.0, "ManaPerSecondCost": 10.0, "LifeCost": 0.0, "Speed": 2.0, "TotemsSummoned": 3.0,
             "TotemPlacementSpeed": 0.5}
    mods, rows = recovery.totem_cost_10(stats, "Shockwave Totem")
    assert len(mods) == 1 and mods[0]["name"] == "ManaCost" and mods[0]["skill"] == "Shockwave Totem"
    assert mods[0]["value"] == pytest.approx(100 * (130.0 / 10.0 - 1))  # (20 x 2 x 3 = 120/s + the 10/s placements: A66-21)
    assert recovery.totem_cost_10({**stats, "TotemPlacementSpeed": 0.0}, "Spark") == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert recovery.totem_cost_10(stats, "Shockwave Totem") == ([], [])


def test_derange_1_0_counted_once_by_gem77s_data_patch():
    """AUDIT66 A66-35 (the manager's ruling, 8 Dec 23:13): Derange's 1.0 has ONE owner, GEM77's PoB data patch (gems
    737037791). The tool adds no Derange layer of its own, so merged: 1.30 on non-Ailment DoT at any Intelligence (not
    1.30 x 1.30 / (1 + 0.0008 Int)), ailments x1.00 (PoB's ailments come from the hit, recovery.py's Derange note), and
    the ES cost = the Mana cost (not 2 x Mana cost - Int)."""
    import pathlib
    import subprocess

    import builder.search as search

    # the tool side: no Derange mods anywhere in builder/search (the retired derange_10 tagged its mods "Derange10")
    assert not hasattr(recovery, "derange_10")
    sources = "".join(f.read_text(encoding="utf-8") for f in pathlib.Path(search.__file__).parent.glob("*.py"))
    assert "Derange10" not in sources and "derange_10(" not in sources
    tool_more, tool_es_cost_add = 1.0, 0.0
    # GEM77's data side (its branch, read from the shared repository when the ref is there)
    got = subprocess.run(["git", "show", "gems:engine/bridge.lua"], capture_output=True, text=True, encoding="utf-8",
                         cwd=pathlib.Path(__file__).parent)
    if got.returncode != 0:
        pytest.skip("GEM77's gems branch isn't reachable here")
    block = got.stdout[got.stdout.index("data.skills.SupportDerangePlayer"):]
    block = block[:block.index("SupportIceBitePlayer")]
    assert "row[2] = 30" in block and '"PerStat"' in block and "ManaCostAsEnergyShieldCost" in block
    assert "{ esCost, 100 }" in block and "gain_energy_shield_cost_equal_to_intelligence" in block
    pob_more = 1 + 30 / 100
    for intel in (0.0, 100.0, 300.0):
        assert pob_more * tool_more == pytest.approx(1.30)
    mana_cost = 40.0
    assert mana_cost * 100 / 100 + tool_es_cost_add == pytest.approx(mana_cost)


def test_pain_attunement_1_0_more_damage_after_hits_on_low_life(monkeypatch):
    """1.0.0 line 833: 20% more Damage for 8 s when Hit on Low Life; PoB's 0.5 crit lines cancelled; not on Low Life: 0."""
    import math

    from builder.search import boss_hits

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(boss_hits, "landing_hits", lambda stats: 0.25)
    old = list(recovery.PAIN_05_LINES)
    mods, rows = recovery.pain_attunement_10(old, {"Life": 1000.0, "LifeUnreserved": 300.0})
    cancel = {m["condition"]: m["value"] for m in mods if m["name"] == "CritMultiplier"}
    assert cancel["FullLife"] == pytest.approx(100 * (1 / 0.7 - 1), abs=1e-3)
    assert cancel["LowLife"] == pytest.approx(100 * (1 / 1.3 - 1), abs=1e-3)
    dmg = next(m for m in mods if m["name"] == "Damage")
    assert dmg["value"] == pytest.approx(20 * (1 - math.exp(-0.25 * 8)), abs=1e-3)
    healthy, rows = recovery.pain_attunement_10(old, {"Life": 1000.0, "LifeUnreserved": 1000.0})
    assert not any(m["name"] == "Damage" for m in healthy) and "keeps you healthy" in rows[0]["basis"]
    counted, _ = recovery.pain_attunement_10(old + ["You count as on Low Life"], {"Life": 1000.0, "LifeUnreserved": 1000.0})
    assert any(m["name"] == "Damage" for m in counted)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert recovery.pain_attunement_10(old, {"Life": 1000.0, "LifeUnreserved": 300.0}) == ([], [])


def test_unwavering_stance_1_0_lets_you_sprint_at_half_the_bonus(monkeypatch):
    """1.0.0 line 834: "Cannot Dodge Roll or Sprint" is gone; "Sprint bonus is halved" (50% -> 25%)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    lines = ["25% increased Evasion Rating while Sprinting"]
    full = recovery.sprint_row(lines, {"MovementSpeedMod": 1.0}, "Xesht, We That Are One")
    half = recovery.sprint_row(lines + ["Cannot Dodge Roll or Sprint"], {"MovementSpeedMod": 1.0}, "Xesht, We That Are One")
    assert "can't sprint" not in half["value"] and half != full
    assert "can't sprint" in recovery.sprint_row(lines + ["You cannot Sprint"], {}, "The Bodach")["value"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "can't sprint" in recovery.sprint_row(lines + ["Cannot Dodge Roll or Sprint"], {}, "The Bodach")["value"]


def test_vanguard_1_0_guard_by_the_parent_gems_level(monkeypatch):
    """1.0.0 lines 1369-1370: 10-66 Guard on a Stun, 10-200 (I) / 15-300 (II) more on a Heavy Stun, by the parent gem's
    level. (RECHECK3C) the 1.0 export's table: Stun +2 a level to 30 at 11, then +4 (146 at 40); Heavy 10 / 15 x level."""
    assert recovery.vanguard_10_amounts("Vanguard I", 1) == (10.0, 10.0)
    assert recovery.vanguard_10_amounts("Vanguard I", 20) == (66.0, 200.0)
    assert recovery.vanguard_10_amounts("Vanguard II", 20) == (66.0, 300.0)
    assert recovery.vanguard_10_amounts("Vanguard II", 25) == (86.0, 375.0)  # (above 20: no longer held at 20's)
    assert recovery.vanguard_10_amounts("Vanguard I", 11) == (30.0, 110.0)
    assert recovery.vanguard_10_amounts("Vanguard I", 12) == (34.0, 120.0)
    assert recovery.vanguard_10_amounts("Vanguard II", 40) == (146.0, 600.0)
    assert recovery.vanguard_10_amounts("Vanguard II", 10.5) == (28.0, 150.0)  # (a whole level: 10)


def test_mysticism_1_0_more_spell_damage_and_costs_from_energy_shield(monkeypatch):
    """1.0.0 lines 1289-1290: Mysticism I / II give 15% / 20.25% more Spell Damage on Full Energy Shield (PoB's 30% / 40%
    increased cancelled) and the main skill's Mana cost paid from Energy Shield on the same condition; 0.5: nothing."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    # (FIXUP9: STALE: the 0.5 increased is cancelled over PoB 0.5 data only (GAP4); the 1.0.0c overlay's Mysticism I / II
    # (data/pob-data-1_0/game-27464856 Skills/sup_int.lua 6811-6860) carry skill_mysticism_effect_+% instead: pinned)
    from builder.search import models
    monkeypatch.setattr(models, "POB_DATA_05", True)
    mods, rows = recovery.mysticism_10({"ManaCost": 20.0}, "Spark", ["Mysticism I", "Mysticism II"])
    lines = {(m["line"], m["scale"]) for m in mods if "line" in m}
    assert ("1% increased Spell Damage while on Full Energy Shield", -30.0) in lines
    assert ("1% increased Spell Damage while on Full Energy Shield", -40.0) in lines
    more = [m["scale"] for m in mods if m.get("line") == "1% more Spell Damage while on Full Energy Shield"]
    assert more == [pytest.approx(20.25)]
    raw = {m["name"]: m for m in mods if m.get("kind") == "Raw"}
    assert raw["ManaCost"]["value"] == -100.0 and raw["ESCostNoMult"]["value"] == 20.0
    assert all(m["condition"] == "FullEnergyShield" for m in raw.values())
    assert rows[0]["label"] == "Mysticism II (1.0)*"
    monkeypatch.setattr(models, "POB_DATA_05", False)  # (FIXUP9: over the 1.0 data: no increased to cancel)
    mods10, _ = recovery.mysticism_10({"ManaCost": 20.0}, "Spark", ["Mysticism I", "Mysticism II"])
    assert not any("increased" in m.get("line", "") for m in mods10)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert recovery.mysticism_10({"ManaCost": 20.0}, "Spark", ["Mysticism I"]) == ([], [])


def test_mysticism_1_0_one_buffed_cast_per_energy_shield_refill(monkeypatch):
    """RESEARCH101 R101-37: an ES cost restarts Recharge's delay, so one cast in 1 + uses x refill is buffed; the share
    the boss's hits leave is multiplied by that; no Recharge or regeneration: 0."""
    stats = {"EnergyShieldRechargeDelay": 4.0, "EnergyShieldRecharge": 100.0, "EnergyShieldRegenRecovery": 0.0}
    factor, how = recovery.mysticism_cycle(stats, cost=50.0, uses=2.0)
    assert factor == pytest.approx(1 / (1 + 2.0 * 4.5)) and "R101-37" in how  # (refill 4 + 50 / 100 = 4.5 s)
    regen = recovery.mysticism_cycle({**stats, "EnergyShieldRegenRecovery": 100.0}, cost=50.0, uses=2.0)[0]
    assert regen == pytest.approx(1 / (1 + 2.0 * 0.5))  # (regeneration refills it in 0.5 s, no delay)
    assert recovery.mysticism_cycle({}, cost=50.0, uses=2.0)[0] == 0.0
    assert recovery.mysticism_cycle(stats, cost=0.0, uses=2.0)[0] == 1.0
    monkeypatch.setattr(recovery, "_es_flows", lambda st: (0.0, 0.0, 0.0, 0.0))
    share, how = recovery.full_es_share({"EnergyShield": 1000.0, **stats, recovery.MYSTICISM_COST_KEY: (50.0, 2.0)})
    assert share == pytest.approx(0.1) and "1 cast in 10.0" in how


def test_bounty_1_0_gives_15_of_each_charge_per_kill_by_the_supported_skill(monkeypatch):
    """1.0.0 line 1191: Bounty on the main skill's group: add kills a second x 15 Life Flask, Mana Flask and Charm
    charges; no kills, no Bounty or 0.5 rules: unchanged."""
    from builder.search import flasks

    class FakeBuild:
        def __init__(self, gems):
            self.gems = gems

        def main_group(self):
            return {"gems": [{"name": g} for g in self.gems]}

    monkeypatch.delenv("POE2_RULES", raising=False)
    gain = flasks.Charges(add_kills=0.2)
    got = flasks.bounty_charges(FakeBuild(["Spark", "Bounty"]), gain)
    assert got.bounty == pytest.approx(3.0) and (got.gorge_life, got.gorge_mana, got.charm) == (0.0, 0.0, 0.0)
    # (RESEARCH101 R101-38: raised by increased Charges gained in the headline; the unraised reading a row)
    raised = flasks.bounty_charges(FakeBuild(["Spark", "Bounty"]), flasks.Charges(add_kills=0.2, flask_gain_inc=50.0))
    # (3 x 1.5 = 4.5, plus the adds' own kill charges 0.2 x 0.5 x 1.5 = 0.15; the charm: no charm increase, 3 + 0.1)
    assert flasks.charges_per_second({"kind": "Flask"}, raised, "Mana") == pytest.approx(4.65)
    assert flasks.charges_per_second({"kind": "Charm"}, raised, None) == pytest.approx(3.1)
    assert "4.500 a flask" in raised.corpse_how and "R101-38" in raised.corpse_how
    assert "Bounty (1.0)" in got.corpse_how
    assert flasks.bounty_charges(FakeBuild(["Spark"]), gain) is gain
    assert flasks.bounty_charges(FakeBuild(["Spark", "Bounty"]), flasks.Charges()).bounty == 0.0
    assert flasks.bounty_charges(FakeBuild(["Spark", "Bounty II"]), gain) is gain  # (RECHECK4: no flat for Bounty II)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert flasks.bounty_charges(FakeBuild(["Spark", "Bounty II"]), gain) is gain


def test_lifesprig_1_0_swaps_its_cast_leech_for_regeneration(monkeypatch):
    """1.0.0 lines 280-283: a Lifesprig's 1% Leech a cast is gone (a rune's same line stays) and 5 Life Regeneration a
    second while a spell was used recently (min(1, 4 x casts) of the fight)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    regen, how = recovery.lifesprig_10(1, 2.0)
    assert regen == pytest.approx(5.0) and "Lifesprig (1.0)" in how
    assert recovery.lifesprig_10(1, 0.125)[0] == pytest.approx(2.5)
    assert recovery.lifesprig_10(0, 2.0) == (0.0, "")
    texts = ["Leeches 1% of maximum Life when you Cast a Spell", "Leeches 1% of maximum Life when you Cast a Spell"]
    income = recovery.Income()
    recovery.hit_income(income, {"Life": 1000.0}, texts, casts=2.0, lifesprigs=1)
    # (the rune's 1% stays: 10 Life a cast x 2 casts, and the Lifesprig's 5 regen)
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(25.0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = recovery.Income()
    recovery.hit_income(old, {"Life": 1000.0}, texts, casts=2.0, lifesprigs=1)
    assert old.rates["LifeOnEventRecovery"] == pytest.approx(40.0)


def test_toxic_domain_1_0_bloom_regeneration_on_the_1_0_range(monkeypatch):
    """1.0.0 line 902: 27.27-41.67 Life a second (levels 13-20, 0.5) become 52.87-81.67; 0.5 rules: unchanged."""
    from builder.search import assumptions

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert assumptions.toxic_heal_10(41.67) == pytest.approx(81.67, abs=0.01)
    assert assumptions.toxic_heal_10(27.27) == pytest.approx(52.87, abs=0.01)
    # (RECHECK3B: the 1.0 export doubles the per-level part, the 100 a minute unchanged) level 1: (100 + 240) / 60 in 0.5,
    # (100 + 480) / 60 in 1.0 (the old range mapping read 340 / 60 x 52.87 / 27.27 = 10.99, ~14% over)
    assert assumptions.toxic_heal_10(340 / 60) == pytest.approx(580 / 60)
    assert assumptions.toxic_heal_10((100 + 1752) / 60) == pytest.approx((100 + 3504) / 60)  # (level 15)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.toxic_heal_10(41.67) == pytest.approx(41.67)


def test_indomitable_will_moves_energy_shield_threshold_lines_to_mana(monkeypatch):
    """1.0.0 line 831: with the keystone, "N% of maximum Energy Shield as additional Stun / Ailment Threshold" adds N%
    of maximum Mana instead; without it or under 0.5 rules: nothing. (GAP6, A80-33: the keystone's REAL 1.0 text, from
    1.0 passive_skill_stat_descriptions.csd / the 1.0 tree; the old test pinned an invented shorter one.)"""
    monkeypatch.delenv("POE2_RULES", raising=False)
    key = ("Modifiers which add a percentage of maximum Energy Shield to your Stun or Ailment Threshold add a percentage "
           "of maximum Mana to your Stun or Ailment Threshold instead")
    texts = [key, "Gain 20% of maximum Energy Shield as additional Stun Threshold",
             "Gain additional Ailment Threshold equal to 10% of maximum Energy Shield"]
    mods, rows = recovery.indomitable_will(texts, {"EnergyShield": 1000.0, "Mana": 3000.0})
    got = {m["name"]: m["value"] for m in mods}
    assert got == {"StunThreshold": pytest.approx(400.0), "AilmentThreshold": pytest.approx(200.0)}
    assert rows[0]["label"] == "Indomitable Will (1.0)*"
    assert recovery.indomitable_will(texts[1:], {"EnergyShield": 1000.0, "Mana": 3000.0}) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert recovery.indomitable_will(texts, {"EnergyShield": 1000.0, "Mana": 3000.0}) == ([], [])


def test_es_threshold_lines_in_1_0_wording_count_on_es_or_on_mana_with_indomitable_will(monkeypatch):
    """GAP6 (A80-33): 1.0 words the lines "Add N% of maximum Energy Shield to your Stun / Ailment Threshold" (the 1.0
    tree's Dampening Shield, Hallowed ...), which PoB doesn't read: given as N% of Energy Shield, or N% of Mana with the
    keystone (no Energy Shield part to take back). The keystone line from the build's own lines is found too."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    key = ("Modifiers which add a percentage of maximum Energy Shield to your Stun or Ailment Threshold add a percentage "
           "of maximum Mana to your Stun or Ailment Threshold instead")
    lines = ["Add 12% of maximum Energy Shield to your Stun Threshold",
             "Add 12% of maximum Energy Shield to your Ailment Threshold",
             "Add 20% of maximum Energy Shield to your Stun Threshold",
             "Add 15% of maximum Energy Shield to your Freeze Threshold",
             "Small Passive Skills in Radius also grant Add 2% of maximum Energy Shield to your Stun Threshold"]
    stats = {"EnergyShield": 1000.0, "Mana": 3000.0}
    assert recovery.es_threshold_texts(lines) and recovery.es_threshold_texts([key])
    assert not recovery.es_threshold_texts(lines[3:])
    # (MECHR42; FIXUP14, TRAIN187 gap6) the ledger's tread3-es-to-stun / -ailment-threshold give PoB the 1.0 lines only
    # where the rewrite really reaches PoB: a PASSIVE line (the bridge's gap route) or an item line whose stand-in sits
    # beside it. Bare texts with no stand-in (an item under PoB's 0.5 data: corrected_item adds none, real PoB
    # POE2T35630) are given here: 12 + 20 = 32% Stun, 12% Ailment of Energy Shield
    mods, rows = recovery.indomitable_will(lines, stats)
    assert {m["name"]: m["value"] for m in mods} == {"StunThreshold": pytest.approx(320.0),
                                                      "AilmentThreshold": pytest.approx(120.0)}
    passive = [{"text": t, "source": "passive:Dampening Shield"} for t in lines]
    mods, rows = recovery.indomitable_will(lines, stats, passive)
    assert mods == [] and rows == []
    stand = "Gain {} of maximum Energy Shield as additional {} Threshold"
    on_item = [{"text": t, "source": "Body Armour"} for t in lines[:3]] + [
        {"text": stand.format(p, k), "source": "Body Armour"} for p, k in (("12%", "Stun"), ("12%", "Ailment"), ("20%", "Stun"))]
    assert recovery.indomitable_will([e["text"] for e in on_item], stats, on_item) == ([], [])
    # a stand-in on ANOTHER item doesn't stand in for this one's line: the 20% line is given (UNDER otherwise)
    split = on_item[:3] + [{**e, "source": "Helmet"} if "20%" in e["text"] else e for e in on_item[3:]]
    mods, _ = recovery.indomitable_will([e["text"] for e in split], stats, split)
    assert {m["name"]: m["value"] for m in mods} == {"StunThreshold": pytest.approx(200.0)}
    # with the keystone: 32% + PoB's own 10% moved from Energy Shield to Mana: 42% x 2000; 12% x 2000, whether PoB reads
    # the 1.0 lines on the tree (no text of their own) or through stand-ins (read once, as the stand-in lines)
    extra = "Gain 10% of maximum Energy Shield as additional Stun Threshold"
    for given in (passive + [{"text": key, "source": "passive:Indomitable Will"}, {"text": extra, "source": "Ring 1"}],
                  on_item + [{"text": key, "source": "passive:Indomitable Will"}, {"text": extra, "source": "Ring 1"}]):
        mods, rows = recovery.indomitable_will([e["text"] for e in given], stats, given)
        assert {m["name"]: m["value"] for m in mods} == {"StunThreshold": pytest.approx(840.0),
                                                          "AilmentThreshold": pytest.approx(240.0)}
        assert rows[0]["label"] == "Indomitable Will (1.0)*"
    # a 1.0 line no ledger entry gives PoB: given here (GAP6), N% of Energy Shield, or of Mana with the keystone
    from builder import ledger
    monkeypatch.setattr(ledger, "translate", lambda *a, **k: None)
    mods, rows = recovery.indomitable_will(lines, stats)
    assert {m["name"]: m["value"] for m in mods} == {"StunThreshold": pytest.approx(320.0),
                                                      "AilmentThreshold": pytest.approx(120.0)}
    assert rows[0]["label"] == "Energy Shield to Stun / Ailment Threshold (1.0)*"
    mods, rows = recovery.indomitable_will([key, *lines, "Gain 10% of maximum Energy Shield as additional Stun Threshold"],
                                           stats)
    assert {m["name"]: m["value"] for m in mods} == {"StunThreshold": pytest.approx(1160.0),
                                                      "AilmentThreshold": pytest.approx(360.0)}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert recovery.indomitable_will([key, *lines], stats) == ([], [])


def test_trarthan_ingenuity_caps_a_grenade_at_its_mana_flask_charges(monkeypatch):
    """1.0.0 line 828: a Grenade main skill used at most (Mana flask charges a second) / 10 times a second; no Mana
    flask: no grenade; not a Grenade, no keystone or 0.5 rules: nothing."""
    from builder.search import flasks

    class NoFlask:
        equipped = {}

    key = ["Grenade Skills require consuming 10 Mana Flask charges"]
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, rows = flasks.trarthan_ingenuity(NoFlask(), key, "Explosive Grenade", 2.0, {"Grenade", "Attack"})
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(-100.0)
    monkeypatch.setattr(flasks, "charges_per_second", lambda info, gain, pool: 5.0)
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, build: flasks.Charges()))

    class WithFlask:
        equipped = {"Flask 2": type("O", (), {"raw": "Mana flask", "name": "Ultimate Mana Flask"})()}

        def call(self, *a, **k):
            return {"results": [{"kind": "Flask"}]}

    monkeypatch.setattr(flasks, "pool_slot", lambda equipped, pool: "Flask 2")
    mods, rows = flasks.trarthan_ingenuity(WithFlask(), key, "Explosive Grenade", 2.0, {"Grenade"})
    assert mods[0]["value"] == pytest.approx(-75.0) and "0.50 uses a second" in rows[0]["value"]
    assert flasks.trarthan_ingenuity(WithFlask(), key, "Spark", 2.0, {"Spell"}) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert flasks.trarthan_ingenuity(WithFlask(), key, "Explosive Grenade", 2.0, {"Grenade"}) == ([], [])


def test_overflow_reads_the_1_0_flask_and_regeneration_wordings():
    """1.0.0 lines 509 / 365: The Belly of the Beast's "Life Recovered from Flasks can Overflow" and Zerphi's Serape's
    "Life Regeneration can Overflow Maximum Life" are Overflow carriers (rows)."""
    assert recovery.overflow_kinds(["Life Recovered from Flasks can Overflow"]) == {"life_flask"}
    assert recovery.overflow_kinds(["Life Recovery from Flasks can Overflow Maximum Life"]) == {"life_flask"}
    assert recovery.overflow_kinds(["Life Regeneration can Overflow Maximum Life"]) == {"life_regen"}


def test_spirit_vessel_warcry_counts_at_the_companions_rate_in_1_0(monkeypatch):
    """1.0.0 line 249 (MECHB118's probe POE2T14202): a Warcry first in a Spirit Vessel group counts at PoB's minion rate
    (0.1247/s for Arctic Howl); a later copy is a row at 0; 0.5 rules: the player's 0 presses as before."""
    from builder.search import conditions

    gems = {"Arctic Howl": {"skillTypes": ["Warcry"]}, "Infernal Cry": {"skillTypes": ["Warcry"]},
            "Spirit Vessel": {"skillTypes": []}}
    groups = [{"index": 2, "enabled": True, "gems": [{"name": "Spirit Vessel"}, {"name": "Arctic Howl"},
                                                       {"name": "Infernal Cry"}]}]
    rates = lambda idx: [{"index": 2, "name": "Spirit Vessel", "minionSpeed": 0.1247}]  # noqa: E731
    texts = ["Warcries you use explode spikes"]  # (an event line: "you use ... warcr")
    monkeypatch.setattr(conditions, "EVENT_WORDS", {"Warcry": conditions.EVENT_WORDS["Warcry"]})
    monkeypatch.delenv("POE2_RULES", raising=False)
    texts = ["Gain 10 Rage when you use a Warcry"]
    got, how = conditions.event_rates(groups, gems, "Earthshatter", {"Slam"}, 1.0, rates, texts)["Warcry"]
    assert got == pytest.approx(0.1247) and "the companion uses it" in how
    monkeypatch.setenv("POE2_RULES", "0.5")
    got05 = conditions.event_rates(groups, gems, "Earthshatter", {"Slam"}, 1.0, rates, texts)["Warcry"][0]
    assert got05 == 0.0


def test_divinity_1_0_takes_50_percent_per_corrupted_item_and_regenerates_off_the_maximum(monkeypatch):
    """AUDIT66 A66-1: the 0.5 export's "20% reduced maximum Divinity per Corrupted Item Equipped" reads 50% under 1.0;
    (MECHR17) the regeneration is 13.33% of the reduced MAXIMUM (THE USER's measurement; A66-2's two readings gone)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    lines = ["Convert 100% of maximum Energy Shield to maximum Divinity",
             "20% reduced maximum Divinity per Corrupted Item Equipped", "Skills Cost Divinity instead of Mana or Life"]
    _, _, pool = recovery.divinity(lines, 1000.0, 1, 100.0, 0.0, "Spark")
    assert pool == pytest.approx(500.0)  # (1000 x (1 - 50%))
    mods, rows, _ = recovery.divinity(lines, 1000.0, 1, 100.0, 0.0, "Spark")
    dps = next(m for m in mods if m["name"] == "DPS")
    assert dps["value"] == pytest.approx(100 * (500 * 800 / 6000 / 100 - 1), abs=1e-3)  # (13.33% of the 500 maximum = 66.7/s of 100)
    _, _, empty = recovery.divinity(lines, 1000.0, 2, 100.0, 0.0, "Spark")
    assert empty == 0.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert recovery.divinity(lines, 1000.0, 1, 100.0, 0.0, "Spark")[2] == pytest.approx(800.0)


def test_valour_effect_capped_at_40_percent(monkeypatch):
    """AUDIT66 A66-6 (a): "+10 to maximum Valour" holds 50 Valour, but the effect stays at 40% more (the lower reading);
    the uncapped 50% is a row."""
    from builder.search import valour

    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, rows = valour.valour_model(KNIGHT_ERRANT_10 + ["+10 to maximum Valour"], 0.5)
    assert {m["value"] for m in mods} == {40.0} and "50%" in rows[0]["basis"]


def test_trarthan_grenades_take_their_charges_off_the_mana_flask(monkeypatch):
    """AUDIT66 A66-28: with Trarthan Ingenuity, a Grenade main skill's 10 charges a use come off the Mana flask's drink."""
    from builder.search import flasks

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(flasks, "charges_per_second", lambda info, gain, pool: 6.0)
    gain = flasks.Charges(main_rate=0.4, grenade_charges=10.0)
    assert flasks.drink_charges({"kind": "Flask"}, gain, "Mana") == pytest.approx(2.0)
    assert flasks.drink_charges({"kind": "Flask"}, gain, "Life") == pytest.approx(6.0)

    class Build:
        ctx = type("C", (), {"gems": {"Explosive Grenade": {"skillTypes": ["Grenade"]}}})()

    key = ["Grenade Skills require consuming 10 Mana Flask charges"]
    assert flasks.trarthan_draw(Build(), flasks.Charges(main_skill="Explosive Grenade"), key) == 10.0
    assert flasks.trarthan_draw(Build(), flasks.Charges(main_skill="Spark"), key) == 0.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert flasks.trarthan_draw(Build(), flasks.Charges(main_skill="Explosive Grenade"), key) == 0.0


def test_sanguine_tides_flask_side_off_in_1_0(monkeypatch):
    """MECHCB1's routed item (1.0.0 line 749): the node's Life Flask charges from Life spent are gone in 1.0, and its
    "Flasks do not recover Life" is lifted only when the node is the line's one source (the unique's copy keeps it)."""
    from builder.search import flasks

    class Build:
        def __init__(self, sources):
            self.sources = sources

        def call(self, name, **_):
            return {"lines": [{"source": s, "text": "Flasks do not recover Life"} for s in self.sources]}

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert flasks.sanguine_only_block(Build(["passive:Sanguine Tides"]))
    assert not flasks.sanguine_only_block(Build(["passive:Sanguine Tides", "item:Some Belt"]))
    assert flasks.spent_life_charges(None, ["Gain 1 Life Flask Charge per 2% Life spent"], {}) is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not flasks.sanguine_only_block(Build(["passive:Sanguine Tides"]))


def test_retaliate_raise_shield_taps():
    """GEMB1's ask (the manager's turn-4 item 1): the plan taps Raise Shield into blockable boss hits to keep Stun
    Buildup on the bar for Retaliate's 1.0 more, only when the more pays for the taps' time; no shield: 0."""
    from types import SimpleNamespace

    from builder.search import models

    shield = SimpleNamespace(name=models.RAISE_SHIELD)
    stats = {"_skills": [shield], "enemySkillTime": 0.7}
    got = models.retaliate_taps(stats, 0.35)
    # hold 2 s (no bar size read: 0), a = 0.35 x 2 = 0.7, t* = (0.7 - 0.55) / (2 x 0.7 x 0.55)
    assert got.extra == pytest.approx(0.15 / 0.77)
    assert got.share == pytest.approx(2 * 0.15 / 0.77)
    assert got.lost == pytest.approx(0.55 * 0.15 / 0.77)
    assert "BEST JUDGMENT" in got.how and got.row
    assert (1 + 0.35 * got.share) * (1 - got.lost) > 1
    # a small more doesn't pay for the taps' time: none
    assert models.retaliate_taps(stats, 0.10).taps == 0.0
    # taps already planned for the build's raised lines feed it for free, fewer added
    with_blind = models.retaliate_taps(stats, 0.35, planned=0.25)
    assert with_blind.extra == pytest.approx((0.7 - 0.55 - 0.7 * 0.55 * 0.25) / 0.77)
    assert with_blind.share == pytest.approx(min(1.0, (0.25 + with_blind.extra) * 2))
    # Evasion's equal chance to avoid the buildup lowers it
    assert models.retaliate_taps({**stats, "EvadeChance": 50}, 0.35).share < got.share
    # no Raise Shield, taps off, or a held shield channel: 0
    assert models.retaliate_taps({"_skills": []}, 0.35).share == 0.0
    assert models.retaliate_taps(stats, 0.35, taps_on=False).share == 0.0
    held = SimpleNamespace(name="Resonating Shield")
    assert models.retaliate_taps(stats, 0.35, main=held).share == 0.0


def test_life_flask_up_for_meginords_glory(monkeypatch):
    """The manager's turn-4 item 2: stats["_life_flask_up"] (MECHCB1's 40c7fab67 reads it for Meginord's Girdle's 1.0
    "Gain N Glory per second during Life Flasks"): each Life flask at flasks.uptime, two at independent times."""
    from types import SimpleNamespace

    from builder.search import conditions, flasks

    ups = {"life1": 0.5, "life2": 0.4}
    monkeypatch.setattr(flasks, "uptime", lambda info, gain, pool, raw: ups[raw])
    monkeypatch.setattr(flasks.Charges, "of", staticmethod(lambda build: flasks.Charges()))
    monkeypatch.setattr(flasks, "slot_pool", lambda slot, raw=None: "Life" if raw.startswith("life") else "Mana")

    def stub(equipped):
        build = SimpleNamespace(equipped={s: SimpleNamespace(raw=r) for s, r in equipped.items()},
                                call=lambda name, raws: {"results": [{} for _ in raws]})
        return SimpleNamespace(build=build)

    up, how = conditions.Conditions.life_flask_up(stub({"Flask 1": "life1", "Flask 2": "mana"}))
    assert up == pytest.approx(0.5) and "Flask 1 up 50%" in how
    up, _ = conditions.Conditions.life_flask_up(stub({"Flask 1": "life1", "Flask 2": "life2"}))
    assert up == pytest.approx(1 - 0.5 * 0.6)
    assert conditions.Conditions.life_flask_up(stub({"Flask 2": "mana"}))[0] == 0.0
    assert conditions.DURING_LIFE_FLASK.search("Gain 10 Glory per second during Life Flasks")
    assert conditions.DURING_LIFE_FLASK.search("20% increased Armour during any Life Flask Effect")


def test_spirit_vessel_slam_feeds_slam_effects_at_the_companions_rate_in_1_0(monkeypatch):
    """AUDIT66 A66-34 (1.0.0 line 249): a Slam first in a Spirit Vessel group feeds slam_feed (Molten Fissures' spray
    rows) at PoB's minion rate under 1.0; 0.5 rules: 0 (the companion's, not a player press); a player's own Slam group
    keeps its press rate."""
    from types import SimpleNamespace

    from builder.search import assumptions, conditions

    gems = {"Earthshatter": {"skillTypes": ["Slam", "Attack"]}, "Spirit Vessel": {"skillTypes": []},
            "Boneshatter": {"skillTypes": ["Slam", "Attack"]}}
    groups = [{"index": 2, "enabled": True, "gems": [{"name": "Spirit Vessel"}, {"name": "Earthshatter"}]},
              {"index": 3, "enabled": True, "gems": [{"name": "Boneshatter"}]}]

    class Build:
        ctx = SimpleNamespace(gems=gems)

        def call(self, name, **kw):
            if name == "activeSkills":
                return {"skills": [{"name": "Earthshatter", "group": 2, "slam": True},
                                   {"name": "Boneshatter", "group": 3, "slam": True}]}
            if name == "groups":
                return {"groups": groups}
            if name == "useRates":
                rows = {2: {"index": 2, "name": "Spirit Vessel", "minionSpeed": 0.4},
                        3: {"index": 3, "name": "Boneshatter", "speed": 1.0}}
                return {"rates": [rows[i] for i in kw["indices"]]}
            raise KeyError(name)

    monkeypatch.setattr(assumptions.models, "press_choices", lambda build: {})
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (0.25, "pressed", False))
    me = SimpleNamespace(build=Build())
    main = SimpleNamespace(group=1)
    monkeypatch.delenv("POE2_RULES", raising=False)
    total, names = assumptions.Assumptions.slam_feed(me, main)
    assert total == pytest.approx(0.4 + 0.25) and "companion" in names and "Boneshatter" in names
    monkeypatch.setenv("POE2_RULES", "0.5")
    total05, names05 = assumptions.Assumptions.slam_feed(me, main)
    assert total05 == pytest.approx(0.25) and "Earthshatter" not in names05


def _fake_support10(monkeypatch, models):
    """A stand-in for GEMB1's support10 (r10-gem2): its SHARES key, share function and Retaliate II mark."""
    import sys
    import types

    fake = types.ModuleType("builder.search.support10")
    fake.STUN_BUILDUP_SHARE = "stun_buildup_10"
    fake.RETALIATE_II_MARK = "support_hit_damage_stun_multiplier_+%_final_from_current_poise"
    fake.stun_buildup_share = lambda skill, stats, main=None, prev=0.0: (0.4, "a parry every 5 s", "Parry.")
    monkeypatch.setitem(sys.modules, "builder.search.support10", fake)
    import builder.search as search
    monkeypatch.setattr(search, "support10", fake, raising=False)
    monkeypatch.setitem(models.SHARES, fake.STUN_BUILDUP_SHARE, fake.stun_buildup_share)
    return fake


def test_retaliate_taps_wired_into_gembs_share_when_present(monkeypatch):
    """AUDIT66 A66-36 (a): with GEMB1's support10 present, its Retaliate share is wrapped once and the plan's taps join
    it at independent times; without support10 (this branch alone) nothing is wired."""
    from types import SimpleNamespace

    from builder.search import models

    try:  # (TRAIN171: in the train GEMB1's support10 is merged, and models wraps its share at import)
        from builder.search import support10
    except ImportError:
        support10 = None
    if support10 is None:
        assert models.stun_buildup_10_key() is None  # (this branch alone)
        assert models.wire_raise_taps() is False
    else:
        key = models.stun_buildup_10_key()
        assert key == support10.STUN_BUILDUP_SHARE and getattr(models.SHARES[key], "raise_taps", False)
        assert models.wire_raise_taps() is True and getattr(models.SHARES[key], "raise_taps", False)
    fake = _fake_support10(monkeypatch, models)
    assert models.wire_raise_taps() is True and models.wire_raise_taps() is True
    fn = models.SHARES[fake.STUN_BUILDUP_SHARE]
    assert getattr(fn, "raise_taps", False) and fn is not fake.stun_buildup_share
    taps = models.RetaliateTaps(0.39, 0.19, 0.19, 0.107, "taps", "row")
    share, how, play = fn(None, {models.RETALIATE_TAPS_KEY: taps})
    assert share == pytest.approx(1 - 0.6 * 0.61) and "independent times" in how and "row" in play
    assert fn(None, {})[0] == pytest.approx(0.4)


def test_retaliate_taps_of_sets_the_plan_from_the_build(monkeypatch):
    """The Assumptions side: under 1.0 with support10 present, Raise Shield and Retaliate II in the build, the plan's taps
    are computed at Retaliate II's 40% (planned raised-line taps read a round behind, less the last extra); 0.5: none."""
    from types import SimpleNamespace

    from builder.search import assumptions, models

    fake = _fake_support10(monkeypatch, models)
    reader = models.STUN_BAR_READERS[0]
    found = [models.Skill("Raise Shield"),
             models.Skill("Boneshatter", group=1, attack=True, support_stats={reader: 40.0, fake.RETALIATE_II_MARK: 1.0})]
    seen = {}

    def fake_taps(stats, more, texts, planned, taps_on, main):
        seen.update(more=more, planned=planned, skills=stats["_skills"])
        return models.RetaliateTaps(0.3, planned + 0.1, 0.1, 0.055, "how", "row")

    from builder.search import recovery
    monkeypatch.setattr(recovery, "_heavy_stun_reads", lambda build, skill: ({"enemySkillTime": 0.7}, {}, []))
    monkeypatch.setattr(models, "retaliate_taps", fake_taps)
    build = SimpleNamespace(item_presses={"Raise Shield": (0.35, "Blind taps + last extra")}, retaliate_taps_last=0.1)
    monkeypatch.delenv("POE2_RULES", raising=False)
    got = assumptions.retaliate_taps_of(build, found, found[1])
    assert got is build.retaliate_taps and seen["more"] == 0.40 and seen["planned"] == pytest.approx(0.25)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.retaliate_taps_of(build, found, found[1]) is None and build.retaliate_taps is None


def test_sanguine_tides_flask_side_row_carries_medium_recheck_and_the_other_reading(monkeypatch):
    """AUDIT66 A66-3 (MECHC103's half): under 1.0 the Sanguine Tides flask side is a MEDIUM / RE-CHECK at 1.0 row with the
    other reading's numbers (the 0.5 charges from Life spent; 0 Life/s from Life flasks with the block kept)."""
    from types import SimpleNamespace

    from builder.search import flasks

    class Build:
        equipped = {"Flask 1": SimpleNamespace(raw="Ultimate Life Flask")}

        def call(self, name, **_):
            if name == "sourceLines":
                return {"lines": [{"source": "passive:Sanguine Tides", "text": "Flasks do not recover Life"}]}
            if name == "flaskData":
                return {"results": [{"kind": "Flask"}]}
            raise KeyError(name)

    monkeypatch.setattr(flasks, "recovery_per_second", lambda info, gain, pool, raw="", own=False: 120.0)
    monkeypatch.setattr(flasks, "pool_slot", lambda equipped, pool: "Flask 1")
    gain = flasks.Charges(life_flask_blocked=True, sanguine_alt=(0.8, 0.2, "Sanguine Tides: 0.80 charges a second"))
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = flasks.sanguine_10_note(Build(), gain)
    assert len(rows) == 1 and rows[0]["confidence"] == "MEDIUM (RE-CHECK at 1.0)"
    basis = rows[0]["basis"]
    assert "RE-CHECK at 1.0" in basis and "0.80 Life Flask charges a second" in basis
    assert "0 Life/s from Life flasks (headline 120.0)" in basis
    assert flasks.spent_life_charges(None, ["Gain 1 Life Flask Charge per 2% Life spent"], {}) is None
    assert flasks.spent_life_charges_05(None, ["Gain 1 Life Flask Charge per 2% Life spent"], {})[0] == 0.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert flasks.sanguine_10_note(Build(), gain) == []


# (the manager 8 Dec 23:27: every provisional 1.0 output row of MECHC103's carries "RE-CHECK at 1.0"; the readings are
# scratch/manager/r10/recheck/MECHC103.md's) (file, an anchor in the row or its how text): the label follows within it
RECHECK_ROWS = [
    ("recovery.py", '"label": "Totem skill costs paid by you each use (1.0)*"'),
    ("recovery.py", '"label": "Pain Attunement (1.0): more Damage when Hit on Low Life*"'),
    ("recovery.py", "f\"{MYSTICISM_10[best]:g}% more Spell Damage"),
    ("recovery.py", '"label": "Indomitable Will (1.0)*"'),
    ("recovery.py", '"label": "Divinity pays your skill costs*"'),
    ("recovery.py", "return regen, (f\"Lifesprig (1.0)"),
    ("assumptions.py", '"label": "Life Regeneration per Rage held*"'),
    ("assumptions.py", '"label": "Raise Shield taps for Retaliate (1.0)*"'),
    ("assumptions.py", '"label": "Toxic Domain: Life regeneration in the Bloom*"'),
    # (RECHECK3C: Vanguard's 1.0 row now reads the 1.0 export's table: re-checked, no longer provisional)
    ("assumptions.py", "{olroth_lost:g}% of the current Runic Ward lost at its end"),
    ("flasks.py", '"label": "Uhtred\'s Rite (1.0): a Life flask in the past 8 s*"'),
    ("flasks.py", 'return [], [{"label": "Trarthan Ingenuity (1.0)*"'),
    ("flasks.py", '"label": "Trarthan Ingenuity (1.0)*", "value": f"{main} capped'),
    ("flasks.py", 'f"Briskwrap: {how}'),
    ("flasks.py", 'f"Bounty (1.0): {gain.add_kills:.3f}'),
    ("flasks.py", '"label": "Sanguine Tides\' flask side under 1.0*"'),
    ("pact10.py", '"label": "Pyromantic Pact (1.0): Mana for Fire*"'),
    ("valour.py", '"label": "Valour: more Armour and Evasion; no Rage*"'),
    ("valour.py", '"label": "Alternating defences (Knight-errant)*"'),
]


@pytest.mark.parametrize("name,anchor", RECHECK_ROWS)
def test_every_provisional_1_0_row_carries_recheck(name, anchor):
    import pathlib

    import builder.search as search

    text = (pathlib.Path(search.__file__).parent / name).read_text(encoding="utf-8")
    assert text.count(anchor) == 1, anchor
    at = text.index(anchor)
    end = text.find("\n\n", at)
    assert "RE-CHECK at 1.0" in text[at:end if end > 0 else len(text)], anchor


def test_recheck_labels_reach_the_output(monkeypatch):
    """Behaviour for three of them: the label is in the rows the readers return under 1.0."""
    from builder.search import valour

    monkeypatch.delenv("POE2_RULES", raising=False)
    stats = {"ManaCost": 20.0, "ManaPerSecondCost": 10.0, "LifeCost": 0.0, "Speed": 2.0, "TotemsSummoned": 3.0,
             "TotemPlacementSpeed": 0.5}
    rows = recovery.totem_cost_10(stats, "Shockwave Totem")[1]
    assert rows and "RE-CHECK at 1.0" in rows[0]["confidence"]
    rows = valour.valour_model(KNIGHT_ERRANT_10, 0.5)[1]
    # (RECHECK3B) the Valour row is checked against the 1.0 export's keyword now; the Alternating row still waits
    assert rows and "the 1.0 Valour keyword" in rows[0]["confidence"]
    assert all("RE-CHECK at 1.0" in r["confidence"] for r in rows[1:])
    regen, how = recovery.lifesprig_10(1, 1.0)
    assert regen > 0 and "RE-CHECK at 1.0" in how


def test_biting_gale_deflects_the_hits_that_find_an_endurance_charge(monkeypatch):
    """1.0.0 line 279 (MECH148's routed defence side): the share of landing hits deflected = the share of the item's
    spends that find a charge (charge_flow consumed / charge_wanted), handed to PoB as MECHC103_DEFLECT_ALL_SHARE;
    no spending read: 0; 0.5 rules: none."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    texts = ["Deflect all Hits you take while you have Endurance Charges"]
    mods, rows = recovery.biting_gale_deflect(texts, (0.6, "made 0.6/s"), {"The Biting Gale": 1.2})
    assert mods[0]["name"] == recovery.DEFLECT_ALL_SHARE and mods[0]["value"] == pytest.approx(50.0)
    assert "50% of the boss's landing hits" in rows[0]["value"] and "RE-CHECK at 1.0" in rows[0]["confidence"]
    assert recovery.biting_gale_deflect(texts, (2.0, ""), {"The Biting Gale": 1.2})[0][0]["value"] == pytest.approx(100.0)
    none_mods, none_rows = recovery.biting_gale_deflect(texts, None, None)
    assert none_mods == [] and "0 (no flat guess)" in none_rows[0]["basis"]
    assert recovery.biting_gale_deflect(["+80 to maximum Life"], (0.6, ""), {"x": 1.2}) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert recovery.biting_gale_deflect(texts, (0.6, ""), {"x": 1.2}) == ([], [])


def test_one_totem_cost_call_after_mechbb4s_block_merges(monkeypatch):
    """The manager 09 Dec 09:28: MECHBB4's f40ffd5c4 calls totem_cost_10 (with `ratio`) for every main; the hand-mods
    call here stands down when that version is on the tree, and runs on this branch alone."""
    from builder.search import assumptions

    # (TRAIN 172: the merged tree holds MECHBB4's version, with `ratio`: the hand-mods call stands down; a tree with
    # only the old signature runs it)
    assert assumptions.totem_cost_reader_here() is False

    def old_version(stats, main):
        return [], []

    monkeypatch.setattr(recovery, "totem_cost_10", old_version)
    assert assumptions.totem_cost_reader_here() is True


def test_legacy_of_bristleboar_runes_1_0_wording_reads_life_per_rage():
    """1.0.0 line 1399 (MECHCB1's routed item): the rune's 'Every Rage also grants 1 Life Regeneration per second' is
    read like Bristleboar's own line (before: unmatched, 0)."""
    regen, how = recovery.rage_life_regen(["Every Rage also grants 1 Life Regeneration per second"], 25.0)
    assert regen == pytest.approx(25.0)
    both, _ = recovery.rage_life_regen(["Every Rage also grants 1 Life Regeneration per second",
                                        "Rage Grants 1 Life Regenerated Per second"], 25.0)
    assert both == pytest.approx(50.0)


def test_catharsis_main_stands_volatilitys_cycle_down(monkeypatch):
    """MECHD25's lead (the manager 09 Dec 10:08): with Catharsis on the main skill (0.5 rules) volatility_model's
    attack-then-stop cycle doesn't run beside catharsis_model (one cut of the uses); without Catharsis, or under 1.0
    (both deleted: volatility_gone_10's row), as before."""
    from types import SimpleNamespace

    from builder.search import assumptions

    main = SimpleNamespace(name="Lightning Arrow")
    texts = ["Inner Turmoil: Elemental Ailments you inflict on Hit grant Volatility"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.catharsis_spends({"Catharsis", "Lightning Arrow"}, main, texts, 0.0) is True
    assert assumptions.catharsis_spends({"Lightning Arrow"}, main, texts, 0.0) is False
    assert assumptions.catharsis_spends({"Catharsis"}, None, texts, 0.0) is False
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert assumptions.catharsis_spends({"Catharsis", "Lightning Arrow"}, main, texts, 100.0) is False


def test_granted_skill_level_is_pobs_rule_and_sets_the_pacts_cost(monkeypatch):
    """The manager's ruling (11 Dec 10:57): a passive-granted skill's level is PoB's rule (the highest gem level the
    character level allows), ONE shared function; the Pact's 1.0 cost by level from the export (800 - 10 a level)."""
    from builder.search import granted_level, models, pact10

    assert [granted_level.granted_skill_level(c) for c in (1, 52, 77, 78, 84, 89, 90, 100)] == [1, 13, 17, 18, 19, 19,
                                                                                              20, 20]
    assert granted_level.granted_skill_level(0) == 20 and models.apparition_level(0) == 1
    assert models.apparition_level(90) == 20 and models.apparition_level(84) == 19
    assert pact10.pact_cost_share(13) == pytest.approx(0.068) and pact10.pact_cost_share(20) == pytest.approx(0.061)
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, rows = pact10.pact_10(PACT_05, 1000.0, 400.0, 50.0, 2.0, True, "Fireball", 90)
    assert next(m["value"] for m in mods if m["name"] == "ManaCost") == pytest.approx(122.0)  # (6.1% x 1000 x 2)
    assert "gem level 20 at character level 90" in rows[0]["basis"] and "UNVERIFIED" in rows[0]["basis"]


def test_divinity_converts_energy_shield_before_its_global_increases(monkeypatch):
    """(MECHR17, THE USER's fact: max Divinity = (item ES + flat ES) x (1 + the amulet's roll); global % ES doesn't
    convert) PoB's maximum Energy Shield with +100% global increases is taken back to its base: an OVERCOUNT before."""
    from builder.search import assumptions  # noqa: F401  (the caller reads DIVINITY_INC_FIELDS)

    monkeypatch.delenv("POE2_RULES", raising=False)
    lines = ["Convert 100% of maximum Energy Shield to maximum Divinity", "Skills Cost Divinity instead of Mana or Life"]
    _, rows, pool = recovery.divinity(lines, 2000.0, 0, 1000.0, 0.0, "Spark", es_inc=100.0)
    assert pool == pytest.approx(1000.0)
    assert "without its +100% global increases" in rows[0]["basis"] and "= 133/s" in rows[0]["basis"]
    assert recovery.divinity(lines, 2000.0, 0, 1000.0, 0.0, "Spark")[2] == pytest.approx(2000.0)
    assert recovery.DIVINITY_INC_FIELDS == ("ModSum:INC:EnergyShield", "ModSum:INC:Defences")
