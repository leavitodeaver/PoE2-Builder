"""(PARSE4 row 1) floored_counts: fractional mean counts PoB floors go in as ceil for their share, floor the rest."""
import pathlib
import re

import pytest

from builder.search import conditions, floored_counts

POB = pathlib.Path(__file__).resolve().parents[1] / "vendor" / "PathOfBuilding-PoE2" / "src"


def _split(found, uptimes=None, off=None):
    uptimes, off = ({} if uptimes is None else uptimes), ({} if off is None else off)
    means = floored_counts.split(found, uptimes, off, conditions.SWITCH_ON)
    return means, uptimes, off


def test_charges_split_ceil_share_floor_rest():
    found = {"overridePowerCharges": (2.6, "held")}
    means, up, off = _split(found)
    assert found["overridePowerCharges"][0] == 3.0
    assert up["overridePowerCharges"] == pytest.approx(0.6)
    assert off["overridePowerCharges"] == 2.0
    assert means == {"overridePowerCharges": 2.6}
    # the weighed reading of a line per whole charge is the line at the mean
    assert up["overridePowerCharges"] * 3 + (1 - up["overridePowerCharges"]) * 2 == pytest.approx(2.6)


def test_charges_under_one_left_as_before():
    """An unset override is the MAXIMUM (CalcPerform 929), so no '0 charges' off state: left as it was."""
    found = {"overrideFrenzyCharges": (0.6, "held")}
    means, up, off = _split(found)
    assert found["overrideFrenzyCharges"][0] == 0.6 and "not counted" in found["overrideFrenzyCharges"][1]
    assert not up and not off and not means


def test_count_box_under_one_off_is_unset():
    found = {"multiplierBeenHitRecently": (0.5, "hits")}
    _, up, off = _split(found)
    assert found["multiplierBeenHitRecently"][0] == 1.0 and up["multiplierBeenHitRecently"] == pytest.approx(0.5)
    assert "multiplierBeenHitRecently" not in off  # (False: the box unset, PoB's 0)


def test_sigil_off_is_zero_not_its_placeholder():
    found = {"sigilOfPowerStages": (0.5, "stages")}
    _, _, off = _split(found)
    assert off["sigilOfPowerStages"] == 0  # (unset would be the placeholder, 1 stage)


def test_small_share_under_one_kept():
    found = {"sigilOfPowerStages": (0.03, "stages")}
    _, up, off = _split(found)
    assert found["sigilOfPowerStages"][0] == 0.03 and not up and not off


def test_skips_whole_shared_and_other_boxes():
    found = {"multiplierCombo": (3.0, "w"), "multiplierWitheredStackCount": (4.0, "ramp"), "multiplierRage": (12.5, "r"),
             "ShockStacks": (1.4, "s")}
    up = {"multiplierWitheredStackCount": 0.3, "ShockStacks": 0.2}
    means, up, off = _split(found, up)
    assert not means and found["multiplierRage"][0] == 12.5 and found["ShockStacks"][0] == 1.4


def test_extra_tuple_parts_kept():
    found = {"multiplierCombo": (2.5, "b", 0.9)}
    _split(found)
    assert found["multiplierCombo"][2:] == (0.9,)


def test_every_box_is_a_condition():
    names = {c.var for c in conditions.CONDITIONS}
    assert set(floored_counts.FLOORED_COUNTS) <= names


@pytest.mark.skipif(not (POB / "Modules" / "ConfigOptions.lua").exists(), reason="PoB source not present")
def test_every_box_reaches_a_floored_multiplier_in_pob():
    """Each box's apply sets a Multiplier (or a charge count, CalcPerform 996) that PoB's Multiplier tags read."""
    text = (POB / "Modules" / "ConfigOptions.lua").read_text(encoding="utf-8", errors="replace")
    for var in floored_counts.FLOORED_COUNTS:
        m = re.search(r'var = "%s".*?\n(.*?)\n\t\{ var' % var, text, re.S)
        assert m, var
        if var.startswith("override"):
            assert re.search(r'NewMod\("(Power|Frenzy|Endurance)Charges", "OVERRIDE"', m.group(1)), var
        else:
            assert '"Multiplier:' in m.group(1), var
    store = (POB / "Classes" / "ModStore.lua").read_text(encoding="utf-8", errors="replace")
    assert "local mult = m_floor(base / (tag.div or 1) + 0.0001)" in store
