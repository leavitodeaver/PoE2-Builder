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
    # (TRAIN180 4cefe8599: the Unique threshold shares the POB_CULL table, bridge.lua's 200-local limit)
    assert 'for _, rarity in ipairs({ "Unique", "Normal", "Magic", "Rare" }) do' in lua  # (PoB's own put back each reset)


def test_the_rows_and_the_corpse_resistance():
    build = SimpleNamespace(boss_stats={recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"})
    row = packs.enemy_note(build)
    assert row["label"].startswith("Enemy: map monsters") and "Without it (the pinnacle)" in row["basis"]
    assert packs.enemy_resist(build, "fire", 45.0) == packs.map_resists(80, "t15_3_tablets")["Fire"]
    boss = SimpleNamespace(boss_stats={"_boss": bosses.DEFAULT})
    assert packs.enemy_note(boss) is None and packs.enemy_resist(boss, "fire", 45.0) == 45.0


# --- (B) the on-you readers read the packs on a mapping build (packs.on_you_view)
from builder.search import boss_hits, objective  # noqa: E402

TYPES = objective.RECOVERY_DAMAGE_TYPES
SEEN = {"enemySkillTime": 0.51, "AreaOfEffectRadius": 25, "Speed": 2.0, "EffectiveMovementSpeedMod": 1.3,
        "Life": 3000, "CombinedDPS": 1e5, "StunThreshold": 2000.0, **{f"{t}TakenHit": 1500.0 for t in TYPES}}


class FakeBuild:
    def __init__(self, stats):
        self.boss_stats = stats

    def call(self, *_a, **_k):
        return {}


def mapping_view():
    return packs.on_you_view(FakeBuild({recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"}), dict(SEEN))


def test_the_view_puts_each_type_back_whole():
    view = mapping_view()
    assert view[packs.ALL_TYPES] and view.get(packs.APPLIED)
    rewritten = packs.with_map_packs({**SEEN, recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"})
    shares = boss_hits.type_shares(boss_hits.boss_name(rewritten))
    for t in TYPES:
        assert view[f"{t}TakenHit"] == pytest.approx(rewritten[f"{t}TakenHit"] * shares[t])
    assert packs.all_types_hit(view) == pytest.approx(sum(view[f"{t}TakenHit"] for t in TYPES))
    boss = FakeBuild({"_boss": bosses.DEFAULT})
    seen = dict(SEEN)
    assert packs.on_you_view(boss, seen) is seen  # (a boss request: unchanged)


def test_every_map_hit_carries_every_type_for_ailments():
    view = mapping_view()
    for t in TYPES:
        share, size = boss_hits.kind_hit(view, t)
        assert share == pytest.approx(boss_hits.type_avoid_kept(view)[t]) and size == pytest.approx(view[f"{t}TakenHit"])
    rate, how = boss_hits.ailment_hits(view, "Cold")
    assert rate == pytest.approx(boss_hits.kind_hit(view, "Cold")[0] / view["enemySkillTime"]
                                 * boss_hits.land_share(view))
    # (Light Stun's source count: each hit once, under one type)
    src = {**view, "_onyou_source": True}
    total = sum(boss_hits.ailment_hits(src, t)[0] for t in TYPES)
    assert total == pytest.approx(boss_hits.land_share(src) / view["enemySkillTime"])


def test_light_stun_reads_the_whole_map_hit():
    view = mapping_view()
    sizes = recovery.light_stun_sizes(view)
    whole = sum(view[f"{t}TakenHit"] * (recovery.PHYSICAL_STUN_MORE if t == "Physical" else 1.0) for t in TYPES)
    for t in TYPES:
        assert sizes[t] * (recovery.PHYSICAL_STUN_MORE if t == "Physical" else 1.0) == pytest.approx(whole)
    lost, rows = recovery.light_stun_lost({**view, "StunDuration": 0.5})
    assert lost >= 0 and (not rows or "map packs" in rows[0]["basis"])


def test_when_hit_benefits_read_the_packs_pace():
    rewritten = packs.with_map_packs({**SEEN, recovery.MAPPING_KEY: 80.0})
    assert bosses.benefit_skill_time(rewritten) == rewritten["enemySkillTime"]
    assert bosses.benefit_skill_time(dict(SEEN)) >= SEEN["enemySkillTime"]  # (PoB's own stats: the pinnacle's, as before)


# --- (the manager 17:12 (1)) "against Rare or Unique enemies" lines credited by the map Rares' Life share
class BoxBuild:
    def __init__(self, stats, plain, rare):
        self.boss_stats, self.plain, self.rare, self.box = stats, plain, rare, None
        self.objective = SimpleNamespace(whole_scales={})

    def call(self, name, **kw):
        assert name == "setConfig"
        self.box = kw["vars"][packs.RARE_BOX]
        return {"stats": {"CombinedDPS": self.rare if self.box else self.plain}}


def test_rare_lines_are_credited_by_the_rares_life_share():
    mapping = {recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"}
    build = BoxBuild(mapping, 1000.0, 1500.0)
    row = packs.rare_credit(build)
    w = packs.rare_life_share("t15_3_tablets")
    assert 0.4 < w < 0.6  # (about half a juiced pack's Life)
    want = 1 / ((1 - w) + w * 1000 / 1500)
    assert build.objective.whole_scales[packs.RARE_CREDIT_KEY] == pytest.approx(want) and row["value"].startswith("x")
    assert build.box is False  # (the box put back off)
    same = BoxBuild(mapping, 1000.0, 1000.0)
    same.objective.whole_scales[packs.RARE_CREDIT_KEY] = 1.3  # (a stale one from an earlier pass)
    assert packs.rare_credit(same) is None and packs.RARE_CREDIT_KEY not in same.objective.whole_scales
    boss = BoxBuild({"_boss": bosses.DEFAULT}, 1000.0, 1500.0)
    assert packs.rare_credit(boss) is None and boss.box is None and not boss.objective.whole_scales


def test_a_build_that_asks_nothing_about_rares_costs_no_calculation():
    """(MISSING6, U104) bridge.conditionRead says whether anything reads the enemy's Rare or Unique condition."""
    class Asked(BoxBuild):
        def __init__(self, *args, read):
            super().__init__(*args)
            self.read, self.calls = read, []

        def call(self, name, **kw):
            self.calls.append(name)
            return {"read": self.read} if name == "conditionRead" else super().call(name, **kw)

    mapping = {recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"}
    none = Asked(mapping, 1000.0, 1500.0, read=False)
    none.objective.whole_scales[packs.RARE_CREDIT_KEY] = 1.3  # (a stale one: the line left the build)
    assert packs.rare_credit(none) is None and none.calls == ["conditionRead"]
    assert packs.RARE_CREDIT_KEY not in none.objective.whole_scales
    some = Asked(mapping, 1000.0, 1500.0, read=True)
    assert packs.rare_credit(some)["value"].startswith("x") and some.calls == ["conditionRead", "setConfig", "setConfig"]


def test_the_rare_cull_threshold_matches_so_the_box_moves_only_rare_lines():
    cfg = packs.map_enemy_config(80, None)
    assert cfg["cullingStrikeRareThreshold"] == cfg["cullingStrikeNormalThreshold"]
