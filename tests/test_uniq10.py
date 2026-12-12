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


def test_a_worn_benevolence_carries_chaos_incarnates_lines():
    """(AUDIT82 A67-172) The item the search wears (Context.corrected_raw, the 1.0 rules) adds Chaos Incarnate's PoB lines:
    the keystone is counted through this ledger entry (MODEL14's model was reverted, MODEL16 f159cf081)."""
    from builder.search.context import Context, make_payload

    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter")))
    row = _benevolence()
    lines = ctx.corrected_raw(row["name"], row["raw"]).split("\n")
    assert "Chaos Incarnate" in lines
    for line in CHAOS_INCARNATE:
        assert line in lines, line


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


# ---- Wildwood Empowerment (Pragmatism, 1.0): builder/search/wildwood10.py -------------------------------------------

def test_wildwood_has_the_25_bonuses_of_the_1_0_buffs():
    from builder.search import wildwood10

    assert len(wildwood10.BONUSES) == 25
    assert wildwood10.BONUSES["The Black Cat"] == ("Lightning Damage of Enemies Hitting you is Unlucky",)  # (value -1)
    assert wildwood10.BONUSES["Ruby Charm"] == ("+20% to Fire Resistance", "5% less Fire Damage taken")
    assert "The Fall of the Axe" in wildwood10.BONUSES


def test_wildwood_is_pushed_under_1_0_only():
    from builder.search import wildwood10

    assert wildwood10.lua_call(False) == 'BRIDGE_R10.setWildwood("", { })'
    on = wildwood10.lua_call(True)
    assert on.startswith('BRIDGE_R10.setWildwood("Grants Wildwood Empowerment Bonuses based on your Charms", {')
    assert '["Breath of the Mountains"] = {"Gain a Power Charge every 10 seconds"}' in on


def test_pragmatism_carries_its_1_0_lines():
    text = items10.UNIQUE_TEXT_10["Pragmatism"]
    assert {"Cannot use Charms", "+(1-3) Charm Slots", "Grants Wildwood Empowerment Bonuses based on your Charms"} \
        <= set(text[2])
    assert ("Charms use no Charges", None) in text[1]


class _Build:
    def __init__(self, answer):
        self.answer = answer

    def call(self, method, **_):
        assert method == "wildwoodSlots"
        return self.answer


def test_wildwood_fills_the_builds_charm_slots_though_none_is_usable():
    from builder.search import wildwood10

    assert wildwood10.charm_slots(_Build({"active": True, "slots": 3, "bonuses": {}}), 0) == 3
    assert wildwood10.charm_slots(_Build({"active": False, "slots": 0, "bonuses": {}}), 2) == 2
    assert wildwood10.notes(_Build({"active": False, "slots": 0, "bonuses": {}})) == []


def test_wildwood_notes_say_how_each_line_is_counted():
    from builder.search import wildwood10

    rows = wildwood10.notes(_Build({"active": True, "slots": 3, "bonuses": [
        {"slot": 1, "key": "Ruby Charm", "lines": ["+20% to Fire Resistance"], "applied": [True]},
        {"slot": 3, "key": "Breath of the Mountains", "lines": ["Gain a Power Charge every 10 seconds"], "applied": [False]},
        {"slot": 2, "key": "Golden Charm", "lines": ["Damage of Rare and Unique enemies Hitting you is Unlucky"],
         "applied": [False]}]}))
    values = {r["label"]: r["value"] for r in rows}
    assert "counted (PoB)" in values["Wildwood Empowerment (Charm 1: Ruby Charm)"]
    assert "timed Power Charges" in values["Wildwood Empowerment (Charm 3: Breath of the Mountains)"]
    assert "UNVERIFIED" in values["Wildwood Empowerment (Charm 2: Golden Charm)"]
    assert "UNVERIFIED" in values["Wildwood Empowerment: what is not modelled"]
