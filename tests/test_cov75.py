"""COV75 (R10, the pre-1.0 mechanics push): unique items' 1.0 lines and the ledger's 0.5 / 1.0 wording. Pure (no PoB)."""
from __future__ import annotations

import pytest

from builder.data import tool_uniques, tool_uniques_for_rules
from builder.search import conditions, models

NEB_10_LINE = "Attacks consume an Endurance Charge to gain 150% of Damage as extra Chaos Damage"


# --- Nebuloch (1.0.0 lines 286-288) -----------------------------------------------------------------------------------
def _nebuloch(rows):
    return next(r for r in rows if r["name"] == "Nebuloch")


def test_nebuloch_offers_its_1_0_text_under_the_1_0_rules(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw = _nebuloch(tool_uniques_for_rules())["raw"]
    assert NEB_10_LINE in raw and "(40-75)% increased Critical Hit Chance" in raw
    assert "Attacks consume an Endurance Charge to Critically Hit" not in raw  # (no longer on new drops)
    assert _nebuloch(tool_uniques_for_rules())["replaces"] is True


def test_nebuloch_keeps_its_0_5_text_under_the_0_5_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _nebuloch(tool_uniques_for_rules())["raw"] == _nebuloch(tool_uniques())["raw"]
    assert "Attacks consume an Endurance Charge to Critically Hit" in _nebuloch(tool_uniques_for_rules())["raw"]


def test_the_1_0_line_is_not_the_0_5_forced_crit_line():
    assert not conditions.NEBULOCH_CRIT.match(NEB_10_LINE)
    assert models.NEBULOCH_CHAOS_10.match(NEB_10_LINE)
    assert models.NEBULOCH_CHAOS_10.match("Attacks consume an Endurance Charge to gain 150% of Damage with Hits as Extra "
                                          "Chaos Damage")
    assert not models.NEBULOCH_CHAOS_10.match("Attacks consume an Endurance Charge to Critically Hit")


def test_nebuloch_chaos_at_the_share_of_uses_finding_a_charge():
    mods, notes = models.nebuloch_chaos_model([NEB_10_LINE], "Boneshatter", (0.6, "Endurance from X", 0.8, 0.75))
    assert len(mods) == 1
    assert mods[0]["name"] == "DamageGainAsChaos" and mods[0]["type"] == "BASE"
    assert mods[0]["value"] == pytest.approx(models.NEBULOCH_CHAOS_GAIN_10 * 0.6)
    assert notes[0]["entry"] == models.NEBULOCH_CHAOS_ENTRY
    assert "row" in notes[1]["label"] and "+120.0%" in notes[1]["value"]  # (only hits spend: 150 x 0.8)


def test_nebuloch_chaos_without_the_charge_flow_is_0_and_said():
    mods, notes = models.nebuloch_chaos_model([NEB_10_LINE], "Boneshatter", None)
    assert mods == [] and notes and "not read yet" in notes[0]["value"]
    assert models.nebuloch_chaos_model(["Adds 1 to 2 Chaos damage"], "Boneshatter", (1.0, "")) == ([], [])


def test_the_ledger_entry_feeds_the_1_0_line_to_its_model():
    from builder.ledger import model_entry

    entry = model_entry(NEB_10_LINE)
    assert entry is not None and entry.id == models.NEBULOCH_CHAOS_ENTRY


# --- Blackflame (1.0.0 line 381) --------------------------------------------------------------------------------------
@pytest.mark.parametrize("line", ["Withered you inflict also increases Fire Damage taken",  # (0.5)
                                  "Withered you inflict also increases Fire Hit Damage taken",  # (1.0, provisional)
                                  "Withered you inflict also increased Fire Hit Damage Taken"])
def test_blackflames_line_is_read_in_both_wordings(line):
    from builder.ledger import translate

    entry, out = translate(line)
    assert entry.id == "uniques-blackflame-withered-fire-taken"
    assert out == ["Enemies take 5% increased Elemental Damage from your Hits for each Withered you have inflicted on them"]


# --- Aftershock chance lines at 1.0: "Surpassing" (1.0.0 lines 838, 617, 1779) ----------------------------------------
@pytest.mark.parametrize("line, entry_id", [
    ("35% Surpassing chance for Slam Skills you use yourself to cause an additional Aftershock", "aftershock-chance"),
    ("25% chance for Slam Skills you use yourself to cause an additional Aftershock", "aftershock-chance"),
    ("10% Surpassing chance for Mace Slam Skills you use yourself to cause an additional Aftershock", "aftershock-chance-mace"),
    ("15% Surpassing chance for Shapeshift Slam Skills you use yourself to cause an additional Aftershock",
     "aftershock-chance-shapeshift"),
    ("20% Surpassing chance for Slam Skills to cause an additional Aftershock", "aftershock-chance-any")])
def test_aftershock_chance_lines_read_in_both_wordings(line, entry_id):
    from builder.ledger import translate

    entry, out = translate(line)
    assert entry.id == entry_id and out and "more DPS" in out[0]


# --- Empire's Grasp (1.0.0 lines 408-411) and Gloomform (250-252): 1.0 texts for new drops ------------------------------
def test_empires_grasp_loses_its_global_physical_line_at_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = {r["name"]: r for r in tool_uniques_for_rules()}
    assert "Global Physical Damage" not in rows["Empire's Grasp"]["raw"]
    assert "Knockback direction is reversed" in rows["Empire's Grasp"]["raw"]
    assert "Smoke Cloud" not in rows["Gloomform"]["raw"]
    assert "(100-150)% increased Evasion and Energy Shield" in rows["Gloomform"]["raw"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    rows = {r["name"]: r for r in tool_uniques_for_rules()}
    assert "(10-20)% increased Global Physical Damage" in rows["Empire's Grasp"]["raw"]
    assert "Smoke Cloud" in rows["Gloomform"]["raw"]
