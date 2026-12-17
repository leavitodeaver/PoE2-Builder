"""ITEMS24 (17 Dec 2026): Prospero's Coins (builder/search/coins.py, builder/data/prospero_coins_10.json from the 1.0
game's Mods Domain 40). Pure."""
from __future__ import annotations

from builder.search import coins


def test_the_pool_is_the_rollable_coin_mods():
    pool = coins.pool()
    assert coins.counts() == {"Prefix": 142, "Suffix": 179}
    assert len(coins._data()["unrollable"]) == 32 and "AssassinCoinBeidatsGaze1" in coins._data()["unrollable"]
    by_id = {m["id"]: m for m in pool}
    assert by_id["AssassinCoinGatheringWinds1"]["lines"] == ["Gain 1 Tailwind when you enter Stealth"]
    assert by_id["AssassinCoinGatheringWinds1"]["name"] == "Gathering Winds"
    assert by_id["AssassinCoinPrefixAllDefences1"]["lines"] == [
        "(10-16)% increased Global Armour, Evasion and Energy Shield"]
    assert all(m["lines"] for m in pool) and len({m["id"] for m in pool}) == len(pool)
    assert coins._data()["slots"]["base"] == coins.SLOTS == 2


def test_enabled_only_with_the_node_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert coins.enabled({"Prospero's Blade"}) and not coins.enabled({"First Blood"})
    monkeypatch.setenv("POE2_SEARCH_COINS", "0")
    assert not coins.enabled({"Prospero's Blade"})
    monkeypatch.delenv("POE2_SEARCH_COINS")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not coins.enabled({"Prospero's Blade"})


def test_choose_is_greedy_distinct_groups_and_skips_no_gain():
    pool = [{"id": "A", "kind": "Prefix", "name": "", "group": "g1", "lines": ["+(10-20) to a"]},
            {"id": "A2", "kind": "Prefix", "name": "", "group": "g1", "lines": ["+(10-20) to a"]},
            {"id": "B", "kind": "Suffix", "name": "Bee", "group": "g2", "lines": ["+5 to b"]},
            {"id": "C", "kind": "Suffix", "name": "", "group": "g3", "lines": ["useless"]}]
    weight = {"+15 to a": 3.0, "+5 to b": 1.0}

    def score(lines):
        return 100 + sum(weight.get(l, 0) for l in lines)

    chosen = coins.choose(score, 0.5, candidates=pool)
    assert [c["mod"]["id"] for c in chosen] == ["A", "B"]  # (A2 shares A's group: not a second copy)
    assert [c["gain"] for c in chosen] == [3.0, 1.0]
    assert coins.custom_text(chosen) == "+15 to a\n+5 to b"
    assert "1 in 142 prefixes" in chosen[0]["note"] and '("Bee")' in chosen[1]["note"]
    assert coins.choose(lambda lines: 100.0, candidates=pool) == []
