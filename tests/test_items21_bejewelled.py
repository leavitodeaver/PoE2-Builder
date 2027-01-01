"""ITEMS21 (16 Dec 2026): 'Bejewelled' weapons carry jewel sockets the jewel code can fill. Oro's Sacrifice (Twilight
Longsword): ONE, as 5 of 5 live listings show; Echo of Kalandra (Primordial Blade, a new 1.0 unique: game rows
IterExsilium* + poe2db) joins with its per-jewel lines and three sockets (FIX5, U700: the game's own count; no live listing).
Pure: no PoB."""
from __future__ import annotations

import os

import pytest

from builder.data import GameData, tool_uniques
from builder.search.jewels import item_jewel_sockets


def _uniques(rules: str) -> dict[str, dict]:
    from builder import preview
    from builder.request.schema import BuildRequest

    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    try:
        data = GameData()
        if preview.on(BuildRequest(main_skill="Spark")):
            data = preview.add_uniques(data)
        return {u["name"]: u for u in data.uniques}
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


def test_oros_sacrifice_has_its_one_jewel_socket():
    oro = _uniques("1.0")["Oro's Sacrifice"]
    assert item_jewel_sockets(oro["raw"])[0] == 1
    assert "Bejewelled" in oro["raw"]


def test_echo_of_kalandra_joins_under_1_0_only():
    ten, five = _uniques("1.0"), _uniques("0.5")
    echo = ten["Echo of Kalandra"]
    assert echo["base"] == "Primordial Blade" and echo["type"] == "Two Hand Sword"
    assert "Echo of Kalandra" not in five
    raw = echo["raw"]
    assert item_jewel_sockets(raw)[0] == 3  # (U700: the game's count)
    for gem in ("Ruby", "Sapphire", "Emerald"):
        assert f"% of Physical Damage as Extra" in raw and f"per {gem} Socketed" in raw
    assert "Gain 10% of Physical Damage as each Damage Types per Diamond Socketed" in raw
    assert "Grants Skill: Level (1-20) Reflection" in raw  # (THE USER's rule: granted levels roll to 20)
    assert "(10-15)%" not in raw.split("Rarity")[1]  # Echo's per-jewel lines are the fixed 10% rows
    entry = next(r for r in tool_uniques() if r["name"] == "Echo of Kalandra")
    assert entry["only_1_0"] and any("UNVERIFIED" in s for s in entry["sources"])


def _base(name: str, rules: str) -> dict:
    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    try:
        return next(b for b in GameData().bases if b["name"] == name)
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


@pytest.mark.parametrize("name, count", [("Twilight Longsword", 1), ("Ornate Longsword", 1), ("Primordial Blade", 3)])
def test_a_bejewelled_base_has_a_jewel_socket_and_no_rune_socket(name, count, monkeypatch):
    from builder.search.rares import bejewelled_sockets, rare_text, socket_count

    monkeypatch.delenv("POE2_RULES", raising=False)
    base = _base(name, "1.0")
    assert "Bejewelled" in (base.get("implicit") or "")
    assert socket_count(base, False) == 0 and bejewelled_sockets(base) == count
    raw = rare_text("Weapon 1", base, 82, [])
    assert "Sockets: J" in raw and item_jewel_sockets(raw)[0] == count
    assert socket_count(base, True, raw) == 0  # (a unique on it too: Oro's, Echo)


def test_other_two_handers_keep_their_rune_sockets(monkeypatch):
    from builder.search.rares import bejewelled_sockets, socket_count

    monkeypatch.delenv("POE2_RULES", raising=False)
    base = next(b for b in GameData().bases if b.get("type") == "Two Hand Sword" and b.get("socketLimit")
                and "Bejewelled" not in (b.get("implicit") or ""))
    assert bejewelled_sockets(base) == 0 and socket_count(base, False) == base["socketLimit"] - 2
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert bejewelled_sockets({"implicit": "Bejewelled"}) == 0  # (0.5: unchanged)


def test_a_dropped_montante_is_the_area_one_not_bejewelled(monkeypatch):
    """PoB's 1.0 sword.lua writes itemBases["Montante"] twice (AoE, then Bejewelled, which wins); live non-unique
    Montantes carry the AoE implicit and no jewel socket (trade 16 Dec, 4 of 4 fetched)."""
    from builder.search.items10 import live_implicit_10
    from builder.search.rares import bejewelled_sockets, socket_count

    monkeypatch.delenv("POE2_RULES", raising=False)
    base = _base("Montante", "1.0")
    assert base["implicit"] == "(15-20)% increased Area of Effect for Attacks"
    assert bejewelled_sockets(base) == 0 and socket_count(base, False) == base["socketLimit"] - 2
    other = {"name": "Montante", "implicit": "Bejewelled"}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert live_implicit_10(other) is other  # (0.5: as it is)


def test_heart_of_the_well_takes_one_line_per_stat_across_sides(monkeypatch):
    """(AUDIT99 A67-383; RESEARCH116 E3) Cooldown Recovery and Skill Effect Duration are each a prefix AND a suffix of
    one ModFamily: never both on one Heart, however well both score."""
    from builder.search import items10
    from builder.search.pool_uniques import HEART, sided_best
    from builder.search.radius import variants_of

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)
    u = next(u for u in GameData().uniques if u["name"] == HEART)
    raw = (items10.unique_10(u) or u)["raw"]
    v = variants_of(raw)

    def worth(raws):  # only the two shared stats pay: both sides would take them without the rule
        return [5.0 if "Cooldown Recovery" in r else 4.0 if "Skill Effect Duration" in r else 0.0 for r in raws]

    names = [v.names[i - 1] for i in sided_best(HEART, raw, worth)]
    assert [n.split()[0] for n in names] == ["Prefix", "Prefix", "Suffix", "Suffix"]
    assert sum("Cooldown Recovery" in n for n in names) == 1
    assert sum("Skill Effect Duration" in n for n in names) == 1
