"""(GEMR37, MECHR44) the Infernal Hound's Command explosion scales with the hound's gem level (PoB's effectiveness rule on
the 1.0 export's GSPlayerHellHoundSuicideExplode at PoB's minion level), not a fixed level-20 number."""
from types import SimpleNamespace

import pytest

from builder.preview import new_nodes as nn
from builder.search import support10_data


def _has_export() -> bool:
    try:
        folder = str(support10_data.newest_game_dir())
        return any(r.get("Id") == nn.HOUND_EXPLODE_SET for r in support10_data._table(folder, "GrantedEffectStatSets"))
    except (OSError, KeyError):
        return False


needs_export = pytest.mark.skipif(not _has_export(), reason="no 1.0 export holding the hound's explosion")


@needs_export
def test_level_20_is_poe2dbs_card_and_levels_raise_it():
    assert nn.hound_explosion(20)[:2] == nn.HOUND_EXPLOSION  # (minion level 40: poe2db's L20 1632-2447)
    lo24, hi24, how = nn.hound_explosion(24)
    assert lo24 > 1632 * 1.5 and hi24 / lo24 == pytest.approx(1.5, abs=0.01) and "minion level 48" in how
    assert nn.hound_explosion(1)[:2] == (40.0, 61.0)  # (minion level 2)
    assert nn.hound_explosion(0)[:2] == nn.HOUND_EXPLOSION and "provisional" in nn.hound_explosion(0)[2]


class _Build:
    def __init__(self, level):
        self.class_ascendancy, self.new_nodes = "Infernalist", []
        self.level = level

    def call(self, method, **_):
        if method == "facts":
            return {"ascendClassName": "Infernalist", "passives": [{"name": "Loyal Hellhound"}]}
        if method == "getConfig":
            return {"input": {"enemyFireResist": 0.0}}
        if method == "activeSkills":
            return {"skills": [{"name": nn.HOUND_SKILL, "gemLevel": self.level}, {"name": "Fireball", "gemLevel": 5}]}
        raise AssertionError(method)

    def groups(self):
        return []


@needs_export
def test_the_model_reads_the_builds_hound_level(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(nn, "hound_burn", lambda build, stats: (0.0, "no burn"))
    main, stats = SimpleNamespace(name="Fireball"), {"TotalDPS": 100.0}
    _, notes20, at20 = nn.new_nodes_model(_Build(20), main, stats)
    _, notes24, at24 = nn.new_nodes_model(_Build(24), main, stats)
    assert at20 == pytest.approx(sum(nn.HOUND_EXPLOSION) / 2 / nn.HOUND_REVIVE)
    assert at24 == pytest.approx(sum(nn.hound_explosion(24)[:2]) / 2 / nn.HOUND_REVIVE)
    assert at24 > at20 * 1.5
    assert any("gem level 24" in n["basis"] for n in notes24)


class _ModBuild(_Build):
    def __init__(self, level, mult):
        super().__init__(level)
        self.mult = mult

    def call(self, method, **kw):
        if method == "activeSkills":
            return {"skills": [{"name": nn.HOUND_SKILL, "gemLevel": self.level, "group": 3}]}
        if method == "useRates":
            assert kw.get("indices") == [3]
            return {"rates": [{"index": 3, "name": nn.HOUND_SKILL, "minionFireSpellHit": self.mult}]}
        return super().call(method, **kw)


@needs_export
def test_the_hounds_minion_damage_modifiers_scale_the_explosion(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(nn, "hound_burn", lambda build, stats: (0.0, "no burn"))
    main, stats = SimpleNamespace(name="Fireball"), {"TotalDPS": 100.0}
    _, _, plain = nn.new_nodes_model(_ModBuild(20, 1.0), main, stats)
    _, notes, boosted = nn.new_nodes_model(_ModBuild(20, 1.5), main, stats)
    assert boosted == pytest.approx(plain * 1.5)
    assert any("x1.50 from the hound's minion damage modifiers" in n["basis"] for n in notes)
    assert nn.hound_damage_mult(_Build(20)) == (1.0, "its minion damage modifiers not read (x1)")


# (GEMR37 round 3, the manager 17:52) the explosion's conversion, penetration and crits, as CalcOffence applies them
def test_pen_resist_follows_pobs_calcpenresist():
    assert nn.pen_resist(45, 20) == 25
    assert nn.pen_resist(45, 60) == 0  # (never below the minimum, 0)
    assert nn.pen_resist(-10, 20) == -10  # (no penetration at or below the minimum)
    assert nn.pen_resist(45, 60, 10) == 10


def _resists(t):
    return {"Fire": 45.0, "Cold": 30.0, "Chaos": 25.0, "Physical": 0.0}.get(t, 0.0)


def test_the_hit_factor_reads_conversion_penetration_and_crits():
    # all Fire, x1.5, 20 Fire pen: before resistance 1.5, after 1.5 x (1 - 25%)
    hit = {"types": {"Fire": {"share": 1.0, "mult": 1.5, "pen": 20, "minPen": 0}}, "critBase": 0, "critInc": 0,
           "critMore": 1, "critCap": 100, "critMulti": 2.0}
    pre, post, how = nn.hound_hit_factor(None, hit, _resists)
    assert pre == pytest.approx(1.5) and post == pytest.approx(1.5 * 0.75)
    assert "through 25% (pen 20)" in how and "no crits" in how
    # 40% converted to Cold (its own x1.2, no pen), 10% gained as Chaos (x1.0), 5% flat crit at +100%
    hit = {"types": {"Fire": {"share": 0.6, "mult": 1.5, "pen": 0, "minPen": 0},
                     "Cold": {"share": 0.4, "mult": 1.2, "pen": 0, "minPen": 0},
                     "Chaos": {"share": 0.1, "mult": 1.0, "pen": 0, "minPen": 0}},
           "critBase": 5, "critInc": 100, "critMore": 1, "critCap": 100, "critMulti": 2.0}
    pre, post, how = nn.hound_hit_factor(None, hit, _resists)
    crit = 1 + 0.10 * 1.0
    assert pre == pytest.approx((0.6 * 1.5 + 0.4 * 1.2 + 0.1) * crit)
    assert post == pytest.approx((0.6 * 1.5 * 0.55 + 0.4 * 1.2 * 0.70 + 0.1 * 0.75) * crit)
    assert "Cold 40% x1.20" in how and "crits 10% x2.00" in how
    # a NoCritMultiplier flag: crits add nothing
    hit["noCritMulti"] = True
    assert nn.hound_hit_factor(None, hit, _resists)[0] == pytest.approx(0.6 * 1.5 + 0.4 * 1.2 + 0.1)


class _HitBuild(_Build):
    def __init__(self, level, hit):
        super().__init__(level)
        self.hit = hit

    def call(self, method, **kw):
        if method == "getConfig":
            return {"input": {"enemyFireResist": 40.0}}
        if method == "activeSkills":
            return {"skills": [{"name": nn.HOUND_SKILL, "gemLevel": self.level, "group": 3}]}
        if method == "useRates":
            return {"rates": [{"index": 3, "name": nn.HOUND_SKILL, "minionFireSpellHit": 1.0, "minionHoundHit": self.hit}]}
        return super().call(method, **kw)


@needs_export
def test_the_explosion_uses_the_penetrated_resistance(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    plain = {"types": {"Fire": {"share": 1.0, "mult": 1.0, "pen": 0, "minPen": 0}}, "critCap": 100, "critMulti": 2.0}
    pen = {"types": {"Fire": {"share": 1.0, "mult": 1.0, "pen": 20, "minPen": 0}}, "critCap": 100, "critMulti": 2.0}
    a = nn.command_plan(_HitBuild(20, plain), set(), {"TotalDPS": 0.0})
    b = nn.command_plan(_HitBuild(20, pen), set(), {"TotalDPS": 0.0})
    assert a["boom"] == pytest.approx(a["hit"] * 0.60)
    assert b["boom"] == pytest.approx(a["hit"] * 0.80)
    assert b["hit"] == pytest.approx(a["hit"])
    assert nn._explode_crit() == 0.0  # (checked: game-27491293 GrantedEffectStatSetsPerLevel row 45775)


# (GEMR37 round 4, the manager 18:07) the boss's side (resistance from its mods, damage taken) and Min / Max MOREs
def test_the_hit_factor_reads_the_bosss_side_and_the_roll_mores():
    base = {"critCap": 100, "critMulti": 2.0}
    # a curse / exposure took the boss's Fire resistance to 25% (config 45%), and it takes 20% increased x 1.1 more
    hit = {**base, "types": {"Fire": {"share": 1.0, "mult": 1.0, "pen": 0, "minPen": 0, "resist": 25, "taken": 1.32}}}
    pre, post, how = nn.hound_hit_factor(None, hit, _resists)
    assert pre == pytest.approx(1.0) and post == pytest.approx(0.75 * 1.32)
    assert "the boss's 25%, the config's 45%" in how and "the boss takes x1.32" in how
    # penetration on the boss's own resistance
    hit["types"]["Fire"]["pen"] = 10
    assert nn.hound_hit_factor(None, hit, _resists)[1] == pytest.approx(0.85 * 1.32)
    # Min / Max damage MOREs on the roll 1632-2447: (lo x 1.5 + hi x 1) / (lo + hi)
    hit = {**base, "types": {"Fire": {"share": 1.0, "mult": 1.0, "pen": 0, "minPen": 0, "minMore": 1.5, "maxMore": 1.0}}}
    pre, post, _ = nn.hound_hit_factor(None, hit, _resists, 1632, 2447)
    assert pre == pytest.approx((1632 * 1.5 + 2447) / (1632 + 2447))
    assert post == pytest.approx(pre * 0.55)
    # an older bridge (no resist / taken / roll fields): the config's resistance, x1
    hit = {**base, "types": {"Fire": {"share": 1.0, "mult": 1.0, "pen": 0, "minPen": 0}}}
    assert nn.hound_hit_factor(None, hit, _resists, 1632, 2447)[1] == pytest.approx(0.55)
