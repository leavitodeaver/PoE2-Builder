"""(FIXUP5, AUDIT98 A67-370, an OVERCOUNT) Blades of the Blackguard: "This Skill is Triggered when you use a Slam"
(game 27404403 weaponmaster_triggered_blade_pillar/statset_0.csd) and "Triggering a Skill does not count as using it"
(KeywordPopups 196): a Triggered Slam as the main skill fires no Blades. A totem's Slam stays counted, labelled."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import master_at_arms as maa

pytestmark = pytest.mark.usefixtures("old_tree_file")  # (the Master at Arms as a preview: the old tree alone has them so)


def _run(monkeypatch, types):
    from builder.search import bosses

    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.4, ""))
    gems = {"X Slam": {"tags": ["attack", "slam", "melee"], "skillTypes": types}}
    build = SimpleNamespace(ctx=SimpleNamespace(gems=gems), equipped={})
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 1.0,
             "AreaOfEffectRadius": 20.0}
    maa.before_call(build, "setClass", {"className": "Duelist"})
    _mods, notes, added = maa.maa_model(build, SimpleNamespace(name="X Slam"), stats)
    row = next(n for n in notes if n["label"].startswith("Blades of the Blackguard"))
    return added, row


def test_a_used_slam_fires_blades_a_triggered_one_none(monkeypatch):
    used, row = _run(monkeypatch, ["Attack", "Melee", "Slam", "Area"])
    trig, trow = _run(monkeypatch, ["Attack", "Melee", "Slam", "Area", "Triggered", "Triggerable"])
    assert used > 0 and row["value"] == f"{used:,.0f} DPS"  # (the Blades are this build's only added damage)
    assert trig == 0
    assert "totem" not in row["basis"]
    assert trow["value"] == 0 and "KeywordPopups 196" in trow["basis"]


def test_a_totem_slam_stays_counted_and_labelled(monkeypatch):
    added, row = _run(monkeypatch, ["Attack", "Melee", "Slam", "Area", "UsedByTotem", "UsedByProxy"])
    assert added > 0 and "used by a totem (UsedByProxy)" in row["basis"]
