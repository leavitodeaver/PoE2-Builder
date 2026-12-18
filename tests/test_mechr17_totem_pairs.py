"""MECHR17 (AUDIT102 A67-406, an OVERCOUNT as Shockwave Totem's): models.TOTEM_BUILT_IN holds every placer / built-in
pair of the 1.0 data (a SummonsTotem skill granting a hidden UsedByTotem skill), so no placer stays the calculated skill."""
import re
from pathlib import Path

import pytest

from builder.search.models import TOTEM_BUILT_IN, TOTEM_USE_COST_1_0

DATA = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27434897" / "Data"
if not DATA.exists():
    DATA = Path("C:/PROJECTS/PoE2 Builder/data/pob-data-1_0/game-27434897/Data")


def _data_pairs():
    skills = {}
    for f in sorted((DATA / "Skills").glob("*.lua")):
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r'^skills\["(\w+)"\] = \{(.*?)^\}', text, re.S | re.M):
            name = re.search(r'^\tname = "([^"]*)"', m.group(2), re.M)
            types = re.search(r'^\tskillTypes = \{([^}]*)\}', m.group(2), re.M)
            skills[m.group(1)] = (name.group(1) if name else "", types.group(1) if types else "")
    gems = (DATA / "Gems.lua").read_text(encoding="utf-8")
    pairs = {}
    for m in re.finditer(r'grantedEffectId = "(\w+)",(.*?)\n\t\},?\n', gems, re.S):
        gid = m.group(1)
        if gid in skills and "SkillType.SummonsTotem]" in skills[gid][1]:
            for e in re.findall(r'additionalGrantedEffectId\d = "(\w+)"', m.group(2)):
                if e in skills and "SkillType.UsedByTotem]" in skills[e][1]:
                    pairs[skills[gid][0]] = skills[e][0]
    return pairs


@pytest.mark.skipif(not (DATA / "Gems.lua").exists(), reason="no 1.0 data overlay here")
def test_table_holds_every_pair_of_the_1_0_data():
    pairs = _data_pairs()
    assert pairs, "the scan found no pair: the data layout changed"
    assert pairs == TOTEM_BUILT_IN


def test_the_new_pairs_and_their_costs():
    assert TOTEM_BUILT_IN["Burning Effigy"] == "Molten Effusion"
    assert TOTEM_BUILT_IN["Izaro's Prototype"] == "Detonating Pulse"
    assert TOTEM_USE_COST_1_0["Molten Effusion"][0] == 0.0
    assert TOTEM_USE_COST_1_0["Detonating Pulse"][0] == 0.0
