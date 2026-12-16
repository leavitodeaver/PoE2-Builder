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
