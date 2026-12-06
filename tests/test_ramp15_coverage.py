"""RAMP15 (coverage, COVU4 family 1 in RAMP's ground): each stat the RAMP15 entries close is covered for its skill, the
constants are PoB's, and each model moves its number. Engine-free."""
import pathlib
import re

import pytest

from builder.ledger import coverage
from builder.search import fight_ramp as fr
from builder.search import models


def _pob_const(skill: str, stat: str) -> float:
    """A constant stat of a skill in PoB's skill data (Data/Skills/*.lua)."""
    for f in pathlib.Path("vendor/PathOfBuilding-PoE2/src/Data/Skills").glob("*.lua"):
        text = f.read_text(encoding="utf-8")
        start = text.find(f'skills["{skill}"] = {{')
        if start < 0:
            continue
        end = text.find('\nskills["', start + 10)
        m = re.search(r'\{ "' + re.escape(stat) + r'", (-?\d+) \}', text[start:end if end > 0 else len(text)])
        assert m, (skill, stat)
        return float(m.group(1))
    raise AssertionError(skill)


@pytest.mark.parametrize("stat, skill", [
    ("death_from_above_volley_delay_ms", "Death From Above"),
    ("projectile_maximum_duration_override_ms", "Ice Shard"),
    ("channel_start_lock_cancelling_of_cast_time_%", "Kelari's Judgment")])
def test_ramp15_batch1_covered(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and "ramp15" in got[1], got


def test_the_volley_constants_are_pobs():
    count, delay, blast = fr.VOLLEY_SKILLS["Supporting Fire"]
    assert count == _pob_const("DeathFromAboveDaemonMinion", "death_from_above_number_of_volleys")
    assert delay * 1000 == _pob_const("DeathFromAboveDaemonMinion", "death_from_above_volley_delay_ms")
    assert blast * 1000 == _pob_const("DeathFromAboveDaemonMinion", "explosion_delay_ms")
    minions = pathlib.Path("vendor/PathOfBuilding-PoE2/src/Data/Minions.lua").read_text(encoding="utf-8")
    tact = minions[minions.find('minions["TacticianMinion"]'):]
    skills = tact[tact.find("skillList"):tact.find("}", tact.find("skillList"))]
    assert re.findall(r'"(\w+)"', skills) == ["DeathFromAboveDaemonMinion"]  # (its only skill)


def test_volley_times_spread_each_use():
    assert fr.volley_times([1.0, 4.0], 3, 0.75) == pytest.approx([1.0, 1.75, 2.5, 4.0, 4.75, 5.5])
    assert fr.volley_times([1.0], 2, 0.5, 0.25) == pytest.approx([1.25, 1.75])


class _Obj:
    def __init__(self, dps):
        self.whole_scales, self._dps, self.life_factor, self.uptime_factor = {}, dps, 1.0, 1.0

    def dps(self, stats):
        return self._dps

    def whole(self):
        return 1.0


class _B:
    def __init__(self, dps, fields, gem):
        self.objective, self.stats, self._fields, self.gem = _Obj(dps), {"Minion.CombinedDPS": dps, "CombinedDPS": 0.0}, fields, gem

    def call(self, what, **kw):
        return self._fields

    def main_group(self):
        return {"index": 1, "gems": [{"name": self.gem, "support": False, "enabled": True}]}


B06 = {"Minion.Speed": 0.30609121518212, "Minion.Cooldown": 3.267, "Minion.StoredUses": 1.0, "Minion.UseTime": 0.755,
       "Minion.CombinedDPS": 3_436_963.0, "Minion.TotalDPS": 3_436_963.0, "CombinedDPS": 0.0}


def test_supporting_fire_volleys_lengthen_a_short_fight(monkeypatch):
    from builder.search import conditions as C
    monkeypatch.setattr(C, "boss_pool", lambda name, reading=None: 14_500_006.0)
    other = _B(3_436_963.0, B06, "Raise Zombie")
    fr.main_uses_scale(other)
    before = other.objective.whole_scales[fr.USES_KEY]
    sf = _B(3_436_963.0, B06, "Supporting Fire")
    notes = fr.main_uses_scale(sf)
    after = sf.objective.whole_scales[fr.USES_KEY]
    assert after < before
    basis = notes[0]["basis"]
    assert "6 volleys 0.75 s apart" in basis and f"all at once (PoB's): x{before:.3f}" in basis and "later still" in basis
    print(f"b06 shape: x{before:.3f} -> x{after:.3f}")
    # a long fight: the spread costs little
    monkeypatch.setattr(C, "boss_pool", lambda name, reading=None: 3_436_963.0 * 300)
    long = _B(3_436_963.0, B06, "Supporting Fire")
    fr.main_uses_scale(long)
    assert long.objective.whole_scales[fr.USES_KEY] > 0.98


def test_judgment_start_lock_never_binds_the_modelled_channel():
    lock = _pob_const("HandSlamSandDjinn", "channel_start_lock_cancelling_of_cast_time_%") / 100
    cast = 0.5  # (HandSlamSandDjinn castTime)
    assert lock == 1.0 and models.JUDGMENT_STAGE_SECONDS == cast
    assert models.JUDGMENT_STAGES * models.JUDGMENT_STAGE_SECONDS >= lock * cast


def test_ice_shard_duration_is_pobs_180_ms_on_its_only_skill():
    assert _pob_const("FrostBoltSkeletonMageMinion", "projectile_maximum_duration_override_ms") == 180
