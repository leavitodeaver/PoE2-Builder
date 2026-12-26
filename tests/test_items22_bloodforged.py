"""ITEMS22 (16 Dec 2026; the manager's 22:42 row 1, an UNDERCOUNT of options): the Conquerors league's Bloodforged
suffixes (a Bloodvial's Bloodmark, Reforged: builder/search/bloodforged.py) are offered on rares without a budget cap or
in SSF: Blood Nova on a Life Flask (belt), Toxic Pustule on Poison (dagger / bow), the Moonbeam trigger (warstaff /
spear / talisman). Pure: the data rows, the pools, the PoB stand-in grants, and the trial on a stubbed Gear. Real PoB:
the probe in the ITEMS22 report (a belt carrying the Blood Nova row builds the skill)."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import bloodforged, gear as gear_mod, live_stats
from builder.search.rares import Affix

from tests.test_items22_grant_names import _pob_keys


def _row(rid: str) -> dict:
    return next(r for r in bloodforged.rows() if r["id"] == rid)


def test_rows_from_the_game():
    rows = bloodforged.rows()
    assert len(rows) == (74 if live_stats.since_1_0_1() else 70)  # (TRAIN193: 1.0.1's export has four more)
    assert all(r["level"] == 65 for r in rows)
    nova = _row("ConquerorsBeltGrantsTriggerBloodNovaOnUsingLifeFlask1")
    assert nova["tags"] == ["belt"] and nova["pob_gems"] == ["Blood Nova"]
    assert bloodforged.lines(nova) == ("Trigger Blood Nova when you use a Life Flask", "Grants Skill: Level 20 Blood Nova")
    # a bare "Grants Skill: X" becomes the Level 20 stand-in (PoB reads no levelless grant)
    assert bloodforged.lines(_row("ConquerorsBeltPurityOfFire1")) == ("Grants Skill: Level 20 Purity of Fire",)
    # a trigger whose PoB namesake is another skill keeps the game's line only (it scores 0: said in the module)
    assert bloodforged.lines(_row("ConquerorsGrantsTriggerIceFragmentsOnHitVsFrozenEnemy1")) == (
        "Trigger Ice Fragments when you Hit a Frozen enemy",)
    assert bloodforged.lines(_row("ConquerorsBootsDecompose1")) == ("Grants Skill: Level 20 Decompose",)
    # no line left with render_desc's range glitch
    assert not any(")(" in line for r in rows for line in r["lines"])


def test_stand_in_gems_are_pob_keys():
    keys = _pob_keys()
    missing = sorted({g for r in bloodforged.rows() for g in r["pob_gems"] if g.lower() not in keys})
    assert not missing, missing


@pytest.mark.parametrize("tags, wanted", [
    ({"belt", "default"}, "ConquerorsBeltGrantsTriggerBloodNovaOnUsingLifeFlask1"),
    ({"dagger", "weapon"}, "ConquerorsGrantsTriggerToxicPustuleOnPoison1"),
    ({"bow", "weapon"}, "ConquerorsGrantsTriggerToxicPustuleOnPoison1"),
    ({"warstaff", "weapon"}, "ConquerorsGrantsSpendPowerChargeToTriggerMoonbeamOnHit1"),
])
def test_pools(tags, wanted):
    assert wanted in {r["id"] for r in bloodforged.pool(tags, 82)}
    assert bloodforged.pool(tags, 64) == []  # (the Bloodvial's minimum modifier level 65)


def test_vials():
    assert bloodforged.vial("Belt", "jewellery") == "Bloodvial of Eldra"
    assert bloodforged.vial("Ring", "jewellery") == "Bloodvial of Rithva"
    assert bloodforged.vial("Gloves", "armour") == "Bloodvial of Eldra"
    assert bloodforged.vial("Bow", "weapon") == "Bloodvial of Komaki"
    assert bloodforged.vial("Quiver", None) == "Bloodvial of Komaki"


def _gear(monkeypatch, ssf=False):
    monkeypatch.setattr(gear_mod, "rare_text", lambda slot, base, level, affixes: "\n".join(
        line for a in affixes for line in a.lines))
    monkeypatch.setattr(gear_mod, "rare_price", lambda slot, affixes: 1.0 * len(affixes))
    g = object.__new__(gear_mod.Gear)
    g.pools = SimpleNamespace(roll=1.0)
    g.ctx = SimpleNamespace(ssf=ssf, budget=math.inf)
    # score: 10 a suffix line, +100 for the Blood Nova grant
    g.deltas = lambda slot, texts: [(sum(10 for l in t.splitlines() if l)
                                     + (100 if "Level 20 Blood Nova" in t else 0), None) for t in texts]
    return g


def _suffix(i):
    return Affix(f"s{i}", f"G{i}", "Suffix", 1, (f"suffix line {i}",))


def test_trial_takes_the_blood_nova_belt(monkeypatch):
    if not rules10.on():
        pytest.skip("1.0 rules only")
    g = _gear(monkeypatch)
    chosen = [_suffix(1), _suffix(2), _suffix(3)]
    current = g.deltas("Belt", ["\n".join(a.lines[0] for a in chosen)])[0][0]
    base = {"name": "Heavy Belt", "type": "Belt", "tags": ["belt", "default"]}
    option = SimpleNamespace(level=1)
    got = g.bloodforged_trial("Belt", base, option, 82, {"Prefix": 3, "Suffix": 3}, chosen, current, math.inf)
    assert got is not None
    assert "Grants Skill: Level 20 Blood Nova" in got.raw and got.raw.count("suffix line") == 2  # (in place of a suffix)
    assert got.confidence.startswith("price unknown") and got.price == 2.0  # (the plain rare's lower bound)
    assert "Bloodvial of Eldra" in got.craft_route[0]


def test_trial_ssf_and_low_level(monkeypatch):
    if not rules10.on():
        pytest.skip("1.0 rules only")
    g = _gear(monkeypatch, ssf=True)
    base = {"name": "Heavy Belt", "type": "Belt", "tags": ["belt", "default"]}
    got = g.bloodforged_trial("Belt", base, SimpleNamespace(level=1), 82, {"Prefix": 3, "Suffix": 3}, [], 0.0, math.inf)
    assert got is not None and got.price is None and got.confidence == "ssf"
    assert g.bloodforged_trial("Belt", base, SimpleNamespace(level=1), 60, {"Prefix": 3, "Suffix": 3}, [], 0.0,
                               math.inf) is None


def test_unscored_triggered_skills_are_said():
    """AUDIT100 NIT (17 Dec): a row granting a triggered skill no model reads says so in its craft note."""
    engulf = bloodforged.lines(_row("ConquerorsDaggerEngulfInDarknessChaosSkills1"))
    assert "Engulf in Darkness isn't scored" in bloodforged.unscored_note(engulf)
    # (MISSING13) GEMR19 (r10_gemr1.bloodforged_triggers) scores the Pustules from the build's own Poisons
    assert bloodforged.unscored_note(bloodforged.lines(_row("ConquerorsGrantsTriggerToxicPustuleOnPoison1"))) == ""
    assert bloodforged.unscored_note(bloodforged.lines(_row("ConquerorsBeltPurityOfFire1"))) == ""
