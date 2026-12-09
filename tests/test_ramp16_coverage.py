"""RAMP16 (coverage re-verification of RAMP's 'no effect' closes): a growing Poison Cloud keeps a walking boss inside
longer (models.cloud_growth_stay, reopening RAMP12's cloud-growth close). Engine-free."""
import math
import re

import pytest

from builder.ledger import coverage
from builder.search import bosses
from builder.search import models

_TREE = __import__("pathlib").Path(__file__).resolve().parents[1]  # (the test's own tree: a probe server runs from its own folder)


def _pob_set_const(skill: str, label: str, stat: str) -> float:
    """A constant stat of one labelled stat set of a skill in PoB's skill data."""
    for f in (_TREE / "vendor/PathOfBuilding-PoE2/src/Data/Skills").glob("*.lua"):
        text = f.read_text(encoding="utf-8")
        start = text.find(f'skills["{skill}"] = {{')
        if start < 0:
            continue
        end = text.find('\nskills["', start + 10)
        body = text[start:end if end > 0 else len(text)]
        at = body.find(f'label = "{label}"')
        assert at >= 0, (skill, label)
        m = re.search(r'\{ "' + re.escape(stat) + r'", (-?\d+) \}', body[at:])
        assert m, (skill, label, stat)
        return float(m.group(1))
    raise AssertionError(skill)


@pytest.mark.parametrize("name, skill", [("Gas Arrow", "GasArrowPlayer"), ("Gas Grenade", "ToxicGrenadePlayer")])
def test_the_growth_is_pobs(name, skill):
    per_s, cap = models.CLOUD_GROWTH[name]
    stat = "active_skill_ground_effect_area_of_effect_+%_final_per_second"
    assert per_s == _pob_set_const(skill, "Poison Cloud", stat)
    assert cap == _pob_set_const(skill, "Poison Cloud", stat + "_max")


def test_no_growth_is_the_landing_radius_formula():
    rate, metres, body, radius = 0.1, 3.0, 0.3, 1.5
    k = rate * math.exp(-(radius + body) / metres)
    assert models.cloud_grown_still(radius, 2.02, 0.0, 80.0, rate, metres, body) == pytest.approx(math.exp(-k * 2.02))
    assert models.cloud_grown_share(radius, 4.0, 0.0, 80.0, rate, metres, body) == pytest.approx(
        (1 - math.exp(-k * 4.0)) / (k * 4.0), rel=1e-3)


def test_growth_keeps_the_boss_inside_longer():
    rate, metres, body, radius = 0.1, 3.0, 0.3, 1.5
    assert models.cloud_grown_radius(radius, 10.0, 20.0, 80.0) == pytest.approx(radius * math.sqrt(1.8))
    grown = models.cloud_grown_share(radius, 4.0, 20.0, 80.0, rate, metres, body)
    flat = models.cloud_grown_share(radius, 4.0, 0.0, 80.0, rate, metres, body)
    assert flat < grown < 1.0


def test_the_hook_on_a_moving_preset():
    boss = None
    for name in bosses.PRESETS if hasattr(bosses, "PRESETS") else []:
        if bosses.relocations({"_boss": name}, gain=False)[0] > 0:
            boss = {"_boss": name}
            break
    boss = boss or {"_boss": bosses.DEFAULT}
    rate = bosses.relocations(boss, gain=False)[0]
    radius = 1.5
    before_leave = -math.log(max(bosses.still_there(boss, radius, 1.0)[0], 1e-12))
    before = (bosses.stay_share(boss, radius, 3.0)[0], bosses.stay_share(boss, radius, 4.0)[0],
              bosses.stay_share(boss, radius, 2.0)[0], "x", before_leave)
    got = models.cloud_growth_stay("Gas Arrow", radius, 4.0, 3.0, 2.0, boss, before)
    if rate <= 0:
        assert got == before
        return
    assert got[0] >= before[0] - 1e-9 and got[1] >= before[1] - 1e-9 and got[2] >= before[2] - 1e-9
    assert got[4] < before[4] and "GROWS 20% radius a second" in got[3]
    assert models.cloud_growth_stay("Decompose", radius, 4.0, 3.0, 2.0, boss, before) == before


@pytest.mark.parametrize("stat, skill", [
    ("active_skill_ground_effect_area_of_effect_+%_final_per_second", "Gas Arrow"),
    ("active_skill_ground_effect_area_of_effect_+%_final_per_second_max", "Gas Grenade")])
def test_ramp16_growth_covered(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and "cloud-growth" in got[1], got
