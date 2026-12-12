"""R10 MAP2 (the manager's 12 Dec 16:33 ruling: a mapping request's clear damage is measured against MAP MONSTERS'
resistances at the area level, not the pinnacle's): packs.map_enemy_config through inner.boss_config to the bridge's
resetConfig. Pure."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import bosses, packs, recovery
from builder.search.inner import boss_config


def mapping_request(**more):
    return SimpleNamespace(boss=None, objective="mapping", level=90, map_juice=None, **more)


def test_the_base_resistances_are_the_1_0_tables(monkeypatch):
    """With no monster or Waystone mods, the plain map's clear resistance is the Life-weighted harmonic over the pack
    members' MonsterResistances (scratch/map1/resist_research.py: 10.53 / 14.42 / 7.35 / 0 from area level 76)."""
    monkeypatch.setattr(packs, "MOD_SUFFIXES", {"Normal": 0, "Magic": 0, "Rare": 0})
    monkeypatch.setattr(packs, "MOD_PREFIXES_RARE", 0)
    got = packs.map_resists(80, "plain")
    assert got == pytest.approx({"Fire": 10.53, "Cold": 14.42, "Lightning": 7.35, "Chaos": 0.0}, abs=0.03)
    low = packs.map_resists(70, "plain")
    assert low == pytest.approx({"Fire": 2.69, "Cold": 4.78, "Lightning": 2.01, "Chaos": 0.0}, abs=0.03)
    for hist in (h for level in packs.MAP_BASE_RESISTS.values() for h in level.values()):
        assert sum(hist.values()) == pytest.approx(1.0, abs=2e-3)


def test_monster_mods_and_the_waystone_raise_them():
    plain, juiced = packs.map_resists(80, "plain"), packs.map_resists(80, "t15_3_tablets")
    for typ in ("Fire", "Cold", "Lightning"):
        assert juiced[typ] > plain[typ] > 0
        assert juiced[typ] < bosses.config_vars(bosses.DEFAULT)[f"enemy{typ}Resist"]  # (below the pinnacle's 45)
    assert 0 < plain["Chaos"] <= juiced["Chaos"] < 25  # (only Magic / Rare suffixes give Chaos resistance)
    assert packs.map_resists(70, "t15_3_tablets")["Fire"] < juiced["Fire"]  # (the 76+ bracket)


def test_the_cull_threshold_is_life_weighted_over_the_rarity_mix():
    shares = packs.mix({packs.JUICE_KEY: "plain"})[0]
    life = {r: s * packs.RARITY_LIFE[r] for r, s in shares.items()}
    want = sum(life[r] * packs.CULL[r] for r in life) / sum(life.values())
    assert packs.map_cull("plain") == pytest.approx(want, abs=1e-3)
    assert packs.CULL["Rare"] < packs.map_cull("t15_3_tablets") < packs.map_cull("plain") < packs.CULL["Normal"]


def test_a_mapping_request_scores_against_the_map_enemy():
    got = boss_config(mapping_request())
    cfg = got["boss"]
    assert set(got) == {"boss"}  # (the default hits: bosses.config_vars(DEFAULT) carries them, as resetConfig's)
    assert cfg["enemyIsBoss"] == "None" and cfg["enemyLevel"] == recovery.MAPPING_MAX_LEVEL
    worst = bosses.config_vars(bosses.DEFAULT)
    for key in ("enemySpeed", "enemyPhysicalDamage", "enemyFireDamage", "enemyColdDamage", "enemyLightningDamage",
                "enemyChaosDamage", "enemyFirePen"):
        assert cfg[key] == worst[key]  # (its hits stay the pinnacle's: with_map_packs rescales them)
    assert "cullingStrikeUniqueThreshold" not in cfg and cfg["cullingStrikeNormalThreshold"] == packs.map_cull(None)
    res = packs.map_resists(80, None)
    assert cfg["enemyFireResist"] == res["Fire"] and cfg["enemyChaosResist"] == res["Chaos"]
    assert 0 < cfg["enemyArmour"] < worst["enemyArmour"] and 0 < cfg["enemyEvasion"] < worst["enemyEvasion"]
    plain = boss_config(SimpleNamespace(boss=None, objective="mapping", level=90, map_juice="plain"))["boss"]
    assert plain["enemyFireResist"] < cfg["enemyFireResist"]


def test_boss_and_other_requests_and_the_switch_are_unchanged(monkeypatch):
    assert boss_config(SimpleNamespace(boss=None, objective="balanced", level=90)) == {}
    assert boss_config(SimpleNamespace(boss=bosses.DEFAULT, objective="mapping", level=90))["boss"] == \
        bosses.config_vars(bosses.DEFAULT)
    monkeypatch.setattr(packs, "MAP_ENEMY", False)
    assert boss_config(mapping_request()) == {}
    monkeypatch.setattr(packs, "MAP_ENEMY", True)
    monkeypatch.setattr(packs, "MAP_PACKS", False)
    assert boss_config(mapping_request()) == {}


def test_the_bridge_writes_every_rarity_threshold():
    lua = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'var:match("^cullingStrike(%a+)Threshold$")' in lua
    assert 'for _, rarity in ipairs({ "Normal", "Magic", "Rare" }) do' in lua  # (PoB's own put back each reset)


def test_the_rows_and_the_corpse_resistance():
    build = SimpleNamespace(boss_stats={recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"})
    row = packs.enemy_note(build)
    assert row["label"].startswith("Enemy: map monsters") and "Without it (the pinnacle)" in row["basis"]
    assert packs.enemy_resist(build, "fire", 45.0) == packs.map_resists(80, "t15_3_tablets")["Fire"]
    boss = SimpleNamespace(boss_stats={"_boss": bosses.DEFAULT})
    assert packs.enemy_note(boss) is None and packs.enemy_resist(boss, "fire", 45.0) == 45.0
