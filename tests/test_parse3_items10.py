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
