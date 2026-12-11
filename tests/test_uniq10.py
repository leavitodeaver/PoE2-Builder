"""R10 UNIQ10: three 1.0 mechanics THE USER asked about (11 Dec): Benevolence's Chaos Incarnate keystone, the Commander
Sword's Rally, Pragmatism's Wildwood Empowerment. Pure tests (no PoB); tests/test_uniq10_pob.py has the real-PoB checks
(probes POE2T21150 / 21151)."""

from __future__ import annotations

from builder import preview
from builder.ledger import item_lines, translate
from builder.ledger.coverage import preview_unique_gaps
from builder.request.schema import BuildRequest
from builder.search import items10

CHAOS_INCARNATE = ["Convert 100% of Physical Damage of Attack Skills to Chaos Damage",
                   "Convert 100% of Lightning Damage of Attack Skills to Chaos Damage",
                   "Convert 100% of Cold Damage of Attack Skills to Chaos Damage",
                   "Convert 100% of Fire Damage of Attack Skills to Chaos Damage",
                   "LedgerSkillType:Attack Your Chaos Damage can Ignite",
                   "LedgerSkillType:Attack Ignite you inflict deals Chaos Damage instead of Fire Damage"]


def _benevolence() -> dict:
    return next(r for r in preview.unique_rows() if r["name"] == "Benevolence")


def test_chaos_incarnate_is_every_attack_type_to_chaos_and_chaos_attack_ignites():
    """KeywordPopups 593 (1.0): 100% of Attack Damage to Chaos; Chaos from Attacks feeds Flammability and Ignite; attack
    Ignites deal Chaos. Every line is for attacks only (spells untouched: probe POE2T21150)."""
    entry, lines = translate("Chaos Incarnate")
    assert entry.id == "uniq10-chaos-incarnate" and entry.on_items
    assert item_lines(lines) == CHAOS_INCARNATE


def test_benevolence_is_a_1_0_unique_with_the_game_files_lines():
    row = _benevolence()
    body = row["raw"].splitlines()
    assert body[:4] == ["Benevolence", "Commander Sword", "LevelReq: 54", "Implicits: 1"]
    assert body[4] == "Rallies for (10-12)% of Weapon Damage"  # (the base's implicit)
    for line in ("+(10-15)% to Critical Hit Chance", "Adds (73-157) to (271-367) Chaos damage",
                 "(200-300)% increased Magnitude of Ignite inflicted with this weapon", "Chaos Incarnate"):
        assert line in body
    assert "Benevolence" not in preview._uniques_file()["left_out_for_now"]
    assert preview.on(BuildRequest())  # (1.0 rules, the default: the preview's uniques are in the item list)


def test_benevolence_is_left_out_under_the_0_5_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not preview.on(BuildRequest())


def test_each_line_pob_ignores_on_benevolence_has_its_stand_in():
    """The audit's gap rows for the preview unique (coverage.preview_unique_gaps) reach the ledger (Context.corrected_raw
    adds a translated gap line's stand-ins). Tear Through Reality has no skill data yet: no stand-in (an UNDERCOUNT)."""
    gaps = preview_unique_gaps()["Benevolence"]
    found = {line: (t[0].id if (t := translate(line)) else None) for line in gaps}
    assert found["Chaos Incarnate"] == "uniq10-chaos-incarnate"
    assert found["Rallies for (10-12)% of Weapon Damage"] == "uniq10-rally"
    assert found["(200-300)% increased Magnitude of Ignite inflicted with this weapon"] == \
        "uniq10-ignite-magnitude-this-weapon"
    assert translate("(200-300)% increased Magnitude of Ignite inflicted with this weapon")[1] == \
        ["LedgerSkillType:Attack (200-300)% increased Magnitude of Ignite"]


def test_rally_is_pobs_main_hand_weapon_damage_aura_for_allies():
    assert translate("Rallies for (10-12)% of Weapon Damage")[1] == [items10.RALLY_STANDIN_10]
    assert translate("Rallies for 35% of Weapon Damage")[1] == [
        "Allies in your Presence gain added Attack Damage equal to 35% of your Main Hand Weapon's Damage"]


def test_a_commander_sword_rallies_under_1_0_only(monkeypatch):
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", "0.5")
    base = next(b for b in GameData().bases if b["name"] == "Commander Sword")
    assert "Rallies" not in (items10.base_10(base).get("implicit") or "")
    monkeypatch.delenv("POE2_RULES", raising=False)
    implicit = items10.base_10(base)["implicit"].splitlines()
    assert implicit == ["Rallies for (10-12)% of Weapon Damage", items10.RALLY_STANDIN_10]
