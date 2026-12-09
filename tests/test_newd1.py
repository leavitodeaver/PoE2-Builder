"""R10 NEWD1: the Duelist's new 1.0 skills (1.0.0 lines 48-76) as gem rows in builder/preview/gems.json, on under the 1.0
rules (builder/rules10.py). Numbers: poe2db's datamined 1.0 gem pages read 8 Dec 2026 (provisional until the 11 Dec game
files). The pure tests need no PoB; the last one boots PoB (the probe server or the queue)."""
from __future__ import annotations

import pytest

from builder import preview
from builder.preview.lua import installer
from builder.request.schema import BuildRequest

NEW = {"Slicing Winds": (5, 100, 110), "Rending Dash": (13, 141, 90), "Cyclone": (20, 78, 330),
       "Blade Plunge": (13, 155, 150)}


def _row(name: str) -> dict:
    return next(r for r in preview.gem_rows() if r["name"] == name)


def test_the_new_duelist_rows_carry_poe2dbs_1_0_numbers_and_their_gaps():
    for name, (level, damage, speed) in NEW.items():
        row = _row(name)
        model = row["model"]
        assert (model["shown_level"], model["damage_pct"], model["attack_speed_pct"]) == (level, damage, speed), name
        assert any("poe2db.tw" in s and "8 Dec 2026" in s for s in row["sources"]), name
        assert any("1.0.0.md line" in s for s in row["sources"]), name
        assert "provisional" in row["confidence"] and row["not_modelled"], name
        assert row["grantedEffectId"] in installer()
    assert _row("Rending Dash")["model"]["cooldown"] == 4.5
    assert _row("Blade Plunge")["weaponTypes"] == ["Two Hand Sword"]  # "Requires: Single Two Hand Sword"
    cyclone = _row("Cyclone")["model"]
    assert ["active_skill_attack_speed_+%_final_while_dual_wielding", -35] in cyclone["constantStats"]
    assert "skill_double_hits_when_dual_wielding" in cyclone["stats"]
    assert "skill_double_hits_when_dual_wielding" in _row("Slicing Winds")["model"]["stats"]
    # the explosions Blade Plunge is built around are an UNDERCOUNT, said, not dropped silently
    assert any("explosions" in n and "UNDERCOUNT" in n for n in _row("Blade Plunge")["not_modelled"])


def test_the_new_rows_are_offered_under_the_1_0_rules_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert preview.on(BuildRequest()) and set(NEW) <= set(preview.option_lists()["skills"])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not preview.on(BuildRequest())


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    made = PobEngine()
    yield made
    made.close()


def _stats(engine, skill: str, items: list[str]) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    for raw in items:
        engine.call("addItem", raw=raw)
    engine.call("addSkillGroup", text=skill, main=True)
    return engine.call("stats", fields=["TotalDPS", "Speed"])


def test_pob_scores_the_new_duelist_skills(engine):
    preview.install(engine, BuildRequest(preview_1_0=True))
    two_hand = ["Rarity: Normal\nCorroded Longsword\n"]  # (a Two Hand Sword base PoB holds)
    for name in NEW:
        assert _stats(engine, f"{name} 13/0 1", two_hand)["TotalDPS"] > 0, name


def test_the_knights_four_garbled_nodes_have_their_english_names():
    """poe2db's Knight page re-read 8 Dec 2026: the 4 nodes knight.json held as machine-translated are in English now."""
    import json

    knight = json.loads((preview.HERE / "knight.json").read_text(encoding="utf-8"))
    names = {n["name"] for n in knight["nodes"]}
    assert {"Empowered Attack Damage", "Oathsworn", "Glory Generation (second)", "Lead the Crusade"} <= names
    assert not any("Chinese" in n["name"] or "machine-translated" in n["confidence"] for n in knight["nodes"])
    assert "1.0.0 line 51" in knight["source"]
