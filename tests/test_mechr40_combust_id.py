"""MECHR40 row 4: three 1.0 skills are named "Combust"; Temper Weapon's rate carries its own id (the bridge's SkillId
tag), so Infernal Cry's and Infernal Empowerment's Combusts no longer take it."""
from pathlib import Path

from builder.search import models


def test_of_skill_id_tags_only_the_named_skill():
    mods = models.trigger_rate(models.TEMPER_COMBUST, 0.5) + [{"kind": "Line", "skill": "Boneshatter", "line": "x"}]
    out = models.of_skill_id(mods, {models.TEMPER_COMBUST}, models.TEMPER_COMBUST_ID)
    assert [m.get("skillId") for m in out] == [models.TEMPER_COMBUST_ID] * 2 + [None]
    assert models.rates_by_name(out) == {models.TEMPER_COMBUST: 0.5}  # (readers by name still see the rate)


def test_bridge_reads_skill_id():
    lua = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert lua.count('{ type = "SkillId", skillId = mod.skillId }') == 2
    assert "not mod.skillId or (effect and effect.id == mod.skillId)" in lua
