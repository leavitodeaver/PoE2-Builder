"""R10 GEM12 (16 Dec 2026): Planned Fuse's grenades burst only when a Detonator sets them off, at most its Limit out
(r10_gem12's note; real PoB POE2T29412: x1.75 with no Detonator before)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import r10_gem12

MAIN = SimpleNamespace(name="Flash Grenade", group=1)


def test_share_of_throws_set_off():
    assert r10_gem12.planned_fuse_share(0.5, 0.0, 4) == 0.0  # no Detonator: they never burst
    assert r10_gem12.planned_fuse_share(0.5, 0.05, 4) == pytest.approx(0.4)  # 4 x 0.05 / 0.5
    assert r10_gem12.planned_fuse_share(0.5, 1.0, 4) == 1.0
    assert r10_gem12.planned_fuse_wait(0.85, 0.25) == 4.0 and r10_gem12.planned_fuse_wait(0.85, 0.0) == 0.85


def test_model_cuts_to_zero_without_a_detonator_and_names_the_rate():
    mods, notes = r10_gem12.planned_fuse_10(MAIN, 0.5, 0.0, "", (0.0, "none"), 4)
    assert mods[0]["name"] == "DPS" and mods[0]["type"] == "MORE" and mods[0]["value"] == -100
    assert notes[0]["value"] == "x0.000" and "never" in notes[0]["play"]
    mods, notes = r10_gem12.planned_fuse_10(MAIN, 0.5, 0.05, "Detonate 0.05/s", (0.0, "none"), 4)
    assert mods[0]["value"] == pytest.approx(-60) and "Row:" in notes[0]["basis"]
    mods, notes = r10_gem12.planned_fuse_10(MAIN, 0.5, 2.0, "x", (2.0, "x"), 4)
    assert mods == [] and notes[0]["value"] == "x1"


def test_detonators_are_the_typed_ones_and_the_grenade_naming_ones_outside_the_main_group():
    groups = [{"index": 1, "gems": [{"name": "Flash Grenade"}, {"name": "Planned Fuse"}]},
              {"index": 2, "gems": [{"name": "Detonate"}]}, {"index": 3, "enabled": False, "gems": [{"name": "Boom"}]}]
    gems = {"Detonate": {"skillTypes": ["Detonator"]}, "Boom": {"skillTypes": ["Detonator"]},
            "Flash Grenade": {"skillTypes": ["Detonator"]}}
    names, typed = r10_gem12.planned_fuse_detonators(groups, gems, 1, "Detonator", ("Incendiary Shot",))
    assert typed == {"Detonate"} and names == {"Detonate", "Incendiary Shot"}


def test_only_under_the_1_0_rules(monkeypatch):
    group = {"gems": [{"name": "Planned Fuse"}]}
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert r10_gem12.planned_fuse_in(group)
    assert not r10_gem12.planned_fuse_in({"gems": [{"name": "Planned Fuse", "enabled": False}]})
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert not r10_gem12.planned_fuse_in(group)
