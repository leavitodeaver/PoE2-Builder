"""PARSE3 (16 Dec 2026): 1.0 item lines PoB 0.5 can't read. Pure: the translations and models. Real-PoB proof: the
entries' notes / workers/PARSE3.report.md (scratch/parse3/probe1.py)."""

from __future__ import annotations

import pytest

from builder import ledger


@pytest.mark.parametrize("line, stand", [
    ("40% increased Mana Cost Efficiency of Curses", "40% increased Mana Cost Efficiency of Curse Skills"),
    ("(40-60)% increased Mana Cost Efficiency of Curses", "(40-60)% increased Mana Cost Efficiency of Curse Skills"),
])
def test_curse_cost_efficiency_becomes_pobs_curse_skills_wording(line, stand):
    found = ledger.translate(line)
    assert found is not None and found[0].id == "parse3-curse-mana-cost-efficiency" and found[1] == [stand]
    assert found[0].on_items


@pytest.mark.parametrize("line", [
    "41% increased Cold Damage if you've collected a Cold Infusion in the past 8 seconds",  # 1.0 wording
    "59% increased Fire Damage if you've collected a Fire Infusion in the last 8 seconds",  # 0.5 wording
])
def test_the_genesis_tree_belt_line_reaches_its_infusion_model_in_both_wordings(line):
    from builder.search import assumptions

    m = assumptions.INFUSION_COLLECTED_DAMAGE.search(line)
    assert m and float(m.group(4)) == 8
    entry = ledger.model_entry(line)
    assert entry is not None and entry.id == "model-read-cov50-infusion-collected-damage"


def test_evasion_chaos_line_gives_pob_evasion_applied_to_chaos_hits():
    from builder.search import parse3_lines

    texts = ["45% of Evasion Rating also grants Chaos Damage reduction", "+100 to Evasion Rating",
             "50% of Evasion Rating also grants Elemental Damage reduction"]  # (PoB reads the Elemental one itself)
    mods, notes = parse3_lines.evasion_chaos_model(texts)
    assert len(mods) == 1 and mods[0]["name"] == "EvasionAppliesToChaosDamageTaken"
    assert mods[0]["type"] == "BASE" and mods[0]["value"] == 45
    assert notes and "45%" in notes[0]["label"]
    assert parse3_lines.evasion_chaos_model(["+100 to Evasion Rating"]) == ([], [])
    for line in ("(40-50)% of Evasion Rating also grants Chaos Damage reduction",
                 "45% of Evasion Rating also grants Chaos Damage reduction"):
        entry = ledger.model_entry(line)
        assert entry is not None and entry.id == "parse3-model-evasion-chaos"


def test_bleed_life_factor_is_the_renewal_life_capped_at_the_fight():
    import math

    from builder.search import parse3_lines

    assert parse3_lines.bleed_life_factor(0.0, 8.0, 60.0) == 1.0
    x = 0.158 * 8.0
    assert parse3_lines.bleed_life_factor(0.158, 8.0, 600.0) == pytest.approx(math.expm1(x) / x)
    assert parse3_lines.bleed_life_factor(5.0, 8.0, 60.0) == pytest.approx(60.0 / 8.0)  # (held all fight: the cap)
    assert parse3_lines.bleed_life_factor(1e-6, 8.0, 60.0) == pytest.approx(1.0, abs=1e-4)


def test_bleed_refresh_model_reads_the_weapon_hits_and_says_zero_without_bleeding():
    from builder.search import parse3_lines

    line = "Hits have 15% chance to refresh Bleeding Duration"
    read = {"Speed": 1.389784074, "HitChance": 76, "BleedDuration": 8, "BleedDPS": 9.05, "DualWieldDoubleHits": False}
    mods, notes = parse3_lines.bleed_refresh_model([("item:Weapon 1", line)], {"Weapon 1"}, read, "Eviscerate", True, 600.0)
    assert len(mods) == 1 and mods[0]["name"] == "EnemyBleedDuration" and mods[0]["type"] == "MORE"
    assert mods[0]["skill"] == "Eviscerate" and mods[0]["value"] == pytest.approx(101.34, abs=0.05)  # (POE2T29702)
    # two weapons alternating, the line on one: half the refreshing hits
    half, _ = parse3_lines.bleed_refresh_model([("item:Weapon 1", line)], {"Weapon 1", "Weapon 2"}, read, "Eviscerate",
                                               True, 600.0)
    assert 0 < half[0]["value"] < mods[0]["value"]
    both, _ = parse3_lines.bleed_refresh_model([("item:Weapon 1", line)], {"Weapon 1", "Weapon 2"},
                                               {**read, "DualWieldDoubleHits": True}, "Eviscerate", True, 600.0)
    assert both[0]["value"] == mods[0]["value"]
    for args in ((read | {"BleedDPS": 0}, "Eviscerate", True), (read, "Spark", False), (read, None, False)):
        got, why = parse3_lines.bleed_refresh_model([("item:Weapon 1", line)], {"Weapon 1"}, args[0], args[1], args[2], 600.0)
        assert got == [] and why and why[0]["value"] == "+0"
    assert parse3_lines.bleed_refresh_model([("item:Ring 1", line)], {"Weapon 1"}, read, "Eviscerate", True, 600.0) == ([], [])
    entry = ledger.model_entry("Hits have (10-15)% chance to refresh Bleeding Duration")
    assert entry is not None and entry.id == "parse3-model-bleed-refresh"


def test_the_assumptions_hook_puts_pobs_mods_back_after_its_read():
    """The model's read runs setAssumptions without its own mod; apply() skips an unchanged list, so the hook must restore
    the last pass's mods (POE2T29701 read 8 s with the mod sent, before the restore)."""
    import inspect

    from builder.search import assumptions

    src = inspect.getsource(assumptions.Assumptions.models)
    at = src.index("parse3_lines.BLEED_REFRESH_TAG")
    assert 'build.call("setAssumptions", mods=self.mods or [], fields=[])' in src[at:at + 600]


def test_tailwind_from_combo_is_the_builds_combo_rate():
    from builder.search import parse3_lines

    line = "Gain 1 Tailwind after expending a total of 10 Combo"
    got = parse3_lines.tailwind_combo_gains([line], lambda: ([(0.18, 4, "Tempest Bell")], ["Tempest Bell 0.180 uses/s"]))
    assert len(got) == 1 and got[0][0] == pytest.approx(0.072)
    zero = parse3_lines.tailwind_combo_gains([line], lambda: ([], []))
    assert zero[0][0] == 0 and "no Combo skill" in zero[0][1]
    assert parse3_lines.tailwind_combo_gains(["Gain Tailwind on Skill use"], lambda: 1 / 0) == []
    entry = ledger.model_entry(line)
    assert entry is not None and entry.id == "parse3-model-tailwind-combo"


def test_tailwind_model_sums_the_combo_gains():
    from builder.search import models

    stats = {"Speed": 1.0, "CritChance": 0.0}
    mods, notes = models.tailwind_model([], stats, None, gains=[(0.5, "from Combo")])
    assert notes and notes[0]["value"] > 0 and "from Combo" in notes[0]["basis"]
    assert models.tailwind_model([], stats, None, gains=[(0.0, "no Combo")])[0] == []


def test_fractional_tailwind_stacks_reach_pob_past_its_multiplier_floor():
    """PoB's ModStore floors a Multiplier tag's value: 0.4 stacks as Multiplier:Tailwind read 0 (POE2T29704); the whole
    stacks go as the Multiplier, the fraction as its per-stack effects (POE2T29705: movement 0.866 -> 0.867)."""
    from builder.search import models

    assert models.tailwind_stack_mods(0.0) == []
    part = {(m["name"], tuple(m.get("modFlags") or ())): m["value"] for m in models.tailwind_stack_mods(0.4)}
    assert "Multiplier:Tailwind" not in {k[0] for k in part}
    assert part[("Speed", ("Attack",))] == pytest.approx(0.8) and part[("Speed", ("Cast",))] == pytest.approx(0.8)
    assert part[("Evasion", ())] == pytest.approx(4.0) and part[("MovementSpeed", ())] == pytest.approx(0.4)
    assert part[("DeflectEffect", ())] == pytest.approx(0.4)
    both = models.tailwind_stack_mods(3.5)
    assert both[0]["name"] == "Multiplier:Tailwind" and both[0]["value"] == 3 and len(both) == 6
    whole = models.tailwind_stack_mods(10.0)
    assert len(whole) == 1 and whole[0]["value"] == 10


def test_bleed_refresh_counts_only_the_hands_the_main_skill_hits_with():
    """AUDIT97 A67-323a: two weapons held, but the skill hits with the main hand only (PoB's OffHand pass empty): the
    sword in the main hand gets all the hits, one in the off hand none."""
    from builder.search import parse3_lines

    line = "Hits have 15% chance to refresh Bleeding Duration"
    read = {"Speed": 1.389784074, "HitChance": 76, "BleedDuration": 8, "BleedDPS": 9.05, "DualWieldDoubleHits": False,
            "MainHandHitChance": 76}
    alone, _ = parse3_lines.bleed_refresh_model([("item:Weapon 1", line)], {"Weapon 1"}, read, "Eviscerate", True, 600.0)
    main, _ = parse3_lines.bleed_refresh_model([("item:Weapon 1", line)], {"Weapon 1", "Weapon 2"}, read, "Eviscerate",
                                               True, 600.0)
    assert main[0]["value"] == alone[0]["value"]
    off, why = parse3_lines.bleed_refresh_model([("item:Weapon 2", line)], {"Weapon 1", "Weapon 2"}, read, "Eviscerate",
                                                True, 600.0)
    assert off == [] and why[0]["value"] == "+0"
    both = {**read, "OffHandHitChance": 70}
    half, _ = parse3_lines.bleed_refresh_model([("item:Weapon 1", line)], {"Weapon 1", "Weapon 2"}, both, "Eviscerate",
                                               True, 600.0)
    assert 0 < half[0]["value"] < alone[0]["value"]


@pytest.mark.parametrize("element", ["Cold", "Fire", "Lightning"])
def test_plain_weapon_penetration_becomes_the_attacks_with_this_weapon_form(element):
    """POE2T29708 / 29709: PoB leaves "Hits" over and drops the line; the Attacks form reads whole ({Hand}Attack):
    Rain of Arrows with a Fire bow 118.5 -> 118.5 raw, 154.7 with the stand-in."""
    for value in ("20", "(15-25)"):
        found = ledger.translate(f"Hits with this Weapon Penetrate {value}% {element} Resistance")
        assert found is not None and found[0].id == f"parse3-local-weapon-pen-{element.lower()}"
        assert found[1] == [f"Attacks with this Weapon Penetrate {value}% {element} Resistance"]
    frozen = ledger.translate("Hits with this Weapon Penetrate 50% Cold Resistance against Frozen Enemies")
    assert frozen[0].id == "parse1-local-cold-pen-vs-frozen"


def test_original_sin_zeroes_the_bosss_chaos_resistance_only_in_your_presence():
    """POE2T29709: Essence Drain 341.1 -> 454.8 with the boss at 1 m (Presence 4 m), +0 at 5 m and 90 m."""
    from builder.search import parse3_lines

    line = "Chaos Resistance of Enemies in your Presence is 0"
    mods, notes = parse3_lines.chaos_res_zero_model([line], {"_boss_in_presence": True, "_boss_presence_how": "at 1 m"})
    assert mods and mods[0]["name"] == "ChaosResist" and mods[0]["type"] == "OVERRIDE" and mods[0]["value"] == 0
    assert mods[0]["enemy"] is True and mods[0]["tag"] == parse3_lines.CHAOS_RES_ZERO_TAG
    out, why = parse3_lines.chaos_res_zero_model([line], {"_boss_in_presence": False, "_boss_presence_how": "at 5 m"})
    assert out == [] and why[0]["value"] == "+0" and "5 m" in why[0]["basis"]
    assert parse3_lines.chaos_res_zero_model(["Chaos Resistance is zero"], {"_boss_in_presence": True}) == ([], [])
    entry = ledger.model_entry(line)
    assert entry is not None and entry.id == "parse3-model-presence-chaos-res-zero"


def test_lucky_ambushing_dagger_hits_are_pobs_lucky_chance_at_the_ambush_share():
    """POE2T29710 (Viper Strike, Shroud + Conceal: 24% of uses Ambush): LuckyHitsChance 24.5, TotalDPS 5.798 -> 5.987."""
    from builder.preview import stealth

    line = "Damage of Ambushing Hits with this weapon is Lucky"
    mods, notes = stealth.stealth_side_lines([line], {"ambush": 0.25, "alert": 0.0, "stealth": 0.0}, "Viper Strike")
    assert len(mods) == 1 and mods[0]["line"] == "1% chance for damage with hits to be lucky"
    assert mods[0]["scale"] == pytest.approx(25.0) and mods[0]["skill"] == "Viper Strike"
    assert notes and "ambush" in notes[0]["label"]
    none, _ = stealth.stealth_side_lines([line], {"ambush": 0.0, "alert": 0.0, "stealth": 0.0}, "Viper Strike")
    assert none == []


def test_hits_that_freeze_bleed_at_the_builds_own_freeze_share():
    """POE2T29711 (Ice Strike, a ring with 10% Bleed): BleedChancePerHit 10 -> 10.0013 (its few Freezes), back to 10."""
    from builder.search import parse3_lines

    line = "Hits that Freeze targets always inflict Bleeding"
    mods, notes = parse3_lines.freeze_bleed_model([line], 0.2, "Freezes", 2.0, 10.0, 5.0, "Ice Strike")
    assert mods[0]["line"] == "1% chance to inflict Bleeding" and mods[0]["skill"] == "Ice Strike"
    assert mods[0]["scale"] == pytest.approx(100 * 0.1 * 0.9) and mods[0]["tag"] == parse3_lines.FREEZE_BLEED_TAG
    none, why = parse3_lines.freeze_bleed_model([line], 0.0, "no Freeze", 2.0, 10.0, 5.0, "Ice Strike")
    assert none == [] and why[0]["value"] == "+0"
    full, _ = parse3_lines.freeze_bleed_model([line], 0.2, "Freezes", 2.0, 100.0, 5.0, "Ice Strike")
    assert full == []
    assert parse3_lines.freeze_bleed_model([], 0.2, "", 2.0, 10.0, 5.0, "Ice Strike") == ([], [])


def test_aggravate_on_freeze_is_a_freeze_event_cycle_for_the_aggravate_model():
    from builder.search import models, parse3_lines

    cycle = parse3_lines.freeze_aggravate_cycle(0.25, "Freezes")
    assert cycle[1] == pytest.approx(4.0) and cycle[4] is True and cycle[2] == 0.0
    assert parse3_lines.freeze_aggravate_cycle(0.0, "none")[1] == 0.0
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "BleedDuration": 5.0, "BleedChancePerHit": 50,
             "PhysicalHitAverage": 100.0, "PhysicalCritAverage": 150.0}
    mods, notes = models.aggravate_model([], stats, {"Attack"}, cycles=[cycle])
    assert mods and notes and notes[0]["value"] != 0
    assert models.aggravate_model([], stats, {"Attack"}, cycles=[parse3_lines.freeze_aggravate_cycle(0.0, "")]) == ([], [])


def test_bow_rain_line_is_read_by_mechr1_only_not_parse3():
    """AUDIT97 A67-326 (the manager's choice, 16 Dec): mech-r1 c30ebecbe (mechr1.bow_rain_projectiles) keeps "Bow Rain
    Skills fire N% increased number of Projectiles"; PARSE3's copy (a76a4b824) is removed so the merged branches give
    ProjectileCount MORE 50 once, not twice (x2.25). On parse-3 alone nothing reads it; once merged, one ledger model
    entry (mech-r1's) and one hook. The merged tree was checked with git merge-tree (workers/PARSE5.report.md)."""
    import inspect
    import re

    from builder.search import assumptions, parse3_lines

    line = "Bow Rain Skills fire 50% increased number of Projectiles"
    assert not [k for k, v in vars(parse3_lines).items() if isinstance(v, re.Pattern) and v.match(line)]
    assert not hasattr(parse3_lines, "bow_rain_model")
    assert "BOW_RAIN_MORE" not in inspect.getsource(assumptions.Assumptions.models)
    readers = [e.id for e in ledger.entries() if e.raw.get("model") and e.matches(line)]
    assert len(readers) <= 1 and "parse3-model-bow-rain-arrows" not in readers
