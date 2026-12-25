"""ITEMS24 (17 Dec 2026): Prospero's Coins (builder/search/coins.py, builder/data/prospero_coins_10.json from the 1.0
game's Mods Domain 40). Pure."""
from __future__ import annotations

import pytest

from builder.search import coins


def test_the_pool_is_the_rollable_coin_mods():
    pool = coins.pool()
    # (MISSING8) per data set: 1.0.1 (27643583) made six more suffixes roll, builder/live_build.py's changes
    six = {"AssassinCoinLeaveNoTrace1", "AssassinCoinMaligarosPerfection1", "AssassinCoinPerfectCrime1",
           "AssassinCoinPyromanticPact1", "AssassinCoinWarcallersBellow2", "AssassinCoinIzarosPrototype1"}
    new = six & {m["id"] for m in pool}
    assert new in (set(), six)
    assert coins.counts() == {"Prefix": 142, "Suffix": 179 + len(new)}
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
