"""R10 ITEMS1: caster weapons' +Spell level mods in 1.0 (1.0.0 lines 1381-1386): capped, and prefixes."""
from __future__ import annotations

import pytest

from builder.search import items10


@pytest.fixture(scope="module")
def mods():
    """(FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) These tests check items10's 1.0 corrections over
    PoB's OWN 0.5 pool, which apply only while models.pob_data_05() (over the approved 1.0 overlay the pool is
    1.0's already and mods_10 stands down: right; the overlay's rows are the 1.0 export's, e.g. SpellDamage6
    (39-45)%). So the pool is read under 0.5's rules (no overlay) and the 0.5-data path is pinned."""
    import os

    from builder.data import GameData

    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = "0.5"
    try:
        return GameData().mods["Item"]
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    from builder.search import models

    monkeypatch.setattr(models, "POB_DATA_05", True)


def level_rows(rows, cls, specific):
    out = []
    for m in rows:
        weights = dict(zip(m.get("weightKey") or [], m.get("weightVal") or []))
        group = m.get("group") or ""
        if weights.get(cls, 0) > 0 and "SpellSkillGemLevel" in group and "Minion" not in group \
                and (group != "GlobalIncreaseSpellSkillGemLevel" + ("Weapon" if cls != "focus" else "")) == specific:
            out.append(m)
    return out


@pytest.mark.parametrize("cls, specific, top05, top10", [("staff", False, "+(5-6)", "+4"), ("staff", True, "+7", "+5"),
                                                         ("wand", False, "+4", "+3"), ("wand", True, "+5", "+4"),
                                                         ("focus", False, "+2", "+1")])
def test_tops_and_type(mods, monkeypatch, cls, specific, top05, top10):
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = level_rows(items10.mods_10(mods), cls, specific)
    assert old and any(m["1"].startswith(top05 + " ") for m in old) and all(m["type"] == "Suffix" for m in old)
    monkeypatch.delenv("POE2_RULES")
    new = level_rows(items10.mods_10(mods), cls, specific)
    assert new and all(m["type"] == "Prefix" for m in new)
    best = max(new, key=lambda m: m.get("level", 0))["1"]
    assert best.startswith(top10 + " "), best
    assert not any(m["1"].startswith(top05 + " ") for m in new) or top05 == top10


def test_other_mods_untouched(mods, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    minion = [m for m in mods if (m.get("group") or "") == "GlobalIncreaseMinionSpellSkillGemLevelWeapon"]
    assert minion and all(items10.caster_level_10(m) == [m] for m in minion)


def test_a_row_shared_with_amulets_splits(mods, monkeypatch):
    """PoB's GlobalSpellGemsLevel1 (+1 to all Spell Skills) rolls on foci AND amulets: only the focus copy changes."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    row = next(m for m in mods if m["id"] == "GlobalSpellGemsLevel1")
    out = items10.caster_level_10(row)
    focus = [r for r in out if dict(zip(r["weightKey"], r["weightVal"])).get("focus", 0) > 0]
    amulet = [r for r in out if dict(zip(r["weightKey"], r["weightVal"])).get("amulet", 0) > 0]
    assert len(focus) == 1 and focus[0]["type"] == "Prefix" and focus[0]["id"] != row["id"]
    assert len(amulet) == 1 and amulet[0]["type"] == row["type"] and amulet[0]["id"] == row["id"]
