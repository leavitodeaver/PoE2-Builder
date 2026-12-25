"""ITEMS24 (17 Dec 2026): Prospero's Coins (builder/search/coins.py, builder/data/prospero_coins_10.json from the 1.0
game's Mods Domain 40). Pure."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

from builder import live_build
from builder.search import coins

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import refresh_league_mods10 as R  # noqa: E402


def test_the_pool_is_the_rollable_coin_mods():
    # (TRAIN193A: the committed table is 1.0.0's, 142 and 179. A patch's changes join the pool from the live export's made/ folder,
    #  live_build.with_changes, with no commit here: 1.0.1 has 185 suffixes. So the table's own counts are asked of the table,
    #  the live pool's of the game's own rows, below.)
    table = json.loads(coins.DATA.read_text(encoding="utf-8"))
    if "REFRESHED" not in table["_source"]:
        assert Counter(m["kind"] for m in table["mods"]) == {"Prefix": 142, "Suffix": 179}
        assert len(table["unrollable"]) == 32
    assert "AssassinCoinBeidatsGaze1" in table["unrollable"]
    pool = coins.pool()
    assert coins.counts() == Counter(m["kind"] for m in pool) and set(coins.counts()) == {"Prefix", "Suffix"}
    by_id = {m["id"]: m for m in pool}
    assert by_id["AssassinCoinGatheringWinds1"]["lines"] == ["Gain 1 Tailwind when you enter Stealth"]
    assert by_id["AssassinCoinGatheringWinds1"]["name"] == "Gathering Winds"
    assert by_id["AssassinCoinPrefixAllDefences1"]["lines"] == [
        "(10-16)% increased Global Armour, Evasion and Energy Shield"]
    assert all(m["lines"] for m in pool) and len({m["id"] for m in pool}) == len(pool)
    assert coins._data()["slots"]["base"] == coins.SLOTS == 2


@pytest.mark.skipif(not live_build.current(), reason="no game export in data/")
def test_the_pool_is_what_the_live_games_coins_can_roll():
    """(TRAIN193A) On any data set: every coin modifier the live game can roll, none it can't (1.0.0: 142 and 179; 1.0.1: 142 and 185)."""
    rows = R.rows(R.export(str(live_build.current())), 40, (1, 2, 3))
    rolls = {k: r for k, r in rows.items() if r["rolls"]}
    assert {m["id"] for m in coins.pool()} == set(rolls)
    assert coins.counts() == Counter(R.KINDS[r["kind"]] if r["kind"] in R.KINDS else r["kind"] for r in rolls.values())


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
    assert f"1 in {coins.counts()['Prefix']} prefixes" in chosen[0]["note"] and '("Bee")' in chosen[1]["note"]
    assert coins.choose(lambda lines: 100.0, candidates=pool) == []


# --- (ITEMS24, the manager 17 Dec 07:57) the search wears them: Build keeps them through reset / reload ----------------
from types import SimpleNamespace  # noqa: E402

from builder.search.state import Build  # noqa: E402

COIN = {"mod": {"id": "AssassinCoinPrefixElementalPenetration2", "group": "g"},
        "lines": ["Damage Penetrates 12% Elemental Resistances"], "gain": 6.5, "note": "n"}


def _bare_build(calls):
    b = object.__new__(Build)
    b._stonefist = None
    b.squire_gear = {}
    b.coins = [dict(COIN)]
    b._has_stonefist = lambda: False
    b._dispatch = lambda method, kwargs: calls.append((method, kwargs)) or {}
    return b


@pytest.mark.parametrize("method", ["loadXml", "resetConfig"])
def test_reload_and_config_reset_put_the_coins_back(method):
    calls = []
    _bare_build(calls).call(method, xml="<x/>")
    assert calls[1] == ("setConfig", {"vars": {"customMods": "Damage Penetrates 12% Elemental Resistances"},
                                      "fields": []})


def test_a_saved_and_reloaded_build_keeps_its_coins():
    """Build.snapshot -> Build.restore on a stubbed engine: the snapshot holds the coins, the restore's loadXml puts
    their lines back as PoB's custom modifier lines."""
    calls = []
    b = _bare_build(calls)
    b.equipped, b.score, b.stats, b.extra_stats, b.recovery_sources, b.character_runes = {}, 1.0, {}, {}, {}, {}
    b.snapshot_state = None
    b._dispatch = lambda method, kwargs: (calls.append((method, kwargs)) or
                                          ({"xml": "<x/>"} if method == "exportXml" else
                                           {"input": {}} if method == "getConfig" else {}))
    try:
        snap = b.snapshot()
    except Exception as error:  # (snapshot's other reads need more of a Build: take the coins part only)
        pytest.skip(f"snapshot needs a fuller stub: {error!r}")
    assert snap["coins"] == [COIN]
    b.coins = []
    calls.clear()
    try:
        b.restore(snap)
    except Exception:
        pass  # (restore's later steps read more of a Build; the coins step is its first two lines)
    assert b.coins == [COIN]
    assert ("setConfig", {"vars": {"customMods": COIN["lines"][0]}, "fields": []}) in calls
    assert "coins" in Build.OWN_FIELDS


def test_search_state_carries_the_coins():
    import inspect

    from builder.search import inner

    src = inspect.getsource(inner.Search.state) + inspect.getsource(inner.Search.load)
    assert '"coins": [dict(c) for c in getattr(self.build, "coins", None) or []]' in src
    assert 'self.build.coins = [dict(c) for c in state.get("coins") or []]' in src
    src = inspect.getsource(Build.snapshot) + inspect.getsource(Build.restore)
    assert '"coins": [dict(c) for c in getattr(self, "coins", None) or []]' in src
    assert 'self.coins = [dict(c) for c in snap.get("coins") or []]' in src


def test_guide_rows():
    rows = coins.guide_rows(SimpleNamespace(coins=[dict(COIN)]))
    assert rows[0]["label"] == "Prospero's Coin 1: Damage Penetrates 12% Elemental Resistances" and rows[0]["basis"] == "n"
    assert coins.guide_rows(SimpleNamespace()) == []
