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


def test_medveds_soul_rows_cap_at_15(pools, monkeypatch):
    """1554: Medved's Tending's Soul rows grant 1-15% increased Life, Mana or Spirit (0.5: 1-20%)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    item = items10.mods_10(pools["Item"])
    for mod_id, what in (("SoulInfluenceIncreasedLifePercent", "maximum Life"),
                         ("SoulInfluenceIncreasedManaPercent", "maximum Mana"),
                         ("SoulInfluenceIncreasedSpiritPercent", "Spirit")):
        assert _row(pools["Item"], mod_id)["1"].startswith("(1-20)%")
        assert _row(item, mod_id)["1"] == f"(1-15)% increased {what}"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _row(items10.mods_10(pools["Item"]), "SoulInfluenceIncreasedLifePercent")["1"].startswith("(1-20)%")


def test_time_lost_bolting_and_perforating_1_to_2(pools, monkeypatch):
    """1522 / 1523: the Time-Lost Crossbow / Bow damage rows grant 1-2% (0.5: 2-3%)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    jewel = items10.mods_10(pools["Jewel"])
    for mod_id, weapon in (("JewelRadiusCrossbowDamage", "Crossbows"), ("JewelRadiusBowDamage", "Bows")):
        assert "(2-3)%" in _row(pools["Jewel"], mod_id)["1"]
        assert _row(jewel, mod_id)["1"] == f"Small Passive Skills in Radius also grant (1-2)% increased Damage with {weapon}"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "(2-3)%" in _row(items10.mods_10(pools["Jewel"]), "JewelRadiusBowDamage")["1"]


def test_quipolatl_soul_core_limited_to_1(monkeypatch):
    """1426: the Soul Core of Quipolatl is Limited to 1 (RuneCatalog.limit); 0.5's data: no limit."""
    from types import SimpleNamespace

    from builder.data import GameData
    from builder.search.rares import RuneCatalog

    monkeypatch.delenv("POE2_RULES", raising=False)
    catalog = RuneCatalog(SimpleNamespace(data=GameData()), {})
    assert catalog.limit("Soul Core of Quipolatl") == ("Soul Core of Quipolatl", 1)
    assert catalog.limit("Soul Core of Tacati") is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert RuneCatalog(SimpleNamespace(data=GameData()), {}).limit("Soul Core of Quipolatl") is None


def test_astrids_creativity_socket_bound(monkeypatch):
    """1423: Astrid's Creativity is Socket-Bound in 1.0 (RuneCatalog.socket_bound, which astrid_trial reads to keep it in
    the socket); 0.5: replaceable."""
    from types import SimpleNamespace

    from builder.data import GameData
    from builder.search.rares import RuneCatalog

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert "Astrid's Creativity" in RuneCatalog(SimpleNamespace(data=GameData()), {}).socket_bound
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "Astrid's Creativity" not in RuneCatalog(SimpleNamespace(data=GameData()), {}).socket_bound
