"""R10 GEM13 (16 Dec 2026): Meginord's Pride's supported Melee Attack needs 30 Glory a use, built at 50% of the boss's
Power by the player's Attack Hits (one gain each 0.5 s), so its uses come from the build's other Attack hits and Glory
lines; then 20% more Damage (r10_gem13's note)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import r10_gem13, usage

MAIN = SimpleNamespace(name="Boneshatter", group=1)
NO_LINES = {"inc": 0.0, "flat": 0.0, "presence": 0.0, "not_consume": 0.0, "retain": 0.0}


def test_alone_it_cannot_refill_its_glory():
    # its own Hit gives 10 of the 30 a use needs: no other source, no use
    assert r10_gem13.meginord_uses(2.0, 0.0, 10.0, 0.0, 30.0) == 0.0


def test_other_attack_hits_pay_for_its_uses():
    # 1 other Attack hit/s: gains (u + 1) / 1.5 a second (the 0.5 s lock), 10 each; 30 u = 10 (u + 1) / 1.5
    assert r10_gem13.meginord_uses(2.0, 1.0, 10.0, 0.0, 30.0) == pytest.approx(2 / 7, rel=1e-6)
    # the row without its own Hit: 30 u = 10 / 1.5
    assert r10_gem13.meginord_uses(2.0, 1.0, 10.0, 0.0, 30.0, own=False) == pytest.approx(2 / 9, rel=1e-6)
    # a flat 5 Glory/s ("generate 10 Glory every 2 seconds"): 30 u = 10 u + 5
    assert r10_gem13.meginord_uses(2.0, 0.0, 10.0, 5.0, 30.0) == pytest.approx(0.25, rel=1e-6)
    # PoB's rate is the cap
    assert r10_gem13.meginord_uses(0.1, 5.0, 10.0, 0.0, 30.0) == 0.1


def test_model_scales_dps_and_gives_twenty_percent_more():
    mods, notes, share = r10_gem13.meginord_10(MAIN, 2.0, 1.0, "Sword Slash 1.00 hits/s", NO_LINES, 20.0, "",
                                               (30.0, 50.0, 20.0))
    assert share == pytest.approx(1 / 7, rel=1e-5)
    damage = next(m for m in mods if m["name"] == "Damage")
    dps = next(m for m in mods if m["name"] == "DPS")
    assert damage["type"] == "MORE" and damage["value"] == 20
    assert dps["value"] == pytest.approx(100 * (1 / 7 - 1), abs=1e-3)
    assert "Row, its own Hits not counted" in notes[0]["basis"] and "weave in another Attack" in notes[0]["play"]
    mods, notes, share = r10_gem13.meginord_10(MAIN, 2.0, 0.0, "", NO_LINES, 20.0, "", (30.0, 50.0, 20.0))
    assert share == 0.0 and [m["value"] for m in mods] == [-100] and notes[0]["value"] == "x0.000"


def test_glory_lines_lower_the_cost_and_raise_the_gain():
    lines = {**NO_LINES, "inc": 100.0, "not_consume": 0.5}  # 20 a gain, 15 a use: it pays for itself
    _, _, share = r10_gem13.meginord_10(MAIN, 1.0, 0.0, "", lines, 20.0, "", (30.0, 50.0, 20.0))
    assert share == 1.0


def test_usage_reads_its_glory_as_glory_on_hit_under_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    needs = usage.requirements("Meginord's Pride", {"stats": {"active_skill_requires_X_glory": 30}})
    assert [n.kind for n in needs] == ["glory on hit"]
    monkeypatch.setattr(rules10, "on", lambda: False)
    needs = usage.requirements("Meginord's Pride", {"stats": {"active_skill_requires_X_glory": 30}})
    assert [n.kind for n in needs] == ["never"]


def test_blocker_allows_the_main_group_only(monkeypatch):
    groups = [{"index": 1, "enabled": True, "main": True, "gems": [{"name": "Boneshatter"}, {"name": "Meginord's Pride"}]},
              {"index": 2, "enabled": True, "gems": [{"name": "Sword Slash"}]}]
    build = SimpleNamespace(groups=lambda: groups, main_group=lambda: groups[0])
    u = usage.Usage(build, SimpleNamespace(active=set()))
    assert u.glory_on_hit_blocker("Meginord's Pride") == ""
    groups[1]["gems"].append({"name": "Meginord's Pride"})
    assert "isn't the main skill's" in u.glory_on_hit_blocker("Meginord's Pride")


def test_sunder_chance_follows_the_paid_share(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    group = {"index": 1, "gems": [{"name": "Boneshatter"}, {"name": "Meginord's Pride"}]}
    build = SimpleNamespace(main_group=lambda: group, meginord_share=None)
    assert r10_gem13.meginord_sunder(build, "Boneshatter") == 1.0
    build.meginord_share = 0.25
    assert r10_gem13.meginord_sunder(build, "Boneshatter") == 0.25
    group["gems"].pop()
    assert r10_gem13.meginord_sunder(build, "Boneshatter") == 0.0
