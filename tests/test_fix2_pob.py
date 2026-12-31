"""FIX2 on real PoB (the newest 1.0 overlay): what the mends take for granted about Path of Building, asked of it directly."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

from builder.search import conditions, packs

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27643583"
MACE = "Rarity: Rare\nProbe Mace\nSlim Mace\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
SPEAR = "Rarity: Rare\nProbe Spear\nHardwood Spear\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"


@pytest.fixture(scope="module")
def engine():
    if not (OVERLAY / "stubs.tsv").exists():
        pytest.skip("no 1.0 PoB data overlay 27643583")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_TREE")}
    os.environ.pop("POE2_RULES", None)
    os.environ.update({"POE2_TREE": "1.0", "POE2_POB_DATA": "1.0", "POE2_POB_DATA_DIR": str(OVERLAY)})
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        made = PobEngine()
        try:
            yield made
        finally:
            made.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def fresh(engine, weapon, *gems):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    if weapon:
        engine.call("equip", slot="Weapon 1", raw=weapon)
    engine.call("addSkillGroup", text="\n".join(gems), main=True)


def dealt(engine, **boxes) -> float:
    return engine.call("setConfig", vars=boxes, fields=["TotalDPS"])["stats"]["TotalDPS"]


def test_attrition_counts_a_rares_seconds_and_no_normal_monsters(engine):
    """(U338) a mapping request scores one Normal monster, so the seconds had to be read with the Rare box on."""
    fresh(engine, MACE, "Rolling Slam 20/0 1")
    engine.call("addSkillGroup", text="Attrition 20/0 1", main=False)
    config = lambda **more: {"enemyIsBoss": "None", packs.RARE_BOX: False, conditions.PRESENCE_SECONDS_VAR: 0, **more}
    plain = dealt(engine, **config())
    assert plain > 0 and dealt(engine, **config(**{conditions.PRESENCE_SECONDS_VAR: 40})) == pytest.approx(plain)
    rare = dealt(engine, **config(**{packs.RARE_BOX: True}))
    waited = dealt(engine, **config(**{packs.RARE_BOX: True, conditions.PRESENCE_SECONDS_VAR: 40}))
    assert rare == pytest.approx(plain) and waited / rare == pytest.approx(1.2, abs=0.02)  # (1% more every 2 s)


def test_the_two_steps_of_gain_stand_in_pobs_own_offence(engine):
    """(U359) the bridge found PoB's function that adds the gained damage and put its own in its place."""
    fresh(engine, SPEAR, "Rapid Assault 20/0 1")
    engine.call("stats", fields=["TotalDPS"])
    got = engine.lua.run("return tostring(bridge.gainInStepsInstalled) .. ' ' .. tostring(bridge.gainInStepsFound)", "fix2_gain")
    said = got[0] if isinstance(got, (list, tuple)) else got
    assert (said.decode() if isinstance(said, bytes) else str(said)).split() == ["true", "true"]


def test_the_amulets_version_raises_the_maximum_cold_resistance(engine):
    """(U339) a version Path of Building doesn't list, written by base_variants: its own line counts, the others' don't."""
    from builder.data import GameData, data_dir
    from builder.search import base_variants

    data = GameData(data_dir())
    unique = next(u for u in data.uniques if u["name"] == "Eventide Petals")
    copies = base_variants.offered_copies(unique, {b["name"] for b in data.bases})
    assert len(copies) == 3
    most, ward = [], []
    for raw in [unique["raw"]] + [c["raw"] for c in copies]:
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("equip", slot="Amulet", raw=raw)
        got = engine.call("stats", fields=["ColdResist", "MissingColdResist", "Ward"])
        most.append(got["ColdResist"] + got["MissingColdResist"]); ward.append(got["Ward"])  # (the Resistance and what is left up to its maximum)
    assert most[1] - most[0] in (2, 3) and most[2] == most[3] == most[0], (most, ward)
    assert ward[1] > 0 and ward[2] > 0, (most, ward)


def test_the_squire_with_an_empty_gem_counts_one_skill(engine):
    """(U339) his weapon's own attack is "a different Skill" by itself: one 20% more, and the rotation leaves it as it is."""
    fresh(engine, MACE, "Summon Squire 20/0 1")
    index = next(g["index"] for g in engine.call("groups")["groups"] if g["gems"] and g["gems"][0]["name"] == "Summon Squire")
    told = engine.call("companionSkills", index=index)
    assert [r["name"] for r in told["skills"]] == ["Mace Strike"] and told["more"] == 20
