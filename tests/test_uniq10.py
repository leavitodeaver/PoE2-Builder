"""R10 UNIQ10: three 1.0 mechanics THE USER asked about (11 Dec): Benevolence's Chaos Incarnate keystone, the Commander
Sword's Rally, Pragmatism's Wildwood Empowerment. Pure tests (no PoB); tests/test_uniq10_pob.py has the real-PoB checks
(probes POE2T21150 / 21151)."""

from __future__ import annotations

import pytest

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
        ["Attacks with this Weapon have (200-300)% increased Magnitude of Ignite"]  # (A67-160: its own hand only)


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
    # (FIXUP9: STALE in part: under the 1.0 rules GameData now reads the 1.0 overlay's dump (data10.active()), whose
    # Commander Sword carries "Rallies ..." itself (game-27464856 Data/Bases/sword.lua 134); the 0.5 dump's base fed to
    # the overlay path came back with no implicit (KeyError). The base is read under the rules in force. The stand-in
    # line is still expected: FIXUP9 found base_10's overlay branch drops it (CODE BUG, UNDERCOUNT, routed to ITEMS).)
    base = next(b for b in GameData().bases if b["name"] == "Commander Sword")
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


# ---- AUDIT82 A67-158: Pragmatism's charms can't be used: no on-use effect in any of the four charm-use models ---------

def _charm_build(raw: str, texts: list[str]):
    from types import SimpleNamespace

    def call(name, **_):
        if name == "flaskData":
            return {"results": [{"kind": "Charm"}]}
        if name == "sourceLines":
            return {"lines": [{"text": t} for t in texts]}
        if name == "getConfig":
            return {"input": {"conditionStationary": False}}
        raise AssertionError(name)

    charm = SimpleNamespace(name="Probe Charm", raw=raw)
    return SimpleNamespace(call=call, equipped={"Charm 1": charm}, groups=lambda: [])


def _hook(monkeypatch, build, unusable: bool):
    from builder.search import assumptions, flasks

    # a use every 4 s when usable (free_charm_uses answers after the shared check, so only the check can stop it)
    monkeypatch.setattr(flasks, "free_charm_uses", lambda info, gain, raw: (0.25, "probe"))
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, b: flasks.Charges(charms_unusable=unusable)))
    hook = assumptions.Assumptions.__new__(assumptions.Assumptions)
    hook.build = build
    return hook


def test_charms_unusable_comes_from_the_builds_line_in_either_wording():
    from builder.search import flasks

    assert flasks.CHARMS_UNUSABLE.match("Cannot use Charms") and flasks.CHARMS_UNUSABLE.match("Charms cannot be Used")
    assert not flasks.CHARMS_UNUSABLE.match("Charms use no Charges")
    assert flasks.uses_per_second({"kind": "Charm"}, flasks.Charges(charms_unusable=True), "", None)[0] == 0.0
    assert flasks.charms_usable(flasks.Charges()) and not flasks.charms_usable(flasks.Charges(charms_unusable=True))


@pytest.mark.parametrize("unusable", [False, True])
def test_ward_on_charm_use_counts_no_use_of_an_unusable_charm(monkeypatch, unusable):
    texts = ["Recover 20 Runic Ward when a Charm is used"]
    hook = _hook(monkeypatch, _charm_build("Rarity: Normal\nRuby Charm", texts), unusable)
    out = hook.ward_feeds(texts, None, [], [], [])
    assert out["charm_uses"] == (0.0 if unusable else 0.25)


@pytest.mark.parametrize("unusable", [False, True])
def test_charm_income_counts_no_use_of_an_unusable_charm(monkeypatch, unusable):
    hook = _hook(monkeypatch, _charm_build("Rarity: Normal\nRuby Charm\nRecover 50 Life when Used", []), unusable)
    (name, _raw, rate, how), = hook.charm_use_rows()
    assert rate == (0.0 if unusable else 0.25) and (("can't be used" in how) == unusable)


@pytest.mark.parametrize("unusable", [False, True])
def test_consecrated_ground_counts_no_use_of_an_unusable_charm(monkeypatch, unusable):
    from builder.search import assumptions

    monkeypatch.setattr(assumptions, "group_uses", lambda b, gem: None)
    build = _charm_build("Rarity: Unique\nSanguis Heroum\nCreates Consecrated Ground on use", [])
    mods, notes = _hook(monkeypatch, build, unusable).consecrated_ground()
    if unusable:
        assert mods == [] or all(m.get("scale", 0) == 0 for m in mods)
    else:
        assert mods and any(m.get("scale", 0) > 0 for m in mods)


@pytest.mark.parametrize("unusable", [False, True])
def test_es_recharge_on_charm_use_counts_no_use_of_an_unusable_charm(monkeypatch, unusable):
    from builder.search import flasks
    from builder.search.recovery import Income

    seen = {}
    monkeypatch.setattr(flasks, "es_recharge_starts",
                        lambda texts, charms, mana: (seen.setdefault("charms", charms), (0.0, ""))[1])
    build = _charm_build("Rarity: Normal\nProbe\nEnergy Shield Recharge starts on use", [])
    _hook(monkeypatch, build, unusable).es_flask_income(Income(), [], [])
    assert [c[2] for c in seen["charms"]] == [0.0 if unusable else 0.25]


def test_wildwood_notes_ask_the_bridge_only_when_the_build_has_the_line():
    from builder.search import wildwood10

    class Silent:
        def call(self, method, **_):
            raise KeyError(method)  # (a stand-in build: no bridge read)

    assert wildwood10.notes(Silent(), ["+20% to Fire Resistance"]) == []


# ---- AUDIT82 nit C3: Benevolence's base at 1.0's numbers (items10.weapon_bases_10; A67-174: BASE_GAME_10 dropped) ------

def test_the_commander_sword_has_its_1_0_numbers_under_1_0_only(monkeypatch):
    from builder.data import GameData

    def numbers():
        base = next(b for b in GameData().bases if b["name"] == "Commander Sword")
        weapon = items10.base_10(base)["weapon"]
        return weapon["PhysicalMin"], weapon["PhysicalMax"], weapon["AttackRateBase"]

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert numbers() == (40, 54, 1.45)  # (game WeaponTypes 18: 690 ms; PoB 1.0 export Bases/sword.lua 136)
    row = items10.base_overrides_10()["Commander Sword"]  # (A67-174: RECHECK1B's whole row also has CritChanceBase / Range)
    assert {k: row[k] for k in ("PhysicalMin", "PhysicalMax", "AttackRateBase")} == {"PhysicalMin": 40, "PhysicalMax": 54,
                                                                                   "AttackRateBase": 1.45}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert numbers() == (36, 60, 1.5) and items10.base_overrides_10() == {}


# ---- AUDIT82 R1: the Rally implicit once, with or without PoB's 1.0 bases (the data10 overlay) -------------------------

def test_the_rally_implicit_is_added_once_whether_or_not_the_base_already_carries_it(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rally = "Rallies for (10-12)% of Weapon Damage"
    plain = {"name": "Commander Sword", "type": "One Hand Sword", "weapon": {}}  # (PoB 0.5's base: no implicit)
    overlay = {**plain, "implicit": rally}  # (pob-data-1_0 Bases/sword.lua 134: the 1.0 base carries it)
    for base in (plain, overlay):
        lines = items10.implicit_10(base)["implicit"].split("\n")
        assert lines.count(rally) == 1 and lines.count(items10.RALLY_STANDIN_10) == 1, lines
    # applied twice (a base read through implicit_10 again): still once each
    again = items10.implicit_10(items10.implicit_10(plain))["implicit"].split("\n")
    assert again.count(rally) == 1 and again.count(items10.RALLY_STANDIN_10) == 1
