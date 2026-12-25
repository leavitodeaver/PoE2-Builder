"""(ITEMS30, 1.0.1) Pale Sovereign's Demand: its table, its text, the choice of Affinities, its price and the report's rows. No
engine (tests/test_items30_affinity_pob.py has the real-PoB checks)."""

from __future__ import annotations

import dataclasses
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from builder.data import tool_uniques
from builder.search import affinity
from builder.search.radius import compact, variants_of


def test_the_table_has_the_games_three_ranges_in_the_games_order():
    """Mods UniqueConquerorJewel*Affinity1: 1-19, 1-59, 1-19. The indices are those of live listings (24 Dec)."""
    names = list(affinity.table())
    sides = {grade: [n for n in names if n.startswith(f"{grade} ")] for grade in affinity.GRADES}
    assert {grade: len(side) for grade, side in sides.items()} == {"Lesser": 19, "Moderate": 59, "Greater": 19}
    assert {grade: {len(affinity.table()[n]["lines"]) for n in side} for grade, side in sides.items()} == {
        "Lesser": {3}, "Moderate": {5}, "Greater": {7}}
    live = {"Lesser": {1: "Molten", 2: "Glacial", 3: "Fulmination", 7: "Vitae", 9: "Resilience", 14: "Influence", 16: "Arcana"},
            "Moderate": {13: "Subdual", 16: "Root", 22: "Thirst", 36: "Tumble", 46: "Monument", 54: "Order", 58: "Ruination"}}
    for grade, seen in live.items():
        assert {i: sides[grade][i - 1] for i in seen} == {i: f"{grade} {word}" for i, word in seen.items()}
    # every tag is one the game tracks (Stats is_tracking_<tag>_mod_affinity: 19), each with one Lesser and one Greater
    per = Counter((n.split()[0], row["tag"]) for n, row in affinity.table().items())
    tags = {tag for _, tag in per}
    assert len(tags) == 19 and all(per[("Lesser", t)] == per[("Greater", t)] == 1 and per[("Moderate", t)] >= 1 for t in tags)


def test_the_unique_offered_carries_every_affinity():
    row = next(u for u in tool_uniques() if u["name"] == affinity.NAME)
    assert row["raw"] == affinity.unique_text() and row["only_1_0"] and (row["type"], row["base"]) == ("Jewel", "Diamond")
    variants = variants_of(row["raw"])
    assert len(variants.names) == 98 and len(variants.slots) == 3 and len(variants.usable) == 98
    assert variants.label(variants.selected) == ("Lesser Molten Affinity", "Moderate Molten Affinity", affinity.NO_GREATER)
    at = {name: i for i, name in enumerate(variants.names, 1)}
    text = compact(row["raw"], (at["Lesser Vitae Affinity"], at["Moderate Order Affinity"], at[affinity.NO_GREATER]))
    assert text.split("\n") == [affinity.NAME, "Diamond", "Limited to: 1", "Implicits: 0", "Grants Lesser Vitae Affinity",
                                "Grants Moderate Order Affinity", ""]


def test_the_trade_button_finds_every_affinity():
    from builder.data.trade import TradeClient
    from builder.report.shopping import stat_index, version_filters

    stats = TradeClient().stats(offline=True)
    if not any("Affinity" in s["text"] for s in stats.values()):
        pytest.skip("no live trade stats saved on this PC")
    index, raw = stat_index(stats), affinity.unique_text()
    for name in affinity.table():
        (found,) = version_filters(raw, [f"{name} Affinity"], index)
        assert found["id"] and found["text"] == affinity.line(name), name


def test_the_rules_decide_whether_the_bridge_gets_the_lists():
    assert affinity.lua_call(False) == "BRIDGE_R10.setAffinities({ })"
    call = affinity.lua_call(True)
    assert call.count("tag = ") == 97 and call.count("text = ") == 485
    assert '["greater energy' not in call and 'tag = "energy_shield"' in call


def picks(worth, greater=True, together=None, batches=99):
    """best() on made-up scores: `worth` per Affinity, `together` an extra for a pair; time is up after `batches`."""
    variants = variants_of(affinity.unique_text())
    calls = []

    def score(choices):
        calls.append(len(choices))
        out = []
        for choice in choices:
            names = {variants.names[i - 1].removesuffix(" Affinity") for i in choice}
            extra = (together or {}).get(frozenset(names - {n for n in names if n.startswith("Greater")}), 0.0)
            out.append(sum(worth.get(n, 0.0) for n in names) + extra)
        return out
    choice = affinity.best(variants, score, greater, lambda: len(calls) >= batches)
    return choice and variants.label(choice), calls


def test_the_best_of_each_grade_is_chosen_and_tried_together():
    worth = {"Lesser Assault": 0.2, "Lesser Menace": 0.19, "Moderate Enhancement": 0.4, "Moderate Order": 0.35, "Greater Assault": 0.5}
    chosen, calls = picks(worth)
    assert chosen == ("Lesser Assault Affinity", "Moderate Enhancement Affinity", "Greater Assault Affinity")
    assert sum(calls) == 97 + 27 and max(calls) <= 27
    # two that work better together than the two best alone
    chosen, _ = picks(worth, together={frozenset({"Lesser Menace", "Moderate Order"}): 0.3})
    assert chosen[:2] == ("Lesser Menace Affinity", "Moderate Order Affinity")


def test_the_choice_stops_when_the_searchs_time_is_up():
    worth = {"Lesser Assault": 0.2, "Moderate Enhancement": 0.4, "Greater Assault": 0.5}
    assert picks(worth, batches=0) == (None, [])
    assert picks(worth, batches=1) == (None, [affinity.BATCH])  # no Moderate one scored yet
    # every one scored alone, no time for the mixes: the best alone of each grade
    chosen, calls = picks(worth, batches=5)
    assert chosen == ("Lesser Assault Affinity", "Moderate Enhancement Affinity", "Greater Assault Affinity") and sum(calls) == 97


def test_a_greater_affinity_only_where_price_does_not_decide():
    chosen, calls = picks({"Greater Assault": 9.0, "Lesser Assault": 0.2}, greater=False)
    assert chosen[0] == "Lesser Assault Affinity" and chosen[2] == affinity.NO_GREATER and sum(calls) == 78 + 9
    assert affinity.greater_on_offer(float("inf")) and not affinity.greater_on_offer(1600.0)


def test_a_chosen_version_is_never_priced_as_any_copy():
    from builder.search.context import ItemOption

    option = ItemOption(affinity.NAME, "Diamond", "Jewel", None, affinity.unique_text(), True, 0.03, "high", 1,
                        variants=("Lesser Vitae Affinity", "Moderate Order Affinity", affinity.NO_GREATER))
    guess = affinity.chosen_price(option, option)
    assert guess.price == affinity.CHOSEN_VERSION and guess.confidence == "estimate (LOW)" and "Lesser Vitae" in guess.price_note
    assert affinity.NO_GREATER not in guess.price_note and "may not be on sale" not in guess.price_note
    three = dataclasses.replace(option, variants=("Lesser Vitae Affinity", "Moderate Order Affinity", "Greater Vitae Affinity"))
    assert "may not be on sale" in affinity.chosen_price(three, three).price_note
    found = SimpleNamespace(price=3.0, confidence="trade, this version (4 listed, 2026-12-24)")
    assert affinity.chosen_price(option, found) is found


def test_the_report_says_what_each_bonus_does():
    lines = [{"text": "+30 to maximum Life", "on": True, "how": "pob"},
             {"text": "8% of Damage taken Recouped as Life", "on": True, "set": 1, "how": False},
             {"text": "Regenerate 0.2% of maximum Life per second", "on": False, "how": "pob"}]
    data = {"active": True, "affinities": [{"name": "Lesser Vitae", "tag": "life", "items": [2, 1], "lines": lines}],
            "worn": [{"slot": "Helmet", "tags": ["life"]}, {"slot": "Belt", "tags": ["fire"]}, {"slot": "Weapon 1", "tags": ["life", "attack"]}]}
    asked = []
    build = SimpleNamespace(call=lambda name, **_: asked.append(name) or data)
    assert affinity.notes(build, ["+10 to Strength", "Affinity"]) == [] and asked == []
    row, how = affinity.notes(build, ["Grants Lesser Vitae Affinity"])
    assert row["label"] == "Pale Sovereign's Demand: Lesser Vitae Affinity (2 worn items with a Life modifier)"
    assert row["value"].startswith("Helmet, Weapon 1. 1 item: +30 to maximum Life: counted; 2 items, weapon set 1 only: 8% of Damage")
    assert "UNDERCOUNT" in row["value"] and row["value"].endswith("3 items, NOT reached: Regenerate 0.2% of maximum Life per second")
    assert "UNVERIFIED" in how["value"]
    json.dumps([row, how])
