"""The game-rules table (builder/data/game_rules.yaml): what the game allows where PoB is looser.
Needs the game-data dump."""

from __future__ import annotations

from pathlib import Path

import pytest

from builder.data import GameData
from builder.data.rules import rules
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload


@pytest.fixture(scope="module", autouse=True)
def data() -> GameData:
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")


def test_off_hands_follow_the_game_not_pob():
    table = rules()
    # Martial weapons dual wield only with the same class; spears and wands never go in the off
    # hand; a sceptre goes beside a one-hander but not beside another sceptre
    assert table.off_hand_weapons("One Hand Mace") == ("Sceptre", "One Hand Mace")
    assert table.off_hand_weapons("Spear") == ("Sceptre",)
    assert table.off_hand_weapons("Wand") == ("Sceptre",)
    assert table.off_hand_weapons("Sceptre") == ()
    assert table.off_hands("Bow") == ("Quiver",)
    assert table.off_hands("Two Hand Mace") == table.off_hands("Staff") == table.off_hands(None) == ()
    every = {t for offs in table.off_hand.values() for t in offs}
    assert not every & table.unreleased and "Spear" not in every and "Wand" not in every


def test_classes_not_in_the_game_and_unique_only_bases_are_never_normal_or_rare(data, monkeypatch):
    table = rules()
    assert {"Claw", "Flail", "Two Hand Axe"} <= table.unreleased
    # (R10 NEWD1) 1.0 releases swords and daggers (1.0.0 lines 52-53, 79-113); 0.5's rules hold them back
    assert not {"Dagger", "One Hand Sword", "Two Hand Sword"} & table.unreleased
    monkeypatch.setenv("POE2_RULES", "0.5")
    # (TRAIN171) a fresh 0.5 process: the preview switch an earlier 1.0 Context set (NEWD1: on under 1.0) is off
    monkeypatch.setattr("builder.data.rules._preview", False)
    assert {"Dagger", "One Hand Sword", "Two Hand Sword"} <= rules().unreleased
    monkeypatch.delenv("POE2_RULES")
    assert {"Spear", "One Hand Mace", "Talisman"} <= table.released and not table.released & table.unreleased
    assert set(data.weapon_types) <= table.released | table.unreleased  # every PoB weapon class is decided
    ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    normal = {o.name for options in ctx.item_options.values() for o in options if not o.unique}
    assert "Golden Visage" not in normal and "Golden Mantle" not in normal
    assert not [o for options in ctx.item_options.values() for o in options if not o.unique and o.type in table.unreleased]
    assert "Runeforged Barbed Spear" in normal  # an ordinary base stays


def test_1_0_releases_daggers_swords_and_traps_only(data, monkeypatch):
    """R10 REL1: under the 1.0 rules (the default) Dagger, both Swords and Trap are in the game (1.0.0 lines 52, 53, 83,
    84); Claws, Axes and Flails stay out (the manager's ruling: the notes never release them); POE2_RULES=0.5 keeps
    0.5.5's table."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    table = rules()
    assert table.patch == "1.0.0"
    assert {"Dagger", "One Hand Sword", "Two Hand Sword", "TrapTool"} <= table.released  # (TrapTool: PoB's / NEWS1's type)
    assert table.unreleased == {"Claw", "Flail", "One Hand Axe", "Two Hand Axe"}
    assert not table.released & table.unreleased
    assert table.off_hand_weapons("Dagger") == ("Sceptre", "Dagger")
    assert table.off_hand_weapons("One Hand Sword") == ("Sceptre", "One Hand Sword")
    assert table.off_hands("Two Hand Sword") == table.off_hands("TrapTool") == ()
    assert table.off_hand_weapons("One Hand Mace") == ("Sceptre", "One Hand Mace")  # 0.5.5's rows unchanged
    ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    assert not [o for options in ctx.item_options.values() for o in options if not o.unique and o.type in table.unreleased]
    # (A67-4) the 0.5 data's special / non-drop bases of the 1.0 classes are never offered; the rest are labelled
    keyblade = next(b for b in data.bases if b["name"] == "Keyblade")
    diamond = next(b for b in data.bases if b["name"] == "Diamond")  # (not_for_sale too, but a craftable jewel)
    cutlass = next(b for b in data.bases if b["name"] == "Cutlass")
    assert not table.normal_base_ok(keyblade) and table.normal_base_ok(diamond) and table.normal_base_ok(cutlass)
    normal = {o.name for options in ctx.item_options.values() for o in options if not o.unique}
    assert not {"Keyblade", "Ethereal Blade", "Energy Blade One Handed", "Energy Blade Two Handed"} & normal
    assert "provisional until the 11 Dec 2026 game data" in table.provisional_note("One Hand Sword")
    assert table.provisional_note("One Hand Mace") is None
    from builder.report.checklist import checklist

    rows = checklist({"gear": {"Weapon 1": {"name": "Cutlass", "base": "Cutlass", "type": "One Hand Sword",
                                            "unique": False, "rare": True}}})
    assert [r["kind"] for r in rows if r["kind"] == "1.0 provisional *"] == ["1.0 provisional *"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    monkeypatch.setattr("builder.data.rules._preview", False)  # (TRAIN171) as above: a fresh 0.5 process
    assert rules().patch == "0.5.5" and not rules().weapon_in_game("Dagger")
    assert rules().provisional_note("One Hand Sword") is None and rules().normal_base_ok(diamond)


def test_items_that_pin_a_stat_are_never_proposed_under_a_floor_on_it(data):
    table = rules()
    assert table.blocked_floors("Veil of the Night\nYou have no Elemental Resistances") == {
        "resists.fire", "resists.cold", "resists.lightning"}
    assert table.blocked_floors("Cannot have Energy Shield") == {"energy_shield"}
    assert table.blocked_floors("+20 to maximum Life") == set()
    payload = make_payload(BuildRequest(main_skill="Spark"))
    payload["unique_prices"] = {"Veil of the Night": [1.0, 50], "Kaom's Heart": [1.0, 50]}
    with_floors = Context(payload)  # the default resistance floors are 75
    names = {o.name for options in with_floors.item_options.values() for o in options if o.unique}
    assert "Veil of the Night" not in names and "Kaom's Heart" in names
    payload = make_payload(BuildRequest(main_skill="Spark", floors={"resists": {}, "spare_spirit": 30}))
    payload["unique_prices"] = {"Veil of the Night": [1.0, 50], "Kaom's Heart": [1.0, 50]}
    names = {o.name for options in Context(payload).item_options.values() for o in options if o.unique}
    assert "Veil of the Night" in names and "Kaom's Heart" not in names
    # A unique the request requires is still found (unique_option doesn't filter)
    assert with_floors.unique_option("Veil of the Night") is not None


def test_a65_35_claws_axes_flails_claim_carries_two_sources():
    """AUDIT65 A65-35: the 1.0 'Claws, Axes and Flails STAY OUT' none-claim names its second source (RESEARCH101 R101-21,
    poe2db's 1.0 menu) and stays UNVERIFIED until the 1.0 data; its grep pattern loads as text (no YAML backspace)."""
    import yaml

    data = yaml.safe_load((Path(__file__).resolve().parents[1] / "builder" / "data" / "game_rules.yaml")
                          .read_text(encoding="utf-8"))
    note = next(n for n in data["rules_1_0"]["sources"] if "STAY OUT" in n)
    assert "R101-21" in note and "UNVERIFIED" in note and "\x08" not in note
