"""Custom models for mechanics PoB ignores (builder/search/models.py), without an engine."""
from __future__ import annotations

from dataclasses import replace

import math

import pytest

from builder.ledger import model_entry, translate
from builder.search import boss_hits, models
from builder.search.models import Inputs, Skill


@pytest.fixture(autouse=True)
def _old_energy_reading(monkeypatch):
    """(MECHB107) the meta-gem Energy tests here use stand-in stats: the hidden factor k, the base threshold and the
    pre-mitigation damage held at the old reading (tests/test_mechb107_energy_k.py tests them)."""
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)


# (arbiter_default: tests/conftest.py's, MECHD5's; MECHC13 dropped this file's identical copy)


@pytest.fixture
def pob_cadence(monkeypatch):
    """"When hit" benefits at the test's own enemySkillTime (0.7 s if none): these tests check their model at a given
    cadence; since MECHC11 the models read bosses.benefit_skill_time (one hit per boss skill use), tested on its own."""
    from builder.search import bosses
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: float((stats or {}).get("enemySkillTime") or 0.7))


def scaled(mods: list[dict], inputs: dict[str, float], when_on: set[str] = frozenset()) -> dict[str, float]:
    """What PoB would make of model lines: per line text, the product of "more" factors (as a
    percentage) or the sum of "increased" values, for passive model inputs `inputs` and the ledger
    conditions in `when_on`."""
    def holds(mod: dict) -> bool:
        for condition in mod.get("when") or []:
            on = any(v in when_on for v in condition["any"]) if "any" in condition else condition["var"] in when_on
            if on == bool(condition.get("neg")):
                return False
        return True

    totals: dict[str, float] = {}
    for mod in mods:
        if mod["kind"] != "Line" or not holds(mod):
            continue
        value = mod["scale"] * (inputs.get(mod["per"], 0.0) if mod.get("per") else 1.0) + mod.get("base", 0.0)
        if " more " in mod["line"]:
            totals[mod["line"]] = (1 + totals.get(mod["line"], 0.0) / 100) * (1 + value / 100) * 100 - 100
        else:
            totals[mod["line"]] = totals.get(mod["line"], 0.0) + value
    return totals


SPARK = Skill("Spark", group=1, spell=True, cast_time=0.7)
STORM_STATS = {"Mana": 1000, "ManaPerSecondCost": 200, "Speed": 2, "HitChance": 100, "CritChance": 50}


# Elemental Archon ---------------------------------------------------------------------------------


def test_archon_uptime():
    assert models.archon_uptime(0, 0, 0) == pytest.approx(10 / 30)  # 10 s on, 20 s recovery
    assert models.archon_uptime(100, 0, 0) == pytest.approx(20 / 40)  # 100% increased duration
    assert models.archon_uptime(0, 100, 0) == pytest.approx(10 / 20)  # recovery expires twice as fast
    assert models.archon_uptime(0, -30, 0) == pytest.approx(10 / (10 + 20 / 0.7))  # 30% slower
    assert models.archon_uptime(0, 0, 5) == pytest.approx(10 / 35)  # regained 5 s after the recovery
    assert models.archon_uptime(0, 0, 0, no_recovery=True) == 1.0  # Dominion, regained at once
    assert models.archon_uptime(0, -100, 0) == 0.0


def test_more_lines_are_exact_at_the_build_and_follow_the_slope():
    def f(x: dict) -> float:  # 25% more × uptime, like Elemental Archon
        return 25 * models.archon_uptime(x["ArchonDuration"], x["ArchonRecovery"], 0)

    x0 = {"ArchonDuration": 30.0, "ArchonRecovery": 10.0}
    passive = {"ArchonDuration": 20.0, "ArchonRecovery": 10.0}  # the rest comes from items
    mods = models.more_lines("1% more Elemental Damage with Spells", f, x0, passive, ("ArchonDuration", "ArchonRecovery"))
    key = "1% more Elemental Damage with Spells"
    assert scaled(mods, passive)[key] == pytest.approx(f(x0), rel=1e-4)
    # one more Archon Duration passive (+15%): first order, close to the real value
    moved = scaled(mods, {**passive, "ArchonDuration": 35.0})[key]
    assert moved == pytest.approx(f({**x0, "ArchonDuration": 45.0}), rel=0.01)
    assert moved > f(x0)


def test_ledger_turns_archon_lines_into_model_inputs():
    assert translate("Archon recovery period expires 30% slower")[1] == ["mult:ArchonRecovery -30"]
    assert translate("15% increased Archon Buff duration")[1] == ["mult:ArchonDuration 15"]
    assert translate("Gain Elemental Archon after spending 100% of your Maximum Mana")[1] == ["flag:ArchonMana"]
    assert model_entry("Archon Buffs also grant 30% increased Critical Hit Chance").raw["model"] == "archon"
    inputs = models.read_inputs([
        {"source": "passive:Exhaust All Power", "text": "Archon recovery period expires 30% slower"},
        {"source": "passive:Exhaust All Power", "text": "Archon Buffs also grant 30% increased Critical Hit Chance"},
        {"source": "item:Belt", "text": "40% increased Archon Buff duration"},
        {"source": "passive:Archon of the Storm", "text": "Gain Elemental Archon after spending 100% of your Maximum Mana"},
        {"source": "passive:Something", "text": "10% increased Damage"},
    ])
    assert inputs.passive == {"ArchonRecovery": -30.0, "ArchonCritChance": 30.0}
    assert inputs.items == {"ArchonDuration": 40.0}
    assert inputs.flags == {"ArchonMana"} and inputs.total("ArchonDuration") == 40.0


def test_archon_model_counts_the_best_source_averaged_over_the_fight():
    inputs = Inputs(flags={"ArchonMana"})
    mods, notes = models.archon_model(inputs, STORM_STATS, SPARK, {"Spark"})
    # Archon of the Storm: 5 s to spend 1,000 Mana at 200/s, regained a full 5 s after the recovery (the lower bound,
    # MECHC2: Mana spent during the Archon and its recovery not counted; was half, 2.5 s)
    expected = 25 * 10 / (10 + 20 + 5)
    assert scaled(mods, {}, {"ArchonMana"})["1% more Elemental Damage with Spells"] == pytest.approx(expected, rel=1e-3)
    assert notes and notes[0]["confidence"] == "theory" and "Archon of the Storm" in notes[0]["basis"]
    # The other reading, uncounted: the 5 s of spending runs through the 30 s of Archon and recovery, so no wait (10 / 30)
    other = next(n for n in notes if "not counted" in n["label"])
    assert other["value"] == 0 and "up 33% instead of 29%" in other["basis"]
    # Without a source passive no line counts, but allocating one (a what-if) switches its block on
    assert "1% more Elemental Damage with Spells" not in scaled(mods, {}, set())
    # Exhaust All Power in a what-if: its crit grant counts at the Archon's uptime and effect
    crit = scaled(mods, {"ArchonCritChance": 30.0}, {"ArchonMana"})["1% increased Critical Hit Chance"]
    assert crit == pytest.approx(30 * 10 / 35, rel=1e-3)


def test_dominion_trades_effect_for_no_recovery():
    inputs = Inputs(passive={"ArchonEffect": -50.0}, flags={"ArchonInfernal", "ArchonNoRecovery"})
    mods, _ = models.archon_model(inputs, STORM_STATS, SPARK, set())
    value = scaled(mods, {"ArchonEffect": -50.0}, {"ArchonInfernal", "ArchonNoRecovery"})
    # Seething Body (MECHC4): no recovery, but Archon only from High Infernal Flame (65%) to the reset: 35% of each 10 s
    # Flame cycle (2 x 1,000 Mana at 200/s), half effect
    assert value["1% more Elemental Damage with Spells"] == pytest.approx(12.5 * 0.35, rel=1e-3)


def test_seething_body_archon_follows_the_infernal_flame_cycle():
    """MECHC4 (RESEARCH12 18af): Archon from the first cast on High Infernal Flame after the recovery until Flame reaches
    its maximum (2 x maximum Mana, filled by skill costs) and resets; Archon Duration lines don't lengthen it. Before, 10 s
    on and 20 s off whatever the build spent: 33%, an overcount for fast spenders."""
    cycle = 2 * 2000 / 300  # 13.3 s
    share, on, off = models.flame_uptime(cycle, 0.0)
    # the 20 s recovery ends 6.7 s into the second cycle (Flame at 50%): Archon at 65% (8.7 s), until the reset
    assert off == pytest.approx(cycle + 0.65 * cycle) and on == pytest.approx(0.35 * cycle)
    assert share == pytest.approx(0.175, abs=1e-3)
    assert models.flame_uptime(40.0, 0.0)[0] == pytest.approx(0.35)  # slow spender: the recovery ends before High
    assert models.flame_uptime(15.0, 100.0)[2] == pytest.approx(10.0)  # 10 s recovery ends on High: Archon at once
    x = {"ArchonDuration": 100.0, "ArchonRecovery": 0.0, "ArchonEffect": 0.0, "ArchonCritChance": 0.0, "ArchonCritDamage": 0.0}
    assert models.archon_effects(x, 0.0, False, cycle)["uptime"] == pytest.approx(share)  # duration lines don't count
    sources = models.archon_sources({"Mana": 2000, "ManaPerSecondCost": 0}, set())
    assert sources[0].name == "Seething Body" and models.archon_effects(x, sources[0].wait, False, sources[0].flame)["uptime"] == 0


def test_archon_isnt_counted_for_attacks():
    attack = Skill("Ice Shot", group=1, attack=True)
    mods, notes = models.archon_model(Inputs(flags={"ArchonMana"}), STORM_STATS, attack, set())
    assert mods == [] and "not counted" in notes[0]["label"]


def test_archon_costs_spells_their_non_elemental_damage():
    stats = {**STORM_STATS, "ChaosHitAverage": 500, "FireHitAverage": 500}
    mods, _ = models.archon_model(Inputs(flags={"ArchonMana"}), stats, SPARK, set())
    lost = scaled(mods, {}, {"ArchonMana"})["1% more Chaos Damage with Spells"]
    assert lost == pytest.approx(-100 * 10 / 35, rel=1e-3)


# Meta-skill Energy -------------------------------------------------------------------------------


def test_gem_energy_from_level(monkeypatch):
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)  # (MECHB103: the old reading; R90-1 in test_mechb103)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (MECHB105: its own switch now; the old reading)
    # game files: 3% per level above 1 (Elemental Invocation round(3.6%)); no level reported: 20, assumed
    assert models.gem_energy("Thundergod's Wrath", 11) == 30.0
    assert models.gem_energy("Thundergod's Wrath", 20) == models.gem_energy("Thundergod's Wrath", None) == 57.0
    assert models.gem_energy("Cast on Critical", 40) == 117.0
    assert (models.gem_energy("Elemental Invocation", 2), models.gem_energy("Elemental Invocation", 20)) == (4.0, 68.0)
    stats = {"Speed": 2.0, "HitChance": 100}
    slam = Skill("Boneshatter", group=1, attack=True, melee=True)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    mods, notes, _ = models.energy_model(Inputs(), stats, [slam, Skill("Thundergod's Wrath", group=2, energy=True, level=11), comet], slam)
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    assert rate == pytest.approx(2 * 60 * 1.30 / 120, rel=1e-4)  # Mjolner's level-11 Thundergod's Wrath
    assert "30% at level 11" in notes[0]["basis"]
    # Fire Spell on Hit (PoB: Fire Spell on Melee Hit) gains as Thundergod's Wrath (game files)
    mods, _, _ = models.energy_model(Inputs(), stats, [slam, Skill("Fire Spell on Melee Hit", group=2, energy=True, level=11), comet], slam)
    assert next(m["value"] for m in mods if m.get("key") == "triggerRate") == pytest.approx(rate)


def test_energy_rate():
    x = {k: 0.0 for k in models.ENERGY_INPUTS}
    # Cast on Critical: 10 Energy/s, 57% increased at gem level 20, triggers at 70 Energy (Spark, 0.7 s)
    assert models.energy_rate("Cast on Critical", x, 10, 70, False, False) == pytest.approx(10 * 1.57 / 70)
    assert models.energy_rate("Cast on Critical", x, 10, 70, False, True) == pytest.approx(2 * 10 * 1.57 / 70)
    more = {**x, "MetaEnergy": 43.0, "MetaEnergyMore": 35.0, "MetaEnergyCrit": 25.0}
    assert models.energy_rate("Cast on Critical", more, 10, 70, True, False) == pytest.approx(10 * 2.25 * 1.35 / 70)
    assert models.energy_rate("Cast on Critical", more, 10, 70, False, False) == pytest.approx(10 * 2.0 * 1.35 / 70)
    refund = {**x, "EnergyRefund": 25.0}  # a quarter of rounds refund half: 12.5% cheaper
    assert models.energy_rate("Cast on Critical", refund, 10, 70, False, False) == pytest.approx(10 * 1.57 / (70 * 0.875))


def test_cast_on_critical_triggers_from_the_main_skills_crits(monkeypatch):
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)  # (MECHB103: the old reading; R90-1 in test_mechb103)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (MECHB105: its own switch now; the old reading)
    coc = Skill("Cast on Critical", group=2, energy=True)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    stats = {"Speed": 2, "HitChance": 100, "CritChance": 50, "LightningCritAverage": 50000,
             "EnemyAilmentThreshold": 100000}
    mods, notes, groups = models.energy_model(Inputs(), stats, [SPARK, coc, comet], SPARK)
    # 1 crit/s × 20 Power × 50% of the Ailment Threshold = 10 Energy/s, ×1.57, over 120 Energy
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    assert rate == pytest.approx(10 * 1.57 / 120, rel=1e-4)
    assert groups == {2} and "Comet" in notes[0]["label"]
    assert scaled(mods, {})["1% more Damage"] == pytest.approx(-20)  # its spells deal 20% less
    # An Energy passive in a what-if: rate × (1 + 8 / 157)
    moved = scaled(mods, {"MetaEnergy": 8.0})["1% more Damage"]
    assert moved == pytest.approx((0.8 * (1 + 8 / 157) - 1) * 100, rel=1e-3)


def test_spells_share_a_round_and_the_groups_energy_supports_count(monkeypatch):
    """Slice 3: two spells in one meta group trigger once per round each, and a round costs both their Energy. Boundless
    Energy II (45% increased) and Energy Retention (35% chance to refund half: the game files' stats, which PoB doesn't
    read) count for the meta group they support only."""
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)  # (MECHB103: the old reading; R90-1 in test_mechb103)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (MECHB105: its own switch now; the old reading)
    coc = Skill("Cast on Critical", group=2, energy=True)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    spark = Skill("Spark", group=2, spell=True, triggered=True, cast_time=0.7)
    stats = {"Speed": 2, "HitChance": 100, "CritChance": 50, "LightningCritAverage": 50000,
             "EnemyAilmentThreshold": 100000}
    main = Skill("Arc", group=1, spell=True, cast_time=0.8)
    rates = lambda mods: {m["skill"]: m["value"] for m in mods if m.get("key") == "triggerRate"}
    mods, _, _ = models.energy_model(Inputs(), stats, [main, coc, comet, spark], main)
    assert rates(mods) == {"Comet": pytest.approx(10 * 1.57 / 190, rel=1e-4), "Spark": pytest.approx(10 * 1.57 / 190, rel=1e-4)}
    supported = {2: ["Boundless Energy II", "Energy Retention"], 1: ["Boundless Energy I"]}
    mods, notes, _ = models.energy_model(Inputs(), stats, [main, coc, comet, spark], main, supported)
    assert rates(mods)["Comet"] == pytest.approx(10 * 2.02 / (190 * (1 - 0.35 / 2)), rel=1e-4)
    assert "Boundless Energy II, Energy Retention" in notes[0]["basis"] and "Boundless Energy I," not in notes[0]["basis"]
    elsewhere, _, _ = models.energy_model(Inputs(), stats, [main, coc, comet, spark], main, {1: ["Boundless Energy II"]})
    assert rates(elsewhere)["Comet"] == pytest.approx(10 * 1.57 / 190, rel=1e-4)


def test_midnight_zenith_cannot_feed_a_meta_skills_energy():
    """base_skill_cannot_generate_energy (Midnight Zenith, game files; COV2's open stat, MECH47): its use gains a meta
    skill no Energy, so the spells socketed in the meta trigger 0 times."""
    coc = Skill("Cast on Critical", group=2, energy=True)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    stats = {"Speed": 2, "HitChance": 100, "CritChance": 50}
    zenith = Skill("Midnight Zenith", group=1)
    mods, notes, _ = models.energy_model(Inputs(), stats, [zenith, coc, comet], zenith)
    assert next(m["value"] for m in mods if m.get("key") == "triggerRate") == 0.0
    assert "cannot cause Meta Skills" in notes[0]["basis"]


def test_a_skills_own_final_energy_penalty_scales_what_it_feeds_a_meta_skill(monkeypatch):
    """active_skill_energy_generated_+%_final (MECHB4, COVC6): Incinerate's -98 (game files) leaves 2% of the Energy its
    crits earn Cast on Critical; PoB reads nothing of it. A gain that isn't the skill's own use (Cast on Dodge) is kept."""
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)  # (MECHB103: the old reading; R90-1 in test_mechb103)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (MECHB105: its own switch now; the old reading)
    coc = Skill("Cast on Critical", group=2, energy=True)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    stats = {"Speed": 2, "HitChance": 100, "CritChance": 50, "LightningCritAverage": 50000,
             "EnemyAilmentThreshold": 100000}
    incinerate = Skill("Incinerate", group=1, spell=True, cast_time=0.25, energy_final=-98)
    mods, notes, _ = models.energy_model(Inputs(), stats, [incinerate, coc, comet], incinerate)
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    assert rate == pytest.approx(0.02 * 10 * 1.57 / 120, rel=1e-3)
    assert "-98% final Energy" in notes[-1]["basis"] and "UNVERIFIED" in notes[-1]["basis"]
    dodge = Skill("Cast on Dodge", group=2, energy=True)
    plain = models.energy_model(Inputs(), {}, [SPARK, dodge, comet], SPARK)[0]
    penalised = models.energy_model(Inputs(), {}, [replace(SPARK, energy_final=-98), dodge, comet],
                                    replace(SPARK, energy_final=-98))[0]
    assert ([m["value"] for m in plain if m.get("key") == "triggerRate"]
            == [m["value"] for m in penalised if m.get("key") == "triggerRate"])


def test_an_invocation_never_triggers_a_spell_costing_more_than_its_store():
    """Every Invocation stores at most 500 Energy (generic_ongoing_trigger_maximum_energy, game files): a spell costing
    more (over 5 s base cast time) never triggers; the others in the group keep their rate."""
    elemental = Skill("Elemental Invocation", group=2, energy=True)
    slow = Skill("Slow Spell", group=2, spell=True, triggered=True, cast_time=6.0)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    stats = {"Speed": 2, "HitChance": 100, "ShockChanceOnHit": 50}
    mods, notes, _ = models.energy_model(Inputs(), stats, [SPARK, elemental, slow, comet], SPARK)
    rates = {m["skill"]: m["value"] for m in mods if m.get("key") == "triggerRate"}
    assert rates["Slow Spell"] == 0 and rates["Comet"] > 0
    assert any("never triggers" in n["basis"] for n in notes)


def test_energy_capacitor_and_invocated_maximum_energy_raise_an_invocations_store():
    """Energy Capacitor (skill_maximum_energy_+% 80, game files) on the Invocation's own group raises its store to 900, so a
    6 s spell (600 Energy) triggers; on another group it does nothing. "Invocated skills have N% increased Maximum Energy"
    (the InvocationMaxEnergy input) raises every Invocation's store and adds to the support's 80% (MECHB25, GEM4)."""
    elemental = Skill("Elemental Invocation", group=2, energy=True)
    slow = Skill("Slow Spell", group=2, spell=True, triggered=True, cast_time=6.0)
    stats = {"Speed": 2, "HitChance": 100, "ShockChanceOnHit": 50}

    def rate(inputs, supports):
        mods, notes, _ = models.energy_model(inputs, stats, [SPARK, elemental, slow], SPARK, supports)
        return {m["skill"]: m["value"] for m in mods if m.get("key") == "triggerRate"}["Slow Spell"], notes

    assert rate(Inputs(), {})[0] == 0
    on, notes = rate(Inputs(), {2: ["Energy Capacitor"]})
    assert on > 0 and any("store holds 900 Energy (500 base, Energy Capacitor +80%" in n["basis"] for n in notes)
    assert rate(Inputs(), {1: ["Energy Capacitor"]})[0] == 0
    assert models.invocation_max_energy(Inputs(items={"InvocationMaxEnergy": 30.0}), ["Energy Capacitor"])[0] == pytest.approx(1050)
    assert rate(Inputs(items={"InvocationMaxEnergy": 30.0}), {})[0] > 0  # 650 >= 600
    assert rate(Inputs(items={"InvocationMaxEnergy": 15.0}), {})[0] == 0  # 575 < 600
    entry = models.model_entry("Invocated skills have 30% increased Maximum Energy")
    assert entry is not None and entry.translate("Invocated skills have 30% increased Maximum Energy") == ["mult:InvocationMaxEnergy 30"]
    reduced = models.model_entry("Invocated skills have 25% reduced Maximum Energy")
    assert reduced.translate("Invocated skills have 25% reduced Maximum Energy") == ["mult:InvocationMaxEnergy -25"]


def test_an_invocations_store_caps_what_the_presses_release():
    """A34-18 (MECHB26): an Invocation releases at most floor(store / a round's Energy) rounds a press, pressed on its
    0.2 s cooldown or at the search's chosen rate; Energy gained while the store is full is lost. Energy Capacitor then
    moves a build gaining faster than it presses (one 300-Energy round a press at 500, three at 900), and Elemental
    Invocation's quality adds 5 Energy a 1% (GrantedEffectQualityStats)."""
    elemental = Skill("Elemental Invocation", group=2, energy=True, cooldown=0.2)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=3.0)
    stats = {"Speed": 4, "HitChance": 100, "ShockChanceOnHit": 100}

    def rate(supports=None, qualities=None, choices=None):
        mods, notes, _ = models.energy_model(Inputs(), stats, [SPARK, elemental, comet], SPARK, supports, qualities, choices)
        return {m["skill"]: m["value"] for m in mods if m.get("key") == "triggerRate"}["Comet"], notes

    fed, notes = rate()
    assert fed > 0 and fed < 5  # (the 0.2 s cooldown lets 5 presses x 1 round a second through: not capped)
    assert any("presses keep up" in n["basis"] for n in notes)
    slow = fed / 4  # presses a second the search chose: fewer than the build's rounds
    capped, notes = rate(choices={"Elemental Invocation": slow})
    assert capped == pytest.approx(slow, rel=1e-3)
    assert any("of the Energy gained is lost" in n["basis"] for n in notes)
    assert rate({2: ["Energy Capacitor"]}, choices={"Elemental Invocation": slow})[0] == pytest.approx(3 * slow, rel=1e-3)
    # 20% quality: 600 stored, two rounds a press
    assert rate(qualities={2: 20}, choices={"Elemental Invocation": slow})[0] == pytest.approx(2 * slow, rel=1e-3)
    assert models.invocation_max_energy(None, [], "Elemental Invocation", 20)[0] == pytest.approx(600)
    assert models.invocation_max_energy(None, [], "Spellslinger", 20)[0] == pytest.approx(500)
    # a chosen rate faster than the cooldown is held to it; a cooldown recovery raises it
    many = Skill("Elemental Invocation", group=2, energy=True, cooldown=0.2, cooldown_recovery=2.0)
    assert models.invocation_release(elemental, {"EnergyRefund": 0, "InvocationHalfCost": 0}, 300, 500, {"Elemental Invocation": 50})[1] == pytest.approx(5)
    assert models.invocation_release(many, {"EnergyRefund": 0, "InvocationHalfCost": 0}, 300, 500)[0] == pytest.approx(10)


def test_ritual_cadence_triggers_one_round_each_2_seconds_at_half_cost_and_gains_nothing_meanwhile():
    """Ritual Cadence (MECHB27): its three tree lines reach the model through the ledger; a round costs 50% less and comes
    each 2 s while the Invocation triggers, gaining no Energy meanwhile: rounds/s = fed / (1 + 2 x fed), where fed is
    the rate the Energy feeds at the halved cost. The press rate no longer caps it; a spell costing up to twice the store
    can now trigger."""
    keystone = models.read_inputs([{"source": "passive:Ritual Cadence", "text": t} for t in (
        "Invocation Skills instead Trigger Spells every 2 seconds",
        "Invocation Skills cannot gain Energy while Triggering Spells", "Invoked Spells consume 50% less Energy")])
    assert keystone.total("InvocationCadence") == 2 and keystone.total("InvocationLess") == 50
    assert keystone.has("InvocationNoGainTriggering")
    elemental = Skill("Elemental Invocation", group=2, energy=True, cooldown=0.2)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=3.0)
    stats = {"Speed": 4, "HitChance": 100, "ShockChanceOnHit": 100}

    def rate(inputs, skills=(SPARK, elemental, comet), choices=None):
        mods, notes, _ = models.energy_model(inputs, stats, list(skills), SPARK, None, None, choices)
        return {m["skill"]: m["value"] for m in mods if m.get("key") == "triggerRate"}[skills[-1].name], notes

    plain, _ = rate(Inputs())
    fed = 2 * plain  # (the halved cost doubles what the Energy feeds; the presses kept up without the keystone)
    cadenced, notes = rate(keystone)
    assert cadenced == pytest.approx(fed / (1 + 2 * fed), rel=1e-3) and cadenced < 0.5
    assert any("Ritual Cadence" in n["basis"] for n in notes)
    assert any("the user, 14 Nov, in-game experience" in n["basis"] for n in notes)  # (MECHB29: the cadence confirmed)
    # a slow chosen press rate doesn't cap it: one press a cycle
    assert rate(keystone, choices={"Elemental Invocation": plain / 10})[0] == pytest.approx(cadenced, rel=1e-3)
    # without the no-gain line: at most one round each 2 s
    every = Inputs(passive={"InvocationCadence": 2.0, "InvocationLess": 50.0})
    assert rate(every)[0] == pytest.approx(min(fed, 0.5), rel=1e-3)
    assert models.cadence_rate(float("inf"), 2, True) == pytest.approx(0.5)
    # an 8 s spell (800 Energy) never fits the 500 store, but at 50% less (400) it does
    big = Skill("Comet", group=2, spell=True, triggered=True, cast_time=8.0)
    assert rate(Inputs(), (SPARK, elemental, big))[0] == 0
    assert rate(keystone, (SPARK, elemental, big))[0] > 0


def test_unmodeled_metas_count_nothing_rather_than_a_self_cast():
    dodge = Skill("Feral Invocation", group=2, energy=True)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    mods, notes, groups = models.energy_model(Inputs(), {}, [SPARK, dodge, comet], SPARK)
    assert next(m["value"] for m in mods if m.get("key") == "triggerRate") == 0.0
    assert groups == set() and "not counted" in notes[0]["label"]


@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_the_other_metas_gain_energy_from_their_own_events(pob_cadence, monkeypatch):
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)  # (MECHB103: the old reading; R90-1 in test_mechb103)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (MECHB105: its own switch now; the old reading)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    stats = {"Speed": 2, "HitChance": 100, "enemySkillTime": 0.5, "EvadeChance": 20, "EffectiveBlockChance": 50,
             "PhysicalHitAverage": 1000}

    def rate(meta: str, main: Skill) -> float:
        mods, notes, _ = models.energy_model(Inputs(), stats, [main, Skill(meta, group=2, energy=True), comet], main)
        return next(m["value"] for m in mods if m.get("key") == "triggerRate")

    # Cast on Block: 2 boss hits/s, the Arbiter's 13 of 20 blockable (7 red-flash: boss_hits, MECHB6), 80% not evaded, 50%
    # blocked = 0.52 blocks/s x 25 Energy, x1.57, over 120 Energy
    assert rate("Cast on Block", SPARK) == pytest.approx(2 * 0.65 * 0.8 * 0.5 * 25 * 1.57 / 120, rel=1e-3)
    # Thundergod's Wrath: 2 melee hits/s x 3 per Power x 20; nothing from a spell
    slam = Skill("Boneshatter", group=1, attack=True, melee=True)
    assert rate("Thundergod's Wrath", slam) == pytest.approx(2 * 60 * 1.57 / 120, rel=1e-4)
    assert rate("Thundergod's Wrath", SPARK) == 0.0
    # Spellslinger: 2 casts/s of a 0.7 s spell x 0.2 per 10 ms = 14 Energy each
    spark = Skill("Spark", group=1, spell=True, cast_time=0.7)
    assert rate("Spellslinger", spark) == pytest.approx(2 * 14 * 1.57 / 120, rel=1e-4)
    # Cast on Dodge: one roll per 2 s (the user's default) of 4.6 m (the game files) x 2 Energy per metre, x1.57, over 120
    assert rate("Cast on Dodge", slam) == pytest.approx(4.6 * 2 / 2 * 1.57 / 120, rel=1e-4)
    # ... and the build that counts on it loses the 0.75 s each roll takes from its main skill: 37.5% less speed
    mods, notes, _ = models.energy_model(Inputs(), stats, [slam, Skill("Cast on Dodge", group=2, energy=True), comet], slam)
    speed = [m for m in mods if m.get("line") == "1% more Attack and Cast Speed"]
    assert len(speed) == 1 and speed[0]["scale"] == pytest.approx(-37.5) and "Time spent dodge rolling" in notes[-1]["label"]
    mods, _, _ = models.energy_model(Inputs(), stats, [slam, Skill("Cast on Block", group=2, energy=True), comet], slam)
    assert not [m for m in mods if m.get("line") == "1% more Attack and Cast Speed"]  # other builds aren't charged
    # Energy on kills (MECHB9): none against a lone boss, and the guide says why; the boss preset's adds give some
    mods, notes, _ = models.energy_model(Inputs(), stats, [slam, Skill("Reaper's Invocation", group=2, energy=True), comet], slam)
    assert "no enemy dies before the boss" in str(notes)
    adds = {**stats, models.ADD_KILLS_STAT: 0.04}  # (one add per 25 s)
    assert models.energy_gain("Reaper's Invocation", adds, "Boneshatter", slam)[0] == pytest.approx(0.04 * 30)
    assert models.energy_gain("Reaper's Invocation", adds, "Spark", Skill("Spark", spell=True))[0] == 0.0


def test_deprecated_metas_trigger_nothing_and_say_why():
    """Curse on Block, Cast on Melee Stun, Cast on Melee Kill: in the 0.5 gem data, flagged item-granted, but no unique,
    base, rune or passive grants them (the user found no Curse on Block in game, 7 Nov). A PoB code that has one gets no
    triggers from it, and the search can't pick one."""
    from builder.data import GameData

    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    slam = Skill("Boneshatter", group=1, attack=True, melee=True)
    stats = {"Speed": 2, "HitChance": 100, "enemySkillTime": 0.5, "EffectiveBlockChance": 50, "PhysicalHitAverage": 1000}
    for name in models.DEPRECATED:
        assert name not in models.META_GEMS
        mods, notes, _ = models.energy_model(Inputs(), stats, [slam, Skill(name, group=2, energy=True), comet], slam)
        assert next(m["value"] for m in mods if m.get("key") == "triggerRate") == 0.0
        assert "deprecated" in notes[0]["basis"]
    try:
        data = GameData()
    except FileNotFoundError:
        return
    granted = " ".join(str(part) for part in (data._part("uniques"), data._part("bases"), data._part("tree")))
    for name in models.DEPRECATED:
        assert f"Grants Skill: Level (1-20) {name}" not in granted and f"Grants Skill: {name}" not in granted
    for name in ("Cast on Block", "Thundergod's Wrath", "Spellslinger", "Cast on Charm Use"):  # current item sources
        assert f"Grants Skill: Level (1-20) {name}" in granted


# Darkness ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("rules, pool, other", [("1.0", "Nightguard", "Darkness"), ("0.5", "Darkness", "Nightguard")])
def test_the_nights_pool_joins_the_max_hit_pool_once(monkeypatch, rules, pool, other):
    """(FIX3, U616) 1.0 calls Embrace the Darkness's pool Nightguard; its Darkness is what Ambushing Attacks spend, no shield."""
    monkeypatch.setenv("POE2_RULES", rules)
    stats = {pool: 1000, other: 777, "PhysicalMaximumHitTaken": 4000, "PhysicalTotalHitPool": 2000,
             "FireMaximumHitTaken": "inf", "FireTotalHitPool": 2000}
    models.with_darkness(stats)
    assert stats["PhysicalMaximumHitTaken"] == pytest.approx(6000) and stats["PoBPhysicalMaximumHitTaken"] == 4000
    models.with_darkness(stats)  # idempotent
    assert stats["PhysicalMaximumHitTaken"] == pytest.approx(6000)
    assert stats["FireMaximumHitTaken"] == "inf"
    assert models.darkness_note(stats)["confidence"] == "reported" and pool in models.darkness_note(stats)["label"]
    plain = {pool: 0, other: 777, "PhysicalMaximumHitTaken": 4000, "PhysicalTotalHitPool": 2000}
    assert models.with_darkness(dict(plain)) == plain


# Elemental Expression ----------------------------------------------------------------------------


def test_elemental_expression_rate():
    expression = Skill("Elemental Expression", group=3, spell=True, triggered=True, cooldown=0.25)
    melee = Skill("Falling Thunder", group=1, attack=True, melee=True)
    slow = {"Speed": 2, "HitChance": 90, "CritChance": 50}
    assert models.expression_rate(melee, slow, expression)[0] == pytest.approx(0.9)
    fast = {"Speed": 10, "HitChance": 100, "CritChance": 80}
    assert models.expression_rate(melee, fast, expression)[0] == pytest.approx(10 / (3 + 1 / 0.8 - 1))
    # (0.25 s cooldown, one stored use: MECHR67 D74; before 4.0, as if a crit during the cooldown waited for it)
    assert models.expression_rate(SPARK, fast, expression)[0] == 0.0
    mods, notes, groups = models.expression_model([melee, expression], {**slow, "Str": 50, "Dex": 150, "Int": 100}, melee)
    assert groups == {3: 4} and mods[0]["value"] == pytest.approx(0.9)  # Arcing Bolt, from the most Dexterity
    assert "Arcing Bolt" in notes[0]["basis"] and "50%" in notes[0]["basis"]


# Traveller's Wisdom ------------------------------------------------------------------------------


def test_travellers_wisdom_switches_its_condition_on():
    assert translate("Attribute Passive Skills can instead grant 5% increased Damage")[1] == ["flag:TravellersWisdom"]
    assert model_entry("Attribute Passive Skills can instead grant 5% increased Cost Efficiency").raw["model"] == "traveller"
    assert math.isfinite(len(models.MODEL_FIELDS))


def test_lines_a_model_reads_are_shown_as_modeled():
    from builder.search.run import annotate_blind_spots

    found = annotate_blind_spots([
        {"source": "passive: Archon of the Storm", "line": "Gain Elemental Archon after spending 100% of your Maximum Mana"},
        {"source": "Weapon 1: Seeing Stars", "line": "Energy Generation is doubled"},  # read from items too
        {"source": "passive: Somewhere", "line": "A line nothing knows"},
    ])
    assert [f.get("modeled_by") for f in found] == ["archon", "energy", None]
    assert "Elemental Archon" in found[0]["as"][0] and "corrected_by" not in found[2]


# Iron Ward ---------------------------------------------------------------------------------------

WARD_STATS = {models.STORE_CAP: 22886, models.STORE_GAIN: 480}
WARD = Skill("Iron Ward", group=1, cast_time=1.0, level_stats=WARD_STATS)
NOVA = Skill("Iron Ward", group=1, cast_time=1.0, level_stats={**WARD_STATS, models.STORE_AREA: 2})
PINNACLE = {"enemySkillTime": 0.7, "PhysicalEnemyDamage": 979.475, "PhysicalDamageReduction": 50,
            "PhysicalDamageReductionMax": 90, "Armour": 9795, "BasePhysicalDamageReductionWhenHit": 0}


@pytest.mark.usefixtures("pob_cadence")
def test_iron_ward_store_fills_at_the_boss_hit_rate_after_mitigation(arbiter_default):
    store = models.iron_ward_store(WARD, PINNACLE)
    fill = 4.8 * 979.475 * 0.5 / 0.7 * 7 / 24  # 480% of half of each 979 hit, a hit every 0.7 s, 7 of the Arbiter's 24 Physical
    assert store.fill == pytest.approx(fill)
    assert store.uses == pytest.approx(fill / 22886) and not store.use_capped  # released whenever full
    dodgy = models.iron_ward_store(WARD, {**PINNACLE, "EvadeChance": 50, "EffectiveBlockChance": 20})
    land = boss_hits.land_share({"EvadeChance": 50, "EffectiveBlockChance": 20})  # (MECHB6: red-flash hits land)
    assert dodgy.fill == pytest.approx(fill * land, rel=1e-6)  # evaded and blocked hits store nothing
    flooded = models.iron_ward_store(WARD, {**PINNACLE, "PhysicalEnemyDamage": 50000})
    assert flooded.use_capped and flooded.uses == pytest.approx(1.0)  # at most one use per 1 s use time
    assert models.iron_ward_store(WARD, {**PINNACLE, "enemySkillTime": 0}).uses == 0.0


def test_iron_ward_nova_gets_the_full_store_as_base_damage_and_its_use_rate():
    mods, notes = models.iron_ward_model([WARD, NOVA], PINNACLE)
    data = {m["key"]: m["value"] for m in mods if m["kind"] == "SkillData"}
    assert data["PhysicalMin"] == data["PhysicalMax"] == 22886
    uses = models.iron_ward_store(WARD, PINNACLE).uses
    assert data["timeOverride"] == pytest.approx(1 / uses, rel=1e-4)
    area = next(m for m in mods if m["kind"] == "Line" and m["line"] == "1% more Area of Effect")
    assert area["scale"] == 200 and area["skill"] == "Iron Ward"  # 2% per % stored, released full
    assert notes[0]["confidence"] == "theory" and "refills in" in notes[0]["basis"]


def test_iron_ward_lines_let_armour_what_ifs_see_the_faster_store(arbiter_default):
    mods, _ = models.iron_ward_model([WARD, NOVA], PINNACLE)
    by_stat = {m["stat"]: m for m in mods if m.get("stat")}

    def factor(stats: dict) -> float:  # the "more Damage" lines PoB would apply
        product = 1.0
        for stat, mod in by_stat.items():
            product *= 1 + (mod["scale"] * stats[stat] + mod["base"]) / 100
        return product

    assert factor(PINNACLE) == pytest.approx(1.0, rel=1e-4)  # exact at the current build (lines rounded)
    hit, armour = PINNACLE["PhysicalEnemyDamage"], PINNACLE["Armour"]
    more = {**PINNACLE, "Armour": armour + 200}
    exact = (armour + 200) / (armour + 200 + 10 * hit) / (armour / (armour + 10 * hit))
    assert factor(more) == pytest.approx(exact, rel=2e-3)  # novas per second follow the % prevented
    flat = {**PINNACLE, "BasePhysicalDamageReductionWhenHit": 5}
    assert factor(flat) == pytest.approx(55 / 50, rel=1e-4)
    capped = {**PINNACLE, "PhysicalDamageReduction": 90}
    assert not [m for m in models.iron_ward_model([WARD, NOVA], capped)[0] if m.get("stat")]


def test_iron_ward_model_switches_off_through_its_ledger_entry():
    mods, notes = models.iron_ward_model([WARD, NOVA], PINNACLE, enabled=False)
    assert mods == [] and notes[0]["value"] == "not counted" and models.IRON_WARD_ENTRY in notes[0]["basis"]
    assert models.iron_ward_model([SPARK], PINNACLE) == ([], [])
    from builder.ledger import entries
    entry = next(e for e in entries() if e.id == models.IRON_WARD_ENTRY)
    assert entry.raw["model"] == "iron_ward" and entry.raw["test_in_game"] and entry.confidence == "theory"


def effective(mods: list[dict]) -> list[tuple]:
    """(line, value, when) of each model line, its bridge input (models.derived) applied: what PoB counts for the build."""
    values = {m["name"]: m["value"] for m in mods if m["kind"] == "Derived"}
    return [(m["line"], pytest.approx(m["scale"] * values[m["per"]] + m["base"] if "per" in m else m["scale"], rel=1e-3),
             m.get("when")) for m in mods if m["kind"] == "Line"]


def derived_fns(mods: list[dict]) -> dict[str, str]:
    return {m["name"]: m["fn"] for m in mods if m["kind"] == "Derived"}


def test_gem_stats_pob_never_reads_become_scaled_lines():
    tempest = models.Skill("Mana Tempest", level_stats={
        "non_skill_base_all_damage_%_to_gain_as_lightning_with_spells_from_buff": 78,
        "mana_tempest_empowered_spells_split_to_X_additional_targets": 3})
    # regeneration covers the spell and the storm's drain (1% of 2000 + 30% of 100): up all the time
    rich = {"Mana": 2000, "ManaRegenRecovery": 200, "ManaPerSecondCost": 100}
    mods, notes = models.gem_stat_model([models.Skill("Spark"), tempest], stats=rich)
    assert effective(mods) == [("Gain 1% of Damage as Extra Lightning Damage with Spells", 78.0, None)]
    assert derived_fns(mods) == {"UptimeManaTempest": "manaTempest"}  # the bridge works the uptime out again per what-if
    assert len(notes) == 1 and notes[0]["confidence"] == "theory" and "uptime 100%" in notes[0]["basis"] and notes[0]["play"]
    # it can't keep it up: 2000 Mana last 2000/(100 + 50 - 120) = 66.7 s, then 2000/(120 - 100) = 100 s to refill
    mods, notes = models.gem_stat_model([tempest], stats={"Mana": 2000, "ManaRegenRecovery": 120, "ManaPerSecondCost": 100})
    assert effective(mods)[0][1] == pytest.approx(78 * (66.667 + 2) / 166.667, rel=1e-3)  # (+ the 2 s linger, MECHC31)
    # switched off by forbidding the entry, and nothing without the skill or with no Mana
    assert models.gem_stat_model([tempest], {"gem-mana-tempest-lightning"}, rich) == ([], [])
    assert models.gem_stat_model([models.Skill("Spark")], stats=rich) == ([], [])
    assert effective(models.gem_stat_model([tempest], stats={})[0])[0][1] == 0  # no Mana: 0 until a what-if gives some
    assert "Mana Tempest" in models.gem_stat_skills()


def test_a_support_stat_reaches_the_skill_the_support_is_on_and_only_it():
    stat = "support_dual_cascade_aftershocks_attack_speed_+%_final"
    slam = models.Skill("Earthquake", group=1, attack=True, melee=True, support_stats={stat: -15})
    other = models.Skill("Boneshatter", group=2, attack=True, melee=True)  # no Tectonic Slams in its group
    mods, notes = models.gem_stat_model([other, slam])
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [("1% more Attack Speed", -15, "Earthquake")]
    assert len(notes) == 1 and "Tectonic Slams" in notes[0]["basis"] and "on Earthquake" in notes[0]["basis"]
    # a second copy of the skill (another group, same name: PoB's SkillName tag is shared) is counted once
    assert len(models.gem_stat_model([slam, models.Skill("Earthquake", group=3, support_stats={stat: -15})])[0]) == 1
    # nothing without the support, nothing when the entry is forbidden
    assert models.gem_stat_model([other]) == ([], [])
    assert models.gem_stat_model([slam], {"support-tectonic-slams-attack-speed"}) == ([], [])
    # the bridge is asked for the support's stat, and a support's name isn't asked for as an active skill's level stats
    assert stat in models.gem_stat_support_stats() and "Tectonic Slams" not in models.gem_stat_skills()
    # an active skill's own level stat of that id isn't a support's (only supportStats count for support entries)
    assert models.gem_stat_model([models.Skill("Earthquake", level_stats={stat: -15})]) == ([], [])
    assert models.Skill.of({"name": "Earthquake", "supportStats": {stat: -15}}).support_stats == {stat: -15}


def test_fluke_counts_the_middle_of_its_range_on_the_skills_the_meta_triggers():
    lo, hi = "support_randomise_lower_damage_+%_final", "support_randomise_higher_damage_+%_final"
    meta = models.Skill("Cast on Critical", group=4, energy=True, support_stats={lo: -40, hi: 60})
    spells = [models.Skill("Comet", group=4, spell=True, triggered=True),
              models.Skill("Frost Bomb", group=4, spell=True, triggered=True)]
    other = models.Skill("Fireball", group=5, spell=True, triggered=True)  # another group: not the meta's spell
    mods, notes = models.gem_stat_model([meta, *spells, other])
    # one 10% more line (not -20% and +30%, which would multiply to 4%) on each triggered spell, none on the meta
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [
        ("1% more Damage", 10, "Comet"), ("1% more Damage", 10, "Frost Bomb")]
    assert len(notes) == 1 and "Comet, Frost Bomb" in notes[0]["basis"] and notes[0]["confidence"] == "theory"
    # a meta with no spells in its group: nothing
    assert models.gem_stat_model([meta]) == ([], [])


def test_alignment_counts_at_a_match_share_with_its_play_note():
    # one matched attack per max(1 s, 1.4 x 5 m / (3.7 m/s x movement speed)) (MECHB35, R26-37; was a flat 1.5 s)
    stat = "support_called_shots_projectile_damage_+%_final_when_matching_direction"
    bow = models.Skill("Lightning Arrow", group=1, attack=True, support_stats={stat: 40})
    mods, notes = models.gem_stat_model([bow], stats={"Speed": 3.0}, main=bow)
    every = 1.4 * 5 / 3.7
    assert models.alignment_seconds(bow, {})[0] == pytest.approx(every)
    assert models.alignment_seconds(bow, {"MovementSpeedMod": 2.5})[0] == pytest.approx(1.0)  # (the 1 s floor)
    assert models.alignment_seconds(models.Skill("Ice Strike", group=1, attack=True, melee=True), {})[0] == 1.0
    share = (1 / every) / 3.0
    assert [(m["line"], m.get("skill")) for m in mods] == [("1% more Projectile Damage", "Lightning Arrow")]
    assert mods[0]["scale"] == pytest.approx(40 * share, abs=0.01)  # ~x1.09, not x1.40
    assert "step round the boss" in notes[0]["play"] and "Without it" in notes[0]["play"]
    assert "UNVERIFIED" in notes[0]["basis"] and "LOW" in notes[0]["basis"]
    # a slow attacker matches every attack it can: the share stops at 100%
    mods, _ = models.gem_stat_model([bow], stats={"Speed": 0.5}, main=bow)
    assert mods[0]["scale"] == pytest.approx(40)
    # Alignment III's 4 Projectiles at the same share (an average count, as PoB counts chance-based Projectiles)
    three = models.Skill("Lightning Arrow", group=1, attack=True,
                         support_stats={"support_called_shots_additional_projectiles_when_matching_indicated_direction": 4})
    mods, _ = models.gem_stat_model([three], stats={"Speed": 3.0}, main=three)
    assert mods[0]["line"] == "Skills fire an additional Projectile" and mods[0]["scale"] == pytest.approx(4 * share, abs=0.01)


def test_cadence_stacks_from_the_use_rate_and_keeps_below_its_lockout():
    # COVE6: 8% more Attack Speed per use in the past 4 s; 6 uses in 4 s lock the skill for 10 s, so the player paces
    # at 5 uses per 4 s (1.25/s). Stacks n = 4r - 1 at the resulting rate r.
    stats = {"support_measured_speed_attack_speed_+%_final_per_stack": 8, "support_measured_speed_maximum_stacks": 6,
             "support_measured_speed_disabled_ms": 10000}
    axe = models.Skill("Boneshatter", group=1, attack=True, support_stats=stats)
    mods, notes = models.gem_stat_model([axe], stats={"Speed": 1.0}, main=axe)
    assert [(m["line"], m.get("skill")) for m in mods] == [("1% more Attack Speed", "Boneshatter")]
    assert mods[0]["scale"] == pytest.approx(25)  # 1/s rises to the 1.25/s pace (4 stacks would give 1.32)
    # a fast attacker is held to the pace: less, not more (PoB had no lockout: an overcount)
    fast, notes = models.gem_stat_model([axe], stats={"Speed": 2.0}, main=axe)
    assert fast[0]["scale"] == pytest.approx(-37.5) and "10 s locked" in notes[0]["play"]
    # a slow one: r = r0 (0.92 + 0.32 r)
    slow, _ = models.gem_stat_model([axe], stats={"Speed": 0.5}, main=axe)
    r = 0.92 * 0.5 / (1 - 0.32 * 0.5)
    assert slow[0]["scale"] == pytest.approx((r / 0.5 - 1) * 100, abs=0.01)
    # its own line, already in the stats it reads, is taken back out: the same answer again
    again, _ = models.gem_stat_model([axe], stats={"Speed": 1.25}, main=axe, previous=mods)
    assert again[0]["scale"] == pytest.approx(25)
    # a Sustained skill (the game: "will instead gain Attack speed periodically"): no pacing of its hit rate, no lockout
    shield = models.Skill("Resonating Shield", group=1, attack=True, support_stats=stats)
    mods, notes = models.gem_stat_model([shield], stats={"Speed": 4.0}, main=shield)
    # (its "Cannot be Empowered by Warcries" lines, GEM15's warcry_proof_model, aren't Cadence's)
    mods = [m for m in mods if not str(m.get("name", "")).endswith("EmpoweredAttacks")]
    # (MECHD29, R102-24: one stack per Sustain, no lockout: 4 attacks/s holds the 6-stack cap, 48%; was not counted)
    assert [(m["line"], m["scale"]) for m in mods] == [("1% more Attack Speed", 48.0)]
    # not the main skill: no rate, so 0 and a note
    other = models.Skill("Boneshatter", group=2, attack=True, support_stats=stats)
    mods, notes = models.gem_stat_model([other], stats={"Speed": 2.0}, main=axe)
    assert mods == [] and "not the main skill" in notes[0]["basis"]


def test_ailment_supports_count_on_the_boss_conditions_and_cost_parts_wait(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 GEM77: 0.5's 12 a ailment; 1.0's 5 in test_gem77)
    armament = "support_elemental_armament_attack_damage_+%_final_per_elemental_ailment_on_target"
    frost = "support_frostfire_ignite_effect_+%_final_vs_frozen_unique_enemies"
    axe = models.Skill("Boneshatter", group=1, attack=True, support_stats={armament: 12, frost: 25})
    lines = {(m["line"], m["scale"]) for m in models.gem_stat_model([axe])[0]}
    assert ("1% more Magnitude of Ignite against Frozen Enemies", 25) in lines
    for ailment in ("Ignited", "Chilled", "Frozen", "Shocked", "Electrocuted"):  # (KeywordPopups ElementalAilments)
        assert (f"1% more Attack Damage against {ailment} Enemies", 12) in lines
    # the game adds them (1 + 12% x n): with Chill and Shock boxes on, the two lines multiply to 1.24, not 1.12^2
    config = {"conditionEnemyChilled": True, "conditionEnemyShocked": True, "conditionEnemyFrozen": False}
    mods, notes = models.gem_stat_model([axe], config=config)
    each = [m["scale"] for m in mods if "Chilled" in m["line"]][0]
    assert (1 + each / 100) ** 2 == pytest.approx(1.24, rel=1e-4)
    assert {m["scale"] for m in mods if "Attack Damage" in m["line"]} == {each}
    armament_note = next(n for n in notes if n["entry"] == "support-elemental-armament-per-ailment")
    assert "(12)" in armament_note["basis"] and "2 of its conditions are on" in armament_note["basis"]
    all_five = {f"conditionEnemy{a}": True for a in ("Ignited", "Chilled", "Frozen", "Shocked", "Electrocuted")}
    each = [m["scale"] for m in models.gem_stat_model([axe], config=all_five)[0] if "Ignited" in m["line"]
            and "Attack" in m["line"]][0]
    assert (1 + each / 100) ** 5 == pytest.approx(1.6, rel=1e-4)  # (not 1.12^5 = 1.76)
    banner = models.Skill("War Banner", group=1, support_stats={"support_glory_required_+%_final": -50,
                                                                "support_pin_pin_duration_+%_final": 30})
    assert models.gem_stat_model([banner]) == ([], [])  # (read by the Glory and Pin models, not applied here)
    assert models.support_part_scale(banner, "glory_cost")[0] == {"GloryRequiredMorePercent": -50}
    assert models.support_part_scale(banner, "pin_duration")[0] == {"PinDurationMorePercent": 30}
    hex_ = models.Skill("Despair", group=2, spell=True,
                        support_stats={"support_consume_power_charge_to_gain_curse_duration_+%_final": 80})
    assert models.support_part_scale(hex_, "curse_duration")[0] == {"CurseDurationMorePercent": 80}


def test_practical_magic_counts_at_the_main_skills_heavy_stun_share_and_new_parts_wait():
    stats = {"support_stunning_magic_grant_spell_damage_+%_buff_on_heavy_stunning": 40,
             "support_stunning_magic_buff_duration_ms": 8000}
    axe = models.Skill("Boneshatter", group=1, attack=True, support_stats=stats)
    boss = {"HeavyStunBuildupAvg": 10, "Speed": 2, "HitChance": 100, "PhysicalHitAverage": 1000, "CritChance": 0}
    rate = models.heavy_stun_rate(boss)[0]
    mods, notes = models.gem_stat_model([axe], stats=boss, main=axe)
    assert mods[0]["line"] == "1% increased Spell Damage" and "skill" not in mods[0]  # (a buff on you: every Spell)
    assert mods[0]["scale"] == pytest.approx(40 * min(1.0, 8 * rate), rel=1e-4)
    assert models.gem_stat_model([axe], stats={}, main=axe)[0] == []  # (no Heavy Stuns, no buff)
    other = models.Skill("Boneshatter", group=2, attack=True, support_stats=stats)
    mods, notes = models.gem_stat_model([other], stats=boss, main=axe)
    assert mods == [] and "not the main skill" in notes[0]["basis"]
    # Lasting / Persistent Ground and Haemocrystals: parts for the ground and crystal models, no line today
    slam = models.Skill("Earthquake", group=3, attack=True, support_stats={
        "ground_effect_duration_+%": 50, "consume_bleed_to_create_X_haemocrystals": 4,
        "haemocrystals_X_additional_crystals_on_consuming_aggravated_bleed": 2,
        "support_haemocrystals_maximum_allowed_crystals": 20})
    assert models.gem_stat_model([slam]) == ([], [])
    assert models.support_part_scale(slam, "ground_duration")[0] == {"GroundDurationIncPercent": 50}
    assert models.support_part_scale(slam, "haemocrystals")[0] == {
        "HaemocrystalsPerConsume": 4, "HaemocrystalsExtraIfAggravated": 2, "HaemocrystalsMax": 20}


def test_practical_magic_on_a_stunning_attack_beside_the_main_spell_counts_from_its_own_group():
    # A13-3: the stunning attack's own group output (bridge useRates) at the press model's share of its nonstop uses
    stats = {"support_stunning_magic_grant_spell_damage_+%_buff_on_heavy_stunning": 40,
             "support_stunning_magic_buff_duration_ms": 8000}
    spell = models.Skill("Fireball", group=1, spell=True)
    axe = models.Skill("Boneshatter", group=2, attack=True, support_stats=stats)
    assert models.gem_stat_side_groups([spell, axe], spell) == [2]
    assert models.gem_stat_side_groups([spell, axe], axe) == []
    own = {"index": 2, "name": "Boneshatter", "speed": 2, "HeavyStunBuildupAvg": 10, "HitChance": 100,
           "PhysicalHitAverage": 1000, "CritChance": 0, "_press": 0.25}
    nonstop = models.heavy_stun_rate({**own, "Speed": 2})[0]
    mods, notes = models.gem_stat_model([spell, axe], stats={}, main=spell, groups={2: own})
    assert mods[0]["line"] == "1% increased Spell Damage" and "skill" not in mods[0]
    assert mods[0]["scale"] == pytest.approx(40 * min(1.0, 8 * nonstop * 0.25), rel=1e-4)
    assert "Use Boneshatter beside the main skill" in notes[0]["play"]
    # no press rate, or no stun fields from the bridge: not counted, said so
    assert models.gem_stat_model([spell, axe], main=spell, groups={2: {**own, "_press": None}})[0] == []
    mods, notes = models.gem_stat_model([spell, axe], main=spell, groups={2: {"index": 2, "speed": 2, "_press": 0.25}})
    assert mods == [] and "doesn't report its own group's Heavy Stun buildup" in notes[0]["basis"]


def test_upwelling_counts_at_the_share_below_full_mana_from_the_builds_spending():
    stat = "support_minion_damage_spirit_cost_minion_damage_+%_while_missing_mana"
    buff = models.Skill("Some Persistent Buff", group=2, support_stats={stat: 50})
    mods, notes = models.gem_stat_model([buff], stats={"ManaPerSecondCost": 10, "ManaRegenRecovery": 40})
    assert [(m["line"], m.get("skill")) for m in mods] == [("Minions deal 1% increased Damage", None)]
    assert mods[0]["scale"] == pytest.approx(50 * 0.25)
    assert models.gem_stat_model([buff], stats={"ManaPerSecondCost": 60, "ManaRegenRecovery": 40})[0][0]["scale"] == 50
    mods, notes = models.gem_stat_model([buff], stats={"ManaRegenRecovery": 40})
    assert mods == [] and "spends no Mana" in notes[0]["basis"]


def test_penalties_on_uncounted_parts_wait_for_the_model_that_counts_them():
    area, mimic = "support_spell_cascade_area_of_effect_+%_for_cascade", "skill_used_by_fractured_mimic_spell_damage_+%_final"
    offering = "cascadeable_offering_support_offering_casted_spell_damage_+%_final"
    spell = models.Skill("Ice Nova", group=1, spell=True, support_stats={area: -20, mimic: -50})
    bones = models.Skill("Bone Offering", group=2, spell=True, support_stats={offering: -50})
    # nothing today: the Cascades, Mimic casts and spells around Offerings aren't counted, so their penalties cut nothing
    assert models.gem_stat_model([spell, bones]) == ([], [])
    # the model that counts a part gets its multiplier and a note
    scale, notes = models.support_part_scale(spell, "cascade")
    assert scale == {"Area of Effect": pytest.approx(0.8)} and notes[0]["entry"] == "support-spell-cascade-cascade-area"
    assert models.support_part_scale(spell, "mimic")[0] == {"Damage": pytest.approx(0.5)}
    assert models.support_part_scale(bones, "offering")[0] == {"Damage": pytest.approx(0.5)}
    assert models.support_part_scale(bones, "mimic") == ({}, [])  # (the support isn't on it)


def test_spectral_volley_cuts_the_attacks_own_projectiles():
    own, spectral = ("support_spectral_arrows_damage_+%_final_with_non_spectral_projectiles",
                     "support_spectral_arrows_damage_+%_final_with_spectral_projectiles")
    bow = models.Skill("Lightning Arrow", group=1, attack=True, support_stats={own: -60, spectral: 20})
    mods, notes = models.gem_stat_model([bow])
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [("1% more Damage", -60, "Lightning Arrow")]
    assert models.support_part_scale(bow, "spectral")[0] == {"Damage": pytest.approx(1.2)}


def test_echo_and_aftershock_parts_wait_for_their_models():
    # AUDIT6 A6-2 / A6-3: the Echoes and Tectonic Slams' Aftershock are written ready, and move nothing until counted
    cry = models.Skill("Infernal Cry", group=1, support_stats={
        "base_warcry_echo_X_times": 2, "warcry_echo_area_of_effect_+%_final_per_repeat": 100,
        "warcry_echo_delay_ms_from_support": 1300})
    assert models.gem_stat_model([cry]) == ([], [])
    scale, notes = models.support_part_scale(cry, "warcry_echo")
    assert scale == {"WarcryEchoes": 2, "EchoAreaMorePercentPerEcho": 100, "WarcryEchoDelayMs": 1300}
    assert len(notes) == 3 and notes[0]["value"].startswith("2 (WarcryEchoes)")
    slam = models.Skill("Boneshatter", group=1, attack=True, support_stats={
        "number_of_dual_cascade_aftershocks": 1, "aftershock_damage_+%_final_from_support_dual_cascade_aftershocks": -45,
        "aftershock_area_of_effect_+%_final_from_support_dual_cascade_aftershocks": -30})
    assert models.support_part_scale(slam, "tectonic_aftershock")[0] == {
        "TectonicAftershocks": 1, "Damage": pytest.approx(0.55), "Area of Effect": pytest.approx(0.7)}
    crash = models.Skill("Volcanic Fissure", group=1, attack=True, support_stats={
        "number_of_branching_fissures": 2, "branching_fissure_damage_+%_final": -40,
        "branching_fissure_area_of_effect_+%_final": -35})
    assert models.gem_stat_model([crash]) == ([], [])
    assert models.support_part_scale(crash, "branch_fissure")[0] == {
        "BranchingFissures": 2, "Damage": pytest.approx(0.6), "Area of Effect": pytest.approx(0.65)}


def test_slow_potency_counts_as_chill_magnitude_on_its_skill():
    spark = models.Skill("Frostbolt", group=1, spell=True, support_stats={"base_debuff_slow_magnitude_+%": 15})
    mods, notes = models.gem_stat_model([spark])
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [
        ("1% increased Magnitude of Chill you inflict", 15, "Frostbolt")]
    assert notes[0]["entry"] == "support-slow-potency-chill"


def test_long_fuse_counts_on_the_detonating_stat_sets_only():
    fuse = {"support_long_fuse_detonation_damage_+%_final": 35}
    grenade = models.Skill("Explosive Grenade", group=1, attack=True, support_stats=fuse)
    mods, notes = models.gem_stat_model([grenade])
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [("1% more Damage", 35, "Explosive Grenade")]
    assert notes[0]["entry"] == "support-long-fuse-detonation-damage"
    spear = models.Skill("Explosive Spear", group=2, attack=True, support_stats=fuse)
    # (GEM46) the line is tagged to the Explosion set whatever set is calculated: the bridge applies it there only
    mods, notes = models.gem_stat_model([spear])  # (calculated stat set unknown)
    assert [(m["scale"], m["statSets"]) for m in mods] == [(35, ["Explosion"])] and "isn't reported" in notes[0]["basis"]
    spear.stat_set = "Spear"  # (the thrown hit isn't the Detonation: it gets nothing, the tag says so)
    mods, notes = models.gem_stat_model([spear])
    assert [m["statSets"] for m in mods] == [["Explosion"]] and "Spear gets nothing" in notes[0]["basis"]
    spear.stat_set = "Explosion"
    assert [(m["scale"], m["statSets"]) for m in models.gem_stat_model([spear])[0]] == [(35, ["Explosion"])]
    other = models.Skill("Some Unlisted Skill", group=3, support_stats=fuse)
    assert models.gem_stat_model([other])[0] == []
    plain = models.Skill("Grenade", group=4, attack=True, support_stats=fuse)  # the crossbow's default Grenade (AUDIT17 A17-3)
    assert [m["scale"] for m in models.gem_stat_model([plain])[0]] == [35]


def test_steadfast_counts_while_channelling_the_main_skill_only():
    stats = {"support_steadfast_stun_threshold_+%_final_while_channelling": 50,
             "support_steadfast_ailment_threshold_+%_final_while_channelling": 100}
    channel = models.Skill("Incinerate", group=1, spell=True, support_stats=stats)
    mods, notes = models.gem_stat_model([channel], main=channel)
    assert sorted((m["line"], m["scale"], m.get("skill")) for m in mods) == [
        ("1% more Ailment Threshold while Channelling", 100, None), ("1% more Stun Threshold while Channelling", 50, None)]
    main = models.Skill("Lightning Arrow", group=2, attack=True)
    mods, notes = models.gem_stat_model([main, channel], main=main)  # (PoB's Channelling condition follows the main skill)
    assert mods == [] and all("not on the main skill" in n["basis"] for n in notes if "Steadfast" in n["label"])


def test_thrill_of_the_kill_is_fed_by_culled_adds_and_0_against_a_lone_boss(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5's line; 1.0's: tests/test_gemb1.py)
    stats = {"support_thrill_of_the_kill_buff_grant_%_added_lightning_attack_damage": 25,
             "support_thrill_of_the_kill_buff_base_duration_ms": 8000, "support_thrill_of_the_kill_buff_shock_chance_+%": 40}
    attack = models.Skill("Lightning Arrow", group=1, attack=True, support_stats=stats)
    mods, notes = models.gem_stat_model([attack], main=attack, stats={})
    assert mods == [] and all("lone boss" in n["basis"] for n in notes if "Thrill" in n["label"]) and len(notes) == 2
    mods, notes = models.gem_stat_model([attack], main=attack, stats={models.CULLS_STAT: 1 / 25})  # (a cull per 25 s)
    assert sorted((m["line"], round(m["scale"], 6), m.get("skill")) for m in mods) == [
        ("1% increased chance to Shock", 12.8, None), ("Gain 1% of Damage as Extra Lightning Damage with Attacks", 8.0, None)]


def test_crazed_minions_count_from_the_builds_own_minion_kills():
    crazed = {"support_crazed_minions_minion_damage_+%_final_if_revived_recently": 30}
    zombies = models.Skill("Raise Zombie", group=1, support_stats=crazed,
                           summon={"persistent": True, "duration": 0, "limit": 4})
    mods, notes = models.gem_stat_model([zombies], main=zombies, stats={})
    assert mods == [] and "nothing in this build kills" in notes[0]["basis"]  # (no source: 0, no flat guess)
    arsonist = models.Skill(models.ARSONIST, group=2, summon={"persistent": True, "duration": 0, "limit": 1})
    mods, notes = models.gem_stat_model([zombies, arsonist], main=zombies, stats={})
    # (a kill every 3 s over 5 minions, the dead back when their one timer ends (MECHR60): each dies every 5 / deaths s, is
    # down the mean wait, and has the 30% for the first 4 s of the rest)
    deaths = _killed(5, 1 / 3)
    share = 4 / (5 / deaths - _dead_for(5, 1 / 3))
    assert 4 / 15 < share < 1  # (a timer each: 4 of 15 s, the reading before)
    assert [(m["line"], m.get("skill")) for m in mods] == [("Minions deal 1% more Damage", "Raise Zombie")]
    assert mods[0]["scale"] == pytest.approx(30 * share, rel=1e-3)


def test_lockdown_pin_buildup_scales_with_the_boss_distance():
    lock = {"support_lockdown_distance_based_pin_damage_+%_final": 120}
    spear = models.Skill("Spear Throw", group=1, attack=True, support_stats=lock)
    for units, scale in [(20, 120.0), (70, 60.0), (150, None)]:
        mods, notes = models.gem_stat_model([spear], main=spear, stats={}, config={"enemyDistance": units})
        assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == (
            [("1% more Pin Buildup", scale, "Spear Throw")] if scale else [])
    mods, _ = models.gem_stat_model([spear], main=spear, stats={})  # (no distance set: ranged 5 m, 70%)
    assert [m["scale"] for m in mods] == [pytest.approx(84.0)]


def test_support_entries_list_every_stat_their_match_takes():
    from builder.ledger import gem_stat_entries

    for entry in gem_stat_entries():
        if entry.raw.get("support") and entry.replace:
            ids = entry.raw.get("support_stats") or []
            assert ids and all(entry.pattern.search(stat) for stat in ids), entry.id


def test_mana_tempest_empowers_only_mana_costing_spells_and_life_spent_drains_it():
    """MECHC3 (RESEARCH3, mana-tempest-lunar-blessing.md): "Empowers your Mana-costing Spells", so a main skill that costs no
    Mana gets 0; "30% of Mana and Life spent while in the storm" is added to its drain."""
    tempest = models.Skill("Mana Tempest", level_stats={"mana_tempest_mana_cost_%_to_add_to_cost_per_second": 30})
    up, why, _ = models.mana_tempest_uptime(tempest, {"Mana": 2000, "ManaRegenRecovery": 500, "ManaPerSecondCost": 0})
    assert up == 0.0 and "costs no Mana" in why
    mana_only = {"Mana": 2000, "ManaRegenRecovery": 120, "ManaPerSecondCost": 100}
    up_mana = models.mana_tempest_uptime(tempest, mana_only)[0]
    up_life, why, _ = models.mana_tempest_uptime(tempest, {**mana_only, "LifePerSecondCost": 100})
    # drain 20 + 30% of (100 + 100) = 80: 2000 Mana last 2000 / (100 + 80 - 120) = 33.3 s; refill 100 s
    assert up_life == pytest.approx((33.333 + 2) / 133.333, rel=1e-3) and up_life < up_mana and "100 Life" in why
    # MECHC31 (RESEARCH26 R26-6): the linger from the gem's stat, its quality in it (20%: 4 s); without it 2 s
    quality = models.Skill("Mana Tempest", level_stats={"mana_tempest_mana_cost_%_to_add_to_cost_per_second": 30,
                                                        "mana_tempest_effects_linger_X_ms": 4000})
    up_q, why_q, _ = models.mana_tempest_uptime(quality, {**mana_only, "LifePerSecondCost": 100})
    assert up_q == pytest.approx((33.333 + 4) / 133.333, rel=1e-3) and "25% without it" in why_q
    assert models.UPTIME_INPUTS["mana_tempest"](quality)[1]["linger"] == 4.0


def test_lunar_blessing_uptime_from_rage_and_cooldown():
    skill = models.Skill("Lunar Blessing", cooldown=22.0, cooldown_recovery=1.0,
                         level_stats={"base_skill_effect_duration": 5000, "skill_lunar_blessing_extend_buff_by_X_ms_per_rage": 200})
    up, why, play = models.lunar_blessing_uptime(skill, {"MaximumRage": 30})
    assert up == pytest.approx(11 / 22) and "30 Rage" in why and play
    assert models.lunar_blessing_uptime(skill, {"MaximumRage": 100})[0] == 1.0  # 25 s outlasts its cooldown


def test_resistance_rings_count_items_by_the_users_rule():
    lines = [{"source": "item:Ring 1", "text": "+7% to Cold and Lightning Resistances per Equipped Item with a Fire Resistance Modifier"},
             {"source": "item:Helmet", "text": "+30% to Fire Resistance"},
             {"source": "item:Body Armour", "text": "+12% to all Elemental Resistances"},
             {"source": "item:Gloves", "text": "+15% to Fire and Cold Resistances"},
             {"source": "item:Boots", "text": "+14% to Fire Resistance"},  # a socketed rune's line: also an item line of the Boots
             {"source": "item:Belt", "text": "+20% to Cold Resistance"},
             {"source": "item:Amulet", "text": "+5% to Maximum Fire Resistance"},
             {"source": "passive:Somewhere", "text": "+10% to Fire Resistance"}]
    mods, notes = models.resist_rings_model(lines)
    assert effective(mods) == [("+1% to Cold and Lightning Resistances", 28.0, None)]  # 4 items x 7
    assert mods[1] == {"kind": "Derived", "name": "ResistItemsFire", "fn": "resistItems", "value": 4, "args": {"element": "Fire"}}
    assert notes[0]["confidence"] == "verified_by_you" and "Boots" in notes[0]["basis"]
    assert models.resist_rings_model(lines[1:]) == ([], [])
    assert effective(models.resist_rings_model(lines[:1])[0])[0][1] == 0  # no items yet: what-ifs that add one see it


def test_harmony_within_counts_only_while_unreserved_mana_is_above_life():
    passive = models.Inputs(flags={"HarmonyWithin"})
    mods, notes = models.harmony_model(passive, {"ManaUnreserved": 3000, "Life": 2000})
    assert effective(mods) == [("1% of Damage is taken from Mana before Life", 100.0, [{"var": "HarmonyWithin"}])]
    assert notes[0]["confidence"] == "theory" and derived_fns(mods) == {"HarmonyWithin": "harmony"}
    mods, notes = models.harmony_model(passive, {"ManaUnreserved": 1500, "Life": 2000})
    assert effective(mods)[0][1] == 0 and notes[0]["value"] == "not counted"
    assert models.harmony_model(models.Inputs(), {"ManaUnreserved": 3000, "Life": 2000}) == ([], [])


def test_melting_maelstrom_pulses_are_the_mana_you_spend():
    line = {"source": "item:Flask 2", "text": "Every 3 seconds during Effect, deal 100% of Mana spent in those seconds as Chaos Damage to Enemies within 3 metres"}
    dps, notes = models.maelstrom_model([line], {"ManaPerSecondCost": 120})
    assert dps == pytest.approx(120.0) and notes[0]["confidence"] == "theory" and notes[0]["play"]
    assert models.maelstrom_model([line], {"ManaPerSecondCost": 120}, enemy_chaos_resist=25)[0] == pytest.approx(90.0)
    assert models.maelstrom_model([{**line, "source": "passive:X"}], {"ManaPerSecondCost": 120}) == (0.0, [])
    assert models.maelstrom_inputs([line], 120.0) == [{"kind": "Derived", "name": "Maelstrom", "fn": "maelstrom", "value": 12000,
                                                       "args": {"share": 1.0, "chaosResist": 0.0}}]


@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_heavy_stuns_come_from_the_hits_buildup_less_cold_at_the_game_files_threshold():
    """The boss's Heavy Stuns per second from PoB's per-hit buildup (POE2 9 Nov, MECH20): x9.38/12.35 for the game
    files' Arbiter of Ash threshold (the user's boss, 9 Nov), Cold's share taken out (the game's Cold text), +500% threshold for 16.5 s after each stun."""
    phys = {"HeavyStunBuildupAvg": 10.0, "Speed": 2.0, "HitChance": 100, "PhysicalHitAverage": 1000}
    stuns, basis = models.heavy_stun_rate(phys)
    t = 1 / (0.10 * 9.38 / 12.35 * 2.0)  # 6.58 s to fill at the plain threshold; 6t > 16.5 s
    # (MECH80, RESEARCH26 R26-45: no buildup during the Arbiter's 4 s stun; x6 for the 12.5 s left of the window after it)
    assert stuns == pytest.approx(1 / (4 + 12.5 + (1 - 12.5 / (6 * t)) * t)) and "one every 21.0 s" in basis
    fast = {**phys, "HeavyStunBuildupAvg": 50.0}  # 6t = 7.9 s: within the 12.5 s left of the +500% window
    assert models.heavy_stun_rate(fast)[0] == pytest.approx(1 / (4 + 6 / (0.50 * 9.38 / 12.35 * 2.0)))
    # half the weighted hit Cold (Physical counts x1.5): Cold's share builds none
    mixed = {**phys, "PhysicalHitAverage": 1000, "ColdHitAverage": 1500}
    t = 1 / (0.10 * 0.5 * 9.38 / 12.35 * 2.0)
    assert models.heavy_stun_rate(mixed)[0] == pytest.approx(1 / (4 + 12.5 + (1 - 12.5 / (6 * t)) * t))
    # (R26-45's example: a 0.5 s fill: one stun every 4 + 3 s, Heavy Stunned 4 / 7 of the fight, not 100%)
    quick = {**phys, "HeavyStunBuildupAvg": 100 / (0.5 * 2.0 * 9.38 / 12.35)}
    assert models.heavy_stunned_share(quick)[0] == pytest.approx(4 / 7)
    assert models.heavy_stun_rate({**phys, "PhysicalHitAverage": 0, "ColdHitAverage": 1000})[0] == 0
    assert models.heavy_stun_rate({"Speed": 2.0, "HitChance": 100})[0] == 0


@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_guided_hand_boosts_the_attacks_after_a_heavy_stun(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR5: 0.5's Boost; 1.0's in test_mechr1)
    passive = models.Inputs(flags={"GuidedHand"})
    lines = [{"source": "passive:Guided Hand", "text": "Ancestrally Boosted Attacks deal 30% increased Damage"}]
    slam = models.Skill("Boneshatter", attack=True, melee=True)
    stats = {"Speed": 2.0, "HitChance": 100, "PhysicalHitAverage": 1000, "HeavyStunBuildupAvg": 10.0}
    mods, notes = models.guided_hand_model(passive, lines, stats, slam)
    stuns = models.heavy_stun_rate(stats)[0]  # one per 21.0 s against 2 attacks per second (MECH80: 20.3 s before)
    (text, value, when), = effective(mods)
    assert text == "1% increased Attack Damage" and value == 30 * stuns / 2.0 and when == [{"var": "GuidedHand"}]
    assert mods[1]["fn"] == "guidedHand" and mods[1]["value"] == round(stuns / 2.0 * models.UNIT)
    assert "21.0 s" in notes[0]["basis"]
    # no buildup (a Cold attack): nothing boosted
    cold = models.guided_hand_model(passive, lines, {**stats, "PhysicalHitAverage": 0, "ColdHitAverage": 1000}, slam)
    assert effective(cold[0])[0][1] == 0.0
    spell = models.Skill("Spark", spell=True)
    assert models.guided_hand_model(passive, lines, {"Speed": 2.0}, spell) == ([], [])
    assert models.guided_hand_model(models.Inputs(), lines, {"Speed": 2.0}, slam) == ([], [])


def test_the_bridge_works_guided_hands_share_out_as_the_model_does():
    """engine/bridge.lua's DERIVED.guidedHand, run on PoB's LuaJIT alone, against models.guided_hand_model."""
    import re as _re

    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    block = _re.search(r"local HEAVY_STUN_TYPES.*?\nend\n", source, _re.S).group(0)
    passive = models.Inputs(flags={"GuidedHand"})
    lines = [{"source": "passive:Guided Hand", "text": "Ancestrally Boosted Attacks deal 30% increased Damage"}]
    slam = models.Skill("Boneshatter", attack=True, melee=True)
    lua = LuaState(POB_DIR / "runtime")
    try:
        for stats in ({"Speed": 2.0, "HitChance": 90, "PhysicalHitAverage": 1000, "ColdHitAverage": 400,
                       "PhysicalCritAverage": 2500, "CritChance": 20, "HeavyStunBuildupAvg": 10.0},
                      {"Speed": 1.5, "HitChance": 100, "PhysicalHitAverage": 1000, "HeavyStunBuildupAvg": 60.0},
                      {"Speed": 1.5, "HitChance": 100, "ColdHitAverage": 1000, "HeavyStunBuildupAvg": 60.0}):
            derived = models.guided_hand_model(passive, lines, stats, slam)[0][1]
            out = ", ".join(f"{k} = {v}" for k, v in stats.items())
            args = ", ".join(f"{k} = {v!r}" for k, v in derived["args"].items())
            code = ("local DERIVED, DERIVED_UNIT = { }, 1000000\n"
                    "local function num(v) return type(v) == 'number' and v == v and v or 0 end\n"
                    f"{block}return tostring(DERIVED.guidedHand({{ {out} }}, {{ {args} }}))")
            assert int(float(lua.run(code, "guided")[0])) == derived["value"]
    finally:
        lua.close()


def test_sanguine_tides_gain_follows_the_life_spent(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: the 0.5 node; 1.0 reworked it, tests/test_r10_mechc2.py)
    passive = models.Inputs(flags={"SanguineTides"})
    mods, notes = models.sanguine_model(passive, {"Life": 2000, "LifePerSecondCost": 100})  # 5% of Life per second
    assert effective(mods) == [("Gain 1% of Damage as Extra Physical Damage", 12.5, [{"var": "SanguineTides"}])]
    assert derived_fns(mods) == {"SanguineTides": "sanguine"}
    assert effective(models.sanguine_model(passive, {"Life": 2000})[0])[0][1] == 0
    assert models.sanguine_model(models.Inputs(), {"Life": 2000, "LifePerSecondCost": 100}) == ([], [])
    # MECHC3: the buff refreshes, it doesn't stack: at most 40% of the Life Flask's charges (60 charges: 24%)
    mods, notes = models.sanguine_model(passive, {"Life": 2000, "LifePerSecondCost": 400}, 60)  # 20% of Life/s: 50% uncapped
    assert effective(mods)[0][1] == 24.0 and "capped at 24%" in notes[0]["basis"]
    assert effective(models.sanguine_model(passive, {"Life": 2000, "LifePerSecondCost": 100}, 60)[0])[0][1] == 12.5
    mods, notes = models.sanguine_model(passive, {"Life": 2000, "LifePerSecondCost": 100}, 0)
    assert effective(mods)[0][1] == 0 and "no Life Flask" in notes[0]["basis"]


@pytest.mark.usefixtures("pob_cadence")
@pytest.mark.usefixtures("pob_cadence")
def test_deadly_resolve_slashes_once_per_stage_when_the_boss_hits(arbiter_default):
    # (MECHC20: the numbers below are the Arbiter of Ash's at a 0.7 s cadence; it named neither, so it read whatever
    # boss and cadence earlier tests left; the worst case's lowest real boss: tests/test_gain_hits_worst_case.py)
    shield = Skill("Resonating Shield", group=5, attack=True)
    slash = Skill("Deadly Resolve", group=5, attack=True, triggered=True)
    stats = {"enemySkillTime": 0.7, "EvadeChance": 4, "EffectiveBlockChance": 25}
    mods, notes = models.deadly_resolve_model([shield, slash], stats, shield)
    # 1/0.7 x 0.96 x 0.75 = 1.03 hits land per second; a stage per second of channelling caps it at 1
    assert next(m["value"] for m in mods if m["key"] == "triggerRate") == pytest.approx(1.0)
    assert "a stage per second" in notes[0]["basis"]
    # a build that blocks half and evades half: blocked hits count (MECHB34, R26-33), evaded ones don't
    few, few_notes = models.deadly_resolve_model([shield, slash], {"enemySkillTime": 0.7, "EvadeChance": 50,
                                                                   "EffectiveBlockChance": 50}, shield)
    land = boss_hits.land_share({"EvadeChance": 50, "EffectiveBlockChance": 0})  # (MECHB6: red-flash hits land)
    assert next(m["value"] for m in few if m["key"] == "triggerRate") == pytest.approx(land / 0.7, rel=1e-3)
    blocked_out = boss_hits.land_share({"EvadeChance": 50, "EffectiveBlockChance": 50}) / 0.7
    assert "blocked hits count" in few_notes[0]["basis"] and f"if they didn't: {blocked_out:.3f}/s" in few_notes[0]["basis"]
    # not the main skill's group: not channelled through the fight
    other = Skill("Boneshatter", group=1, attack=True, melee=True)
    assert next(m["value"] for m in models.deadly_resolve_model([other, slash], stats, other)[0] if m["key"] == "triggerRate") == 0.0
    # (MECHB47) supporting a skill that isn't channelled (GEM26's sweep: Boneshatter), no stage is ever gained: 0
    off = models.deadly_resolve_model([shield, slash], stats, shield, channelled=False)
    assert next(m["value"] for m in off[0] if m["key"] == "triggerRate") == 0.0 and "Channelling" in off[1][0]["basis"]
    assert models.deadly_resolve_model([shield], stats, shield) == ([], [])


def test_cast_on_critical_reads_an_attacks_crits_from_its_main_hand():
    slam = Skill("Boneshatter", group=1, attack=True, melee=True)
    stats = {"Speed": 2, "HitChance": 100, "CritChance": 50, "MainHand.PhysicalCritAverage": 50000,
             "EnemyAilmentThreshold": 100000}
    gain, basis = models.energy_gain("Cast on Critical", stats, "Boneshatter", slam)
    assert gain == pytest.approx(1 * 20 * 0.5) and "50,000 critical hit" in basis


def test_barrier_invocation_gains_energy_from_the_energy_shield_the_boss_takes(pob_cadence, arbiter_default):
    stats = {"EnergyShield": 3000, "enemySkillTime": 0.5, "EvadeChance": 0, "EffectiveBlockChance": 50,
             "PhysicalTakenHit": 600, "FireTakenHit": 400, "EnergyShieldRegenRecovery": 1500}
    gain, basis = models.energy_gain("Barrier Invocation", stats, "Spark", Skill("Spark", spell=True))
    land = boss_hits.land_share(stats)  # (MECHB6: the Arbiter's red-flash hits can't be blocked)
    hit = 600 * 7 / 24 + 400 * 17 / 24  # (MECHB9: each type at its share of the Arbiter's hits, boss_hits.type_taken)
    assert gain == pytest.approx(2 * land * hit * 0.1) and "1 Energy per 10 lost" in basis
    assert models.energy_gain("Barrier Invocation", {**stats, "EnergyShield": 0}, "Spark")[0] == 0.0
    # Only what comes back between hits can be lost again: 300/s regenerated, a hit every second, recharge never starts
    # (2 s delay) -> 300 per hit. A bare 40 Energy Shield with no recovery gives nothing over a fight.
    slow = {**stats, "EnergyShieldRegenRecovery": 300, "EnergyShieldRecharge": 600, "EnergyShieldRechargeDelay": 2}
    assert models.energy_gain("Barrier Invocation", slow, "Spark")[0] == pytest.approx(300 * 0.1)
    gaps = {**slow, "enemySkillTime": 1.5}  # a hit lands every 1.5 / land s: regenerated + recharged after 2 s
    gap = 1.5 / land  # (up to the average hit, MECHB9)
    assert models.energy_gain("Barrier Invocation", gaps, "Spark")[0] == pytest.approx(
        min(hit, 300 * gap + 600 * max(0.0, gap - 2)) / gap * 0.1)
    bare = {"EnergyShield": 40, "enemySkillTime": 0.7, "EffectiveBlockChance": 25, "PhysicalTakenHit": 500,
            "EnergyShieldRecharge": 50, "EnergyShieldRechargeDelay": 2}
    assert models.energy_gain("Barrier Invocation", bare, "Boneshatter")[0] == 0.0
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    _, notes, _ = models.energy_model(Inputs(), {}, [SPARK, Skill("Cast on Dodge", group=2, energy=True), comet], SPARK)
    assert "4.6 m a roll" in notes[0]["basis"] and "up to you" in notes[0]["basis"]  # the guide says it's play-style


def test_every_meta_gem_in_the_game_files_is_handled_or_says_why():
    """Each Meta gem the game files reach (or can't place yet) has an Energy model or a labelled reason: none is dropped
    silently (MECH1 had worked from a hand-kept list of six)."""
    import json
    from pathlib import Path

    exports = sorted((Path(__file__).resolve().parents[1] / "data").glob("game-*/live.json"))
    if not exports:
        pytest.skip("no game-file export; run `python -m builder.data.gamefiles`")
    gems = json.loads(exports[-1].read_text(encoding="utf-8"))["gems"]
    metas = [n for n, e in gems.items() if e["meta"] and (e["status"] in ("live", "live (inferred)", "unresolved")
                                                          or n in models.DEPRECATED)]
    assert len(metas) >= 25
    tables = (models.META_GEMS, models.NO_ENERGY_ON_A_BOSS, models.NOT_MODELED_YET, models.TOTEM_METAS, models.MIRAGE_METAS,
              models.OTHER_METAS, models.DEPRECATED)
    for name in metas:
        assert sum(name in table for table in tables) == 1, name
        modeled, why = models.meta_handling(name)
        assert modeled or why, name


def test_spell_totems_up_follow_the_charges_the_build_makes(monkeypatch):
    """Slice 5: Spell Totem's main spell. 3 charges per totem, 8 s each (+20% per Endurance Charge), 10% more damage per
    Power Charge, 1/2/3 totems at gem levels 1/14/23 (game files). The totem's hits make no charges (assumed)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHB118: the 0.5 rules' 10% a Power Charge; 1.0's in test_mechb118)
    totem = models.Skill("Spell Totem", group=1)
    fireball = models.Skill("Fireball", group=1, spell=True, cast_time=0.75)
    skills = [totem, fireball]
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PowerChargesMax": 3, "EnduranceChargesMax": 3}
    # a Power Charge every 2 s: 0.5/s x 8 s / 3 = 1.33 totems up; 30% more damage
    mods, notes = models.totem_model(skills, stats, ["Gain a Power Charge every 2 seconds"], {"Spell Totem": 20}, fireball)
    by_line = {m["line"]: m["scale"] for m in mods}
    assert by_line["1% more Attack and Cast Speed"] == pytest.approx(33.333, rel=1e-3)
    assert by_line["1% more Damage"] == pytest.approx(30.0)
    assert notes[0]["value"] == pytest.approx(1.33)
    # charges on your hits don't come from the totem's hits: no totem, no damage
    mods, notes = models.totem_model(skills, stats, ["Gain a Power Charge on Critical Hit"], {"Spell Totem": 20}, fireball)
    assert [(m["line"], m["scale"]) for m in mods] == [("1% more Damage", -100.0)]
    # Endurance Charges: longer totems, no damage; gem level 10 allows one
    mods, _ = models.totem_model(skills, stats, ["Gain an Endurance Charge every second"], {"Spell Totem": 10}, fireball)
    assert mods == []  # 1 up (8 x 1.6 s x 1/s / 3, capped at 1): what PoB counts
    mods, _ = models.totem_model(skills, stats, ["Gain an Endurance Charge every second"], {"Spell Totem": 23}, fireball)
    assert {m["line"]: m["scale"] for m in mods}["1% more Attack and Cast Speed"] == pytest.approx(200.0)
    assert models.totems_allowed(13) == 1 and models.totems_allowed(14) == 2 and models.totems_allowed(22) == 2
    # a spell outside a totem: nothing
    assert models.totem_model([fireball], stats, [], {}, fireball) == ([], [])
    # (MECHB39, MECHC39's find) the totem's own active as the main skill: the socketed spell is read all the same
    texts = ["Gain a Power Charge on Critical Hit"]
    assert models.totem_model(skills, stats, texts, {"Spell Totem": 20}, totem) == \
        models.totem_model(skills, stats, texts, {"Spell Totem": 20}, fireball)
    assert models.totem_model([totem], stats, texts, {"Spell Totem": 20}, totem) == ([], [])  # (no spell socketed)


def test_a_totems_crits_feed_no_meta_energy():
    totem = models.Skill("Spell Totem", group=1)
    fireball = models.Skill("Fireball", group=1, spell=True, cast_time=0.75)
    meta = models.Skill("Cast on Critical", group=2, energy=True)
    comet = models.Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.0)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50}
    inputs = models.read_inputs([])
    mods, notes, groups = models.energy_model(inputs, stats, [totem, fireball, meta, comet], fireball)
    assert not groups and "cast by a totem" in notes[0]["basis"]
    _, _, groups = models.energy_model(inputs, stats, [fireball, meta, comet], fireball)
    assert groups == {2}


def test_a_snipers_mark_adds_damage_to_one_crit_per_mark():
    """Slice 6: PoB keeps every Mark up and unconsumed. Sniper's Mark is consumed by the next crit (6 s cooldown, game
    files), so its extra crit damage lands on one crit per Mark; casting it (0.5 s) takes time from the main skill."""
    mark = models.Skill("Sniper's Mark", group=2, cast_time=0.5, cooldown=6.0)
    bow = models.Skill("Lightning Arrow", group=1, attack=True)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50}  # 1 crit/s
    mods, notes = models.mark_model([bow, mark], stats, bow)
    by_line = {m["line"]: m for m in mods}
    assert by_line["1% more Effect of your Curses"]["scale"] == pytest.approx(100 * (1 / 6 - 1), rel=1e-3)
    assert by_line["1% more Effect of your Curses"]["skill"] == "Sniper's Mark"
    assert by_line["1% more Attack and Cast Speed"]["scale"] == pytest.approx(-100 * 0.5 / 6, rel=1e-3)
    assert notes[0]["value"] == pytest.approx(0.17)
    # MECH32: "Enemies you Mark take X% increased Damage" counts while the boss carries the Mark: applied every 6 s, consumed
    # by the next crit 1 s later, so marked 1/6 of the fight (PoB: always Marked)
    lines = [{"source": "tree:Marked for Sickness", "text": "Enemies you Mark take 20% increased Damage"},
             {"source": "item:Ring", "text": "45% increased Critical Hit Chance against Marked Enemies"}]
    mods, notes = models.mark_model([bow, mark], stats, bow, lines)
    by_line = {m["line"]: m for m in mods}
    assert by_line["Enemies you Mark take 1% increased Damage"]["scale"] == pytest.approx(-20 * 5 / 6, rel=1e-3)
    assert by_line["1% increased Critical Hit Chance against Marked Enemies"]["scale"] == pytest.approx(-45 * 5 / 6, rel=1e-3)
    assert "marked 17% of the fight" in notes[-1]["basis"]
    # a crit every 10 s: every crit finds a Mark
    mods, notes = models.mark_model([bow, mark], dict(stats, CritChance=5), bow)
    assert [m["line"] for m in mods] == ["1% more Attack and Cast Speed"] and notes[0]["value"] == 1.0
    # triggered by Called Shots every 5 s: no time lost, the 6 s cooldown still holds
    triggered = models.Skill("Sniper's Mark", group=2, cast_time=0.5, cooldown=6.0, triggered=True)
    mods, _ = models.mark_model([bow, models.Skill("Called Shots", group=2), triggered], stats, bow)
    assert [m["line"] for m in mods] == ["1% more Effect of your Curses"]


def test_voltaic_and_freezing_marks_buff_after_the_bosss_ailment():
    """The buff (10 s) comes when the marked boss is Electrocuted / Frozen: at models.buildup_rate (PoB's buildup per hit x
    hits/s, the Arbiter of Ash's threshold; it was once per 30 s assumed); never if the main skill can't inflict it."""
    mark = models.Skill("Voltaic Mark", group=2, cast_time=0.5, cooldown=0.5)
    spell = models.Skill("Spark", group=1, spell=True)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "ElectrocuteBuildupAvg": 2}
    every = 1 / models.buildup_rate(stats, "Electrocute")  # (about 47 s: 33 s to fill, x6 for the first 15 s)
    mods, notes = models.mark_model([spell, mark], stats, spell)
    # (MISSING4 U18: PoB scales the buff by BuffEffect; before, the cut went to CurseEffect, which never reached it. The Mark's
    # debuff, more buildup, went at the boss's Marked time, 8 s of every 8. MISSING11 U168: the Mark is cast once an Electrocute
    # now, so the boss carries it 8 s of each `every`, and one cast of 0.5 s an Electrocute is what it takes of your time)
    buff = lambda got: {m["name"]: (m["type"], m["value"], m["skill"]) for m in got if m["kind"] == "Raw"}
    by_line = {m["line"]: m["scale"] for m in mods if "line" in m}
    assert buff(mods) == {"BuffEffect": ("MORE", pytest.approx(100 * (10 / every - 1), rel=1e-3), "Voltaic Mark")}
    assert by_line["1% more Effect of your Curses"] == pytest.approx(100 * (8 / every - 1), rel=1e-3)
    assert by_line["1% more Attack and Cast Speed"] == pytest.approx(-100 * 0.5 / every, rel=1e-3)  # (0.5 / 8 before)
    mods, notes = models.mark_model([spell, mark], dict(stats, ElectrocuteBuildupAvg=0), spell)
    assert buff(mods)["BuffEffect"][1] == pytest.approx(-100)
    assert notes[0]["value"] == 0
    # triggered by Pounce (cooldown 12 s assumed here): marked 8 s of every 12
    pounce = models.Skill("Pounce", group=2, attack=True, cooldown=12.0)
    triggered = models.Skill("Freezing Mark", group=2, cast_time=0.5, cooldown=0.5, triggered=True)
    mods, notes = models.mark_model([spell, pounce, triggered], dict(stats, FreezeBuildupAvg=5), spell)
    rate = models.buildup_rate(dict(stats, FreezeBuildupAvg=5), "Freeze")
    assert notes[0]["value"] == pytest.approx(round(min(1.0, 10 * rate) * 8 / 12, 2))
    assert models.mark_model([spell], stats, spell) == ([], [])


def test_the_skill_you_press_for_a_mark_takes_the_main_skills_time():
    """Pounce (pressed, on its cooldown) and Hand of Chayula (pressed when the Mark is needed) cost their use time;
    Called Shots is automatic."""
    bow = models.Skill("Lightning Arrow", group=1, attack=True)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50}
    mark = models.Skill("Sniper's Mark", group=2, cast_time=0.5, cooldown=6.0, triggered=True)
    pounce = models.Skill("Pounce", group=2, attack=True, cast_time=1.0, cooldown=10.0)
    mods, notes = models.mark_model([bow, pounce, mark], stats, bow)
    by_line = {m["line"]: m["scale"] for m in mods}
    assert by_line["1% more Attack and Cast Speed"] == pytest.approx(-10.0)  # 1 s every 10 s
    assert by_line["1% more Effect of your Curses"] == pytest.approx(-90.0)  # one crit of the 10 in 10 s
    assert "Pounce" in notes[0]["basis"]
    assert notes[0]["full_dps"] == {"Pounce": pytest.approx(1.0)}  # (on its 10 s cooldown: PoB's own rate)
    hand = models.Skill("Hand of Chayula", group=2, attack=True, cast_time=0.6)
    mods, _ = models.mark_model([bow, hand, mark], stats, bow)
    assert {m["line"]: m["scale"] for m in mods}["1% more Attack and Cast Speed"] == pytest.approx(-10.0)  # 0.6 s / 6 s


def test_a_mark_gem_in_a_disabled_pounce_is_never_applied():
    """MECH35: with no Talisman PoB disables Pounce but still applies a Mark gem socketed in it, read as cast by you. The
    game never applies it: its effect and the "against Marked Enemies" lines count 0, and it takes no time to press."""
    spell = models.Skill("Ice Nova", group=1, spell=True, cast_time=0.8)
    pounce = models.Skill("Pounce", group=2, attack=True, cast_time=1.2, cooldown=5.0)
    stats = {"Speed": 1.0, "HitChance": 100, "CritChance": 50, "FreezeBuildupAvg": 50}
    marked = [{"text": "Enemies you Mark take 10% increased Damage"}]
    for name in ("Freezing Mark", "Sniper's Mark", "Bloodhound's Mark"):
        mark = models.Skill(name, group=2, cast_time=0.5, cooldown=0.5)
        mods, notes = models.mark_model([spell, mark], stats, spell, marked, disabled=[pounce])
        by_line: dict[str, float] = {}
        for m in mods:
            if "line" in m:
                by_line[m["line"]] = by_line.get(m["line"], 0) + m["scale"]
        assert by_line["1% more Effect of your Curses"] == -100, name
        assert [m["value"] for m in mods if m.get("name") == "BuffEffect"] == ([-100] if name == "Freezing Mark" else [])
        assert by_line["Enemies you Mark take 1% increased Damage"] == -10, name
        assert "1% more Attack and Cast Speed" not in by_line, name
        assert "Pounce can't be used" in notes[0]["basis"], name
    # a usable Pounce elsewhere doesn't matter; a disabled skill in another group doesn't stop the Mark
    mark = models.Skill("Freezing Mark", group=3, cast_time=0.5, cooldown=0.5)
    mods, _ = models.mark_model([spell, mark], stats, spell, marked, disabled=[pounce])
    assert not any(m.get("line") == "1% more Effect of your Curses" and m["scale"] == -100 for m in mods)


def test_predators_mark_counts_you_and_your_minions_near_the_boss():
    """MECH34: Pounce alone triggers Predator's Mark, 3% increased damage taken per enemy of the boss within 6 m, up to
    45% (game files). PoB counts only your minions at their limit, never you, and applies it even when Pounce can't be
    used. A Mark gem in Pounce replaces it."""
    spell = models.Skill("Ice Nova", group=1, spell=True, cast_time=0.8)
    pounce = models.Skill("Pounce", group=2, attack=True, cast_time=1.2, cooldown=5.0)
    predator = models.Skill("Predator's Mark", group=2, triggered=True)
    wolf = models.Skill("Summon Wolf", group=2, triggered=True, minion={"limit": 0})
    stats = {"Speed": 1.0, "HitChance": 100}

    def lines(found, metres):
        mods, notes = models.mark_model(found, stats, spell, [], metres)
        out: dict[str, float] = {}
        for m in mods:
            key = m.get("line") or m["name"]  # (MISSING4 U18: Freezing Mark's buff is a raw BuffEffect mod)
            out[key] = out.get(key, 0) + m.get("scale", m.get("value", 0))
        return out, notes

    by_line, notes = lines([spell, pounce, predator], 2.0)  # you within 6 m, no minions: 3%
    assert by_line["1% more Effect of your Curses"] == -100  # PoB's own value (0 here) out
    assert by_line["Enemies you Mark take 1% increased Damage"] == pytest.approx(3.0)
    assert by_line["1% more Attack and Cast Speed"] == pytest.approx(-100 * 1.2 / 8)  # recast as it runs out
    assert notes[0]["value"] == 3.0 and "PoB 0%" in notes[0]["basis"]
    by_line, _ = lines([spell, pounce, predator], 8.0)  # beyond 6 m: nothing
    assert "Enemies you Mark take 1% increased Damage" not in by_line
    zombies = models.Skill("Raise Zombie", group=3, spell=True, minion={"limit": 20})
    by_line, _ = lines([spell, pounce, predator, zombies], 2.0)  # capped at 45%
    assert by_line["Enemies you Mark take 1% increased Damage"] == pytest.approx(45.0)
    by_line, notes = lines([spell, predator, zombies], 2.0)  # Pounce disabled (wrong weapon): PoB's 45% taken out
    assert by_line == {"1% more Effect of your Curses": -100} and notes[0]["value"] == 0
    freezing = models.Skill("Freezing Mark", group=2, cast_time=0.5, cooldown=0.5, triggered=True)
    _, notes = lines([spell, pounce, predator, freezing], 2.0)
    assert notes[0]["label"].startswith("Freezing Mark")
    # MECH35 (the user, 11 Nov: "Count them, labelled"): Pounce wolves carried in at Summon Wolf's limit (6 at gem
    # level 20, game files), which PoB counts as 0; with a play note. No Pounce, no wolves.
    wolf6 = models.Skill("Summon Wolf", group=2, triggered=True, minion={"limit": 0},
                         level_stats={"number_of_wolves_allowed": 6})
    by_line, notes = lines([spell, pounce, predator, wolf6], 2.0)
    assert by_line["Enemies you Mark take 1% increased Damage"] == pytest.approx(3.0 * 7)
    assert "6 Pounce wolves*" in notes[0]["basis"] and "wolves alive" in notes[0]["play"]
    # MECH36 (the user, 11 Nov: "Yes, count it labelled", "Yes, they follow"): their own hits at the carried count
    # (PoB's Full DPS counts one Wolf Companion), and Pounce's slam at one per Mark (8 s) where PoB counts one per
    # cooldown (5 s): Full DPS entries counted x these (Objective.entry_scales)
    assert notes[0]["full_dps"] == {"Summon Wolf": 6, "Pounce": pytest.approx(5 / 8)}
    assert "MEDIUM" in notes[0]["basis"] and "they follow you" in notes[0]["basis"] and "counted once per 8.0 s" in notes[0]["basis"]
    _, notes = lines([spell, pounce, predator], 2.0)  # no wolves: the slam only
    assert notes[0]["full_dps"] == {"Pounce": pytest.approx(5 / 8)}
    # Cross Slash consumes the Mark (every hit): Pounce is recast on its cooldown (5 s), never sooner (MECH36: it went
    # under the cooldown), so marked 1 s of every 5 and the slam at PoB's own rate
    slash = models.Skill("Cross Slash", group=1, attack=True, melee=True)
    _, notes = models.mark_model([slash, pounce, predator], stats, slash, [], 2.0)
    assert notes[0]["full_dps"] == {"Pounce": pytest.approx(1.0)} and "held 1.0 s" in notes[0]["basis"]
    assert notes[0]["value"] == pytest.approx(round(3.0 * 1.0 / 5.0, 1))
    # MECHB34 (R26-50, SETTLED): with Cross Slash the wolves are summoned on the boss, 2 per Activation, one per Pounce
    _, notes = models.mark_model([slash, pounce, predator, wolf6], stats, slash, [], 2.0)
    assert "summoned on the boss" in notes[0]["basis"] and "after 3 Pounce uses" in notes[0]["basis"]
    assert "R26-50" in notes[0]["basis"] and "Cross Slash the Marked boss" in notes[0]["play"]
    assert notes[0]["full_dps"]["Summon Wolf"] == 6
    by_line, notes = lines([spell, pounce, predator, wolf6, zombies], 2.0)  # still capped at 45%
    assert by_line["Enemies you Mark take 1% increased Damage"] == pytest.approx(45.0)
    by_line, _ = lines([spell, pounce, predator, wolf], 8.0)  # no level stats: the level-1 limit, 4 (you beyond 6 m)
    assert by_line["Enemies you Mark take 1% increased Damage"] == pytest.approx(12.0)
    _, notes = lines([spell, predator, wolf6], 2.0)
    assert notes[0]["value"] == 0 and "play" not in notes[0] and "full_dps" not in notes[0]  # (Pounce can't be used)


def test_a_mirage_uses_its_attack_for_the_share_of_time_it_is_up():
    """Slice 7: one Mirage per 10 s (the spawn skills' cooldown, shared by both: game files), lasting 5000 / 4000 ms + 50
    per gem level and per quality %. PoB counts the socketed Attack as always on: scaled to the share. Mirage Archer needs
    one dodge roll (0.75 s) per Mirage unless the build already rolls for Cast on Dodge."""
    shot = models.Skill("Lightning Arrow", group=1, attack=True)
    archer, ice = models.Skill("Mirage Archer", group=2), models.Skill("Ice Shot", group=2, attack=True)
    mods, notes, groups = models.mirage_model([shot, archer, ice], shot, {"Mirage Archer": (20, 20)})
    assert groups == {2} and notes[0]["value"] == 0.7  # (6 s + 1 s of quality) / 10 s
    assert mods[0]["skill"] == "Ice Shot" and abs(mods[0]["scale"] + 30) < 1e-6
    assert len(mods) == 2 and "dodge rolling" in notes[1]["label"]
    assert len(models.mirage_model([shot, archer, ice], shot, {"Mirage Archer": (20, 20)}, rolling=True)[0]) == 1
    eye, rain = models.Skill("Mirage Deadeye", group=3), models.Skill("Rain of Arrows", group=3, attack=True)
    mods, notes, groups = models.mirage_model([shot, archer, ice, eye, rain], shot,
                                              {"Mirage Archer": (20, 0), "Mirage Deadeye": (20, 0)})
    assert groups == {3} and [n["value"] for n in notes] == [0.5, 0.0]  # Deadeye's takes the shared cooldown
    spell = models.Skill("Fireball", group=1, spell=True)
    assert models.mirage_model([spell, eye, rain], spell, {"Mirage Deadeye": (20, 0)})[2] == set()


def test_ferocious_roar_keeps_rage_on_average_and_breaks_armour_with_enough_per_hit():
    """Slice 7: a roar every 8 s gains 2 Rage per boss Power (40, capped at 30), held 4 s, then 5 lost per second: 25 on
    average (game files: 1% more Attack damage each). Two Empowered hits (20 Power / 8) Fully Break the boss's Armour if
    their Break covers it, for 12 s. A socketed Warcry replaces its own effects (PoB prices that as a support)."""
    assert models.rage_average(40, 30, 8.0) == 25.0
    assert models.rage_average(40, 30, 4.0) == 30.0
    assert models.rage_average(10, 30, 8.0) == pytest.approx((10 * 4 + 10 * 2 - 5 * 4 / 2) / 8)  # (gone after 2 s)
    slam = models.Skill("Furious Slam", group=1, attack=True)
    roar = models.Skill("Ferocious Roar", group=2, cast_time=1.1, cooldown=8.0,
                        level_stats={"bear_warcry_gain_X_centirage_per_enemy_power": 200,
                                     "warcry_grant_break_X_armour_on_hit": 6147})
    mods, notes = models.roar_model([slam, roar], {"MaximumRage": 30}, slam)
    rage = models.rage_average(40, 30, 9.1)  # (MECHR59: once a cast + cooldown, 1.0 line 854: every 9.1 s, 22.9 Rage)
    assert [n["value"] for n in notes] == [round(rage, 1), round(1.1 / 9.1, 3)]
    assert mods[0]["line"] == "1% more Attack Damage" and mods[0]["scale"] == pytest.approx(rage, abs=0.01)
    assert mods[1]["skill"] == "Furious Slam" and mods[1]["scale"] == pytest.approx(-100 * 1.1 / 9.1, abs=1e-3)
    assert len(models.roar_model([slam, roar], {"Rage": 30, "MaximumRage": 30}, slam)[0]) == 1  # (PoB counts Rage)
    assert models.roar_break(roar, 8063)[0] == 1.0 and models.roar_break(roar, 12295)[0] == 0.0
    shout = models.Skill("Infernal Cry", group=2, triggered=True)
    assert models.roar([slam, roar, shout]) == (roar, True) and models.roar_model([slam, roar, shout], {}, slam) == ([], [])
    assert models.roar([slam, models.Skill("Ferocious Roar", group=2, wrong_weapon=True)]) == (None, False)  # (no Talisman)


def test_skills_that_need_corpses_use_none_on_a_single_boss_whatever_triggers_them():
    detonate = models.Skill("Detonate Dead", group=2, spell=True, triggered=True, corpses=True)
    unearth = models.Skill("Unearth", group=3, spell=True, corpses=True)
    fireball = models.Skill("Fireball", group=2, spell=True, triggered=True)
    given = models.trigger_rate("Detonate Dead", 1.5) + models.trigger_rate("Fireball", 1.5)
    mods, notes = models.corpse_model([detonate, unearth, fireball], given)
    rates = {m["skill"]: m["value"] for m in mods if m["key"] == "triggerRate"}
    assert rates == {"Detonate Dead": 0, "Fireball": 1.5}  # the meta's rate replaced, the other spell's kept
    assert [n["label"] for n in notes] == ["Unearth: corpses", "Corpses per second for Detonate Dead"]
    ritual = models.Skill("Ritual Sacrifice", group=4, corpses=True)
    mods, notes = models.corpse_model([ritual], [])
    assert mods == [] and "20% of maximum Life" in notes[0]["basis"]  # its Life option needs no corpse
    sacrifice = models.Skill("Sacrifice")
    _, notes = models.corpse_model([detonate, sacrifice], [])
    assert "Sacrifice" in notes[0]["basis"] and notes[0]["confidence"] == "theory"
    assert models.corpse_model([fireball], given) == (given, [])


def test_hollow_form_images_follow_the_power_charges_the_build_makes(monkeypatch):
    """Slice 8: Hollow Form's images use the socketed melee Attack; a use that consumes a Power Charge makes 2 more
    images (game files, poe2db). One image per use without one (assumed), which is PoB's number."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10: 0.5's charge images; 1.0.0 line 797 blocks the gains)
    hollow = models.Skill("Hollow Form", group=2, attack=True, melee=True)
    strike = models.Skill("Falling Thunder", group=2, attack=True, melee=True)
    skills = [hollow, strike]
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PowerChargesMax": 3}
    # a Power Charge every 2 s against 2 uses a second: a quarter of uses make 3 images, 1.5 on average
    mods, notes = models.hollow_model(skills, stats, ["Gain a Power Charge every 2 seconds"], strike)
    assert [(m["line"], m["scale"]) for m in mods if "line" in m] == [("1% more Damage", pytest.approx(50.0))]
    assert notes[0]["value"] == pytest.approx(1.5)
    # (MECHC50) each image spends 80% of the Attack's cost: 0.8 x 1.5 = 1.2x PoB's one cost a use
    cost = [m for m in mods if m.get("name") == "Cost"]
    assert len(cost) == 1 and cost[0]["type"] == "MORE" and cost[0]["value"] == pytest.approx(20.0)
    # an extra Power Charge on every gain (chance_to_gain_1_more_power_charge_% at 100): 1 per s, half the uses
    mods, _ = models.hollow_model(skills, stats, ["Gain a Power Charge every 2 seconds",
                                                  "Gain an additional Power Charge when you gain a Power Charge"], strike)
    assert mods[0]["scale"] == pytest.approx(100.0)
    # every use finds one (a charge on every crit at 50%, capped at all uses): 3 images
    mods, _ = models.hollow_model(skills, stats, ["Gain a Power Charge on Critical Hit"] * 3, strike)
    assert mods[0]["scale"] == pytest.approx(200.0)
    # no Power Charges, or no room for them: PoB's one image
    mods, notes = models.hollow_model(skills, stats, [], strike)
    assert [m["value"] for m in mods] == [pytest.approx(-20.0)] and notes[0]["value"] == 1  # (one image at 80%)
    assert [m.get("name") for m in models.hollow_model(skills, {**stats, "PowerChargesMax": 0},
                                                       ["Gain a Power Charge every 2 seconds"], strike)[0]] == ["Cost"]
    # the Attack outside Hollow Form: nothing
    assert models.hollow_model([models.Skill("Hollow Form", group=1), strike], stats, [], strike) == ([], [])


def test_cast_on_charm_use_gains_energy_from_the_charm_charges_spent():
    """Slice 8 (MECH11): Bijouborne's Cast on Charm Use gains 2 Energy per charm charge used (game files). A charm is
    used as its generated charges allow, never again while its effect lasts, and never when it waits for a kill."""
    from builder.search.flasks import Charges, charm_charges_used

    freeze = (("Freeze", 0.1, "Frozen by the boss 0.1/s"),)  # (MECHC17: the boss's own Freeze rate on the build)
    gain = Charges(charm=1.0, boss_hits=1.0, boss_types=("Cold",), ailments=freeze)  # (needs the boss's Cold: MECHC2)
    charm = {"kind": "Charm", "chargesUsed": 20, "duration": 4.0, "gainBase": 0}
    # 1 charge/s pays for a use every 20 s (shorter than its 4 s effect): 1 charge spent per second
    spent, basis = charm_charges_used([(charm, "Rarity: Magic\nThawing Charm\nUsed when you become Frozen")], gain)
    assert spent == pytest.approx(1.0) and "Thawing Charm" in basis
    # 10 charges/s would pay for a use every 2 s, but the effect lasts 4 s: one use per 4 s, 5 charges/s
    assert charm_charges_used([(charm, "Rarity: Magic\nCharm")], Charges(charm=10.0))[0] == pytest.approx(5.0)
    # ... and never more often than its trigger: Frozen by the boss 0.1/s (MECHC2, MECHC17), the Freezes during its own
    # 4 s effect wasted (MECHC89: flasks.WASTED's note): 0.1 / (1 + 0.1 x 4) uses/s x 20 charges (was 2.0)
    assert charm_charges_used([(charm, "Rarity: Magic\nThawing Charm\nUsed when you become Frozen")],
                              Charges(charm=10.0, boss_hits=1.0, boss_types=("Cold",), ailments=freeze))[0] == pytest.approx(20 * 0.1 / 1.4)
    assert charm_charges_used([(charm, "Rarity: Magic\nGolden Charm\nUsed when you Kill a Rare or Unique Enemy")], gain)[0] == 0
    energy, basis = models.energy_gain("Cast on Charm Use", {"_charm_charges": 1.5, "_charm_basis": "x"}, "Spark")
    assert energy == pytest.approx(3.0) and "2 Energy per charge" in basis
    assert models.energy_gain("Cast on Charm Use", {}, "Spark")[0] == 0.0


def _killed(count, tries, seconds=7.5, steady=None):
    """Reviving minions Killed a second by the build itself: `tries` kills a second, each of any living minion, all the dead
    back when their one revive timer ends (MECHR60, models.shared_field), at an even pace (MECHR61; `steady`: the busiest of
    several sources; tests/test_mechr61_even_pace.py checks both against a played fight)."""
    return models.shared_field(count, 0.0, tries, seconds, steady=tries if steady is None else steady)[0]


def _dead_for(count, tries, seconds=7.5):
    """The mean seconds a dead minion waits in _killed's fight (one even source)."""
    return models.shared_field(count, 0.0, tries, seconds, steady=tries)[1]


def test_cast_on_minion_death_gains_energy_only_from_minions_the_build_kills():
    """MECH45 (the user, 11 Nov: no flat "one dies every 10 s"): Cast on Minion Death gains 50 Energy per Persistent minion
    Killed (expired or despawned ones aren't Killed: KeywordPopups MinionDeath), at the rate the build's own sources kill
    them, capped by Reviving (one 7.5 s timer for all); nothing that kills them: 0, with a note."""
    zombies = models.Skill("Raise Zombie", summon={"limit": 6, "duration": 0, "persistent": True, "undead": True})
    spirits = models.Skill("Raging Spirits", summon={"limit": 20, "duration": 8, "persistent": False})
    main = models.Skill("Detonate Dead", group=1, spell=True, corpses=True)
    # minions, but nothing kills them: 0 and the note says so
    rate, how = models.minion_deaths([zombies, spirits, main], main, {"Speed": 2.0})
    assert rate == 0.0 and "nothing in this build kills its minions" in how
    # only temporary minions: none Persistent to be Killed
    assert models.minion_deaths([spirits, main], main, {"Speed": 2.0})[0] == 0.0
    # Sacrifice: each corpse use takes a zombie while one lives: 6 deaths, then the timer
    sacrifice = models.Skill("Sacrifice")
    rate, how = models.minion_deaths([zombies, sacrifice, main], main, {"Speed": 2.0})
    assert rate == pytest.approx(_killed(6, 2)) and "R26-68" in how
    energy, basis = models.energy_gain("Cast on Minion Death", {"_minion_deaths": (rate, how)}, "Detonate Dead")
    assert energy == pytest.approx(50 * rate) and "100% relative Power assumed" in basis
    assert models.energy_gain("Cast on Minion Death", {"_minion_deaths": (0.0, "x")}, "Spark")[0] == 0.0
    assert models.energy_gain("Cast on Minion Death", {}, "Spark")[0] == 0.0
    # MECHB2: Sacrifice's 40% slower revival (PoB's MinionRevivalSpeed x0.6, which the bridge reports); MECHB5 (AUDIT15
    # A15-2): MECHB33 (RESEARCH26 R26-12, a GGG staff post): the constant's 7.5 / 0.6 = 12.5 s, the skill's own 12 s
    # base (12 / 0.6 = 20 s) beside it
    slow = models.Skill("Raise Zombie", summon={"limit": 6, "duration": 0, "persistent": True, "undead": True,
                                                "reviveSpeed": 0.6, "reviveBase": 12})
    rate, how = models.minion_deaths([slow, sacrifice, main], main, {"Speed": 2.0})
    assert rate == pytest.approx(_killed(6, 2, 12.5)) and "12.5 s" in how and "base 7.5 s" in how and "20 s" in how
    # a skill with its own 12 s beside one without (the Infernal Hound, the djinns: 7.5 s): the count-weighted mean
    own = models.Skill("Raise Zombie", summon={"limit": 6, "duration": 0, "persistent": True, "undead": True,
                                               "reviveBase": 12})
    hound = models.Skill("Summon Infernal Hound", summon={"limit": 2, "duration": 0, "persistent": True})
    assert models.revive_seconds([own, hound])[0] == pytest.approx(7.5)  # (MECHB33: the constant for all)
    assert "(10.9 s, PoB's BaseReviveTime) instead: 10.9 s" in models.revive_seconds([own, hound])[1]
    assert models.revive_seconds([hound])[0] == 7.5
    # Explosive Demise: one of the other minions every 3 s / cooldown recovery
    arsonist = models.Skill("Skeletal Arsonist Minion", cooldown_recovery=1.5,
                            summon={"limit": 2, "duration": 0, "persistent": True, "undead": True})
    spark = models.Skill("Spark", group=1, spell=True)
    rate, how = models.minion_deaths([zombies, arsonist, spark], spark, {"Speed": 2.0})
    kills = min(2 * 1.5 / 3, 1 / 0.6)  # (MECHD28, R102-8: the 2 Arsonists in turn, at most one 0.6 s Command a press)
    assert rate == pytest.approx(_killed(8, kills)) and "Explosive Demise" in how
    assert models.minion_deaths([arsonist, spark], spark, {"Speed": 2.0})[0] == 0.0  # (no other minion to detonate)
    assert "Cast on Minion Death" not in models.NO_ENERGY_ON_A_BOSS
    groups = [{"gems": [{"name": "Raise Zombie", "support": False, "enabled": True},
                        {"name": "Spark", "support": False, "enabled": True},
                        {"name": "Minion Instability", "support": True, "enabled": True}]}]
    gems = {"Raise Zombie": {"skillTypes": ["Minion", "CreatesMinion"]}, "Spark": {"skillTypes": ["Spell"]},
            "Minion Instability": {"skillTypes": ["Minion"]}}
    assert models.minion_skill_names(groups, gems) == ["Raise Zombie"]


def test_spirit_vessel_notes_name_the_copied_skills_and_the_assumptions():
    skills = [{"name": "Spirit Vessel", "group": 3, "disabled": False},
              {"name": "Cross Slash", "group": 3, "disabled": True}, {"name": "Maul", "group": 3, "disabled": True},
              {"name": "Boneshatter", "group": 1, "disabled": False}]
    notes = models.spirit_vessel_notes(skills)
    assert len(notes) == 1 and notes[0]["value"] == 2 and "Cross Slash, Maul" in notes[0]["label"]
    assert "ASSUMED" in notes[0]["basis"] and notes[0]["confidence"] == "theory"
    assert models.spirit_vessel_notes(skills[:1] + skills[3:]) == []  # an empty vessel does nothing: no note


def test_supports_in_item_groups_count_as_used():
    """A lineage support once per character, item-granted groups included: gate 4's 2b75b held Rakiata's Flow both in its
    main group and in the Absent Amulet's Cast on Dodge group (PoB: too many Rakiata's Flow lineage supports)."""
    from builder.search.gems import Gems

    def group(index, from_item, active, *supports):
        return {"index": index, "fromItem": from_item, "gems": [{"name": active, "support": False}]
                + [{"name": n, "support": True} for n in supports]}

    groups = [group(1, False, "Explosive Transmutation", "Concentrated Area"),
              group(2, True, "Cast on Dodge", "Rakiata's Flow")]
    # (0.5's rule: only a lineage support, like Rakiata's Flow, and the global-benefit ones are limited; a normal one,
    # like Concentrated Area, may sit in every group)
    from types import SimpleNamespace

    gems = SimpleNamespace(copies_allowed=lambda name: 1 if name == "Rakiata's Flow" else None, ctx=SimpleNamespace(level=90))
    assert Gems.used_supports(gems, groups, 1) == {"Rakiata's Flow"}
    assert Gems.used_supports(gems, groups, 2) == set()


def test_explosive_transmutation_counts_every_remnant_source_the_build_has():
    """Every Remnant source the build has feeds the explosion (assumptions.REMNANT_SOURCES), not one: Lingering
    Illusion's copies, Grim Feast at the build's own minion kills, Storm's Recollection collecting each twice (the user's correction,
    8 Nov: Into the Breach is not the only source on a lone boss)."""
    from builder.search import assumptions
    from builder.search.assumptions import REMNANT_SOURCES, Assumptions

    def skill(name, **extra):
        return {"name": name, "disabled": False, **extra}

    def run(skills, lines=()):
        class Build:
            def call(self, method, **kw):
                return {"activeSkills": {"skills": skills}, "sourceLines": {"lines": [{"text": t} for t in lines]},
                        "stats": {}, "getConfig": {"input": {}}, "facts": {"passives": []}}[method]

            def main_group(self):
                return None

        a = Assumptions(Build())
        a.models = lambda skills: ([], [], {})
        a.ledger_conditions = lambda skills: ([], [])
        a.breach_collection = lambda skills: None  # (MECHC64: the share collected is test_mechc64's; every flame here)
        mods, notes = a.wanted()
        return next(m["value"] for m in mods if m.get("key") == "triggerRate"), notes

    explosion = skill("Transmutation Explosion", cooldown=0.0)
    breach, illusion = REMNANT_SOURCES["Into the Breach"][0], models.lingering_illusion_rate({})[0]  # (PBEXPORT7)
    rate, notes = run([explosion, skill("Into the Breach"), skill("Lingering Illusion")])
    assert rate == pytest.approx(breach + illusion)
    assert any("Lingering Illusion" in n["basis"] for n in notes)  # (MECHC26: the Purple Flame note may follow it)
    rate, _ = run([explosion, skill("Grim Feast")])
    assert rate == 0.0  # no minions: no deaths to make Remnants
    zombies = skill("Raise Zombie", minions=True, summon={"limit": 6, "duration": 0, "persistent": True, "undead": True})
    rate, notes = run([explosion, skill("Grim Feast"), zombies])
    assert rate == 0.0 and "nothing in this build kills its minions" in notes[-1]["basis"]  # (MECH45: no flat 10 s)
    arsonist = skill("Skeletal Arsonist Minion", minions=True,
                     summon={"limit": 2, "duration": 0, "persistent": True, "undead": True})
    rate, _ = run([explosion, skill("Grim Feast"), zombies, arsonist])  # Explosive Demise: 2 Arsonists, each every 3 s
    assert rate == pytest.approx(_killed(8, 2 / 3))  # (MECHD28, R102-8)
    rate, notes = run([explosion, skill("Into the Breach")],
                      ["Remnants you create reappear once, 1 second after being collected"])
    assert rate == pytest.approx(2 * breach) and any("twice" in n["basis"] for n in notes)  # (MECHC26: by content)
    assert assumptions.REMNANT_SOURCES["Siphon Elements"][0] == 0.0  # listed, labelled, not counted yet
    # (PBEXPORT7, THE USER's 13 Dec ruling) no flat rate: the build's rolls x the boss's uses, 1.76 Remnants a copy
    assert REMNANT_SOURCES["Lingering Illusion"][0] == 0.0 and illusion > 0


def test_infusion_supply_counts_each_element_from_the_build_s_sources():
    """Elemental Infusions per second by element (assumptions.infusion_supply): Frost Bomb Cold with its cooldown
    recovery, Orb of Storms Lightning, Snap split between the ailments the build keeps up, Elemental Equilibrium's shift,
    extra Infusion Remnants and Infusions, another different Infusion, and timed Verisium Infusions (any element)."""
    from builder.search.assumptions import REMNANT_SOURCES, infusion_supply

    bomb, orb, snap = REMNANT_SOURCES["Frost Bomb"][0], 0.08, REMNANT_SOURCES["Snap"][0]  # (MECHC25: the Orb's, passed in)
    present = {"Frost Bomb": {"cooldownRecovery": 1.5}, "Orb of Storms": {}, "Snap": {}, "Siphon Elements": {}}
    supply, used = infusion_supply(present, [], {"conditionEnemyIgnited", "conditionEnemyShocked"}, orb=(orb, "test"))
    assert supply["Cold"] == pytest.approx(bomb * 1.5)
    assert supply["Lightning"] == pytest.approx(orb + snap / 2) and supply["Fire"] == pytest.approx(snap / 2)
    assert any(u.startswith("Siphon Elements 0.00/s") for u in used)  # (MECHC58: its Fire / Lightning now counted)
    assert infusion_supply({"Snap": {}}, [], set())[0]["Fire"] == 0  # no ailment to consume
    # each ailment at its share of the fight (MECH36): Snap finds one when either is up (1 - 0.5 x 0.75), split by uptime
    part, used = infusion_supply({"Snap": {}}, [], {"conditionEnemyIgnited": 0.5, "conditionEnemyShocked": 0.25})
    assert part["Fire"] == pytest.approx(snap * 0.625 * 2 / 3) and part["Lightning"] == pytest.approx(snap * 0.625 / 3)
    assert "Fire 50% of the fight" in used[0] and "62% of its casts" in used[0]
    assert infusion_supply({"Snap": {}}, [], {"conditionEnemyIgnited": 0.0})[0]["Fire"] == 0
    lines = ["Create Lightning Infusion Remnants instead of Fire", "50% chance to spawn an additional Infusion Remnant",
             "20% chance to gain an additional Infusion", "40% chance when collecting an Elemental Infusion to gain another "
             "different Elemental Infusion", "Every 5 seconds, gain a Verisium Infusion"]
    supply, used = infusion_supply({"Living Bomb": {}}, lines, set(), bomb=(0.2, "living_bomb_rate"))
    fire = 0.2 * 1.5 * 1.2  # made as Lightning (Equilibrium)
    assert supply["Lightning"] == pytest.approx(fire)
    assert supply["Fire"] == pytest.approx(fire * 0.2) and supply["Cold"] == pytest.approx(fire * 0.2)
    assert supply["Any"] == pytest.approx(1.2 / 5)
    assert any("the user's word" in u for u in used)  # Refracted Infusion's random other element: the user's, 9 Nov


def test_remnant_rates_from_freezes_stuns_and_doubled_pickups(monkeypatch):
    """Game files, build 26476662: Remnants of Kalguur at most one per 3 s (ward_remnants_spawn_remnant_on_stun_cooldown_ms
    3000; uncapped it was an overcount); Siphon Elements a Cold Remnant per Freeze (5% per Power, a boss's 20 Power), the
    Freezes from models.buildup_rate; "chance for Remnants you pick up to count as picking up an additional Remnant"
    (created_remnants_have_%_chance_to_duplicate_pick_up_results) multiplies both the explosion's Remnants and Infusions."""
    from builder.search import assumptions
    from builder.search.assumptions import REMNANT_SOURCES, infusion_supply, kalguur_rate, siphon_freezes

    assert kalguur_rate(0.0) == 0.0
    assert kalguur_rate(0.01) == pytest.approx(0.005, rel=0.02)  # rare stuns: 50% of them
    assert kalguur_rate(100.0) < 1 / 3 and kalguur_rate(100.0) == pytest.approx(1 / 3, rel=0.01)  # the cap
    monkeypatch.setattr(assumptions.models, "buildup_rate", lambda stats, ailment: 0.2 if ailment == "Freeze" else 0.0)
    rate, how, _ = siphon_freezes({})
    assert rate == pytest.approx(0.2) and "20 Power" in how
    supply, used = infusion_supply({"Siphon Elements": {}}, [], set(), (rate, how))
    assert supply["Cold"] == pytest.approx(0.2) and any("Siphon Elements" in u for u in used)
    assert infusion_supply({}, [], set(), (rate, how))[0]["Cold"] == 0.0  # only with the skill
    lines = ["20% chance for Remnants you pick up to count as picking up an additional"]  # (PoB's line, split)
    supply, _ = infusion_supply({"Orb of Storms": {}}, lines, set(), orb=(0.08, "test"))
    assert supply["Lightning"] == pytest.approx(0.08 * 1.2)

    class Build:
        def call(self, method, **kw):
            return {"activeSkills": {"skills": [{"name": "Transmutation Explosion", "disabled": False, "cooldown": 0.0},
                                                {"name": "Siphon Elements", "disabled": False}]},
                    "sourceLines": {"lines": [{"text": "15% chance for Remnants you create to grant their effects twice"}]},
                    "stats": {}, "getConfig": {"input": {}}, "facts": {"passives": []}}[method]

        def main_group(self):
            return None

    a = assumptions.Assumptions(Build())
    a.models = lambda skills: ([], [], {})
    a.ledger_conditions = lambda skills: ([], [])
    mods, notes = a.wanted()
    assert next(m["value"] for m in mods if m.get("key") == "triggerRate") == pytest.approx(0.2 * 1.15)
    assert "15% of pickups counting twice" in notes[-1]["basis"]


def test_remnants_of_kalguur_on_kill_read_the_request_boss_adds():
    """MECHB16: Remnants of Kalguur's on-kill chance (ward_remnants_chance_to_spawn_orb_on_killing_enemy_%, 25 at level
    20) adds to the Explosive Transmutation supply at the enemies the build kills (build.kills[0], the boss preset's adds);
    none on the default lone boss; own minions Killed aren't enemies."""
    from builder.search.assumptions import kalguur_kill_rate

    stats = {"ward_remnants_chance_to_spawn_orb_on_killing_enemy_%": 25}
    rate, how = kalguur_kill_rate(0.1, "stuns", stats, (0.4, 1.4, "0.400 adds killed/s"))
    assert rate == pytest.approx(0.1 + 0.25 * 0.4) and "25% a kill at 0.400 kills/s" in how
    assert kalguur_kill_rate(0.1, "stuns", stats, (0.0, 0.0, ""))[0] == pytest.approx(0.1)  # a lone boss
    assert kalguur_kill_rate(0.1, "stuns", stats, None)[0] == pytest.approx(0.1)
    assert kalguur_kill_rate(0.1, "stuns", {}, (0.4, 0.4, "x")) == (0.1, "stuns")  # no stat: unchanged


def test_rolling_slam_in_a_full_dps_group_counts_both_slams():
    """MECHB16: a Rolling Slam in an enabled Full DPS group (not the main one) gets the same both-slams "more" from its
    group's own chosen set (bridge setRates' `chosen`); not when the main skill is Rolling Slam (its tag covers both)."""
    from builder.search import assumptions

    sets = [{"label": "Rolling Slam", "TotalDPS": 0}, {"label": "First Slam", "TotalDPS": 100.0},
            {"label": "Second Slam", "TotalDPS": 200.0}]
    calls = []

    class Build:
        def main_group(self):
            return {"index": 1}

        def groups(self):
            return [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": "Spark"}]},
                    {"index": 2, "enabled": True, "fullDPS": True, "skills": [{"name": "Rolling Slam"}]},
                    {"index": 3, "enabled": True, "fullDPS": False, "skills": [{"name": "Rolling Slam"}]}]

        def call(self, method, **kw):
            calls.append((method, kw))
            return {"sets": sets, "chosen": "Second Slam"}

    a = assumptions.Assumptions(Build())
    mods, notes = a.multi_set_side(models.Skill("Spark", spell=True))
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 50.0, "Rolling Slam"), 2)] and "Full DPS group" in notes[0]["label"]
    assert calls == [("setRates", {"index": 2, "active": 1})]  # (group 3 isn't in Full DPS)
    assert a.multi_set_side(models.Skill("Rolling Slam", attack=True)) == ([], [])


def test_glory_skills_are_used_as_often_as_the_builds_own_glory_pays_for(monkeypatch):
    """Game files (GrantedEffectStatSets, 9 Nov): Hammer of the Gods costs 20 Glory and gains 100% of the boss's Power
    (20) per Heavy Stun; a Banner costs 200 and gains 20 per attack hit; Zerphi's Infamy turns 5% of Life spent into
    Glory against 50 per use. The ledger's Glory lines count from this rate (COV14: shares, not one use per 6 s)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: 0.5's banners; 1.0's in test_r10_mechc2)
    slam = models.Skill("Boneshatter", attack=True, melee=True)
    stats = {"Speed": 2.0, "HitChance": 100, "PhysicalHitAverage": 1000, "HeavyStunBuildupAvg": 10.0}
    stuns = models.heavy_stun_rate(stats)[0]
    # A skill gains Glory once per 0.5 s per monster (KeywordPopups Glory; MECHC2): uses come every 1/U s (MECHC11), so
    # after a gain the ceil(0.5 U)-th use can gain again, then each use with p = E / U
    p = stuns / 2.0
    gains = 2.0 / (1 + (1 - p) / p)
    # ... and none while an instance of the skill is up (MECHC4): Hammer of the Gods' 2.5 s, banners excepted
    hammer = models.glory_uses(["Hammer of the Gods"], stats, slam)
    assert hammer[0] == pytest.approx(1 / (2.5 + 1 / gains)) and "2.5 s instance" in hammer[1]
    assert models.glory_uses(["War Banner"], stats, slam)[0] == pytest.approx(2.0 * 20 / 200)  # every hit: one per 5 s
    fast = models.glory_uses(["War Banner"], {**stats, "Speed": 6.0}, slam)
    assert fast[0] == pytest.approx(2.0 * 20 / 200) and "one gain per 0.5 s" in fast[1]  # every third hit (was 1.7 s)
    odd = models.glory_uses(["War Banner"], {**stats, "Speed": 5.0}, slam)  # every third hit at 5/s: 0.6 s apart
    assert odd[0] == pytest.approx(5.0 / 3 * 20 / 200)
    assert models.glory_gains(1.0, 0.0) == pytest.approx(1 / 1.5)  # rhythm unknown: the random form
    assert models.glory_gains(0.5, 4.0) == pytest.approx(4.0 / (2 + 7))  # 1 use in 8 makes the event
    spell = models.Skill("Spark", spell=True)
    uses, how = models.glory_uses(["War Banner"], {**stats, "PhysicalHitAverage": 0, "LightningHitAverage": 1000}, spell)
    assert uses == 0 and "never" in how  # a spell makes no attack hits
    assert models.glory_uses(["Zerphi's Infamy"], {"LifePerSecondCost": 100}, slam)[0] == pytest.approx(5 / 50)
    # (MECHC54: Skyfall builds Glory from the Ward other skills spend, models.GLORY_FROM_WARD; none here)
    uses, how = models.glory_uses(["Skyfall"], stats, slam)
    assert uses == 0 and "Runic Ward spent" in how and how.endswith("never")
    assert models.glory_uses(["Spark"], stats, spell) == (0.0, "no Glory skill")


@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_freezes_electrocutes_and_stuns_of_the_boss_are_rated_from_the_build_not_one_per_30_s():
    """Charges on freeze / electrocute / pin / stun and Voltaic / Freezing Mark's buff took one such event per 30 s
    (assumed). Now Freeze and Electrocute come from PoB's buildup per hit x hits/s at the Arbiter of Ash's threshold,
    stuns from heavy_stun_rate; Pins from PoB's Pin buildup (MECH46)."""
    from builder.search.conditions import _charge_rate

    stats = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 10.0, "ColdHitAverage": 100.0}
    freeze = models.buildup_rate(stats, "Freeze")
    t = 1 / (2.0 * 0.10 * models.AILMENT_BOSS)  # (6.6 s to fill; x6 = 39.5 s, past the 14 s window)
    # 4 s Frozen (buildup paused: the user, 11 Nov), then the x6 bar for the rest of the 14 s window
    assert freeze == pytest.approx(1 / (4.0 + 10.0 + (1 - 10.0 / (6 * t)) * t))
    fast = dict(stats, Speed=40.0)  # (0.33 s to fill: x6 = 2 s, inside the window)
    assert models.buildup_rate(fast, "Freeze") == pytest.approx(1 / (4.0 + 6 / (40.0 * 0.10 * models.AILMENT_BOSS)))
    rate, how = _charge_rate("50% chance to gain a Power Charge when you Freeze an enemy", "Power", stats)
    assert rate == pytest.approx(0.5 * freeze) and "Freeze" in how
    rate, how = _charge_rate("Gain a Frenzy Charge when you Pin an enemy", "Frenzy", stats)
    assert rate == 0.0  # no Pin source: no Pins (MECH46, FLAT_RATES A2: was one per 30 s for every build)
    pinning = dict(stats, PinBuildupAvg=10.0)  # (3 s Pinned, x6 for 13 s after each)
    rate, how = _charge_rate("Gain a Frenzy Charge when you Pin an enemy", "Frenzy", pinning)
    assert rate == pytest.approx(1 / (3.0 + 10.0 + (1 - 10.0 / (6 * t)) * t)) and "Pin" in how
    rate, _ = _charge_rate("Gain an Endurance Charge when you Heavy Stun an enemy", "Endurance", stats)
    assert rate == 0.0  # (all Cold: builds no Heavy Stun)
    mark = Skill(name="Freezing Mark", cast_time=0.5)
    _, notes = models.mark_model([mark], stats, None)
    uptime = next(n for n in notes if n["label"] == "Freezing Mark: buff uptime")
    assert f"once per {1 / freeze:.1f} s" in uptime["basis"]


def test_a_curse_is_up_by_how_the_build_applies_it(monkeypatch):
    """MECH33: cast by hand it is recast each 7.4 s (game files) and costs the main skill its cast time; through
    Blasphemy it is up while the boss stands in your Presence; PoB counts every curse always up."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    gems = {"Elemental Weakness": {"skillTypes": ["Spell", "AppliesCurse"]}, "Blasphemy": {"skillTypes": ["Aura"]},
            "Cast on Critical": {"skillTypes": ["Meta"]}, "Temporal Chains": {"skillTypes": ["AppliesCurse"]}}
    stats = {"PresenceRadius": 40, "Speed": 2.0, "HitChance": 100}
    hand = [{"enabled": True, "gems": [{"name": "Elemental Weakness", "support": False}]}]
    aura = [{"enabled": True, "gems": [{"name": "Temporal Chains", "support": False},
                                       {"name": "Blasphemy", "support": True}]}]
    (use,) = models.curse_uses(hand, gems, stats, 8.0)
    assert use.share == 1.0 and use.by_hand
    (once,) = models.curse_uses(hand, gems, stats, 8.0, ["Curses you inflict have infinite Duration"])
    assert once.share == 1.0 and not once.by_hand  # cast once, no recasts (MECH42)
    assert models.curse_uses(aura, gems, stats, 4.0)[0].share == 1.0  # inside 4 m of Presence
    assert models.curse_uses(aura, gems, stats, 8.0)[0].share == 0.0  # outside it
    assert models.curse_uses([{**aura[0], "enabled": False}], gems, stats, 4.0) == []
    meta = [{"gems": [{"name": "Cast on Critical", "support": False}, {"name": "Elemental Weakness", "support": False}]}]
    assert "triggered" in models.curse_uses(meta, gems, stats, 8.0)[0].how
    (hit,) = models.curse_uses([], gems, stats, 8.0, ["Curse Non-Cursed Enemies with Enfeeble on Hit"])
    # (GEMR37) a Non-Cursed on-Hit line lands again only after the last ran out: D / (D + 1 / hits a second)
    duration = models.curse_fallback("Enfeeble")
    assert hit.name == "Enfeeble" and hit.share == pytest.approx(duration / (duration + 1 / 2.0))
    bow = models.Skill("Lightning Arrow", group=1, attack=True)
    weakness = models.Skill("Elemental Weakness", group=2, spell=True, cast_time=0.7)
    lines = [{"text": "Enemies you Curse take 10% increased Damage"}]
    mods, notes = models.curse_model([use], [bow, weakness], bow, lines)
    by_line = {m["line"]: m["scale"] for m in mods}
    assert by_line["1% more Attack and Cast Speed"] == pytest.approx(-100 * 0.7 / 7.4, rel=1e-3)
    assert "Enemies you Curse take 1% increased Damage" not in by_line  # cursed all fight
    chains = models.Skill("Temporal Chains", group=3, spell=True)
    outside = models.curse_uses(aura, gems, stats, 8.0)
    mods, notes = models.curse_model(outside, [bow, chains], bow, lines)
    by_line = {m["line"]: m["scale"] for m in mods}
    assert by_line["1% more Effect of your Curses"] == pytest.approx(-100.0)
    assert by_line["Enemies you Curse take 1% increased Damage"] == pytest.approx(-10.0)
    assert "1% more Attack and Cast Speed" not in by_line  # an Aura isn't cast
    # a Mark alone: PoB sets the enemy Cursed, but nothing curses it
    mods, notes = models.curse_model([], [bow], bow, lines)
    assert {m["line"]: m["scale"] for m in mods}["Enemies you Curse take 1% increased Damage"] == pytest.approx(-10.0)


# MECH37: a pressed non-main skill in Full DPS counts at its real use ------------------------------------------------


def test_a_curse_laid_as_a_cursed_area_is_labelled_with_the_boss_assumed_to_stay_in_it():
    """MECH73 (GEM7's item): Cursed Ground, Doedre's Undoing and Hayoxi's Fulmination (curse_apply_as_curse_zone) lay
    the curse as an area; the share keeps the boss in it the whole time, labelled as an overcount where it leaves."""
    gems = {"Enfeeble": {"skillTypes": ["Spell", "AppliesCurse"]}, "Cursed Ground": {"skillTypes": []}}
    for support in models.CURSE_ZONE_SUPPORTS:
        group = [{"gems": [{"name": "Enfeeble", "support": False}, {"name": support, "support": True}]}]
        (use,) = models.curse_uses(group, {**gems, support: {"skillTypes": []}}, {}, 8.0)
        # (MECH114: the boss walks out of the area, MECHD9's reader rule: the share x stay_share over its duration)
        assert use.zone == support and use.share == 1.0 and use.on_boss == pytest.approx(models.bosses.stay_share(
            {}, models.CURSE_ZONE_RADIUS, use.duration)[0])
        assert use.on_boss < 1.0 and "walks out of it" in use.how and "standing still in it 100%" in use.how
    (plain,) = models.curse_uses([{"gems": [{"name": "Enfeeble", "support": False}]}], gems, {}, 8.0)
    assert plain.zone == "" and "OVERCOUNT" not in plain.how and plain.share == 1.0


def test_press_model_counts_a_pressed_skill_at_its_cooldown_and_shrinks_the_main_skill():
    rates = [{"index": 1, "name": "Main", "speed": 2.0, "repeats": 1, "castTime": 1.0},
             {"index": 2, "name": "Bomb", "speed": 0.25, "cooldown": 4.0, "repeats": 1, "castTime": 0.5}]
    scales, notes = models.press_model(rates, 1, {2})
    # PoB's speed is already capped at the cooldown: the skill keeps PoB's count; its uses take 0.5 s each (its base
    # cast time, as the cap hides its own speed) every 4 s from the main skill
    assert scales["Bomb"] == pytest.approx(1.0)
    assert scales["Main"] == pytest.approx(1 - 0.25 * 0.5)
    assert all(n["label"].endswith("*") for n in notes)


def test_press_model_counts_a_kept_up_skill_once_per_its_duration():
    rates = [{"index": 1, "name": "Main", "speed": 2.0}, {"index": 3, "name": "Debuff", "speed": 1.6, "duration": 8.0}]
    scales, notes = models.press_model(rates, 1, {3})
    assert scales["Debuff"] == pytest.approx(1 / 8 / 1.6)
    assert scales["Main"] == pytest.approx(1 - 1 / 8 / 1.6)  # (one use every 8 s, 1/1.6 s each)
    assert notes[0]["confidence"] == "MEDIUM"


def test_press_model_falls_back_to_a_labelled_guess_and_leaves_unpressed_groups():
    rates = [{"index": 1, "name": "Main", "speed": 2.0}, {"index": 2, "name": "Slash", "speed": 1.0},
             {"index": 4, "name": "Triggered", "speed": 3.0}]
    scales, notes = models.press_model(rates, 1, {2})
    assert scales["Slash"] == 0.0  # (nothing sets its use and the search chose no rate: 0, labelled; MECH55)
    assert "Triggered" not in scales
    assert notes[0]["confidence"] == "LOW" and "no source" in notes[0]["basis"]
    assert models.press_model(rates, 1, set()) == ({}, [])


def test_pressed_group_tells_pressed_from_triggered_totem_and_mark_carrier_groups():
    from builder.search.assumptions import pressed_group
    gems = {"Frost Bomb": {"skillTypes": ["Spell", "Cooldown"], "support": False},
            "Cast on Critical": {"skillTypes": ["Meta", "GeneratesEnergy", "Persistent"], "support": False},
            "Spell Totem": {"skillTypes": ["Meta", "SummonsTotem"], "support": False},
            "Pounce": {"skillTypes": ["Meta", "Attack", "Slam"], "support": False},
            "Herald of Ice": {"skillTypes": ["Persistent", "Buff"], "support": False}}

    def group(*names, full=True, item=False):
        return {"enabled": True, "fullDPS": full, "fromItem": item,
                "gems": [{"name": n, "enabled": True, "support": False} for n in names]}

    assert pressed_group(group("Frost Bomb"), gems)
    assert not pressed_group(group("Frost Bomb", full=False), gems)
    assert not pressed_group(group("Frost Bomb", item=True), gems)
    assert not pressed_group(group("Cast on Critical", "Frost Bomb"), gems)
    assert not pressed_group(group("Spell Totem", "Frost Bomb"), gems)
    assert not pressed_group(group("Pounce"), gems)
    assert not pressed_group(group("Herald of Ice"), gems)
    # (MECHB32) Untether, item-granted (The Master's Reach) and not in Context's gem list, is pressed when in Full DPS
    assert pressed_group(group("Untether", item=True), gems)
    assert not pressed_group(group("Untether", item=True, full=False), gems)


def test_press_model_takes_the_uncapped_use_time_and_scales_ailments_by_the_stacks_the_presses_keep_up():
    """MECH37 turn 2: where the cooldown caps PoB's speed, a press takes PoB's own use time (Time/HitTime); a pressed
    skill's ailment entries (its source) count at min(stacks x real/nonstop, the most that count), as PoB counts them,
    and the main skill's ailments shrink with its time."""
    rates = [{"index": 1, "name": "Main", "speed": 2.0, "stackPotential": {"Bleed": 3.0}},
             {"index": 2, "name": "Bomb", "speed": 0.25, "cooldown": 4.0, "castTime": 1.0, "time": 0.4,
              "stackPotential": {"Ignite": 0.5, "Poison": 4.0}},
             {"index": 3, "name": "Debuff", "speed": 1.0, "duration": 5.0, "stackPotential": {"Ignite": 2.0}}]
    scales, notes = models.press_model(rates, 1, {2, 3})
    assert scales["Bomb"] == pytest.approx(1.0)
    assert scales["Best Ignite DPS from Bomb"] == pytest.approx(1.0)  # (already at its cooldown in PoB)
    assert scales["Debuff"] == pytest.approx(0.2)
    assert scales["Best Ignite DPS from Debuff"] == pytest.approx(0.4 / 1.0)  # (2 x 0.2 = 0.4 of the most, from 1)
    assert scales["Best Burning Ground DPS from Debuff"] == scales["Best Ignite DPS from Debuff"]
    busy = 0.25 * 0.4 + 0.2 * 1.0
    assert scales["Main"] == pytest.approx(1 - busy)
    assert scales["Best Bleed DPS from Main"] == pytest.approx(1.0)  # (3 x 0.7 still over the most that count)
    assert "Ignite x0.400" in notes[1]["basis"]
    assert models.press_key("Best Ignite DPS", "Bomb") == "Best Ignite DPS from Bomb"
    assert models.press_key("Bomb", None) == "Bomb"


def test_electrocuting_arrows_rod_is_off_from_each_electrocute_until_the_next_hit(monkeypatch):
    """MECH40 (RULE_AUDIT 13): the Rod's stats count the share of the fight a Rod is attached (0.5 rules here; the
    1.0 default extra Lightning is pinned in test_mechd29)."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    ea = Skill("Electrocuting Arrow", attack=True, cast_time=0.8)
    other = Skill("Lightning Arrow", attack=True)
    none = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 0}
    assert models.rod_model([ea], none, ea) == ([], models.rod_model([ea], none, ea)[1])  # no Electrocutes: always on
    stats = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 50}
    rate = models.buildup_rate(stats, "Electrocute")
    assert rate > 0
    share, _ = models.rod_share(ea, stats, ea)  # main skill: the next hit 0.25 s later on average
    assert share == pytest.approx(1 - rate * 0.25)
    share2, how = models.rod_share(ea, stats, other)  # pressed: 0.5 s + its 0.8 s use
    assert share2 == pytest.approx(1 - rate * 1.3) and "pressed" in how
    mods, notes = models.rod_model([ea, other], stats, other)
    assert {(m["name"], m["skill"]) for m in mods} == {("BuffEffect", "Electrocuting Arrow"), ("DebuffEffect", "Electrocuting Arrow")}
    assert all(m["value"] == pytest.approx(-100 * (1 - share2), abs=1e-3) for m in mods)
    assert notes[0]["value"] == pytest.approx(share2, abs=1e-3)
    assert models.rod_model([other], stats, other) == ([], [])


def test_freezes_give_the_elemental_ailment_metas_energy():
    """RULE_AUDIT #2 (MECH41): game files, MetaCastOnElementalAilmentPlayer / MetaElementalInvocationPlayer: 1 Energy per
    Power per Shock or Ignite, 10 per Freeze (centienergy 1000); the boss's Freezes at buildup_rate (before: none)."""
    stats = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 10.0}
    for meta in ("Cast on Elemental Ailment", "Elemental Invocation"):
        gain, how = models.energy_gain(meta, stats, "Frostbolt")
        assert gain == pytest.approx(models.buildup_rate(stats, "Freeze") * 10 * models.BOSS_POWER) and "freezes" in how
    assert models.energy_gain("Cast on Elemental Ailment", {**stats, "FreezeBuildupAvg": 0}, "Frostbolt")[0] == 0


def test_an_ignite_gives_energy_at_its_share_of_the_bosss_ailment_threshold(monkeypatch):
    """MECHB30 (PATCH_CHECK M2-1, an OVERCOUNT before): "Gains {0} Energy per Power of enemies you Ignite ..., modified by
    the percentage of the enemy's Ailment Threshold the Ignite will deal": an Ignite gives Power x (IgniteDPS x
    IgniteDuration / threshold), capped at 100% (UNVERIFIED); a Shock keeps the whole Power."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: 0.5's uncapped share; 1.0's cap in tests/test_r10_mechbb1.py)
    base = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "EnemyAilmentThreshold": 10000.0}
    ignite = {**base, "IgniteChanceOnHit": 100, "IgniteDPS": 500.0, "IgniteDuration": 4.0}
    for meta in ("Cast on Elemental Ailment", "Elemental Invocation"):
        gain, how = models.energy_gain(meta, ignite, "Fireball")
        assert gain == pytest.approx(2.0 * 0.2 * models.BOSS_POWER) and "20%" in how
    big = {**ignite, "IgniteDPS": 50000.0}
    # (MECHB103, R90-1: uncapped, 20x the threshold; the per-hit limit is energy_model's; capped at 1 the switch's row)
    assert models.energy_gain("Cast on Elemental Ailment", big, "Fireball")[0] == pytest.approx(2.0 * 20 * models.BOSS_POWER)
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (MECHB105: its own switch now; the old reading)
    assert models.energy_gain("Cast on Elemental Ailment", big, "Fireball")[0] == pytest.approx(2.0 * models.BOSS_POWER)
    shock = {**base, "ShockChanceOnHit": 100}
    assert models.energy_gain("Cast on Elemental Ailment", shock, "Spark")[0] == pytest.approx(2.0 * models.BOSS_POWER)
    assert models.ignite_energy_share({"IgniteDPS": 1.0, "IgniteDuration": 1.0})[0] == 1.0  # (no threshold read: labelled)


def test_run_and_gun_counts_for_shotgun_and_sequence_fired_skills_while_moving():
    """KeywordPopups Projectile: one projectile in the group hits each target unless otherwise specified; the
    exceptions from GrantedEffectStatSets (projectiles_can_shotgun, projectiles_crossbow_barrage, projectiles_barrage)."""
    line = ["Projectile Attacks have a 10% chance to fire two additional Projectiles while moving"]
    moving = {"Attack", "Projectile", "UsableWhileMoving"}
    galvanic = models.Skill("Galvanic Shards", group=1, attack=True)
    mods, notes = models.run_and_gun_model(line, {"ProjectileCount": 8}, galvanic, moving, False)
    assert mods[0]["scale"] == pytest.approx(2.5) and "8 projectiles" in notes[0]["basis"]  # 2 x 10% over 8
    rapid = models.Skill("Rapid Shot", group=1, attack=True)
    mods, _ = models.run_and_gun_model(line + line, {"ProjectileCount": 1}, rapid, moving, False)
    assert mods == [models.raw_mod("TwoAdditionalProjectilesChance", "BASE", 20.0, "Rapid Shot")]
    assert models.run_and_gun_model(line, {}, galvanic, moving, True)[0] == []  # standing still
    assert models.run_and_gun_model(line, {}, galvanic, {"Attack", "Projectile"}, False)[0] == []  # not used while moving
    arrow = models.Skill("Lightning Arrow", group=1, attack=True)
    mods, notes = models.run_and_gun_model(line, {}, arrow, moving, False)
    # (MECHB44 / MECHB45: the group rule labelled by R35-15: a bow's spread MEDIUM-HIGH, others MEDIUM; an all-hit LOW row)
    assert mods == [] and "one projectile of a group" in notes[0]["basis"] and notes[0]["confidence"] == "MEDIUM"
    bow = models.run_and_gun_model(line, {}, arrow, moving | {"Bow"}, False)[1][0]
    assert bow["confidence"] == "MEDIUM-HIGH" and "R35-15" in bow["basis"] and "Row (LOW)" in bow["basis"]
    assert models.run_and_gun_model([], {}, galvanic, moving, False) == ([], [])


def test_hit_remnants_need_their_condition_and_the_main_skill_s_hits():
    """Sanguine Revelry, Mana Remnants and Life Remnants make one per cooldown + the wait for a qualifying hit, not their
    full 1/cooldown whenever the skill is there (MECH46, FLAT_RATES A1)."""
    from builder.search.assumptions import hit_remnant_rate
    assert hit_remnant_rate("Life Remnants", {"Speed": 2.0, "HitChance": 100})[0] == pytest.approx(1 / (3 + 0.5))
    assert hit_remnant_rate("Life Remnants", {})[0] == 0.0  # no hits, no Remnants
    assert hit_remnant_rate("Sanguine Revelry", {"Speed": 2.0, "HitChance": 100})[0] == 0.0  # no Bleed on the boss
    bleed = {"Speed": 2.0, "HitChance": 100, "BleedChancePerHit": 100, "BleedDuration": 5}
    assert hit_remnant_rate("Sanguine Revelry", bleed)[0] == pytest.approx(1 / (2 + 0.5))
    assert hit_remnant_rate("Mana Remnants", {**bleed, "CritChance": 50})[0] == 0.0  # crits, but no Elemental Ailment
    ignite = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "IgniteChancePerHit": 100, "IgniteDuration": 4}
    rate, how = hit_remnant_rate("Mana Remnants", ignite)
    assert rate == pytest.approx(1 / (2 + 1 / (2 * 0.5))) and "Ignited 100%" in how


def test_a_chill_lasts_8_s_on_the_boss_or_pob_s_chill_duration():
    """KeywordPopups Chill: 2 s on players, 8 s on non-players by default (MECHC2, the manager's ruling; was 2 s). PoB's
    ChillDuration, with the build's Chill Duration lines, wins when it has one."""
    from builder.search.assumptions import hit_remnant_rate, CHILL_SECONDS
    assert CHILL_SECONDS == 8.0
    chill = {"Speed": 1.0, "HitChance": 100, "CritChance": 100, "ChillChanceOnHit": 10}
    up = 1 - 0.9 ** 8  # 1 hit/s at 10% for 8 s
    rate, how = hit_remnant_rate("Mana Remnants", chill)
    assert rate == pytest.approx(1 / (2 + 1 / up)) and "8 s" in how
    rate, how = hit_remnant_rate("Mana Remnants", {**chill, "ChillDuration": 12})
    assert rate == pytest.approx(1 / (2 + 1 / (1 - 0.9 ** 12))) and "12 s" in how


@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_archon_of_the_blizzard_waits_for_a_gap_in_the_boss_s_landing_hits(monkeypatch):
    """Energy Shield Recharge needs `delay` s with no damage: every landing boss hit restarts it (MECH46, FLAT_RATES A8:
    was a flat 2 x delay)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MODEL25: the 0.5 red flash, no evade; the 1.0 one is evadable: tests/test_model25_red_flash_10.py)
    import math
    # (Ignite-immune here: the damage over time the boss's hits leave is the next test's, MECHC6)
    base = {"EnergyShield": 1000, "EnergyShieldRechargeDelay": 4.0, "enemySkillTime": 0.7, "IgniteAvoidChance": 100}
    blizzard = lambda stats: next(s for s in models.archon_sources(stats, set()) if s.name == "Archon of the Blizzard")
    rate = 1 / 0.7
    assert blizzard(base).wait == pytest.approx(math.expm1(rate * 4.0) / rate)  # ~209 s: hit often, rarely recharges
    # (MECHC5: 7 of the Arbiter of Ash's 20 skills can't be evaded or blocked; Atziri's phase 1 has none)
    dodgy = dict(base, EvadeChance=50, EffectiveBlockChance=50)
    land = rate * (0.35 + 0.65 / 4)
    assert blizzard(dodgy).wait == pytest.approx(math.expm1(land * 4.0) / land)
    phase1 = dict(dodgy, _boss="Atziri, the Red Queen")
    q = rate / 4
    # (MECHD35, AUDIT78 A67-138) 1.0 (1.0.0 notes line 544): Corrupted Blood is no longer damage over time, so it no
    # longer holds Energy Shield Recharge off (MECHD34 1a87d405d): her landing hits restart the delay alone
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert blizzard(phase1).wait == pytest.approx(math.expm1(q * 4.0) / q)
    # 0.5: her Corrupted Blood, 1 of 28 hits leaves 3 s more (MECHC6)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert blizzard(phase1).wait == pytest.approx((27 / 28 * math.exp(q * 4.0) + 1 / 28 * math.exp(q * 7.0) - 1) / q)
    assert blizzard(dict(base, EvadeChance=100, _boss="Atziri, the Red Queen")).wait == pytest.approx(4.0)  # never hit
    assert blizzard(dict(base, EvadeChance=100)).wait > 4.0  # the Arbiter's red-flash hits still land


def test_the_bosss_ignites_delay_energy_shield_recharge(arbiter_default, monkeypatch):
    """MECHC6 (RESEARCH21 #126): an Ignite from a landed Fire hit keeps removing Energy Shield for 4 s x your Ignite
    duration, so Recharge needs delay + 4 s after it; headline every landed Fire hit Ignites (LOW), less your Ignite
    avoidance, with the "none" figure in the text."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (TRAIN178: GAP3 1c47d5d35's 1.0 values move this; 1.0's in test_gap3)
    import math
    from builder.search import boss_hits

    stats = {"EnergyShield": 1000, "EnergyShieldRechargeDelay": 4.0, "enemySkillTime": 1.0, "EvadeChance": 100}
    land = 7 / 20  # (the Arbiter's red-flash hits)
    p = 17 / 24  # (his Fire hits)
    wait = (1 - p) * math.exp(land * 4.0) + p * math.exp(land * 8.0) - 1
    assert boss_hits.recharge_wait(stats, 4.0, land) == pytest.approx(wait / land)
    assert boss_hits.recharge_wait(stats, 4.0, land, ignite=False) == pytest.approx(math.expm1(land * 4.0) / land)
    half = boss_hits.recharge_wait({**stats, "IgniteAvoidChance": 50, "SelfIgniteDuration": 50}, 4.0, land)
    assert half == pytest.approx(((1 - p / 2) * math.exp(land * 4.0) + p / 2 * math.exp(land * 6.0) - 1) / land)
    text = next(s for s in models.archon_sources(stats, set()) if s.name == "Archon of the Blizzard").basis
    assert "Ignite on 71% of landed hits" in text and "if none did" in text and "grounds" in text  # (no threshold read)
    assert boss_hits.es_dot({"_boss": "Zarokh, the Temporal"}) == []  # (Physical only: no Fire hits)


def test_a_flask_or_charm_counts_whole_only_at_full_uptime():
    """MECHC7 (AUDIT19 A19-1): flasks.ACTIVE_UPTIME is the conditions' FULL_UPTIME (99.5%), not 90%."""
    from builder.search import conditions, flasks

    assert flasks.ACTIVE_UPTIME == conditions.FULL_UPTIME


@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_the_bosss_fire_hits_ignite_you_by_flammability_against_your_ailment_threshold(monkeypatch):
    """MECHC7 (AUDIT21 A21-1): KeywordPopups Flammability: 1% Ignite chance per 5% of your Ailment Threshold dealt as Fire,
    stacking over 8 s, raised by the boss skill's increased Ignite chance; a CI build with no other Ailment Threshold
    source (threshold ~0) Ignites every time (A22-4: Energy Shield, Evasion, Dexterity and flat threshold lines raise it,
    and ignite_chance reads PoB's AilmentThreshold, so those builds are computed right)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (TRAIN178: GAP3 1c47d5d35's 1.0 values move this; 1.0's in test_gap3)
    import math
    from builder.search import boss_hits

    stats = {"EnergyShield": 1000, "EnergyShieldRechargeDelay": 4.0, "enemySkillTime": 1.0, "EvadeChance": 100,
             "AilmentThreshold": 5000, "FireTakenHit": 1000, "Life": 10000}
    land = 7 / 20
    per_hit = 1000 / 5000 * 0.2 * (1 + 20 / 17 / 100)
    chance = per_hit * (1 + land * 17 / 24 * 4)  # (Flammability on players: 4 s, patch 0.3.0; MECH75)
    assert boss_hits.ignite_chance(stats, land)[0] == pytest.approx(chance)
    p = 17 / 24 * chance
    wait = ((1 - p) * math.exp(land * 4.0) + p * math.exp(land * 8.0) - 1) / land
    assert boss_hits.recharge_wait(stats, 4.0, land) == pytest.approx(wait)
    assert boss_hits.ignite_chance({**stats, "AilmentThreshold": 0.5, "Life": 1}, land)[0] == 1.0  # (CI)
    no_read = {k: v for k, v in stats.items() if k != "AilmentThreshold"}
    assert boss_hits.ignite_chance(no_read, 0.0)[0] == pytest.approx(per_hit)  # (half of Life: 5,000)
    atziri = boss_hits.ignite_chance({**stats, "_boss": "Atziri, the Red Queen"}, 0.0)[0]
    assert atziri == pytest.approx(0.04 * (1 + 80 / 10 / 100))
    text = next(s for s in models.archon_sources(stats, set()) if s.name == "Archon of the Blizzard").basis
    assert "Ailment Threshold" in text and "if none did" in text


def test_a_meta_triggered_curse_or_mark_is_up_at_the_meta_s_trigger_rate(monkeypatch):
    """MECH46 (FLAT_RATES A5): a curse or Mark in an Energy meta is applied at the meta's trigger rate (energy_model),
    not always up."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    gems = {"Elemental Weakness": {"skillTypes": ["Spell", "AppliesCurse"]}, "Cast on Critical": {"skillTypes": ["Meta"]}}
    meta = [{"enabled": True, "gems": [{"name": "Cast on Critical", "support": False},
                                       {"name": "Elemental Weakness", "support": False}]}]
    (use,) = models.curse_uses(meta, gems, {}, 8.0, [], {"Elemental Weakness": 0.05})
    assert use.share == pytest.approx(0.05 * models.CURSE_DURATION) and "0.050" in use.how
    (use,) = models.curse_uses(meta, gems, {}, 8.0, [], {"Elemental Weakness": 1.0})
    assert use.share == 1.0
    (use,) = models.curse_uses(meta, gems, {}, 8.0)  # no model's rate: the labelled assumption stays
    assert use.share == 1.0 and "LOW" in use.how
    mark = Skill(name="Sniper's Mark", group=1, triggered=True, cast_time=0.5)
    coc = Skill(name="Cast on Critical", group=1, energy=True)
    use = models.mark_use(mark, [mark, coc], rates={"Sniper's Mark": 0.25})
    assert use.period == pytest.approx(4.0) and not use.on_demand
    assert models.mark_use(mark, [mark, coc], rates={"Sniper's Mark": 0.0}).period == math.inf


def test_a_repeat_does_not_echo_but_its_use_still_does():
    """KeywordPopups Cascadable: "A Cascadable Spell that Repeats will not Cascade or Echo while Repeating" (MECH46,
    FLAT_RATES C8; MECH47 narrowed it to "while Repeating"): the use still Echoes, its Repeat doesn't, so the two ledger
    lines' product is corrected to 1 + .95(r + e)."""
    texts = ["Repeatable Spells have 20% chance to Repeat", "Cascadable Spells have 20% chance to Echo"]
    both = {"Spell", "Multicastable", "Cascadable"}
    mods, notes = models.repeat_echo_model(texts, both, set())
    want = (1 + 0.95 * (0.2 + 0.2)) / (1.19 * 1.19)  # x1.380 in all
    assert mods[0]["scale"] == pytest.approx(100 * (want - 1), abs=1e-3) and notes[0]["value"] == pytest.approx(want, abs=1e-4)
    assert models.repeat_echo_model(texts, {"Spell", "Cascadable"}, set()) == ([], [])  # can't Repeat: nothing to fix
    assert models.repeat_echo_model(texts[:1], both, set()) == ([], [])
    assert models.repeat_echo_model(texts, both, {"now-and-again-echo"}) == ([], [])
    # KeywordPopups Repeat: "Triggered skills, Instant skills, and Channelling skills cannot Repeat" (MECHB2, with COV6's
    # RepeatableSpell condition): no Repeat counted, so no Repeat-Echo to take back either
    assert models.repeat_echo_model(texts, both, set(), models.Skill("Spark", spell=True, triggered=True)) == ([], [])
    assert models.repeat_echo_model(texts, both | {"Instant"}, set(), models.Skill("Spark", spell=True)) == ([], [])
    assert models.repeat_echo_model(texts, both | {"Channel"}, set()) == ([], [])
    assert models.repeat_echo_model(texts, both, set(), models.Skill("Spark", spell=True))[0]


def test_a_capped_press_takes_its_use_time_not_pobs_post_cap_time():
    # (MECHB46, probe POE2T4683) PoB's Time after the cooldown cap is the cooldown: a Warcry on its 8 s cooldown took 8 s
    cry = {"index": 2, "name": "Fortifying Cry", "speed": 1 / 8.019, "cooldown": 8.019, "castTime": 0.8, "time": 8.019}
    assert models.press_action(cry) == pytest.approx(0.8)
    assert models.press_action({**cry, "time": 0.5}) == pytest.approx(0.5)  # (a real use time, HitTime: kept)
    assert models.press_action({**cry, "castTime": 0, "time": 8.019}) == 0.0  # (an instant skill)
    assert models.press_action({**cry, "speed": 0.5, "cooldown": 0}) == pytest.approx(2.0)  # (not capped: 1/speed)
    # (MECHB47) PoB's pre-cap CastRate, where the bridge has it, is the use time exactly (warcry speed counted)
    assert models.press_action({**cry, "castRate": 1 / 0.6}) == pytest.approx(0.6)
    assert models.press_action({**cry, "speed": 0.5, "cooldown": 0, "castRate": 0.5}) == pytest.approx(2.0)
    # (MECHB47) a chosen-rate Warcry is held to its castRate, not PoB's doubly slowed Speed; other skills to Speed
    cry2 = {"index": 3, "name": "Seismic Cry", "speed": 1 / 2.99, "castRate": 1 / 1.547, "warcry": True}
    assert models.press_use_rate(cry2, 0.5)[0] == pytest.approx(0.5)
    assert models.press_use_rate({**cry2, "warcry": None}, 0.5)[0] == pytest.approx(1 / 2.99)
    # (POE2T4710) an uncapped Warcry (Ancestral Cry): PoB's Speed counts the action speed twice, the castRate once
    assert models.press_action({**cry, "speed": 1 / 2.99, "cooldown": 0, "castRate": 1 / 1.547}) == pytest.approx(1.547)


def test_snap_needs_an_ailment_and_its_presses_cost_the_main_skill_time():
    """MECH46 (FLAT_RATES A14): Snap's Remnants only when an Ignite, Shock or Freeze is on the boss to Consume; a non-main
    Snap / Frost Bomb pressed for its Remnants costs the main skill its cast time, in Full DPS or not."""
    from builder.search.assumptions import REMNANT_SOURCES, Assumptions, snap_found
    assert snap_found({"Speed": 2.0, "HitChance": 100})[0] == 0.0
    found, how = snap_found({"Speed": 2.0, "HitChance": 100, "IgniteChancePerHit": 100, "IgniteDuration": 4})
    assert found == pytest.approx(1.0) and "Ignited" in how

    class Ctx:
        gems = {}

    class Build:
        ctx = Ctx()

        def __init__(self, stats):
            self.stats = stats

        def call(self, method, **kw):
            return {"stats": self.stats, "useRates": {"rates": []}}[method]  # (MECHR59: no row: the base cast time)

        def main_group(self):
            return {"index": 1}

        def groups(self):
            return []

    skills = [{"name": "Snap", "disabled": False, "group": 2, "castTime": 0.5, "cooldownRecovery": 1.0},
              {"name": "Frost Bomb", "disabled": False, "group": 3, "castTime": 1.0, "cooldownRecovery": 1.0}]
    a = Assumptions(Build({"Speed": 2.0, "HitChance": 100}))
    mods, notes = a.remnant_presses(skills, "Transmutation Explosion")
    busy = REMNANT_SOURCES["Frost Bomb"][0] * 1.0  # (no ailment: Snap isn't pressed)
    assert mods[0]["scale"] == pytest.approx(-100 * busy, rel=1e-4) and "Frost Bomb" in notes[0]["basis"]
    a = Assumptions(Build({"Speed": 2.0, "HitChance": 100, "IgniteChancePerHit": 100, "IgniteDuration": 4}))
    mods, _ = a.remnant_presses(skills, "Transmutation Explosion")
    # (MECHB105, SNAP_OWN_CUT: Snap's own last consumption, 1 s immune then 2 Ignites a second: found 99.8%, not 100%)
    ignited = {"Speed": 2.0, "HitChance": 100, "IgniteChancePerHit": 100, "IgniteDuration": 4}
    snap_share = snap_found(ignited, REMNANT_SOURCES["Snap"][0])[0]
    assert 0.99 < snap_share < 1.0
    assert mods[0]["scale"] == pytest.approx(-100 * (busy + REMNANT_SOURCES["Snap"][0] * 0.5 * snap_share), rel=1e-4)
    assert a.remnant_presses(skills[:1], "Snap") == ([], [])  # Snap as the main skill: no press cost of its own


def test_a_named_event_takes_the_builds_own_rate_not_the_4s_default():
    """FLAT_RATES A3 (MECH47): a line that names a Warcry / Totem / Mark event without its rate reads the build's own
    skills of that kind (conditions.event_rates): none in the build gives 0, not one per 4 s; a Warcry in a group runs
    on its cooldown; a main skill of that kind at its speed. Other wordings read 0, noted (MECHC54: was a 4 s default)."""
    from builder.search import conditions
    text = "Gain a Power Charge when you use a Warcry"
    gems = {"Infernal Cry": {"skillTypes": ["Warcry", "Cooldown"]}, "Spark": {"skillTypes": ["Spell"]}}
    groups = [{"index": 1, "enabled": True, "gems": [{"name": "Spark"}]}]
    calls = []
    rates = lambda idx: calls.append(idx) or [{"index": 2, "cooldown": 8.0, "speed": 1.2}]
    none = conditions.event_rates(groups, gems, "Spark", {"Spell"}, 2.0, rates, [text])
    assert none["Warcry"][0] == 0.0 and calls == []
    assert conditions._charge_rate(text, "Power", {"Speed": 2.0, "_events": none})[0] == 0.0
    groups.append({"index": 2, "enabled": True, "gems": [{"name": "Infernal Cry"}]})
    one = conditions.event_rates(groups, gems, "Spark", {"Spell"}, 2.0, rates, [text])
    assert one["Warcry"][0] == pytest.approx(1 / 8) and calls == [[2]]
    assert conditions._charge_rate(text, "Power", {"Speed": 2.0, "_events": one})[0] == pytest.approx(1 / 8)
    main = conditions.event_rates(groups, gems, "Infernal Cry", {"Warcry"}, 0.5, rates, [text])
    assert main["Warcry"][0] == 0.5
    other = conditions._charge_rate("Gain a Frenzy Charge when you use a Life Flask", "Frenzy", {"Speed": 2.0, "_events": one})
    # (MECHC54, the flat-rate audit: no 4 s default any more; an event the build gives no rate for reads 0, noted)
    assert other[0] == 0.0 and "isn't modelled: 0" in other[1]
    assert conditions.event_rates(groups, gems, "Spark", {"Spell"}, 2.0, rates, ["10% increased Damage"]) == {}


def test_flask_use_ignites_and_reaching_maximum_read_the_build_not_4s():
    """MECH48 (FLAT_RATES A3, rest): a flask's or charm's own "on use" line reads that item's uses (generated charges /
    charges per use, at most once per its effect; a kill-triggered charm 0); "when you use a Flask" the build's flasks;
    "if an Attack Ignites" the main Attack's hits x Ignite chance (0 for a Spell); "on reaching maximum Power Charges"
    0 while nothing spends them, gains / maximum when all are lost on reaching it."""
    from builder.search import conditions, flasks
    gain = flasks.Charges(flask=1.0, boss_hits=1.0, taken_hit=500.0)  # (MECHC31: a Life flask needs Life missing)
    flask = {"kind": "Flask", "chargesUsed": 10, "duration": 2.0}
    assert flasks.uses_per_second(flask, gain, "Ruby Flask", "Life")[0] == pytest.approx(0.1)
    # Life / Mana flask effects queue (RESEARCH A5-6; MECHC3, merged in MECHC4): capped by charges only, not 1 / effect
    assert flasks.uses_per_second({**flask, "chargesUsed": 1}, gain, "Ruby Flask", "Life")[0] == pytest.approx(1.0)
    charm = {"kind": "Charm", "chargesUsed": 10, "duration": 2.0, "gainBase": 1.0}
    assert flasks.uses_per_second(charm, gain, "Golden Charm\nUsed when you Kill a Rare or Unique enemy", None)[0] == 0
    on_use = "Gain 1 Endurance Charge on use"
    stats = {"Speed": 2.0, "_item_uses": {on_use: (0.1, "Charm 1")}}
    assert conditions._charge_rate(on_use, "Endurance", stats)[0] == pytest.approx(0.1)
    three = "Gain 3 Power Charge on use"  # (three per use: the count was dropped before MECH48)
    assert conditions._charge_rate(three, "Power", {"Speed": 2.0, "_item_uses": {three: (0.1, "Charm 1")}})[0] == pytest.approx(0.3)
    events = {"Flask": (0.3, "two"), "LifeFlask": (0.1, "one"), "ManaFlask": (0.2, "one")}
    life = conditions._charge_rate("Gain a Frenzy Charge when you use a Life Flask", "Frenzy", {"Speed": 2.0, "_events": events})
    assert life[0] == pytest.approx(0.1)
    ignites = "Gain a Frenzy Charge if an Attack Ignites an Enemy"
    # (FIX1, U324: a hit's own 2% and the 16% that stand on the boss: 8 s x 1 hit/s x 2%)
    attack = {"Speed": 2.0, "HitChance": 50, "IgniteChancePerHit": 2, "_main_types": {"Attack"}}
    assert conditions._charge_rate(ignites, "Frenzy", attack)[0] == pytest.approx(0.18)
    assert conditions._charge_rate(ignites, "Frenzy", {**attack, "_main_types": {"Spell"}})[0] == 0.0
    reach = "Gain a Frenzy Charge on reaching Maximum Power Charges"
    held = {"Speed": 2.0, "PowerChargesMax": 4, "CritChance": 50, "_texts": [reach, "Gain a Power Charge on Critical Hit"]}
    assert conditions._charge_rate(reach, "Frenzy", held)[0] == 0.0  # (reached once, then held)
    lost = {**held, "_texts": held["_texts"] + ["Lose all Power Charges on reaching maximum Power Charges"]}
    assert conditions._charge_rate(reach, "Frenzy", lost)[0] == pytest.approx(1.0 / 4)  # (1 crit/s / 4)


def test_rage_on_melee_hit_needs_a_melee_main_skill():
    """MECH48 (catalog Melee Hit / Melee Axe Hit, 'PoB: wrong'): PoB drops the melee restriction of "Gain N Rage on Melee
    Hit"; our rate read the main skill's hits whatever it was. A Spell gains none; a Melee Axe Hit line needs an Axe."""
    from builder.search import conditions
    stats = {"Speed": 2.0, "HitChance": 100, "_main_types": {"Attack", "Melee"}, "_weapon": "One Handed Axe",
             "_weapon_types": ["One Handed Axe"]}
    assert conditions._rage_gain("Gain 2 Rage on Melee Hit", stats, True)[0] > 0
    assert conditions._rage_gain("Gain 2 Rage on Melee Hit", {**stats, "_main_types": {"Spell"}}, True)[0] == 0.0
    assert conditions._rage_gain("Gain 1 Rage on Melee Axe Hit", stats, True)[0] > 0
    assert conditions._rage_gain("Gain 1 Rage on Melee Axe Hit", {**stats, "_weapon": "Two Handed Mace", "_weapon_types": ["Two Handed Mace"]}, True)[0] == 0.0
    # (MECHC2: either slot counts: an Axe in Weapon 2 still gains it)
    assert conditions._rage_gain("Gain 1 Rage on Melee Axe Hit", {**stats, "_weapon": "Two Handed Mace",
                                 "_weapon_types": ["Two Handed Mace", "One Handed Axe"]}, True)[0] > 0


def test_a_charge_consumer_beside_the_main_skill_uses_its_groups_rate():
    """FLAT_RATES A4 (MECH48): a charge consumer or Rage spender beside the main skill is used at its own group's rate
    (cooldown, else duration, else the search's chosen press rate, else 0: MECH56, the user's "search picks the rate"),
    not one use per 4 s or per 5 s."""
    from types import SimpleNamespace
    from builder.search import conditions
    assert conditions.skill_use_rate({"cooldown": 8.0, "speed": 1.0})[0] == pytest.approx(1 / 8)
    assert conditions.skill_use_rate({"duration": 2.0, "speed": 0.25})[0] == pytest.approx(0.25)  # (capped by its speed)
    each, why, low = conditions.skill_use_rate({"name": "Shout", "speed": 2.0})
    assert each == 0.0 and low and "0 presses" in why
    each, why, low = conditions.skill_use_rate({"name": "Shout", "speed": 2.0}, {"Shout": 0.5})
    assert each == pytest.approx(0.5) and not low and "the search chose" in why
    assert conditions.skill_use_rate({"name": "Shout", "speed": 0.2}, {"Shout": 0.5})[0] == pytest.approx(0.2)

    class Fake:
        objective = SimpleNamespace(press_choices={"Loner": 0.25})

        def call(self, name, indices=()):
            return {"rates": [{"index": 3, "cooldown": 10.0, "speed": 1.0}, {"index": 5, "name": "Pressed", "speed": 1.0}]}

    resolver = conditions.Conditions.__new__(conditions.Conditions)
    resolver.build = Fake()
    groups = [{"index": 3, "enabled": True, "gems": [{"name": "Charged Staff"}]},
              {"index": 4, "enabled": False, "gems": [{"name": "Other"}]},
              {"index": 5, "enabled": True, "gems": [{"name": "Pressed"}]}]
    assert resolver._group_uses(groups, {"Charged Staff", "Other", "Pressed"}) == {
        "Charged Staff": pytest.approx(0.1), "Pressed": 0.0}
    # (a skill no group rate covers: the chosen rate, else 0; before, one use per 5 s)
    assert resolver._chosen_use("Loner") == pytest.approx(0.25) and resolver._chosen_use("Other") == 0.0
    # Marks and other "you use" events read the chosen rate too, else 0
    gems = {"Mark X": {"skillTypes": ["Mark"]}}
    mark_groups = [{"index": 7, "enabled": True, "gems": [{"name": "Mark X"}]}]
    mark_rates = lambda idx: [{"index": 7, "name": "Mark X", "speed": 2.0}]
    text = ["Gain a Power Charge when a Mark activates"]
    assert conditions.event_rates(mark_groups, gems, "Spark", {"Spell"}, 2.0, mark_rates, text)["Mark"][0] == 0.0
    assert conditions.event_rates(mark_groups, gems, "Spark", {"Spell"}, 2.0, mark_rates, text,
                                  {"Mark X": 1.0})["Mark"][0] == pytest.approx(1.0)


def test_a_bucklers_granted_parry_is_recognised():
    """conditions.PARRY_GRANT held two backspace characters for its word boundaries (since 101ad14), so it never matched a
    Buckler's "Grants Skill: Parry" (MECH47)."""
    from builder.search import conditions
    assert conditions.PARRY_GRANT.search("Grants Skill: Level 20 Parry")
    assert not conditions.PARRY_GRANT.search("Grants Skill: Level 20 Parrying Stance")


def test_infusion_consumed_recently_from_the_builds_consumers_and_supply():
    """MECH49: "if you have consumed an Elemental Infusion Recently" (Empowering Infusions, Infused Spell Damage) was set
    by nothing (an undercount). Its box is on at 1 - e^(-consumed per second x 4 s), weighed by that share; no consumer
    or no supply: 0 with its reason."""
    from builder.search import conditions

    import math

    assert conditions._infusion_recently([], {}) == (0.0, "")
    assert conditions._infusion_recently([], {"_infusion_consumed": (0.0, "no skill of the build consumes Infusions: 0")}) \
        == (0.0, "no skill of the build consumes Infusions: 0")
    on, basis, up = conditions._infusion_recently([], {"_infusion_consumed": (0.25, "Frost Bomb")})
    assert on and up == pytest.approx(1 - math.exp(-1.0)) and "Frost Bomb" in basis and "LOW" in basis
    var = next(c for c in conditions.CONDITIONS if c.var == "conditionInfusionConsumedRecently")
    assert var.value_fn is conditions._infusion_recently
    assert conditions.INFUSION_CONSUMED.search("35% increased Spell Damage if you have consumed an Elemental Infusion Recently")


def test_infusion_consumers_match_the_game_files():
    """INFUSION_CONSUMERS is every player skill whose stat set holds active_skill_consumes_(a_)<element>_infusion
    (GrantedEffectStatSets), named as its ActiveSkills entry; skipped without the export."""
    from builder.search import conditions

    import json
    import re
    from pathlib import Path

    roots = sorted((Path(__file__).resolve().parents[1] / "data").glob("game-*/tables"))
    if not roots or not (roots[-1] / "GrantedEffectStatSets.json").exists():
        pytest.skip("no game-file export; run `python -m builder.data.gamefiles`")

    def rows(name):
        data = json.loads((roots[-1] / f"{name}.json").read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data["rows"]

    stats = rows("Stats")
    consume = {i: m.group(1).capitalize() for i, r in enumerate(stats)
               if (m := re.fullmatch(r"active_skill_consumes_(?:a_)?(\w+)_infusion", r["Id"]))}
    found = {}
    for r in rows("GrantedEffectStatSets"):
        if not r["Id"].endswith("Player"):
            continue
        ids = [x for k in ("ImplicitStats", "ConstantStats") for x in r.get(k) or [] if isinstance(x, int)]
        if els := {consume[i] for i in ids if i in consume}:
            found[r["Id"]] = els
        # (R10 MODEL16, A67-162) a skill's infused form "<Skill><Element>InfusedPlayer" (1.0 Spark: SparkColdInfusedPlayer,
        # no consume stat) marks the skill a consumer of that element
        if m := re.fullmatch(r"(\w+?)(Fire|Cold|Lightning|Chaos)InfusedPlayer", r["Id"]):
            found.setdefault(m.group(1) + "Player", set()).add(m.group(2))
    effects = {g["Id"]: g for g in rows("GrantedEffects")}
    actives = rows("ActiveSkills")
    named = {}
    for set_id, els in found.items():
        effect = effects.get(set_id)
        name = actives[effect["ActiveSkill"]]["DisplayedName"] if effect and isinstance(effect.get("ActiveSkill"), int) else None
        name = {"Empowered Sparks": "Spark"}.get(name, name)
        named.setdefault(name, set()).update(e for e in els if e != "Verisium")
    # (R10 MODEL14) the list for the export's own game version: 1.0 (build 27312575 on) INFUSION_CONSUMERS_10, else 0.5's;
    # unreleased "[DNT]" skills never reach a build, so they're left out of both
    build_no = int(re.sub(r"\D", "", roots[-1].parent.name) or 0)
    expected = conditions.INFUSION_CONSUMERS_10 if build_no >= 27312575 else conditions.INFUSION_CONSUMERS_05
    named = {n: e for n, e in named.items() if not (n or "").startswith("[DNT]")}
    assert set(named) == set(expected)
    for name, els in named.items():
        assert els == set(expected[name]), name


def test_divinity_from_the_builds_divine_charge_gain():
    """MECH49: Divinity ("on reaching maximum Divine Charges") was set by nothing. 10 charges at 2 landed hits/s fill in
    5 s, inside Divinity's 10 s: always up; at 0.5/s they fill in 20 s: half the fight; no "Lose all" line: held at the
    maximum, reached once: 0."""
    from builder.search import conditions

    lines = ["+10 to maximum Divine Charges", "Gain a Divine Charge on Hit",
             "You gain Divinity for 10 seconds on reaching maximum Divine Charges",
             "Lose all Divine Charges when you gain Divinity"]
    assert conditions._divinity([], {"Speed": 2.0}) == (0.0, "")
    on, _, up = conditions._divinity(lines, {"Speed": 2.0, "HitChance": 100})
    assert on and up == 1.0
    assert conditions._divinity(lines, {"Speed": 1.0, "HitChance": 50})[2] == pytest.approx(0.5)
    assert conditions._divinity(lines[:3], {"Speed": 2.0})[0] == 0.0
    assert conditions._divinity(lines[1:], {"Speed": 2.0})[0] == 0.0


def test_a_granted_skill_pob_builds_nothing_for_is_noted_not_dropped(monkeypatch):
    """MECH49: Dark Pact, Queen's Procession, His Dark Horizon, His Grave Command (no skill file in PoB) counted 0 in
    silence; now each granted one PoB built nothing for gets a labelled 'not counted' note."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (TRAIN178: GAP3 1c47d5d35's 1.0 values move this; 1.0's in test_gap3)
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    lines = [{"source": "item:Weapon 1", "text": "Grants Skill: Level (1-20) Dark Pact"},
             {"source": "passive:Devotion to the King", "text": "Grants Skill: Queen's Procession"},
             {"source": "item:Weapon 2", "text": "Grants Skill: Level 20 Parry"}]
    fake = SimpleNamespace(build=SimpleNamespace(call=lambda name, **_: {"lines": lines}))
    notes = Assumptions.unbuilt_grants(fake, [{"name": "Parry"}])
    # (MECH88: Queen's Procession and Dark Pact get their own rows, still 0 and labelled an undercount)
    assert [n["label"] for n in notes] == ["Dark Pact: a cast on the boss*",
                                           "Queen's Procession: the locust swarm while sprinting*"]
    assert all(n["value"] == 0 and "undercount" in n["basis"] for n in notes)


def test_living_bomb_explodes_when_the_build_deals_twice_the_boss_ailment_threshold():
    """MECHC1 (FLAT_RATES A11; before, one seed every 5 s for any build). LivingBombPlayer: one seed, 15 s, exploding at
    200% of the Ailment Threshold; a seed that runs out first doesn't explode (MECHC26, PATCH_CHECK Q-C1: 0.3.0 "No
    longer explodes at the end of its duration"; before, counted as exploding then: an overcount)."""
    from builder.search.assumptions import living_bomb_rate

    rate, how = living_bomb_rate({"EnemyAilmentThreshold": 100000, "CombinedDPS": 50000}, 1.0)
    assert rate == pytest.approx(1 / 5) and "4.0 s" in how  # 1 s cast + 200,000 / 50,000
    slow, how = living_bomb_rate({"EnemyAilmentThreshold": 100000, "CombinedDPS": 5000}, 1.0)
    assert slow == 0.0 and "doesn't explode" in how  # 40 s needed, 15 s to do it in
    assert living_bomb_rate({"EnemyAilmentThreshold": 100000, "CombinedDPS": 200000 / 15}, 1.0)[0] == pytest.approx(1 / 16)
    assert living_bomb_rate({"EnemyAilmentThreshold": 100000, "CombinedDPS": 0}, 1.0)[0] == 0


def test_a_concoction_is_thrown_as_often_as_its_mana_flask_charges_allow():
    """Each Concoction throw consumes 5 Mana Flask charges (game files, flask_throw_base_charges_used, MECHC2); PoB throws
    at will. On a lone boss the flask refills only by generation: no flask or no generation, no throws."""
    from builder.search.flasks import THROW_CHARGES, Charges, charge_use_rate
    assert set(THROW_CHARGES.values()) == {5} and len(THROW_CHARGES) == 5
    flask = {"kind": "Flask", "chargesMax": 75, "chargesUsed": 15, "duration": 3}
    assert charge_use_rate(None, Charges(), "Mana", 5)[0] == 0.0
    rate, how = charge_use_rate(flask, Charges(), "Mana", 5)
    assert rate == 0.0 and "gains no charges" in how
    rate, how = charge_use_rate(flask, Charges(mana_flask=1.0, flask_gain_inc=50), "Mana", 5)
    assert rate == pytest.approx(1.5 / 5) and "1.50 charges/s" in how


def test_returning_projectiles_hit_a_lone_boss_again_only_after_piercing_it():
    """MECHB1 (FIX_QUEUE chain / fork / split / pierce / return): KeywordPopups Return; a returned projectile hits the boss
    again only if it pierced it on the way out (LOW), its after-pierce lines applied; Drillneck never returns off one boss."""
    proj = {"Spell", "Projectile", "Cold"}
    frost = models.Skill("Frostbolt", group=1, spell=True)
    gems = [{"name": "Frostbolt", "quality": 20}, {"name": "Breachlord's Amalgam"}, {"name": "Pierce I"}]
    mods, notes = models.return_model([], {"PierceCount": 1}, frost, proj, gems, set())
    assert mods == [models.line("1% more Damage", 100 * 0.8 * 1.2, skill="Frostbolt")]  # Pierce I -20%, quality +20%
    assert notes[0]["confidence"] == "MEDIUM" and "R59-1" in notes[0]["basis"]
    mods, notes = models.return_model([], {"PierceCount": 0}, frost, proj, gems[:2], set())
    assert mods == [] and notes[0]["value"] == 0  # stops on the boss: no second hit
    mods, _ = models.return_model([], {"PierceCount": 0.5}, frost, proj, gems[:2], set())
    assert mods[0]["scale"] == pytest.approx(60.0)  # 50% pierce chance x quality 20%
    assert models.return_model([], {"PierceCount": 1}, frost, {"Spell", "Projectile", "Fire"}, gems[1:2], set()) == ([], [])
    arrow = models.Skill("Lightning Arrow", group=1, attack=True)
    bow = {"Attack", "Projectile", "Lightning"}
    cadiro = ["Each Arrow fired is a Crescendo, Splinter, Reversing, Diamond, Covetous, or Blunt Arrow"]
    mods, _ = models.return_model(cadiro, {"PierceCount": 0}, arrow, bow, [], {"Bow"})
    assert mods[0]["scale"] == pytest.approx(100 / 6, rel=1e-4)  # Reversing Arrows pierce all targets
    assert models.return_model(cadiro, {"PierceCount": 1}, arrow, bow, [], {"Crossbow"}) == ([], [])  # not arrows
    iron = ["Arrows Return if they have Pierced a target which had Fully Broken Armour"]
    mods, _ = models.return_model(iron, {"PierceCount": 1}, arrow, bow, [], {"Bow"})
    assert mods == [models.line("1% more Damage against Enemies with Fully Broken Armour", 100.0, skill="Lightning Arrow")]
    drill = ["Attack Projectiles Return if they Pierced at least 3 times"]
    mods, notes = models.return_model(drill, {"PierceCount": 5}, arrow, bow, [], {"Bow"})
    assert mods == [] and notes[0]["value"] == 0 and "once" in notes[0]["basis"]
    soaring = models.Skill(models.SOARING_MIDNIGHT, group=1, attack=True)
    mods, _ = models.return_model([], {"PierceCount": 3}, soaring, {"Attack", "Projectile"}, [], {"Shield"})
    assert mods[0]["scale"] == pytest.approx(100.0)


def test_hazards_set_off_in_their_first_half_second_deal_80_percent_less():
    """MECHB2 (FIX_QUEUE, COVC2): "-80% ... damage if destroyed within 0.5 seconds by something other than you" on seven
    player stat sets, which PoB maps to nothing. A hazard placed where the boss stands is set off at once (LOW); an
    arming time of 0.5 s or more, Controlled Hazard or Delayed Reaction keep it from being early; Ice Crystals and Shield
    Wall are taken as broken by you (no penalty); a rearmed trigger is taken as later, at full damage."""
    spearfield = models.Skill("Spearfield", attack=True, early_hazard={"kind": "hazard", "more": -80})
    mods, notes = models.hazard_early_model([spearfield], {})
    assert mods == [models.line("1% more Damage", -80.0, skill="Spearfield")]
    assert notes[0]["value"] == pytest.approx(0.2) and "x5.00" in notes[0]["play"]
    # rearm 30%: PoB x1.3, the game 0.2 + 0.3
    mods, _ = models.hazard_early_model([spearfield], {"HazardRearmChance": 30})
    assert mods[0]["scale"] == pytest.approx(100 * ((0.2 + 0.3) / 1.3 - 1), abs=1e-3)
    shards = models.Skill("Ice Shards", early_hazard={"kind": "hazard", "more": -80, "arming": 1500})
    brambles = models.Skill("Brambles", early_hazard={"kind": "hazard", "more": -80, "arming": 400})
    controlled = models.Skill("Grim Pillars", early_hazard={"kind": "hazard", "more": -80, "delay": 3,
                                                             "delayBy": "Controlled Hazard"})
    delayed = models.Skill("Spearfield", early_hazard={"kind": "hazard", "more": -80, "atEnd": "Delayed Reaction"})
    wall = models.Skill("Frost Wall", spell=True, early_hazard={"kind": "ice_crystals", "more": -80})
    for skill in (shards, controlled, delayed, wall):
        mods, notes = models.hazard_early_model([skill], {})
        assert mods == [] and notes[0]["value"] == 1
    assert models.hazard_early_model([brambles], {})[0][0]["scale"] == pytest.approx(-80.0)
    assert models.hazard_early_model([models.Skill("Glacial Bolt")], {}) == ([], [])  # its Projectile set: no stat
    assert models.hazard_early_model([spearfield], {}, {models.EARLY_HAZARD_ENTRY}) == ([], [])
    # MECHB36 (R26-43): Ice Crystals with no other skill that hits are broken by the boss, at once: x0.2
    pillars = models.Skill("Grim Pillars", spell=True, early_hazard={"kind": "ice_crystals", "more": -80})
    mods, notes = models.hazard_early_model([pillars], {}, set(), {"Grim Pillars"})
    assert mods[0]["scale"] == pytest.approx(-80.0) and "Add a skill that hits" in notes[0]["play"]
    assert models.hazard_early_model([pillars], {}, set(), {"Grim Pillars", "Spark"})[0] == []  # Spark breaks them
    assert models.hazard_early_model([pillars], {}, set(), set())[0][0]["scale"] == pytest.approx(-80.0)


def test_the_hazard_stat_sets_are_the_game_files():
    """The seven sets the model's comment names carry the stat at -80 (checked against the game files)."""
    import json
    from pathlib import Path

    tables = Path("data/game-26476662/tables")
    if not tables.exists():
        pytest.skip("no game files")
    stats = json.loads((tables / "Stats.json").read_text(encoding="utf-8"))
    ids = {i for i, r in enumerate(stats) if "first_500_ms_when_not_killed_by_self" in r["Id"]}
    sets = json.loads((tables / "GrantedEffectStatSets.json").read_text(encoding="utf-8"))
    found = {r["Id"]: v for r in sets for s, v in zip(r["ConstantStats"], r["ConstantStatsValues"]) if s in ids
             and r["Id"].endswith("Player")}
    assert found == {k: -80 for k in ("FrostWallPlayer", "SpearfieldPlayer", "GlacialBoltWallPlayer",
                                      "IceShardsShardPlayer", "GrimPillarsPlayer", "TriggeredBrambleslamPlayer",
                                      "ShieldWallPlayer")}


def test_cast_on_dodge_reads_the_builds_own_roll():
    """MECHB3 (COVD4): Cast on Dodge's Energy is 2 a metre over the build's own roll, not a fixed 4.6 m. Lioneye's Glare's
    "-1 metre ... if you've Dodge Rolled Recently" always holds for a build that rolls every 2 s, its "+2 metres ... if you
    haven't" never; "while Surrounded" needs 5 enemies (one with "Require 4 fewer"); movement speed scales the distance
    (LOW); "faster Dodge Roll" shortens the roll's time only."""
    plain = models.dodge_roll([], {})
    assert plain["metres"] == pytest.approx(4.6) and plain["seconds"] == pytest.approx(0.75)
    lioneye = models.dodge_roll(["+2 metres to Dodge Roll distance if you haven't Dodge Rolled Recently",
                                 "-1 metre to Dodge Roll distance if you've Dodge Rolled Recently"], {})
    assert lioneye["metres"] == pytest.approx(3.6) and "always rolled recently" in lioneye["basis"]
    gain, basis = models.energy_gain("Cast on Dodge", {"_dodge_roll": lioneye}, "Fireball")
    assert gain == pytest.approx(3.6 * 2 / models.DODGE_EVERY) and "3.6 m" in basis
    assert models.energy_gain("Cast on Dodge", {}, "Fireball")[0] == pytest.approx(4.6 * 2 / models.DODGE_EVERY)
    sigil = models.dodge_roll(["+1 metre to Dodge Roll distance", "30% faster Dodge Roll",
                               "+0.5 metres to Dodge Roll distance while Surrounded"], {"MovementSpeedMod": 1.25})
    assert sigil["base_metres"] == pytest.approx(5.6) and sigil["metres"] == pytest.approx(7.0)
    assert sigil["seconds"] == pytest.approx(0.75 / 1.3) and "Surround" in sigil["basis"]
    alone = models.dodge_roll(["+0.5 metres to Dodge Roll distance while Surrounded", "Require 4 fewer enemies to be Surrounded"], {})
    assert alone["metres"] == pytest.approx(5.1)
    assert models.dodge_roll(["+0.5 metres to Dodge Roll distance while Surrounded",
                              "Require 3 fewer enemies to be Surrounded"], {})["metres"] == pytest.approx(4.6)


def test_guided_hand_gives_a_boosted_slam_30_percent_more_and_triggered_skills_nothing(monkeypatch):
    """MECHB3 (RESEARCH11): KeywordPopups AncestralBoost: a boosted Slam has 30% more damage; Triggered Skills cannot be
    Ancestrally Boosted."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR5: 0.5's Boost; 1.0's in test_mechr1)
    passive = models.Inputs(flags={"GuidedHand"})
    lines = [{"source": "passive:Guided Hand", "text": "Ancestrally Boosted Attacks deal 30% increased Damage"}]
    stats = {"Speed": 2.0, "HitChance": 100, "PhysicalHitAverage": 1000, "HeavyStunBuildupAvg": 10.0}
    slam = models.Skill("Earthquake", attack=True, melee=True)
    mods, notes = models.guided_hand_model(passive, lines, stats, slam, slam=True)
    more = mods[2]
    assert more["line"] == "1% more Damage" and more["per"] == "GuidedHand" and more["skill"] == "Earthquake"
    assert more["scale"] == pytest.approx(30 / models.UNIT) and "30% more" in notes[0]["value"]
    assert len(models.guided_hand_model(passive, lines, stats, slam)[0]) == 2  # a Strike: no more
    triggered = models.Skill("Earthquake", attack=True, melee=True, triggered=True)
    mods, notes = models.guided_hand_model(passive, lines, stats, triggered, slam=True)
    assert mods == [] and "cannot be Ancestrally Boosted" in notes[0]["basis"]


def test_a_channels_wind_up_is_paid_each_dodge():
    """MECHB3 / MECHB50: a held channel's start time once a restart, a restart on half the boss's attacks (the user's
    "dodge about half"). (MECHB46: Oil Barrage's is counted by oil_barrage_volley_model, so it gets none.)"""
    fotm = models.Skill("Fury of the Mountain", attack=True, melee=True)
    mods, notes = models.channel_windup_model(fotm, 1.25, 4.0, 2.0, 0.5)  # 0.36 x 0.8 s each 8 s: x0.964
    assert mods[0]["value"] == pytest.approx(-100 * 0.5 / 4.0 * 0.36 / 1.25, abs=0.01)
    assert notes[0]["confidence"] == "LOW" and "x0.964" in notes[0]["basis"] and "end paid too: x0.928" in notes[0]["basis"]
    mods, notes = models.channel_windup_model(models.Skill("Runic Reprieve", spell=True), 0.0, 4.0, 2.0, 0.5)
    assert mods == [] and notes[0]["confidence"] == "UNVERIFIED" and "too high" in notes[0]["basis"]
    assert models.channel_windup_model(models.Skill("Oil Barrage", attack=True), 1.0, 4.0, 2.0, 0.5) == ([], [])
    assert models.channel_windup_model(models.Skill("Fireball", spell=True), 1.0, 4.0, 2.0, 0.5) == ([], [])


def test_echoing_cry_counts_each_echo_of_the_warcry():
    """MECHB3 (AUDIT6 A6-2): a Warcry with Echoing Cry hits 1 + 2 times (each with the 40% less counted on the Warcry)."""
    cry = models.Skill("Seismic Cry", group=2)
    other = models.Skill("Infernal Cry", group=3)
    mods, notes = models.warcry_echo_model([cry, other], {2: ["Echoing Cry"], 3: []}, {"Seismic Cry", "Infernal Cry"})
    assert mods == [models.line("1% more Damage", 200, skill="Seismic Cry")]
    assert notes[0]["confidence"] == "MEDIUM" and "x3 hits" == notes[0]["value"] and "Without the Echoes" in notes[0]["basis"]

    def part(skill, name):
        assert name == "warcry_echo"
        return {"WarcryEchoes": 3.0, "WarcryEchoDelayMs": 1000.0}, [{"label": "part"}]
    mods, notes = models.warcry_echo_model([cry], {2: ["Echoing Cry"]}, {"Seismic Cry"}, part)
    assert mods[0]["scale"] == 300 and notes[0] == {"label": "part"}
    assert models.warcry_echo_model([cry], {2: ["Echoing Cry"]}, set()) == ([], [])


def test_rapid_shot_fires_only_part_of_the_fight_at_maximum_heat(monkeypatch):
    """RESEARCH18 #94: 1 Heat per attack up to 45, 10 s lockout, decay 10/s from 4 s after the last gain. At 8 attacks/s
    with no spender: 45 / 8 = 5.6 s firing per 15.6 s, 36%. A spender taking 15 Heat per use at least as fast: no lockout."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    main = Skill("Rapid Shot", group=1, attack=True)
    rapid = Skill("Rapid Shot", group=1, attack=True, level_stats={"maximum_number_of_crossbow_heat_stacks": 45,
                                                                 "skill_specific_stat_description_mode": 10000})
    mods, notes = models.heat_model(main, {"Speed": 8}, rapid, [])
    share = (45 / 8) / (45 / 8 + 10)
    assert mods[0]["scale"] == pytest.approx(-100 * (1 - share), abs=0.05) and share == pytest.approx(0.36, abs=0.01)
    mods, notes = models.heat_model(main, {"Speed": 8}, rapid, [("Explosive Grenade", 0.6, "on its cooldown")])
    assert "never reaches maximum" in notes[0]["label"]
    # MECHB36: the side Grenade asks 9 Heat/s of the 8 made: 8/9 of its throws get 50% of Damage as Fire, on its own skill
    assert len(mods) == 1 and mods[0]["skill"] == "Explosive Grenade"
    assert mods[0]["scale"] == pytest.approx(50 * 8 / 9, abs=0.05)
    assert "Extra Fire" in mods[0]["line"] and "8/9" not in notes[1]["value"] and notes[1]["value"] == "89% of uses"
    # a slower spender: net gain 8 - 15 x 0.2 = 5/s; the lockout drains 60 + 30 (capped at 45)
    mods, _ = models.heat_model(main, {"Speed": 8}, rapid, [("Explosive Grenade", 0.2, "on its cooldown")])
    assert mods[0]["scale"] == pytest.approx(-100 * (1 - 9 / 19), abs=0.05)
    # 8 x 9/19 = 3.8 Heat/s made over the fight, 3 asked: every throw finds Heat
    assert mods[1]["skill"] == "Explosive Grenade" and mods[1]["scale"] == pytest.approx(50, abs=0.05)
    # Incendiary Shot beside it gets its Ignite line
    mods, _ = models.heat_model(main, {"Speed": 8}, rapid, [("Incendiary Shot", 0.2, "x")])
    assert mods[1]["skill"] == "Incendiary Shot" and "Ignite Magnitude" in mods[1]["line"]
    assert models.heat_model(Skill("Ice Shot", group=1), {"Speed": 8}, rapid, []) == ([], [])


def test_a_pressed_cadence_skill_is_held_to_its_pace():
    """COVE6's open item: a pressed skill with Cadence is used at most 5 times in 4 s (CADENCE_PACE 1.25/s)."""
    rates = [{"index": 1, "name": "Main", "speed": 2.0},
             {"index": 2, "name": "Quick", "speed": 3.0, "cooldown": 0.5, "repeats": 1}]
    plain, _ = models.press_model(rates, 1, {2})
    paced, notes = models.press_model(rates, 1, {2}, {2: models.CADENCE_PACE})
    assert plain["Quick"] == pytest.approx(2.0 / 3.0) and paced["Quick"] == pytest.approx(1.25 / 3.0)
    assert "Cadence" in notes[0]["basis"]


def test_ancestral_bond_places_spell_totems_without_charges_paid_in_spirit():
    """AUDIT13 A13-1 / research #64: with Ancestral Bond a Spell Totem needs no charges (the build isn't zeroed), the
    limit doubles (2 -> 4 at gem level 20), and each totem past PoB's one reservation costs 75 Spirit the build has free."""
    main = Skill("Fireball", group=1, spell=True, cast_time=0.75)
    totem = Skill("Spell Totem", group=1)
    texts = ["Your Totem Limit is doubled", "No Charge requirement for placing Totems", "Totems reserve 75 Spirit each"]
    mods, notes = models.totem_model([main, totem], {"SpiritUnreserved": 160}, texts, {"Spell Totem": 20}, main)
    assert notes[0]["value"] == 3  # 1 + floor(160 / 75), under the doubled 4
    assert scaled(mods, {})["1% more Attack and Cast Speed"] == pytest.approx(200)
    assert "1% more Damage" not in scaled(mods, {})  # no charges consumed: no Power bonus, and not zeroed
    mods, notes = models.totem_model([main, totem], {"SpiritUnreserved": 500}, texts, {"Spell Totem": 20}, main)
    assert notes[0]["value"] == 4
    # without the keystone and no charges: no totem (unchanged)
    mods, notes = models.totem_model([main, totem], {}, [], {"Spell Totem": 20}, main)
    assert notes[0]["value"] == 0


def test_different_non_instant_skills_per_8_seconds():
    """MECHB4 (A7-2): the main spell plus another non-instant spell whose cooldown allows a use per 8 s count 2; a
    triggered, Persistent, instant or long-cooldown spell doesn't; attacks are counted apart."""
    main = Skill("Fireball", group=1, spell=True, cast_time=0.75)
    skills = [main, Skill("Frost Wall", group=2, spell=True, cast_time=0.5, cooldown=3.0),
              Skill("Comet", group=3, spell=True, triggered=True, cast_time=1.2),
              Skill("Herald", group=4, spell=True, cast_time=1.0),
              Skill("Flash", group=5, spell=True, cast_time=0.0),
              Skill("Slow Cooldown", group=6, spell=True, cast_time=1.0, cooldown=12.0),
              Skill("Boneshatter", group=7, attack=True, melee=True, cast_time=1.0)]
    mods, notes = models.different_skills_counts(skills, main, {"Herald"})
    values = {m.get("name"): m["value"] for m in mods}
    assert values["DifferentNonInstantSpells8s"] == 2 * models.UNIT and values["DifferentNonInstantAttacks8s"] == models.UNIT  # (RAMP5: x UNIT)
    assert values["Multiplier:NonInstantSpellCastRecently"] == 2
    # (MECHB6, A17-2) "Cast Recently" is 4 s: a 6 s cooldown spell counts per 8 s but not Recently
    skills.append(Skill("Six Second", group=8, spell=True, cast_time=0.8, cooldown=6.0))
    values = {m.get("name"): m["value"] for m in models.different_skills_counts(skills, main, {"Herald"})[0]}
    assert values["DifferentNonInstantSpells8s"] == 3 * models.UNIT and values["Multiplier:NonInstantSpellCastRecently"] == 2


def test_a_concoction_main_skill_leaves_its_mana_flask_no_charges_for_recovery():
    """MECHC3: the throws take every charge the Mana Flask gains (flask_main's rate comes from them), so its recovery and
    effect uptime aren't counted from the same charges; a Life Flask and any other main skill are untouched."""
    from dataclasses import replace

    from builder.search.flasks import Charges, recovery_per_second, uptime
    flask = {"kind": "Flask", "chargesMax": 75, "chargesUsed": 15, "duration": 3, "manaTotal": 300, "lifeTotal": 300}
    gain = Charges(flask=3.0, mana_cost=500.0, taken_hit=500.0, boss_hits=1.0)
    assert recovery_per_second(flask, gain, "Mana") > 0 and uptime(flask, gain, "Mana") > 0
    thrown = replace(gain, main_skill="Explosive Concoction")
    assert recovery_per_second(flask, thrown, "Mana") == 0.0 and uptime(flask, thrown, "Mana") == 0.0
    assert recovery_per_second(flask, thrown, "Life") == recovery_per_second(flask, gain, "Life") > 0


def test_reverie_s_life_flasks_apply_constantly_and_are_never_used():
    """MECHC3: Reverie ("Cannot use Life Flasks", "Non-Unique Life Flasks apply their Effects constantly", "(40-60)% less
    Life Flask Recovery"; PoB parses none of them): a non-unique Life Flask's recovery is constant, less by the line, and
    "when you use a Life Flask" lines get no uses; flask uses otherwise come from the flask's own charges."""
    from dataclasses import replace

    from builder.search.flasks import Charges, recovery_per_second, uptime, uses_per_second
    life = {"kind": "Flask", "chargesMax": 60, "chargesUsed": 10, "duration": 4, "lifeTotal": 400}
    gain = Charges(flask=1.0, boss_hits=1.0, taken_hit=500.0)  # (MECHC31: a Life flask needs Life missing)
    assert uses_per_second(life, gain, "", "Life")[0] == pytest.approx(0.1)  # (effects queue: not capped at 1 / 4 s)
    assert recovery_per_second(life, gain, "Life") == pytest.approx(400 * 0.1)
    reverie = replace(gain, life_flask_unusable=True, life_flask_constant=True, life_flask_less=50)
    assert uses_per_second(life, reverie, "", "Life")[0] == 0.0
    assert recovery_per_second(life, reverie, "Life") == pytest.approx(400 * 0.5 / 4) and uptime(life, reverie, "Life") == 1.0
    unique = {**life, "unique": True}
    assert recovery_per_second(unique, reverie, "Life") == 0.0 and uptime(unique, reverie, "Life") == 0.0


def test_a_life_or_mana_flask_effect_ends_when_the_pool_is_full():
    """MECHC4 (RESEARCH12 18ae): a Life flask's effect ends when Life is full, a Mana flask's when Mana is full, unless
    the flask says "Effect is not removed when Unreserved Life (Mana) is Filled" or Enduring Elixirs keeps Life flask
    effects. The share of the fight it can last is (Life lost - regeneration) / the flask's recovery per second; 0 with
    no loss (before: up whenever charges allowed, an overcount of "during Life / Mana Flask effect" lines)."""
    from dataclasses import replace

    from builder.search.flasks import Charges, full_pool_cap, uptime
    life = {"kind": "Flask", "chargesUsed": 10, "duration": 4, "lifeTotal": 800}  # 200 Life/s during its effect
    rich = Charges(flask=5.0)  # charges for it all fight (5/s x 4 s / 10)
    assert uptime(life, rich, "Life") == 0.0  # no hits, no Life costs: Life stays full
    hit = replace(rich, taken_hit=100.0, boss_hits=1.0, life_regen=50.0)  # 100 lost/s, 50 regenerated
    assert full_pool_cap(life, hit, "Life")[0] == pytest.approx(0.25) and uptime(life, hit, "Life") == pytest.approx(0.25)
    assert uptime(life, replace(hit, life_cost=300.0), "Life") == 1.0  # Life costs drain it: never full
    assert uptime(life, replace(hit, mom=50.0), "Life") == 0.0  # half the hits taken from Mana: regen covers the rest
    es = replace(hit, energy_shield=1000.0, es_regen=40.0)
    assert full_pool_cap(life, es, "Life")[0] == pytest.approx(0.05)  # (100 - 40 - 50) / 200
    assert uptime(life, replace(rich, life_effect_kept=True), "Life") == 1.0  # Enduring Elixirs
    assert uptime(life, rich, "Life", "Blood of the Warrior" + chr(10) + "Effect is not removed when Unreserved Life is Filled") == 1.0
    mana = {"kind": "Flask", "chargesUsed": 10, "duration": 4, "manaTotal": 400}  # 100 Mana/s
    assert uptime(mana, replace(rich, mana_cost=80.0, mana_regen=30.0), "Mana") == pytest.approx(0.5)
    assert uptime(mana, replace(rich, mana_cost=80.0), "Mana", "Effect is not removed when Unreserved Mana is Filled") == 1.0
    charm = {"kind": "Charm", "chargesUsed": 10, "duration": 4}
    assert full_pool_cap(charm, rich, None) is None


def test_a_main_skill_that_cannot_generate_frenzy_charges_feeds_no_frenzy_hit_line():
    """MECHC3 (FIX_QUEUE): Ferocity's skill_cannot_generate_frenzy_charges on the main skill: its hits and crits make no
    Frenzy Charges (before, counted: an overcount of Frenzy held and of Ferocity's share); other charges and the boss's
    events (Block) still count."""
    from builder.search import conditions as c
    stats = {"Speed": 3, "HitChance": 100, "CritChance": 50, "EffectiveBlockChance": 30, "_main_no_frenzy": c.NO_FRENZY_STAT}
    assert c._charge_rate("Gain a Frenzy Charge on Critical Hit", "Frenzy", stats)[0] == 0.0
    assert c._charge_rate("Gain a Frenzy Charge on Critical Hit", "Frenzy", {**stats, "_main_no_frenzy": None})[0] == 1.5
    assert c._charge_rate("Gain a Power Charge on Critical Hit", "Power", stats)[0] == 1.5
    assert c._charge_rate("20% chance to gain a Frenzy Charge when you Block", "Frenzy", stats)[0] > 0


def test_other_pressed_skills_share_the_builds_infusions():
    """MECHC4 (COVC4): another pressed skill with an Infused stat set of the same element takes Infusions from the same
    supply, so the main skill gets its share of uses (before, the whole supply)."""
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    gems = {"Fireball": {"skillTypes": ["Spell", "Projectile"], "support": False},
            "Arc": {"skillTypes": ["Spell", "Chains"], "support": False}}
    groups = {"mainSocketGroup": 1, "groups": [
        {"index": 1, "enabled": True, "fullDPS": True, "fromItem": False, "skills": [{"statSets": ["Fire-Infused"]}],
         "gems": [{"name": "Fireball", "enabled": True, "support": False}]},
        {"index": 2, "enabled": True, "fullDPS": False, "fromItem": False, "skills": [{"statSets": ["Fire-Infused Arc"]}],
         "gems": [{"name": "Arc", "enabled": True, "support": False}]}]}
    rates = [{"index": 1, "name": "Fireball", "speed": 2.0}, {"index": 2, "name": "Arc", "speed": 2.0, "cooldown": 2.0}]

    def call(name, **_):
        return groups if name == "groups" else {"rates": rates}

    found = Assumptions(SimpleNamespace(call=call, ctx=SimpleNamespace(gems=gems)))
    uses, how = found.other_infusion_users("Fire")
    assert uses == pytest.approx(0.5) and "Arc 0.50/s" in how  # one press per its 2 s cooldown
    assert found.other_infusion_users("Cold") == (0.0, "")


def test_red_flash_boss_hits_land_whatever_the_evade_and_block(monkeypatch):
    """MECHC5 (RESEARCH15 #71): since 0.3.0 evasion works on every boss hit except red-flash skills, which can't be evaded,
    blocked or dodge-rolled; the Arbiter of Ash has 7 of its 20 damaging skills flagged (their share of hits: LOW)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MODEL25: the 0.5 red flash, no evade; the 1.0 one is evadable: tests/test_model25_red_flash_10.py)
    from builder.search import boss_hits
    from builder.search.objective import boss_recovery

    stats = {"EvadeChance": 100, "EffectiveBlockChance": 100, "enemySkillTime": 1.0, "_boss": "Arbiter of Ash"}
    assert boss_hits.land_share(stats) == pytest.approx(7 / 20)
    assert boss_hits.landing_hits(stats) == pytest.approx(0.35)
    assert boss_hits.block_share(stats) == 0.0  # (everything blockable was evaded first)
    assert boss_hits.block_share(stats, evaded_first=False) == pytest.approx(13 / 20)
    # the Bodach's Head Slam and Kulemak's Teleport Slam can be evaded, not blocked
    kulemak = {"EvadeChance": 0, "EffectiveBlockChance": 100, "_boss": "Vessel of Kulemak"}
    assert boss_hits.land_share(kulemak) == pytest.approx(2 / 9)
    assert boss_hits.land_share({"EvadeChance": 50, "_boss": "Vessel of Kulemak"}) == pytest.approx(0.5)
    assert boss_hits.land_share({}) == 1.0
    assert "35%" in boss_hits.note(stats)["value"]
    # the recovery check: a full-evasion build still takes the red-flash hits
    r = boss_recovery({**stats, "PhysicalTakenHit": 1000 * 24 / 7})  # (MECHC6: 7 of the Arbiter's 24 hits are Physical)
    assert r["incoming"] == pytest.approx(350)


def test_recovery_counts_deflection_and_shows_the_figure_without_it():
    """MECHC5 (RESEARCH16 #78): Deflection prevents 40% of a Deflected hit; PoB puts it in TakenHit only at 100% chance, so
    below that the recovery check takes its expected share, against red-flash hits too (LOW), and reports the share
    without it."""
    from builder.search.objective import boss_recovery

    base = {"enemySkillTime": 1.0, "PhysicalTakenHit": 1000 * 24 / 7, "LifeRegenRecovery": 400,  # (7 of 24 hits Physical)
            "_boss": "Arbiter of Ash"}
    r = boss_recovery({**base, "DeflectChance": 50, "DeflectEffect": 40})
    assert r["incoming"] == pytest.approx(800)
    assert r["share"] == pytest.approx(0.5) and r["no_deflect_share"] == pytest.approx(0.4)
    assert boss_recovery({**base, "DeflectChance": 100, "DeflectEffect": 40})["incoming"] == pytest.approx(1000)
    from builder.search.run import recovery_text
    assert "without Deflection 40%" in recovery_text(r)


def test_rage_loss_reads_the_builds_later_faster_and_slower_lines():
    """MECHC5 (RESEARCH17 #89, AUDIT11 A11-2): Anger Management's "200% faster start" makes the 4 s pause 1.33 s; "starts N
    seconds later" adds to it first; "N% slower / faster" scales the 5 Rage/s loss."""
    hold, loss, how = models.rage_loss(["200% faster start of inherent Rage loss"])
    assert hold == pytest.approx(4 / 3) and loss == 5.0 and "faster" in how
    hold, loss, _ = models.rage_loss(["Inherent Rage loss starts 1 second later", "Inherent Rage loss starts 3 seconds later",
                                      "Inherent loss of Rage is 25% slower", "Inherent loss of Rage is 15% slower"])
    assert hold == pytest.approx(8.0) and loss == pytest.approx(3.0)
    assert models.rage_loss([])[:2] == (4.0, 5.0)
    assert "Tribute" in models.rage_loss(["Inherent loss of Rage is 2% slower per 10 Tribute"])[2]
    # the roar's average Rage: a shorter pause keeps less
    assert models.rage_average(10, 30, 8.0, 4 / 3, 5.0) < models.rage_average(10, 30, 8.0)


@pytest.mark.usefixtures("pob_cadence")
def test_rage_held_loss_is_paused_by_landing_hits_at_random():
    """MECHC5: a landing boss hit restarts the pause too, so after a gain's own pause Rage is lost only while no hit landed
    in the last pause: e^(-hits x pause) of the rate. One hit per 4 s no longer holds the maximum."""
    from builder.search import conditions
    line = "Gain 10 Rage when Hit by an Enemy"
    stats = {"MaximumRage": 30, "enemySkillTime": 1.0, "EvadeChance": 0, "EffectiveBlockChance": 0}
    if conditions._rage_gain(line, stats, True) is None:
        pytest.skip("the line's wording isn't a Rage source here")
    many = conditions.rage_held([line], stats)[0]
    assert many == 30  # (a hit every second: gains every second, paused)
    few = conditions.rage_held([line], {**stats, "enemySkillTime": 8.0})[0]
    faster = conditions.rage_held([line, "200% faster start of inherent Rage loss"], {**stats, "enemySkillTime": 8.0})[0]
    assert 0 < faster <= few < 30


def test_spear_of_solaris_gains_no_glory_while_its_spear_pulses():
    """MECHC5 (AUDIT11 A11-1, RESEARCH17): the Ground Spear pulses 20 times 0.2 s apart; no Glory while it's up."""
    assert models.GLORY_INSTANCE["Spear of Solaris"] == 4.0
    assert models.GLORY_INSTANCE["Hammer of the Gods"] == 2.5


def test_concoction_throws_read_the_builds_charge_cost_lines_and_crit_charges():
    """MECHC5 (AUDIT14 A14-2, RESEARCH16): reduced / less Flask Charges used and the chance not to consume lower a throw's 5
    charges (MEDIUM); "Gain a Flask Charge when you deal a Critical Hit" adds the main skill's crits to every flask."""
    from builder.search.flasks import Charges, charge_use_rate, charges_per_second, charges_per_use, throw_cost
    assert throw_cost(Charges(), 5) == (5, "")
    cost, how = throw_cost(Charges(mana_used_inc=-20, mana_used_more=0.5, flask_not_consume=10), 5)
    assert cost == pytest.approx(5 * 0.8 * 0.5 * 0.9) and "MEDIUM" in how
    flask = {"kind": "Flask", "chargesMax": 75, "chargesUsed": 15, "duration": 3}
    gain = Charges(flask_on_crit=100, crit_rate=2.0)
    assert charges_per_second(flask, gain, "Mana") == pytest.approx(2.0)
    assert charge_use_rate(flask, gain, "Mana", 4)[0] == pytest.approx(0.5)
    assert charges_per_use(flask, Charges(flask_not_consume=20)) == pytest.approx(12)
    assert charges_per_use({"kind": "Charm", "chargesUsed": 20}, Charges(flask_not_consume=20)) == 20


def test_crown_of_thorns_life_loss_keeps_life_flask_effects_going():
    """MECHC5 (COVD7): "Lose 5 Life when you use a Skill" is Life lost per use of the main skill, so a Life flask's effect
    (which ends at full Life) lasts longer."""
    from builder.search.flasks import Charges, full_pool_cap
    flask = {"kind": "Flask", "lifeTotal": 1000, "duration": 2}
    base = full_pool_cap(flask, Charges(), "Life")[0]
    cap, how = full_pool_cap(flask, Charges(life_loss_per_use=5, main_rate=20), "Life")
    assert base == 0.0 and cap == pytest.approx(100 / 500) and "100/s" in how


def test_the_bridge_s_default_boss_is_the_presets_default():
    """MECH50: bridge.lua's BOSS_DEFAULT (resetConfig with no boss) equals bosses.config_vars(bosses.DEFAULT); since
    MECHD5 the default is the invented worst-case pinnacle (the user, 12 Nov 2026), its hits per type included; the
    presets still hold RESEARCH9's resistances for the Arbiter of Ash (Fire 45, Cold -15, Lightning 0, Chaos 0)."""
    import re
    from pathlib import Path

    from builder.search import bosses

    lua = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    table = re.search(r"local BOSS_DEFAULT = \{([^}]*)\}", lua).group(1)
    found = {k: float(v) for k, v in re.findall(r"(\w+) = (-?[\d.]+)", table)}
    assert found == bosses.config_vars(bosses.DEFAULT)
    assert {k: found[k] for k in ("enemyFireResist", "enemyColdResist", "enemyLightningResist", "enemyChaosResist",
                                  "enemySpeed")} == {"enemyFireResist": 45, "enemyColdResist": 45,
                                                     "enemyLightningResist": 45, "enemyChaosResist": 25, "enemySpeed": 510}
    assert bosses.DEFAULT == bosses.WORST and bosses.note()["label"] == "Boss: Pinnacle (worst case)"
    ash = bosses.config_vars("Arbiter of Ash")
    assert (ash["enemyFireResist"], ash["enemyColdResist"], ash["enemyLightningResist"]) == (45, -15, 0)
    # no real pinnacle has Chaos resistance; the worst case's 25 is the user's choice (12 Nov 2026)
    assert all(bosses.PRESETS[n].chaos == 0 for n in bosses.REAL) and len(bosses.REAL) == 12 == len(bosses.PRESETS) - 1


def test_repeatable_spell_is_off_for_triggered_instant_or_channelled_main_spells():
    """RESEARCH6: KeywordPopups Repeat says "Triggered skills, Instant skills, and Channelling skills cannot Repeat", but
    RepeatableSpell (Now and Again's 19% Repeat bonus) went on for any Spell + Multicastable main skill, also one a meta
    gem fires (PoB adds Triggered to it): an overcount."""
    from builder.search.assumptions import Assumptions

    gems = {"Spark": {"skillTypes": ["Spell", "Multicastable", "Projectile"]},
            "Ice Nova": {"skillTypes": ["Spell", "Multicastable", "Instant"]},
            "Cast on Critical": {"skillTypes": ["Meta"]}}

    def found(main, triggered, extra_types=()):
        class Ctx:
            all_gems = {**gems, main: {"skillTypes": [*gems[main]["skillTypes"], *extra_types]}}

        class Build:
            ctx = Ctx()

            def groups(self):
                return [{"index": 1, "gems": [{"name": main}]}]

            def main_group(self):
                return {"index": 1, "gems": [{"name": main}], "skills": [{"name": main}], "mainActiveSkill": 1}

        a = Assumptions.__new__(Assumptions)
        a.build = Build()
        return a.ledger_conditions([{"name": main, "disabled": False, "group": 1, "triggered": triggered}])[0]

    assert "RepeatableSpell" in found("Spark", triggered=False)
    assert "RepeatableSpell" not in found("Spark", triggered=True)  # in a meta gem's group
    assert "RepeatableSpell" not in found("Ice Nova", triggered=False)  # Instant (a guard: no such gem today)
    assert "RepeatableSpell" not in found("Spark", triggered=False, extra_types=["Channel"])


def test_aftershock_chances_add_up_and_their_ailments_land_together(monkeypatch):
    """MECHB5 (COVD8, RESEARCH7): the game sums every Aftershock chance and rolls once (capped at one extra, UNVERIFIED);
    the Aftershock I-III supports PoB never reads count; with one Ignite slot the impact and its Aftershock apply it
    1 - (1-p)(1-Ap) times a slam, where PoB's DPS form counts 1 + A."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10: 0.5's cap at one Aftershock; 1.0.0 line 838 Surpasses)
    sunder = models.Skill("Sunder", group=1, attack=True)
    slam = {"Attack", "Slam", "Melee", "Area"}
    hymn = ["Slam Skills you use yourself cause an additional Aftershock"]
    stats = {"IgniteChanceOnHit": 50, "IgniteStacksMax": 1}
    mods, notes = models.aftershock_model(hymn, stats, sunder, slam, [], {"Two Hand Mace"})
    # Hymn alone: the ledger's "100% more DPS" is right for hits; Ignite x(2 - 0.5)/2
    # (MECHB57: the slam's 2 hits a use reach the hit readers, a 0% DPS more carrying models.HIT_CUT_PER_USE)
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Sunder"), 2.0),
                    models.raw_mod("EnemyIgniteDuration", "MORE", -25.0, "Sunder")]
    assert notes[0]["value"] == "100%" and "x0.750" == notes[1]["value"]
    # Hymn + Earthbreaker's 25% ("more Damage" form): capped at x2, not x2.5
    both = hymn + ["25% chance for Slam Skills you use yourself to cause an additional Aftershock"]
    mods, _ = models.aftershock_model(both, {}, sunder, slam, [], {"Two Hand Mace"})
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 100 * (2 / 2.5 - 1), "Sunder"), 2.0)]
    # Aftershock II alone (PoB reads nothing): +35% hits; Ignite at 100% chance gains no applications
    mods, _ = models.aftershock_model([], {"IgniteChanceOnHit": 100}, sunder, slam, [{"name": "Aftershock II"}], set())
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 35.0, "Sunder"), 1.35),
                    models.raw_mod("EnemyIgniteDuration", "MORE", 100 * (1 / 1.35 - 1), "Sunder")]
    # two Poison slots: both applications count
    mods, _ = models.aftershock_model(hymn, {"PoisonChanceOnHit": 50, "PoisonStacksMax": 2}, sunder, slam, [], set())
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Sunder"), 2.0)]
    # a triggered slam: "you use yourself" lines and supports don't count, so the ledger's x2 comes off
    fired = replace(sunder, triggered=True)
    mods, _ = models.aftershock_model(hymn, {}, fired, slam, [{"name": "Aftershock I"}], set())
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", -50.0, "Sunder"), 1.0)]
    # a mace line without a mace: nothing
    mace = ["20% chance for Mace Slam Skills you use yourself to cause an additional Aftershock"]
    assert models.aftershock_model(mace, {}, sunder, slam, [], {"Talisman"}) == ([], [])
    assert models.aftershock_model(hymn, {}, sunder, {"Attack", "Melee"}, [], set()) == ([], [])  # not a slam


def test_press_hook_caps_combo_walking_and_throw_rates():
    """MECHB5 (COVC6 / COVC7): one hook caps a pressed group at the rate the build feeds it: Combo (0 with no builder),
    walking 10 m before each use (the walk taken from the main skill), Mana Flask charges for a Concoction."""
    rates = [{"index": 1, "name": "Main", "speed": 2.0}, {"index": 2, "name": "Cry", "speed": 1.0, "cooldown": 4.0, "castTime": 1.0}]
    caps = {2: models.PressCap(0.2, "walking 10 m before each use", moving=2.6)}
    scales, notes = models.press_model(rates, 1, {2}, caps=caps)
    assert scales["Cry"] == pytest.approx(0.2)  # its 4 s cooldown would give 0.25/s; the walk holds it to 0.2
    assert scales["Main"] == pytest.approx(1 - 0.2 * 1.0 - 0.2 * 2.6)  # its uses and the walking before each
    assert "walking 10 m" in notes[0]["basis"]
    scales, _ = models.press_model(rates, 1, {2}, caps={2: models.PressCap(0.0, "Combo: no builder")})
    assert scales["Cry"] == 0.0 and scales.get("Main", 1.0) == pytest.approx(1.0)
    # a cap above the press rate changes nothing
    assert models.press_model(rates, 1, {2}, caps={2: models.PressCap(5.0, "x")})[0] == models.press_model(rates, 1, {2})[0]


def test_a_triggered_spells_total_cast_time_addition_counts_double_in_its_energy_cost(monkeypatch):
    """MECHB6 (AUDIT17 A17-1, overcount): the game's Energy definition counts "modifiers to Total use time" double, and
    Comet carries "+1 second to Total Cast Time" (total_cast_time_+_ms 1000, game files): base 1 s + 2 x 1 s = 300 Energy
    a trigger, not 100. A spell without one keeps 10 per 0.1 s; Spellslinger's gain from the cast spell counts it too."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5's 1 s + 1 s; R10 MECHBC1: 1.0's 2.4 s, test_r10_mechbc1)
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)  # (MECHB103: the old reading; R90-1 in test_mechb103)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (MECHB105: its own switch now; the old reading)
    comet = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.0, total_time_added=1.0)
    assert models.energy_cost(comet) == pytest.approx(300)
    assert models.energy_cost(Skill("Spark", cast_time=0.7)) == pytest.approx(70)
    assert Skill.of({"name": "Comet", "castTime": 1, "totalTimeAdded": 1}).total_time_added == 1.0
    coc = Skill("Cast on Critical", group=2, energy=True)
    stats = {"Speed": 2, "HitChance": 100, "CritChance": 50, "LightningCritAverage": 50000,
             "EnemyAilmentThreshold": 100000}
    main = Skill("Arc", group=1, spell=True, cast_time=0.8)
    rate = lambda skills: next(m["value"] for m in models.energy_model(Inputs(), stats, skills, main)[0]
                               if m.get("key") == "triggerRate")
    plain = rate([main, coc, replace(comet, total_time_added=0.0)])
    assert rate([main, coc, comet]) == pytest.approx(plain / 3, rel=1e-3)
    notes = models.energy_model(Inputs(), stats, [main, coc, comet], main)[1]
    assert "300 Energy" in notes[0]["basis"]
    # an Invocation can't store a spell costing more than 500: Crushing Earth 1 s + 2 x 1.5 s = 400 still fits
    crushing = Skill("Crushing Earth", group=2, spell=True, triggered=True, cast_time=1.0, total_time_added=1.5)
    assert models.energy_cost(crushing) == pytest.approx(400) and 400 < models.INVOCATION_MAX_ENERGY
    gain, how = models.energy_gain("Spellslinger", {"Speed": 1}, "Comet", comet)
    assert gain == pytest.approx(0.2 * 3.0 * 100) and "counted double" in how


def test_orb_of_storms_keeps_one_bolt_per_cast_and_says_the_rate_without_a_recast_bolt():
    """MECHB6 (COVC9): one bolt per cast holds only if recasting fires a bolt (UNVERIFIED): the headline keeps it, and
    the note gives the timer-only rate, 3 bolts per 12 s Orb plus the recast."""
    assert models.orb_of_storms_note(Skill("Spark"), {"Speed": 2}) == []
    note = models.orb_of_storms_note(Skill("Orb of Storms", spell=True), {"Speed": 2.0})[0]
    assert note["confidence"] == "UNVERIFIED" and "2.00/s" in note["value"]
    assert f"{3 / 12.5:.2f}/s" in note["value"]
    # MECHB29: its bolts, frequency and duration from its own useRates row (a longer duration: 4 timer bolts)
    row = {"orbMaxHits": 6, "orbBoltFrequency": 4000, "duration": 16.0}
    note = models.orb_of_storms_note(Skill("Orb of Storms", spell=True), {"Speed": 2.0}, row)[0]
    assert f"{4 / 16.5:.2f}/s" in note["value"] and "as PoB builds them" in note["basis"]


def test_a_side_orb_of_storms_fires_a_bolt_for_each_main_spell_cast_up_to_its_maximum_hits():
    """MECHB28 (GEM6's point 1): a side Orb's bolts come from its timer and the main Spell's casts near it, capped at its
    maximum hits, replacing PoB's one bolt per Orb cast; a triggered or non-Spell main skill gets timer bolts only."""
    orb = {"index": 2, "name": "Orb of Storms", "speed": 1.25, "duration": 12.0, "castTime": 0.8, "orbMaxHits": 6,
           "orbBoltFrequency": 4000}
    slow = {"index": 1, "name": "Spark", "speed": 0.2, "spell": True}
    # 0.2 casts/s: 2.4 cast bolts + 3 timer bolts = 5.4 under 6, the Orb lasts 12 s, recast in 0.8 s
    presses, bolts, note = models.orb_cycle(orb, slow, 0.0)
    assert presses == pytest.approx(1 / 12.8) and bolts == pytest.approx(5.4 / 12.8)
    assert f"{3 / 12.8:.2f}/s" in note["value"] and note["confidence"] == "MEDIUM"
    # 2 casts/s: 6 bolts in 6 / 2.25 s, then recast
    fast = {**slow, "speed": 2.0}
    presses, bolts, _ = models.orb_cycle(orb, fast, 0.0)
    life = 6 / 2.25
    assert presses == pytest.approx(1 / (life + 0.8)) and bolts == pytest.approx(6 / (life + 0.8))
    # the other presses' share slows the casts while the Orb is up; Gemling's quality raises the maximum hits
    assert models.orb_cycle(orb, fast, 0.5)[1] < bolts < models.orb_cycle({**orb, "orbMaxHits": 12}, fast, 0.0)[1]
    for main in ({**fast, "triggered": True}, {**fast, "spell": None}, None):
        presses, bolts, note = models.orb_cycle(orb, main, 0.0)
        assert bolts == pytest.approx(3 / 12.8) and "timer bolts only" in note["basis"]
    # (MECHB30, MECHC26's switch) near=False: the casts beside it fire nothing, timer bolts only, the same function
    presses, bolts, note = models.orb_cycle(orb, fast, 0.0, spells={"Frost Bomb": 0.5}, near=False)
    assert bolts == pytest.approx(3 / 12.8) and "timer bolts only" in note["basis"]
    rates = [{**fast, "index": 1}, orb]
    assert models.orbs_per_second(rates, 1, {2}, near=False)[2] == pytest.approx(1 / 12.8)
    assert models.orbs_per_second(rates, 1, {2})[2] > 1 / 12.8
    # press_model: the Orb's entry counts its bolts over PoB's Speed (one bolt per cast), the main skill loses its recasts
    scales, notes = models.press_model([orb, {**fast, "speed": 2.0}], 1, {2})
    assert scales["Orb of Storms"] == pytest.approx(6 / (life + 0.8) / 1.25)
    assert scales["Spark"] == pytest.approx(1 - 0.8 / (life + 0.8))
    assert any(n["label"].startswith("Orb of Storms: bolts") for n in notes)
    # MECHB29: orbs_per_second (MECH-C's Remnant supply) gives the Orbs cast a second press_model scores
    assert models.orbs_per_second([orb, fast], 1, {2}) == {2: pytest.approx(1 / (life + 0.8))}
    assert models.orbs_per_second([orb, fast], 2, {2}) == {}
    # MECHB29: another pressed Spell's casts (Frost Bomb on its 6 s cooldown) fire bolts too; a triggered one doesn't
    bomb = {"index": 3, "name": "Frost Bomb", "speed": 1.0, "cooldown": 6.0, "castTime": 0.5, "spell": True}
    others = (1 / 6) * 0.5
    presses, bolts, note = models.orb_cycle(orb, slow, others, spells={"Frost Bomb": 1 / 6})
    casts = 0.2 * (1 - others) + 1 / 6
    assert casts * 12 + 3 > 6  # (the Orb reaches its 6 bolts before 12 s)
    assert bolts == pytest.approx(6 / (6 / (casts + 0.25) + 0.8)) and "Frost Bomb 0.17" in note["basis"]
    scales, _ = models.press_model([orb, slow, bomb], 1, {2, 3})
    assert scales["Orb of Storms"] == pytest.approx(bolts / 1.25)
    trig = {**bomb, "triggered": True}
    assert models.press_model([orb, slow, trig], 1, {2, 3})[0]["Orb of Storms"] == pytest.approx(
        models.orb_cycle(orb, slow, others)[1] / 1.25)
    # a non-Spell main skill: the side Spell's casts alone feed it
    _, bolts, note = models.orb_cycle(orb, {**slow, "spell": None}, others, spells={"Frost Bomb": 1 / 6})
    assert bolts == pytest.approx((2 + 3) / 12.8) and note["confidence"] == "MEDIUM"
    # without orbMaxHits (no Orb row from the bridge) the old count stands: one per duration
    old = {k: v for k, v in orb.items() if k != "orbMaxHits"}
    assert models.press_model([old, fast], 1, {2})[0]["Orb of Storms"] == pytest.approx(1 / 12 / 1.25)


def test_danse_macabre_needs_a_second_skeleton_per_offering_cast():
    """MECHB6 (RESEARCH22 #133): each Danse Macabre Offering uses 2 skeletons and gives nothing without the second; the
    build's skeletons revive when their one 7.5 s timer ends (MECHB33: the game constant, RESEARCH26 R26-12; MECHR60: a
    later use adds less, no full reset), so 4 skeletons keep Pain Offering (6 s) up: the first 2 are back at 11.9 s."""
    pain = Skill("Pain Offering", group=3, spell=True)
    supports = {3: ["Danse Macabre"]}
    one = Skill("Skeletal Warrior", group=1, summon={"limit": 1, "persistent": True, "duration": 0, "reviveBase": 12})
    mods, notes = models.danse_macabre_model([pain, one], supports)
    assert {m["value"] for m in mods} == {-100} and notes[0]["value"] == "0%"
    four = replace(one, summon={"limit": 4, "persistent": True, "duration": 0, "reviveBase": 12})
    mods, notes = models.danse_macabre_model([pain, four], supports)
    assert mods == [] or all(m["value"] == pytest.approx(0.0, abs=0.01) for m in mods)
    slow = replace(four, summon={**four.summon, "reviveSpeed": 0.6})  # (Sacrifice's slower revival: one 12.5 s timer)
    mods, notes = models.danse_macabre_model([pain, slow], supports)
    # (both casts' 4 dead by 6 s, the timer full again then: back at 18.5 s, up 12 of it)
    assert notes[0]["value"] == "65%" and all(m["value"] == pytest.approx(-100 * 6.5 / 18.5, abs=0.01) for m in mods)
    assert models.danse_macabre_model([pain, four], {3: []}) == ([], [])
    many = replace(one, summon={"limit": 8, "persistent": True, "duration": 0, "reviveBase": 12})
    assert not [m for m in models.danse_macabre_model([pain, many], supports)[0] if abs(m["value"]) > 0.01]  # (always 2)
    two = replace(one, summon={"limit": 2, "persistent": True, "duration": 0, "reviveBase": 12})
    mods, notes = models.danse_macabre_model([pain, two], supports)
    assert notes[0]["value"] == "80%" and all(m["value"] == pytest.approx(-20.0, abs=0.01) for m in mods)


def test_coursing_current_is_noted_as_zero_on_a_lone_boss():
    assert models.coursing_current_note([Skill("Spark")]) == []
    assert models.coursing_current_note([Skill("Coursing Current", triggered=True)])[0]["value"] == 0


def test_culling_strike_ii_threshold_buff_is_fed_by_culled_adds_for_20_seconds():
    cs = {"support_culling_strike_threshold_+%_on_cull_for_seconds_from_code": 20}
    attack = models.Skill("Spear Throw", group=1, attack=True, support_stats=cs)
    mods, notes = models.gem_stat_model([attack], main=attack, stats={})
    assert mods == [] and any("lone boss" in n["basis"] for n in notes if "Culling Strike II" in n["label"])
    mods, _ = models.gem_stat_model([attack], main=attack, stats={models.CULLS_STAT: 1 / 40})  # (20 s of every 40)
    assert [(m["line"], round(m["scale"], 6), m.get("skill")) for m in mods] == [
        ("1% increased Culling Strike Threshold", 10.0, None)]


def test_profanity_needs_the_builds_own_corpses_and_is_0_without():
    for stats_, label in [({"support_chaos_damage_+%_final_if_corpse_consumed_on_use": 30,
                            "skill_consume_up_to_X_corpses_on_use": 1}, "Profanity I"),
                          ({"support_chaos_damage_+%_final_per_corpse_consumed_on_use": 5,
                            "skill_consume_up_to_X_corpses_on_use": 10}, "Profanity II")]:
        spell = models.Skill("Bone Cage", group=1, support_stats=stats_)
        mods, notes = models.gem_stat_model([spell], main=spell, stats={"Speed": 2})
        assert mods == [] and any("single boss" in n["basis"] for n in notes if label in n["label"])


def test_retaliate_waits_for_the_players_stun_bar_and_scales_with_it(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5's line; 1.0's: tests/test_gemb1.py)
    ret = {"support_max_attack_damage_+%_final_from_current_poise": 40}
    strike = models.Skill("Falling Thunder", group=1, attack=True, support_stats=ret)
    mods, notes = models.gem_stat_model([strike], main=strike, stats={})
    assert mods == [] and "Stun Bar" in notes[0]["basis"]
    mods, _ = models.gem_stat_model([strike], main=strike, stats={models.STUN_BAR_STAT: 0.25})
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [("1% more Attack Damage", 10.0, "Falling Thunder")]


def test_encroaching_ground_and_tremors_are_parts_for_their_models():
    ground = models.Skill("Flame Wall", group=1, support_stats={
        "support_ground_effect_area_of_effect_+%_final_per_second": 20,
        "support_ground_effect_area_of_effect_+%_final_per_second_max": 100})
    assert models.support_part_scale(ground, "ground_area")[0] == {"GroundAreaIncPercentPerSecond": 20,
                                                                   "GroundAreaIncPercentMax": 100}
    tremors = {"support_slam_chance_for_one_additional_aftershock_%": 30,
               "support_slam_chance_for_two_additional_aftershocks_%": 15,
               "support_slam_chance_for_three_additional_aftershocks_%": 10, "support_unstable_earth_damage_+%_final": -35}
    slam = models.Skill("Earthquake", group=1, attack=True, support_stats=tremors)
    assert models.support_part_scale(slam, "aftershocks")[0] == {"AftershockChanceOne": 30, "AftershockChanceTwo": 15,
                                                                 "AftershockChanceThree": 10}
    mods, _ = models.gem_stat_model([slam], main=slam, stats={})  # (the 35% less on every use: no part needed)
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [("1% more Damage", -35.0, "Earthquake")]


def test_acrimony_moves_nothing_the_tool_rates():
    from builder.ledger import gem_stat_entries

    entry = next(e for e in gem_stat_entries() if e.id == "supports-acrimony-enemy-life-regeneration")
    assert not entry.replace and entry.pattern.search(
        "skill_enemies_affected_by_non_ailment_damage_over_time_life_regeneration_rate_+%")


def test_reverberate_and_aftershock_iii_raise_the_summed_aftershock_chance_by_attack_time():
    """MECHB7 (AUDIT19 A19-2): chance_to_aftershock_+%_per_250_ms_attack_time 15 (Aftershock III, Reverberate):
    "Supported Skills have 15% increased chance to cause Aftershocks for every quarter second of Attack time"."""
    sunder = models.Skill("Sunder", group=1, attack=True)
    slam = {"Attack", "Slam", "Melee", "Area"}
    gems = [{"name": "Aftershock I"}, {"name": "Reverberate"}]
    # 1 attack/s: 4 quarters x 15% = 60% increased: 25% -> 40%
    mods, notes = models.aftershock_model([], {"Speed": 1.0}, sunder, slam, gems, set())
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 40.0, "Sunder"), 1.4)]
    assert "Reverberate" in notes[0]["basis"]
    # Reverberate alone gives no chance, so nothing
    assert models.aftershock_model([], {"Speed": 1.0}, sunder, slam, [{"name": "Reverberate"}], set()) == ([], [])
    # Aftershock III's own 15%, its 15% per quarter and Reverberate's: 15% x (1 + 8 x 30%) at 2 s per attack = 51%
    gems = [{"name": "Aftershock III"}, {"name": "Reverberate"}]
    mods, _ = models.aftershock_model([], {"Speed": 0.5}, sunder, slam, gems, set())
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 15 * (1 + 8 * 0.30), "Sunder"), 1.51)]
    # a triggered slam: Aftershock III doesn't support it, Reverberate does (only the "Slam Skills" line's chance)
    fired = replace(sunder, triggered=True)
    any_slam = ["50% chance for Slam Skills to cause an additional Aftershock"]
    total, why = models.aftershock_chance(any_slam, gems, False, True, False, 1.0)
    assert total == pytest.approx(50 * 1.6) and "Reverberate" in why[-1]
    assert fired.triggered


def test_apocalypse_disasters_fire_a_third_each_while_its_buff_is_up():
    """MECHB7 (kw-unleash item 1, RESEARCH20 #114: PoB gives the three disasters 0 uses): one every 0.75 s while the
    12 s buff is up, a third each; Hailstorm's 9 bolts as 9 hits."""
    mods, notes = models.apocalypse_model(1 / 24, "test")  # up half the fight
    rates = {m["skill"]: m["value"] for m in mods if m["key"] == "triggerRate"}
    each = 0.5 / 0.75 / 3
    assert rates["Meteor"] == pytest.approx(each, rel=1e-4)
    assert rates["Crash Lightning"] == pytest.approx(each, rel=1e-4)
    assert rates["Hailstorm"] == pytest.approx(9 * each, rel=1e-4)
    assert all(m["value"] is True for m in mods if m["key"] == "triggered")
    assert notes[0]["confidence"] == "LOW"
    # kept up all fight, 20% increased frequency; only the sub-skills present get a rate
    mods, _ = models.apocalypse_model(1.0, "test", 20.0, {"Meteor"})
    assert [m["skill"] for m in mods] == ["Meteor", "Meteor"]
    assert mods[0]["value"] == pytest.approx(1.2 / 0.75 / 3, rel=1e-4)
    # no Glory: no disasters
    mods, _ = models.apocalypse_model(0.0, "test")
    assert all(m["value"] == 0 for m in mods if m["key"] == "triggerRate")


def test_boss_hits_per_damage_type_from_the_games_tables(arbiter_default):
    """MECHC6, MECHC31 (RESEARCH26 R26-1): each boss skill's own hit from the game files at level 82: spells by their own
    effectiveness (the Arbiter's Pulsing Ball 1,441 Fire raw, Fireball Impact 649), attacks by 353.67 x the boss's
    multiplier x the skill's own BaseMultiplier (Chasm Slam x2.0, 30% of it Fire); x0.65 x the level's more (Elemental
    x4, Chaos x2); without the 0.65 the harsher reading; the converted-only low bound gives base elemental spells no
    level more. The survival check takes each type's biggest ordinary hit; Flame Seed / Bullet Hell High (28,825 Fire
    raw, red flash) are nukes with their own row. PoB gets each type's average hit (config_vars, the bridge's default),
    and sums of damage taken weight each type by its share of the boss's hits."""
    from builder import ENGINE_DIR
    from builder.search import boss_hits

    head = boss_hits.hit_sizes("Arbiter of Ash")
    assert head["Fire"] == pytest.approx(1441.0 * 0.65 * 4, rel=1e-3)  # Pulsing Ball
    assert head["Physical"] == pytest.approx(353.67 * 4.5 * 2.0 * 0.7 * 0.65, rel=1e-3)  # Chasm Slam's Physical part
    assert head["Cold"] == head["Lightning"] == head["Chaos"] == 0.0  # (RESEARCH13: Fire 17, Physical 7 skills)
    assert boss_hits.biggest_skills("Arbiter of Ash") == {"Physical": "GADemonClawBossChasmSlam",
                                                          "Fire": "MPSDemonClawBossPulsingBall"}
    harsh = boss_hits.hit_sizes("Arbiter of Ash", "harsh")
    assert harsh["Fire"] == pytest.approx(head["Fire"] / 0.65) and harsh["Physical"] == pytest.approx(head["Physical"] / 0.65)
    # low bound: no level more on base elemental spells; Chasm Slam's converted Fire keeps it (955 x 0.65 x 4)
    assert boss_hits.hit_sizes("Arbiter of Ash", "low")["Fire"] == pytest.approx(353.67 * 4.5 * 2.0 * 0.3 * 0.65 * 4, rel=1e-3)
    nukes = boss_hits.nuke_hits("Arbiter of Ash")
    assert nukes["Fire"][0] == pytest.approx(28825 * 0.65 * 4, rel=1e-3)
    assert "BulletHell" in nukes["Fire"][1] or "FlameSeed" in nukes["Fire"][1]  # (both 28,825 raw)
    assert not boss_hits.nuke_hits("Vessel of Kulemak")
    # Kulemak's Cleave (BaseEffectiveness 17.5): 2,522 Cold raw (RESEARCH26's table)
    assert boss_hits.hit_sizes("Vessel of Kulemak")["Cold"] == pytest.approx(2522 * 0.65 * 4, rel=2e-3)
    # PoB's per-hit input: each type's average ordinary hit, at most its biggest
    mean = boss_hits.mean_hits("Arbiter of Ash")
    assert 0 < mean["Fire"] < head["Fire"] and 0 < mean["Physical"] <= head["Physical"]
    assert boss_hits.config_vars("Arbiter of Ash")["enemyFireDamage"] == round(mean["Fire"])
    assert boss_hits.type_shares()["Fire"] == pytest.approx(17 / 24)
    assert boss_hits.type_taken({"PhysicalTakenHit": 700, "FireTakenHit": 1700}) == pytest.approx(700 * 7 / 24 + 1700 * 17 / 24)
    # the bridge's resetConfig default is the Arbiter's config_vars
    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    block = source[source.index("local BOSS_HITS_DEFAULT"):source.index("}", source.index("local BOSS_HITS_DEFAULT"))]
    for var, value in boss_hits.config_vars(boss_hits.DEFAULT_BOSS).items():
        assert f"{var} = {value}" in block
    # the report row: survives, passes only at the headline, one hit kills
    tough = {"PhysicalMaximumHitTaken": "inf", "FireMaximumHitTaken": 7000}
    text = boss_hits.survival_text(tough)
    assert "survives every reading" in text[1] and "nukes" in text[3] and "kills" in text[3]
    middle = boss_hits.survival({"PhysicalMaximumHitTaken": 2500, "FireMaximumHitTaken": 4500})
    assert middle["headline_only"] and middle["fails"]["harsh"] == ["Fire"]
    assert "unique 35% less" in boss_hits.survival_text({"PhysicalMaximumHitTaken": 2500, "FireMaximumHitTaken": 4500})[1]
    weak = boss_hits.survival_text({"PhysicalMaximumHitTaken": 2500, "FireMaximumHitTaken": 2000})
    assert "one hit kills: Fire" in weak[1] and "low bound" in weak[1] and weak[2] is None
    assert "3,747 at most" in boss_hits.hits_note()["value"] and "walk out" in boss_hits.hits_note()["value"]


def test_flasks_weight_the_damage_taken_per_type_by_the_bosss_hits(arbiter_default):
    """MECHC6: the bridge sends each type's damage taken per hit; a flask's Life lost counts the average landed hit."""
    from builder.search.flasks import taken_per_hit

    assert taken_per_hit({"takenHit": 900, "takenByType": {"Physical": 700, "Fire": 1700, "Cold": 0}}) == pytest.approx(
        700 * 7 / 24 + 1700 * 17 / 24)
    assert taken_per_hit({"takenHit": 900}) == 900.0


def test_einhars_beastrite_strike_deals_nothing_to_a_boss_above_low_life():
    strike = models.Skill("Bone Splinter", group=1, attack=True, support_stats={"can_only_damage_low_life_enemies": 1})
    mods, notes = models.gem_stat_model([strike], main=strike, stats={})
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [("1% more Damage", -100.0, "Bone Splinter")]
    assert "Low Life" in notes[0]["basis"] and "play" in notes[0]


@pytest.mark.usefixtures("pob_cadence")
def test_tuls_avalanche_echoes_once_per_seal_from_the_builds_blocks():
    tul = {"skill_echoes_per_seal_broken": 1, "base_maximum_seals_for_skill": 4}
    spell = models.Skill("Frost Bomb", group=1, spell=True, support_stats=tul)
    base = {"Speed": 2.0, "enemySkillTime": 1.0, "EvadeChance": 0, "EffectiveBlockChance": 50}
    # (GEM14: Frost Bomb's own Exposure growth adds a DebuffEffect mod; this test is about the Seals, so it's left out)
    seals = lambda ms: [m for m in ms if m.get("name") != "DebuffEffect"]
    mods, _ = models.gem_stat_model([spell], main=spell, stats=base)
    mods = seals(mods)  # 0.5 blocks/s -> 0.25 Seals/s over 2 casts/s
    assert [(m["line"], round(m["scale"], 6), m.get("skill")) for m in mods] == [("1% more Damage", 12.5, "Frost Bomb")]
    mods, notes = models.gem_stat_model([spell], main=spell, stats={**base, "EffectiveBlockChance": 0})
    assert seals(mods) == [] and any("Block" in n["basis"] for n in notes)
    side = models.Skill("Frost Bomb", group=2, spell=True, support_stats=tul)
    assert models.gem_stat_model([side], main=spell, stats=base)[0] == []
    other = models.Skill("Frost Bomb", group=1, spell=True, support_stats={**tul, "base_maximum_seals_for_skill": 7})
    assert seals(models.gem_stat_model([other], main=other, stats=base)[0]) == []  # (another Seal support: A13-4)


def test_witchtoads_explode_at_their_curse_areas_share_and_count_as_minions_dying():
    """MECHB8: Doedre's Undoing spawns a Witchtoad every 0.25 s in the cursed area; Dark Consequences explodes each one.
    PoB counts 4 a second whether or not an area is up; the model scales that by the curse's share."""
    despair = Skill("Despair", group=4, spell=True, cast_time=0.7)
    toad = Skill(models.DARK_CONSEQUENCES, group=4, spell=True, triggered=True, cast_time=1.0)
    by_hand = models.CurseUse("Despair", 1.0, "cast by hand", True)
    mods, notes, groups, died = models.toad_model([despair, toad], [by_hand])
    rate = next(m for m in mods if m["key"] == "triggerRate")
    # (MECHB52, RESEARCH44 R44-13: a toad takes ~1.2 s to explode, so the Limit of 4 holds an area to 4 / 1.2 a second)
    assert rate["skill"] == models.DARK_CONSEQUENCES and rate["value"] == pytest.approx(0.25 * 4 / 1.2, abs=1e-3)
    assert groups == {4} and died == pytest.approx(4 / 1.2) and notes[0]["value"] == pytest.approx(4 / 1.2, abs=1e-3)
    assert notes[0]["confidence"] == "MEDIUM-LOW" and "Limit of 4" in notes[0]["basis"] and "R44-13" in notes[0]["basis"]
    assert "OVERCOUNT" not in notes[0]["basis"] and "1.1 s a toad, 3.64" in notes[0]["basis"]
    meta = models.CurseUse("Despair", 0.25, "triggered")
    mods, _, groups, died = models.toad_model([despair, toad], [meta])
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(0.25 * 0.25 * 4 / 1.2, abs=1e-3)
    assert died == pytest.approx(0.25 * 4 / 1.2)
    mods, _, groups, died = models.toad_model([despair, toad], [])
    assert groups == set() and died == 0.0  # no curse applied: no area, no toads
    assert models.toad_model([despair], [by_hand]) == ([], [], set(), 0.0)


def test_minion_died_rate_sums_kills_toads_offerings_and_temporary_minions():
    """MECHB8 (#95): "when a Minion Dies" counts expired, despawned and used-up minions, not only Killed ones."""
    skeletons = Skill("Skeletal Warrior", group=2, summon={"persistent": True, "duration": 0, "limit": 4})
    offering = Skill("Pain Offering", group=3, spell=True)
    nothing, how = models.minion_died_rate([skeletons], None, {})
    assert nothing == 0.0 and "not counted" in how
    alone, _ = models.minion_died_rate([skeletons, offering], None, {})
    # one skeleton every 6 s: the timer (7.5 s, 5.25 s after the second) ends before the third, so each cast finds one
    assert alone == pytest.approx(1 / 6.0)
    danse, _ = models.minion_died_rate([skeletons, offering], None, {}, {3: [models.DANSE_MACABRE]})
    assert danse == pytest.approx(2 / 6.0)  # two a cast
    toads, how = models.minion_died_rate([skeletons], None, {}, toads=4.0)
    assert toads == pytest.approx(4.0) and "Witchtoads" in how
    ward = Skill("Wardbound Minions", group=5, spell=True, triggered=True, minion={"duration": 15})
    temp, _ = models.minion_died_rate([ward], None, {}, rates={"Wardbound Minions": 0.2})
    assert temp == pytest.approx(0.2)


def test_totem_count_counts_each_totem_up_less_other_totem_skills():
    """MECHB8: PoB prices one totem; the damaging part (Vile Effusion) counts the summoner's Totem Limit, shared with the
    build's other totem skills (KeywordPopups Totem)."""
    effigy = Skill("Dark Effigy", group=1, totem_limit=3)
    effusion = Skill("Vile Effusion", group=1, spell=True)
    mods, notes = models.totem_count_model([effigy, effusion], effusion)
    assert mods[0]["skill"] == "Vile Effusion" and mods[0]["scale"] == pytest.approx(200.0) and notes[0]["value"] == 3
    shockwave = Skill("Shockwave Totem", group=2, totem_limit=3)
    mods, notes = models.totem_count_model([effigy, effusion, shockwave], effusion)
    assert mods[0]["scale"] == pytest.approx(100.0) and "Shockwave Totem" in notes[0]["basis"]
    assert models.totem_count_model([Skill("Dark Effigy", group=1, totem_limit=1), effusion], effusion) == ([], [])
    spell_totem = Skill("Spell Totem", group=1, totem_limit=2)
    assert models.totem_count_model([spell_totem, effusion], effusion) == ([], [])  # (totem_model's)



def test_ancestral_bonds_doubling_counts_the_builds_totem_adders_on_every_totem_model():
    """MECHB34 (RESEARCH27 R27-1..5, the manager 15 Nov 23:30): "Your Totem Limit is doubled" against the build's "+N
    Totems" lines. PoB leaves the doubling unparsed (ModCache 9994), so the other totems' model, which read PoB's limit
    (base + adds), now doubles it; Spell Totem's model, which read only the gem level's base, now counts the adds too.
    Headline (base + adds) x 2; (base x 2) + adds is the lower row (the order is UNVERIFIED)."""
    bond = ["Your Totem Limit is doubled"]
    effigy = Skill("Dark Effigy", group=1, totem_limit=3, totem_limit_own=2)  # (2 its own, +1 from a line)
    effusion = Skill("Vile Effusion", group=1, spell=True)
    mods, notes = models.totem_count_model([effigy, effusion], effusion, bond)
    assert notes[0]["value"] == 6 and mods[0]["scale"] == pytest.approx(500.0)
    assert "(2 + 1) x 2 = 6" in notes[0]["basis"] and "lower row (2 x 2) + 1 = 5" in notes[0]["basis"]
    assert models.totem_count_model([effigy, effusion], effusion)[1][0]["value"] == 3  # (no keystone: PoB's 3)
    # no own value read (an older bridge): PoB's limit taken as all base
    mods, notes = models.totem_count_model([Skill("Dark Effigy", group=1, totem_limit=3), effusion], effusion, bond)
    assert notes[0]["value"] == 6 and "lower row" not in notes[0]["basis"]
    # Spell Totem: 2 at gem level 20, +1 from a line (PoB's 3 less its own 2), doubled: 6; capped by Spirit with the keystone
    main = Skill("Fireball", group=1, spell=True, cast_time=0.75)
    totem = Skill("Spell Totem", group=1, totem_limit=3, totem_limit_own=2)
    texts = bond + ["No Charge requirement for placing Totems"]
    mods, notes = models.totem_model([main, totem], {"SpiritUnreserved": 1000}, texts, {"Spell Totem": 20}, main)
    assert notes[0]["value"] == 6 and "(2 + 1) x 2 = 6" in notes[0]["basis"] and "lower row (2 x 2) + 1 = 5" in notes[0]["basis"]
    mods, notes = models.totem_model([main, Skill("Spell Totem", group=1, totem_limit=3, totem_limit_own=2)],
                                     {"SpiritUnreserved": 1000}, ["No Charge requirement for placing Totems"],
                                     {"Spell Totem": 20}, main)
    assert notes[0]["value"] == 3 and "+1 from the build's lines" in notes[0]["basis"]


def test_splinter_totems_splinters_count_at_the_lower_reading(monkeypatch):
    """MECHB34 (RESEARCH26 R26-76, LOW): Splinter Totem I's totem acts 1 + 2 + 4 times (5.16 full-totem actions at -20%
    damage per splinter), then is placed again; the stages acting at once (x>1) or in turn (x<1): the lower counted."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR60: 0.5's numbers; 1.0's: test_mechr60_numbers10)
    low, high, how = models.splinter_factor(2, 1, -20, -10, 1.0, 1.0)
    at_once = 1 + 1 / 0.9 + 1 / 0.81 + 1.0
    in_turn = 1 + 2 / 0.9 + 4 / 0.81 + 1.0
    assert high == pytest.approx(5.16 / at_once) and low == pytest.approx(5.16 / in_turn) and low < 1 < high
    assert "acts 7 times" in how and "5.16 full-totem" in how
    totem = Skill("Shockwave Totem", group=1, totem_limit=1, cast_time=0.6,
                  support_stats={models.TOTEM_ONE_STAT: 1, models.TOTEM_SPLINTER_STAT: 2,
                                 models.SPLINTER_ACTIONS_STAT: 1, models.SPLINTER_DAMAGE_STAT: -20,
                                 models.SPLINTER_SPEED_STAT: -10})
    slam = Skill("Shockwave Slam", group=1, attack=True)
    mods, notes = models.totem_count_model([totem, slam], slam, [], {"Speed": 2.0})
    want = models.splinter_factor(2, 1, -20, -10, 0.5, 0.6)[0]
    assert mods == [models.raw_mod("DPS", "MORE", 100 * (want - 1), "Shockwave Slam")]
    assert notes[0]["value"] == f"x{want:.3f}" and "R26-76" in notes[0]["basis"] and "Stays one totem (PoB): x1" in notes[0]["play"]
    assert models.totem_count_model([totem, slam], slam) == ([], [])  # (no Speed read: as before)

def test_wildwoods_gifts_blooms_give_flasks_and_charms_charges():
    """MECHC7 (#105): one Ancient Bloom per breach_flame_spawn_rate_ms, a third each kind (LOW-MEDIUM), 5 charges to every
    flask / charm of its kind; the Blooms' increased effect only in the note (UNVERIFIED that it scales the 5)."""
    from builder.search.flasks import Charges, bloom_charges, charge_use_rate, charges_per_second

    gain = Charges.from_bridge({"blooms": {"rate": 1000 / 1210, "life": 5, "mana": 5, "charm": 5, "effect": 100}})
    each = 1000 / 1210 / 3 * 5
    assert bloom_charges(gain, "Mana") == pytest.approx(each)
    assert bloom_charges(gain, "Mana", effect=True) == pytest.approx(2 * each)
    assert charges_per_second({"kind": "Flask"}, gain, "Mana") == pytest.approx(each)
    assert charges_per_second({"kind": "Charm"}, gain, None) == pytest.approx(each)
    rate, how = charge_use_rate({"kind": "Flask"}, gain, "Mana", 5)
    assert rate == pytest.approx(each / 5) and "Ancient Blooms" in how and "UNVERIFIED" in how
    assert bloom_charges(Charges.from_bridge({}), "Life") == 0.0

@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_boss_model_fields_mechd1():
    """MECHD1 (the boss model): one Monster Category per boss (RESEARCH23 #138; the King by form, #147), the King's 1.75
    bars, add kills per preset (AUDIT16 A16-2), the boss's own stun threshold (RESEARCH18 #91) and Heavy Stun duration
    (RESEARCH19 #98), Zarokh's Freeze / Electrocute immunity (AUDIT9 A9-7)."""
    from builder.search import bosses
    p = bosses.PRESETS
    assert p["Arbiter of Ash"].category == "Demon" and p["Olroth, Origin of the Fall"].category == "Undead"
    assert p["Zarokh, the Temporal"].category == "Construct" and p["The Raven Trickster"].category == "Humanoid"
    assert p["The King in the Mists"].category == {"Humanoid": 0.43, "Demon": 0.57}
    assert p["The Aberration"].category == "Demon" and p["Vessel of Kulemak"].poise == 81  # (MECHD2)
    assert p["The King in the Mists"].life == 6271939  # 1.75 x 3,583,965
    king, _ = bosses.kills_per_second("The King in the Mists")
    assert king == pytest.approx(2 * 0.43 / 25)  # (MECHB81, R74-1: two totems a summon)
    assert bosses.kills_per_second("Atziri, the Red Queen")[0] == pytest.approx(1 / 45)
    assert bosses.kills_per_second()[0] == 0.0  # the Arbiter of Ash: no adds found
    assert bosses.kill_stats("Atziri, the Red Queen")[models.CULLS_STAT] == pytest.approx(1 / 45)
    # stun: the default's scale is the old Arbiter one; Olroth's lower threshold and longer stun
    stats = {"HeavyStunBuildupAvg": 10, "Speed": 2, "HitChance": 100, "PhysicalHitAverage": 100}
    assert models.ailment_scale(stats, "Freeze") == pytest.approx(models.AILMENT_BOSS)
    olroth = {**stats, "_boss": "Olroth, Origin of the Fall"}
    t = 1 / (0.10 * 938 / 703 * 2.0)
    d = bosses.of(olroth).heavy_stun_s  # (MECH80: the bar doesn't fill during the stun, RESEARCH26 R26-45)
    every = d + models.repeat_every(t, 6.0, 16.5 - d)
    assert models.heavy_stun_rate(olroth)[0] == pytest.approx(1 / every)
    assert models.heavy_stunned_share(olroth)[0] == pytest.approx(d / every)
    # Heavy Stunned share at a 2 s fill (A16-3): the 4 s stun, then 6t = 12 s inside the 12.5 s left: 4 / 16 (4 / 12 before)
    fast = {**stats, "HeavyStunBuildupAvg": 25 / (938 / 1235)}  # 25% of the bar per hit at 2 hits/s: 2 s
    assert models.heavy_stunned_share(fast)[0] == pytest.approx(4 / 16)
    zarokh = {"_boss": "Zarokh, the Temporal", "Speed": 2, "HitChance": 100, "FreezeBuildupAvg": 50,
              "ElectrocuteBuildupAvg": 50, "PinBuildupAvg": 50}
    assert models.buildup_rate(zarokh, "Freeze") == 0.0 and models.buildup_rate(zarokh, "Electrocute") == 0.0
    assert models.buildup_rate(zarokh, "Pin") == 0.0 or models.ailment_scale(zarokh, "Pin") == 1.0



def test_tremors_adds_its_expected_aftershocks_and_lands_ailments_once_per_slam():
    """MECHB9 (COVE10's parts): Tremors' 30 / 15 / 10% for 1 / 2 / 3 more Aftershocks is 0.9 more hits a slam, on top of
    the summed single chance; a one-slot Ignite lands at most once per slam's hits (one roll for Tremors, UNVERIFIED)."""
    tremors = {"support_slam_chance_for_one_additional_aftershock_%": 30,
               "support_slam_chance_for_two_additional_aftershocks_%": 15,
               "support_slam_chance_for_three_additional_aftershocks_%": 10}
    quake = models.Skill("Earthquake", group=1, attack=True, support_stats=tremors)
    slam = {"Attack", "Slam", "Melee", "Area"}
    mods, notes = models.aftershock_model([], {"IgniteChanceOnHit": 50, "IgniteStacksMax": 1}, quake, slam, [], set())
    miss = 0.45 + 0.30 * 0.5 + 0.15 * 0.25 + 0.10 * 0.125  # no Ignite from Tremors' extra hits
    real = (1 - 0.5 * miss) / 0.5
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 90.0, "Earthquake"), 1.9),
                    models.raw_mod("EnemyIgniteDuration", "MORE", round(100 * (real / 1.9 - 1), 3), "Earthquake")]
    assert "Tremors" in notes[0]["value"] and "UNVERIFIED" in notes[0]["basis"]
    # with Aftershock II's 35% as well: 1 + 0.35 + 0.9 hits
    mods, _ = models.aftershock_model([], {}, quake, slam, [{"name": "Aftershock II"}], set())
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 125.0, "Earthquake"), 2.25)]


def test_kills_keep_enemies_apart_from_your_own_minions_killed():
    """MECHB9 (the ruling on A17-4): your own minions Killed count as Kills (LOW, with a without row), but never for a
    line that says "an enemy"; the boss preset's adds are the enemies (AddKillsPerSecond, MECH-D's)."""
    assert models.kill_rate({})[:2] == (0.0, 0.0) and models.kills_note(models.kill_rate({})) == []
    enemies, total, how = models.kill_rate({models.ADD_KILLS_STAT: 0.04}, 0.3, "Sacrifice")
    assert (enemies, total) == (0.04, pytest.approx(0.34)) and "A17-4" in how
    note = models.kills_note((enemies, total, how))[0]
    assert note["confidence"] == "LOW" and "without it 0.040/s" in note["play"]
    skeletons = Skill("Skeletal Warrior", group=2, summon={"persistent": True, "duration": 0, "limit": 4, "undead": True})
    bone = Skill("Bone Cage", group=1, spell=True, corpses=True)
    own, own_how = models.minion_deaths([skeletons, bone, Skill("Sacrifice", group=3)], bone, {"Speed": 1.0})
    assert own > 0 and models.kill_rate({}, own, own_how)[:2] == (0.0, pytest.approx(own))


def test_heartbound_loop_hurts_you_at_the_minion_death_rate():
    """MECHB9: "300 Physical Damage taken on Minion Death" at minion_died_rate's rate (any death, not only Killed); two
    rings add up; no deaths, no damage (with a note)."""
    lines = ["300 Physical Damage taken on Minion Death", "1000 Physical Damage taken on Minion Death", "Minions Revive 10% faster"]
    taken, notes = models.heartbound_damage(lines, (0.5, "Offerings"))
    assert taken == pytest.approx(650.0) and notes[0]["confidence"] == "LOW" and "Offerings" in notes[0]["basis"]
    taken, notes = models.heartbound_damage(lines[:1], (0.0, "nothing kills them"))
    assert taken == 0.0 and "costs no Life" in notes[0]["play"]
    assert models.heartbound_damage(lines[2:], (1.0, "")) == (0.0, [])


def test_pustule_cap_holds_the_explosion_to_one_a_fuse():
    """Poison Spores (MECHB10): one Pustule per enemy, bursting after PoB's Detonation Time (15 s base)."""
    from builder.search import models

    mods, notes = models.pustule_cap([{"speed": 1.2, "detonationTime": 15}])
    assert mods == [models.raw_mod("DPS", "MORE", 100 * (1 / 18 - 1), "Poison Spores")] and notes[0]["value"] == "x0.056"
    mods, _ = models.pustule_cap([{"speed": 0.6, "detonationTime": 12}, {"speed": 0.6, "detonationTime": 15}])
    assert abs(mods[0]["value"] - 100 * (1 / 12 / 1.2 - 1)) < 0.01  # (two Spores groups share the boss's one Pustule)
    assert models.pustule_cap([{"speed": 0.05, "detonationTime": 15}]) == ([], [])  # (slower than the fuse: as PoB)
    assert models.pustule_cap([{"speed": 1.0}])[1][0]["basis"].count("PoB gave no Detonation Time") == 1
    found = [models.Skill("Poison Spores", 2, stat_set="Pustule Explosion"), models.Skill("Poison Spores", 3, stat_set="Toxic Pustule")]
    assert models.pustule_groups(found) == [2]


def test_toxic_domain_pustules_are_held_to_one_a_fuse_too():
    """Toxic Domain (AUDIT23 A23-1): "Each enemy can have up to 1 Pustule attached", 15 s fuse, like Poison Spores."""
    from builder.search import models

    found = [models.Skill("Toxic Domain", 4, stat_set="Pustule Explosion"), models.Skill("Poison Spores", 2, stat_set="Pustule Explosion")]
    assert models.pustule_groups(found, "Toxic Domain") == [4] and models.pustule_groups(found) == [2]
    mods, notes = models.pustule_cap([{"speed": 2.0, "detonationTime": 15}], "Toxic Domain")
    assert mods == [models.raw_mod("DPS", "MORE", 100 * (1 / 30 - 1), "Toxic Domain")]
    assert notes[0]["label"].startswith("Toxic Domain")


def test_toxic_growth_bursts_at_most_its_pustule_limit_a_fuse(monkeypatch):
    """Toxic Growth (MECHB14): 5 Pustules a cast under a Limit of 5 (a new one makes the oldest disappear), 15 s fuse:
    at most Limit / fuse bursts a second, the Limit from the bridge (quality and "+N to Limit") or the base 5."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    from builder.search import models

    found = [models.Skill("Toxic Growth", 3, stat_set="Explosion"), models.Skill("Toxic Growth", 5, stat_set="Pustules")]
    assert models.pustule_groups(found, "Toxic Growth") == [3]
    # (MECHB44, RESEARCH35 R35-4: of the Limit, those whose 0.8 m burst reaches the boss in the 4.5 m spread: 1 of 5 on
    # the 0.3 m default, so at most 1 / 15 a second, not 5 / 15: an OVERCOUNT fixed; every Pustule the old row)
    # (JEWEL19, A62-30 + R98-2: no one-a-fuse floor; the landing model alone: 0.30 of 5 on the 0.3 m boss; the floor a row)
    assert models.pustules_on_boss(5, 0.3) == pytest.approx(5 * (1.1 / 4.5) ** 2)
    assert models.pustules_on_boss(5, 0.3, 2.3) == pytest.approx(5 * (2.6 / 4.5) ** 2)
    mods, notes = models.pustule_cap([{"speed": 1.5, "detonationTime": 15}], "Toxic Growth")
    reach0 = 5 * (1.1 / 4.5) ** 2
    assert mods == [models.raw_mod("DPS", "MORE", 100 * (reach0 / 15 / 1.5 - 1), "Toxic Growth")]
    assert notes[0]["value"] == f"x{reach0 / 15 / 1.5:.3f}" and "Limit, base" in notes[0]["basis"]
    assert "once every 15 s" in notes[0]["play"] and "aim floor" in notes[0]["basis"]
    assert "R35-4" in notes[0]["basis"] and "the old reading" in notes[0]["basis"]
    big = models.pustule_cap([{"speed": 1.5, "detonationTime": 15, "pustuleLimit": 7}], "Toxic Growth", radius=2.0)[0]
    reach = models.pustules_on_boss(7, 2.0)
    assert abs(big[0]["value"] - 100 * (reach / 15 / 1.5 - 1)) < 0.01 and reach > 1
    assert models.pustule_cap([{"speed": 0.01, "detonationTime": 15}], "Toxic Growth") == ([], [])  # (under 0.30 / 15: as PoB)


def test_pustule_stored_poison_is_scored_for_a_carried_pustule():
    """MECHB15 (AUDIT25 A25-8): stored Poison's up-to-300%-harder burst, from PoB's Poison DPS x the fuse, 1% more per X
    (969 at level 20), capped at the set's maximum; nothing with no Poison or no stat read. MECHB34 (RESEARCH26 R26-79,
    ASSUMED LOW-MEDIUM): the boss's Poisons reach its attached Pustule, so it's scored (x1 the "without it" row); Toxic
    Growth's ground Pustules stay a row."""
    from builder.search import models

    rate = {"speed": 1.2, "detonationTime": 15, "storedPoisonPerPercent": 969, "storedPoisonMaxMore": 300}
    more, how = models.pustule_stored([rate], 10_000, 15)
    assert abs(more - 150_000 / 969) < 1e-6 and "150,000 stored" in how
    assert models.pustule_stored([rate], 1_000_000, 15)[0] == 300
    assert models.pustule_stored([rate], 0, 15) == (0.0, "")
    assert models.pustule_stored([{"speed": 1.2}], 10_000, 15) == (0.0, "")
    mods, notes = models.pustule_cap([rate], "Poison Spores", 10_000)
    scored, _ = models.pustule_cap([rate], "Poison Spores")
    assert mods[:1] == scored and mods[1] == models.line("1% more Damage", 150_000 / 969, skill="Poison Spores")
    assert len(notes) == 2 and notes[1]["value"] == "x2.55 (without it: x1)" and "R26-79" in notes[1]["basis"]
    # (R10 MECHBB3: 1.0.0 line 894 confirms the reading under 1.0: MEDIUM there, LOW-MEDIUM under 0.5)
    assert notes[1]["confidence"] == ("MEDIUM" if models.rules10.on() else "LOW-MEDIUM")
    assert "Without it: x1" in notes[1]["play"]
    mods, notes = models.pustule_cap([{**rate, "speed": 0.05}], "Poison Spores", 10_000)  # (under 1 / 15 a second)
    assert mods == [models.line("1% more Damage", 150_000 / 969, skill="Poison Spores")] and len(notes) == 1
    mods, notes = models.pustule_cap([{**rate, "pustuleLimit": 6}], "Toxic Growth", 10_000)  # (ground: not scored)
    assert not [m for m in mods if m.get("line") == "1% more Damage"] and "with it: x2.55" in notes[-1]["value"]


def test_a_one_totem_support_keeps_one_totem_up():
    """Splinter Totem I / II, Greatwood II, Cirel's Cultivation: "Supported Skills can only have one active Totem"
    (number_of_totems_allowed_is_1, AUDIT23 A23-3): no extra totems counted, whatever the Totem Limit."""
    from builder.search import models

    hammer = models.Skill("Hammer of the Gods", 1, attack=True)
    totem = models.Skill("Totem", 1, totem_limit=3, support_stats={models.TOTEM_ONE_STAT: 1})
    assert models.totem_count_model([hammer, totem], hammer) == ([], [])
    totem.support_stats = {}
    assert models.totem_count_model([hammer, totem], hammer)[1][0]["value"] == 3


def test_cat_o_nine_tails_low_life_cap_in_max_hit():
    """MECHC8: with LowLifeRecoveryCap the pool loses 65% of Life (Darkness still added); PoB's value kept."""
    stats = {"LowLifeRecoveryCap": 1, "Life": 1000, "Darkness": 0, "PhysicalTotalHitPool": 2000,
             "PhysicalMaximumHitTaken": 4000}
    out = models.with_darkness(dict(stats))
    assert out["PhysicalMaximumHitTaken"] == pytest.approx(4000 * (2000 - 650) / 2000)
    assert out["PoBPhysicalMaximumHitTaken"] == 4000
    assert models.with_darkness({**stats, "LowLifeRecoveryCap": 0})["PhysicalMaximumHitTaken"] == 4000
    assert "Low Life" in models.low_life_cap_note(stats)["label"] and models.low_life_cap_note({}) is None


def test_on_kill_charges_rage_and_onslaught_read_the_builds_kills():
    """MECHC9, AUDIT23 A23-4: on-kill lines read models.kill_rate's (enemies/s, all/s): "enemy" lines the boss's adds only,
    plain "on Kill" lines your own minions Killed too; "Rare or Unique" 0 (labelled); a weapon named must be held. Before,
    every one read 0 ("nothing dies on a single boss")."""
    from builder.search import conditions

    stats = {"_kills": (0.02, 0.1, "adds and minions"), "_weapon_types": ["Two Hand Axe"]}
    rate, how = conditions._charge_rate("25% chance to gain a Power Charge when you kill an enemy", "Power", stats)
    assert rate == pytest.approx(0.25 * 0.02) and "enemies only" in how
    assert conditions._charge_rate("Gain a Frenzy Charge on Kill", "Frenzy", stats)[0] == pytest.approx(0.1)
    assert conditions._charge_rate("Gain a Frenzy Charge on Kill", "Frenzy", {})[0] == 0.0  # (kills not read)
    assert conditions.kill_events("when you kill a rare or unique enemy", stats)[0] == 0.0
    rage, events, _ = conditions._rage_gain("Gain 5 Rage on Kill", stats, True)
    assert (rage, events) == (pytest.approx(0.5), pytest.approx(0.1))
    up, _ = conditions._onslaught_source("You gain Onslaught for 4 seconds on Kill", [], stats)
    assert up == pytest.approx(1 - math.exp(-0.4))
    up, _ = conditions._onslaught_source("50% chance to gain Onslaught on Killing Blow with Axes", [], stats)
    assert up == pytest.approx(1 - math.exp(-0.2))
    no_axe = {**stats, "_weapon_types": ["Quarterstaff"]}
    assert conditions._onslaught_source("50% chance to gain Onslaught on Killing Blow with Axes", [], no_axe)[0] == 0.0
    lone = {"_kills": (0.0, 0.0, "no enemy dies before the boss")}
    assert conditions._onslaught_source("You gain Onslaught for 4 seconds on Kill", [], lone)[0] == 0.0


def test_flasks_and_charms_gain_charges_from_the_bosss_adds():
    """MECHC9, A23-4: KeywordPopups Flask / Charm: a Normal enemy gives half its Power in charges; the adds are taken as
    Normal with Power models.ADD_POWER, before "increased Charges gained". Charges.of reads the request's boss preset."""
    from builder.search import bosses
    from builder.search.flasks import Charges, charge_use_rate, charges_per_second

    flask = {"kind": "Flask", "chargesUsed": 10, "duration": 4, "lifeTotal": 800}
    charm = {"kind": "Charm", "chargesUsed": 20, "duration": 4}
    adds = Charges(add_kills=0.04, flask_gain_inc=50.0)
    assert charges_per_second(flask, adds, "Life") == pytest.approx(0.04 * 0.5 * models.ADD_POWER * 1.5)
    assert charges_per_second(charm, Charges(add_kills=0.04), None) == pytest.approx(0.02)
    assert charges_per_second(flask, Charges(), "Life") == 0.0
    assert "adds killed" in charge_use_rate(flask, adds, "Life", 5)[1]

    class Fake:
        class ctx:
            class request:
                boss = "The King in the Mists"

        def call(self, name, **_):
            return {}

    assert Charges.of(Fake()).add_kills == pytest.approx(bosses.kills_per_second("The King in the Mists")[0])
    assert bosses.kills_per_second("The King in the Mists")[0] > 0


def test_the_builds_own_damage_over_time_counts_in_recovery_and_the_life_flask():
    """MECHC9: PoB's TotalBuildDegen (Heartbound Loop's damage on Minion Death through its degen line) is incoming beside
    the boss's hits in boss_recovery, and Life lost in the Life flask's full-pool cap."""
    from builder.search.flasks import Charges, full_pool_cap
    from builder.search.objective import boss_recovery

    base = {"enemySkillTime": 1.0, "PhysicalTakenHit": 100 * 24 / 7, "_boss": "Arbiter of Ash", "LifeRegenRecovery": 50}
    plain, hurt = boss_recovery(base), boss_recovery({**base, "TotalBuildDegen": 100})
    assert hurt["incoming"] == pytest.approx(plain["incoming"] + 100) and hurt["share"] < plain["share"]
    assert hurt["own_degen"] == 100
    life = {"kind": "Flask", "chargesUsed": 10, "duration": 4, "lifeTotal": 800}  # 200 Life/s
    hit = Charges(flask=5.0, taken_hit=100.0, boss_hits=1.0, life_regen=50.0)
    assert full_pool_cap(life, hit, "Life")[0] == pytest.approx(0.25)
    capped, how = full_pool_cap(life, replace(hit, life_degen=100.0), "Life")
    assert capped == pytest.approx(0.75) and "own damage over time" in how


def test_jiquanis_thesis_first_half_gets_the_whole_line():
    """MECHC9, A12-2: a socketed Jiquani's Thesis reaches PoB as two half-lines; the model hands PoB the whole line (its
    own flag); Waveshaper's Mana Regeneration half and a build without the line get nothing."""
    halves = ["Increases and Reductions to Movement Speed also", " apply to Energy Shield Recharge Rate"]
    mods, notes = models.jiquani_model(halves)
    assert [m["line"] for m in mods] == [models.JIQUANI_LINE] and notes
    assert models.jiquani_model(["Increases and Reductions to Mana Regeneration Rate also"]) == ([], [])
    assert models.jiquani_model(["30% increased Movement Speed"]) == ([], [])


def test_every_boss_preset_has_a_labelled_hit_interval_slower_than_pobs_placeholder():
    """MECHD3 (AUDIT18 A18-2): bosses.HIT_EVERY covers every preset, reads the chosen boss from stats["_boss"], and
    every table estimate is slower than PoB's 0.7 s placeholder; the basis carries LOW and names the boss."""
    from builder.search import bosses
    assert set(bosses.HIT_EVERY) == set(bosses.PRESETS)
    assert all(0.7 < s < 5 for s in bosses.HIT_EVERY.values())
    every, basis = bosses.hit_interval()
    assert every == bosses.HIT_EVERY[bosses.DEFAULT] and "LOW" in basis and bosses.DEFAULT in basis
    assert bosses.hit_interval({"_boss": "The Bodach"})[0] == 1.27


def test_every_boss_preset_has_a_moving_ceiling_and_the_king_s_dashes_share_one_timer():
    """MECHD3 (RESEARCH22 #122, AUDIT18 A18-3): an upper bound per preset for the optional "boss moving" row; the
    King's four dashes on one 6 s timer, first form only (0.43 x 1/6 x 0.5 s)."""
    from builder.search import bosses
    assert set(bosses.MOVING_CEILING) == set(bosses.PRESETS)
    assert all(0 <= s < 1 for s in bosses.MOVING_CEILING.values())
    assert bosses.moving_ceiling({"_boss": "The King in the Mists"})[0] == pytest.approx(0.43 / 6 * 0.5, abs=0.001)
    assert "upper bound" in bosses.moving_ceiling()[1]


def test_two_part_time_flasks_share_the_using_flask_flag():
    """MECHC10: lines on PoB's UsingFlask / UsingCharm (any one active slot sets them) count at the share some slot is
    up, not whole, when two or more slots are part-time (weigh_uptimes switches one off at a time)."""
    from builder.search import flasks
    assert flasks.shared_flag_groups({"Flask 1": 0, "Charm 2": 0}) == {}
    assert flasks.shared_flag_groups({"Flask 1": 0, "Flask 2": 0, "Charm 1": 0, "Charm 3": 0}) == {
        "UsingFlask": ["Flask 1", "Flask 2"], "UsingCharm": ["Charm 1", "Charm 3"]}
    # Each flask alone adds nothing of its own; together they hold a +25% damage line (r = 0.8 with both off)
    factor, note = flasks.shared_flag_factor([0.5, 0.5], [1.0, 1.0], 0.8)
    # true: flag up 75%: 0.75 + 0.25 x 0.8 = 0.95; the product said 1.0
    assert factor == pytest.approx(0.95) and "75%" in note and "100%" in note
    # no shared line (the all-off case is the product of the singles): no change
    assert flasks.shared_flag_factor([0.3, 0.6], [0.9, 0.7], 0.63)[0] == pytest.approx(1.0)
    # exact against the four cases for two slots with their own lines and a shared one
    ua, ub, ra, rb, r0 = 0.4, 0.7, 0.9, 0.95, 0.7
    exact = ua * ub + ua * (1 - ub) * rb + (1 - ua) * ub * ra + (1 - ua) * (1 - ub) * r0
    product = (ua + (1 - ua) * ra) * (ub + (1 - ub) * rb)
    assert product * flasks.shared_flag_factor([ua, ub], [ra, rb], r0)[0] == pytest.approx(exact)


def test_unbound_uptime_from_the_builds_ailments(monkeypatch):
    """MECHC10: Unbound Fury 1 per Ignite / Shock / Chill, 6 per Freeze / Electrocute (KeywordPopups UnboundFury);
    100 to use; the cooldown ticks while Unbound (MECHC31, R26-75; counted from the buff's end as the second figure)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10: 0.5's buff; 1.0.0 line 807 in tests/test_r10_mechbc1.py)
    from builder.search import conditions

    stats = {"Speed": 4.0, "HitChance": 100.0, "ShockChancePerHit": 50.0, "ChillChanceOnHit": 0.0}
    up, how, alt = models.unbound_uptime(stats, 9.9, False)
    # 2 Fury/s: 50 s to fill; cycle 9.9 + 50
    assert up == pytest.approx(9.9 / 59.9) and alt == pytest.approx(9.9 / 59.9) and "50.0 s" in how
    fast = {**stats, "ShockChancePerHit": 100.0, "ChillChanceOnHit": 100.0, "Speed": 10.0,
            "ChillHitDamage": 1000.0, "ChillCritDamage": 1500.0, "EnemyAilmentThreshold": 1000.0}  # a 100% Chill
    up, _, alt = models.unbound_uptime(fast, 9.9, False)  # 20 Fury/s: 5 s, under the cooldown
    assert up == pytest.approx(9.9 / 14.9) and alt == pytest.approx(9.9 / 21.9)
    # AUDIT25 A25-3 (MECHC11): a Chill under the game's 30% floor earns no Fury (PoB Chills from 1%)
    weak = {**fast, "ChillHitDamage": 200.0, "ChillCritDamage": 300.0}  # 20% / 30%: crits only, at 25% crit chance
    up, how, _ = models.unbound_uptime({**weak, "CritChance": 25.0}, 9.9, False)  # 10 + 2.5 Fury/s: 8 s
    assert up == pytest.approx(9.9 / (9.9 + 100 / 12.5)) and "30% Chill floor" in how
    assert models.unbound_uptime({**weak, "CritChance": 0.0}, 9.9, False)[0] == pytest.approx(9.9 / 19.9)  # Shock only
    # with the box on, the 40% more Elemental Damage comes out of the magnitude: 1000 -> 714, still over 30%
    on = models.unbound_uptime({**fast, "ShockChancePerHit": 180.0, "ChillChanceOnHit": 100.0}, 9.9, True)
    assert on[0] == pytest.approx(9.9 / 14.9)
    # taken with the box on: the 80% more chance comes back out
    assert models.unbound_uptime({**stats, "ShockChancePerHit": 90.0}, 9.9, True)[0] == pytest.approx(up_ := 9.9 / 59.9)
    assert models.unbound_uptime({"Speed": 4.0, "HitChance": 100.0}, 9.9, False)[0] == 0
    assert conditions._unbound(["Some other line"], stats) == (0.0, "")
    box = conditions._unbound(["Grants Skill: Unbound Avatar"], {**fast, "_unbound": (9.9, False)})
    assert box[0] is True and box[2] == pytest.approx(9.9 / 14.9) and box[4][0] == pytest.approx(9.9 / 21.9)
    assert [m["when"] for m in models.unbound_model(["Grants Skill: Unbound Avatar"])[0]] == [[{"pob": "Unbound"}]] * 4


def test_a_one_totem_support_holds_pobs_ailment_stacks_to_one_totem():
    """AUDIT24 A24-3 (MECHB11): PoB multiplies a totem skill's ailment stacks by its Totem Limit (CalcOffence 5264); a
    one-totem support's skill gets ActiveTotemLimit BASE (1 - limit), tagged so the bridge's next read leaves it out."""
    from builder.search import models

    slam = models.Skill("Shockwave Slam", 1, attack=True, ailment_totems={"limit": 3},
                        support_stats={models.TOTEM_ONE_STAT: 1})
    mods, notes = models.totem_count_model([slam], slam)
    assert mods == [models.raw_mod("ActiveTotemLimit", "BASE", -2, "Shockwave Slam", tag=models.TOTEM_ONE_TAG)]
    assert mods[0]["tag"] == "OneTotem" and notes[0]["value"] == 1 and "UNVERIFIED" not in notes[0]["basis"]
    slam.support_stats = {models.TOTEM_ONE_STAT: 1, models.TOTEM_SPLINTER_STAT: 2}
    assert "splinters' own ailments" in models.totem_count_model([slam], slam)[1][0]["basis"]  # (MECHB34: their hits counted apart)
    slam.ailment_totems = {"limit": 1}
    assert models.totem_count_model([slam], slam) == ([], [])  # (already one)
    slam.ailment_totems = {"limit": 3, "override": 2}
    assert models.totem_count_model([slam], slam) == ([], [])  # (the Configuration tab's count wins in PoB)
    # Spell Totem with a one-totem support: one totem, whatever the gem level allows
    totem = models.Skill("Spell Totem", group=1)
    fireball = models.Skill("Fireball", group=1, spell=True, cast_time=0.75, support_stats={models.TOTEM_ONE_STAT: 1})
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PowerChargesMax": 3, "EnduranceChargesMax": 3}
    mods, _ = models.totem_model([totem, fireball], stats, ["Gain an Endurance Charge every second"],
                                 {"Spell Totem": 23}, fireball)
    assert mods == []


def test_minion_pact_kills_a_minion_each_use_and_holds_its_bonus_to_uses_that_find_one(monkeypatch):
    """AUDIT23 A23-2 (MECHB11), AUDIT25 A25-2 (MECHB12): Minion Pact removes 100% / 150% of YOUR maximum Life from a nearby
    minion on use; a minion its summoner brings to 0 Life is Killed (KeywordPopups Sacrifice / MinionDeath): one Killed
    per ceil(minion Life / Life removed) uses, capped by revival; none counted when no minion's Life is read. Its 30% more
    is held to the uses that find a minion."""
    from builder.search import models
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)

    zombies = models.Skill("Raise Zombie", summon={"limit": 6, "duration": 0, "persistent": True, "undead": True})
    main = models.Skill("Spark", group=1, spell=True)
    stats = {"Speed": 2.0, "Life": 2000, "_minion_lives": {"Raise Zombie": 1500}}
    assert models.minion_deaths([zombies, main], main, stats)[0] == 0.0  # (without it: nothing kills them)
    assert models.minion_pact_model([zombies, main], main, stats) == ([], [])
    main.support_stats = {models.MINION_PACT_STAT: 100, "support_minion_pact_damage_+%_final": 30}
    rate, how = models.minion_deaths([zombies, main], main, stats)  # (2,000 removed >= 1,500: one use a kill)
    assert rate == pytest.approx(_killed(6, 2)) and "Minion Pact" in how and "Without it: 0.00" in how
    mods, notes = models.minion_pact_model([zombies, main], main, stats)
    share = _killed(6, 2) / 2  # (a minion is there for this share of uses)
    # (MECHBB6: the main group's copy only, models.main_group_only)
    cut = 100 * ((1 + 0.3 * share) / 1.3 - 1)
    assert mods == [{**models.raw_mod("Damage", "MORE", cut, "Spark"), "group": 1, "value": pytest.approx(cut, rel=1e-3)}]
    assert notes[0]["confidence"].startswith("MEDIUM-LOW")
    # a sturdier minion (5,000 Life against 2,000 removed) dies every 3 uses
    sturdy = {**stats, "_minion_lives": {"Raise Zombie": 5000}}
    rate, how = models.minion_deaths([zombies, main], main, sturdy)
    assert rate == pytest.approx(_killed(6, 2 / 3)) and "every 3 uses" in how
    # no minion Life read: no Kills counted (a note, not a flat guess)
    rate, how = models.minion_deaths([zombies, main], main, {"Speed": 2.0, "Life": 2000})
    assert rate == 0.0 and "no minion's Life" in how
    # no minions at all: PoB gives no bonus either (MinionPresenceCount 0): nothing to cut; temporary minions feed it too
    assert models.minion_pact_model([main], main, stats) == ([], [])
    spirits = models.Skill("Raging Spirits", summon={"limit": 20, "duration": 8, "persistent": False})
    assert models.minion_pact_model([zombies, spirits, main], main, stats) == ([], [])


def test_the_boss_presets_killed_adds_supply_corpses():
    """AUDIT24 A24-1 (MECHB11): a preset's killed adds (AddKillsPerSecond: the King in the Mists, Atziri) are counted
    as one corpse each (LOW, UNVERIFIED whether they leave one), split between the corpse users; a lone boss: 0."""
    detonate = models.Skill("Detonate Dead", group=2, spell=True, triggered=True, corpses=True)
    volatile = models.Skill("Volatile Dead", group=3, spell=True, corpses=True)
    stats = {models.ADD_KILLS_STAT: 0.2, "_boss": "Atziri"}
    assert models.corpse_supply(set(), stats) == pytest.approx(0.2) and models.corpse_supply(set()) == 0.0
    mods, notes = models.corpse_model([detonate, volatile], [], stats)
    rates = {m["skill"]: m["value"] for m in mods if m["key"] == "triggerRate"}
    assert rates == {"Detonate Dead": pytest.approx(0.1), "Volatile Dead": pytest.approx(0.1)}
    assert "UNVERIFIED" in notes[0]["basis"] and notes[0]["confidence"].startswith("LOW")
    mods, notes = models.corpse_model([detonate], [], {})
    assert mods == models.trigger_rate("Detonate Dead", 0) and "no killable adds" in notes[0]["basis"]
    # Profanity's bonus: the main skill's share of uses that find a corpse
    spark = models.Skill("Spark", group=1, spell=True)
    share, why, _ = models.corpse_consumed_share(spark, {**stats, "Speed": 2.0}, spark)
    assert share == pytest.approx(0.1) and "UNVERIFIED" in why


def test_sacrifice_supplies_corpses_at_the_builds_own_undead_minion_deaths(monkeypatch):
    """MECHB19 (AUDIT27 A27-4): Sacrifice lets undead Reviving minions be used in place of corpses: the supply is the
    build's own undead Reviving minion deaths (models.minion_deaths: here the corpse skill's own uses, capped by
    revival), for corpse_supply's readers (MECH-C's recover-on-consume, corpse_model, Profanity). No death source, no
    undead minions or no Sacrifice: 0 (no flat rate). The main corpse skill is never rated above its own Speed."""
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    skeletons = models.Skill("Summon Skeletal Warriors", group=3,
                             summon={"limit": 6, "persistent": True, "undead": True, "reviveBase": 12, "reviveSpeed": 0.6})
    sacrifice = models.Skill("Sacrifice", group=4)
    detonate = models.Skill("Detonate Dead", group=1, spell=True, corpses=True)
    stats = {"Speed": 1.0}
    skills = [skeletons, sacrifice, detonate]
    deaths, _ = models.minion_deaths(skills, detonate, stats)
    rate, how = models.sacrifice_corpses(skills, detonate, stats)
    revive = 7.5 / 0.6  # (MECHB33: the game constant, RESEARCH26 R26-12; the skill's own 12 s in the note)
    assert rate == pytest.approx(deaths) and deaths == pytest.approx(_killed(6, 1.0, revive))
    assert "MEDIUM-HIGH" in how and "Without Sacrifice: 0" in how
    # MECHB33 (RESEARCH26 R26-68): Sacrifice uses a LIVING minion, so Minion Pact's deaths leave no corpse: with Pact on
    # the corpse skill the deaths rise, the corpses are only the corpse skill's own uses' share of them
    pact = replace(detonate, support_stats={models.MINION_PACT_STAT: 100})
    with_pact = [skeletons, sacrifice, pact]
    all_deaths, _ = models.minion_deaths(with_pact, pact, {**stats, "Life": 1000, "_minion_lives": {"Summon Skeletal Warriors": 500}})
    corpses, why = models.sacrifice_corpses(with_pact, pact, {**stats, "Life": 1000, "_minion_lives": {"Summon Skeletal Warriors": 500}})
    assert 0 < corpses < all_deaths and "leave no corpse" in why
    full = {**stats, models.SACRIFICE_CORPSES_STAT: (rate, how)}
    assert models.corpse_supply({"Sacrifice"}, full) == pytest.approx(rate)
    assert models.corpse_supply(set(), full) == 0.0  # (Sacrifice not in the build: its key isn't read)
    mods, notes = models.corpse_model(skills, [], full, detonate)
    rates = {m["skill"]: m["value"] for m in mods if m["key"] == "triggerRate"}
    assert rates == {"Detonate Dead": pytest.approx(rate, abs=1e-3)} and "Sacrifice" in notes[0]["basis"]
    assert notes[0]["confidence"].startswith("LOW")
    # (MECHB33: half the Reviving minions undead: only the 6 undead ones are used, capped by their own revival)
    hounds = models.Skill("Summon Infernal Hound", group=5, summon={"limit": 6, "persistent": True})
    both = skills + [hounds]
    t = models.revive_seconds([skeletons, hounds])[0]
    assert models.sacrifice_corpses(both, detonate, stats)[0] == pytest.approx(min(
        models.minion_deaths(both, detonate, stats)[0], _killed(6, 1.0, t)))
    # (nothing kills them: the main skill doesn't use corpses; no undead minions; no Sacrifice)
    spark = models.Skill("Spark", group=1, spell=True)
    assert models.sacrifice_corpses([skeletons, sacrifice, spark], spark, stats)[0] == 0.0
    assert models.sacrifice_corpses([hounds, sacrifice, detonate], detonate, stats)[0] == 0.0
    assert models.sacrifice_corpses([skeletons, detonate], detonate, stats) == (0.0, "no Sacrifice in the build")
    # (a supply above the main skill's own Speed is held to it: the adds' 3 corpses/s against 1 use/s)
    mods, _ = models.corpse_model([detonate], [], {**stats, models.ADD_KILLS_STAT: 3.0}, detonate)
    assert {m["skill"]: m["value"] for m in mods if m["key"] == "triggerRate"} == {"Detonate Dead": 1.0}

def test_defences_read_the_faster_boss_cadence_and_only_when_hit_benefits_the_slower():
    """MECHD4 (AUDIT25 A25-7, the manager 12 Nov 16:50): PoB's enemySpeed (every defence / recovery reading) is the faster
    of PoB's 0.7 s and HITS_EVERY (combo parts counted as hits, an upper bound); benefit_skill_time rescales the scored
    enemySkillTime to HIT_EVERY (one hit per use, the fewest) for "when hit" benefit counts, never faster."""
    from builder.search import bosses

    for name in bosses.PRESETS:
        assert bosses.HITS_EVERY[name] <= bosses.HIT_EVERY[name]
        assert bosses.config_vars(name)["enemySpeed"] == round(min(0.7, bosses.HITS_EVERY[name]) * 1000) <= 700
    assert bosses.config_vars("The Bodach")["enemySpeed"] == 600
    # the Arbiter, Slowed so PoB reads 0.9 s: benefits read 0.9 x 1.78 / 0.7 (MECHD5: its melee strikes counted)
    ash = {"_boss": "Arbiter of Ash"}
    assert bosses.benefit_skill_time({**ash, "enemySkillTime": 0.9}) == pytest.approx(0.9 * 1.78 / 0.7)
    assert bosses.benefit_skill_time({"enemySkillTime": 0.6, "_boss": "The Bodach"}) == pytest.approx(0.6 * 1.27 / 0.6)
    assert bosses.benefit_skill_time(ash) == pytest.approx(1.78)
    # the worst case (the default since MECHD5): defences at 0.51 s, benefits at the slowest per-use rate, 2.10 s
    assert bosses.benefit_skill_time({}) == pytest.approx(2.10)


def test_melee_uses_count_their_animation_strikes_in_both_cadence_bounds():
    """MECHD5: a melee use counts its animation's strikes (the .ao Melee section's damage patterns) in both bounds, so
    the bosses with multi-strike melee read faster than one hit per use: the Arbiter of Ash 2.25 -> 1.78 s (benefits),
    1.10 -> 1.00 s (the upper bound); the Red Queen's upper bound 0.55 -> 0.51 s reaches PoB's enemySpeed (defences
    harder); spell-only bosses (Xesht, Zarokh, the Raven, the Bodach, Kulemak) and the King don't move."""
    from builder.search import bosses

    assert bosses.HIT_EVERY["Arbiter of Ash"] == 1.78 and bosses.HITS_EVERY["Arbiter of Ash"] == 1.00
    assert bosses.HIT_EVERY["Olroth, Origin of the Fall"] == 1.43 and bosses.HITS_EVERY["Olroth, Origin of the Fall"] == 0.94
    assert bosses.HIT_EVERY["Atziri, the Fell Serpent"] == bosses.HITS_EVERY["Atziri, the Fell Serpent"] == 1.13
    assert bosses.config_vars("Atziri, the Red Queen")["enemySpeed"] == 510
    assert bosses.config_vars("Arbiter of Ash")["enemySpeed"] == 700  # PoB's 0.7 s is still the faster
    for name, (lo, hi) in {"Xesht, We That Are One": (1.25, 0.91), "The Bodach": (1.27, 0.60),
                           "The King in the Mists": (1.53, 1.43), "Vessel of Kulemak": (1.12, 0.91)}.items():
        assert (bosses.HIT_EVERY[name], bosses.HITS_EVERY[name]) == (lo, hi)


def test_the_default_boss_is_an_invented_worst_case_pinnacle(monkeypatch):
    """MECHD5 (the user's decision, 12 Nov 2026): the default boss takes, per stat, the value worst for the player among
    the 12 real presets, within reason (no immunities; the Arbiter of Ash's Life), each value's source named."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MODEL25: the 0.5 red flash, no evade; the 1.0 one is evadable: tests/test_model25_red_flash_10.py)
    from builder.search import boss_hits, bosses

    w = bosses.PRESETS[bosses.DEFAULT]
    real = [bosses.PRESETS[n] for n in bosses.REAL]
    assert (w.fire, w.cold, w.lightning, w.chaos) == (45, 45, 45, 25)  # (Chaos 25: the user's choice)
    assert bosses.config_vars()["enemyChaosResist"] == 25 and "the user's choice" in w.note
    assert (w.fire, w.cold, w.lightning) == (max(b.fire for b in real), max(b.cold for b in real),
                                             max(b.lightning for b in real))
    assert w.poise == max(b.poise for b in real) == 2275 and w.heavy_stun_s == 4.0
    assert w.es_from_life == 33 and bosses.cull_threshold(w.name) == min(bosses.cull_threshold(n) for n in bosses.REAL)
    assert w.immune == frozenset() and w.kills == () and bosses.kills_per_second(w.name)[0] == 0
    assert w.category is None and w.life == bosses.PRESETS["Arbiter of Ash"].life
    assert bosses.HITS_EVERY[w.name] == min(bosses.HITS_EVERY[n] for n in bosses.REAL) == 0.51
    assert bosses.HIT_EVERY[w.name] == max(bosses.HIT_EVERY[n] for n in bosses.REAL)
    # hits: each type at the biggest any real preset deals; PoB gets them through config_vars
    sizes = bosses.worst_hit_sizes()
    for t in boss_hits.TYPES:
        assert sizes[t] == max(boss_hits.hit_sizes(n)[t] for n in bosses.REAL) > 0
    cv = bosses.config_vars()  # (MECHC31: PoB gets the highest AVERAGE hit of any real preset per type)
    for t in boss_hits.TYPES:
        assert cv[f"enemy{t}Damage"] == round(max(boss_hits.mean_hits(n)[t] for n in bosses.REAL)) <= round(sizes[t])
    assert sum(bosses.worst_type_shares().values()) == pytest.approx(1.0)
    # the unavoidable shares boss_hits reads: the highest of each (Xesht 4 / 11, Kulemak 2 / 9)
    assert boss_hits.shares({}) == pytest.approx((4 / 11, 2 / 9))
    # a named boss's own hits now reach PoB (the bridge gave every boss the Arbiter's before)
    assert bosses.config_vars("Vessel of Kulemak")["enemyLightningDamage"] == boss_hits.config_vars("Vessel of Kulemak")[
        "enemyLightningDamage"] > 0
    assert "Bodach" in w.note and "Kulemak" in w.note and "worst case" in bosses.note()["basis"]


def test_culling_takes_5_percent_of_the_boss_s_life_not_of_its_energy_shield():
    """MECHD4 (A22-5): PoB's CullMultiplier treats the whole pool as Life; Energy Shield (f% of base Life converted, x5
    rarity against Life's x29) isn't Culled, so the threshold PoB is given is 5% x Life / (Life + ES)."""
    from builder.search import bosses

    assert bosses.cull_threshold("Arbiter of Ash") == 5.0  # (no ES)
    atziri = bosses.cull_threshold("Atziri, the Red Queen")  # 33%: ES = 5 x 0.33 / (29 x 0.67) of Life
    assert atziri == pytest.approx(5 * 29 * 0.67 / (29 * 0.67 + 5 * 0.33), rel=1e-3)
    assert all(0 < bosses.cull_threshold(n) <= 5 for n in bosses.PRESETS)
    assert "Culling Strike takes 4.6086% of the pool" in bosses.note("Atziri, the Red Queen")["basis"]


def test_the_boss_ignites_you_for_a_share_of_the_fight():
    """MECHD4 (MECH53's note): the boss's landed Fire hits x the Flammability chance (boss_hits.ignite_chance) x
    (1 - avoidance), 4 s each, as a Poisson stream; 0 for a boss with no Fire hits or full avoidance; a slower cadence
    gives the smaller uptime."""
    from builder.search import bosses

    s = {"enemySkillTime": 0.7, "Life": 5000, "AilmentThreshold": 2500, "FireTakenHit": 3000, "_boss": "Arbiter of Ash"}
    share, how = bosses.self_ignite_uptime(s)  # (read at benefit_skill_time: 1.78 s for the Arbiter)
    assert 0 < share < 1 and "Ignited" in how and "0.56 landed hits/s" in how
    assert bosses.self_ignite_uptime({**s, "enemySkillTime": 0.35})[0] > share
    assert bosses.self_ignite_uptime({**s, "IgniteAvoidChance": 100})[0] == 0
    assert bosses.self_ignite_uptime({**s, "_boss": "Zarokh, the Temporal"})[0] == 0



def test_doom_blast_fires_once_each_time_its_curse_expires(monkeypatch):
    """MECHB12: Impending Doom triggers Doom Blast "when Curses from Supported Skills expire"; PoB scored it at its own
    cast speed whenever its group was in Full DPS. A curse cast by hand expires once a cast; one with infinite Duration
    never; a triggered one can't be supported (0)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10: 0.5's Doom Blast per expiry; 1.0.0 line 1273)
    despair = Skill("Despair", group=4, spell=True, cast_time=0.7)
    blast = Skill(models.DOOM_BLAST, group=4, spell=True, triggered=True, cast_time=1.0)
    by_hand = models.CurseUse("Despair", 1.0, "cast by hand every 7.4 s", True)
    mods, notes, groups = models.doom_blast_model([despair, blast], [by_hand])
    rate = next(m for m in mods if m["key"] == "triggerRate")
    assert rate["skill"] == models.DOOM_BLAST and rate["value"] == pytest.approx(1 / models.CURSE_DURATION, abs=1e-3)
    assert groups == {4} and notes[0]["confidence"] == "MEDIUM"
    forever = models.CurseUse("Despair", 1.0, "cast by hand once: 'Curses you inflict have infinite Duration'")
    mods, notes, groups = models.doom_blast_model([despair, blast], [forever])
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == 0 and groups == set()
    meta = models.CurseUse("Despair", 0.5, "triggered by Cast on Crit 0.1 times/s")
    mods, notes, groups = models.doom_blast_model([despair, blast], [meta])
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == 0 and "excludes Triggered" in notes[0]["basis"]
    assert models.doom_blast_model([despair], [by_hand]) == ([], [], set())


def test_hayoxis_fulmination_erupts_once_per_cursed_ground_area_that_persists_seven_seconds():
    """MECHB29 (GEM7, MECHB28's findings): Annihilation triggers when a Cursed Ground area has persisted 7 s; with 2
    areas a curse cast every 3.5 s (the play) erupts 2 per 7 s, 6 hits each; its extra casts over one a duration cost the
    main skill their cast time; an area shorter than 7 s (it lasts the curse's duration: the manager's ruling) never
    erupts."""
    despair = Skill("Despair", group=4, spell=True, cast_time=0.5, cooldown=2.0)
    blast = Skill(models.ANNIHILATION, group=4, spell=True, triggered=True)
    main = Skill("Spark", group=1, spell=True)
    by_hand = models.CurseUse("Despair", 1.0, "cast by hand every 8 s", True, 8.0)
    mods, notes, groups = models.annihilation_model([despair, blast, main], [by_hand], main)
    rate = next(m for m in mods if m.get("key") == "triggerRate")
    assert rate["skill"] == models.ANNIHILATION and rate["value"] == pytest.approx(2 / 7 * 6, abs=1e-3)
    assert groups == {4} and notes[0]["value"] == pytest.approx(2 / 7, abs=1e-3) and notes[0]["confidence"] == "MEDIUM"
    assert "0.125" in notes[0]["play"] and "0.286" in notes[0]["play"]  # (without / with the play)
    # the extra casts: 0.5 s x (2/7 - 1/8) of Spark's time, on top of curse_model's 0.5 / 8
    speed = next(m for m in mods if m.get("line") == "1% more Attack and Cast Speed")
    first, lost = 0.5 / 8, 0.5 * (2 / 7 - 1 / 8)
    assert speed["skill"] == "Spark" and speed["scale"] == pytest.approx(-100 * lost / (1 - first), abs=1e-3)
    assert (1 - first) * (1 + speed["scale"] / 100) == pytest.approx(1 - 0.5 * 2 / 7, abs=1e-5)
    # a slower cooldown sets the pace: one eruption a cast
    slow = replace(despair, cooldown=2.0, cooldown_recovery=0.4)  # (5 s)
    assert models.annihilation_model([slow, blast, main], [by_hand], main)[1][0]["value"] == pytest.approx(0.2)
    # a curse under 7 s (MECHB34, the manager's ruling 15 Nov 22:15 on R26-62): an area lasts the curse's duration, so
    # none erupts: 0 is the headline (MEDIUM, sourced), the "until replaced" reading a row in the note and the play
    # guide; no extra casts are charged to the main skill
    short = models.CurseUse("Despair", 1.0, "cast by hand every 6 s", True, 6.0)
    mods, notes, groups = models.annihilation_model([despair, blast, main], [short], main)
    assert next(m for m in mods if m.get("key") == "triggerRate")["value"] == 0
    assert not any(m.get("line") == "1% more Attack and Cast Speed" for m in mods)
    assert groups == set() and notes[0]["value"] == 0 and notes[0]["confidence"] == "MEDIUM"
    assert "none erupts (0)" in notes[0]["basis"] and "'until replaced' row" in notes[0]["basis"]
    assert "0.286" in notes[0]["basis"] and "Without it: 0" in notes[0]["play"] and "0.286/s" in notes[0]["play"]
    aura = models.CurseUse("Despair", 1.0, "an Aura (Blasphemy) on enemies nearby: inside it")
    mods, notes, groups = models.annihilation_model([despair, blast, main], [aura], main)
    assert groups == set() and "left as PoB has it" in notes[0]["basis"]
    assert models.annihilation_model([despair, main], [by_hand], main) == ([], [], set())


def test_a_curses_own_duration_sets_its_uptime_recast_time_and_doom_blasts(monkeypatch):
    """AUDIT25 A25-41 (MECHB12): a curse lasts PoB's duration with the build's Curse Duration modifiers (bridge
    activeSkills curseDuration, the stats' _curse_durations), not the level-20 base 7.4 s: a triggered curse's uptime, a
    hand-cast curse's recast cost and Doom Blast's expiries all read it; with none read, the base stays."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10: 0.5's Doom Blast per expiry; 1.0.0 line 1273)
    gems = {"Despair": {"skillTypes": ["Spell", "AppliesCurse"]}, "Cast on Critical": {"skillTypes": ["Meta"]}}
    meta = [{"enabled": True, "gems": [{"name": "Cast on Critical", "support": False}, {"name": "Despair", "support": False}]}]
    longer = {"_curse_durations": {"Despair": 11.1}}
    (use,) = models.curse_uses(meta, gems, longer, 8.0, [], {"Despair": 0.05})
    assert use.share == pytest.approx(0.05 * 11.1) and use.duration == 11.1 and "PoB's" in use.how
    hand = [{"enabled": True, "gems": [{"name": "Despair", "support": False}]}]
    (use,) = models.curse_uses(hand, gems, longer, 8.0)
    assert use.by_hand and use.duration == 11.1
    despair = Skill("Despair", group=4, spell=True, cast_time=0.7)
    main = Skill("Spark", group=1, spell=True)
    mods, notes = models.curse_model([use], [despair, main], main)
    speed = next(m for m in mods if "Attack and Cast Speed" in str(m))
    assert "every 11.1 s" in notes[0]["basis"] and speed is not None
    blast = Skill(models.DOOM_BLAST, group=4, spell=True, triggered=True, cast_time=1.0)
    mods, _, _ = models.doom_blast_model([despair, blast], [use])
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(1 / 11.1, abs=1e-3)
    (base,) = models.curse_uses(hand, gems, {}, 8.0)
    assert base.duration == models.CURSE_DURATION and "level-20 base" in base.how
    # MECHB34 (R26-78 (b)): a zone curse recast at a chosen press rate overwrites areas past the Limit: one Doom Blast a
    # cast, at most one per 0.15 s; with no choice, the per-duration rate and the overwrite play in the note
    zoned = replace(use, zone="Doedre's Undoing")
    mods, notes, _ = models.doom_blast_model([despair, blast], [zoned], {"Despair": 0.5})
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(0.5)
    assert "R26-78" in notes[0]["basis"] and "the rate the search chose" in notes[0]["basis"]
    mods, notes, _ = models.doom_blast_model([despair, blast], [zoned], {"Despair": 10.0})
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(1 / 0.15, abs=1e-3)
    mods, notes, _ = models.doom_blast_model([despair, blast], [zoned])
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(1 / 11.1, abs=1e-3)
    assert "not counted" in notes[0]["basis"] and "overwrite areas" in notes[0]["basis"]
    # MECHB36: Spell Cascade (1 a side) lays 3 areas a cast, each removing an older one: 3 Doom Blasts a cast
    cascaded = Skill("Despair", group=4, spell=True, cast_time=0.7, support_stats={models.CASCADES_PER_SIDE: 1})
    mods, notes, _ = models.doom_blast_model([cascaded, blast], [zoned], {"Despair": 0.5})
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(1.5)
    assert "Spell Cascade lays 3 areas" in notes[0]["basis"]
    mods, notes, _ = models.doom_blast_model([cascaded, blast], [zoned], {"Despair": 3.0})
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(1 / 0.15, abs=1e-3)


def test_a_curse_hexblast_detonates_is_recast_once_a_cycle_not_once_a_duration():
    """MECHB31 (MECHB30's turn-4 finding, beside GEM10's hexblast_model): with Hexblast the main skill, a hand-cast curse
    is detonated once half has run out and recast, so its cast is charged once per cast + 1.5 s delay + half its
    duration (GEM10's cycle), not once per duration; the main skill's own explosions keep the curse (share 1); a build
    whose main skill isn't Hexblast, an infinite curse, or a curse put back by an Aura is as before."""
    gems = {"Despair": {"skillTypes": ["Spell", "AppliesCurse"]}, "Hexblast": {"skillTypes": ["Spell"]},
            "Blasphemy": {"skillTypes": ["Aura"]}}
    durations = {"_curse_durations": {"Despair": 8.0}}
    hexblast = {"enabled": True, "main": True, "gems": [{"name": "Hexblast", "support": False}]}
    curse = {"enabled": True, "gems": [{"name": "Despair", "support": False}]}
    (use,) = models.curse_uses([hexblast, curse], gems, durations, 8.0)
    assert use.hexblast and use.by_hand and use.share == 1.0 and use.duration == 8.0
    despair = Skill("Despair", group=2, spell=True, cast_time=0.5)
    main = Skill("Hexblast", group=1, spell=True)
    assert models.hexblast_cycle(use, 0.5) == pytest.approx(0.5 + 1.5 + 4.0)
    mods, notes = models.curse_model([use], [despair, main], main)
    speed = {m["line"]: m["scale"] for m in mods}["1% more Attack and Cast Speed"]
    assert speed == pytest.approx(-100 * 0.5 / 6.0, rel=1e-3)  # once a 6 s cycle (once per 8 s before)
    assert "1% more Effect of your Curses" not in {m["line"] for m in mods}  # its explosions land while it's on
    assert "every 6 s" in notes[0]["basis"] and "uncursed 33%" in notes[0]["basis"]
    # not the main skill: as before, once per duration
    (plain,) = models.curse_uses([{**hexblast, "main": False}, curse], gems, durations, 8.0)
    assert not plain.hexblast and models.hexblast_cycle(plain, 0.5) == 0.0
    mods, _ = models.curse_model([plain], [despair, main], main)
    assert {m["line"]: m["scale"] for m in mods}["1% more Attack and Cast Speed"] == pytest.approx(-100 * 0.5 / 8.0)
    # an infinite curse is never detonated (0.2.0); an Aura's curse isn't cast
    (once,) = models.curse_uses([hexblast, curse], gems, durations, 8.0, ["Curses you inflict have infinite Duration"])
    assert not once.hexblast and not once.by_hand
    aura = {"enabled": True, "gems": [{"name": "Despair", "support": False}, {"name": "Blasphemy", "support": True}]}
    (put_back,) = models.curse_uses([hexblast, aura], gems, {"PresenceRadius": 40}, 2.0)
    assert not put_back.hexblast and not put_back.by_hand


def test_triggered_a_skill_recently_lines_count_at_the_share_the_builds_triggers_give():
    """MECHB31 (PATCH_CHECK MB-2): PoB's "Triggered a Skill Recently" box is never set (0 before); Dynamism's 40% and
    Evocational Practitioner's 25% count at the share with a trigger in the past 4 s, each skill's triggers evenly spaced
    (RAMP1, A45-32: 1 - prod(1 - min(1, 4 x rate)); was 1 - e^(-4 s x the build's trigger rate)), as unconditional lines."""
    texts = ["40% increased Damage if you've Triggered a Skill Recently",
             "25% increased Critical Hit Chance if you've Triggered a Skill Recently", "10% increased Damage"]
    mods, notes = models.triggered_recently_model(texts, {"Ice Nova": 0.2, "Doom Blast": 0.05})
    share = 1 - (1 - 0.2 * 4) * (1 - 0.05 * 4)  # (RAMP1: Ice Nova's and Doom Blast's triggers each evenly spaced)
    by_line = {m["line"]: m["scale"] for m in mods}
    assert by_line["1% increased Damage"] == pytest.approx(40 * share, rel=1e-3)
    assert by_line["1% increased Critical Hit Chance"] == pytest.approx(25 * share, rel=1e-3)
    assert notes[0]["value"] == pytest.approx(share, abs=1e-3) and "Ice Nova 0.20/s" in notes[0]["basis"]
    mods, notes = models.triggered_recently_model(texts, {})
    assert mods == [] and notes[0]["value"] == 0  # nothing triggered: 0, said
    assert models.triggered_recently_model(["10% increased Damage"], {"Ice Nova": 1.0}) == ([], [])


def test_escalating_mayhem_counts_the_hazards_the_build_sets_off_in_four_seconds():
    """MECHB31 (PATCH_CHECK MB-10): PoB's hazard count box is never set (0 before). At least one hazard a use of a hazard
    main skill (x its rearm chance) plus triggered hazard skills' rates, 10% each up to 50%."""
    texts = ["10% increased Damage for each Hazard triggered Recently, up to 50%"]
    spear = Skill("Spearfield", group=1, attack=True)
    mods, notes = models.escalating_mayhem_model(texts, {"Speed": 0.5, "HazardRearmChance": 20}, spear, {})
    assert mods == [models.line("1% increased Damage", 24.0)] and notes[0]["value"] == pytest.approx(2.4)
    mods, _ = models.escalating_mayhem_model(texts, {"Speed": 2.0}, spear, {"Caltrops": 1.0})
    assert mods[0]["scale"] == pytest.approx(50.0)  # capped
    mods, notes = models.escalating_mayhem_model(texts, {"Speed": 2.0}, Skill("Spark", group=1, spell=True), {"Caltrops": 0.25})
    assert mods[0]["scale"] == pytest.approx(10.0) and "Caltrops" in notes[0]["basis"]
    mods, notes = models.escalating_mayhem_model(texts, {"Speed": 2.0}, Skill("Spark", group=1, spell=True), {})
    assert mods == [] and notes[0]["value"] == 0
    assert models.escalating_mayhem_model(["10% increased Damage"], {}, spear, {}) == ([], [])


def test_faerie_fire_stacks_come_from_swarms_the_builds_hits_on_an_ailmented_boss_summon():
    """MECHB31 (PATCH_CHECK MB-11): PoB's Faerie Fire count box is never set (0 before). Swarms at 10% of hits on a boss
    with an Elemental Ailment, 10 s each (at most 8), 1 attack/s (+1% per 5 Dexterity); stacks 8 s each, at most 10."""
    mods, notes = models.faerie_fire_model(1.0, 0.5, 0.0, "Ignited 50%")
    # 0.05 swarms/s, 0.5 alive, 0.5 hits/s, 4 stacks: 8%
    assert mods == [models.line("Gain 1% of Damage as Extra Damage of a random Element", 8.0)]
    assert notes[0]["value"] == pytest.approx(4.0)
    mods, notes = models.faerie_fire_model(10.0, 1.0, 100.0)
    assert mods[0]["scale"] == pytest.approx(20.0) and notes[0]["value"] == 10  # capped at 10 stacks
    assert models.faerie_fire_model(2.0, 0.0, 100.0)[0] == []  # no Elemental Ailment on the boss: no swarms


def test_briarpatch_counts_one_creation_hit_of_the_stored_damage_per_eight_seconds():
    """MECHB31 (GEM9 / MECHB30.research.md Q5): PoB scores Briarpatch 0. One patch per 8 s with a Spell of the build's
    own, its creation hit the stored 1% of 8 s of Physical Attack damage, at most the level's cap (256 at 20)."""
    dps, note = models.briarpatch_model(1000.0, 20, ["Despair"])
    assert dps == pytest.approx(10.0) and "Despair" in note["basis"]  # 1% x 1,000 x 8 = 80 a patch
    dps, _ = models.briarpatch_model(10000.0, 20, ["Despair"])
    assert dps == pytest.approx(256 / 8)  # capped at 256
    assert models.briarpatch_model(10000.0, 40, ["Despair"])[0] == pytest.approx(800 / 8)
    dps, note = models.briarpatch_model(10000.0, 20, [])
    assert dps == 0 and note["value"] == 0  # no Spell: no ground


def test_meta_energy_while_on_full_mana_counts_at_the_full_mana_share():
    """MECHB31 (CULT9: Idle Hands' Cultivated outcome): PoB doesn't parse it; 25% increased Energy at the share of the
    fight on full Mana (1 - the main skill's Mana spent / regenerated)."""
    texts = ["Meta Skills gain 25% increased Energy while on Full Mana"]
    value, notes = models.full_mana_energy(texts, {"ManaPerSecondCost": 5.0, "ManaRegenRecovery": 20.0})
    assert value == pytest.approx(18.75) and notes[0]["value"] == pytest.approx(18.75)
    assert models.full_mana_energy(texts, {"ManaPerSecondCost": 0.0, "ManaRegenRecovery": 20.0})[0] == 25.0
    assert models.full_mana_energy(texts, {"ManaPerSecondCost": 30.0, "ManaRegenRecovery": 20.0})[0] == 0.0
    assert models.full_mana_energy(["Meta Skills gain 25% increased Energy"], {}) == (0.0, [])


def test_idle_hands_and_atziris_contempt_cultivated_lines_have_a_stand_in():
    """MECHB31 (the manager 08:42, CULT9 section 2): a Cultivated outcome is offered once its unread line has an item
    stand-in (cultivated.outcome_lines); Idle Hands' line is read by models.full_mana_energy and Atziri's Contempt's Fork
    adds nothing against a lone boss (ledger/entries/models-read-mechb31.yaml)."""
    for text in ("Meta Skills gain 25% increased Energy while on Full Mana",
                 "Projectiles have 63% chance to Fork if you've dealt a Melee Hit in the past eight seconds",
                 "Projectiles have (50-75)% chance to Fork if you've dealt a Melee Hit in the past eight seconds"):
        found = translate(text)
        assert found and found[0].on_items and found[1] == [], text


def test_reloaded_recently_ammunition_chance_counts_over_the_whole_clip():
    """MECHB31 (PATCH_CHECK MB-6): PoB's "Reloaded Recently" box is never set (0 before; ticked alone, Rampart Raptor's
    100% would be an endless clip). The chance holds for the 4 s after each reload; handed to PoB as the whole-clip chance
    that fires the same bolts per reload."""
    raptor = ["Bolts fired by Crossbow Attacks have 100% chance to not expend Ammunition if you've Reloaded Recently"]
    stats = {"FiringRate": 2.0, "BoltCount": 4, "ChanceToNotConsumeAmmo": 0}
    mods, notes = models.reloaded_recently_model(raptor, stats)
    # 8 free bolts in the 4 s, then the 4-bolt clip: 12 a reload = a 2/3 chance on every bolt
    assert mods[0]["scale"] == pytest.approx(100 * (1 - 4 / 12), rel=1e-3) and notes[0]["value"] > 0
    reusable = ["Bolts fired by Crossbow Attacks have 30% chance to not expend Ammunition if you've Reloaded Recently"]
    mods, _ = models.reloaded_recently_model(reusable, {**stats, "ChanceToNotConsumeAmmo": 15})
    # 8 bolts at 45% spend 4.4 > 4: the clip runs dry inside the window, every bolt at 45%: +30
    assert mods[0]["scale"] == pytest.approx(30.0, rel=1e-3)
    mods, _ = models.reloaded_recently_model(reusable, {**stats, "BoltCount": 20})
    # 8 bolts at 30% spend 5.6, the other 14.4 at 0%: 22.4 a reload
    assert mods[0]["scale"] == pytest.approx(100 * (1 - 20 / 22.4), rel=1e-3)
    assert models.reloaded_recently_model(raptor, {"Speed": 2.0})[0] == []  # not a crossbow skill: nothing
    split = ["Bolts fired by Crossbow Attacks have 30% chance to not", "expend Ammunition if you've Reloaded Recently"]
    assert models.reloaded_recently_model(split, {**stats, "BoltCount": 20})[0] == mods  # PoB's tree splits the line
    assert models.reloaded_recently_model(["10% increased Damage"], stats) == ([], [])


def test_attack_damage_while_an_ally_is_in_your_presence_counts_with_a_persistent_minion_or_totem():
    """MECHB31 (PATCH_CHECK MB-9): PoB's ally count is never set (0 before); minions and totems are Allies."""
    texts = ["16% increased Attack Damage while you have an Ally in your Presence"]
    wolf = Skill("Summon Spectral Wolf", group=2, summon={"limit": 1, "duration": 0, "persistent": True})
    totem = Skill("Ancestral Warrior Totem", group=3, totem_limit=1)
    mods, notes = models.ally_in_presence_model(texts, [Skill("Boneshatter", group=1, attack=True), wolf])
    assert mods == [models.line("1% increased Attack Damage", 16)] and notes[0]["value"] == 1
    assert models.ally_in_presence_model(texts, [totem])[0] == [models.line("1% increased Attack Damage", 16)]
    mods, notes = models.ally_in_presence_model(texts, [Skill("Boneshatter", group=1, attack=True)])
    assert mods == [] and notes[0]["value"] == 0
    assert models.ally_in_presence_model(["10% increased Damage"], [wolf]) == ([], [])


def test_infernal_legion_ignites_the_boss_all_fight_with_a_persistent_melee_minion():
    """MECHB31 (the manager 06:59, MECH76's Ignited hook): the boss is Ignited all fight while a persistent melee minion
    the support's stat marks lives; ranged minions and unsupported skills give 0; temporary minions at their own rate."""
    legion = {models.LEGION_STAT: 10}
    brute = Skill("Skeletal Brute", group=2, support_stats=legion, summon={"limit": 2, "duration": 0, "persistent": True})
    mage = Skill("Skeletal Arsonist", group=3, support_stats=legion, summon={"limit": 2, "duration": 0, "persistent": True})
    plain = Skill("Skeletal Brute", group=2, summon={"limit": 2, "duration": 0, "persistent": True})
    share, how = models.infernal_legion_ignited([brute], None, {})
    assert share == 1.0 and "Skeletal Brute" in how
    assert models.infernal_legion_ignited([mage], None, {})[0] == 0.0
    assert models.infernal_legion_ignited([plain], None, {})[0] == 0.0
    temp = Skill("Raise Zombie", group=4, support_stats=legion, summon={"limit": 1, "duration": 8, "persistent": False})
    assert models.infernal_legion_ignited([temp], None, {}, {"Raise Zombie": 0.05})[0] == pytest.approx(0.4)
    share, how = models.infernal_legion_ignited([temp], None, {})
    assert share == 0.0 and "undercount" in how


def test_warding_rune_of_bodyguards_gives_minions_onslaught_at_the_low_ward_share():
    """MECHB31 (the manager 05:37, COV32): PoB doesn't parse "Minions have Onslaught" (0 before); Onslaught's 20% Skill
    Speed counts at the share of the fight on Low Runic Ward (assumptions.ward_shares)."""
    texts = ["Minions in your Presence have Onslaught while you are on Low Runic Ward"]
    mods, notes = models.bodyguards_model(texts, 0.25, "test")
    assert mods == [models.line("Minions have 1% increased Skill Speed", 5.0)] and notes[0]["value"] == 0.25
    assert models.bodyguards_model(texts, 1.0, "held near empty")[0][0]["scale"] == pytest.approx(20.0)
    mods, notes = models.bodyguards_model(texts, 0.0, "nothing spends it")
    assert mods == [] and notes[0]["value"] == 0  # never on Low Ward: 0, said
    assert models.bodyguards_model(["Minions have 10% increased Attack Speed"], 1.0, "") == ([], [])
    from builder.search.assumptions import ward_low_shares
    # a 1,000 Ward pool, 800 spent 0.5 times a second, 1,000 recovered: below 35% for (800 - 650) / 1,000 s per spend
    low, missing, _ = ward_low_shares({"Iron Ward": (0.5, 0.5, 800.0), "WardRecoveryPerSecond": 1000.0}, 1000.0)
    assert low == pytest.approx(0.075) and missing == pytest.approx(0.4)
    assert models.bodyguards_model(texts, low, "")[0][0]["scale"] == pytest.approx(1.5)



def test_adaptive_skin_raises_only_the_maximums_of_the_elements_the_boss_hits_with(monkeypatch):
    """COV12 (an OVERCOUNT before): Adaptive Skin's "+N% to Maximum Resistances of each Elemental Damage Type you have
    been Hit with Recently" was '+N% to all Maximum Elemental Resistances'. Now one `share:BossHits<Type>` line per
    element. AUDIT25 A25-42 / A25-48: the share of the fight hit with the type Recently (4 s) is 1 - e^(-4 s x rate);
    PoB counts the line whole only at conditions.FULL_UPTIME (99.5%: the floors count only full uptime), else 0 with
    the share kept in ledger_part_time; a boss with no per-type rate in the tables is 0, not always up."""
    import math

    from builder.search import bosses, conditions
    from builder.search.assumptions import Assumptions

    entry, lines = translate("+5% to Maximum Resistances of each Elemental Damage Type you have been Hit with Recently")
    assert entry.id == "adaptive-skin" and lines == [
        "share:BossHitsFire +5% to Maximum Fire Resistance", "share:BossHitsCold +5% to Maximum Cold Resistance",
        "share:BossHitsLightning +5% to Maximum Lightning Resistance"]

    def run(boss):
        class Request:
            pass

        class Ctx:
            all_gems = {"Spark": {"skillTypes": ["Spell", "Projectile"]}}
            request = Request()

        Ctx.request.boss = boss

        class Build:
            ctx = Ctx()

            def groups(self):
                return [{"index": 1, "gems": [{"name": "Spark"}]}]

            def main_group(self):
                return {"index": 1, "gems": [{"name": "Spark"}], "skills": [{"name": "Spark"}], "mainActiveSkill": 1}

            def call(self, name, **_):
                assert name == "sourceLines"
                return {"lines": [{"text": "+5% to Maximum Resistances of each Elemental Damage Type you have been Hit "
                                           "with Recently"}]}

        a = Assumptions.__new__(Assumptions)
        a.build = Build()
        a.ledger_shares = {}
        found = {c for c in a.ledger_conditions([{"name": "Spark", "disabled": False, "group": 1}])[0]
                 if c.startswith("BossHits")}
        return found, {c: v for c, v in a.ledger_shares.items() if c.startswith("BossHits")}, a.ledger_part_time

    # Arbiter of Ash: Fire on 17 of 20 damaging skills, one use every 1.78 s (bosses.HIT_EVERY since MECHD5 counted each
    # melee use's animation strikes; 2.25 s before): Fire about every 2.1 s, 85% up: under 99.5%
    assert bosses.HIT_EVERY["Arbiter of Ash"] == 1.78
    found, shares, part = run("Arbiter of Ash")
    assert found == set() and shares == {} and set(part) == {"BossHitsFire"}  # Cold, Lightning: it deals none
    # (MECHC50: the hits that LAND, a gain: 2/3 of the dodgeable ones dodged, red-flash avoided; a stand-in build has no
    # evade / block) below the old every-use reading
    assert part["BossHitsFire"] == pytest.approx(Assumptions.boss_hit_recently_share("Arbiter of Ash", "Fire", {})[0])
    assert part["BossHitsFire"] < 1 - math.exp(-4 / (1.78 * 20 / 17))
    # no boss in the request: the default boss, the worst-case pinnacle (MECHD5). It has no RED_FLASH row yet (MECH-C's
    # WORST hook in boss_hits, MECHC11), so its share is 0 with a "no per-type hit rate" note, not the Arbiter's
    assert run(None) == run(bosses.WORST)
    # Xesht: Fire on 2 of 11, one use every 1.25 s
    assert run("Xesht, We That Are One")[2]["BossHitsFire"] == pytest.approx(
        Assumptions.boss_hit_recently_share("Xesht, We That Are One", "Fire", {})[0])
    for boss, (_, counts) in boss_hits.HIT_TABLE.items():
        found, shares, part = run(boss)
        assert set(part) | found <= {f"BossHits{t}" for t in ("Fire", "Cold", "Lightning") if counts.get(t)}, boss
    # a boss with no per-type rate (not in HIT_EVERY / RED_FLASH): 0, not always up
    assert Assumptions.boss_hit_recently_share("The Trialmaster", "Fire")[0] == 0.0
    # at 99.5% or more (a Fire hit about every 0.75 s or faster) it counts whole in PoB
    monkeypatch.setitem(bosses.HIT_EVERY, "Arbiter of Ash", 0.05)
    if hasattr(bosses, "USE_EVERY"):
        monkeypatch.setitem(bosses.USE_EVERY, "Arbiter of Ash", 0.05)
    found, shares, part = run("Arbiter of Ash")
    assert Assumptions.boss_hit_recently_share("Arbiter of Ash", "Fire", {})[0] >= conditions.FULL_UPTIME
    assert found == {"BossHitsFire"} and shares == {"BossHitsFire": 100} and part == {}


def test_a_skill_with_nothing_setting_its_use_is_pressed_at_the_searchs_rate_or_not_at_all():
    """MECH55 (THE USER, 12 Nov: "Search picks the rate"): a pressed skill with no cooldown and no duration counts 0
    presses until the search chooses a rate (build.objective.press_choices); with one, it's pressed at that rate and
    its time comes out of the main skill's share."""
    from types import SimpleNamespace

    rows = [{"index": 1, "name": "Fireball", "speed": 2.0, "castTime": 0.5},
            {"index": 2, "name": "Flame Wall", "speed": 2.0, "castTime": 0.5}]
    uses, how, confidence = models.press_use_rate(rows[1])
    assert uses == 0.0 and confidence == "LOW" and "no source" in how
    scales, _ = models.press_model(rows, 1, {2})
    assert scales["Flame Wall"] == 0.0 and scales.get("Fireball", 1.0) == 1.0
    build = SimpleNamespace(objective=SimpleNamespace(press_choices={"Flame Wall": 0.25}))
    scales, notes = models.press_model(rows, 1, {2}, choices=models.press_choices(build))
    assert scales["Flame Wall"] == pytest.approx(0.25 / 2.0)
    assert scales["Fireball"] == pytest.approx(1 - 0.25 * 0.5)  # (each press takes its 0.5 s from the main skill)
    assert "the search chose" in notes[0]["basis"]
    assert models.press_choices(SimpleNamespace()) == {}


def test_a_side_icestorm_ends_the_main_skills_chill():
    """MECH56 (a small OVERCOUNT before): Icestorm consumes Chill as well as Freeze ("[Chill] and [Freeze] on enemies in
    front of you are [Consume|Consumed]"; its firestorm_improved_bolts_per_chill_consumed stat), so a side Icestorm cuts
    the main skill's Chilled share like any side consumer: share / (1 + share x r x (1 s + the wait to reapply it))."""
    from builder.search import conditions, models
    assert conditions.CONSUME_STATS["Chill"] == ("firestorm_improved_bolts_per_chill_consumed",)
    assert conditions.CONSUME_TEXT.search("Chill and Freeze on enemies in front of you are Consumed to fuel the Icestorm")
    stats = {"ChillChanceOnHit": 100.0, "Speed": 2.0, "HitChance": 100.0, "ChillDuration": 2.0}
    whole = conditions.chill_share(stats)
    assert whole == pytest.approx(1.0)
    cut = conditions.chill_share({**stats, "_side_consumes": {"Chill": (0.5, "Icestorm", "MEDIUM")}})
    assert cut == pytest.approx(1.0 / (1.0 + 0.5 * (models.CONSUME_IMMUNE + 1.0 / 2.0)))
    # (the main skill consuming Chill itself: the side model leaves it alone)
    assert conditions.chill_share({**stats, "_consumes": {"Chill": "x"},
                                   "_side_consumes": {"Chill": (0.5, "Icestorm", "MEDIUM")}}) == pytest.approx(whole)


def test_ward_plan_holds_ward_cost_skills_to_what_runic_ward_regeneration_pays_for():
    """MECHB13 (SEARCH7's Explosive Transmutation finding, an OVERCOUNT): every Ward-cost skill shares the build's Runic
    Ward regeneration; each is held to its planned rate x min(1, regeneration / the Ward all of them would spend)."""
    uses = [models.WardUse("Transmutation Explosion", "triggered", 2.0, 30.0),
            models.WardUse("Frostflame Nova", "main", 1.0, 60.0)]
    share, notes = models.ward_plan(uses, 60.0, 1200.0)  # (they'd spend 120 Ward/s; 60/s regenerates)
    assert share == pytest.approx(0.5)
    assert notes[0]["value"] == "x0.500" and "without this cap" in notes[0]["basis"]
    assert models.ward_plan(uses, 0.0, 0.0)[0] == 0.0  # (no Runic Ward: none of them is used)
    assert models.ward_plan(uses, 500.0, 10000.0)[0] == 1.0
    assert models.ward_plan([], 0.0, 0.0) == (1.0, [])


def test_ward_income_counts_every_runic_ward_source_not_regeneration_alone():
    """MECHB13, the user's rule (12 Nov: "regen is not the only source of recovery, not by a longshot"): Remnants of
    Kalguur from Stuns (50% a Stun, at most one per 3 s) and kills, Ward on Block at the boss's hits, % on Kill; lines no
    rate reads yet are named."""
    kalguur = {"ward_remnants_gain_per_globe": 205, "ward_remnants_chance_to_spawn_remnant_on_stun_%": 50,
               "ward_remnants_spawn_remnant_on_stun_cooldown_ms": 3000,
               "ward_remnants_chance_to_spawn_orb_on_killing_enemy_%": 25}
    texts = ["Recover 1% of maximum Runic Ward on Kill", "Recover 4% of maximum Runic Ward on reaching Maximum Rage"]
    income, parts, unread = models.ward_income(10.0, 1000.0, texts, kalguur=kalguur, stuns=1.0, kills=(0.5, 0.5),
                                               on_block=20, block=50, every=1.0)
    remnants = 1 / (3 + 1 / 0.5) + 0.25 * 0.5
    assert income == pytest.approx(10 + remnants * 205 + 20 * 0.5 + 0.01 * 1000 * 0.5)
    assert len(parts) == 4 and unread == ["Runic Ward on reaching Maximum Rage"]
    assert models.ward_income(0.0, 0.0, [])[0] == 0.0
    share, notes = models.ward_plan([models.WardUse("Skyfall", "main", 1.0, 135.0)], 13.5, 270.0, parts, unread)
    assert share == pytest.approx(0.1) and "Remnants of Kalguur" in notes[0]["basis"]
    assert "Maximum Rage" in notes[0]["basis"]


def test_ward_income_rates_charm_uses_life_flask_recovery_and_life_sacrificed_on_attack():
    """MECHB14 (the user's rule: every recovery source at the rate the build feeds it): Ward a Charm use x the charms'
    uses a second; N% of the Life flask's average recovery (in place of PoB's always-running part); half the Life
    sacrificed on Attack, held to the Life the build recovers."""
    texts = ["Recover 40 Runic Ward when a Charm is used", "20% Life Recovery from Flasks also applies to Runic Ward",
             "Sacrifice 20% of maximum Life to gain half that much Runic Ward when you Attack"]
    income, parts, unread = models.ward_income(
        50.0, 1000.0, texts, charm_uses=0.1, charm_how="Thawing Charm", flask_life=100.0, pob_flask_ward=30.0,
        attacks=2.0, life=2000.0, life_recovery=300.0)
    assert income == pytest.approx((50 - 30) + 0.2 * 100 + 40 * 0.1 + 300 / 2)
    assert unread == [] and len(parts) == 4 and "held to the 300 Life/s" in parts[3]
    assert "less its always-running flask part" in parts[0]
    income, _, _ = models.ward_income(50.0, 1000.0, texts[2:], attacks=0.1, life=2000.0, life_recovery=300.0)
    assert income == pytest.approx(50 + 0.2 * 2000 * 0.1 / 2)  # (40 Life/s sacrificed: recovered in full)
    assert models.ward_income(50.0, 1000.0, texts[:1])[0] == 50.0  # (no charm used: nothing)


def test_living_bomb_reads_a_showaverage_main_skills_damage_per_second():
    """MECHB13 (SEARCH7's routing, train 21's ShowAverage): a ShowAverage main skill's CombinedDPS is one use's damage;
    the seed fills at its damage per second (objective.per_second: TotalDPS in place of the average)."""
    from builder.search.assumptions import living_bomb_rate

    stats = {"EnemyAilmentThreshold": 100000, "ShowAverage": 1, "CombinedDPS": 10000, "AverageDamage": 10000,
             "TotalDPS": 50000, "CullMultiplier": 1, "ReservationDpsMultiplier": 1}
    rate, how = living_bomb_rate(stats, 1.0)
    assert rate == pytest.approx(1 / 5) and "50,000 DPS" in how  # (per use, 10,000, would read none: 20 s, past the seed's 15 s)


def test_frostflame_nova_beside_the_main_skill_is_held_to_the_ignite_and_its_casts():
    """MECHB14: a Full DPS / pressed Frostflame Nova: one ice over all its groups, 2 hits/s x the Ignite share, at most
    2 x the Ignite's duration a cast."""
    from builder.search import models

    mods, notes = models.frostflame_plan([(1.2, 0.5)], 0.6, "Fireball 60%")
    assert mods[0]["value"] == pytest.approx(100 * (1.2 / 0.6 - 1)) and notes[0]["value"] == "1.20 hits/s"
    mods, notes = models.frostflame_plan([(1.2, 0.05)], 0.9, "Fireball 90%", ignite_duration=4.0)
    assert mods[0]["value"] == pytest.approx(100 * (2 * 4.0 - 1)) and "held by its casts" in notes[0]["basis"]
    mods, notes = models.frostflame_plan([(1.0, 1.0), (0.5, 1.0)], 0.5, "x")  # (two groups share the one ice)
    assert mods[0]["value"] == pytest.approx(100 * (1.0 / 1.5 - 1), abs=0.01) and "2 groups" in notes[0]["basis"]
    assert models.frostflame_plan([(0.0, 1.0)], 0.5, "x") == ([], [])


def test_frostflame_novas_ice_hits_twice_a_second_while_the_boss_is_ignited():
    """MECHB13 (AUDIT23 A23-1; game files: "Hits enemies every 0.5 seconds until affected Ignite expires", latching only
    onto Ignited enemies): 2 hits/s x the boss's Ignited share from every Full DPS group; 0 with no Ignite source."""
    rates = [{"index": 1, "name": "Frostflame Nova", "speed": 1.4, "stackPotential": {}},
             {"index": 2, "name": "Flame Wall", "speed": 1.0, "stackPotential": {"Ignite": 2.0}}]
    share, how = models.ignite_share(rates, {"Flame Wall": 0.5})
    assert share == pytest.approx(1 - math.exp(-1.0)) and "Flame Wall" in how
    mods, notes = models.frostflame_model(1.4, share, how)
    assert mods[0]["value"] == pytest.approx(100 * (2 * share / 1.4 - 1), abs=1e-3)
    none = models.ignite_share(rates[:1])
    assert none[0] == 0.0 and models.frostflame_model(1.4, *none)[0][0]["value"] == pytest.approx(-100)


# (MECHB13's pob_cadence fixture for the meta Energy readers is the same as the one at the top of this file)


def test_when_hit_benefits_read_the_bosss_slower_cadence():
    """MECHB13 (MECHD4's ruling, AUDIT25 A25-7): meta Energy from Blocks and Ward on Block count the boss's hits at
    bosses.benefit_skill_time (one hit per damaging use: 2.25 s for the default boss against PoB's 0.7 s), never faster
    than the defence cadence. (Iron Ward, Deadly Resolve and Tul's Avalanche are MECH-C's: MECHC11.)"""
    from builder.search import bosses

    every = bosses.benefit_skill_time({"enemySkillTime": 0.7})
    assert every > 0.7
    stats = {"enemySkillTime": 0.7, "EvadeChance": 0, "EffectiveBlockChance": 50}
    gain, basis = models.energy_gain("Cast on Block", stats, "Spark")
    assert f"one every {every:g} s" in basis
    income = models.ward_income(0.0, 0.0, [], on_block=20, block=50, every=every)[0]
    assert income == pytest.approx(20 * 0.5 / every)


def test_light_stuns_count_when_a_hit_is_15_percent_of_the_bosss_life():
    """MECHB13 (the user's Kalguuran Remnants note via the manager, 18:20): bosses take Light Stuns (no stun-immunity mod
    on any pinnacle variety: research/boss-poise-stun-threshold.md); KeywordPopups LightStun: chance = hit / maximum Life,
    Physical x1.5, player Melee x1.5, 0 under 15%. Remnants of Kalguur read Heavy + Light Stuns (models.stun_rate)."""
    from builder.search import bosses

    life = bosses.of({}).life
    small = {"Speed": 2, "HitChance": 100, "FireHitAverage": life * 0.1}
    assert models.light_stun_rate(small)[0] == 0.0  # (10%: under the floor)
    assert models.light_stun_rate(small, melee=True)[0] == pytest.approx(2 * 0.15)  # (x1.5 Melee: 15%)
    big = {"Speed": 1, "HitChance": 100, "PhysicalHitAverage": life * 0.2}
    assert models.light_stun_rate(big)[0] == pytest.approx(0.3)  # (x1.5 Physical)
    total, how = models.stun_rate(big)
    assert total == pytest.approx(0.3) and "Light 0.300/s" in how




def test_escalation_counts_each_different_warcry_at_its_share_of_the_fight_used_recently():
    """COV13 (the user's rule on flat rates): Escalation's "N% increased Damage for each different Warcry you've used
    Recently" was a flat N/2 whenever any Warcry was used Recently. Now `share:WarcriesRecently`: the sum over the build's
    different Warcries of min(1, 4 s x uses per second) (Assumptions.warcries_recently, useRates); none: 0."""
    from builder.search.assumptions import Assumptions

    entry, lines = translate("10% increased Damage for each different Warcry you've used Recently")
    assert entry.id == "escalation" and lines == ["share:WarcriesRecently 10% increased Damage"]

    def run(gems, rates):
        class Ctx:
            all_gems = {"Spark": {"skillTypes": ["Spell"]}, "Cry A": {"skillTypes": ["Warcry"]},
                        "Cry B": {"skillTypes": ["Warcry", "Duration"]}}

        class Build:
            ctx = Ctx()

            def groups(self):
                return [{"index": 1, "gems": [{"name": "Spark"}]}] + [
                    {"index": i, "gems": [{"name": name}]} for i, name in enumerate(gems, start=2)]

            def main_group(self):
                return {"index": 1, "gems": [{"name": "Spark"}], "skills": [{"name": "Spark"}], "mainActiveSkill": 1}

            def call(self, name, **args):
                if name == "useRates":
                    return {"rates": [{"index": i, **rates[i]} for i in args["indices"]]}
                assert name == "sourceLines"
                return {"lines": [{"text": "10% increased Damage for each different Warcry you've used Recently"}]}

        a = Assumptions.__new__(Assumptions)
        a.build = Build()
        a.ledger_shares = {}
        found, notes = a.ledger_conditions([{"name": "Spark", "disabled": False, "group": 1}])
        return "WarcriesRecently" in found, a.ledger_shares.get("WarcriesRecently"), notes

    assert run([], {}) == (False, None, run([], {})[2])  # no Warcry: 0, nothing switched on
    # one on an 8 s cooldown: used in the past 4 s half of the fight
    assert run(["Cry A"], {2: {"cooldown": 8.0}})[:2] == (True, 50)
    # two different ones (8 s and 2 s cooldowns): 0.5 + 1 = 1.5 Warcries Recently on average
    assert run(["Cry A", "Cry B"], {2: {"cooldown": 8.0}, 3: {"cooldown": 2.0}})[:2] == (True, 150)
    # the same Warcry in two groups is one different Warcry (the higher share)
    assert run(["Cry A", "Cry A"], {2: {"cooldown": 8.0}, 3: {"cooldown": 4.0}})[:2] == (True, 100)


def test_rage_lost_on_crit_or_at_the_maximum_lowers_the_rage_held():
    """MECHC11 (COVE11's OVERCOUNTS): Prototype Seventeen loses 100% of maximum Rage on each crit of the supported main
    skill, so the Rage held averages (G / C)(1 - e^(-C M / G)); "Lose all Rage on reaching Maximum Rage" (two uniques,
    PoB parses nothing) holds M / 2 for a build that would reach the maximum, and leaves a lower level alone."""
    import math

    from builder.search import conditions
    stats = {"Speed": 4.0, "HitChance": 100, "CritChance": 25, "MaximumRage": 30, "_main_types": {"Attack", "Melee"},
             "enemySkillTime": 0.7}
    lines = ["Gain 3 Rage on Melee Hit"]
    full, how = conditions.rage_held(lines, stats)
    assert full == 30  # 6 Rage/s (2 gains/s): the loss paused, the maximum
    held, how = conditions.rage_held(lines, {**stats, "_main_rage_lost_on_crit": 100})
    expected = (6 / 1.0) * (1 - math.exp(-1.0 * 30 / 6))  # 1 crit/s
    # (MECHC92, R90-2: the average unfloored under conditions.RAGE_AVERAGE; whole Rage under POE2_RAGE_EDGE=hold / 0)
    whole = float(int(expected))
    assert held == (pytest.approx(expected, abs=1e-9) if conditions.RAGE_AVERAGE else whole) and "Prototype Seventeen" in how
    assert conditions.rage_held(lines, {**stats, "CritChance": 0, "_main_rage_lost_on_crit": 100})[0] == 30  # no crits
    reset, how = conditions.rage_held([*lines, "Lose all Rage on reaching Maximum Rage"], stats)
    assert reset == 15 and "drops back" in how
    slow = {**stats, "Speed": 0.2, "enemySkillTime": 100.0}  # 3 Rage every 5 s, lost before the next: never at 30
    below = conditions.rage_held(lines, slow)[0]
    assert 0 < below < 30 and conditions.rage_held([*lines, "Lose all Rage on reaching Maximum Rage"], slow)[0] == below


def test_when_hit_benefits_read_one_hit_per_boss_skill_use():
    """MECHC11 (the manager, MECHD4): PoB's enemySkillTime stays at the faster defence cadence (0.7 s for the Arbiter of
    Ash), so "when hit" benefits read bosses.benefit_skill_time instead: one hit per damaging skill use, 2.25 s for the
    Arbiter (x3.2 fewer Rage gains when hit); defences keep enemySkillTime (conditions._hit_recently)."""
    from builder.search import bosses, conditions

    stats = {"enemySkillTime": 0.7, "_boss": "Arbiter of Ash", "EvadeChance": 0, "EffectiveBlockChance": 0,
             "_main_types": {"Attack"}}
    arbiter = bosses.HIT_EVERY["Arbiter of Ash"]  # 1.78 s since MECHD5 counted melee strikes (was 2.25 s)
    assert arbiter == pytest.approx(1.78, abs=0.01) and bosses.benefit_skill_time(stats) == pytest.approx(arbiter)
    rage, events, how = conditions._rage_gain("Gain 5 Rage when Hit by an Enemy", stats, True)
    assert events == pytest.approx(1 / arbiter) and rage == pytest.approx(5 / arbiter)
    other = {**stats, "_boss": "Vessel of Kulemak"}
    assert conditions._rage_gain("Gain 5 Rage when Hit by an Enemy", other, True)[1] == pytest.approx(
        1 / bosses.benefit_skill_time(other))
    assert bosses.benefit_skill_time(other) > 0.7


def test_call_upon_the_deep_and_thrill_of_the_fight_count_from_the_builds_own_glory_uses(monkeypatch):
    """COV14 (the user's rule on flat rates): Call Upon the Deep's penetration per Glory skill used in the past 6 s took a
    flat one use per 6 s, and Thrill of the Fight half its cap ("one use per 12 s"), whenever the build's Glory paid for one
    per 6 s. Now `share:` lines from models.glory_uses: Call Upon the Deep counts 6 s x uses per second (uncapped),
    Thrill of the Fight min(1, 6 s x uses per second) of its cap; no Glory: 0."""
    from builder.search import assumptions as assumptions_mod
    from builder.search.assumptions import Assumptions

    entry, lines = translate("Damage Penetrates 20% Elemental Resistances for each time you've used a Skill that Requires "
                             "Glory in the past 6 seconds")
    assert entry.id == "call-upon-the-deep" and lines == ["share:GloryUsesPast6s Damage Penetrates 20% Elemental Resistances"]
    entry, lines = translate("Consuming Glory grants you 3% increased Attack damage per Glory consumed for 6 seconds, up to 60%")
    assert entry.id == "thrill-of-the-fight" and lines == ["share:GloryBuff6s 60% increased Attack Damage"]

    monkeypatch.setattr(assumptions_mod, "usage_rules", lambda build: {
        "Hammer of the Gods": {"stats": {"active_skill_requires_X_glory": 20}}})

    def run(skill, uses):
        class Ctx:
            all_gems = {"Boneshatter": {"skillTypes": ["Attack"], "description": "Slam."},
                        "Hammer of the Gods": {"skillTypes": ["Attack"], "description": "Requires Glory."}}

        class Build:
            ctx = Ctx()

            def groups(self):
                return [{"index": 1, "gems": [{"name": "Boneshatter"}]}, {"index": 2, "gems": [{"name": skill}]}]

            def main_group(self):
                return {"index": 1, "gems": [{"name": "Boneshatter"}], "skills": [{"name": "Boneshatter"}],
                        "mainActiveSkill": 1}

            def call(self, name, **args):
                if name == "stats":
                    return {}
                if name == "useRates":  # (COV16: the Glory skill's own speed; none reported here, so no cap)
                    return {"rates": []}
                assert name == "sourceLines"
                return {"lines": [{"text": "Damage Penetrates 20% Elemental Resistances for each time you've used a "
                                           "Skill that Requires Glory in the past 6 seconds"}]}

        monkeypatch.setattr(models, "glory_uses", lambda names, stats, main, *more: (uses, "stand-in rate"))
        a = Assumptions.__new__(Assumptions)
        a.build = Build()
        a.ledger_shares = {}
        found, notes = a.ledger_conditions([{"name": "Boneshatter", "disabled": False, "group": 1},
                                            {"name": skill, "disabled": False, "group": 2}])
        glory = [n for n in notes if "Glory skill uses" in n["label"]]
        return ({k: v for k, v in a.ledger_shares.items() if k.startswith("Glory")},
                {f for f in found if f.startswith("Glory")}, glory)

    # one use per 10 s: 0.6 uses in the past 6 s on average (60% of the 20% penetration), Thrill up 60% of the fight
    shares, found, notes = run("Hammer of the Gods", 0.1)
    # (COV29: GloryBuff20s, Hateforge's Cultivated Rage line: min(1, 20 s x 0.1 uses/s) = 100%)
    assert shares == {"GloryUsesPast6s": 60, "GloryBuff6s": 60, "GloryBuff20s": 100}
    assert found == {"GloryUsesPast6s", "GloryBuff6s", "GloryBuff20s"}
    assert len(notes) == 1 and "one per 10.0 s" == notes[0]["value"]  # only Call Upon the Deep's line is in this build
    # one per 2 s: Call Upon the Deep uncapped (3 uses: 60% penetration), Thrill capped at always up
    assert run("Hammer of the Gods", 0.5)[0] == {"GloryUsesPast6s": 300, "GloryBuff6s": 100, "GloryBuff20s": 100}
    # no Glory made: 0, nothing switched on (before: neither, but at one use per 6 s a full 20% / 30%)
    assert run("Hammer of the Gods", 0.0)[:2] == ({}, set())
    # a skill that doesn't spend Glory: the conditions stay off whatever the rate
    assert run("Boneshatter", 0.5)[:2] == ({}, set())


def test_rolling_slam_counts_both_slams_of_a_use():
    """MECHB15: one Rolling Slam does its First Slam and its Second Slam; PoB scores one set. A DPS "more" of the two
    sets' TotalDPS over the scored one's; nothing for another skill, a set not read, or the non-damage display set."""
    from builder.search import models

    sets = [{"label": "Rolling Slam", "TotalDPS": 0}, {"label": "First Slam", "TotalDPS": 1000},
            {"label": "Second Slam", "TotalDPS": 2000}]
    mods, notes = models.multi_set_model("Rolling Slam", "Second Slam", sets)
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 50.0, "Rolling Slam"), 2)] and notes[0]["value"] == "x1.500"  # (MECHBB5: 2 hits a use)
    assert models.multi_set_model("Rolling Slam", "First Slam", sets)[0][0]["value"] == 200.0
    assert models.multi_set_model("Rolling Slam", "Rolling Slam", sets) == ([], [])
    assert models.multi_set_model("Boneshatter", "Second Slam", sets) == ([], [])
    assert models.multi_set_model("Rolling Slam", "Second Slam", sets[:2]) == ([], [])


def test_glory_shares_never_count_a_glory_skill_faster_than_it_can_be_used(monkeypatch):
    """COV16 (COV14's Handover item 3): Call Upon the Deep's share (20% penetration per Glory skill use in the past 6 s)
    read models.glory_uses uncapped, so a Glory skill whose cost one gain pays (2 uses a second) read 240%. (MECHB52: the
    sample skill is Hammer of the Gods; Molten Blast is no Glory skill.)
    Each Glory skill is now capped at its own use speed (the bridge's useRates); a skill with no rate keeps its count."""
    from builder.search.assumptions import Assumptions

    class Build:
        def groups(self):
            return [{"index": 1, "gems": [{"name": "Hammer of the Gods"}]}, {"index": 2, "gems": [{"name": "War Banner"}]}]

        def call(self, name, **kw):
            if name == "stats":  # (COV77: glory_stats reads PoB's Tribute and the Historic override lines)
                return {"Tribute": 0}
            if name == "sourceLines":
                return {"lines": [], "overrides": []}
            assert name == "useRates"
            return {"rates": [{"index": 1, "speed": 0.8}, {"index": 2, "speed": 0.0}]}

    uses = {"Hammer of the Gods": (2.0, "Hammer of the Gods: one per 0.5 s"), "War Banner": (0.1, "War Banner: one per 10.0 s")}
    monkeypatch.setattr(models, "glory_uses", lambda names, stats, main, *more: (
        sum(uses.get(n, (0.0, ""))[0] for n in names), "; ".join(uses[n][1] for n in names if n in uses)))
    a = Assumptions.__new__(Assumptions)
    a.build = Build()
    total, how = a.glory_uses_capped(["Hammer of the Gods", "War Banner", "Fireball"], {}, None)
    assert total == pytest.approx(0.8 + 0.1)
    assert "Hammer of the Gods capped at its own 0.80 uses/s (not 2.00)" in how and "War Banner capped" not in how



def _tornado_skill(name, **kw):
    return models.Skill.of({"name": name, "attack": True, "group": kw.pop("group", 1), **kw})


TORNADO_L20 = {"tornado_shot_number_of_hits_allowed": 8, "tornado_shot_projectile_damage_+%_final": -41,
               "base_skill_effect_duration": 15000}


def test_tornado_copies_pay_only_for_volleys_of_several_arrows():
    """(MECHB17) Each arrow sucked into the Tornado gives one copied hit at -41% (KeywordPopups Projectile: one of a
    group a target); a one-arrow skill loses by it (x0.59 < 1), so nothing changes; a 4-arrow volley gains, held to the
    Tornado's 8 hits and the time its recast costs."""
    main = _tornado_skill("Lightning Arrow")
    tornado = _tornado_skill("Tornado Shot", group=2)
    types = {"Attack", "Projectile"}
    mods, notes = models.tornado_copy_model(main, types, {"ProjectileCount": 1, "Speed": 2.0}, tornado, TORNADO_L20, 1.5)
    assert mods == [] and "directly" in notes[0]["value"]
    mods, notes = models.tornado_copy_model(main, types, {"ProjectileCount": 4, "Speed": 2.0}, tornado, TORNADO_L20, 1.5)
    per_use, uses = 4 * 0.59, min(8 / 4, 15 * 2.0)
    factor = per_use * (uses / 2.0) / (uses / 2.0 + 1 / 1.5)
    assert len(mods) == 1 and abs(mods[0]["scale"] - 100 * (factor - 1)) < 1e-6, (mods, factor)
    assert notes[0]["confidence"] == "LOW" and "Without the Tornado" in notes[0]["basis"]


def test_tornado_copies_never_pay_for_skills_whose_arrows_all_hit():
    """(MECHB17) A shotgun / sequence skill already lands every projectile: through the Tornado each gives one copy at
    -41%, a loss, so nothing changes; a spell or Tornado Shot itself is not copied."""
    tornado = _tornado_skill("Tornado Shot", group=2)
    stats = {"ProjectileCount": 6, "Speed": 2.0}
    mods, _ = models.tornado_copy_model(_tornado_skill("Galvanic Shards"), {"Attack", "Projectile"}, stats, tornado,
                                        TORNADO_L20, 1.5)
    assert mods == []
    mods, notes = models.tornado_copy_model(models.Skill.of({"name": "Spark", "spell": True, "group": 1}),
                                            {"Spell", "Projectile"}, stats, tornado, TORNADO_L20, 1.5)
    assert mods == [] and notes[0]["value"] == 0
    assert models.tornado_copy_model(tornado, {"Attack", "Projectile"}, stats, tornado, TORNADO_L20, 1.5) == ([], [])


def test_spell_crits_recently_counts_the_main_spells_crits_over_four_seconds():
    """COV17: Seed of Cataclysm's "5% reduced Critical Spell Damage Bonus per Critical Hit you've dealt with Spells
    Recently" counts at the SpellCritsRecently count: the main skill's Critical Hits a second (uses x hit chance x crit
    chance) x 4 s, in whole percent for the ledger's share multiplier; 0 when the main skill isn't a Spell."""
    from builder.search.assumptions import Assumptions

    class Build:
        def call(self, name, **kw):
            if name == "sourceLines":
                return {"lines": [{"source": "item:Ring 1", "text": "5% reduced Critical Spell Damage Bonus per Critical "
                                                                   "Hit you've dealt with Spells Recently"}]}
            assert name == "stats"
            return {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0}

    a = Assumptions.__new__(Assumptions)
    a.build = Build()
    count, how = a.spell_crits_recently(4.0, {"Spell", "Projectile"})
    assert count == pytest.approx(4.0) and "1.00 Critical Hits a second" in how
    assert a.spell_crits_recently(4.0, {"Attack"})[0] == 0.0


UNIQUE_SLAM = "Every second Slam Skill you use while Shapeshifted is Ancestrally Boosted"
EMPOWERMENT = "Every second Slam Skill you use yourself is Ancestrally Boosted"
KAOM = "The next Fire Spell you cast yourself after using a Warcry is Ancestrally Boosted"


def test_shapeshifted_unique_boosts_every_second_shapeshift_slam():
    """(MECHB18) PoB leaves the unique's line unparsed: half a Shapeshift Slam's uses get 30% more (KeywordPopups
    AncestralBoost); a Slam used outside a form gets nothing; a triggered Slam can't be boosted."""
    slam = models.Skill.of({"name": "Bear Slam", "attack": True, "group": 1})
    mods, notes = models.ancestral_boost_model([UNIQUE_SLAM], {"Speed": 1.5}, [slam], slam, {"Attack", "Slam", "Shapeshift"})
    assert mods == [models.raw_mod("Damage", "MORE", 15.0, "Bear Slam")], mods
    assert "50%" in notes[0]["value"] and "Without the unique" in notes[0]["play"]
    mods, notes = models.ancestral_boost_model([UNIQUE_SLAM, "Ancestrally Boosted Attacks deal 30% increased Damage"],
                                               {"Speed": 1.5}, [slam], slam, {"Attack", "Slam", "Shapeshift"})
    assert mods[1] == models.line("1% increased Attack Damage", 15.0, skill="Bear Slam"), mods
    mods, notes = models.ancestral_boost_model([UNIQUE_SLAM], {"Speed": 1.5}, [slam], slam, {"Attack", "Slam"})
    assert mods == [] and notes[0]["value"] == "0"
    triggered = models.Skill.of({"name": "Bear Slam", "attack": True, "triggered": True, "group": 1})
    mods, notes = models.ancestral_boost_model([UNIQUE_SLAM], {"Speed": 1.5}, [triggered], triggered,
                                               {"Attack", "Slam", "Shapeshift"})
    assert mods == [] and notes[0]["value"] == "0 (triggered)"


def test_ancestral_boost_sources_combine_as_one_boost_per_slam_at_the_lower_reading():
    """(MECHB18) With Ancestral Empowerment and Fist of War, PoB counts min(50% + 1/(T x r), 100%); one boost per slam
    with Fist of War's charge spent on an already boosted slam (RESEARCH25's lower reading, UNVERIFIED) is
    0.5 + 0.5 / (T x r): the factor goes below x1, and the unique adds nothing over Ancestral Empowerment's half."""
    slam = models.Skill.of({"name": "Bear Slam", "attack": True, "group": 1})
    stats = {"Speed": 1.0, "FistOfWarCooldown": 6, "AncestralEmpowermentCombinedUptimeRatio": 100 * (0.5 + 1 / 6),
             "AncestralEmpowermentDamageMultiplier": 0.3}
    mods, notes = models.ancestral_boost_model([UNIQUE_SLAM, EMPOWERMENT], stats, [slam], slam,
                                               {"Attack", "Slam", "Shapeshift"})
    share, pob = 0.5 + 0.5 / 6.5, 0.5 + 1 / 6  # (MECHB34, R26-58 (b): the wait for the next slam after the cooldown)
    assert mods == [models.raw_mod("Damage", "MORE", 100 * ((1 + 0.3 * share) / (1 + 0.3 * pob) - 1), "Bear Slam")]
    assert notes[0]["confidence"] == "LOW" and "UNVERIFIED" in notes[0]["basis"]
    # (Ancestral Empowerment alone: PoB's 50% already, the unique adds nothing)
    assert models.ancestral_boost_model([UNIQUE_SLAM, EMPOWERMENT], {"Speed": 1.0, "AncestralEmpowermentUptimeRatio": 50},
                                        [slam], slam, {"Attack", "Slam", "Shapeshift"}) == ([], [])



def test_ancestral_cry_boosts_every_slam_while_embodying_kaom_at_its_glory_uptime(monkeypatch):
    """MECHB29 (GEM8, probe POE2T1162: PoB counts nothing): while embodying Kaom every Melee Slam / Strike is
    Ancestrally Boosted; the uptime is the uses Ancestral Cry's Glory pays for x its duration, its casts cost the main
    skill; no Glory, 0; with Ancestral Empowerment's every second Slam the rest of the fight keeps its half."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHB118: the 0.5 Strike reading; 1.0's Ancestors in test_mechb118)
    assert models.kaom_uptime(0.0, 8.0, 0.8, "0.00 ignites/s x 20, never")[0] == 0.0
    up, busy, how = models.kaom_uptime(0.05, 8.0, 0.8, "glory")
    assert up == pytest.approx(0.4) and busy == pytest.approx(0.04) and "40%" in how
    assert models.kaom_uptime(0.5, 8.0, 0.8, "glory")[0] == 1.0
    # (MECHB42, GEM23: "Consumes all Endurance Charges to increase Warcry duration by 50% per charge": 3 charges, x2.5)
    up3, _, how3 = models.kaom_uptime(0.02, 8.0, 0.8, "glory", charges=3)
    assert up3 == pytest.approx(0.02 * 8.0 * 2.5) and "3 Endurance Charges" in how3
    slam = Skill("Volcanic Fissure", group=1, attack=True, melee=True)
    stats = {"Speed": 1.12}
    mods, notes = models.ancestral_boost_model([], stats, [slam], slam, {"Slam", "Attack", "Melee"}, (0.0, ""),
                                               (0.4, how))
    assert mods[0]["name"] == "Damage" and mods[0]["value"] == pytest.approx(100 * 0.3 * 0.4, abs=1e-3)
    assert notes[0]["value"].startswith("40%") and "Kaom" in notes[0]["basis"] and "Ancestral Cry" in notes[0]["play"]
    assert f"x{1 + 0.3 * 0.4:.3f}" in notes[0]["value"]
    texts = ["Every second Slam Skill you use yourself is Ancestrally Boosted"]
    _, notes = models.ancestral_boost_model(texts, {**stats, "AncestralEmpowermentUptimeRatio": 50}, [slam], slam,
                                            {"Slam", "Attack", "Melee"}, (0.0, ""), (0.4, how))
    assert notes[0]["value"].startswith(f"{0.4 + 0.6 * 0.5:.0%}")  # (PoB's half outside the embodiment)
    # a Strike: 2 more targets (nothing on a boss), its boosted-attack lines at the share
    strike = Skill("Mace Strike", group=1, attack=True, melee=True)
    mods, notes = models.ancestral_boost_model(["Ancestrally Boosted Attacks deal 20% increased Damage"], stats, [strike],
                                               strike, {"Strike", "Attack", "Melee"}, (0.0, ""), (0.4, how))
    assert mods[0]["scale"] == pytest.approx(8.0) and "2 additional enemies" in notes[0]["basis"]
    assert models.ancestral_boost_model([], stats, [slam], slam, {"Slam", "Attack"}, (0.0, ""), (0.0, "")) == ([], [])


def test_the_kaom_embodiment_converts_the_boosted_attacks_physical_to_fire_at_its_share():
    """MECHB75 (GEM52; ancestral_cry_non_skill_physical_to_fire_convert_% 100, which PoB doesn't read): while embodying
    Kaom a Boosted Attack converts 100% of its Physical to Fire: PoB's non-skill conversion at the embodied share, on a
    Slam and on a Strike; no embodiment, no conversion; with PoB's own boost already at 100% the conversion still counts."""
    slam = Skill("Volcanic Fissure", group=1, attack=True, melee=True)
    convert = models.raw_mod("PhysicalDamageConvertToFire", "BASE", 40.0, "Volcanic Fissure")
    mods, notes = models.ancestral_boost_model([], {"Speed": 1.12}, [slam], slam, {"Slam", "Attack", "Melee"},
                                               (0.0, ""), (0.4, "glory"))
    assert convert in mods and "convert 100% of Physical to Fire" in notes[0]["basis"]
    strike = Skill("Mace Strike", group=1, attack=True, melee=True)
    mods, _ = models.ancestral_boost_model([], {"Speed": 1.12}, [strike], strike, {"Strike", "Attack", "Melee"},
                                           (0.0, ""), (0.25, "glory"))
    assert models.raw_mod("PhysicalDamageConvertToFire", "BASE", 25.0, "Mace Strike") in mods  # (MECHB118: 1.0 adds
    # the Ancestors' Damage MORE beside it, test_mechb118)
    mods, _ = models.ancestral_boost_model(["Every second Slam Skill you use yourself is Ancestrally Boosted"],
                                           {"Speed": 1.0, "FistOfWarCooldown": 0.5}, [slam], slam,
                                           {"Slam", "Attack", "Melee", "Shapeshift"}, (0.0, ""), (0.4, "glory"))
    assert convert in mods
    assert models.kaom_conversion(slam, 0.0) == ([], "")


def test_ancestral_spirits_count_one_spirit_per_totem_kept_up_at_the_mean_of_the_four_types():
    """MECHB29 (NOTES2 H3-2; probe POE2T1165: PoB 0 outside Full DPS, one Turtle inside): one Ancestral Spirit per totem
    alive, the main totem skill's Totem Limit, each at the mean of PoB's four types; PoB's own entry taken out."""
    types = [{"name": "Ancestral Spirit Turtle", "CombinedDPS": 81.9}, {"name": "Ancestral Jade Hulk", "CombinedDPS": 162.2},
             {"name": "Ancestral Jadecaster", "CombinedDPS": 65.5}, {"name": "Ancestral Warhorn", "CombinedDPS": 81.9}]
    totem = Skill("Shockwave Totem", group=1, attack=True, totem_limit=2)
    dps, notes = models.ancestral_spirits_model(types, totem)
    assert dps == pytest.approx(2 * (81.9 + 162.2 + 65.5 + 81.9) / 4)
    assert notes[0]["full_dps"] == {models.ANCESTRAL_SPIRITS: 0.0} and "UNVERIFIED" in notes[0]["basis"]
    assert "without them 0" in notes[0]["play"]
    spark = Skill("Spark", group=1, spell=True)
    assert models.ancestral_spirits_model(types, spark)[0] == 0.0
    assert models.ancestral_spirits_model([], totem) == (0.0, [])
    # (MECHB34) Ancestral Bond's "Your Totem Limit is doubled" (PoB doesn't apply it): (2 own + 1 added) x 2 = 6 spirits
    plus = Skill("Shockwave Totem", group=1, attack=True, totem_limit=3, totem_limit_own=2)
    dps, notes = models.ancestral_spirits_model(types, plus, ["Your Totem Limit is doubled"])
    assert dps == pytest.approx(6 * (81.9 + 162.2 + 65.5 + 81.9) / 4) and "(2 + 1) x 2 = 6" in notes[0]["basis"]


def test_ancestral_empowerment_with_fist_of_war_takes_the_lower_reading_without_the_unique():
    """(MECHB19, the manager's ruling) Ancestral Empowerment + Fist of War on a Slam, no Shapeshifted unique: PoB's
    combined share is the upper reading, min(50% + 1/(T x r), 100%); the model applies the lower one, 0.5 + 0.5/(T x r),
    labelled LOW, with a "with the higher reading" play row at PoB's factor (x1.000). A Slam that isn't a Shapeshift
    skill still gets it; without Fist of War, or a non-Slam, nothing."""
    slam = models.Skill.of({"name": "Boneshatter", "attack": True, "group": 1})
    stats = {"Speed": 1.0, "FistOfWarCooldown": 6, "AncestralEmpowermentCombinedUptimeRatio": 100 * (0.5 + 1 / 6),
             "AncestralEmpowermentDamageMultiplier": 0.3}
    mods, notes = models.ancestral_boost_model([EMPOWERMENT], stats, [slam], slam, {"Attack", "Slam", "Melee"})
    share, pob = 0.5 + 0.5 / 6.5, 0.5 + 1 / 6  # (MECHB34, R26-58 (b): 1 / (T r + 0.5))
    factor = (1 + 0.3 * share) / (1 + 0.3 * pob)
    assert mods == [models.raw_mod("Damage", "MORE", 100 * (factor - 1), "Boneshatter")], mods
    assert len(notes) == 1 and notes[0]["confidence"] == "LOW"
    upper = (1 + 0.3 * (0.5 + 1 / 7)) / (1 + 0.3 * pob)
    assert "with the higher reading" in notes[0]["play"] and f"x{upper:.3f}" in notes[0]["play"]
    assert f"x{factor:.3f}" in notes[0]["play"] and "Shapeshifted" not in notes[0]["basis"]
    # (PoB's combined ratio alone, without the passive's text, is enough to find it)
    assert models.ancestral_boost_model([], stats, [slam], slam, {"Attack", "Slam"}) == ([], [])  # (no texts: nothing)
    assert models.ancestral_boost_model(["x"], stats, [slam], slam, {"Attack", "Slam"})[0] == mods
    # (Ancestral Empowerment alone, or Fist of War alone: PoB's share is already one boost per use)
    assert models.ancestral_boost_model([EMPOWERMENT], {"Speed": 1.0, "AncestralEmpowermentUptimeRatio": 50}, [slam], slam,
                                        {"Attack", "Slam"}) == ([], [])
    # (the unique worn with a non-Shapeshift Slam: its 0 note, and the Empowerment + Fist of War correction)
    mods2, notes2 = models.ancestral_boost_model([UNIQUE_SLAM, EMPOWERMENT], stats, [slam], slam, {"Attack", "Slam"})
    assert mods2 == mods and notes2[0]["value"] == "0" and notes2[1]["confidence"] == "LOW"
    # (a Spell isn't a Slam: nothing)
    spell = models.Skill.of({"name": "Fireball", "spell": True, "group": 1})
    assert models.ancestral_boost_model([EMPOWERMENT], stats, [spell], spell, {"Spell", "Fire"}) == ([], [])

def test_fist_of_war_alone_waits_for_the_next_slam_after_its_cooldown():
    """MECHB35 (RESEARCH26 R26-58 (b), a small OVERCOUNT): Fist of War alone on a Slam, PoB's FistOfWarUptimeRatio
    1 / (T r); the game's next boost waits for the first Slam after the cooldown, half a Slam's time on average:
    1 / (T r + 0.5) (MEDIUM), PoB's the upper row. Fist of War III's x2 multiplier is PoB's own."""
    slam = models.Skill.of({"name": "Boneshatter", "attack": True, "group": 1})
    stats = {"Speed": 1.0, "FistOfWarCooldown": 6, "FistOfWarUptimeRatio": 100 / 6, "FistOfWarDamageMultiplier": 0.6}
    mods, notes = models.ancestral_boost_model([], stats, [slam], slam, {"Attack", "Slam", "Melee"})
    factor = (1 + 0.6 / 6.5) / (1 + 0.6 / 6)
    assert mods == [models.raw_mod("Damage", "MORE", 100 * (factor - 1), "Boneshatter")], mods
    assert notes[0]["confidence"] == "MEDIUM" and "upper reading" in notes[0]["play"] and "x1.000" in notes[0]["play"]
    assert "OVERCOUNT" in notes[0]["basis"]
    # (a cooldown no longer than a Slam's time: every Slam boosted either way, nothing to correct)
    for t in (0.4, 0.8, 1.0):
        assert models.ancestral_boost_model([], {**stats, "FistOfWarCooldown": t, "FistOfWarUptimeRatio": 100}, [slam],
                                            slam, {"Attack", "Slam"}) == ([], [])
    # (a non-Slam main: nothing)
    spell = models.Skill.of({"name": "Fireball", "spell": True, "group": 1})
    assert models.ancestral_boost_model([], stats, [spell], spell, {"Spell", "Fire"}) == ([], [])


def test_kaoms_blessing_boosts_one_fire_spell_per_warcry():
    """(MECHB18) Kaom's Blessing: one Fire Spell cast per Warcry use is boosted (30% more, AncestralBoostSpell): the
    share is warcries/s over casts/s; no Warcry, a totem's or a triggered cast, or a non-Fire spell: nothing."""
    fireball = models.Skill.of({"name": "Fireball", "spell": True, "group": 1})
    mods, notes = models.ancestral_boost_model([KAOM], {"Speed": 2.0}, [fireball], fireball, {"Spell", "Fire"},
                                               (0.1, "Infernal Cry on its cooldown"))
    assert mods == [models.raw_mod("Damage", "MORE", 1.5, "Fireball")], mods
    assert "Without a Warcry" in notes[0]["play"]
    mods, notes = models.ancestral_boost_model([KAOM], {"Speed": 2.0}, [fireball], fireball, {"Spell", "Fire"})
    assert mods == [] and notes[0]["value"] == "0"
    assert models.ancestral_boost_model([KAOM], {"Speed": 2.0}, [fireball], fireball, {"Spell", "Cold"},
                                        (0.1, "")) == ([], [])
    totem = models.Skill.of({"name": "Spell Totem", "spell": True, "group": 1})
    mods, notes = models.ancestral_boost_model([KAOM], {"Speed": 2.0}, [fireball, totem], fireball, {"Spell", "Fire"},
                                               (0.1, ""))
    assert mods == [] and notes[0]["value"] == "0 (totem)"


SALVO_L20 = {"base_skill_seal_gain_interval_ms": 750, "base_maximum_seals_for_skill": 10,
             "skill_rapid_fire_repeats_per_broken_seal": 1}


def test_freezing_salvo_breaks_the_seals_gained_since_its_last_use():
    """(MECHB18) PoB scores one arrow a use; each use also breaks the Seals gained since the last one (one every 0.75 s,
    at most 10), Repeating once per Seal and per extra projectile, 5% longer a Repeat (KeywordPopups Repeat)."""
    salvo = models.Skill.of({"name": "Freezing Salvo", "attack": True, "group": 1})
    mods, notes = models.freezing_salvo_model(salvo, {"Speed": 1.0, "ProjectileCount": 1}, [], SALVO_L20)
    seals = (1 / 0.75) / (1 - 0.05 / 0.75)  # (s = g t0 (1 + 0.05 s))
    factor = (1 + seals) / (1 + 0.05 * seals)
    assert mods == [models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (factor - 1), "Freezing Salvo"), 1 + seals,
                                              1 / (1 + 0.05 * seals))], mods  # (MECHB54: hits a use, time)
    # (a slow use fills all 10 Seals; the build's "+1 to maximum Seals" line makes it 11)
    mods, notes = models.freezing_salvo_model(salvo, {"Speed": 0.1, "ProjectileCount": 1},
                                              ["Sealed Skills have +1 to maximum Seals"], SALVO_L20)
    assert mods == [models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (12 / 1.55 - 1), "Freezing Salvo"), 12,
                                              1 / 1.55)], mods
    # (extra projectiles become Repeats; increased Seal gain frequency shortens the interval)
    mods, _ = models.freezing_salvo_model(salvo, {"Speed": 1.0, "ProjectileCount": 3},
                                          ["Sealed Skills have 25% increased Seal gain frequency"], SALVO_L20)
    gain = 1.25 / 0.75
    seals = gain * (1 + 0.1) / (1 - 0.05 * gain)
    assert mods == [models.with_hits_per_use(models.raw_mod(
        "DPS", "MORE", 100 * ((3 + seals) / (1 + 0.05 * (2 + seals)) - 1), "Freezing Salvo"), 3 + seals,
        1 / (1 + 0.05 * (2 + seals)))]
    triggered = models.Skill.of({"name": "Freezing Salvo", "attack": True, "triggered": True, "group": 1})
    mods, notes = models.freezing_salvo_model(triggered, {"Speed": 1.0}, [], SALVO_L20)
    assert mods == [] and "triggered" in notes[0]["value"]
    assert models.freezing_salvo_model(models.Skill.of({"name": "Spark", "spell": True}), {"Speed": 1}, [], SALVO_L20) == ([], [])


def test_a_marks_activations_come_from_its_event_within_its_duration():
    """MECH61: a Mark Activates (and is Consumed) on its event, at most once per application (KeywordPopups MarkActivate):
    Sniper's on the next crit, recast once consumed; Voltaic only if the main skill Electrocutes; Bloodhound's on a Heavy
    Stun. Charged Mark's Shocked Ground comes at this rate."""
    mark = models.Skill("Sniper's Mark", group=2, cast_time=0.5, cooldown=6.0)
    bow = models.Skill("Lightning Arrow", group=1, attack=True)
    rate, how = models.mark_activations(mark, [bow, mark], {"Speed": 2.0, "HitChance": 100, "CritChance": 50})
    assert rate == pytest.approx((1 - math.exp(-8)) / 6, rel=1e-3) and "Activates" in how
    assert models.mark_activations(mark, [bow, mark], {"Speed": 2.0, "HitChance": 100, "CritChance": 0})[0] == 0
    volt = models.Skill("Voltaic Mark", group=2, cast_time=0.5, cooldown=1.0)
    rate, how = models.mark_activations(volt, [bow, volt], {"Speed": 2.0, "HitChance": 100})
    assert rate == 0 and "never" in how
    blood = models.Skill("Bloodhound's Mark", group=2, cast_time=0.5, cooldown=1.0)
    assert models.mark_activations(blood, [bow, blood], {"Speed": 2.0, "HitChance": 100})[0] == 0


def test_eternal_mark_and_mark_duration_raise_a_marks_activations():
    """MECH62 (AUDIT27 A27-1 / A27-2, UNDERCOUNTS): Eternal Mark ("Marks are not Consumed the first time they Activate")
    lets an application Activate twice, E[min(N, 2)]; a longer Mark (the build's Mark duration lines, bridge markDuration)
    gives its event longer to come."""
    bow = models.Skill("Lightning Arrow", group=1, attack=True)
    stats = {"Speed": 1.0, "HitChance": 100, "CritChance": 10, "ElectrocuteBuildupAvg": 50}
    volt = models.Skill("Voltaic Mark", group=2, cast_time=0.5, cooldown=1.0)
    rate = models.buildup_rate(stats, "Electrocute")
    assert rate > 0
    x = rate * 8
    plain = models.mark_activations(volt, [bow, volt], stats)[0]
    eternal, how = models.mark_activations(volt, [bow, volt], stats, eternal=True)
    assert plain == pytest.approx((1 - math.exp(-x)) / 8)
    assert eternal == pytest.approx((2 - 2 * math.exp(-x) - x * math.exp(-x)) / 8) and "Eternal Mark" in how
    longer = models.Skill("Voltaic Mark", group=2, cast_time=0.5, cooldown=1.0, mark_duration=12.0)
    assert models.mark_duration(longer) == 12.0 and models.mark_duration(volt) == models.MARK_DURATION
    assert models.mark_activations(longer, [bow, longer], stats)[0] == pytest.approx((1 - math.exp(-rate * 12)) / 12)
    # Sniper's: recast once consumed, after its second crit with Eternal Mark
    sniper = models.Skill("Sniper's Mark", group=2, cast_time=0.5, cooldown=1.0)
    crits = models.crits_per_second(stats)
    period = max(models.mark_use(sniper, [bow, sniper]).period, min(2 / crits, 8))
    assert models.mark_activations(sniper, [bow, sniper], stats, eternal=True)[0] == pytest.approx(
        (2 - 2 * math.exp(-crits * 8) - crits * 8 * math.exp(-crits * 8)) / period)


def test_charged_marks_radius_and_eternal_mark_come_from_its_group():
    """MECH62 (AUDIT27 A27-1 / A27-3): Conditions.charged_mark reads the radius at the supported Mark gem's level (the
    triggered skill copies its parent's level: 2.3 m at 20, was 1.4 m at the support's 1) and counts Eternal Mark in the
    group."""
    from types import SimpleNamespace
    from builder.search.conditions import Conditions

    def run(gems, **extra):
        build = SimpleNamespace(
            groups=lambda: [{"index": 2, "gems": gems}],
            call=lambda what, **_: {"skills": [{"name": "Voltaic Mark", "group": 2, "castTime": 0.5, "cooldown": 1.0,
                                                **extra}]})
        c = Conditions.__new__(Conditions)
        c.build = build
        return c.charged_mark({"Speed": 1.0, "HitChance": 100, "ElectrocuteBuildupAvg": 50})
    mark = {"name": "Voltaic Mark", "level": 20}
    support = {"name": "Charged Mark", "level": 1}
    rate, how, radius, seconds = run([mark, support])
    assert seconds == 6.0  # (MECHD29: no useRates row here: the flat 6 s)
    assert radius == 2.3 and "level 20" in how
    rate2, how2, *_ = run([mark, support, {"name": "Eternal Mark", "level": 1}])
    assert rate2 > rate > 0 and "Eternal Mark" in how2
    # MECH63: the Mark's level with the build's +level lines (bridge markLevel, e.g. +3 from an amulet): 2.4 m at 23
    _, how3, radius3, _ = run([mark, support], markLevel=23)
    assert radius3 == 2.4 and "level 23" in how3


def test_charged_marks_ground_radius_follows_its_level_table():
    """MECH61: research/ground-radii.md's per-level table (game files)."""
    from builder.search.conditions import charged_mark_radius
    assert [charged_mark_radius(n) for n in (1, 2, 3, 13, 19, 20, 21, 23, 24, 39, 40)] ==         [1.4, 1.4, 1.5, 2.0, 2.3, 2.3, 2.4, 2.4, 2.5, 3.0, 3.0]


def test_boss_melee_share_reads_the_lower_bound_for_thorns_and_0_where_unread(monkeypatch):
    """MECHB19: the per-boss melee-attack share for Thorns (RESEARCH #42's skill mix): a gain reads the lower bound
    (Melee-typed), a drawback the upper (with geometry attacks); an unread boss gives a gain 0; the worst case takes
    Zarokh's 0% for a gain. Every name in the table is a real preset."""
    from builder.search import bosses

    assert set(models.THORNS_MELEE_SHARE) <= set(bosses.PRESETS) and models.THORNS_WORST in bosses.PRESETS
    assert models.boss_melee_share("Arbiter of Ash")[0] == pytest.approx(4 / 34)
    assert models.boss_melee_share("Arbiter of Ash", gain=False)[0] == pytest.approx(18 / 34)
    # (PARSE20: every real preset is read now, from its hit list; an unread one is simulated)
    assert models.boss_melee_share("The Bodach")[0] == pytest.approx(8 / 42)
    monkeypatch.delitem(models.THORNS_MELEE_SHARE, "The Bodach")
    share, how = models.boss_melee_share("The Bodach")
    assert share == 0.0 and "isn't read" in how
    assert models.boss_melee_share(models.THORNS_WORST)[0] == 0.0
    assert models.boss_melee_share(models.THORNS_WORST, gain=False)[0] == pytest.approx(4 / 6)


def test_charm_charges_from_boss_hits_read_the_requests_boss():
    """MECHC13 (MECHC12's find): taken_per_hit and from_bridge's landing share weighted the boss's hits by the default
    boss, whatever boss the request named. Two named bosses give their own type weights and red-flash shares; no boss is
    the default's, as before."""
    from builder.search import boss_hits, bosses
    from builder.search.flasks import Charges, taken_per_hit

    taken = {"takenHit": 900, "takenByType": {"Physical": 700, "Fire": 1700, "Cold": 2000}}
    ash = taken_per_hit(taken, "Arbiter of Ash")  # Physical 2 of 7, Fire 5 of 7 (no Cold)
    olroth = taken_per_hit(taken, "Olroth, Origin of the Fall")  # Physical and Cold, no Fire
    w = boss_hits.type_shares("Arbiter of Ash")
    assert ash == pytest.approx(700 * w["Physical"] + 1700 * w["Fire"])
    w = boss_hits.type_shares("Olroth, Origin of the Fall")
    assert olroth == pytest.approx(700 * w["Physical"] + 2000 * w["Cold"])
    assert taken_per_hit(taken) == pytest.approx(taken_per_hit(taken, bosses.DEFAULT))
    data = dict(taken, enemySkillTime=1.0, evade=50, block=50)
    zarokh = Charges.from_bridge(data, boss="Zarokh, the Temporal")  # 1 of 22 hits unavoidable
    raven = Charges.from_bridge(data, boss="Xesht, We That Are One")  # 4 of 11
    assert zarokh.boss_hits == pytest.approx(boss_hits.land_share(
        {"EvadeChance": 50, "EffectiveBlockChance": 50, "_boss": "Zarokh, the Temporal"}))
    assert raven.boss_hits > zarokh.boss_hits
    assert raven.taken_hit == pytest.approx(taken_per_hit(taken, "Xesht, We That Are One"))


def test_eternal_mark_doubles_what_a_mark_gives_before_it_is_consumed():
    """MECH63 (AUDIT27 A27-1, an UNDERCOUNT in the Mark's own effects): with Eternal Mark in the Mark's group (bridge
    activeSkills supportStats marks_avoid_consumption_when_first_activated), Sniper's Mark adds its damage to two crits per
    Mark and the boss stays Marked until the second crit."""
    bow = models.Skill("Lightning Arrow", group=1, attack=True)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50}  # 1 crit/s
    lines = [{"source": "tree:Marked for Sickness", "text": "Enemies you Mark take 20% increased Damage"}]
    eternal = models.Skill("Sniper's Mark", group=2, cast_time=0.5, cooldown=6.0,
                           support_stats={models.ETERNAL_MARK_STAT: 1})
    mods, notes = models.mark_model([bow, eternal], stats, bow, lines)
    by_line = {m["line"]: m["scale"] for m in mods}
    assert by_line["1% more Effect of your Curses"] == pytest.approx(100 * (2 / 6 - 1), rel=1e-3)
    assert by_line["Enemies you Mark take 1% increased Damage"] == pytest.approx(-20 * 4 / 6, rel=1e-3)
    assert "Eternal Mark" in notes[0]["basis"]
    # Voltaic Mark (40 s with the build's Mark duration): held until the boss's second Electrocute, about 31.5 s, not
    # the first, about 15.8 s (an Electrocute's x6 buildup repeat window sets the gap)
    spell = models.Skill("Spark", group=1, spell=True)
    estats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "ElectrocuteBuildupAvg": 50}
    rate = models.buildup_rate(estats, "Electrocute")
    for support, held in (({}, 1 / rate), ({models.ETERNAL_MARK_STAT: 1}, 2 / rate)):
        volt = models.Skill("Voltaic Mark", group=2, cast_time=0.5, cooldown=0.5, support_stats=support,
                            mark_duration=40.0)
        _, notes = models.mark_model([spell, volt], estats, spell, lines)
        assert f"held {held:.1f} s" in notes[-1]["basis"]


def test_death_storm_strikes_the_builds_own_fallen_skeletons():
    """MECHB20 (MECH-A's MECH62, AUDIT26 A26-2): Death Storm strikes fallen Skeletons, so its Shocked Ground follows the
    build's own Reviving Skeleton deaths (models.minion_deaths: Sacrifice here), each lying fallen for the revival time;
    no source of deaths: 0 (no flat rate); no Storm Mages: 0."""
    mages = models.Skill("Skeletal Storm Mage Minion", group=3, cooldown_recovery=1.25,
                         summon={"limit": 2, "persistent": True, "undead": True, "skeleton": True, "reviveBase": 12})
    warriors = models.Skill("Skeletal Warrior Minion", group=4,
                            summon={"limit": 4, "persistent": True, "undead": True, "skeleton": True, "reviveBase": 12})
    hounds = models.Skill("Summon Infernal Hound", group=5, summon={"limit": 6, "persistent": True})
    sacrifice = models.Skill("Sacrifice", group=6)
    detonate = models.Skill("Detonate Dead", group=1, spell=True, corpses=True)
    stats = {"Speed": 1.0}
    skills = [mages, warriors, hounds, sacrifice, detonate]
    killed, _ = models.minion_deaths(skills, detonate, stats)
    revive, _ = models.revive_seconds([mages, warriors, hounds])
    fallen, rate, how = models.fallen_skeletons(skills, detonate, stats)
    wait = _dead_for(12, 1.0, revive)  # (MECHR60: all 12 on one timer, so longer than it)
    assert wait > revive
    assert rate == pytest.approx(killed * 6 / 12) and fallen == pytest.approx(rate * wait) and "LOW" in how
    uses, struck, some, how = models.death_storm(skills, detonate, stats)
    down = (fallen / 6) ** 2
    # (MECHD28, R102-8: the 2 Storm Mages in turn, at most one press per the player's 2 s Command)
    assert uses == pytest.approx((1 - down) * min(2 / (5 / 1.25), 1 / 2.0)) and struck == pytest.approx(fallen)
    assert some == pytest.approx(1 - math.exp(-fallen)) and "button cap" in how
    # (the name decides without the bridge's flag; a hound isn't a Skeleton)
    assert models.is_skeleton(models.Skill("Summon Skeletons", summon={"limit": 1})) and not models.is_skeleton(hounds)
    # (nothing kills them: 0 with a note; no Storm Mages: 0)
    spark = models.Skill("Spark", group=1, spell=True)
    nothing = models.death_storm([mages, warriors, spark], spark, stats)
    assert nothing[:3] == (0.0, 0.0, 0.0) and "none fall" in nothing[3]
    assert models.death_storm([warriors, sacrifice, detonate], detonate, stats)[0] == 0.0


def test_shattering_roar_intimidates_for_four_seconds_a_command_on_its_cooldown(monkeypatch):
    """MECHB30 (PATCH_CHECK H4-1, 0.5.2's fix): one Command press per 8 s cooldown over the Cooldown Recovery, each
    Intimidating 4 s (scaled by "increased Intimidate Duration"); fallen Brutes take presses off as Death Storm's do; the
    other Brutes' cooldowns are only in the note (UNVERIFIED); no Brutes: 0."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    brutes = models.Skill("Skeletal Brute Minion", group=3, cooldown_recovery=1.0,
                          summon={"limit": 2, "persistent": True, "undead": True, "skeleton": True, "reviveBase": 12})
    spark = models.Skill("Spark", group=1, spell=True)
    stats = {"Speed": 1.0}
    # (MECHD28, R102-8: a press Commands a Brute whose cooldown is up: 2 Brutes, 2 Roars an 8 s; one a cooldown the row)
    up, how = models.shattering_roar([brutes, spark], spark, stats)
    assert up == pytest.approx(1.0) and "button cap" in how and "R102-8" in how and "50%" in how
    one = models.Skill("Skeletal Brute Minion", group=3, cooldown_recovery=1.0, summon={**brutes.summon, "limit": 1})
    assert models.shattering_roar([one, spark], spark, stats)[0] == pytest.approx(0.5)
    up, _ = models.shattering_roar([one, spark], spark, stats, ["50% increased Intimidate Duration"])
    assert up == pytest.approx(0.75)
    fast = models.Skill("Skeletal Brute Minion", group=3, cooldown_recovery=2.0, summon=brutes.summon)
    assert models.shattering_roar([fast, spark], spark, stats)[0] == pytest.approx(1.0)
    # (Sacrifice kills Reviving Skeletons: presses lost while both Brutes are fallen)
    sacrifice = models.Skill("Sacrifice", group=6)
    detonate = models.Skill("Detonate Dead", group=1, spell=True, corpses=True)
    skills = [brutes, sacrifice, detonate]
    fallen, _, _ = models.fallen_skeletons(skills, detonate, stats)
    up, how = models.shattering_roar(skills, detonate, stats)
    assert fallen > 0 and up == pytest.approx(min(1.0, (1 - (fallen / 2) ** 2) * 1.0)) and "fallen" in how
    nothing = models.shattering_roar([spark], spark, stats)
    assert nothing[0] == 0.0 and "no Skeletal Brutes" in nothing[1]


def test_puppet_master_stacks_follow_the_builds_own_commands_on_cooldown(monkeypatch):
    """MECHB30 (PATCH_CHECK H4-3): stacks = Command uses/s (each Command of the build's minions on its cooldown over the
    Cooldown Recovery) x Surpassing Chance / 100 x 8 s (scaled), capped at 5 + the "+N maximum stacks" lines; each gives
    minions 3% increased Skill Speed (scaled by effect). No chance line, or no mapped Command: nothing (0, a note)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    brutes = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 2, "persistent": True})
    mages = models.Skill("Skeletal Storm Mage Minion", group=4, cooldown_recovery=1.25, summon={"limit": 1, "persistent": True})
    uses, parts = models.command_uses([brutes, mages])
    assert uses == pytest.approx(2 / 8 + 1 / 4) and len(parts) == 2  # (MECHD28, R102-8: the 2 Brutes in turn)
    texts = ["15% Surpassing Chance to gain a Puppet Master stack whenever you use a Command Skill",
             "25% Chance to revive a random Permanent Minion whenever you use a Command Skill 25% Surpassing Chance to "
             "gain a Puppet Master stack whenever you use a Command Skill"]
    mods, notes = models.puppet_master_model([brutes, mages], texts)
    stacks = 0.5 * 0.40 * 8
    assert mods[0]["line"] == "Minions have 1% increased Skill Speed" and mods[0]["scale"] == pytest.approx(3 * stacks, abs=1e-3)
    assert "without it 0" in notes[0]["play"]
    # (the cap, duration and effect lines)
    more = texts + ["300% Surpassing Chance to gain a Puppet Master stack whenever you use a Command Skill",
                    "+1 maximum stacks of Puppet Master", "25% increased Duration of each Puppet Master stack",
                    "20% increased Effect of Puppet Master"]
    mods, _ = models.puppet_master_model([brutes, mages], more)
    assert mods[0]["scale"] == pytest.approx(3 * 6 * 1.2, abs=1e-3)
    assert models.puppet_master_model([brutes], []) == ([], [])
    hounds = models.Skill("Summon Infernal Hound", group=5, summon={"limit": 6, "persistent": True})
    mods, notes = models.puppet_master_model([hounds], texts)
    assert mods == [] and notes[0]["value"] == 0 and "not a flat guess" in notes[0]["basis"]


def test_inevitable_agony_adds_a_quarter_of_the_main_skills_hits_less_its_casts():
    """MECHB30 (PATCH_CHECK H1-4, plans/term-agony.md): 25% of the main skill's hit DPS, the debuff recast each time it
    expires (its duration, the 2 s cooldown a floor), less the main skill's time for each 0.7 s cast; a minion main skill
    loses no time; a net loss or no hits: 0."""
    dps, rate, mods, notes = models.inevitable_agony_model(1000.0, 1200.0)
    share = 0.7 / 12
    assert dps == pytest.approx(0.25 * 1000 * (1 - share) - 1200 * share) and rate == pytest.approx(1 / 12)
    assert mods[0]["name"] == "AddedInevitableAgony" and "without it +0" in notes[0]["play"]
    dps, rate, _, _ = models.inevitable_agony_model(1000.0, 0.0, duration=18.0)
    assert dps == pytest.approx(250.0) and rate == pytest.approx(1 / 18)
    assert models.inevitable_agony_model(1000.0, 0.0, duration=1.0)[1] == pytest.approx(1 / 2)  # (the cooldown's floor)
    assert models.inevitable_agony_model(100.0, 10000.0)[:3] == (0.0, 0.0, [])  # (a net loss isn't pressed)
    assert models.inevitable_agony_model(0.0, 0.0)[0] == 0.0


def test_barrage_empowers_one_attack_per_cooldown_not_every_attack():
    """MECHB30 (PATCH_CHECK L2-1): one empowered attack ((1 + repeats) x (1 - less)) per cycle of max(cooldown, cast +
    one attack), the cooldown 2 s + its % of the attack time over Cooldown Recovery (at most 30 s), normal attacks
    between; PoB's own factor read as its percent DPS MORE (probe POE2T1173: x1.020 for 2 repeats at 33% less); a net
    loss isn't pressed (x1)."""
    factor, pob, how = models.barrage_model(speed=1.0, repeats=4, less=45, cooldown_pct=410)
    period = 2 + 4.1  # (t = 1 s; the empowered use 1.2 s: 5% longer for each of 4 repeats)
    assert factor == pytest.approx((5 * 0.55 + (period - 0.7 - 1.2)) / period) and factor > 1
    assert pob == pytest.approx(1 + 5 * 0.55 / 100) and "PoB counts" in how
    slow, _, _ = models.barrage_model(speed=0.1, repeats=4, less=45, cooldown_pct=600)  # (the 30 s cap holds)
    assert slow == pytest.approx(10 * (5 * 0.55 + (30 - 0.7 - 12) / 10) / 30)
    fast, _, _ = models.barrage_model(speed=1.0, repeats=4, less=45, cooldown_pct=410, recovery=2.0)
    assert fast > factor  # (a shorter cooldown: more empowered attacks)
    loss, _, how = models.barrage_model(speed=1.08, repeats=2, less=45, cooldown_pct=410)
    assert loss == 1.0 and "not pressed" in how


def test_olroths_conviction_on_barrage_empowers_more_attacks_a_cooldown():
    """MECHB32 (the manager, from GEM11): Olroth's Conviction (support_empowers_x_additional_other_skills 2) makes each
    Barrage Empower 1 + 2 attacks, each with the repeats; the cycle is max(cooldown, cast + those attacks)."""
    assert models.OLROTH_EMPOWERS == "support_empowers_x_additional_other_skills"
    base, _, _ = models.barrage_model(speed=1.0, repeats=4, less=45, cooldown_pct=410)
    factor, _, how = models.barrage_model(speed=1.0, repeats=4, less=45, cooldown_pct=410, extra=2)
    period = 2 + 4.1  # (3 empowered uses of 1.2 s: 0.7 + 3.6 = 4.3 s, inside the 6.1 s cooldown)
    assert factor == pytest.approx((3 * 5 * 0.55 + (period - 0.7 - 3.6)) / period) and factor > base
    assert "3 empowered attacks" in how and "Olroth" in how
    fast, _, _ = models.barrage_model(speed=0.25, repeats=4, less=45, cooldown_pct=0, extra=2)  # (attacks fill the cycle)
    assert fast == pytest.approx(4 * 3 * 5 * 0.55 / (0.7 + 3 * 4 * 1.2))


def test_eldritch_empowerment_counts_30_percent_more_at_the_share_of_casts_its_es_pays_for():
    """MECHB30 (PATCH_CHECK MB-1): the Lich's "Sacrifice 5% of maximum Energy Shield when you Cast a Spell" / "Spells for
    which this Sacrifice was fully made deal 30% more Damage": the share of the main Spell's casts the ES coming back
    covers (regeneration, recharge between the boss's landed hits past the delay, less what the hits take), x 30%."""
    texts = ["Sacrificing Energy Shield does not interrupt Recharge", "Sacrifice 5% of maximum Energy Shield when you Cast a Spell",
             "Spells for which this Sacrifice was fully made deal 30% more Damage"]
    spark = models.Skill("Spark", group=1, spell=True)
    stats = {"Speed": 2.0, "EnergyShield": 1000.0, "EnergyShieldRegenRecovery": 50.0, "EnergyShieldRecharge": 0.0,
             "EnergyShieldRechargeDelay": 2.0}
    mods, notes = models.eldritch_empowerment_model(texts, stats, spark)
    hits = models.boss_hits.land_share(stats) / models.bosses.benefit_skill_time(stats)
    taken = hits * min(models.boss_hits.type_taken(stats), 1000.0)
    share = min(1.0, max(0.0, 50.0 - taken) / 100.0)
    assert notes[0]["value"] == pytest.approx(30 * share, abs=0.01)
    rich = {**stats, "EnergyShieldRegenRecovery": 10000.0}
    mods, notes = models.eldritch_empowerment_model(texts, rich, spark)
    assert mods[0]["line"] == "1% more Spell Damage" and mods[0]["scale"] == pytest.approx(30.0)
    assert models.eldritch_empowerment_model([], rich, spark) == ([], [])
    bow = models.Skill("Ice Shot", group=1, attack=True)
    assert models.eldritch_empowerment_model(texts, rich, bow)[0] == []
    assert models.eldritch_empowerment_model(texts, {**rich, "EnergyShield": 0}, spark)[0] == []


def test_infernal_legion_ignites_the_boss_for_20_percent_of_10_percent_of_minion_life():
    """MECHB30 (PATCH_CHECK H1-7): "Ignite Enemies within a radius of 1.5 metres as though dealing Base Fire Damage equal
    to 10% of Minion's Maximum Life", an Ignite's base 20% a second, through the boss's Fire resistance; melee minions
    only (ranged ones keep away); only the strongest Ignite counts, so only what it beats the build's own by."""
    added, note = models.infernal_legion_model([("Skeletal Brute Minion", 5000.0)], 30.0, 0.0)
    assert added == pytest.approx(0.2 * 0.1 * 5000 * 0.7) and "MEDIUM" == note["confidence"]
    assert models.infernal_legion_model([("Skeletal Brute Minion", 5000.0)], 30.0, 50.0)[0] == pytest.approx(20.0)
    assert models.infernal_legion_model([("Skeletal Brute Minion", 5000.0)], 30.0, 500.0)[0] == 0.0
    assert models.infernal_legion_model([("Skeletal Frost Mage Minion", 5000.0)], 30.0, 0.0)[0] == 0.0
    assert models.infernal_legion_model([("Skeletal Warrior Minion", 1000.0), ("Skeletal Brute Minion", 4000.0)],
                                        0.0, 0.0)[0] == pytest.approx(0.2 * 0.1 * 4000)


def test_tailwind_stacks_climb_between_the_bosss_hits_and_reset_on_each():
    """MECHB30 (PATCH_CHECK MB-3): one stack a skill use (Gathering Winds) or a crit at most once a second (The Black
    Insignia), all lost at each boss hit that lands or is Blocked; the mean over a gap g: r g / 2 up to 10 stacks, else
    10 - 50 / (r g); handed to PoB as Multiplier:Tailwind."""
    spark = models.Skill("Spark", group=1, spell=True)
    stats = {"Speed": 2.0, "CritChance": 0.0}
    hits = (models.boss_hits.land_share(stats) + models.boss_hits.block_share(stats)) / models.bosses.benefit_skill_time(stats)
    climb = 2.0 / hits
    want = climb / 2 if climb <= 10 else 10 - 50 / climb
    mods, notes = models.tailwind_model(["Gain Tailwind on Skill use", "Lose all Tailwind when Hit"], stats, spark)
    assert notes[0]["value"] == pytest.approx(want, abs=0.01)
    assert mods[0]["name"] == "Multiplier:Tailwind" and mods[0]["type"] == "BASE"
    assert models.tailwind_model([], stats, spark) == ([], [])
    nothing = models.tailwind_model(["Gain Tailwind on Critical Hit, no more than once per second"], stats, spark)
    assert nothing[0] == [] and nothing[1][0]["value"] == 0  # (no crits: no stacks)
    # (MECHB45, MECHC45's note: an OVERCOUNT before) the main skill at its share of the fight, the side presses added
    lines = ["Gain Tailwind on Skill use"]
    half = models.tailwind_model(lines, stats, spark, share=0.5)[1][0]
    climb = 1.0 / hits
    assert half["value"] == pytest.approx(climb / 2 if climb <= 10 else 10 - 50 / climb, abs=0.01)
    assert "50% share" in half["basis"]
    back = models.tailwind_model(lines, stats, spark, share=0.5, others={"Orb of Storms": (1.0, "on presses")})[1][0]
    assert back["value"] == pytest.approx(want, abs=0.01) and "Orb of Storms" in back["basis"]


def test_added_sources_sum_and_eternal_hunt_counts_five_wolves_net_of_its_presses():
    """MECHB20: the added-damage slot sums several sources (Melting Maelstrom's pulses and models.added_input's) for the
    bridge's LedgerAddedDPS; Eternal Hunt adds 5 wolves' hits per cooldown (the user's play experience; 1 / all-7 rows), less the main
    skill's time for the Command's 1 s cast and the wolf's own DPS for its 4 s howl; a net loss is not pressed (0)."""
    fixed = models.added_input("EternalHunt", 12.345)
    scaled = models.added_input("Thorns", 40.0, field="ThornsDPS", factor=0.5)
    assert fixed["fn"] == models.ADDED_FN and fixed["value"] == 1234 and fixed["args"] == {"fixed": 12.345}
    assert scaled["args"] == {"field": "ThornsDPS", "factor": 0.5} and scaled["name"] == "AddedThorns"
    pulse = models.derived("Maelstrom", "maelstrom", 500.0, share=1.0)
    assert models.added_total([fixed, scaled, pulse, models.derived("Harmony", "harmony", 1)]) == pytest.approx(
        12.34 + 40.0 + 5.0)
    dps, mods, notes = models.eternal_hunt_model({"AverageDamage": 3000.0, "Cooldown": 15.0}, 300.0, 60.0)
    # (MECHB24: 5 wolves hit a lone boss per use, the user's play experience, 14 Nov; was 1, an undercount)
    assert dps == pytest.approx(5 * 3000 / 15 - 300 * 1 / 15 - 60 * 4 / 15)
    assert models.added_total(mods) == pytest.approx(dps, abs=0.01) and notes[0]["confidence"] == "LOW"
    assert "all 7" in notes[0]["basis"] and "With 1 wolf" in notes[0]["basis"] and "14 Nov" in notes[0]["basis"]
    assert "without it +0" in notes[0]["play"] and "with 1 wolf" in notes[0]["play"]
    # (a net loss: not pressed (5 x 100 / 15 = 33 < 3000 / 15); no hit read: 0 with a note)
    assert models.eternal_hunt_model({"AverageDamage": 100.0, "Cooldown": 15.0}, 3000.0, 0.0)[:2] == (0.0, [])
    # (a hit one wolf can't pay for but five can: counted now)
    assert models.eternal_hunt_model({"AverageDamage": 100.0, "Cooldown": 15.0}, 200.0, 0.0)[0] == pytest.approx(
        5 * 100 / 15 - 200 / 15)
    none = models.eternal_hunt_model({}, 0.0, 0.0)
    assert none[:2] == (0.0, []) and "no hit" in none[2][0]["basis"]


def test_charm_charges_used_modifiers_change_a_charms_cost_per_use():
    """MECHC19 (COV22): PoB parses "N% increased / reduced Charm Charges used" (CharmChargesUsed) but only shows it in its
    calcs tab, and flasks.charges_per_use read only the charm's own local cost: Zerphi's Genesis's increase was missed
    (an OVERCOUNT), belt affixes', passives' and Ryslatha's Coil's reductions (an undercount). Now a Charm costs its
    charges x (1 + increase / 100); a Flask's cost is unchanged by it."""
    from builder.search.flasks import Charges, charges_per_use, charm_charges_used, uptime

    charm = {"kind": "Charm", "chargesUsed": 20, "duration": 4.0, "gainBase": 0}
    assert charges_per_use(charm, Charges(charm_used_inc=-25)) == pytest.approx(15.0)
    assert charges_per_use(charm, Charges(charm_used_inc=30)) == pytest.approx(26.0)
    assert charges_per_use({**charm, "kind": "Flask"}, Charges(charm_used_inc=-25)) == pytest.approx(20.0)
    # 1 charge/s: a use every 20 s (20% up) at the base cost; every 15 s with 25% reduced (26.7%); every 26 s with 30% more
    assert uptime(charm, Charges(charm=1.0)) == pytest.approx(0.2)
    assert uptime(charm, Charges(charm=1.0, charm_used_inc=-25)) == pytest.approx(4 / 15)
    assert uptime(charm, Charges(charm=1.0, charm_used_inc=30)) == pytest.approx(4 / 26)
    # Cast on Charm Use: the charges actually spent (one use per 4 s at most, each costing 15)
    spent = charm_charges_used([(charm, "Rarity: Magic" + chr(10) + "Charm")], Charges(charm=10.0, charm_used_inc=-25))[0]
    assert spent == pytest.approx(15 / 4)
    assert Charges.from_bridge({"charmChargesUsedInc": -20}).charm_used_inc == -20


def test_the_pinned_uptime_reads_the_builds_pin_duration():
    """MECH66 (AUDIT12 A12-1, an UNDERCOUNT): the Pin's 3 s (KeywordPopups Pinned) x the build's "X% increased Pin
    duration" lines (summed) x Pin III's "30% more duration" (stats["_pin_more"]); before, always 3 s."""
    stats = {"Speed": 2.0, "HitChance": 100, "PinBuildupAvg": 10.0, "PhysicalHitAverage": 100.0}
    base, _ = models.immobilised_share(stats, "Pin")
    assert models.immobilise_duration(stats, "Pin") == pytest.approx(3.0)
    longer = dict(stats, _texts=["20% increased Pin duration", "15% increased Pin duration", "10% reduced Hinder duration"],
                  _pin_more=30)
    assert models.immobilise_duration(longer, "Pin") == pytest.approx(3.0 * 1.35 * 1.3)
    share, how = models.immobilised_share(longer, "Pin")
    assert share > base and "+35% from Pin duration lines" in how and "+30% more from Pin III" in how
    assert models.immobilise_duration(longer, "Freeze") == pytest.approx(4.0)  # (Pin lines don't touch Freeze)


def test_aggravated_bleeding_is_counted_at_the_builds_own_hits_crits_and_bleed_duration():
    """MECH66 (RESEARCH23 #144; the ledger's flat 2 hits/s, 5 s Bleeds and 50% crits before): a Bleed is Aggravated from
    the first aggravating hit after it is inflicted, E[(D - A)+] / D of its time; Deep Wounds' "older than N s" from the
    first Attack hit after N s."""
    import math
    from builder import ledger

    assert models.aggravated_share(5.0, 0.2, None, 2.0) == pytest.approx(1 - (1 - math.exp(-1)) / 1, rel=1e-3)
    assert models.aggravated_share(5.0, 0.0, 4.0, 2.0) == pytest.approx((1 - (1 - math.exp(-2)) / 2) / 5, rel=1e-3)
    assert models.aggravated_share(3.0, 0.0, 4.0, 2.0) == 0.0  # (a 3 s Bleed is never 4 s old)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "BleedDuration": 5.0}
    crit = "20% chance to Aggravate Bleeding on targets you Critically Hit with Attacks"
    assert ledger.translate(crit)[0].raw.get("model") == models.AGGRAVATE_MODEL  # (not the flat-50% entry)
    mods, notes = models.aggravate_model([crit], stats, {"Attack"})
    share = models.aggravated_share(5.0, 2.0 * 0.1 * 0.2, None, 2.0)  # (2 hits/s x 10% crit x 20%)
    assert mods == [models.line(models.AGGRAVATE_LINE, 100 * share)] and notes[0]["value"] == round(share, 3)
    assert share < 0.1  # (the old entry: 3 x 20 / (100 + 3 x 20) = 37.5% more, at half of hits critical)
    deep = "Attack Hits Aggravate any Bleeding on targets which is older than 4 seconds"
    mods, _ = models.aggravate_model([deep], stats, {"Attack"})
    assert mods[0]["scale"] == pytest.approx(100 * models.aggravated_share(5.0, 0.0, 4.0, 2.0), rel=1e-3)
    assert models.aggravate_model([deep], stats, {"Spell"})[0] == []  # (only Attack hits)
    assert models.aggravate_model([deep, "Bleeding you inflict is Aggravated"], stats, {"Attack"})[0] == []


def test_aggravate_on_empowered_attacks_reads_the_builds_empowered_hits():
    """MECH66: "X% chance to Aggravate Bleeding on targets you Hit with Empowered Attacks" at the build's own Empowered
    uses (Assumptions.empowered_uses over every Empowering skill) x hit chance, not a flat 10% of attacks; none: 0."""
    from builder import ledger

    line = "20% chance to Aggravate Bleeding on targets you Hit with Empowered Attacks"
    assert ledger.translate(line)[0].raw.get("model") == models.AGGRAVATE_MODEL
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "BleedDuration": 5.0}
    mods, notes = models.aggravate_model([line], stats, {"Attack"}, empowered=(0.5, "Infernal Cry"))
    assert mods[0]["scale"] == pytest.approx(100 * models.aggravated_share(5.0, 0.5 * 0.2, None, 2.0), rel=1e-3)
    assert "Infernal Cry" in notes[0]["basis"]
    assert models.aggravate_model([line], stats, {"Attack"}, empowered=(0.0, ""))[0] == []


def test_unearth_raises_bone_constructs_from_the_builds_corpses_and_dead_reviving_minions():
    """(MECHB21, AUDIT28 A28-5) PoB counts one Bone Construct fighting nonstop (probe POE2T1081): the count is Unearth's
    corpses per second x the construct's duration, capped at its limit; 0 with no corpses (its spikes only). Its corpses:
    a share of the common supply plus the dead Reviving minions only it can use (the larger of those and Sacrifice's)."""
    summon = {"duration": 20, "limit": 20, "persistent": False}
    unearth = models.Skill("Unearth", group=1, spell=True, corpses=True, summon=summon)

    def count(skills, stats):
        mods, notes = models.corpse_model(skills, [], stats)
        more = next(m for m in mods if m.get("skill") == "Unearth")
        note = next(n for n in notes if n["label"].startswith("Unearth"))
        assert more["scale"] == pytest.approx(100 * (note["value"] - 1), abs=0.01)
        return note["value"], mods, notes

    assert count([unearth], {})[0] == 0  # (no corpses on a lone boss: PoB's one construct taken off)
    assert count([unearth], {models.REVIVING_DEATHS_STAT: (0.5, "x")})[0] == pytest.approx(10.0)  # (no Sacrifice)
    assert count([unearth], {models.REVIVING_DEATHS_STAT: (5.0, "x")})[0] == 20  # (the limit)
    # (with Sacrifice and Detonate Dead: Sacrifice's 0.3 is shared by both users; Unearth adds the other 0.2 deaths)
    detonate = models.Skill("Detonate Dead", group=2, spell=True, corpses=True)
    stats = {models.REVIVING_DEATHS_STAT: (0.5, "x"), models.SACRIFICE_CORPSES_STAT: (0.3, "y")}
    value, mods, _ = count([unearth, detonate, models.Skill("Sacrifice")], stats)
    assert value == pytest.approx((0.15 + 0.2) * 20)
    assert {m["skill"]: m["value"] for m in mods if m.get("key") == "triggerRate"} == {"Detonate Dead": pytest.approx(0.15)}


def test_the_bosss_power_reads_the_builds_power_lines():
    """(MECH67, RESEARCH22 #130) Redblade Banner's and the Abyssal Wasting line's double Power, Gruelling Madness's
    added Power, each only with the boss in your Presence; the Energy, Glory and roar models and PoB's readers take it."""
    stats = {"PresenceRadius": 60, "Speed": 2.0, "HitChance": 100}
    assert models.boss_power([], stats) == (20.0, "")
    assert models.boss_power(["Enemies in your Presence count as having double Power"], stats)[0] == 40
    # (PBEXPORT3) 1.0's wording of the same row (UniqueEnemiesInPresenceMonsterPowerDoubled1, the regenerated overlay)
    assert models.boss_power(["Enemies in your Presence have double Power"], stats)[0] == 40
    # outside the Presence (the fallback 5 m against a 4 m Presence): no change
    assert models.boss_power(["Enemies in your Presence count as having double Power"],
                             dict(stats, PresenceRadius=40))[0] == 20
    wasted = ["Targets affected by Abyssal Wasting in your Presence have double Power"]
    assert models.boss_power(wasted, stats)[0] == 20  # nothing inflicts Abyssal Wasting
    on_hit = wasted + ["Inflict Abyssal Wasting on Hit"]
    assert models.boss_power(on_hit, stats)[0] == 40
    assert models.boss_power(on_hit, dict(stats, Speed=0.1))[0] == pytest.approx(32)  # Wasted 60% of the fight
    assert models.boss_power(on_hit + ["Abyssal Wasting you inflict has Infinite Duration"], dict(stats, Speed=0.1))[0] == 40
    # both doublings: counted once (the lower reading)
    assert models.boss_power(on_hit + ["Enemies in your Presence count as having double Power"], stats)[0] == 40
    madness = ["Enemies in your Presence have additional Power equal to their Gruelling Madness",
               "Hits with this Weapon inflict 3 Gruelling Madness"]
    assert models.boss_power(madness, stats, attack=True)[0] == 30
    assert models.boss_power(madness, stats, attack=False)[0] == 20
    assert models.boss_power(madness, dict(stats, Speed=0.2), attack=True)[0] == 23
    assert models.boss_power(madness[:1] + ["Enemies in your Presence gain 1 Gruelling Madness each second"], stats)[0] == 30
    assert models.power_mods(20) == []
    assert {m["name"]: m["value"] for m in models.power_mods(40)} == {"WarcryPower": 20, "Multiplier:EnemyPower": 20}
    # the Energy model at the doubled Power
    hit = dict(stats, Speed=1.0)
    base = models.energy_gain("Thundergod's Wrath", hit, "Main")[0]
    assert models.energy_gain("Thundergod's Wrath", dict(hit, _boss_power=(40.0, "x")), "Main")[0] == pytest.approx(2 * base)
    # Glory: per-Power events scale, Spear of Solaris' flat Ignite / Shock Glory doesn't
    assert models.power_of({"_boss_power": (40.0, "")}) == 40
    assert models.power_of({**stats, "_texts": ["Enemies in your Presence count as having double Power"]}) == 40
    skill = Skill(name="Ferocious Roar", level_stats={"bear_warcry_gain_X_centirage_per_enemy_power": 200})
    assert models.roar_rage(skill, 40) == 2 * models.roar_rage(skill)
    assert models.roar_empowered(40) == 5 and models.roar_empowered() == 2


def test_thorns_model_counts_retaliation_at_the_melee_share_and_the_main_skills_melee_procs():
    """(MECHB22) Thorns hits on the boss, which no PoB DPS counts (probe POE2T1087): Retaliation at the boss's landed
    hits x its melee share (all hits with the Crown's line), plus the chance on melee hit and the melee-crit line on a
    Melee Attack main skill, each at PoB's Thorns hit."""
    from builder.search import bosses

    rate = {"PhysicalHitAverage": 80.0, "PhysicalCritAverage": 160.0, "CritChance": 25.0}
    assert models.thorns_hit(rate) == pytest.approx(80 * 0.75 + 160 * 0.25)
    assert models.thorns_hit({"FireHitAverage": 10.0, "ColdHitAverage": 5.0}) == pytest.approx(15.0)
    assert models.thorns_model({}, [], {}, None) == (0.0, [])
    stats = {"_boss": "Arbiter of Ash", "Speed": 2.0, "HitChance": 90.0, "CritChance": 20.0, "EvadeChance": 0.0,
             "EffectiveBlockChance": 0.0, "enemySkillTime": 0.5}
    landed = boss_hits.land_share(stats) / bosses.benefit_skill_time(stats)
    hit = {"PhysicalHitAverage": 100.0}
    dps, notes = models.thorns_model(hit, [], stats, None)
    assert dps == pytest.approx(100 * landed * 4 / 34) and dps > 0 and notes[0]["confidence"] == "LOW"
    assert "Retaliation" in notes[0]["basis"] and "+0 DPS" in notes[0]["play"]
    melee = Skill("Boneshatter", group=1, attack=True, melee=True)
    lines = ["20% chance to deal your Thorns Damage to Enemies you Hit with Melee Attacks",
             "Deal your Thorns damage to enemies you Critically Hit with Melee Attacks"]
    dps2, _ = models.thorns_model(hit, lines, stats, melee)
    assert dps2 == pytest.approx(100 * (landed * 4 / 34 + 0.2 * 1.8 + 1.8 * 0.2))
    # a spell or a non-melee attack gets no melee procs; a triggered melee skill isn't the hits counted either
    for other in (Skill("Spark", group=1, spell=True), Skill("Lightning Arrow", group=1, attack=True),
                  Skill("Boneshatter", group=1, attack=True, melee=True, triggered=True)):
        assert models.thorns_model(hit, lines, stats, other)[0] == pytest.approx(dps)
    # the worst-case preset's lower melee bound is 0 (Zarokh): no Retaliation, unless Thorns retaliates against all hits
    worst = {**stats, "_boss": models.THORNS_WORST}
    assert models.thorns_model(hit, [], worst, None)[0] == 0.0
    every = boss_hits.land_share(worst) / bosses.benefit_skill_time(worst)
    assert models.thorns_model(hit, ["Thorns can Retaliate against all Hits"], worst, None)[0] == pytest.approx(100 * every)
    # legacy and not-yet-modelled sources are named as undercounts, not counted
    note = models.thorns_model(hit, ["Deal your Thorns Damage to Enemies you Stun with Melee Attacks"], stats, melee)[1][0]
    assert "legacy Prized Pain" in note["basis"]
    # MECHB29 (the user, 14 Nov: "Yes, blocked hits count"): Blocked hits Retaliate too, evaded ones don't
    blocking = {**stats, "EffectiveBlockChance": 50.0}
    assert boss_hits.land_share(blocking) < boss_hits.land_share(stats)
    assert models.thorns_model(hit, [], blocking, None)[0] == pytest.approx(dps)
    assert boss_hits.block_share(blocking) > 0 and "Blocked" in models.thorns_model(hit, [], blocking, None)[1][0]["basis"]
    evading = {**stats, "EvadeChance": 50.0}
    assert models.thorns_model(hit, [], evading, None)[0] < dps


def test_barbs_counts_n_supported_hits_per_retaliation_and_takes_pobs_flat_entry_out():
    """(MECHB23, probe POE2T1094) PoB scores Barbs' hidden Thorns skill at Speed 1 in Full DPS (an OVERCOUNT: 0 on the
    worst case, where nothing Retaliates); thorns_model scales that entry to 0 and counts min(Retaliations x N, the
    supported skill's hits) x (2 for Barbs III) at PoB's Barbs hit, on a non-triggered Melee Attack (MECHB24: the main
    skill's or another group's)."""
    from builder.search import bosses

    stats = {"_boss": "Arbiter of Ash", "Speed": 2.0, "HitChance": 90.0, "CritChance": 20.0, "EvadeChance": 0.0,
             "EffectiveBlockChance": 0.0, "enemySkillTime": 0.5}
    retaliations = boss_hits.land_share(stats) / bosses.benefit_skill_time(stats) * 4 / 34
    hit, barb = {"PhysicalHitAverage": 100.0}, {"PhysicalHitAverage": 120.0}
    melee = Skill("Boneshatter", group=1, attack=True, melee=True)
    base = models.thorns_model(hit, [], stats, melee)[0]
    for name, count, times in (("Barbs I", 4, 1), ("Barbs II", 6, 1), ("Barbs III", 1, 2)):
        dps, notes = models.thorns_model(hit, [], stats, melee, [(name, barb, True)])
        assert dps == pytest.approx(base + min(retaliations * count, 1.8) * times * 120)
        assert notes[0]["full_dps"] == {name: 0.0} and "A32-11" in notes[0]["basis"]  # (the hit count: AUDIT32 A32-11)
        assert "once per Retaliation" not in notes[0]["basis"]
    # capped by the main skill's own hits
    slow = {**stats, "Speed": 0.1}
    dps = models.thorns_model(hit, [], slow, melee, [("Barbs II", barb, True)])[0]
    assert dps == pytest.approx(models.thorns_model(hit, [], slow, melee)[0] + min(retaliations * 6, 0.09) * 120)
    # not on the main skill, or a main skill that isn't a non-triggered Melee Attack: 0, PoB's entry still out
    for main, on_main in ((melee, False), (Skill("Spark", group=1, spell=True), True),
                          (Skill("Boneshatter", group=1, attack=True, melee=True, triggered=True), True)):
        dps, notes = models.thorns_model(hit, [], stats, main, [("Barbs I", barb, on_main)])
        assert dps == pytest.approx(models.thorns_model(hit, [], stats, main)[0])
        assert notes[0]["full_dps"] == {"Barbs I": 0.0} and "isn't a non-triggered Melee Attack" in notes[0]["basis"]
    # (MECHB24) on another group's non-triggered Melee Attack: at that skill's own hits a second; a spell there: 0
    side = {"skill": "Mace Strike", "hits": 0.2, "melee_attack": True, "basis": "its group's use rate x hit chance"}
    dps, notes = models.thorns_model(hit, [], stats, melee, [("Barbs I", barb, False, side)])
    assert dps == pytest.approx(base + min(retaliations * 4, 0.2) * 120) and "Mace Strike's hits" in notes[0]["basis"]
    spell = {**side, "skill": "Spark", "melee_attack": False}
    dps, notes = models.thorns_model(hit, [], stats, melee, [("Barbs I", barb, False, spell)])
    assert dps == pytest.approx(base) and "Spark isn't" in notes[0]["basis"]
    # Quill Burst can't hit the boss that triggered it: 0, PoB's flat entry out
    dps, notes = models.thorns_model(hit, [], stats, melee, [("Quill Burst", barb, True)])
    assert dps == pytest.approx(base) and notes[0]["full_dps"] == {"Quill Burst": 0.0}
    # the worst case: no Retaliation, so no Barbs, and PoB's flat entry is gone too
    worst = {**stats, "_boss": models.THORNS_WORST}
    dps, notes = models.thorns_model(hit, [], worst, melee, [("Barbs I", barb, True)])
    assert dps == 0.0 and notes[0]["full_dps"] == {"Barbs I": 0.0}


def test_toll_of_agony_retaliates_against_the_bosss_non_melee_hits_at_200_tribute(monkeypatch):
    """(MECHB23) "25% chance for Thorns to Retaliate against Non-Melee Hits if you have at least 200 Tribute": the
    chance x the non-melee share (1 - the melee share's upper bound) of the landed hits, at PoB's Tribute >= 200 only;
    nothing more with "Thorns can Retaliate against all Hits"; 0 for a boss whose melee share isn't read."""
    from builder.search import bosses

    stats = {"_boss": "Arbiter of Ash", "Speed": 2.0, "HitChance": 90.0, "EvadeChance": 0.0,
             "EffectiveBlockChance": 0.0, "enemySkillTime": 0.5, "Tribute": 250}
    landed = boss_hits.land_share(stats) / bosses.benefit_skill_time(stats)
    low, high = models.THORNS_MELEE_SHARE["Arbiter of Ash"]
    hit, line = {"PhysicalHitAverage": 100.0}, ["25% chance for Thorns to Retaliate against Non-Melee Hits if you have at least 200 Tribute"]
    dps, notes = models.thorns_model(hit, line, stats, None)
    assert dps == pytest.approx(100 * landed * (low + 0.25 * (1 - high))) and "Toll of Agony" in notes[0]["basis"]
    assert models.thorns_model(hit, line, {**stats, "Tribute": 150}, None)[0] == pytest.approx(100 * landed * low)
    crown = line + ["Thorns can Retaliate against all Hits"]
    assert models.thorns_model(hit, crown, stats, None)[0] == pytest.approx(100 * landed)
    unread = {**stats, "_boss": "The Bodach"}
    monkeypatch.delitem(models.THORNS_MELEE_SHARE, "The Bodach")  # (PARSE20: read now; an unread preset simulated)
    assert models.thorns_model(hit, line, unread, None)[0] == 0.0


def test_cadiro_diamond_arrows_crit_one_arrow_in_six_and_the_other_kinds_add_nothing_on_a_boss(monkeypatch):
    """(MECHB22; COV20) PoB doesn't read Cadiro's Gambit's line: its Diamond Arrows (1 in 6, always a Critical Hit) count
    as the crit average on that share; Crescendo / Splinter / Covetous add nothing on a lone boss, Blunt is named."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10: 0.5's always-crit Diamond Arrows; 1.0.0 line 388 makes them Lucky)
    line = "Each Arrow fired is a Crescendo, Splinter, Reversing, Diamond, Covetous, or Blunt Arrow"
    bow = Skill("Lightning Arrow", group=1, attack=True)
    stats = {"MainHand.PhysicalHitAverage": 60.0, "MainHand.LightningHitAverage": 40.0,
             "MainHand.PhysicalCritAverage": 120.0, "MainHand.LightningCritAverage": 80.0, "CritChance": 20.0}
    mods, notes = models.cadiro_model([line], stats, bow, {"Attack", "Projectile"}, {"Bow"})
    average = 100 * 0.8 + 200 * 0.2
    factor = 5 / 6 + (1 / 6) * 200 / average
    assert [m["scale"] for m in mods] == [pytest.approx(100 * (factor - 1), abs=0.01)]
    assert notes[0]["confidence"] == "LOW" and "Crescendo" in notes[0]["basis"] and "Blunt" in notes[0]["basis"]
    # top-level averages win over MainHand's when PoB gives them
    top = {**stats, "PhysicalHitAverage": 100.0, "PhysicalCritAverage": 300.0}
    assert models.cadiro_model([line], top, bow, {"Attack", "Projectile"}, {"Bow"})[0][0]["scale"] == pytest.approx(
        100 * (5 / 6 + (1 / 6) * 300 / (100 * 0.8 + 300 * 0.2) - 1), abs=0.01)
    # not a bow projectile attack, or no Cadiro's line: nothing
    assert models.cadiro_model([line], stats, Skill("Spark", spell=True), {"Spell", "Projectile"}, set()) == ([], [])
    assert models.cadiro_model([line], stats, bow, {"Attack", "Projectile"}, {"Crossbow"}) == ([], [])
    assert models.cadiro_model([], stats, bow, {"Attack", "Projectile"}, {"Bow"}) == ([], [])
    # with the Reversing Arrows' return line, the shares add: 1 + d + r, not (1 + d)(1 + r)
    d = 100 * (factor - 1)
    shared = models.cadiro_model([line], stats, bow, {"Attack", "Projectile"}, {"Bow"}, returned=10.0)[0][0]["scale"]
    assert (1 + shared / 100) * 1.10 == pytest.approx(1 + d / 100 + 0.10, abs=1e-4)
    # no crit average above the average: a note, no line
    mods, notes = models.cadiro_model([line], {"MainHand.PhysicalHitAverage": 50.0}, bow, {"Attack", "Projectile"}, {"Bow"})
    assert mods == [] and notes[0]["value"] == 0


def test_runefathers_challenge_raises_the_bosss_power_at_the_builds_own_uptime():
    """(MECH68; the user's catch) Runefather's Challenge: +5 Power while the boss is Challenged, from the main skill's
    shield hits or from raising the shield with the boss within 6 m, added after any doubling (the lower reading)."""
    stats = {"PresenceRadius": 60, "Speed": 2.0, "HitChance": 100}
    off_hand = ["Off-hand Hits inflict Runefather's Challenge"]
    raised = ["Inflicts Runefather's Challenge on enemies 6 metres in front of you when raised, no more than once "
              "every 2 seconds"]
    assert models.boss_power(off_hand, stats, main="Shield Charge")[0] == 25
    assert models.boss_power(off_hand, dict(stats, Speed=0.05), main="Shield Charge")[0] == pytest.approx(22.5)
    assert models.boss_power(off_hand, stats, main="Lightning Arrow")[0] == 20  # no shield hits: not Challenged
    assert models.boss_power(off_hand, dict(stats, _main_name="Resonating Shield"))[0] == 25
    assert models.boss_power(raised, stats, distance=50, main="Lightning Arrow")[0] == 25  # 5 m: within 6 m
    assert models.boss_power(raised, stats, distance=100, main="Lightning Arrow")[0] == 20  # 10 m: beyond it
    doubled = ["Enemies in your Presence count as having double Power"]
    power, basis = models.boss_power(doubled + raised, stats)
    assert power == 45 and "Runefather's Challenge" in basis and "LOW" in basis
    assert {m["name"]: m["value"] for m in models.power_mods(25)} == {"WarcryPower": 5, "Multiplier:EnemyPower": 5}
    # AUDIT31 A31-5: Raise Shield's Shield Bash after a block is an off-hand Hit (one blocked telegraphed hit every
    # PARRY_EVERY s), with the boss close; not when it's far, nor without a shield granting Raise Shield
    granted = off_hand + ["Grants Skill: Raise Shield"]
    assert models.boss_power(granted, stats, distance=15, main="Lightning Arrow")[0] == 25
    assert models.boss_power(granted, stats, distance=50, main="Lightning Arrow")[0] == 20
    assert models.boss_power(off_hand, stats, distance=15, main="Lightning Arrow")[0] == 20
    # MECHB34 (R26-63): the bash reaches 2.2 m (0.8 m unarmed + Raise Shield's 1.4 m) plus Melee Strike Range lines
    assert models.boss_power(granted, stats, distance=21, main="Lightning Arrow")[0] == 25
    assert models.boss_power(granted, stats, distance=25, main="Lightning Arrow")[0] == 20
    longer = granted + ["+0.4 metres to Melee Strike Range while Holding a Shield"]
    assert models.boss_power(longer, stats, distance=25, main="Lightning Arrow")[0] == 25
    assert models.shield_bash_reach(granted + ["+0.3 metres to Melee Strike Range while Unarmed"]) == 22


def test_living_bomb_as_the_main_skill_explodes_once_per_seed_from_the_builds_other_damage():
    """MECHC22 (COV26 section 2): PoB counts a Living Bomb explosion every cast; in the game the one seed explodes once
    the boss is dealt 200% of its Ailment Threshold by the build's other damage within its 15 s (a seed that runs out
    doesn't explode: MECHC26, Q-C1), so PoB's casts are cut to one per 1/Speed + wait."""
    from builder.search.assumptions import LIVING_BOMB_FLOOR, living_bomb_main_speed

    alone = {"EnemyAilmentThreshold": 1000, "FullDPS": 0, "TotalDPS": 535.9, "TotalDotDPS": 0}
    share, how = living_bomb_main_speed(alone, 1.667)
    assert share == LIVING_BOMB_FLOOR and "doesn't explode" in how  # no other damage: no explosion (0 in effect)
    slow = {**alone, "FullDPS": 535.9 + 100}  # 2,000 damage at 100 DPS: 20 s, past the seed's 15 s
    assert living_bomb_main_speed(slow, 1.667)[0] == LIVING_BOMB_FLOOR
    fed = {**alone, "FullDPS": 535.9 + 5000}  # other skills 5,000 DPS: 2,000 damage in 0.4 s
    assert living_bomb_main_speed(fed, 1.667)[0] == pytest.approx(1 / (1 + 1.667 * 0.4))
    # its own Ignite from the last explosion feeds the next seed; damage computed outside PoB too
    dot = {**alone, "FullDPS": 535.9 + 1000, "TotalDotDPS": 1000}
    assert living_bomb_main_speed(dot, 1.667, added=1000)[0] == pytest.approx(1 / (1 + 1.667 * 1.0))
    assert living_bomb_main_speed({**alone, "EnemyAilmentThreshold": 0}, 1.667)[0] == 1.0




def test_brambles_are_scaled_to_three_a_slam_capped_by_their_cooldown():
    """MECHB24: PoB scores Brambleslam's Brambles at its own Speed (1.4 a second, probe POE2T1097) whatever the slams'
    rate; brambles_model scales its Full DPS entry to 3 Brambles a slam (create_X_briar_thorns_on_slam), capped at one
    per its 0.15 s cooldown."""
    note = models.brambles_model("Earthquake", 1.05, "the main skill's Speed", {"speed": 1.4, "cooldown": 0.15})[0]
    assert note["full_dps"] == {"Brambles": pytest.approx(3 * 1.05 / 1.4, abs=1e-4)} and note["confidence"] == "LOW"
    assert note["value"] == pytest.approx(3.15) and "R26-61" in note["basis"] and "without it" in note["play"]
    fast = models.brambles_model("Earthquake", 4.0, "x", {"speed": 1.4, "cooldown": 0.15})[0]
    assert fast["value"] == pytest.approx(1 / 0.15, abs=1e-3) and "cooldown" in fast["basis"]
    assert models.brambles_model("Earthquake", 1.0, "x", {"speed": 0.0})[0]["full_dps"] == {"Brambles": 0.0}


def test_fireflower_burns_you_per_ignite_at_the_main_skills_ignite_rate():
    """(MECHB25, COV28) "Take 100 Fire Damage when you Ignite an Enemy": 100 x the main skill's Ignites per second (hits
    x Ignite chance, crits weighted); none without the line or without Ignites."""
    text = ["Take 100 Fire Damage when you Ignite an Enemy"]
    stats = {"Speed": 4.0, "HitChance": 90.0, "CritChance": 25.0, "IgniteChanceOnHit": 20.0, "IgniteChanceOnCrit": 60.0}
    taken, ignites, notes = models.ignite_self_damage(text, stats)
    assert ignites == pytest.approx(3.6 * (0.2 * 0.75 + 0.6 * 0.25)) and taken == pytest.approx(100 * ignites)
    assert notes and "Fire damage per second" in notes[0]["value"]
    assert models.ignite_self_damage([], stats) == (0.0, 0.0, [])
    none, rate, notes = models.ignite_self_damage(text, {**stats, "IgniteChanceOnHit": 0, "IgniteChanceOnCrit": 0})
    assert none == 0 and rate == 0 and "doesn't Ignite" in notes[0]["play"]


def test_fiery_reclamation_gets_pobs_corpse_explosion_settings_and_the_corpse_rate(monkeypatch):
    """MECHB26: Fiery Reclamation (corpse_explosion_monster_life_permillage_fire 60, game files) gets explodeCorpse, 6% of
    the corpse's Life and Fire; its rate stays corpse_model's (0 on a lone boss). The 0.5 rules' 6%
    (R10 MECHBC1: 1.0's 10%, test_r10_mechbc1)."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    reclaim = Skill("Fiery Reclamation", group=1, triggered=True, corpses=True)
    mods, notes = models.corpse_model([reclaim], [], {})
    data = {m["key"]: m["value"] for m in mods if m.get("skill") == "Fiery Reclamation"}
    assert data["explodeCorpse"] is True and data["corpseExplosionLifeMultiplier"] == 0.06
    assert data["corpseExplosionDamageType"] == "Fire" and data["triggerRate"] == 0
    assert models.corpse_explosion_mods([Skill("Spark")]) == []


def test_orb_of_storms_leaves_a_remnant_per_orb_at_the_builds_own_orb_rate():
    """MECHC25 (the manager, 14 Nov 18:54, from MECHB28; CLAUDE.md's no-flat-rates rule): each Orb of Storms leaves a
    Lightning Infusion Remnant when its bolts run out or it expires. Before, a flat one per 12 s. Now MECH-B's side-Orb
    rate when press_model exposes it (build.orb_presses), else the Orb's own cycle: PoB's Duration plus its cast time."""
    from builder.search.assumptions import ORB_PRESSES, REMNANT_SOURCES, orb_remnants

    assert REMNANT_SOURCES["Orb of Storms"][0] == 0.0  # no flat rate left in the table

    class Build:
        def __init__(self, duration):
            self.duration = duration

        def call(self, method, **kw):
            assert method == "useRates" and kw["indices"] == [3]
            return {"rates": [{"index": 3, "duration": self.duration, "castTime": 0.6}]}

    skill = {"name": "Orb of Storms", "group": 3}
    rate, how = orb_remnants(Build(12.0), skill)
    assert rate == pytest.approx(1 / 12.6) and "timer bolts only" in how
    assert orb_remnants(Build(18.0), skill)[0] == pytest.approx(1 / 18.6)  # its duration modifiers count
    assert orb_remnants(Build(0.0), skill)[0] == 0.0
    fed = Build(12.0)
    setattr(fed, ORB_PRESSES, {"Orb of Storms": (0.23, "orb_cycle: Spark cast near it")})
    rate, how = orb_remnants(fed, skill)
    # (MECHC69, A41-33: the boss walking off the Orb lengthens its life, orb_stay; the boss standing still a row)
    assert rate < 0.23 and "orb_cycle" in how and "the boss standing still 0.230" in how


def test_the_boss_resists_leech_at_its_monster_levels_share_under_pobs_rate_cap():
    """MECHC26 (PATCH_CHECK H2-1, an OVERCOUNT before): DefaultMonsterStats.LeechResistance (0 to level 30, 9,316
    permyriad at 82, the same for every rarity) cuts each hit's leech; PoB's maximum leech rate still holds."""
    from builder.search import recovery

    assert recovery.leech_resistance(30) == 0.0 and recovery.leech_resistance(31) == pytest.approx(0.0248)
    assert recovery.leech_resistance(82) == pytest.approx(0.9316) and recovery.leech_resistance(200) == 0.9861
    assert len(recovery.MONSTER_LEECH_RESISTANCE) == 100
    # uncapped: 4 instances x 50/s = 200/s plus 20/s instant, cap 500: everything x (1 - r)
    stats = {"LifeLeechRate": 220.0, "LifeLeechInstantRate": 20.0, "LifeLeechInstances": 4.0,
             "LifeLeechInstanceRate": 50.0, "MaxLifeLeechRate": 500.0, "LifeRecoveryRateMod": 1.0}
    assert recovery.leech_resisted(stats, 0.9)["Life"] == pytest.approx(220 * 0.9)
    # capped: 40 x 50 = 2,000/s held to 500/s; at 50% resistance 1,000/s, still over the cap: nothing lost but the instant
    capped = {**stats, "LifeLeechInstances": 40.0, "LifeLeechRate": 520.0}
    assert recovery.leech_resisted(capped, 0.5)["Life"] == pytest.approx(10.0)
    # PoB's rate not that sum (Immortal Ambition): the rate itself scales
    odd = {**stats, "LifeLeechRate": 100.0}
    assert recovery.leech_resisted(odd, 0.5)["Life"] == pytest.approx(50.0)
    assert recovery.leech_resisted({"LifeLeechRate": 0}, 0.9) == {} and recovery.leech_resisted(stats, 0.0) == {}
    income = recovery.Income()
    notes = recovery.leech_income(income, stats, 82)
    assert income.rates["LifeLeechResisted"] == pytest.approx(-220 * 0.9316) and income.pool("Life") == 0.0
    assert notes and "93.2%" in notes[0]["value"] and "MEDIUM" in notes[0]["confidence"]
    from builder.search import objective
    assert "LifeLeechResisted" in objective.ADDED_RECOVERY["Life"]  # (the floors take it off)


def test_quipolatls_thesis_gives_a_glory_skill_half_its_glory_on_each_mark_activation(monkeypatch):
    """MECHC26 (PATCH_CHECK H3-4, an UNDERCOUNT before: labelled not counted): "A random Skill that requires Glory
    generates 50% of its maximum Glory when your Marks Activate" (SoulCoreStats 50; 0.5.0: was 15%), at the build's own
    Mark Activations (mark_activations), shared among the build's Glory skills."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: 0.5's banners; 1.0's in test_r10_mechc2)
    spark = models.Skill("Spark", group=1, spell=True)
    mark = models.Skill("Sniper's Mark", group=2, cast_time=0.5, cooldown=6.0)
    banner = models.Skill("War Banner", group=3)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "LightningHitAverage": 1000}
    line = ["A random Skill that requires Glory generates 50% of its maximum Glory when your Marks Activate"]
    assert models.glory_lines(line)["mark"] == 0.5 and not models.glory_lines(line)["unread"]
    assert models.glory_uses(["War Banner"], stats, spark, [spark, mark, banner], [])[0] == 0  # a spell: no attack hits
    activations = models.mark_activations(mark, [spark, mark, banner], stats)[0]
    uses, how = models.glory_uses(["War Banner"], stats, spark, [spark, mark, banner], line)
    assert activations > 0 and uses > 0 and "Mark Activations" in how and "no other Glory cap" in how  # (MECHD28's tag)
    assert f"+{activations * 0.5 * 200:.2f}/s" in how  # 50% of War Banner's 200 Glory per Activation
    hammer = models.Skill("Hammer of the Gods", group=4)
    shared = models.glory_uses(["War Banner"], stats, spark, [spark, mark, banner, hammer], line)[1]
    assert f"+{activations * 0.5 * 200 / 2:.2f}/s" in shared and "1 in 2" in shared  # the random pick: half each
    assert models.glory_uses(["War Banner"], stats, spark, [spark, banner], line)[0] == 0  # no Mark: nothing


def test_red_and_blue_flames_of_chayula_leech_on_collection_under_the_leech_cap(monkeypatch):
    """MECHC26 (PATCH_CHECK H1-9, an UNDERCOUNT before: PoB only displays it): a Red Flame leeches 20% of maximum Life
    (a Blue one Mana) when collected, x Remnant effect; a third of the flames each colour unless a Choice notable sets
    it; held under PoB's maximum leech rate less the hit leech the build keeps. (MECHC84: that cap is PoE1's, R78-5;
    recovery.R78_LEECH off here, the one-instance reading in test_mechc84_leech_r78.)"""
    from builder.search import recovery

    monkeypatch.setattr(recovery, "R78_LEECH", False)

    stats = {"Life": 1000.0, "Mana": 500.0, "MaxLifeLeechRate": 250.0, "MaxManaLeechRate": 125.0, "LifeLeechRate": 0.0}
    gain = {"FlameLife": 20, "FlameMana": 20}
    income = recovery.Income()
    recovery.flame_income(income, stats, 0.82645, gain, [], "one per 1.21 s")
    assert income.rates["LifeFlameLeechRecovery"] == pytest.approx(0.82645 / 3 * 0.2 * 1000)
    assert income.rates["ManaFlameLeechRecovery"] == pytest.approx(0.82645 / 3 * 0.2 * 500)
    assert "UNVERIFIED" in income.parts[0]
    red = recovery.Income()
    recovery.flame_income(red, stats, 0.82645, gain, ["All Flames of Chayula that you manifest are Red"], "x")
    assert red.rates["LifeFlameLeechRecovery"] == pytest.approx(0.82645 * 0.2 * 1000) and red.rates["ManaFlameLeechRecovery"] == 0
    capped = recovery.Income()
    capped.rates["LifeLeechResisted"] = -50.0  # 150/s hit leech in PoB, 100/s kept: 150/s of room under 250/s
    recovery.flame_income(capped, {**stats, "LifeLeechRate": 150.0}, 0.82645, gain,
                          ["All Flames of Chayula that you manifest are Red"], "x")
    assert capped.rates["LifeFlameLeechRecovery"] == pytest.approx(150.0) and "leech cap" in capped.parts[0]
    purple = recovery.Income()
    recovery.flame_income(purple, stats, 0.82645, gain, ["All Flames of Chayula that you manifest are Purple"], "x")
    assert purple.pool("Life") == 0 and purple.pool("Mana") == 0


def test_purple_flame_stacks_come_from_the_flames_the_build_collects():
    """MECHC26 (PATCH_CHECK G1-1; NOTES2's R3): each stack lasts 8 s, at most 10: min(10, 8 s x Purple Flames a second)."""
    from builder.search.assumptions import purple_stacks

    assert purple_stacks(0.0) == 0.0
    assert purple_stacks(0.82645 / 3) == pytest.approx(8 * 0.82645 / 3)  # a third of the flames: 2.2 (PoB's default 10)
    assert purple_stacks(0.82645) == pytest.approx(8 / 1.21, rel=1e-3)  # Choice of Power: every flame, 6.6
    assert purple_stacks(100.0) == 10.0

def test_zenith_counts_the_share_of_the_fight_above_ninety_percent_mana():
    """MECHC26 (PATCH_CHECK MC-3): from the build's pool, cost per cast and regeneration; 0 when it spends what it
    regenerates, 1 when a cast never takes it below 90%."""
    from builder.search.assumptions import zenith_share

    base = {"Mana": 1000.0, "ManaCost": 50.0, "Speed": 2.0, "ManaRegenRecovery": 200.0, "ManaPerSecondCost": 100.0}
    assert zenith_share(base)[0] == 1.0  # 50 per cast, under the top 100
    big = {**base, "ManaCost": 150.0, "ManaPerSecondCost": 300.0, "ManaRegenRecovery": 400.0}
    assert zenith_share(big)[0] == pytest.approx(1 - (150 - 100) / 400 * 2.0)  # below 90% for 0.125 s of each 0.5 s
    assert zenith_share({**base, "ManaRegenRecovery": 90.0})[0] == 0.0  # spends more than it regenerates
    assert zenith_share({**base, "ManaCost": 0.0, "ManaPerSecondCost": 0.0})[0] == 1.0


def test_low_and_missing_runic_ward_shares_come_from_what_spends_the_ward():
    """MECHC26 (NOTES3 DEAD-1 / DEAD-2, for COV-A's rune lines): 0 when nothing spends it; 1 when it spends what it
    recovers; otherwise below full spent / recovered of the time, Low (35% or less) while a spend leaves it there."""
    from builder.search.assumptions import ward_low_shares

    assert ward_low_shares({}, 1000.0)[:2] == (0.0, 0.0)
    assert ward_low_shares({"WardRecoveryPerSecond": 50.0, "_share": 1.0}, 1000.0)[:2] == (0.0, 0.0)
    small = {"Explosion": (1.0, 1.0, 100.0), "WardRecoveryPerSecond": 400.0, "_share": 1.0}
    low, missing, how = ward_low_shares(small, 1000.0)
    assert missing == pytest.approx(0.25) and low == 0.0  # 100 a spend never takes 1,000 under 350
    big = {"Explosion": (0.5, 0.5, 900.0), "WardRecoveryPerSecond": 1000.0, "_share": 1.0}
    low, missing, _ = ward_low_shares(big, 1000.0)
    assert missing == pytest.approx(0.45) and low == pytest.approx(0.5 * (900 - 650) / 1000)
    starved = {"Explosion": (2.0, 1.0, 100.0), "WardRecoveryPerSecond": 100.0, "_share": 0.5}
    assert ward_low_shares(starved, 1000.0)[:2] == (1.0, 1.0)


def test_untether_explodes_as_the_builds_damage_fills_its_seeds():
    """MECHB32 (the manager 09:04, from COV32 / COV34): Untether's seed explodes once the boss has been dealt 100% of its
    Ailment Threshold, up to 5 seeds at once, 6 s each (a seed that runs out doesn't explode); the earlier seeds'
    explosions count toward the later ones: E = min(casts, seeds x feed / (need - seeds x hit))."""
    assert models.UNTETHER_DEFAULTS == (100.0, 5.0, 6.0)
    rate, how = models.untether_rate(1000, 100, 50)
    assert rate == 0.0 and "none" in how  # (10 s of other damage for a 6 s seed)
    rate, how = models.untether_rate(1000, 200, 50)
    assert rate == pytest.approx(5 * 200 / (1000 - 250)) and "5 seeds at once" in how
    rate, how = models.untether_rate(1000, 200, 50, casts=1.0)
    assert rate == 1.0 and "cast rate" in how
    assert models.untether_rate(1000, 200, 0)[0] == pytest.approx(1.0)  # (no explosion damage: 5 x 200 / 1000)
    assert models.untether_rate(1000, 200, 300, casts=2.0)[0] == 2.0  # (explosions alone refill the seeds)
    assert models.untether_rate(1000, 200, 300)[0] == 0.0  # (and no cast rate read: not counted)
    assert models.untether_rate(0, 200, 50)[0] == 0.0


def test_mantra_of_destruction_and_unleash_count_their_empowered_uses():
    """MECHB32: PoB counts 0 for both; each is pressed when ready in its own cycle. Mantra of Destruction: the main
    Strike's N = Combo / (Combo a hit x hit chance) attacks, then Mantra's cast; k of them Empowered (1, or 3 with
    Olroth's Conviction). Unleash: barrage_model's cycle with a 1 s + p% of the main Spell's cast time cooldown, each
    Empowered cast 1 + r hits taking 5% longer per Repeat; below x1 not pressed."""
    time, share, how = models.mantra_cycle(2.0, 1.0, 8, 1, 1, 0.5)
    assert time == pytest.approx(4 / 4.5) and share == pytest.approx(1 / 8) and "8.0 main attacks" in how
    assert models.mantra_cycle(2.0, 0.5, 8, 2, 3, 0.5)[1] == pytest.approx(3 / 8)  # (8 attacks at 2 a hit, half hit)
    assert models.mantra_cycle(2.0, 1.0, 2, 1, 3, 0.5)[1] == 1.0  # (more Empowered than attacks a cycle: all)
    assert models.mantra_cycle(0.0, 1.0, 8, 1, 1, 0.5)[1] == 0.0
    factor, how = models.unleash_factor(1.0 / 0.7, 2, 1010)  # (Spark, 0.7 s casts; cooldown 1 + 7.07 s)
    period = 1 + 10.1 * 0.7
    assert factor == pytest.approx(0.7 * (3 + (period - 0.75 - 0.77) / 0.7) / period) and factor > 1
    more, _ = models.unleash_factor(1.0 / 0.7, 2, 1010, empowers=3)
    assert more == pytest.approx(0.7 * (9 + (period - 0.75 - 3 * 0.77) / 0.7) / period) and more > factor
    assert models.unleash_factor(1.0 / 0.7, 0.1, 0)[0] == 1.0  # (its cast costs more than one tenth of a Repeat gives)
    assert models.unleash_factor(0.0, 2, 1010)[0] == 1.0


def test_ice_tipped_arrows_empowers_its_attacks_in_its_own_cycle():
    """MECHB32: PoB counts 0. Pressed each time it's ready: period = max(cooldown, cast + k attacks), k = 4 (+2 with
    Olroth's Conviction); the main attack keeps (period - cast) / period of its time, k of its attacks a period are
    Empowered."""
    time, share, per_second, how = models.ice_tipped_cycle(2.0, 4, 12.0)
    assert time == pytest.approx(11.3 / 12) and per_second == pytest.approx(4 / 12)
    assert share == pytest.approx((4 / 12) / (11.3 / 12 * 2.0)) and "every 12.00 s" in how
    time, share, per_second, _ = models.ice_tipped_cycle(0.25, 6, 12.0)  # (6 slow attacks fill more than the cooldown)
    assert per_second == pytest.approx(6 / 24.7) and share == pytest.approx(1.0)
    assert models.ice_tipped_cycle(0.0, 4, 12.0)[1] == 0.0


def test_hazards_on_the_boss_per_use_come_from_the_field_and_the_boss_footprint():
    """MECHB33 (the manager 15 Nov 20:28, Q1): PoB counts one hazard hit a use; Spearfield makes 1 spear per 0.2 m of
    its radius (at most 70) and Conductive Runes 10 in an 80 degree cone of 8.5 m (x the area's radius share). The boss
    sets off those under its footprint: at least PoB's one, at most the use's count. Escalating Mayhem reads the same."""
    spear = Skill("Spearfield", group=1, attack=True)
    r = 1.5  # (a big boss, given; the scored preset's own radius is below)
    count, how = models.hazards_on_boss(spear, {"AreaOfEffectRadius": 60}, r)  # 30 spears, 90 degrees, 6 m
    assert count == pytest.approx(30 * math.pi * r ** 2 / (math.pi / 4 * 36)) and "30 made a use" in how
    assert models.hazards_on_boss(spear, {"AreaOfEffectRadius": 60}, radius=1.0)[0] == pytest.approx(30 / 9)
    assert models.hazards_on_boss(spear, {"AreaOfEffectRadius": 90}, r)[0] < count  # more area spreads them thinner
    assert models.hazards_on_boss(spear, {"AreaOfEffectRadius": 40}, radius=3.0)[0] == 20  # capped at the use's count
    assert models.hazards_on_boss(spear, {"AreaOfEffectRadius": 2000}, radius=0.01)[0] == 1.0  # at least one
    assert models.hazards_on_boss(spear, {})[0] == 1.0  # no radius read: PoB's one
    runes = Skill("Conductive Runes", group=1, attack=True)
    assert models.hazards_on_boss(runes, {"AreaOfEffectMod": 1.0}, r)[0] == pytest.approx(
        10 * math.pi * (r + 0.5) ** 2 / (math.radians(80) / 2 * 8.5 ** 2))
    assert models.hazards_on_boss(Skill("Ice Shards", group=1, attack=True), {"AreaOfEffectRadius": 25})[0] == 1.0
    big = {"AreaOfEffectRadius": 60, "_boss": "Atziri, the Fell Serpent"}  # (1.0 m: 30 / 9 spears a use)
    count = models.hazards_on_boss(spear, big)[0]
    assert count == pytest.approx(30 / 9)
    mods, notes = models.hazard_count_model(spear, big)
    # (MISSING3, A67-595: more hits a use, each its own size, so one Ignite or Bleed doesn't grow with them)
    assert [(m["name"], m["type"], m["skill"]) for m in mods] == [("DPS", "MORE", "Spearfield")]
    assert mods[0]["value"] == pytest.approx(100 * (count - 1), abs=0.01)
    assert models.hits_per_use_of(mods, None, "Spearfield") == pytest.approx(30 / 9)
    assert "without it" in notes[0]["play"] and notes[0]["confidence"].startswith("LOW")
    assert models.hazard_count_model(Skill("Spark", group=1, spell=True), {}) == ([], [])
    texts = ["10% increased Damage for each Hazard triggered Recently, up to 50%"]
    mods, notes = models.escalating_mayhem_model(texts, {"Speed": 0.2, **big}, spear, {})
    assert mods[0]["scale"] == pytest.approx(min(50.0, 10 * 0.2 * count * 4), abs=1e-3)


def test_the_boss_hit_radius_comes_from_each_preset_and_the_default_takes_the_smallest():
    """MECHB35 (RESEARCH28 R28-1, the manager 16 Nov 00:55; an OVERCOUNT): MonsterVarieties ObjectSize / 10 per preset,
    0.3 m for the worst-case default (was 1.5 m for every boss): Spearfield L20 (34 spears, 6.9 m) sets off 1 a use
    with zero trigger reach, ~2.3 with its 0.6 m secondary radius as reach (a row); Conductive Runes 1; Salvo's chance
    per projectile at 5 m ~1.9%. ObjectSize x Model Size only as the upper row."""
    from builder.search import bosses
    assert bosses.hit_radius()[0] == 0.3 and bosses.hit_radius(reading="upper")[0] == 0.3
    assert bosses.hit_radius({"_boss": "Arbiter of Ash"})[0] == 0.4
    assert bosses.hit_radius({"_boss": "Arbiter of Ash"}, "upper")[0] == pytest.approx(0.52)
    assert bosses.HIT_RADIUS["Atziri, the Fell Serpent"] == 1.0 and bosses.LARGEST_RADIUS == "Atziri, the Fell Serpent"
    assert set(bosses.HIT_RADIUS) == set(bosses.PRESETS)
    spear = Skill("Spearfield", group=1, attack=True)
    l20 = {"AreaOfEffectRadius": 69}
    assert models.hazards_on_boss(spear, l20)[0] == 1.0
    assert models.hazards_on_boss(spear, l20, reach=0.6)[0] == pytest.approx(
        34 * math.pi * 0.9 ** 2 / (math.pi / 4 * 6.9 ** 2))  # 2.31
    mods, notes = models.hazard_count_model(spear, l20)
    assert mods == [] and "within 0.6 m" in notes[0]["basis"] and "1 m boss" in notes[0]["basis"]
    runes = Skill("Conductive Runes", group=1, attack=True)
    assert models.hazards_on_boss(runes, {"AreaOfEffectMod": 1.0})[0] == 1.0
    assert models.salvo_hit_chance(5.0) == pytest.approx(math.asin(0.06) / math.pi)


def test_companion_limit_is_one_unless_a_raiser_line_allows_more_of_different_types():
    """MECHB33 (RESEARCH26 R26-11; the user via the manager 21:50): one Companion by default; "You can have two
    Companions of different types" (Trusted Kinship, Yriel's Fostering) 2; "... any number ..." (Sylvan's Effigy) all,
    one per type. The main skill's group first, then by Full DPS share."""
    assert models.companion_limit([])[0] == 1.0
    assert models.companion_limit(["You can have two Companions of different types"])[0] == 2.0
    both = ["You can have two Companions of different types"] * 2
    assert models.companion_limit(both)[0] == 2.0  # (Kinship + Yriel's: 2, not 3, UNVERIFIED)
    assert models.companion_limit(["You can have any number of Companions of different types"])[0] == math.inf
    rows = [(1, "Wolf Pack", 50.0, False), (2, "Summon Infernal Hound", 80.0, False), (3, "Companion: Bear", 20.0, True)]
    assert models.companion_plan(rows, 1.0) == ([3], [2, 1])  # (the main skill's group kept first)
    assert models.companion_plan(rows, 2.0) == ([3, 2], [1])
    same = [(1, "Companion: Bear", 50.0, False), (2, "Companion: Bear", 80.0, False)]
    assert models.companion_plan(same, math.inf) == ([2], [1])  # (one per type)
    mods, notes = models.companion_per_type_model(["8% increased Damage per each different Companion in your Presence"], 2)
    assert mods == [models.line("1% increased Damage", 16.0)] and notes[0]["confidence"] == "MEDIUM"
    assert models.companion_per_type_model(["8% increased Damage"], 2) == ([], [])


def test_zarokhs_revolt_breaks_every_seal_gained_in_its_cooldown_each_cast():
    """MECHB33 (probe POE2T3234): PoB's Seal bonus for Spark (0.7 s, SealCooldown 0.35 s, CastRate 1.4286) is 1 +
    round(1 / 0.35 / (1.4286 x 1.1) x 0.8, 2) = 2.45 hits a cast; one cast per 10.03 s cooldown breaks all 5 Seals:
    1 + 5 x 0.8 = 5."""
    spark = Skill("Spark", group=1, spell=True)
    stats = {"SealCooldown": 0.35, "SealMax": 5, "Cooldown": 10.032, "CastRate": 1.4285714}
    mods, notes = models.zarokh_model(spark, ["Zarokh's Revolt"], stats)
    assert mods == [models.with_hits_per_use(models.raw_mod("DPS", "MORE", (5 / 2.45 - 1) * 100, skill="Spark"), 6)]
    assert "wait for Max Seals" in notes[0]["play"]
    short = {**stats, "Cooldown": 1.05}  # (a cooldown shorter than 5 Seals' fill: 3 Seals)
    assert models.zarokh_model(spark, ["Zarokh's Revolt"], short)[0][0]["value"] == pytest.approx(
        ((1 + 3 * 0.8) / 2.45 - 1) * 100, abs=0.01)
    assert models.zarokh_model(spark, [], stats) == ([], [])


def test_freeze_buildup_during_the_consume_immunity_is_lost(monkeypatch):
    """MECH81 (RESEARCH26 R26-30 (c), an OVERCOUNT before): after a consumed Freeze / Electrocute the boss is immune for
    1 s (KeywordPopups Consume); buildup during that second is taken as lost (ASSUMED, the lower reading), so the refill
    starts after it: one every last + 1 s + refill, not last + max(1 s, refill). The kept reading stays in the text."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: one Consume ends it under 0.5; tests/test_mech146.py the 1.0)
    from builder.search import models as m

    freeze = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 50}
    fill = m.hits_per_second(freeze) * 0.5 * m.ailment_scale(freeze, "Freeze")
    last = min(m.immobilise_duration(freeze, "Freeze"), 1 / m.hits_per_second(freeze))
    times, window = m.AILMENT_REPEAT["Freeze"]
    share, how = m.immobilised_share({**freeze, "_consumes": {"Freeze": "X"}}, "Freeze")
    lost = last / (last + m.CONSUME_IMMUNE + m.repeat_every(1 / fill, times, window - last - m.CONSUME_IMMUNE))
    kept = last / (last + max(m.CONSUME_IMMUNE, m.repeat_every(1 / fill, times, window - last)))
    assert share == pytest.approx(lost) and share < kept
    assert "taken as lost" in how and f"{kept:.0%}" in how
    # a skill beside the main one consuming it: the same rule
    side, side_how = m.immobilised_share({**freeze, "_side_consumes": {"Freeze": (0.5, "Icestorm", "MEDIUM")}}, "Freeze")
    every = (1 - math.exp(-0.5 * 4.0)) / 0.5
    assert side == pytest.approx(every / (every + 1 + m.repeat_every(1 / fill, times, window - every - 1)))
    assert "taken as lost" in side_how


def test_critical_weakness_stacks_come_from_the_builds_own_sources(monkeypatch):
    """MECH81 (PATCH_CHECK K3-1, an UNDERCOUNT before: nothing set PoB's box and PoB doesn't parse most source lines):
    stacks held = min(20, stacks a second x their seconds), each source at the build's own rate."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: these pin the 0.5 rules; tests/test_mech146.py the 1.0)
    from builder.search import models as m

    spell = m.Skill(name="Spark", spell=True)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PresenceRadius": 40}
    # a unique focus: 3 a spell crit x 1 crit/s x 4 s = 12
    stacks, how = m.critical_weakness_stacks(["Critical Hits with Spells apply 3 Stacks of Critical Weakness"],
                                             [spell], stats, spell, 2.0)
    assert stacks == pytest.approx(12.0) and "spell crit" in how
    # an attack doesn't feed it
    attack = m.Skill(name="Rolling Slam", attack=True)
    assert m.critical_weakness_stacks(["Critical Hits with Spells apply 3 Stacks of Critical Weakness"],
                                      [attack], stats, attack, 2.0)[0] == 0.0
    # the Presence helmet: 15 stacks inside a 4 m Presence, none when the boss stands 6 m away
    presence = ["Every second, inflicts Critical Weakness on enemies in your Presence for 15 seconds"]
    assert m.critical_weakness_stacks(presence, [spell], stats, spell, 2.0)[0] == 15.0
    assert m.critical_weakness_stacks(presence, [spell], stats, spell, 6.0)[0] == 0.0
    # capped at 20 together
    both = presence + ["Critical Hits with Spells apply 3 Stacks of Critical Weakness"]
    assert m.critical_weakness_stacks(both, [spell], stats, spell, 2.0)[0] == 20.0
    # Parry: 10 a parry every PARRY_EVERY s, only with a Parry skill
    parry = ["Parrying applies 10 Stacks of Critical Weakness"]
    assert m.critical_weakness_stacks(parry, [attack], stats, attack, 2.0)[0] == 0.0
    with_parry = m.critical_weakness_stacks(parry, [attack, m.Skill(name="Parry")], stats, attack, 2.0)[0]
    assert with_parry == pytest.approx(10 / m.PARRY_EVERY * 4)
    # warcries at the build's rate
    cry = ["Warcries inflict 3 Critical Weakness on Enemies"]
    assert m.critical_weakness_stacks(cry, [attack], stats, attack, 2.0, (0.25, "x"))[0] == pytest.approx(3.0)
    # the mods: +0.5% base crit a stack; nothing without a source line
    mods, notes = m.critical_weakness_mods((12.0, "x"))
    assert mods[0]["name"] == "SelfCritChance" and mods[0].get("enemy") and mods[0]["value"] == pytest.approx(6.0) and notes
    assert m.critical_weakness_mods((0.0, "")) == ([], [])
    assert m.critical_weakness_stacks(["Grants Onslaught"], [spell], stats, spell, 2.0) == (0.0, "")


def test_flammability_stacks_raise_the_ignite_chance_and_the_main_skills_ignite():
    """MECH81 (MECH80's step 5, an UNDERCOUNT before): a hit's Ignite chance is all the live Flammability on the boss
    (KeywordPopups Ignite / Flammability: instances stack, 8 s each), not that hit's alone as PoB takes it."""
    from builder.search import conditions as c
    from builder.search import models as m

    # 2 hits/s at 5% a hit: 5% + 8 s x 2 x 5% = 85% a hit; Ignited ~100% vs PoB's 2 x 5% x 4 s = 40%
    eff, live = c.stacked_ignite_chance(0.05, 2.0)
    assert eff == pytest.approx(0.85) and live == pytest.approx(0.8)
    stats = {"Speed": 2.0, "HitChance": 100, "IgniteChancePerHit": 5, "IgniteDuration": 4, "IgniteStackPotential": 0.4}
    assert c.ailment_uptime(stats, "Ignite") > 0.99
    scale, how = c.flammability_ignite_scale(stats)
    assert scale == pytest.approx((1 - 0.15 ** 8) / 0.4) and "Flammability stacks" in how
    # PoB already at 100%: no change; a consumed Ignite keeps the per-hit chance (consuming clears Flammability)
    assert c.flammability_ignite_scale({**stats, "IgniteStackPotential": 3.0}) == (1.0, "")
    assert c.flammability_ignite_scale({**stats, "_consumes": {"Ignite": "x"}}) == (1.0, "")
    # the mods: more Ignite Magnitude on the main skill
    mods, notes = m.flammability_mods("Fireball", (2.5, "x"))
    assert mods[0]["line"] == m.COMPOUND_LINE and mods[0]["scale"] == pytest.approx(150.0) and notes
    assert m.flammability_mods("Fireball", (1.0, "")) == ([], [])


def test_turtle_charm_takes_the_lower_of_its_two_readings():
    """MECHC32 (RESEARCH27 R27-5; the manager, 15 Nov 23:30): Turtle Charm's "Maximum Block chance is 75%" beside
    "+/-N% to maximum Block chance": PoB's OVERRIDE ignores the adders; "75 + adders, capped at 90" is the other reading;
    the lower is the headline, on PoB as one OVERRIDE (Resonating Shield's lowered to it, not a second)."""
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions, turtle_charm_readings

    turtle = "Maximum Block chance is 75%"
    assert turtle_charm_readings(["+5% to maximum Block chance"]) is None
    minus = turtle_charm_readings([turtle, "-15% to maximum Block chance", "+3% to maximum Block chance"])
    assert minus["override"] == 75 and minus["added"] == 63 and minus["headline"] == 63
    plus = turtle_charm_readings([turtle, "+10% to maximum Block chance", "+8% to maximum Block chance"])
    assert plus["added"] == 90 and plus["headline"] == 75  # (capped at 90; the override is the lower)
    saffell = turtle_charm_readings([turtle, "-15% to maximum Block chance",
                                     "Modifiers to Maximum Block Chance instead apply to Maximum Resistances"])
    assert saffell["headline"] == 75  # (the adders go to resistances)
    a = Assumptions(SimpleNamespace(call=None))
    mods, notes = a.turtle_charm([turtle, "-15% to maximum Block chance"], [])
    assert mods == [models.raw_mod("BlockChanceMax", "OVERRIDE", 60, tag="TurtleCharm")]
    assert "60% (the lower reading); 75% in the other" in notes[0]["value"] and "UNVERIFIED" in notes[0]["confidence"]
    raised = [models.raw_mod("BlockChanceMax", "OVERRIDE", 80, tag="RaisedShield")]
    assert a.turtle_charm([turtle, "-15% to maximum Block chance"], raised)[0] == [] and raised[0]["value"] == 60
    mods, notes = a.turtle_charm([turtle, "+10% to maximum Block chance"], [])
    assert mods == [] and "UNDERCOUNT" in notes[0]["basis"]
    assert a.turtle_charm([turtle], []) == ([], [])  # (no adder: nothing to show)
    cond = a.turtle_charm([turtle, "+5% to maximum Block chance if you've Blocked with a raised Shield Recently"], [])
    assert cond[0] == [] and "not counted in either" in cond[1][0]["basis"]


def test_stalking_panther_doubles_its_slots_once_beside_the_uniques_doubling():
    """MECHC32 (RESEARCH27 R27-4 (3)): PoB multiplies Stalking Panther's slot doubling with "Evasion Rating is doubled if
    you have not been Hit Recently" (x4 on helmet, gloves and boots); the headline doubles once (x2): 50% less on those
    slots while not Hit Recently."""
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    call = lambda name, **kw: {"EvasionOnHelmet": 300, "EvasionOnBoots": 200, "EvasionOnGloves": 100}
    a = Assumptions(SimpleNamespace(call=call))
    panther = "Evasion Rating from Equipped Helmet, Gloves and Boots is doubled"
    unique = "Evasion Rating is doubled if you have not been Hit Recently"
    mods, notes = a.evasion_doublings([panther, unique])
    # (MECHD26, RESEARCH102 R102-1, MEDIUM: two scopes, so PoB's x4 is the headline; the x2 a row)
    assert mods == [] and "x4 while not Hit Recently" in notes[0]["value"] and "x2 in the row" in notes[0]["value"]
    assert "600" in notes[0]["basis"]
    assert a.evasion_doublings([panther]) == ([], []) and a.evasion_doublings([unique]) == ([], [])


def test_offering_spikes_keep_pobs_uptime_labelled_by_placement():
    """MECHB35 (RESEARCH26 R26-38, ASSUMED): no death rate for a spike is known, so the uptime stays PoB's; Pain
    Offering's note names the overcount next to melee minions; one note per Offering, none without one."""
    skills = [Skill("Pain Offering", group=2, spell=True), Skill("Soul Offering", group=3, spell=True),
              Skill("Spark", group=1, spell=True)]
    notes = models.offering_placement_notes(skills)
    assert [n["label"].split(":")[0] for n in notes] == ["Pain Offering", "Soul Offering"]
    assert "OVERCOUNT" in notes[0]["basis"] and notes[0]["confidence"] == "LOW" and "play" in notes[0]
    assert models.offering_placement_notes([Skill("Spark", group=1, spell=True)]) == []


def test_frost_darts_counts_its_chunks_on_a_chilled_boss_and_its_explosions_on_infused_casts():
    """MECHB35: one cast = dart + chilled x 2 x q x chunk + infused x (explosion + 3 x q x chunk), against the scored
    set; q from the boss's radius (0.3 m: ~48%)."""
    sets = [{"label": "Projectile", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Explosion", "TotalDPS": 300.0, "Speed": 1.0},
            {"label": "Ice Chunk", "TotalDPS": 50.0, "Speed": 1.0}]
    q = models.frost_chunk_chance(0.3)
    assert q == pytest.approx(0.483, abs=0.01)
    assert models.frost_chunk_chance(1.0) > models.frost_chunk_chance(0.3)
    mods, notes = models.frost_darts_model("Frost Darts", "Projectile", sets, 3, 0.5, "x", 0.25, "y", 0.3)
    each = 100 + 0.5 * 2 * q * 50 + 0.25 * (300 + 3 * q * 50)
    # (MECHB44: all darts hit a lone target, the user's in-game test, 20 Nov: the cast is 3 x the per-dart sum)
    assert mods == [models.raw_mod("DPS", "MORE", 100 * (3 * each / 100 - 1), "Frost Darts")]
    assert notes[0]["confidence"] == "LOW" and "all 3 darts" in notes[0]["basis"] and "HIGH" in notes[0]["basis"]
    assert "if all" not in notes[0]["basis"]  # (the 1-dart reading and its row dropped)
    # the Explosion scored on every cast with no Infusion and no Chill: the darts alone (an overcount fixed)
    mods, _ = models.frost_darts_model("Frost Darts", "Explosion", sets, 3, 0.0, "x", 0.0, "y", 0.3)
    assert mods == [models.raw_mod("DPS", "MORE", 100 * (300 / 300 - 1), "Frost Darts")]
    assert models.frost_darts_model("Spark", "Projectile", sets, 3, 1, "", 1, "", 0.3) == ([], [])


def test_a_side_untether_fills_from_the_other_pressed_skills_at_their_pressed_rates():
    """MECHB35 (MECHB33's open undercount): the feed adds every Full DPS entry press_model scaled, at its scale, less
    the main skill's and Untether's own; unpressed entries (minions) stay out."""
    entries = [{"name": "Spark", "dps": 1000.0}, {"name": "Frost Bomb", "dps": 400.0, "count": 1},
               {"name": "Best Ignite DPS", "source": "Frost Bomb", "dps": 100.0}, {"name": "Untether", "dps": 50.0},
               {"name": "Raging Spirit", "dps": 300.0}]
    scales = {"Spark": 0.9, "Frost Bomb": 0.25, "Best Ignite DPS from Frost Bomb": 0.5, "Untether": 0.1}
    total, how = models.untether_side_feed(entries, scales, "Spark")
    assert total == pytest.approx(400 * 0.25 + 100 * 0.5) and "Frost Bomb" in how and "Raging" not in how
    assert models.untether_side_feed(entries, {}, "Spark") == (0.0, "")


def test_mantra_fed_by_another_skills_strikes_is_pressed_only_where_the_trade_pays():
    """MECHB35: N = 8 / (1 x 1) builder Strikes at 2/s (4 s) + a 1 s cast = 5 s a cycle; one Empowered attack at +69%
    of a 1 s attack is 0.69 s of damage: a loss, not pressed; with 10 Empowered attacks of 1 s, 6.9 s > 5 s: pressed
    back to back, the main attack keeping 10 / (10 + 5) of its time."""
    time, share, how = models.mantra_fed_cycle(1.0, 69, 1, 8, 1.0, 1.0, 2.0, "Tempest Flurry", 1.0)
    assert (time, share) == (1.0, 0.0) and "not pressed" in how
    time, share, how = models.mantra_fed_cycle(1.0, 69, 10, 8, 1.0, 1.0, 2.0, "Tempest Flurry", 1.0)
    assert time == pytest.approx(10 / 15) and share == 1.0 and "back to back" in how
    assert models.mantra_fed_cycle(1.0, 69, 1, 8, 1.0, 1.0, 0.0, "", 1.0)[:2] == (1.0, 0.0)


def test_a_main_heat_spender_gets_its_bonus_on_the_share_of_uses_a_pressed_rapid_shot_feeds(monkeypatch):
    """MECHB35 (GEM15's item): Cluster Grenade at 1 use/s needs 15 Heat a use; a pressed Rapid Shot at 6 attacks/s makes
    6 Heat/s: 40% of uses gain 50% as Fire (20%); none without Rapid Shot; Incendiary Shot's 100% more Ignite Magnitude."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    grenade = Skill("Cluster Grenade", group=1, attack=True)
    mods, notes = models.heat_consumed_model(grenade, {"Speed": 1.0}, 6.0, "Rapid Shot 6/s")
    assert mods == [models.line("Gain 1% of Damage as Extra Fire Damage", 20.0, skill="Cluster Grenade")]
    assert notes[0]["value"] == "40% of uses" and "Press Rapid Shot" in notes[0]["play"]
    mods, notes = models.heat_consumed_model(grenade, {"Speed": 1.0}, 0.0, "")
    assert mods == [] and "no Rapid Shot" in notes[0]["basis"]
    shot = Skill("Incendiary Shot", group=1, attack=True)
    mods, _ = models.heat_consumed_model(shot, {"Speed": 0.2}, 6.0, "x")
    assert mods == [models.line("1% more Ignite Magnitude", 100.0, skill="Incendiary Shot")]
    assert models.heat_consumed_model(Skill("Spark", group=1, spell=True), {"Speed": 1.0}, 6.0, "") == ([], [])



def test_guiding_palms_shrines_are_a_labelled_zero():
    """MECHB36 (RESEARCH26 R26-39 (b)): PoB has no shrine skill, so each Guided Shrine is a labelled 0 note (the Meteoric
    one is modelled since MECHB74: guided_meteor_model)."""
    notes = models.guided_shrine_notes(["Grants effect of Guided Tempest Shrine", "+20 to Intelligence"])
    assert len(notes) == 1 and notes[0]["value"] == 0 and "2 bolts a second" in notes[0]["basis"]
    assert models.guided_shrine_notes(["Grants effect of Guided Meteoric Shrine"]) == []
    assert "ASSUMED" in models.guided_shrine_notes(["Grants effect of Guided Freezing Shrine"])[0]["basis"]
    assert models.guided_shrine_notes(["Grants effect of Meteoric Shrine"]) == []


def test_buffs_on_you_expire_slower_stretches_lunar_blessing_sanguine_tide_mana_tempests_linger_and_sprint_guard(monkeypatch):
    """MECHC36 (RESEARCH29; MECHC35's next step): "Buffs on you expire N% slower" slows the timer of Buff-category buffs
    on you, x 1 / (1 - S): Lunar Blessing's whole length (wolf_lunar_blessing), Sanguine Tide's 5 s, Mana Tempest's linger
    after the storm (taken as the buff's timer) and the sprint row's Guard; the bridge's DERIVED args carry it too."""
    from builder.search import conditions, recovery

    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: Sanguine Tides' 0.5 node; 1.0 reworked it)
    expiry = conditions.buff_expiry(["Buffs on you expire 20% slower"])  # x1.25
    assert expiry[0] == pytest.approx(1.25)
    slow = {"_buff_expiry": expiry}
    lunar = models.Skill("Lunar Blessing", cooldown=22.0, cooldown_recovery=1.0,
                         level_stats={"base_skill_effect_duration": 5000, "skill_lunar_blessing_extend_buff_by_X_ms_per_rage": 200})
    up, why, _ = models.lunar_blessing_uptime(lunar, {"MaximumRage": 30, **slow})
    assert up == pytest.approx(11 * 1.25 / 22) and "x1.250" in why
    assert models.lunar_blessing_uptime(lunar, {"MaximumRage": 30})[0] == pytest.approx(11 / 22)  # without it
    fn, args = models.UPTIME_INPUTS["lunar_blessing"](lunar, slow)
    assert fn == "lunarBlessing" and args == pytest.approx({"duration": 6.25, "perRage": 0.25, "cooldown": 22.0})
    assert models.UPTIME_INPUTS["lunar_blessing"](lunar)[1]["duration"] == 5.0
    tempest = models.Skill("Mana Tempest", level_stats={"mana_tempest_mana_cost_%_to_add_to_cost_per_second": 30})
    mana = {"Mana": 2000, "ManaRegenRecovery": 120, "ManaPerSecondCost": 100, "LifePerSecondCost": 100}
    up_t, why_t, _ = models.mana_tempest_uptime(tempest, {**mana, **slow})
    assert up_t == pytest.approx((33.333 + 2.5) / 133.333, rel=1e-3) and "MEDIUM-LOW" in why_t
    assert models.UPTIME_INPUTS["mana_tempest"](tempest, slow)[1]["linger"] == pytest.approx(2.5)
    passive = models.Inputs(flags={"SanguineTides"})
    mods, notes = models.sanguine_model(passive, {"Life": 2000, "LifePerSecondCost": 100, **slow})  # 5% of Life/s
    assert effective(mods)[0][1] == pytest.approx(12.5 * 1.25) and "6.25 s" in notes[0]["basis"]
    assert [m for m in mods if m.get("fn") == "sanguine"][0]["args"]["perPercent"] == pytest.approx(2.5 * 1.25)
    guard = ("When you stop Sprinting, gain Guard equal to 4% of maximum Life per second spent Sprinting, up to a maximum "
             "of 20%, for 4 seconds")
    row = recovery.sprint_row([guard], {"MovementSpeedMod": 1.4, **slow}, "Xesht, We That Are One")
    assert "for 5 s after each sprint" in row["basis"] and "50% of the fight" in row["basis"]
    assert "for 4 s after each sprint" in recovery.sprint_row([guard], {"MovementSpeedMod": 1.4}, "Xesht, We That Are One")["basis"]


def test_an_items_triggered_skill_gets_its_rate_from_the_build():
    """MECHB36: Choir of the Storm's Lightning Bolt on the main skill's crits (cap one per 0.5 s), Brutus' Lead
    Sprinkler's Molten Shower at 5% per 25 Strength of the main attack's hits (cap one per 0.25 s); groups in Full DPS."""
    main = Skill("Lightning Arrow", group=1, attack=True)
    bolt = Skill("Lightning Bolt", group=5, spell=True, triggered=True)
    stats = {"Speed": 4.0, "HitChance": 100, "CritChance": 25, "Str": 110}
    mods, notes, groups = models.item_trigger_model(["Trigger Lightning Bolt Skill on Critical Hit"], stats, [main, bolt], main)
    rate = next(m for m in mods if m["key"] == "triggerRate")["value"]
    # (MECHR67 D74: this Lightning Bolt stores 5 uses, act_int.lua UniqueBreachLightningBoltPlayer; before, one: 4 / 5)
    # 1 crit a second against 2 recharges a second: nearly every one triggers
    assert rate == pytest.approx(1.0, rel=1e-3) and groups == {5}
    stats["CritChance"] = 75  # 3 crits a second: the 0.5 s Cooldown's 2 a second (one stored use gave 1.71)
    mods, notes, _ = models.item_trigger_model(["Trigger Lightning Bolt Skill on Critical Hit"], stats, [main, bolt], main)
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(2.0, rel=0.01)
    assert "Cooldown" in notes[0]["basis"]
    shower = Skill("Molten Shower", group=6, attack=True, triggered=True)
    line = "Hits with this Weapon have 5% chance to Trigger Molten Shower per 25 Strength"
    mods, notes, groups = models.item_trigger_model([line], stats, [main, shower], main)  # 4 x 25 = 100 Str: 20%
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == pytest.approx(4.0 * 0.20) and groups == {6}
    spell_main = Skill("Spark", group=1, spell=True)
    mods, notes, groups = models.item_trigger_model([line], stats, [spell_main, shower], spell_main)
    assert next(m for m in mods if m["key"] == "triggerRate")["value"] == 0 and groups == set()
    assert models.item_trigger_model(["+10 to Strength"], stats, [main, bolt], main) == ([], [], set())


def test_spell_cascades_side_areas_hit_a_boss_inside_their_reach():
    """MECHB36 (RESEARCH29; the user, 17 Nov): side areas of radius R x sqrt(0.8) centred one main radius R away cover a
    boss of radius r on the target while 0.106 R <= r: 3 hits a cast; otherwise the centre only."""
    main = Skill("Comet", group=1, spell=True, support_stats={models.CASCADES_PER_SIDE: 1})
    mods, notes = models.spell_cascade_model(main, {"AreaOfEffectRadius": 25}, 0.3, "a 0.3 m boss")  # 2.5 m: reach 0.26
    assert mods[0]["value"] == pytest.approx(200) and notes[0]["value"] == "x3" and "edge to edge" in notes[0]["basis"]
    mods, notes = models.spell_cascade_model(main, {"AreaOfEffectRadius": 40}, 0.3, "a 0.3 m boss")  # 4 m: reach 0.42
    assert mods == [] and notes[0]["value"] == "x1"
    assert models.spell_cascade_model(main, {"AreaOfEffectRadius": 40}, 1.0, "a 1 m boss")[1][0]["value"] == "x3"
    assert models.spell_cascade_model(Skill("Comet", group=1, spell=True), {"AreaOfEffectRadius": 25}, 0.3, "") == ([], [])
    assert "Catha's Brilliance" in models.INFERNAL_LEGION


def test_a_trigger_with_a_cooldown_waits_for_the_next_use_past_it():
    """MECHB37: uses / (ceil(cooldown x uses) + 1 / chance - 1); no Cooldown: uses x chance."""
    assert models.cooldown_trigger_rate(4, 1.0, 0.5) == pytest.approx(2.0)
    assert models.cooldown_trigger_rate(4, 0.25, 0.5) == pytest.approx(0.8)
    assert models.cooldown_trigger_rate(4, 0.2, 0.0) == pytest.approx(0.8)
    assert models.cooldown_trigger_rate(0, 0.5, 1.0) == 0.0 and models.cooldown_trigger_rate(2, 0.0, 1.0) == 0.0


def test_dusk_vigils_embers_fire_only_in_a_pause_that_pays():
    """MECHB37: each spell cast adds an Ember and resets the wait; the pause is taken only if the Embers beat casting."""
    line = "Trigger Ember Fusillade Skill on casting a Spell"
    main = Skill("Spark", group=1, spell=True)
    ember = Skill("Ember Fusillade", group=3, spell=True,
                  level_stats={models.EMBER_CAP_STAT: 6, models.EMBER_MORE_STAT: 5})
    stats = {"Speed": 1.4286}
    # the probe POE2T3315's numbers: Spark 272 DPS, an Ember 24.7, 1.32 s: casting nonstop wins
    mods, notes, groups, keep = models.dusk_vigil_model([line], stats, [main, ember], main, 272.3, 24.7, 1.32)
    assert groups == set() and keep == 1.0 and notes[0]["value"] == "0"
    assert next(m for m in mods if m.get("key") == "triggerRate")["value"] == 0
    # a strong Ember: 6 casts then the pause; the main skill x (6 / 1.4286) / (6 / 1.4286 + 1.32)
    mods, notes, groups, keep = models.dusk_vigil_model([line], stats, [main, ember], main, 100.0, 200.0, 1.32)
    cycle = 6 / 1.4286 + 1.32
    assert groups == {3} and keep == pytest.approx((6 / 1.4286) / cycle)
    assert next(m for m in mods if m.get("key") == "triggerRate")["value"] == pytest.approx(6 * 1.125 / cycle, rel=1e-3)
    less = next(m for m in mods if m.get("name") == "DPS")
    assert less["value"] == pytest.approx(100 * (keep - 1), rel=1e-3) and less["tag"] == models.DUSK_TAG
    attack = Skill("Bow Shot", group=1, attack=True)
    assert models.dusk_vigil_model([line], stats, [attack, ember], attack, 100.0, 200.0, 1.32)[2] == set()
    assert models.dusk_vigil_model(["+10 to Strength"], stats, [main, ember], main, 100.0, 200.0, 1.32) == ([], [], set(), 1.0)
    # (MECHB38, R31-5) a fully reduced Ember duration is a 0 s pause, not the 1.3 s base: the Embers fire every cast,
    # so even the probe's weak Ember pays (one Ember a cast, the main skill kept whole)
    mods, notes, groups, keep = models.dusk_vigil_model([line], stats, [main, ember], main, 272.3, 24.7, 0.0)
    assert groups == {3} and keep == pytest.approx(1.0) and notes[0]["confidence"] == "MEDIUM-HIGH"
    # extra projectiles add Embers a cast (0.1.1f), the cap kept: 3 a cast reaches 6 in 2 casts
    mods, notes, groups, keep = models.dusk_vigil_model([line], stats, [main, ember], main, 100.0, 200.0, 1.32, 3.0)
    cycle = 2 / 1.4286 + 1.32
    assert keep == pytest.approx((2 / 1.4286) / cycle) and "6 Embers (3 a cast" in notes[0]["basis"]
    assert next(m for m in mods if m.get("key") == "triggerRate")["value"] == pytest.approx(6 * 1.125 / cycle, rel=1e-3)
    # (R32-2 (3)) Projectiles in a circle: the extra Embers miss the boss, one a cast again (6 casts)
    mods, notes, groups, keep = models.dusk_vigil_model([line, "Spells fire Projectiles in a circle"], stats,
                                                        [main, ember], main, 100.0, 200.0, 1.32, 3.0)
    assert keep == pytest.approx((6 / 1.4286) / (6 / 1.4286 + 1.32)) and "fire radially" in notes[0]["basis"]


def test_tempest_callers_storms_come_from_the_main_spells_crits():
    """MECHB37: storms a second from the casts' crits and the 3 s Cooldown, each up 5 s: x (rate x duration) on PoB's
    one-storm-always-up number; no crit or no Elemental damage: x0."""
    line = "Trigger Elemental Storm on Critical Hit with Spells"
    main = Skill("Spark", group=1, spell=True)
    storm = Skill("Elemental Storm", group=4, spell=True, triggered=True)
    stats = {"Speed": 1.4286, "HitChance": 100, "CritChance": 10}
    info = {"hit": 30.8, "cooldown": 3.003, "duration": 5.016, "element": "Lightning", "set": 3}
    mods, notes, groups = models.tempest_caller_model([line], stats, [main, storm], main, info)
    rate = 1.4286 / (math.ceil(3.003 * 1.4286) + 10 - 1)
    assert groups == {4} and mods[0]["value"] == pytest.approx(100 * (rate * 5.016 - 1), rel=1e-3)
    assert models.tempest_caller_model([line], {**stats, "CritChance": 0}, [main, storm], main, info)[0][0]["value"] == -100
    assert models.tempest_caller_model([line], stats, [main, storm], main, {**info, "element": None})[2] == set()
    assert models.storm_element({"FireHitAverage": 2, "LightningHitAverage": 11}) == "Lightning"
    assert models.storm_element({}) is None


def test_lioneyes_glare_repeats_only_with_the_boss_outside_the_presence():
    """MECHB37: +2 Repeats (PoB's RepeatCount) and 5% longer uses per Repeat for a bow attack, the boss beyond the
    Presence radius; inside it, or not a bow attack: nothing."""
    line = "Repeatable Attacks with this Bow Repeat +2 times if no enemies are in your Presence"
    main = Skill("Lightning Arrow", group=1, attack=True, repeatable_attack=True)
    mods, notes = models.lioneye_model([line], {"PresenceRadius": 40}, main, 5.0, True)
    assert mods[0]["name"] == "RepeatCount" and mods[0]["value"] == 2
    assert mods[1]["name"] == "DPS" and mods[1]["value"] == 200
    assert mods[2]["value"] == pytest.approx(100 * (1 / 1.1 - 1), rel=1e-3) and notes[0]["value"] == "x2.727"
    assert models.lioneye_model([line], {"PresenceRadius": 60}, main, 5.0, True)[0] == []
    assert models.lioneye_model([line], {"PresenceRadius": 40}, main, 5.0, False)[0] == []
    assert models.lioneye_model(["+10 to Dexterity"], {"PresenceRadius": 40}, main, 5.0, True) == ([], [])
    both = [line.replace("+2 times", "+1 time"), line]  # (both variants' lines reach the models: the current, +2, counts)
    assert models.lioneye_model(both, {"PresenceRadius": 40}, main, 5.0, True)[0][0]["value"] == 2


def test_passthrough_rounds_pierce_a_fully_broken_boss_for_returning_projectiles():
    """MECHB37 (COV40's route): "Projectiles Pierce enemies with Fully Broken Armour" (PoB: a player condition nothing
    sets). Ironbound's return row pierces at 100%; another return source gets its missing pierce share against Fully
    Broken Armour; without a return source the line adds nothing on a lone boss."""
    arrow = models.Skill("Lightning Arrow", group=1, attack=True)
    bow = {"Attack", "Projectile", "Lightning"}
    iron = ["Arrows Return if they have Pierced a target which had Fully Broken Armour"]
    passthrough = ["Projectiles Pierce enemies with Fully Broken Armour"]
    assert models.return_model(iron, {"PierceCount": 0}, arrow, bow, [], {"Bow"})[0] == []
    mods, _ = models.return_model(iron + passthrough, {"PierceCount": 0}, arrow, bow, [], {"Bow"})
    assert mods == [models.line("1% more Damage against Enemies with Fully Broken Armour", 100.0, skill="Lightning Arrow")]
    frost = models.Skill("Frostbolt", group=1, spell=True)
    gems = [{"name": "Frostbolt", "quality": 0}, {"name": "Breachlord's Amalgam"}]
    mods, _ = models.return_model(passthrough, {"PierceCount": 0.25}, frost, {"Spell", "Projectile", "Cold"}, gems, set())
    assert mods[0]["scale"] == pytest.approx(25.0) and mods[1]["scale"] == pytest.approx(75.0)
    assert mods[0]["line"] == "1% more Damage" and "Fully Broken" in mods[1]["line"]
    assert models.return_model(passthrough, {"PierceCount": 0}, arrow, bow, [], {"Bow"}) == ([], [])


def test_cannons_ready_totems_act_only_as_often_as_you_fire_projectile_attacks():
    """MECHB37: Tactician's "Totems only use Skills when you fire an Attack Projectile" (PoB ignores it): each totem
    skill's uses a second = min(its own, the player's projectile Attacks a second); none: x0."""
    line = ["Totems only use Skills when you fire an Attack Projectile"]
    mods, notes = models.cannons_ready_model(line, [("Artillery Ballista", 2.0)], ("Crossbow Shot", 1.5))
    assert mods == [models.raw_mod("Speed", "MORE", -25.0, "Artillery Ballista", tag=models.CANNONS_TAG)]
    assert notes[0]["value"] == "x0.750"
    assert models.cannons_ready_model(line, [("Artillery Ballista", 1.0)], ("Crossbow Shot", 1.5))[0] == []
    mods, notes = models.cannons_ready_model(line, [("Artillery Ballista", 1.0)], None)
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == -100 and notes[0]["value"] == "x0.000"
    assert models.cannons_ready_model([], [("Artillery Ballista", 1.0)], None) == ([], [])
    raw = {"name": "Ballista Bolt", "group": 1, "byTotem": True, "projectileAttack": False}
    assert models.Skill.of(raw).by_totem and not models.Skill.of(raw).projectile_attack


def test_pressed_group_judges_a_granted_group_only_with_the_granted_lookup():
    """SEARCH25 (AUDIT36 A36-14's safer form): with Context.all_gems passed, an item- or tree-granted group in Full DPS
    whose skill is pressed counts (press_model rates it); PoB's own Thorns group and a persistent granted skill never do;
    without the lookup, the old answer (no)."""
    from builder.search.assumptions import pressed_group
    gems = {"Frost Bomb": {"skillTypes": ["Spell", "Cooldown"], "support": False},
            "Herald of Ice": {"skillTypes": ["Persistent", "Buff"], "support": False}}

    def group(name, full=True, label=None):
        return {"enabled": True, "fullDPS": full, "fromItem": True, "label": label,
                "gems": [{"name": name, "enabled": True, "support": False}]}

    assert not pressed_group(group("Frost Bomb"), gems)
    assert pressed_group(group("Frost Bomb"), {}, gems)
    assert not pressed_group(group("Frost Bomb", full=False), {}, gems)
    assert not pressed_group(group("Frost Bomb", label="Thorns"), {}, gems)
    assert not pressed_group(group("Herald of Ice"), {}, gems)


def test_valakos_charge_fires_as_often_as_lightning_taken_fills_it():
    """MECHB38: Valako's Charge (Lightning Coil) triggers each time the Lightning damage taken from hits reaches its
    threshold, at most once per Cooldown; PoB fires it every Cooldown whatever you take (an OVERCOUNT as the main skill)
    and never counted it beside one. Lightning Coil's Physical taken as Lightning feeds it from Physical hits too."""
    from builder.search import boss_hits, bosses

    boss = "Zarokh, the Temporal"  # (Physical hits only: only the "taken as" share charges it)
    stats = {"_boss": boss, "enemySkillTime": bosses.defence_hit_every(boss), "EvadeChance": 0, "EffectiveBlockChance": 0,
             "PhysicalEnemyDamage": 1000, "PhysicalTakenDamage": 600, "LightningEnemyDamage": 1000,
             "LightningTakenDamage": 1400, "LightningTakenHit": 700}  # (40% Physical as Lightning; half of it taken)
    parts, mult = models.lightning_taken_parts(stats)
    assert abs(parts["Physical"] - 0.4) < 1e-9 and parts["Lightning"] == 1.0 and abs(mult - 0.5) < 1e-9
    land = boss_hits.landing_hits({**stats, "enemySkillTime": bosses.benefit_skill_time(stats)})
    hit = boss_hits.mean_hits(boss)["Physical"] * 0.4 * 0.5
    k = math.ceil(628 / hit)
    rate, how = models.valako_rate(stats, 628, 1.0, 1.0)
    assert k > 1 and abs(rate - land / max(k, math.ceil(land))) < 1e-9 and f"{k} a charge" in how
    skill = models.Skill("Valako's Charge", 3)
    mods, notes, used = models.valako_model(skill, True, stats, 628, 1.0, 1.0)
    assert used == rate and mods == [models.raw_mod("DPS", "MORE", 100 * (rate - 1), "Valako's Charge",
                                                    tag=models.VALAKO_TAG)]
    assert "OVERCOUNT" in notes[0]["basis"]
    # no Physical taken as Lightning: nothing charges it against an all-Physical boss
    plain = {**stats, "PhysicalTakenDamage": 1000, "LightningTakenDamage": 1000, "LightningTakenHit": 500}
    mods, notes, used = models.valako_model(skill, False, plain, 628, 1.0, 1.0)
    assert used == 0 and mods == [] and notes[0]["play"].startswith("Nothing")
    # beside the main skill, Lightning hits from the Arbiter: its rate goes to PoB as a trigger rate
    mods, notes, used = models.valako_model(skill, False, {**stats, "_boss": "Arbiter of Divinity"}, 628, 1.0, 1.0)
    assert used > 0 and mods == models.trigger_rate("Valako's Charge", used) and "0 before" in notes[0]["basis"]
    # big Lightning hits: one hit a charge, capped by the Cooldown
    lightning = {**plain, "_boss": "Arbiter of Divinity", "enemySkillTime": 0.2}
    rate, _ = models.valako_rate(lightning, 628, 1.0, 1.0)
    assert 0 < rate <= 1.0


def test_consumed_a_corpse_recently_follows_the_builds_corpse_rate():
    """MECHB38 (MECHB37's draft): "if you have Consumed a Corpse Recently" lines were never on (only PoB's config box sets
    the condition). Corpses consumed a second = min(the supply, the corpse skills' uses); the box at 1 - e^(-4 rate);
    no corpse skill or no supply: 0, said."""
    from builder.search import conditions

    assert models.CONSUMED_CORPSE.search("15% increased Damage if you have Consumed a Corpse Recently")
    rate, how = models.corpses_consumed([("Bone Offering", 0.5), ("Detonate Dead", 1.0)], 0.4, "Sacrifice")
    assert rate == 0.4 and "1.50 a second" in how
    assert models.corpses_consumed([("Detonate Dead", 0.25)], 2.0, "adds")[0] == 0.25
    assert models.corpses_consumed([], 2.0, "adds") == (0.0, "the build has no skill that consumes corpses")
    rate, how = models.corpses_consumed([("Detonate Dead", 1.0)], 0.0, "nothing dies on a single boss")
    assert rate == 0.0 and how.startswith("no corpse")
    on, basis, up = conditions._corpse_consumed_recently([], {"_corpses_consumed": (0.25, "x")})
    assert abs(up - (1 - math.exp(-1.0))) < 1e-9 and on and "Without a corpse source: 0" in basis
    value, basis = conditions._corpse_consumed_recently([], {"_corpses_consumed": (0.0, "none")})
    assert value == 0.0 and "Without a corpse source: 0" in basis
    assert conditions._corpse_consumed_recently([], {}) == (0.0, "")
    assert any(c.var == "conditionConsumedCorpseRecently" for c in conditions.CONDITIONS)


def test_dark_defiler_gains_chaos_per_undead_minion_alive():
    """MECHB38: The Dark Defiler's "Gain 5% of Damage as Chaos Damage per Undead Minion" (PoB: a minion modifier with
    leftover text, never applied): 5% x the Persistent undead minions alive; temporary ones not counted, said."""
    line = ["Gain 5% of Damage as Chaos Damage per Undead Minion"]
    warriors = Skill("Skeletal Warrior Minion", group=2, summon={"persistent": True, "undead": True, "limit": 4})
    wolf = Skill("Summon Wolf", group=3, summon={"persistent": True, "undead": False, "limit": 2})
    constructs = Skill("Unearth", group=4, summon={"persistent": False, "undead": True, "limit": 3, "duration": 8})
    spark = Skill("Spark", group=1, spell=True)
    mods, notes = models.dark_defiler_model(line, [spark, warriors, wolf, constructs], spark, {})
    assert mods == [models.line("Gain 1% of Damage as Extra Chaos Damage", 20.0)]
    assert notes[0]["value"] == "+20.0%" and "Unearth" in notes[0]["basis"]
    mods, notes = models.dark_defiler_model(line, [spark, wolf], spark, {})
    assert mods == [] and notes[0]["value"] == "+0.0%"
    assert models.dark_defiler_model(["+10 to Strength"], [spark, warriors], spark, {}) == ([], [])


def test_umbilicus_immortalis_stops_minion_pact_kills_while_the_life_flask_is_up(monkeypatch):
    """MECHB39 (an OVERCOUNT before): Umbilicus Immortalis' "Minions cannot Die while affected by a Life Flask" (with "Your
    Life Flask also applies to your Minions"): Minion Pact's Kills (through 0 Life, KeywordPopups MinionDeath) x (1 - the
    Life flask's uptime); Sacrifice's consumption and Explosive Demise stay counted (UNVERIFIED), the cut reading in the
    note. No line or no Life flask: nothing changes."""
    from builder.search import models
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)

    belt = ("Umbilicus Immortalis\nLinen Belt\nYour Life Flask also applies to your Minions\n"
            "Minions cannot Die while affected by a Life Flask\n")
    assert models.minion_deathless(["Leather Belt\n+20 to Strength"], 0.5) == (0.0, "")
    share, how = models.minion_deathless([belt], None)
    assert share == 0.0 and "no Life flask" in how
    share, how = models.minion_deathless([belt], 0.4)
    assert share == pytest.approx(0.4) and "MEDIUM" in how and "UNVERIFIED" in how

    zombies = models.Skill("Raise Zombie", summon={"limit": 6, "duration": 0, "persistent": True, "undead": True})
    main = models.Skill("Spark", group=1, spell=True,
                        support_stats={models.MINION_PACT_STAT: 100})
    stats = {"Speed": 2.0, "Life": 2000, "_minion_lives": {"Raise Zombie": 1500}}
    free, _ = models.minion_deaths([zombies, main], main, stats)
    assert free == pytest.approx(_killed(6, 2))
    rate, how = models.minion_deaths([zombies, main], main, {**stats, models.MINION_DEATHLESS_STAT: (share, how)})
    kills = 2 * 0.6  # (Minion Pact's 2 Kills/s while the flask is down, 60% of the fight)
    assert rate == pytest.approx(_killed(6, kills)) and "(without the line: 2.000)" in how
    assert models.minion_deaths([zombies, main], main, {**stats, models.MINION_DEATHLESS_STAT: None})[0] == free

    # Sacrifice's own uses (a consumption, not 0 Life): kept, with the cut reading in the note
    detonate = models.Skill("Detonate Dead", group=1, spell=True, corpses=True, cast_time=0.8)
    sacrifice = models.Skill(models.SACRIFICE)
    base, _ = models.minion_deaths([zombies, sacrifice, detonate], detonate, {"Speed": 2.0})
    rate, how = models.minion_deaths([zombies, sacrifice, detonate], detonate,
                                     {"Speed": 2.0, models.MINION_DEATHLESS_STAT: (0.4, "the line")})
    assert rate == pytest.approx(base) and "taken not to stop Sacrifice" in how and "x0.60" in how


def test_lust_for_sacrifice_counts_with_two_different_offerings_up():
    """MECHB39 (an UNDERCOUNT before: PoB leaves the line part-parsed, 0): "50% increased Minion Damage while you have at
    least two different active Offerings" counts with two different Offering skills and two Persistent Skeletons, times
    each one's Danse Macabre share; one Offering or too few Skeletons: 0 with the reason."""
    text = ["50% increased Minion Damage while you have at least two different active Offerings"]
    bones = models.Skill("Summon Skeletal Warriors", group=1,
                         summon={"limit": 4, "duration": 0, "persistent": True, "skeleton": True})
    pain = models.Skill("Pain Offering", group=2, spell=True)
    soul = models.Skill("Soul Offering", group=3, spell=True)
    assert models.lust_for_sacrifice_model(["+10 to Strength"], [bones, pain, soul], {}) == ([], [])
    mods, notes = models.lust_for_sacrifice_model(text, [bones, pain], {})
    assert mods == [] and notes[0]["value"] == "+0%" and "two different ones are needed" in notes[0]["basis"]
    one = replace(bones, summon={**bones.summon, "limit": 1})
    mods, notes = models.lust_for_sacrifice_model(text, [one, pain, soul], {})
    assert mods == [] and "1 Persistent Skeleton to skewer" in notes[0]["basis"]
    mods, notes = models.lust_for_sacrifice_model(text, [bones, pain, soul], {})
    assert mods == [models.line("Minions deal 1% increased Damage", 50.0)] and notes[0]["confidence"] == "MEDIUM"
    # Danse Macabre on Pain Offering: 2 Skeletons, a cast of 2 every 6 s, back after 7.5 s: up 6 of 7.5 s
    pair = replace(bones, summon={**bones.summon, "limit": 2})
    mods, notes = models.lust_for_sacrifice_model(text, [pair, pain, soul], {2: [models.DANSE_MACABRE]})
    assert mods == [models.line("Minions deal 1% increased Damage", 50.0 * 6 / 7.5)]
    assert notes[0]["confidence"] == "MEDIUM-LOW" and "Pain Offering with Danse Macabre" in notes[0]["basis"]


def test_minion_damage_per_different_command_counts_the_builds_own_commands(monkeypatch):
    """MECHB39 (an UNDERCOUNT before: PoB leaves the Genesis Tree belt line part-parsed, 0): N% increased Minion Damage
    per different Command used in the past 15 s, each of the build's minions' Commands pressed on its cooldown; one
    slower than 15 s counts at 15 / its period; no Command: 0 with a note."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    text = ["10% increased Minion Damage per different Command Skill used in the past 15 seconds"]
    mage = models.Skill("Summon Skeletal Frost Mage", summon={"limit": 2, "duration": 0, "persistent": True})
    brute = models.Skill("Summon Skeletal Brute", summon={"limit": 1, "duration": 0, "persistent": True})
    assert models.different_commands_model([mage], ["+10 to Strength"]) == ([], [])
    mods, notes = models.different_commands_model([mage, brute], text)  # (Ice Bomb 8 s, Ice Armour 12 s, Roar 8 s)
    assert mods == [models.line("Minions deal 1% increased Damage", 30.0)] and notes[0]["value"] == "+30%"
    slow = replace(mage, cooldown_recovery=0.5)  # (16 s and 24 s: 15/16 and 15/24 of the windows)
    mods, _ = models.different_commands_model([slow], text)
    assert mods == [models.line("Minions deal 1% increased Damage", 10 * (15 / 16 + 15 / 24))]
    mods, notes = models.different_commands_model([models.Skill("Raise Zombie", summon={"limit": 3})], text)
    assert mods == [] and notes[0]["value"] == "+0%"


def test_a_duration_skill_takes_a_chosen_press_rate_up_to_its_instance_limit():
    """MECHB39 (SEARCH28 item 4a): a duration skill was pressed once per its duration whatever the search chose. With an
    instance limit (the bridge's instanceLimit) the chosen rate counts up to limit / duration; with one instance, a
    chosen rate above once per duration counts too (MECHB74); no choice: once per duration."""
    from builder.search import conditions

    rod = {"name": "Lightning Rod", "duration": 20.0, "speed": 2.0, "instanceLimit": 10}
    assert models.press_use_rate(rod)[0] == pytest.approx(1 / 20)
    uses, how, _ = models.press_use_rate(rod, 0.25)
    assert uses == pytest.approx(0.25) and "up to 10 at once" in how and "without it" in how
    assert models.press_use_rate(rod, 2.0)[0] == pytest.approx(0.5)  # (10 / 20 s at most)
    # (MECHB74) one instance: a chosen rate above the floor counts (its presses pay beyond keeping it up)
    assert models.press_use_rate({**rod, "instanceLimit": None}, 0.25)[0] == pytest.approx(0.25)
    assert conditions.skill_use_rate(rod, {"Lightning Rod": 0.25})[0] == pytest.approx(0.25)
    assert conditions.skill_use_rate(rod, {})[0] == pytest.approx(1 / 20)
    assert models.press_use_rate({**rod, "speed": 0.1}, 0.25)[0] == pytest.approx(0.1)  # (never faster than its speed)


def test_a_one_instance_skill_pressed_beyond_its_duration_never_loses_presses_when_its_duration_rises():
    """MECHB74 (MECH117's POE2T6776, b16 x0.9979 with +8% Skill Effect Duration): a one-instance duration skill whose
    presses pay beyond keeping it up (Power Siphon's culls, Tailwind's on-use stacks) takes the search's chosen rate
    above its once-per-duration floor; a choice kept as an absolute rate holds its presses when the duration rises; a
    choice below the floor, or none, is the floor."""
    from builder.search import conditions

    siphon = {"name": "Power Siphon", "duration": 6.006, "speed": 1.4}
    floor = 1 / 6.006
    assert models.duration_press_rate(siphon, None)[0] == pytest.approx(floor)
    longer = {**siphon, "duration": 6.006 * 1.08}
    uses, how = models.duration_press_rate(longer, floor)  # (the OFF floor kept as the choice: no fewer presses)
    assert uses == pytest.approx(floor) and "without it, once per its 6.49 s duration" in how
    assert models.duration_press_rate(siphon, 0.1)[0] == pytest.approx(floor)  # (below the floor: kept up at worst)
    assert models.press_use_rate(longer, 0.5)[0] == pytest.approx(0.5)
    assert conditions.skill_use_rate(longer, {"Power Siphon": floor})[0] == pytest.approx(floor)
    assert models.press_use_rate({**longer, "speed": 0.1}, 0.5)[0] == pytest.approx(0.1)  # (never faster than its speed)


def test_gigantic_after_reviving_counts_at_the_revived_recently_share(monkeypatch):
    """MECHB39 (an UNDERCOUNT before: PoB holds the Genesis belt line with no mod): "Your Minions are Gigantic if they have
    Revived Recently" gives 20% more Minion Damage at revived_recently_share's share; nothing kills them: 0 with a note."""
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    text = ["Your Minions are Gigantic if they have Revived Recently"]
    zombies = models.Skill("Raise Zombie", summon={"limit": 6, "duration": 0, "persistent": True, "undead": True})
    main = models.Skill("Spark", group=1, spell=True)
    stats = {"Speed": 2.0, "Life": 2000, "_minion_lives": {"Raise Zombie": 1500}}
    assert models.gigantic_revived_model(["+10 to Strength"], [zombies, main], main, stats) == ([], [])
    mods, notes = models.gigantic_revived_model(text, [zombies, main], main, stats)
    assert mods == [] and notes[0]["value"] == "+0.0% more"
    pact = replace(main, support_stats={models.MINION_PACT_STAT: 100})
    share = models.revived_recently_share(zombies, {**stats, "_skills": [zombies, pact]}, pact)[0]
    mods, notes = models.gigantic_revived_model(text, [zombies, pact], pact, stats)
    assert share > 0 and mods == [models.line("Minions deal 1% more Damage", 20 * share)]


def test_totem_deaths_counts_expiry_and_replacement_from_the_builds_totems():
    """MECHB39 (the shared rate for Soul Mantle and the totem-death readers; RESEARCH31 R31-2: expiry and replacement
    count as dying): each totem skill's totems up / its own totem duration; pressed faster at the limit, each placement
    replaces one; Spell Totem's charge-limited count via `up`; Ancestral Bond doubles the limit; no totem skill: 0."""
    shock = models.Skill("Shockwave Totem", group=1, totem_limit=3, totem_limit_own=2)
    ward = models.Skill("Ancestral Warrior Totem", group=2, totem_limit=3, totem_limit_own=2)
    rates = {"Shockwave Totem": {"name": "Shockwave Totem", "totemDuration": 12.0, "speed": 2.0},
             "Ancestral Warrior Totem": {"name": "Ancestral Warrior Totem", "totemDuration": 8.0, "speed": 1.0}}
    assert models.totem_deaths([], None, {})[0] == 0.0
    rate, how = models.totem_deaths([shock, ward], shock, rates)  # (main: 3 - 1 = 2 up / 12 s; the other 1 / 8 s)
    assert rate == pytest.approx(2 / 12 + 1 / 8) and "R31-2" in how
    rate, how = models.totem_deaths([shock, ward], shock, rates, choices={"Shockwave Totem": 0.5})
    assert rate == pytest.approx(0.5 + 1 / 8) and "each replacing one" in how
    assert models.totem_deaths([shock], shock, rates, up={"Shockwave Totem": 0.0})[0] == 0.0  # (no totem up: none die)
    doubled = models.totem_deaths([shock], shock, rates, texts=["Your Totem Limit is doubled"])[0]
    assert doubled == pytest.approx(6 / 12)  # ((2 + 1) x 2 = 6 up)
    rate, how = models.totem_deaths([shock], shock, {"Shockwave Totem": {"name": "Shockwave Totem"}})
    assert rate == 0.0 and "no totem duration" in how


def test_tawhoa_vengeance_explodes_at_its_own_totems_deaths_for_a_share_of_their_life():
    """MECHB40 (an UNDERCOUNT: PoB scores it 0, probe POE2T3395): each death of a totem from the supported group's skill
    (totem_deaths' `each`) sets off one blast of 20% of that totem's Life (useRates totemLife on the summoning skill) as
    base Physical: SkillData Physical Min / Max and its trigger rate, its group counted in Full DPS; other groups'
    totems don't set it off; no deaths or no Life: 0 with a note; no Tawhoa's Vengeance: nothing."""
    shock = models.Skill("Shockwave Totem", group=1, totem_limit=2, totem_limit_own=2)
    slam = models.Skill("Shockwave Slam", group=1)
    vengeance = models.Skill(models.TAWHOA, group=1, triggered=True,
                             level_stats={models.TAWHOA_SHARE_STAT: 20})
    ward = models.Skill("Ancestral Warrior Totem", group=2, totem_limit=2, totem_limit_own=2)
    rates = {"Shockwave Totem": {"name": "Shockwave Totem", "totemDuration": 16.0, "speed": 1.6},
             "Ancestral Warrior Totem": {"name": "Ancestral Warrior Totem", "totemDuration": 8.0, "speed": 1.0}}
    each = {}
    models.totem_deaths([shock, slam, ward, vengeance], slam, rates, each=each)
    assert each == pytest.approx({"Shockwave Totem": 1 / 16, "Ancestral Warrior Totem": 1 / 8})
    rows = {"Shockwave Totem": {"totemLife": 3113}, "Ancestral Warrior Totem": {"totemLife": 9000}}
    mods, notes, groups = models.tawhoa_model([shock, slam, ward, vengeance], rows, each)
    by_key = {m["key"]: m["value"] for m in mods}
    assert by_key["PhysicalMin"] == by_key["PhysicalMax"] == pytest.approx(622.6, abs=0.1)
    assert by_key["triggerRate"] == pytest.approx(1 / 16, abs=1e-3) and by_key["triggered"] is True
    assert groups == {1} and notes[0]["confidence"] == "MEDIUM" and "R31-2" in notes[0]["basis"]
    assert "Without it" in notes[0]["play"]
    mods, notes, groups = models.tawhoa_model([shock, slam, vengeance], rows, {"Shockwave Totem": 0.0})
    assert mods == [] and groups == set() and notes[0]["value"] == 0
    assert models.tawhoa_model([shock, slam], rows, each) == ([], [], set())


def test_minions_the_build_kills_itself_deal_damage_only_while_alive():
    """MECHB40 (PLANS term-persistent-minions item 4, an OVERCOUNT): with Sacrifice's corpse uses killing k of N Reviving
    minions a second and each dead T s, their damage x N / (N + T k), as a negative more-Damage line per Reviving minion
    skill; the 12 s base row in the note; nothing kills them, or no Reviving minions: no line."""
    skeletons = models.Skill("Summon Skeletal Warriors", group=3,
                             summon={"limit": 6, "persistent": True, "undead": True, "reviveBase": 12, "reviveSpeed": 0.6})
    sacrifice = models.Skill("Sacrifice", group=4)
    detonate = models.Skill("Detonate Dead", group=1, spell=True, corpses=True)
    stats = {"Speed": 1.0}
    mods, notes = models.minion_alive_model([skeletons, sacrifice, detonate], detonate, stats)
    deaths = _killed(6, 1.0, 7.5 / 0.6)
    revive = _dead_for(6, 1.0, 7.5 / 0.6)  # (MECHR60: the mean wait under the one 12.5 s timer)
    alive = 1 - deaths * revive / 6
    assert alive < 6 / (6 + 12.5)  # (a timer each: the reading before, an overcount)
    # (MECHR45) the share is the minions' DPS MORE (models.MINION_ALIVE_DPS's note: fewer hits, not smaller ones)
    assert len(mods) == 1 and mods[0]["name"] == "DPS" and mods[0]["minion"] and mods[0]["tag"] == models.MINION_ALIVE_TAG
    assert mods[0]["value"] == pytest.approx(-100 * (1 - alive), abs=0.01) and mods[0]["skill"] == skeletons.name
    assert notes[0]["value"] == f"{alive:.0%} of the fight" and "OVERCOUNT" in notes[0]["basis"]
    tries = deaths / alive  # (the kills a second while all live)
    assert f"{6 / (6 + revive * 12 / 7.5 * tries):.0%} alive" in notes[0]["basis"]  # (the skills' own 12 s base row)
    assert models.minion_alive_model([skeletons, detonate], detonate, stats) == ([], [])  # (no Sacrifice: none die)
    assert models.minion_alive_model([sacrifice, detonate], detonate, stats) == ([], [])  # (no Reviving minions)
    # (forced revives: 2 Skeletal Clerics bring back 0.4 fallen Skeletons a second; Replenishing Horde's 25% of the
    # Command uses; a Mana Flask line at the flask's uses; each takes one dead minion off the floor)
    clerics = models.Skill("Summon Skeletal Clerics", group=5, summon={"limit": 2, "persistent": True, "undead": True})
    rate = models.minion_deaths([skeletons, clerics, sacrifice, detonate], detonate, stats)[0]
    forced, parts = models.forced_revives([skeletons, clerics])
    assert forced == pytest.approx(2 / 5) and "Skeletal Clerics" in parts[0]
    mods, notes = models.minion_alive_model([skeletons, clerics, sacrifice, detonate], detonate, stats)
    alone = models.revive_seconds([skeletons, clerics])[0]
    t = _dead_for(8, 1.0, alone)  # (MECHR60)
    # (MECHB96: each copy its own revival and share of the kills and forced revives; the pooled reading a row)
    held = 0.4 - models.cleric_excess([skeletons, clerics, sacrifice, detonate], [skeletons, clerics], rate)[0]  # (R33-15)
    copies = models.minion_alive_copies([skeletons, clerics, sacrifice, detonate], detonate, stats,
                                        [skeletons, clerics], held)
    by_skill = {m["skill"]: (models.minion_alive_share(m) - 1.0) * 100.0 for m in mods}
    for (name, _), (share, _, _) in copies.items():
        assert by_skill.get(name, 0.0) == pytest.approx(-100 * (1 - share), abs=0.01)
    assert "forced revives" in notes[0]["basis"]
    assert f"pooled (every death spread evenly, the reading before): {1 - (rate - held) * t / 8:.0%}" in notes[0]["basis"]
    horde = ["25% Chance to revive a random Permanent Minion whenever you use a Command Skill"]
    reavers = models.Skill("Summon Skeletal Reavers", group=6, summon={"limit": 3, "persistent": True})
    assert models.forced_revives([reavers], horde)[0] == pytest.approx(0.25 * 3 / 4.0)  # (3 Reavers' Enrage, each every 4 s: R102-8)
    flask = ["Using a Mana Flask revives one of your Persistent Minions"]
    assert models.forced_revives([reavers], flask, 0.2)[0] == pytest.approx(0.2)
    assert models.forced_revives([reavers], [], 0.2)[0] == 0.0  # (no line: the flask revives nothing)
    # (Assumptions passes them in the stats: minion_deaths' revival cap lets more be killed, at most the kills)
    keyed = {**stats, models.FORCED_REVIVES_STAT: (0.4, ["two Clerics"])}
    built = [skeletons, clerics, sacrifice, detonate]
    deaths = models.minion_deaths(built, detonate, keyed)[0]
    plain, wait, _ = models.shared_field(8, 0.0, 1.0, alone, steady=1.0)
    assert deaths == pytest.approx(min(1.0, plain * (1 + 0.4 * wait / 8))) and deaths > rate
    t = _dead_for(8, 1.0, alone)
    mods, notes = models.minion_alive_model(built, detonate, keyed)
    assert f"pooled (every death spread evenly, the reading before): {1 - (deaths - 0.4) * t / 8:.0%}" in notes[0]["basis"]
    copies = models.minion_alive_copies(built, detonate, keyed, [skeletons, clerics], 0.4)
    assert {m["skill"]: (models.minion_alive_share(m) - 1.0) * 100.0 for m in mods} == {
        n: pytest.approx(-100 * (1 - a), abs=0.01) for (n, _), (a, _, _) in copies.items() if a < 1 - 1e-4}


def test_echoing_cry_halves_the_power_its_warcry_empowers_with():
    """MECHB40 (plans/kw-monster-power.md, an OVERCOUNT): PoB never applies Echoing Cry's 50% less Power, so its Warcry
    Empowered floor(min(20, cap) / per) attacks; now floor(min(10, cap) / per), the difference as <Warcry>EmpoweredAttacks
    BASE; no change where the floors match; no Echoing Cry: nothing."""
    infernal = models.Skill("Infernal Cry", group=2, support_stats={models.ECHO_POWER_STAT: -50})
    howl = models.Skill("Arctic Howl", group=3, support_stats={models.ECHO_POWER_STAT: -50})
    plain = models.Skill("Seismic Cry", group=4)
    rows = {"Infernal Cry": {"warcryPower": 20, "warcryPowerPer": 10, "warcryPowerCap": 50},
            "Arctic Howl": {"warcryPower": 20, "warcryPowerPer": 5, "warcryPowerCap": 50},
            "Seismic Cry": {"warcryPower": 20, "warcryPowerPer": 10, "warcryPowerCap": 50}}
    mods, notes = models.echoing_power_model([infernal, howl, plain], rows)
    assert {m["name"]: m["value"] for m in mods} == {"InfernalEmpoweredAttacks": -1}  # (MECHB41: the Howl's is its own)
    assert all(m["type"] == "BASE" for m in mods) and notes[0]["value"] == "1 Empowered a use, not 2"
    # (MECHB42, R33-13: the Echoes Empower too, each resetting to its own 1: 1 + 2 x min(1, 2 attacks/s x 1.3 s) = 3)
    echoed, echo_notes = models.echoing_power_model([infernal], rows, attacks=2.0)
    assert echoed[0]["value"] == pytest.approx(3 - 2) and "R33-13" in echo_notes[0]["basis"]
    assert models.echo_empowers(4, 0.5)[0] == pytest.approx(4 + 2 * 0.65)  # (fewer attacks in a gap than the count)
    odd = {"Infernal Cry": {"warcryPower": 25, "warcryPowerPer": 10, "warcryPowerCap": 50}}  # (12.5 and 25: 1 vs 2)
    assert models.echoing_power_model([infernal], odd)[0][0]["value"] == -1
    same = {"Infernal Cry": {"warcryPower": 15, "warcryPowerPer": 10, "warcryPowerCap": 50}}  # (7.5 and 15: 0 vs 1)
    assert models.echoing_power_model([infernal], same)[0][0]["value"] == -1
    assert models.echoing_power_model([infernal], {"Infernal Cry": {"warcryPower": 5, "warcryPowerPer": 10,
                                                                   "warcryPowerCap": 50}}) == ([], [])
    assert models.echoing_power_model([plain], rows) == ([], [])


def test_echoing_cry_halves_ferocious_roars_power_for_its_rage_and_armour_break():
    """MECHB41 (an OVERCOUNT): Echoing Cry's 50% less Power also reaches Ferocious Roar's Rage per Power and its
    Empowered hits (one per 8 Power), which roar_model / roar_break read at the boss's full Power before."""
    slam = models.Skill("Furious Slam", group=1, attack=True)
    stats = {"bear_warcry_gain_X_centirage_per_enemy_power": 200, "warcry_grant_break_X_armour_on_hit": 6147}
    roar = models.Skill("Ferocious Roar", group=2, cast_time=1.1, cooldown=8.0, level_stats=stats,
                        support_stats={models.ECHO_POWER_STAT: -50})
    mods, notes = models.roar_model([slam, roar], {"MaximumRage": 30}, slam)
    # (MECHR59: every 9.1 s, 1.0 line 854; 15.0 at 8 s)
    assert notes[0]["value"] == round(models.rage_average(20, 30, 9.1), 1) and "Echoing Cry's 50% less Power: 20 -> 10" in notes[0]["basis"]
    share, basis = models.roar_break(roar, 8063)
    assert share == 0.0 and "Empowers 1 Attacks" in basis  # (2 x 6147 Broke 8063 at the full Power)
    assert models.echo_power(models.Skill("Ferocious Roar", level_stats=stats), 20.0) == (20.0, "")


def test_arctic_howl_empowers_one_attack_per_5_power_with_its_added_cold():
    """MECHB41 (an UNDERCOUNT): PoB makes no Warcry buff for Arctic Howl, so none of its Empowered attacks' Cold counted:
    floor(min(Power, 50) / 5) a use (Echoing Cry's less Power first), and the main Attack's Empowered share adds the
    Howl's flat range (the text's reading)."""
    row = {"warcryPower": 20, "warcryPowerPer": 5, "warcryPowerCap": 50}
    assert models.unbuffed_warcry_empowers(row)[0] == 4
    n, how = models.unbuffed_warcry_empowers(row, -50)
    assert n == 2 and "20 -> 10" in how
    assert models.unbuffed_warcry_empowers({**row, "warcryPower": 80})[0] == 10
    howl = models.Skill("Arctic Howl", group=3, level_stats={models.ARCTIC_HOWL_COLD[0]: 121, models.ARCTIC_HOWL_COLD[1]: 186})
    bite = models.Skill("Rampage", group=1, attack=True)
    mods, notes = models.arctic_howl_cold(howl, bite, 2.0, 0.5, "4 a use x 0.125/s")
    assert mods[0]["line"] == "Adds 121 to 186 Cold Damage to Attacks" and mods[0]["scale"] == 0.25
    assert mods[0]["skill"] == "Rampage" and "UNVERIFIED" in notes[0]["basis"]
    assert models.arctic_howl_cold(howl, bite, 2.0, 0.0, "")[0] == []
    assert models.arctic_howl_cold(howl, models.Skill("Spark", group=1), 2.0, 0.5, "") == ([], [])


def test_arctic_howls_buff_adds_cold_to_minions_attacks_at_its_uptime_while_the_boss_is_frozen():
    """MECHB42 (an UNDERCOUNT: PoB maps neither buff stat): "[Buff] grants [Allies] 37 to 56 added [Cold] damage to
    [Attack|Attacks]" for 8 s, Allies being the minions (not you), at min(1, uses x duration) x the Frozen share."""
    howl = models.Skill("Arctic Howl", group=3, level_stats={models.ARCTIC_HOWL_BUFF[0]: 37, models.ARCTIC_HOWL_BUFF[1]: 56})
    mods, notes = models.arctic_howl_buff(howl, 0.125, 8.0, 0.5, "Freeze every 4 s", ["Summon Wolf"])
    assert mods == [models.line("Minions' Attacks deal 37 to 56 additional Cold Damage", 0.5)]
    assert notes[0]["confidence"] == "LOW" and "Summon Wolf" in notes[0]["basis"] and "UNVERIFIED" in notes[0]["basis"]
    assert models.arctic_howl_buff(howl, 0.05, 8.0, 1.0, "", ["Summon Wolf"])[0][0]["scale"] == 0.4  # (40% covered)
    assert models.arctic_howl_buff(howl, 0.125, 8.0, 0.0, "nothing Freezes", ["Summon Wolf"])[0] == []  # (a note only)
    assert models.arctic_howl_buff(howl, 0.125, 8.0, 1.0, "", []) == ([], [])  # (no minions: no Allies to buff)
    row = models.arctic_howl_buff(howl, 0.125, 8.0, 0.5, "", ["Summon Wolf"], power=20)[1][0]["basis"]
    assert "R33-11" in row and "x4 at 20 Power = 148 to 224" in row  # (the per-5-Power row beside the flat headline)


def test_living_lightning_counts_three_zaps_per_minion_made_per_lightning_hit_and_drops_pobs_entry():
    """MECHB42 (an OVERCOUNT in Full DPS: PoB's minion never disperses): "[Minion|Minions] disperse after 3 [Attack|
    Attacks]"; one minion per Lightning hit of the supported skill, at most one per trigger cooldown."""
    part = {"source": "Lightning Arrow", "hits": 2.0, "lightning": True, "cooldown": 0.2, "level": {}, "zap": 10.0,
            "pob": 304.0}
    dps, notes = models.living_lightning_model([part])
    assert dps == pytest.approx(2.0 * 3 * 10.0) and notes[0]["full_dps"] == {"Living Lightning": 0.0}
    assert "304.0" in notes[0]["basis"] and notes[0]["confidence"] == "MEDIUM"
    assert models.living_lightning_model([{**part, "hits": 9.0}])[0] == pytest.approx(5.0 * 3 * 10.0)  # (the cooldown)
    assert models.living_lightning_model([{**part, "lightning": False}])[0] == 0.0  # (no Lightning hit: no minions)
    four = models.living_lightning_model([{**part, "level": {models.LL_ATTACKS[0]: 4}}])[0]
    assert four == pytest.approx(2.0 * 4 * 10.0)  # (the attacks read off its level stats)
    assert models.living_lightning_model([{**part, "hits": 9.0, "cooldown": 0.0}])[0] == pytest.approx(5.0 * 3 * 10.0)
    assert models.living_lightning_model([]) == (0.0, [])
    # (MECHB43, RESEARCH34 R34-5: one minion per Lightning HIT: a use hitting the boss 3 times makes 3, the per-use row 1)
    multi = {**part, "hits": 3.0, "uses": 1.0}
    dps3, notes3 = models.living_lightning_model([multi])
    assert dps3 == pytest.approx(3.0 * 3 * 10.0) and "one minion per use instead: 30.0 DPS" in notes3[0]["basis"]
    row = {"speed": 2.0, "AverageHit": 100.0, "HitChance": 50.0, "TotalDPS": 300.0}  # (3 hits a use, PoB's own count)
    assert models.ll_hits_a_use(row) == pytest.approx(3.0)
    assert models.ll_hits_a_use({**row, "cullMultiplier": 1.5}) == pytest.approx(2.0)  # (Cull divided out)
    assert models.ll_hits_a_use({**row, "TotalDPS": 50.0}) == 1.0 and models.ll_hits_a_use({}) == 1.0  # (at least 1)
    # (MECHB44: an Attack's hit is per hand, the top-level AverageHit absent; dual wield the hands' mean)
    attack = {"speed": 2.0, "MainHand.AverageHit": 100.0, "HitChance": 50.0, "TotalDPS": 300.0}
    assert models.ll_hits_a_use(attack) == pytest.approx(3.0)
    assert models.ll_hits_a_use({**attack, "OffHand.AverageHit": 50.0}) == pytest.approx(4.0)


def test_verisium_manifestations_alive_by_the_ward_paid_summon_rate():
    """MECHB42 (R33-10, an UNDERCOUNT: PoB had no minion): one summon a 0.5 s cooldown on an Attack hit, held to what
    Runic Ward pays for (ward_paid's paid rate), 8 s each, up to 10 alive; PoB's one-Manifestation entry x alive."""
    rune = models.Skill("Manifest Rune", group=5)
    mods, notes, groups = models.verisium_model(rune, 3.0, 0.5, 8.0, None)
    assert mods == models.trigger_rate("Manifest Rune", 2.0) and groups == {5}
    assert notes[0]["full_dps"] == {"Manifest Rune": 10.0}  # (2 a second x 8 s = 16, the limit 10)
    assert models.verisium_model(rune, 3.0, 0.5, 8.0, 0.5)[1][0]["full_dps"] == {"Manifest Rune": 4.0}  # (Ward-bound)
    assert models.verisium_model(rune, 0.0, 0.5, 8.0, None)[0::2] == ([], set())  # (no Attack hits: none)
    assert models.verisium_model(rune, 1.0, 0.5, 8.0, 0.0)[1][0]["full_dps"] == {"Manifest Rune": 0.0}  # (no Ward)


def test_chayulas_will_counts_three_tornadoes_an_archon_attacking_every_fifth_of_a_second():
    """MECHB42 (an UNDERCOUNT: PoB gives the triggered tornado no rate): floor(10 s / 3 s) tornadoes an Archon, each
    attacking every 0.2 s for its Duration, at the Archons a second the Glory pays for; its group into Full DPS."""
    tornado = models.Skill("Chayula's Will", group=4)
    mods, notes, groups = models.chayulas_will_model(tornado, 0.05, "100 Glory at 5/s", 8.0)
    assert mods == models.trigger_rate("Chayula's Will", 0.05 * 3 * 8.0 / 0.2) and groups == {4}
    assert "UNVERIFIED" in notes[0]["basis"] and notes[0]["confidence"] == "MEDIUM-LOW"
    # (MECHB43, R34-3: the build's Archon duration sets the tornadoes an Archon; rows: one at the start, a moving boss)
    longer, long_notes, _ = models.chayulas_will_model(tornado, 0.05, "", 8.0, 15.0, (0.1, "10% moving"))
    assert longer == models.trigger_rate("Chayula's Will", 0.05 * 5 * 8.0 / 0.2)
    assert "6 an Archon: 12.00 attacks/s" in long_notes[0]["basis"] and "10% moving): 9.00" in long_notes[0]["basis"]
    assert models.chayulas_will_model(tornado, 0.05, "", 0.0)[0] == models.trigger_rate("Chayula's Will", 6.0)  # (base 8 s)
    assert models.chayulas_will_model(tornado, 0.0, "no Chaos hits", 8.0)[0::2] == ([], set())


def test_empowered_attacks_gain_lines_count_at_the_empowered_share():
    """MECHB41 (an UNDERCOUNT: PoB leaves Hail's and Cremating Cries' lines unparsed): the gain on the main skill at the
    share of its uses that are Empowered; 0 share: a note, no line."""
    gains = models.empowered_gain(["Empowered Attacks Gain 16% of Damage as Extra Cold Damage",
                                   "Empowered Attacks Gain 15% of Physical Damage as Extra Fire damage",
                                   "Empowered Attacks Gain 4% of Damage as Extra Cold Damage", "Gain 10% of Damage as Extra Cold Damage"])
    assert gains == {("", "Cold"): 20.0, ("Physical ", "Fire"): 15.0}
    mods, notes = models.empowered_gain_model(gains, "Boneshatter", 0.25, "Infernal Cry: 2 a use")
    assert {m["line"]: m["scale"] for m in mods} == {"Gain 1% of Damage as Extra Cold Damage": 5.0,
                                                     "Gain 1% of Physical Damage as Extra Fire Damage": 3.75}
    assert all(m["skill"] == "Boneshatter" for m in mods) and len(notes) == 2
    assert models.empowered_gain_model(gains, "Boneshatter", 0.0, "none")[0] == []


def test_a_chance_not_to_count_an_empowered_attack_multiplies_the_empowered_count():
    """MECHB41 (an UNDERCOUNT: PoB reads neither Serle's Grit's line nor Tireless' stat): n counted Empowered Attacks
    become n / (1 - p); the items' share goes to PoB as ExtraEmpoweredAttacks MORE."""
    texts = ["Skills which Empower an Attack have 20% chance to not count that Attack",
             "Skills which Empower an Attack have 15% chance to not count that Attack", "Empowered Attacks deal 10% increased Damage"]
    assert models.empower_keep(texts) == 35.0
    assert models.keep_factor(35) == pytest.approx(1 / 0.65) and models.keep_factor(0) == 1.0
    assert models.keep_factor(150) == pytest.approx(100.0)  # (held below 100%)
    mods, notes = models.empower_keep_model(texts)
    assert mods == [models.raw_mod("ExtraEmpoweredAttacks", "MORE", (1 / 0.65 - 1) * 100)] and "n / (1 - 0.35)" in notes[0]["basis"]
    assert models.empower_keep_model(texts[2:]) == ([], [])


def test_commanding_rage_gives_minions_speed_and_damage_at_the_builds_rage():
    """MECHB41 (an UNDERCOUNT: PoB leaves both lines unparsed): per the build's RageEffect; 0 Rage: notes, no lines."""
    texts = ["Every five Rage also grants you 2% increased Minion Attack Speed", "Every Rage also grants you 1% increased Minion Damage"]
    mods, notes = models.commanding_rage(texts, 30.0)
    # (MECHB104, POE2T12133: PoB parses and counts the Damage line itself; only the Attack Speed line is the tool's)
    assert {m["line"]: m["scale"] for m in mods} == {"Minions have 1% increased Attack Speed": 12.0}
    assert "LOW" in notes[0]["basis"] and "PoB parses and counts" in notes[1]["basis"]
    mods, notes = models.commanding_rage(texts, 0.0)
    assert mods == [] and len(notes) == 2


def test_eternal_march_revives_minion_life_worth_twenty_times_its_runic_ward():
    """MECHB41 (PoB 0): each use spends up to 853 Runic Ward (what the build's Ward pays for) to revive minions with 20 x
    that in maximum Life; a forced revive for forced_revives. No Life read / no uses: 0 with words."""
    march = models.Skill(models.ETERNAL_MARCH, group=3, level_stats={models.EM_WARD: 853, models.EM_LIFE: 2000})
    rate, how = models.eternal_march_revives(march, 0.25, 1.0, 1706.0)
    assert rate == pytest.approx(0.25 * 853 * 20 / 1706) and "853" in how
    assert models.eternal_march_revives(march, 0.25, 0.5, 1706.0)[0] == pytest.approx(rate / 2)
    assert models.eternal_march_revives(march, 0.25, 1.0, 0.0)[0] == 0.0
    assert models.eternal_march_revives(march, 0.0, 1.0, 1706.0)[0] == 0.0
    total, parts = models.forced_revives([], [], 0.0, (2.5, "Eternal March 2.5/s"))
    assert total == 2.5 and parts == ["Eternal March 2.5/s"]
    assert models.forced_revives([], [], 0.0, None) == (0.0, [])


def test_eternal_march_revives_the_highest_life_fallen_first_and_clerics_only_skeletons():
    """MECHB42 (R33-15): Eternal March "Prioritises the most powerful minions first": its Life budget goes to the
    highest-Life fallen first, at most the dead waiting (the average-Life count is the upper row); a Skeletal Cleric
    revives only fallen Skeletons, so its rate above the Skeletons' share of deaths is lost (an OVERCOUNT before)."""
    march = models.Skill(models.ETERNAL_MARCH, group=3, level_stats={models.EM_WARD: 1000, models.EM_LIFE: 2000})
    pool = [("Zombie", 1000.0, 5.0), ("Brute", 6000.0, 2.0)]  # (budget 20,000 Life a use)
    rate, how = models.eternal_march_revives(march, 0.25, 1.0, 2000.0, pool)
    assert rate == pytest.approx(0.25 * (2 + 5)) and "Brute" in how  # (2 Brutes = 12,000, then 5 Zombies = 5,000 of 8,000)
    small = [("Zombie", 1000.0, 50.0), ("Brute", 6000.0, 3.0)]
    assert models.eternal_march_revives(march, 0.25, 1.0, 2000.0, small)[0] == pytest.approx(0.25 * (3 + 2))
    assert models.eternal_march_revives(march, 0.25, 1.0, 2000.0, [("Zombie", 1000.0, 0.0)])[0] == 0.0  # (none fallen)
    skeletons = models.Skill("Skeletal Warrior", summon={"limit": 2, "duration": 0, "persistent": True, "skeleton": True})
    clerics = models.Skill("Skeletal Cleric", summon={"limit": 2, "duration": 0, "persistent": True, "skeleton": True})
    zombies = models.Skill("Raise Zombie", summon={"limit": 6, "duration": 0, "persistent": True, "skeleton": False})
    army = [skeletons, clerics, zombies]
    assert models.cleric_revives(army) == pytest.approx(2 / 5.0)
    excess, how = models.cleric_excess(army, army, 0.5)  # (Skeletons are 4 of 10: at most 0.2 of 0.5 deaths a second)
    assert excess == pytest.approx(0.4 - 0.2) and "Skeletons" in how
    assert models.cleric_excess(army, army, 5.0)[0] == 0.0


def test_the_infernal_hound_ignites_the_boss_for_20_percent_of_its_life():
    """MECHB40 (an UNDERCOUNT: PoB reads neither of its stats): the Infernal Hound Ignites enemies within 2.5 m as though
    dealt Base Fire equal to 20% of its Life: 20% x 20% x Life through the boss's Fire resistance; only the strongest
    Ignite counts (beside an Infernal Legion minion's 10% and over the build's own); and it Ignites the boss all fight
    (a Reviving melee minion) for MECH-A's Ignited box."""
    hound = (models.INFERNAL_HOUND, 2000.0, models.HOUND_LIFE_SHARE)
    added, note = models.infernal_legion_model([hound], 25.0, 0.0)
    assert added == pytest.approx(0.2 * 0.2 * 2000 * 0.75) and note["label"].startswith("Infernal Hound")
    assert "2.5 m" in note["basis"] and "0 before" in note["basis"]
    brute = ("Skeletal Brute Minion", 5000.0)  # (10% of 5000 = 500 beats 20% of 2000 = 400)
    added, note = models.infernal_legion_model([hound, brute], 25.0, 0.0)
    assert added == pytest.approx(0.2 * 0.1 * 5000 * 0.75) and "Skeletal Brute" in note["basis"]
    assert models.infernal_legion_model([hound], 25.0, 100.0)[0] == 0.0  # (the build's own Ignite is stronger)
    skill = models.Skill(models.INFERNAL_HOUND, group=3, summon={"limit": 1, "persistent": True})
    share, how = models.infernal_legion_ignited([skill], None, {})
    assert share == 1.0


def test_unnamed_heartwood_is_a_labelled_no_change():
    """MECHB39: "Totems die 6 seconds after their Life is reduced to 0" acts only on totems the boss kills (not counted):
    a LOW note, no mod."""
    assert models.last_tremor_notes(["+1 to maximum number of Summoned Totems"]) == []
    notes = models.last_tremor_notes(["Totems die 6 seconds after their Life is reduced to 0"])
    assert notes[0]["value"] == "no change" and notes[0]["confidence"] == "LOW" and "R31-2" in notes[0]["basis"]


def test_a_side_projectile_spell_takes_its_chosen_press_rate_past_its_projectile_life():
    """MECHB39 (the manager 17:55, an UNDERCOUNT): Spark's useRates Duration (2.01 s) is its projectiles' life, so a
    chosen press rate counts (its speed the cap); no choice: once per that duration, as before; a non-Projectile skill
    with no limit takes a chosen rate above its floor too since MECHB74 (duration_press_rate)."""
    spark = {"name": "Spark", "duration": 2.0, "speed": 1.2, "projectile": True}
    assert models.press_use_rate(spark)[0] == pytest.approx(0.5)
    uses, how, _ = models.press_use_rate(spark, 1.0)
    assert uses == pytest.approx(1.0) and "projectiles' life" in how
    assert models.press_use_rate(spark, 3.0)[0] == pytest.approx(1.2)  # (its own speed)
    uses, how, _ = models.press_use_rate({**spark, "projectile": None}, 1.0)
    assert uses == pytest.approx(1.0) and "projectiles' life" not in how
    assert models.press_use_rate({**spark, "projectile": None}, 0.2)[0] == pytest.approx(0.5)  # (below the floor)


def test_the_minions_extra_projectile_chance_is_a_labelled_no_change_on_a_boss():
    """MECHB39: one Projectile of a group hits a target unless the skill shotguns (R29-1), and no player minion skill
    does: a note, no mod."""
    assert models.minion_projectile_notes(["Minions deal 10% increased Damage"]) == []
    notes = models.minion_projectile_notes(["Minions have +75% Surpassing chance to fire an additional Projectile"])
    assert notes[0]["value"] == "no change" and "R35-15" in notes[0]["basis"] and "0.75" in notes[0]["basis"]
    assert notes[0]["confidence"] == "MEDIUM"  # (MECHB45: R35-15's table, a spread is one group)


def test_full_salvo_and_demolitionist_count_the_ammo_and_grenades_the_build_fires_each_window():
    """MECHB43 (an UNDERCOUNT: PoB's DifferentAmmoFired / DifferentGrenadeFired only by config, 0): the main skill and each
    other ammo / grenade skill whose cooldown allows a use per window; triggered, Meta and long-cooldown ones not."""
    types = {"Permafrost Bolts": ["CrossbowAmmoSkill"], "Galvanic Shards": ["CrossbowAmmoSkill"],
             "Gas Grenade": ["Grenade"], "Explosive Grenade": ["Grenade"], "Oil Grenade": ["Grenade"],
             "Mortar Cannon": ["Grenade", "Meta"]}
    main = models.Skill("Permafrost Bolts", group=1, attack=True)
    skills = [main, models.Skill("Galvanic Shards", group=2, attack=True),
              models.Skill("Gas Grenade", group=3, attack=True, cooldown=5.0),
              models.Skill("Explosive Grenade", group=3, attack=True, triggered=True),
              models.Skill("Oil Grenade", group=4, attack=True, cooldown=12.0),
              models.Skill("Mortar Cannon", group=3)]
    texts = ["25% increased Damage with Crossbows for each type of Ammunition fired in the past 10 seconds",
             "Gain 4% of Damage as Extra Fire Damage for every different Grenade fired in the past 8 seconds"]
    mods, notes = models.ammo_grenade_counts(skills, main, set(), types.get, texts)
    # (MECHB44, POE2T4652: PoB's config placeholder already counts 1, so the mod is the count less 1; none at 1)
    assert {m["name"]: m["value"] for m in mods} == {"Multiplier:DifferentAmmoFired": 1}
    assert notes[0]["value"] == 2 and notes[1]["value"] == 1 and "placeholder" in notes[0]["basis"]
    none = models.ammo_grenade_counts([models.Skill("Spark", group=1, spell=True)], None, set(), types.get, texts)[0]
    assert {m["name"]: m["value"] for m in none} == {"Multiplier:DifferentAmmoFired": -1, "Multiplier:DifferentGrenadeFired": -1}
    assert "Explosive Grenade, Oil Grenade" in notes[1]["basis"] and "with only the main skill: 0" in notes[1]["basis"]
    assert models.ammo_grenade_counts(skills, main, set(), types.get, texts[:1])[0] == mods[:1]  # (no line: no count)
    assert models.ammo_grenade_counts(skills, main, set(), types.get, []) == ([], [])


def test_dark_effigy_fires_one_projectile_per_chaos_dot_debuff_type_not_pobs_one_more():
    """MECHB43 (R34-7; an OVERCOUNT: PoB's DPS MORE 100 per ChaosDebuff fires 1 + k a volley, the game k): Essence Drain
    and Contagion at their uptimes, Poison once, Decaying Hex (headline); none: no projectiles."""
    debuffs = [("Essence Drain", 1.5, "kept up"), ("Contagion", 0.5, "half the fight")]
    mods, notes = models.dark_effigy_model(debuffs, 2, 0.0, 1.0)
    want = {**models.raw_mod("DPS", "MORE", 100 * (2.5 / 3 - 1), "Vile Effusion"), models.HIT_CUT_PER_USE: 2.5 / 3}
    assert mods == [want]  # (MECHB53: a hits-a-use cut, MECH99's split)
    assert "2.50 a volley, not PoB's 3" == notes[0]["value"]
    assert models.dark_effigy_model([], 0, 0.0, 0.0)[0] == [{**models.raw_mod("DPS", "MORE", -100, "Vile Effusion"),
                                                            models.HIT_CUT_PER_USE: 0.0}]
    assert models.dark_effigy_model([("Essence Drain", 1.0, "")], 0, 0.0, 0.0)[0] == []  # (1 = PoB's 1: nothing)
    hexed = models.dark_effigy_model([("Essence Drain", 1.0, "")], 2, 1.0, 0.0)[1][0]
    assert "Decaying Hex not counting, 1.00" in hexed["basis"] and hexed["value"].startswith("2.00")


def test_mist_ravens_mirror_breaker_hits_once_a_cooldown_less_the_command_and_dive_time():
    """MECHB44 (an UNDERCOUNT: PoB had no minion for The Auspex's Mist Raven): Mirror Breaker's hit once each 12 s
    cooldown, less the Command's 1 s of the main skill and the dive's 1 s of the raven's drive-by."""
    dps, mods, notes = models.mist_raven_model({"AverageDamage": 1200.0, "Cooldown": 12.0}, 60.0, 24.0)
    # (RESEARCH35 R35-6: the dive takes its 2.666 s animation off the drive-by, / the minion's attack speed; MEDIUM)
    assert dps == pytest.approx(1200 / 12 - 60 / 12 - 24 * 2.666 / 12) and mods and notes[0]["confidence"] == "MEDIUM"
    assert "two hits a dive (LOW row)" in notes[0]["basis"]
    faster = models.mist_raven_model({"AverageDamage": 1200.0, "Cooldown": 12.0}, 60.0, 24.0, 2 / 1.5)[0]
    assert faster == pytest.approx(1200 / 12 - 60 / 12 - 24 * 2.666 / 2 / 12)  # (a minion attacking twice as fast)
    assert models.mist_raven_model({"AverageHit": 1200.0}, 0.0, 0.0)[0] == pytest.approx(100.0)  # (the 12 s default)
    zero, none, why = models.mist_raven_model({"AverageHit": 100.0}, 2400.0, 0.0)  # (a net loss: not pressed)
    assert zero == 0 and none == [] and "not pressed" in why[0]["basis"]
    assert models.mist_raven_model({}, 10.0, 0.0)[:2] == (0.0, [])
    # (the manager, 23:40: the drive-by's 1.0 s rate is the largest single assumption: its own note, a half-rate row)
    drive = models.mist_raven_model({"AverageHit": 1200.0, "baseDPS": 580.0}, 0.0, 580.0)[2]
    assert drive[0]["value"] == 580.0 and "435.0 DPS" in drive[0]["basis"] and "largest single assumption" in drive[0]["basis"]
    assert drive[0]["confidence"] == "MEDIUM" and drive[1]["label"].startswith("Mirror Breaker")  # (R35-5: 1.5 s, row 2.0 s)


def test_casting_cascade_counts_each_different_spell_cast_in_8_s_instant_ones_too():
    """MECHB44 (COV45's rows, an UNDERCOUNT: PoB parses the line only in part): 6% Cast Speed per different Spell."""
    main = models.Skill(name="Spark", spell=True, cast_time=0.7)
    others = [models.Skill(name="Flame Wall", spell=True, cast_time=0.0),  # (instant: counted, the line says any Spell)
              models.Skill(name="Frost Bomb", spell=True, cast_time=0.6, cooldown=10.0),  # (cooldown over 8 s: not)
              models.Skill(name="Arc", spell=True, cast_time=0.6, triggered=True)]  # (triggered: not)
    text = "6% increased Cast Speed for each different Spell you've Cast in the last eight seconds"
    mods, notes = models.different_spells_cast_speed([text, text.replace("6%", "4%")], [main] + others, main, set())
    assert mods == [models.line("1% increased Cast Speed", 20.0)] and notes[0]["value"] == 2
    assert models.different_spells_cast_speed(["6% increased Cast Speed"], [main], main, set()) == ([], [])


def test_unstable_bond_explodes_each_deaths_volatility_only_when_the_deaths_are_spaced_out(monkeypatch):
    """MECHB44 (MECH91's routing, an UNDERCOUNT: PoB reads no Volatility): 3 Volatility a Persistent Reviving minion
    Killed, from the build's own deaths; it explodes only D s after the last gain."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBC1: no Volatility in 1.0, test_r10_mechbc1)
    bond = "Gain 3 Volatility when an Allied Persistent Reviving Minion is Killed"
    mods, notes = models.unstable_bond_model([bond], (0.05, "Sacrifice"))  # (one every 20 s: Power up half the fight)
    assert mods == [models.line("Gain 1% of Damage as Extra Chaos Damage", 1.5)] and "100 per Volatility" in notes[0]["basis"]
    # (RESEARCH35 R35-8: each explosion's Power adds for its own 10 s: 3% x 10 x 0.2)
    assert models.unstable_bond_model([bond], (0.2, "x"))[0] == [models.line("Gain 1% of Damage as Extra Chaos Damage", 6.0)]
    fast, why = models.unstable_bond_model([bond, "Take no Damage from Volatility"], (1.0, "x"))  # (resets: never explodes)
    assert fast == [] and "never explodes" in why[0]["value"] and "100 per" not in why[0]["basis"]
    assert models.unstable_bond_model([bond], (0.0, "none"))[0] == []
    assert models.unstable_bond_model([bond, "Gain 1 Volatility on inflicting an Elemental Ailment"], (0.1, "x"))[0] == []
    assert models.unstable_bond_model(["Gain 3 Volatility"], (1.0, "x")) == ([], [])


def test_runic_tempering_backlashes_on_plated_hits_and_adds_the_plates_thorns():
    """MECHB44 (coverage section I, an UNDERCOUNT: PoB scores Runic Tempering 0 and leaves Serle's Grit's per-plate line
    unparsed): 4 plates cover 20 landed hits, one backlash per plated hit (at most one per 0.4 s), less the channel."""
    from builder.search import bosses
    stats = {"_boss": bosses.DEFAULT, "enemySkillTime": 1.0, "EvadeChance": 0, "EffectiveBlockChance": 0}
    landed = models.boss_hits.land_share(stats) / bosses.benefit_skill_time(stats)
    rate = {"PhysicalHitAverage": 1000.0}
    plate = "50 to 100 added Physical Thorns damage per Runic Plate"
    dps, mods, notes = models.runic_tempering_model(rate, [plate], stats, 10.0, "Boneshatter")
    cycle = 4.5 + max(5.0, 20 / landed)
    assert notes[0]["every"] == pytest.approx(cycle)
    backlash = 20 / (1 + 0.4 * landed) * 1000.0 / cycle  # (COV78-V10: random arrivals)
    assert "evenly spaced" in notes[0]["basis"]
    # (turn 4: the backlash is the added source; the channel's time is the main skill's own "less Damage")
    assert dps == pytest.approx(backlash) and notes[0]["value"] == pytest.approx(backlash - 10.0 * 4.5 / cycle, abs=0.06)
    held = 2.5 * 20 / (landed * cycle)
    assert mods[0] == models.line("50 to 100 Physical Thorns damage", held) and "MEDIUM-LOW" == notes[0]["confidence"]
    assert mods[-1] == {**models.line("1% less Damage", 100 * 4.5 / cycle, skill="Boneshatter"),
                        models.PLAYER_TIME_KEY: "Runic Tempering's channel"}  # (TIME2: the ledger reads it as time)
    lossy = models.runic_tempering_model({"PhysicalHitAverage": 1.0}, [], stats, 1e6)  # (the channel costs more)
    assert lossy[:2] == (0.0, []) and "not played" in lossy[2][0]["value"]
    # (with the plates it's played even at a loss: no flip-flop of PoB's Thorns group; the cost still charged)
    kept = models.runic_tempering_model({"PhysicalHitAverage": 1.0}, [plate], stats, 1e6, "Boneshatter")[1]
    assert kept[0]["line"].startswith("50 to 100") and kept[-1]["line"] == "1% less Damage"
    first = models.runic_tempering_model(None, [plate], stats, 10.0, "Boneshatter")  # (round 1: no Thorns hit yet)
    assert first[0] == 0 and "next resolve round" in first[2][0]["basis"]
    assert models.runic_tempering_model(None, [], stats, 0.0)[:2] == (0.0, [])  # (no Thorns, no plates: nothing)


def test_a_side_orb_fires_cast_bolts_only_while_you_stand_in_its_radius():
    """MECHB44 (the user's in-game test, 20 Nov: "orb of storms only fires a bolt when you yourself are standing in its
    radius"; every cast counted as near before: an OVERCOUNT): the near casts at the share the build stands in it."""
    roll = {"metres": 4.6, "seconds": 0.75}
    share, how = models.orb_stand_share(roll, 5.0, (0.2, "moving"))
    assert share == pytest.approx(0.8) and "UNVERIFIED" in how  # (a 4.6 m roll fits the 7.2 m circle: only the boss's moves)
    long_roll = models.orb_stand_share({"metres": 9.0, "seconds": 0.75}, 2.0, (0.0, ""))[0]
    assert long_roll == pytest.approx(1 - 1.5 / models.DODGE_EVERY)
    assert models.orb_stand_share(roll, 12.0, (0.0, ""))[0] == 0.0  # (beyond the reach plus the radius)
    orb = {"orbMaxHits": 6, "orbBoltFrequency": 4000, "duration": 12.0, "speed": 1.0}
    main = {"name": "Spark", "spell": True, "speed": 0.25}
    full = models.orb_cycle(orb, main, 0.0, near=True)
    half = models.orb_cycle(orb, main, 0.0, near=(0.5, "stands in it half the fight"))
    none = models.orb_cycle(orb, main, 0.0, near=False)
    assert none[1] < half[1] < full[1] and "stand in your Orb's radius" in half[2]["basis"]
    assert "casts/s near the Orb (a play strategy" in half[2]["basis"]  # (play_guide.ORB_NEAR_WORDS finds the row)


def test_the_orb_row_is_found_with_another_pressed_spell_near_it():
    """(MAINRULE5, FIX FOR TRAIN188 (e)) with Mana Tempest pressed beside Spark (POE2T35920: every build scored on Full DPS
    since MAINRULE2) orb_cycle's note puts the other Spells' casts between "casts/s" and "near the Orb"; the play guide's
    words still find it, and never the not-casting note."""
    from builder.search import play_guide

    orb = {"orbMaxHits": 6, "orbBoltFrequency": 4000, "duration": 12.0, "speed": 1.0}
    main = {"name": "Spark", "spell": True, "speed": 0.25}
    beside = models.orb_cycle(orb, main, 0.3, spells={"Mana Tempest": 0.51}, near=(0.45, "stands in it"))
    assert "Mana Tempest 0.51" in beside[2]["basis"] and play_guide.ORB_NEAR_WORDS in beside[2]["basis"]
    assert play_guide.ORB_NEAR_WORDS not in models.orb_cycle(orb, main, 0.0, near=False)[2]["basis"]


def test_the_sigil_and_rite_read_the_main_spend_the_mana_cap_charged(monkeypatch):
    """(MAINRULE5, FIX FOR TRAIN188 (e): an OVERCOUNT) Assumptions.mana_cap charges the main's Mana at its pace (press share
    x time share) and its cap is the share of THAT the income pays: POE2T35920's Spark beside a pressed Mana Tempest
    (time share 0.523, cap 0.725) read 51.7 x 0.725 = 37.4 Mana/s against ~19.4/s regeneration; at its pace 19.6/s."""
    from types import SimpleNamespace

    build = SimpleNamespace(mana_cap_scale=0.725, mana_cap_pace=0.523)
    assert models.mana_cap_paid_spend(build, 51.7) == pytest.approx(51.7 * 0.523 * 0.725)
    assert models.mana_cap_paid_spend(SimpleNamespace(mana_cap_scale=0.4), 50.0) == pytest.approx(20.0)  # (no pace yet)
    assert models.mana_cap_paid_spend(SimpleNamespace(), 50.0) == 50.0  # (no cap, no pace: PoB's)
    assert models.mana_cap_paid_spend(SimpleNamespace(mana_cap_scale=1.3, mana_cap_pace=1.2), 10.0) == 10.0  # (at most 1)
    monkeypatch.setattr(models, "MANA_CAP_PACE_READERS", False)
    assert models.mana_cap_paid_spend(build, 51.7) == pytest.approx(51.7 * 0.725)  # (the old reading)


def test_group_exception_model_spark_and_freezing_shards(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    # (MECHB45, R35-15) Spark: one cast's sparks hit a boss once per 0.66 s of their life, at most one per spark
    # (MECHB49, RESEARCH38 R38-13: one hit a cast on a lone boss, PoB's own; rows the wall's 2 and the cap)
    mods, notes = models.group_exception_model(SPARK, {"ProjectileCount": 9, "Duration": 2.0})
    assert mods == [] and notes[0]["value"] == "x1" and notes[0]["confidence"] == "LOW"
    assert "x2 (LOW)" in notes[0]["basis"] and "= x3" in notes[0]["basis"] and "ceil x4" in notes[0]["basis"]
    mods, notes = models.group_exception_model(SPARK, {"ProjectileCount": 9, "Duration": 0.5})
    assert mods == [] and notes[0]["value"] == "x1"
    shards = Skill("Freezing Shards", group=1, spell=True, cast_time=1.2)
    mods, notes = models.group_exception_model(shards, {"ProjectileCount": 6})  # (MECHB46, R36-5: 40% of the arc)
    assert notes[0]["value"] == "x2.4" and mods[0]["value"] == pytest.approx(140) and "x6" in notes[0]["basis"]
    mods, notes = models.group_exception_model(shards, {"ProjectileCount": 5})
    assert notes[0]["value"] == "x2" and mods[0]["value"] == pytest.approx(100)
    assert models.group_exception_model(Skill("Frostbolt", group=1, spell=True), {"ProjectileCount": 3}) == ([], [])
    assert models.group_exception_model(SPARK, {"ProjectileCount": 9}, {models.GROUP_EXCEPTION_ENTRY}) == ([], [])


def test_crossbow_sequence_model():
    # (MECHB45, R35-15; probe POE2T4663: PoB counts one of a crossbow skill's projectiles)
    hvr = Skill("High Velocity Rounds", group=1, attack=True)
    mods, notes = models.crossbow_sequence_model(hvr, {"ProjectileCount": 3})
    assert [m["value"] for m in mods] == [pytest.approx(200), pytest.approx(20)]
    assert notes[0]["value"] == "x2.500" and notes[0]["confidence"] == "MEDIUM"
    assert models.crossbow_sequence_model(hvr, {"ProjectileCount": 1}) == ([], [])
    mods, notes = models.crossbow_sequence_model(Skill("Rapid Shot", group=1, attack=True), {"ProjectileCount": 3})
    assert mods == [] and notes[0]["value"] == "x1.000" and "x2.500" in notes[0]["basis"]
    assert models.crossbow_sequence_model(Skill("Permafrost Bolts", group=1, attack=True), {"ProjectileCount": 9}) == ([], [])


def test_bonestorm_circle_drops_the_full_channel():
    # (MECHB45, R31-11) Spells firing in a circle: one spike a release on a lone boss, so PoB's one stands
    bone = Skill("Bonestorm", group=1, spell=True, level_stats={"base_number_of_allowed_bone_storm_projectiles": 20})
    full = models.bonestorm_model(bone)
    assert models.bonestorm_circle(["Spells fire 4 additional Projectiles"], *full) == full
    mods, notes = models.bonestorm_circle(["Spells fire Projectiles in a circle"], *full)
    assert mods == [] and notes[0]["value"] == "x1 (PoB's)" and "20 spikes" in notes[0]["basis"]


def test_shapeshift_every_second_strike_feeds_empowered_lines(monkeypatch):
    # (MECHB45, COV47's routing) half a Shapeshift Strike's uses boosted; boosted Attacks count as Empowered
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHB118: the 0.5 reading; 1.0 adds the Ancestors' more, below)
    shred = Skill("Shred", group=1, attack=True, melee=True)
    texts = ["Every second Strike Skill you use while Shapeshifted is Ancestrally Boosted",
             "Empowered Attacks deal 40% increased Damage"]
    types = {"Attack", "Melee", "Strike", "Shapeshift"}
    mods, notes = models.ancestral_boost_model(texts, {"Speed": 2.0}, [shred], shred, types)
    assert [m["scale"] for m in mods] == [pytest.approx(20)] and notes[0]["value"] == "50% of Shred's uses boosted"
    mods, _ = models.ancestral_boost_model(texts, {"Speed": 2.0, "ExertedAttackUptimeRatio": 30}, [shred], shred, types)
    assert [m["scale"] for m in mods] == [pytest.approx(8)]  # (the share above PoB's own 30% Empowered uptime)
    assert models.ancestral_boost_model(texts, {"Speed": 2.0}, [shred], shred, {"Attack", "Melee", "Strike"}) == ([], [])
    monkeypatch.delenv("POE2_RULES")  # (MECHB118, 1.0.0 line 864: both Ancestors at 50% less on the 50% boosted, R101-55)
    mods, _ = models.ancestral_boost_model(texts, {"Speed": 2.0}, [shred], shred, types)
    assert models.raw_mod("Damage", "MORE", 50.0, "Shred", tag="ancestral-boost") in mods  # (MISSING12, A67-649: the spirits' line says whose it is)


def test_bond_limit_mods_hand_pob_the_doubled_limit_under_the_left_out_tag():
    # (MECHB45, COV47's routing) PoB's own per-totem reads at Ancestral Bond's doubled limit; the models' reads skip it
    totem = Skill("Shockwave Totem", group=2, totem_limit=3, totem_limit_own=1)
    mods, notes = models.bond_limit_mods([totem], ["Your Totem Limit is doubled"])
    assert mods == [models.raw_mod("ActiveTotemLimit", "BASE", 3, "Shockwave Totem", tag=models.TOTEM_ONE_TAG)]
    assert "3 -> 6" in notes[0]["value"]
    assert models.bond_limit_mods([totem], []) == ([], [])
    one = Skill("Shockwave Totem", group=2, totem_limit=3, totem_limit_own=1)
    sup = Skill("Ancestral Warrior Totem", group=2, support_stats={models.TOTEM_ONE_STAT: 1})
    assert models.bond_limit_mods([one, sup], ["Your Totem Limit is doubled"]) == ([], [])


def test_entry_cut_scale_takes_one_groups_entry_off_a_shared_name():
    # (MECHB45, GEM26) two "Ice Fragments" rows: cutting one group's 91 leaves the other's 104 whole
    rows = [{"name": "Ice Fragments", "dps": 104.0, "count": 1}, {"name": "Ice Fragments", "dps": 91.0, "count": 1},
            {"name": "Lightning Arrow", "dps": 61.0, "count": 1}]
    scale = models.entry_cut_scale(rows, "Ice Fragments", 91.0)
    assert scale * 195.0 == pytest.approx(104.0)
    assert models.entry_cut_scale(rows, "Ice Fragments", 500.0) == 0.0
    assert models.entry_cut_scale(rows, "Spark", 10.0) == 1.0


def test_oil_barrage_volley_model():
    # (MECHB46) a plain use: a 350% wind-up, then one group of 3 projectiles that all hit: 3 hits in 4.5 attack times
    oil = Skill("Oil Barrage", group=1, attack=True, stat_set="Base")
    sets = [{"label": "Base", "TotalDPS": 100.0}, {"label": "Oil Ground", "TotalDPS": 0.0},
            {"label": "Empowered", "TotalDPS": 160.0}]
    mods, notes = models.oil_barrage_volley_model(oil, {"ProjectileCount": 3}, sets, 0.0)
    assert [m["name"] for m in mods] == ["SkillAttackTime"] and mods[0]["value"] == pytest.approx(50)
    assert notes[0]["value"] == "x0.667"
    # (MECHD28, R102-10 (1): the extra projectiles take no time: 5 hits in 4.5; rows 3.5 + 5/3 and the old 6.5)
    mods, notes = models.oil_barrage_volley_model(oil, {"ProjectileCount": 5}, sets, 0.0)
    assert notes[0]["value"] == "x1.111" and "x0.968" in notes[0]["basis"] and "x0.769" in notes[0]["basis"]
    # half the time Empowered at PoB's rate: (0.5 x 100 x 2/3 + 0.5 x 160) / (0.5 x 100 + 0.5 x 160)
    mods, notes = models.oil_barrage_volley_model(oil, {"ProjectileCount": 3}, sets, 0.5)
    assert float(notes[0]["value"][1:]) == pytest.approx((50 / 1.5 + 80) / 130, abs=1e-3)
    assert models.oil_barrage_volley_model(Skill("Oil Grenade", group=1), {"ProjectileCount": 3}, sets, 0.0) == ([], [])
    assert models.channel_windup_model(oil, 1.0, 4.0, 2.0, 0.5) == ([], [])


def test_shield_wave_model():
    # (MECHB46) a lone Unique boss's 20 Power: 4 Shield Waves a cry, capped by the Shield Attack hits in its 8 s
    row = {"speed": 0.125, "warcryPower": 20}
    mods, notes = models.shield_wave_model(row, 0.0, 2.0, "main")
    assert mods[0]["skill"] == "Shield Wave" and mods[0]["value"] == pytest.approx(0.5)
    mods, _ = models.shield_wave_model(row, 0.0, 0.25, "main")  # 2 hits in the window
    assert mods[0]["value"] == pytest.approx(0.25)
    mods, notes = models.shield_wave_model(row, 0.0, 0.0, "none")
    assert mods[0]["value"] == 0 and "with one, up to 0.50/s" in notes[0]["play"]
    mods, _ = models.shield_wave_model({"speed": 0.125, "warcryPower": 200}, 0.0, 9.0, "main")  # the 50 Power cap
    assert mods[0]["value"] == pytest.approx(1.25)
    assert models.shield_wave_model({"speed": 0.0, "warcryPower": 20}, 0.0, 2.0, "main") == ([], [])


def test_side_trigger_keep():
    # (MECHB46, GEM26's sweep) Warcries' granted triggered skills at the rate the build feeds them
    assert models.side_trigger_keep("Combust", 0.125, 8.0, 0.0, 0.0, False)[0] == 0.0  # (a lone boss: no deaths)
    assert models.side_trigger_keep("Combust", 0.125, 8.0, 0.5, 0.0, False)[0] == pytest.approx(0.5)
    assert models.side_trigger_keep("Combust", 0.0625, 8.0, 0.5, 0.0, False)[0] == pytest.approx(0.25)
    assert models.side_trigger_keep("Volcanic Eruption", 0, 8, 0, 0.4, True)[0] == pytest.approx(0.4)
    assert models.side_trigger_keep("Volcanic Eruption", 0, 8, 0, 0.4, False)[0] == 0.0
    assert models.side_trigger_keep("Volcanic Steps", 0, 8, 0, 0.4, True)[0] == 0.0


def test_unarmed_area_reads_facebreakers_line_per_intelligence():
    """MECHB47: PoB parses it only in part; read as AreaOfEffect INC on Unarmed Attacks, from Intelligence."""
    mods, notes = models.unarmed_area_model(["1% increased Area of Effect for Unarmed Attacks per 10 Intelligence"],
                                            {"Int": 255})
    assert mods[0]["name"] == "AreaOfEffect" and mods[0]["value"] == 25 and mods[0]["condition"] == "Unarmed"
    assert mods[0]["keywordFlags"] == ["Attack"] and notes[0]["confidence"] == "HIGH"
    assert models.unarmed_area_model(["1% increased Area of Effect for Unarmed Attacks per 10 Intelligence"], {"Int": 5}) == ([], [])


def test_explosive_rhythm_cycles_cooldown_stacks_then_fervour():
    """MECHB47: Trarthan Cannon's lines: 10 stacks at rising Cooldown Recovery, then 10 s of no cooldown and +1 projectile."""
    main = models.Skill("Frag Grenade", group=1)
    texts = ["Gain 1 Explosive Rhythm every 3 times you use a Grenade Skill",
             "Remove all Explosive Rhythm on reaching 10 to gain Explosive Fervour for 10 Seconds"]
    row = {"speed": 0.5, "cooldown": 2.0, "castRate": 1.5, "repeats": 1}
    mods, notes = models.explosive_rhythm_model(main, texts, row, 1.0, 1, 1)
    build = sum(3 / min(1.5, 0.5 * (1 + 0.1 * s)) for s in range(10))
    want = (30 + 10 * 1.5 * 2) / ((build + 10) * 0.5)
    assert mods[0]["value"] == pytest.approx(100 * (want - 1), abs=0.01) and "x" in notes[0]["value"]
    assert models.explosive_rhythm_model(main, texts[:1], row, 1.0, 1, 1) == ([], [])


def test_a_flask_that_cannot_be_used_manually_runs_at_its_trigger_only():
    """MECHC48 (COV50's find, an OVERCOUNT before): Opportunity, a Life flask that "Cannot be Used manually" and is "Used
    when you release a skill with Perfect Timing", is used by that trigger alone (as a Charm is): 0 with no Perfect
    Timing skill, capped by the releases a second with one; a flask without the line keeps its charge rate."""
    from dataclasses import replace

    from builder.search.flasks import Charges, uptime, uses_per_second
    life = {"kind": "Flask", "chargesUsed": 10, "duration": 4, "lifeTotal": 800}
    raw = chr(10).join(["Opportunity", "Ultimate Life Flask", "Effect is not removed when Unreserved Life is Filled",
                        "Cannot be Used manually", "Used when you release a skill with Perfect Timing"])
    rich = Charges(flask=5.0)
    assert uptime(life, rich, "Life", raw) == 0.0  # (no Perfect Timing skill: never used)
    assert uptime(life, rich, "Life", raw.replace("Cannot be Used manually" + chr(10), "")) == 1.0  # (drunk by hand)
    timed = replace(rich, perfect_main_rate=0.05)  # (one perfect release every 20 s: 4 s of 20)
    assert uptime(life, timed, "Life", raw) == pytest.approx(0.2)
    assert uses_per_second(life, timed, raw, "Life")[0] <= 0.05 + 1e-9


def test_reveries_constant_life_flask_never_reaches_your_minions():
    """MECHC49 (an OVERCOUNT for Reverie + Umbilicus Immortalis): Reverie's stat
    non_unique_life_flasks_always_applied_with_no_instant_recovery_only_to_you keeps its constant Life flask on you
    alone, and its "Cannot use Life Flasks" leaves no other use, so flasks.minion_uptime is 0 under it (flasks.uptime
    reads 1.0 there); elsewhere the flask's own uptime."""
    from builder.search.flasks import Charges, minion_uptime, uptime

    info = {"kind": "Flask", "unique": False, "duration": 4.0, "chargesUsed": 10, "chargesMax": 60}
    reverie = Charges(life_flask_constant=True, life_flask_unusable=True)
    assert uptime(info, reverie, "Life") == 1.0 and minion_uptime(info, reverie) == 0.0
    plain = Charges(flask=1.0)
    assert minion_uptime(info, plain) == pytest.approx(uptime(info, plain, "Life"))


def test_commanding_rage_old_reading_counts_the_damage_line_again(monkeypatch):
    """MECHB104: POE2_COMMANDING_RAGE_POB=0 (the row): the tool adds the Damage line PoB already counts (the double count)."""
    monkeypatch.setattr(models, "COMMANDING_RAGE_POB", set())
    mods, _ = models.commanding_rage(["Every Rage also grants you 1% increased Minion Damage"], 30.0)
    assert {m["line"]: m["scale"] for m in mods} == {"Minions deal 1% increased Damage": 30.0}
