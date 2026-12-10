"""POBA3F's 1.0 patch-note sweep (the manager's 10 Dec 11:54 brief): item-pool lines no R10 queue held, one test each.
1.0 rules unless the test sets POE2_RULES=0.5."""
import pytest

from builder.search import items10


@pytest.fixture(scope="module")
def pools():
    from builder.data import GameData

    return {k: list(v) for k, v in GameData().mods.items()}


def _row(rows, mod_id):
    return next(m for m in rows if m["id"] == mod_id)


def _spawns(row):
    return any(v > 0 for v in row.get("weightVal") or ())


def test_thruds_might_no_speed_or_crit_magnitudes(pools, monkeypatch):
    """1422: Thrud's Might's Destruction rows lose the speed and critical modifier-magnitude ones; the others stay."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    item = items10.mods_10(pools["Item"])
    for gone in ("DestructionInfluenceSpeedModifierEffect", "DestructionInfluenceCriticalModifierEffect"):
        assert _spawns(_row(pools["Item"], gone)) and not _spawns(_row(item, gone))
    assert _spawns(_row(item, "DestructionInfluenceFireModifierEffect"))
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _spawns(_row(items10.mods_10(pools["Item"]), "DestructionInfluenceSpeedModifierEffect"))
