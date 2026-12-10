"""(R10 NEWS3, the manager 10 Dec 15:20; THE USER confirmed Giant's Blood frees the off hand) Giant's Blood beside 1.0's
Two Hand Swords (1.0.0 line 53): game_rules.yaml rules_1_0.off_hand.passive_exceptions, beside every Two Hand Mace row.
Named only, as the mace rows; Two Hand Axes stay out (1.0 doesn't release them: UNVERIFIED, a recheck line)."""
from __future__ import annotations

import pytest

from builder.data import rules as rules_module
from builder.data.prices import PriceFeed
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons

SKILL = "Shockwave Totem"  # (an attack whose weaponTypes list both Two Hand Swords and Two Hand Maces)


def context(**request) -> Context:
    return Context(make_payload(BuildRequest(name="t", level=90, **request), PriceFeed().table(None, refresh=False)))


def pairs(rules) -> set[tuple[str, str]]:
    return {(r["main_hand"], r["off_hand"]) for r in rules.passive_exceptions if r["passive"] == "Giant's Blood"}


def test_every_two_hand_mace_pair_has_its_two_hand_sword_pair_under_the_1_0_rules(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    got = pairs(rules_module.rules())
    for main, off in {p for p in got if p[0] == "Two Hand Mace"}:
        assert ("Two Hand Sword", "Two Hand Sword" if off == "Two Hand Mace" else
                "One Hand Sword" if off == "One Hand Mace" else off) in got, off
    assert {("Two Hand Sword", "Two Hand Mace"), ("Two Hand Mace", "Two Hand Sword")} <= got  # (cross-family, LOW)
    assert not any("Axe" in main or "Axe" in off for main, off in got)  # (axes stay out: not released in 1.0)
    rows = [r for r in rules_module.rules().passive_exceptions if r["main_hand"] == "Two Hand Sword"]
    assert rows and all(r.get("named_only") and r.get("confidence") for r in rows)
    assert {r["confidence"] for r in rows if "Mace" in r["off_hand"] or r["off_hand"] == "Dagger"} == {"low"}


def test_the_0_5_rules_keep_only_the_mace_rows_and_the_preview_switch_adds_the_swords(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    rules_module.set_preview(False)
    assert not any(main == "Two Hand Sword" for main, _ in pairs(rules_module.rules()))
    rules_module.set_preview(True)
    try:
        assert ("Two Hand Sword", "Shield") in pairs(rules_module.rules())
    finally:
        rules_module.set_preview(False)


def test_a_duelist_naming_two_hand_sword_and_shield_gets_that_pair_with_giants_blood(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    shield = context(class_name="Duelist", main_skill=SKILL, weapon_type="Two Hand Sword", offhand="shield")
    got = {(s.class_name, s.weapon, s.offhand, s.requires_passive) for s in enumerate_skeletons(shield, [SKILL])[0]}
    assert got and all(c == "Duelist" for c, *_ in got)
    assert {(w, o, p) for _c, w, o, p in got} == {("Two Hand Sword", "Shield", "Giant's Blood")}
    weapon = context(class_name="Duelist", main_skill=SKILL, weapon_type="Two Hand Sword", offhand="weapon")
    offs = {s.offhand for s in enumerate_skeletons(weapon, [SKILL])[0] if s.requires_passive == "Giant's Blood"}
    assert {"Sceptre", "Two Hand Sword", "One Hand Sword"} <= offs
    open_search = context(class_name="Duelist", main_skill=SKILL)
    assert not any(s.requires_passive == "Giant's Blood" for s in enumerate_skeletons(open_search, [SKILL])[0])


@pytest.mark.parametrize("off", ["Shield", "Focus", "Sceptre", "One Hand Sword", "Dagger"])
def test_the_one_handed_1_0_classes_reach_the_off_hand_rules(off, monkeypatch):
    """The manager's check: the 1.0 weapon classes (Dagger, One / Two Hand Sword) reach game_rules' off hands at all."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    r = rules_module.rules()
    if off != "Dagger":
        assert off in r.off_hands("One Hand Sword")
    assert r.off_hands("Two Hand Sword") == ()  # (two-handed: an off hand only through Giant's Blood)
    assert "Dagger" in r.off_hands("Dagger") and r.weapon_in_game("Two Hand Sword") and not r.weapon_in_game("Two Hand Axe")
