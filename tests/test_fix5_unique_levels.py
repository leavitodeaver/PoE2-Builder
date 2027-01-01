"""(FIX5, U706) A unique above the character's level is neither offered by the search nor let through by the request check."""
from __future__ import annotations

import pytest
from items30_help import context, game_data

from builder.data import unique_levels
from builder.data.unique_levels import CARD, text_level, unique_level


@pytest.fixture(autouse=True)
def rules_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def offered(level: int) -> dict[str, int]:
    """{unique: its option's level} the search offers a character of this level, every slot, no budget."""
    ctx = context(None, {u["name"]: 0.1 for u in game_data().uniques}, level=level)
    return {o.name: o.level for options in ctx.item_options.values() for o in options if o.unique}


def test_both_forms_of_the_line_are_read():
    assert text_level("Xoph's Blood\nAmber Amulet\nRequires Level 52\n") == 52
    assert text_level("A\nVariant: 1\nLevelReq: 60\nLevelReq: 16\n") == 16
    assert text_level("A\nno line") == 0 and text_level(None) == 0


def test_a_level_40_character_is_offered_only_what_it_can_wear():
    low, high = offered(40), offered(92)
    for name in ("Xoph's Blood", "Choir of the Storm", "Adonia's Ego"):
        assert name in high and name not in low, name
    assert low and max(low.values()) <= 40


def test_the_lower_live_level_opens_a_unique_early():
    assert CARD["Calgyra's Arc"] == 54
    assert offered(54).get("Calgyra's Arc") == 54 and "Calgyra's Arc" not in offered(53)


def test_without_the_switch_the_base_alone_counts(monkeypatch):
    monkeypatch.setattr(unique_levels, "ON", False)
    assert unique_level("Xoph's Blood", "Requires Level 52", 8) == 8


def test_the_cards_hold_known_uniques_and_wait_for_the_1_0_rules(monkeypatch):
    names = {u["name"] for u in game_data().uniques}
    assert not set(CARD) - names
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert unique_level("Hateforge", "LevelReq: 33", 11) == 33


def test_the_request_check_reads_the_same_level():
    from tests.test_ui5 import _rules

    def found(name, level):
        return {f for f in _rules(require={"uniques": [name]}, level=level)[0] if f[0] == "unique_level"}

    assert found("Xoph's Blood", 40) == {("unique_level", "error")} and not found("Xoph's Blood", 52)
    assert found("Hateforge", 40) == {("unique_level", "error")} and not found("Calgyra's Arc", 54)
