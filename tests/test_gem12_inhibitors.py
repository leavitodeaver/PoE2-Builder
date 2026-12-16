"""R10 GEM12 (16 Dec 2026): 1.0's Infusion / Cold / Fire / Lightning Inhibitor: what they stop the supported spell
consuming (per element), and their more damage at the share of the fight the Infusion is held (r10_gem12's note)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, r10_gem12

GROUPS = [{"index": 1, "gems": [{"name": "Fireball"}, {"name": "Cold Inhibitor"}]},
          {"index": 2, "gems": [{"name": "Arc"}, {"name": "Infusion Inhibitor"}]},
          {"index": 3, "gems": [{"name": "Frostbolt"}]}]


def test_an_element_inhibitor_blocks_its_own_element_only():
    assert conditions.inhibited_skills(GROUPS, "Cold") == {"Fireball", "Arc"}
    assert conditions.inhibited_skills(GROUPS, "Fire") == {"Arc"}
    assert conditions.inhibited_skills(GROUPS, True) == {"Arc"}
    assert conditions.inhibited_skills(GROUPS) == set()  # (charges: none of these blocks them)


def test_unblocked_consumers_drop_only_the_blocked_elements(monkeypatch):
    monkeypatch.setattr(conditions, "infusion_consumers",
                        lambda: {"Fireball": ("Fire", "Cold"), "Arc": ("Lightning",), "Frostbolt": ("Cold",)})
    got = conditions.unblocked_consumers(GROUPS, {"Fireball", "Arc", "Frostbolt"})
    assert got == {"Fireball": ("Fire",), "Frostbolt": ("Cold",)}


HELD = {"Fire": (0.5, "f"), "Cold": (0.2, "c"), "Lightning": (0.0, "l"), "Verisium": (0.0, "v")}
MAIN = SimpleNamespace(name="Fireball", group=None)


def test_shares_and_mods():
    assert r10_gem12.inhibitor_shares("Cold Inhibitor", HELD)[0] == 0.2
    assert r10_gem12.inhibitor_shares("Infusion Inhibitor", HELD)[0] == pytest.approx(1 - 0.5 * 0.8)
    mods, notes = r10_gem12.inhibitors_10(MAIN, {"Cold Inhibitor": 15}, HELD)
    assert {(m["name"], m["type"], m["value"]) for m in mods} == {("FireDamage", "MORE", 3.0),
                                                                  ("LightningDamage", "MORE", 3.0)}
    assert "consumes none" in notes[0]["basis"]
    mods, _ = r10_gem12.inhibitors_10(MAIN, {"Infusion Inhibitor": 15}, HELD)
    assert [(m["name"], m["value"]) for m in mods] == [("Damage", pytest.approx(9.0))]
    mods, notes = r10_gem12.inhibitors_10(MAIN, {"Lightning Inhibitor": 15}, HELD)
    assert mods == [] and "+0" in notes[0]["play"]
    mods, notes = r10_gem12.inhibitors_10(MAIN, {}, HELD, side=("Fire Inhibitor",))
    assert mods == [] and notes[0]["value"] == "+0"


def test_the_1_0_tables_are_the_overlays_carriers_of_each_cannot_consume_infusions_stat():
    import re
    from pathlib import Path

    skills = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27404403" / "Data" / "Skills"
    if not skills.is_dir():
        pytest.skip("the 1.0 overlay game-27404403 isn't on disk")
    found: dict[str, str] = {}
    for f in skills.glob("*.lua"):
        for m in re.finditer(r'^skills\["([^"]+)"\] = \{\n\tname = "([^"]+)"(.*?)^\}', f.read_text(encoding="utf-8"),
                             re.S | re.M):
            for stat in re.findall(r'"(cannot_consume_(?:[a-z]+_)?infusions)"', m.group(3)):
                found[m.group(2)] = stat
    assert {n for n, s in found.items() if s == "cannot_consume_infusions"} == set(conditions.INFUSION_BLOCKERS_10)
    assert {n: s.split("_")[2].capitalize() for n, s in found.items() if s != "cannot_consume_infusions"} \
        == conditions.ELEMENT_INFUSION_BLOCKERS
