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
