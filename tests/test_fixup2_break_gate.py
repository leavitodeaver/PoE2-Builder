"""(FIXUP2, GEMR2's gate find; an UNDERCOUNT) The Armour Break step opens on the main skill's OWN break stats (Armour
Breaker's gem), not only on text lines. Pure: no PoB."""

from __future__ import annotations

from pathlib import Path

from builder.search.conditions import BREAK_STATS, own_break_lines


def test_the_main_skills_own_break_stats_are_lines():
    skills = [{"name": "Armour Breaker", "levelStats": {"armour_break_physical_damage_%_dealt_as_armour_break": 150},
               "supportStats": {}},
              {"name": "Other", "levelStats": {"apply_X_armour_break_on_hit": 9}}]
    assert own_break_lines(skills, "Armour Breaker") == ["Break Armour equal to 150% of Physical Damage dealt"]
    assert own_break_lines(skills, "Nobody") == []
    skills[0]["disabled"] = True
    assert own_break_lines(skills, "Armour Breaker") == []


def test_zero_and_unrelated_stats_open_nothing():
    skills = [{"name": "Main", "levelStats": {"apply_X_armour_break_on_hit": 0, "some_other_stat": 5},
               "supportStats": {"base_skill_effect_duration": 1000}}]
    assert own_break_lines(skills, "Main") == []
    assert "apply_X_armour_break_on_hit" in BREAK_STATS


def test_the_gate_reads_them():
    source = (Path(__file__).resolve().parents[1] / "builder" / "search" / "conditions.py").read_text(encoding="utf-8")
    gate = source[source.index('elif (any(ARMOUR_BREAK_LINE.search(line["text"]) for line in lines)'):]
    gate = gate[:gate.index("raw = self.build.call")]
    assert "own_break_lines(" in gate
