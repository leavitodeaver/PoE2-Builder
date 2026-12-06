"""RAMP15 (coverage, COVU4 family 1 in RAMP's ground): each stat the RAMP15 entries close is covered for its skill, the
constants are PoB's, and each model moves its number. Engine-free."""
import pathlib
import re

import pytest

_TREE = __import__("pathlib").Path(__file__).resolve().parents[1]  # (the test's own tree: a probe server runs from its own folder)

from builder.ledger import coverage
from builder.search import fight_ramp as fr
from builder.search import models


def _pob_const(skill: str, stat: str) -> float:
    """A constant stat of a skill in PoB's skill data (Data/Skills/*.lua)."""
    for f in (_TREE / "vendor/PathOfBuilding-PoE2/src/Data/Skills").glob("*.lua"):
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
    minions = (_TREE / "vendor/PathOfBuilding-PoE2/src/Data/Minions.lua").read_text(encoding="utf-8")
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


# ---- batch 2: Skeletal Reavers' Enrage (models.reaver_enrage_model) ----
def test_the_reaver_constants_are_pobs():
    assert models.ENRAGE_DEGEN_PCT * 60 == _pob_const("EnrageSkeletonReaverMinion", "reaver_enrage_base_life_%_degen_per_minute")
    assert models.ENRAGE_DEGEN_MORE * 100 == _pob_const("EnrageSkeletonReaverMinion", "reaver_enrage_decay_rate_increase_+%_final")
    assert models.ENRAGE_RAGE_ON_HIT == _pob_const("EnrageSkeletonReaverMinion", "gain_x_rage_on_attack_hit")
    assert models.ENRAGE_RESUMMON * 1000 == _pob_const("SummonSkeletalReaversPlayer", "minion_base_resummon_time_ms")
    assert models.ENRAGE_SPEED_PER_RAGE == _pob_const("SummonSkeletalReaversPlayer", "attack_speed_+%_per_rage")
    minions = (_TREE / "vendor/PathOfBuilding-PoE2/src/Data/Minions.lua").read_text(encoding="utf-8")
    reaver = minions[minions.find('minions["RaisedSkeletonReaver"]'):]
    assert float(re.search(r"attackTime = ([\d.]+)", reaver).group(1)) == models.ENRAGE_ATTACK_TIME
    skills = (_TREE / "vendor/PathOfBuilding-PoE2/src/Data/Skills/act_int.lua").read_text(encoding="utf-8")
    assert 'name = "Skeletal Reaver Minion"' in skills and models.ENRAGE_SUMMON == "Skeletal Reaver Minion"


def test_an_enraged_reaver_dies_once_its_growing_life_loss_takes_all_its_life():
    life = models.reaver_enraged_life()
    assert life == pytest.approx(16.216, abs=1e-3)
    assert (1.2 ** life - 1) / __import__("math").log(1.2) == pytest.approx(100)  # (1% a second, x1.2 each second)
    lin = models.reaver_enraged_life(linear=True)
    assert lin + 0.1 * lin * lin == pytest.approx(100)  # (1% x (1 + 0.2 t) a second)


def test_enrage_is_pressed_only_where_its_cycle_pays():
    slow, notes = models.reaver_enrage_model(1.2, 0.0, 0.0, 3)
    assert slow and slow[0]["scale"] == pytest.approx(11.807, abs=0.05) and "Pressed" in notes[0]["basis"]
    fast, notes = models.reaver_enrage_model(4.0, 2.0, 20.0, 3)
    assert fast == [] and "Not pressed" in notes[0]["basis"] and notes[0]["value"] == "x1.000"
    assert models.reaver_enrage_model(0.0, 0.0, 0.0, 3) == ([], [])
    assert models.reaver_enrage_model(1.2, 0.0, 0.0, 3, {models.ENRAGE_ENTRY}) == ([], [])


def test_assumptions_reads_the_reaver_group(monkeypatch):
    from builder.search.assumptions import Assumptions

    class B:
        def call(self, what, **kw):
            if what == "activeSkills":
                return {"skills": [{"name": "Skeletal Reaver Minion", "group": 2}]}
            if what == "stats":
                return {"Minion.Speed": 1.2, "Minion.HitChance": 100.0}
            if what == "useRates":
                return {"rates": [{"index": 2, "minionSpeed": 1.2}]}
            return {}

        def main_group(self):
            return {"index": self.main}

        def groups(self):
            return [{"index": 2, "gems": [{"name": "Skeletal Reaver Minion", "quality": 0}]}]

    if hasattr(models, "reaver_enrage_seconds"):  # (RAMP15's own path; the MECH-B path: the test below)
        monkeypatch.delattr(models, "reaver_enrage_seconds")
    a = Assumptions.__new__(Assumptions)
    for main in (2, 1):
        a.build = B()
        a.build.main = main
        mods, notes = a.reaver_enrage()
        assert mods and notes[0]["entry"] == models.ENRAGE_ENTRY, (main, notes)


def test_the_reaver_quality_is_read_from_the_gem_name(monkeypatch):
    # (RAMP16, POE2T10648: the bridge names a group's gems by the GEM's name, "Skeletal Reaver", not the skill's)
    from builder.search.assumptions import Assumptions

    seen = {}

    class B:
        main = 2

        def call(self, what, **kw):
            if what == "activeSkills":
                return {"skills": [{"name": "Skeletal Reaver Minion", "group": 2}]}
            if what == "stats":
                return {"Minion.Speed": 1.2, "Minion.HitChance": 100.0}
            return {}

        def main_group(self):
            return {"index": 2}

        def groups(self):
            return [{"index": 2, "gems": [{"name": models.ENRAGE_GEM, "quality": 20}]}]

    monkeypatch.setattr(models, "reaver_enrage_model",
                        lambda hits, inc, quality, *a, **k: seen.setdefault("quality", quality) and ([], []) or ([], []))
    a = Assumptions.__new__(Assumptions)
    a.build = B()
    a.reaver_enrage()
    assert seen["quality"] == 20
    assert models.ENRAGE_GEM == "Skeletal Reaver"


@pytest.mark.parametrize("stat", ["reaver_enrage_base_life_%_degen_per_minute", "reaver_enrage_decay_rate_increase_+%_final"])
def test_ramp15_batch2_covered(stat):
    # (merged with MECHB113's b18c6ddb, its entry may be the one found first: either lane's closes it)
    got = coverage.stat_covered(coverage.stat_entries(), stat, "Enrage")
    assert got is not None and ("ramp15" in got[1] or "mechb113" in got[1]), got


# ---- the reconcile with MECHB113 (the manager, 5 Dec 20:07): deaths MECH-B's where its code is present ----
def test_with_mechb_the_model_gives_the_rage_over_the_alive_time_only():
    area, _ = models.reaver_rage_area(1.2, 0.0, 1.0, 16.0)
    alive, _ = models.reaver_rage_alive(1.2, 0.0, 1.0, 16.0, 2.0)
    assert alive == pytest.approx((2.0 + area) / (2.0 + models.ENRAGE_CAST + 16.0))
    mods, notes = models.reaver_enrage_model(1.2, 0.0, 0.0, 3, mechb=(4.0, 16.0))
    assert mods and mods[0]["scale"] == pytest.approx(100 * (alive - 1), abs=1e-3)
    own, _ = models.reaver_enrage_cycle(1.2, 0.0, 1.0)
    assert alive > own  # (no revive downtime in it: MECH-B's minion_boss_kill_rates charges that)
    assert "MECH-B's" in notes[0]["basis"] and "not counted here" in notes[0]["basis"]
    # the fast Reavers: their own cycle says don't press, but where the build presses, the Rage alone still pays
    fast, notes = models.reaver_enrage_model(4.0, 2.0, 20.0, 3, mechb=(4.0, 16.0))
    assert fast and fast[0]["scale"] > 0
    none, notes = models.reaver_enrage_model(1.2, 0.0, 0.0, 3, mechb=(float("inf"), 16.0))
    assert none == [] and notes[0]["value"] == "x1.000" and "press rate 0" in notes[0]["basis"]
    # an enraged life the regeneration keeps up with (MECH-B's inf): capped, Rage held
    held, _ = models.reaver_rage_alive(1.2, 0.0, 1.0, float("inf"), 2.0)
    assert held == pytest.approx(models.reaver_rage_alive(1.2, 0.0, 1.0, models.ENRAGE_LIFE_CAP, 2.0)[0])


def test_assumptions_feature_detects_mechb(monkeypatch):
    from builder.search import assumptions as A

    raw = {"name": "Skeletal Reaver Minion", "group": 2}
    if hasattr(models, "reaver_enrage_seconds"):
        monkeypatch.delattr(models, "reaver_enrage_seconds")
    assert A.Assumptions.reaver_mechb(raw) is None  # (without MECH-B's code: RAMP15's own cycle)
    monkeypatch.setattr(models, "reaver_enrage_seconds", lambda g, mode="compound", reset=float("inf"): 15.0,
                        raising=False)
    monkeypatch.setattr(models, "reaver_enrage_rate", lambda r, s, d: r, raising=False)
    every, life = A.Assumptions.reaver_mechb(raw)
    assert every == pytest.approx(4.0) and life == 15.0  # (Enrage's 4 s cooldown, no chosen press rate)
    assert A.Assumptions.reaver_mechb({**raw, "summon": {"pressRate": 0}})[0] == float("inf")


def test_mechb_life_is_read_with_the_press_restart(monkeypatch):
    # (AUDIT61 A61-16: MECHB113's 0389ac1b restarts the Life-loss ramp each press; RAMP reads the same life)
    from builder.search import assumptions as A

    raw = {"name": "Skeletal Reaver Minion", "group": 2}
    calls = []

    def seconds(regen, mode="compound", reset=float("inf")):
        calls.append(reset)
        return 70.0 if reset < float("inf") else 16.2
    monkeypatch.setattr(models, "reaver_enrage_seconds", seconds, raising=False)
    monkeypatch.setattr(models, "reaver_enrage_rate", lambda r, s, d: r, raising=False)
    every, life = A.Assumptions.reaver_mechb(raw)
    assert calls == [pytest.approx(4.0)] and life == 70.0
    # an older MECH-B signature without `reset`: its plain life
    monkeypatch.setattr(models, "reaver_enrage_seconds", lambda regen, mode="compound": 16.2, raising=False)
    assert A.Assumptions.reaver_mechb(raw)[1] == 16.2
    # not pressed (press rate 0): no reset to pass, the plain life (unused: the model gives x1)
    calls.clear()
    monkeypatch.setattr(models, "reaver_enrage_seconds", seconds, raising=False)
    assert A.Assumptions.reaver_mechb({**raw, "summon": {"pressRate": 0}}) == (float("inf"), 16.2)
