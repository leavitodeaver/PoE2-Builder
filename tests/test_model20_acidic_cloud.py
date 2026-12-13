"""R10 MODEL20: 1.0 Acidic Concoction's cloud and Detonated blast (models.acidic_cloud_10_model), pure."""
from __future__ import annotations

import math

import pytest

from builder.search import conditions, models

CLOUD = {"label": "Gas Cloud", "PoisonDPS": 550.0, "PoisonDuration": 4.0, "Duration": 6.0}
BLAST = {"label": "Explosion", "AverageDamage": 978.0}


def _model(**kw):
    args = dict(throws=0.5, h=2.0, limit=4.0, duration=4.0, poison_dps=1000.0, cloud=CLOUD, blast=BLAST, det_rate=0.0,
                stay_cloud=1.0, stay_det=1.0)
    args.update(kw)
    return models.acidic_cloud_10_model(**args)


def test_no_poisoning_main_no_cloud():
    factor, added, notes = _model(h=0.0, poison_dps=0.0)
    assert (factor, added) == (1.0, 0.0) and "no cloud" in notes[0]["basis"]


def test_no_throws_nothing():
    assert _model(throws=0.0)[:2] == (1.0, 0.0)


def test_cloud_poison_held_and_scaled_per_poison_transformed():
    factor, added, notes = _model()
    # every throw (P = 2 s <= D = 4 s: the boss stays Poisoned): n = min(h P, steady) = min(4, 4) = 4 transformed,
    # the cloud's one Poison x (1 + 0.3 x 4) = x2.2, held min(1, (6 + 4) / 2) = 100%: 550 x 2.2 = 1,210
    assert added == pytest.approx(550 * 2.2)
    assert factor > 1.0 and "Necrotic" in notes[0]["basis"]


def test_one_poison_per_pob_stack():
    # PoB's PoisonDPS for 3 stacks of the cloud's Poison: one Poison is a third
    cloud = {**CLOUD, "PoisonDPS": 1650.0, "PoisonStacksMax": 3.0, "PoisonStackPotential": 1.5}
    assert models.acidic_cloud_poison(cloud) == (pytest.approx(550.0), 4.0)


def test_detonator_blasts_and_shortens_the_cloud():
    _, without, _ = _model(stay_cloud=0.2)
    _, with_det, notes = _model(det_rate=1.0, stay_cloud=0.2)
    found = 1 - math.exp(-6.0)
    # the blasts: 978 a hit x the clouds found x one cloud each 2 s
    assert with_det - without > 978 * found / 2 * 0.9
    assert "blast" in notes[0]["basis"]


def test_never_when_nothing_gains():
    factor, added, notes = _model(cloud={**CLOUD, "PoisonDPS": 0.0}, blast={}, limit=4.0, h=10.0, duration=0.1)
    assert added == 0.0


def test_the_cloud_set_is_never_scored_as_hits():
    assert "Acidic Concoction" in conditions.NO_HIT_STAT_SETS["Gas Cloud"]


def test_acidic_burst_lines_reads_the_patched_sets_and_a_detonator_main(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)  # (the 1.0 rules: the default)
    from types import SimpleNamespace

    from builder import rules10
    from builder.search.assumptions import Assumptions

    assert rules10.on()
    sets = [{"label": "Flask", "AverageDamage": 400.0}, CLOUD, BLAST]

    class B:
        ctx = SimpleNamespace(gems={"Explosive Shot": {"skillTypes": ["Attack", conditions.DETONATOR]}}, request=None)
        boss_held = None

        def groups(self):
            return [{"index": 1, "enabled": True, "skills": [{"name": "Explosive Shot"}]},
                    {"index": 2, "enabled": True, "skills": [{"name": "Acidic Concoction"}]}]

        def main_group(self):
            return self.groups()[0]

        def call(self, name, **kw):
            if name == "activeSkills":
                return {"skills": [{"name": "Acidic Concoction"}, {"name": "Explosive Shot"}]}
            if name == "setRates":
                assert (kw["index"], kw["active"]) == (2, 1)
                return {"sets": sets}
            return {"PoisonDPS": 1000.0, "PoisonStacksMax": 4, "PoisonDuration": 4.0, "Speed": 2.0, "HitChance": 100.0,
                    "PoisonChance": 100.0}

    me = SimpleNamespace(build=B(), main_skill=lambda: "Explosive Shot", throw_rate=lambda n: (0.5, "flask"),
                         acidic_factor=1.0, detonator_rate=lambda index: (0.0, "no Detonator in the build"))
    me.acidic_cloud_inputs = lambda hits, share=None: Assumptions.acidic_cloud_inputs(me, hits, share)
    me.acidic_main_share = lambda skills, main: Assumptions.acidic_main_share(me, skills, main)
    mods, notes = Assumptions.acidic_burst_lines(me)
    assert notes[0]["entry"] == models.ACIDIC_CLOUD_ENTRY_10
    assert "Explosive Shot (a Detonator) 2.00 hits a second" in notes[0]["basis"]
    assert models.added_total(mods) > 550  # (the cloud's Poison x its 30% a Poison, and the blasts)
    sets[1:] = []  # (no data patch: the Necrotic transform alone, as before)
    mods, notes = Assumptions.acidic_burst_lines(me)
    assert notes[0]["entry"] == models.ACIDIC_ENTRY_10 and models.added_total(mods) == 0


def test_a_detonator_main_sets_off_the_clouds_at_its_share_of_the_fight(monkeypatch):
    """(R10 MODEL24, AUDIT92 A67-254, an OVERCOUNT) a Detonator main pressed 60% of the fight (objective.busy 0.4)
    Detonates the clouds and lays its Poisons at that share (main_time_share), not at PoB's Speed for the whole fight."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    sets = [CLOUD, BLAST]
    seen = {}

    class B:
        ctx = SimpleNamespace(gems={"Explosive Shot": {"skillTypes": ["Attack", conditions.DETONATOR]}}, request=None)
        boss_held = None
        main_cost_cut = None
        main_hit_cut = None
        objective = SimpleNamespace(press_scales={}, busy=lambda: 0.4)

        def groups(self):
            return [{"index": 1, "enabled": True, "skills": [{"name": "Explosive Shot"}]},
                    {"index": 2, "enabled": True, "skills": [{"name": "Acidic Concoction"}]}]

        def main_group(self):
            return self.groups()[0]

        def call(self, name, **kw):
            if name == "activeSkills":
                return {"skills": [{"name": "Acidic Concoction", "group": 2}, {"name": "Explosive Shot", "group": 1}]}
            if name == "setRates":
                return {"sets": sets}
            return {"PoisonDPS": 1000.0, "PoisonStacksMax": 4, "PoisonDuration": 4.0, "Speed": 2.0, "HitChance": 100.0,
                    "PoisonChance": 100.0}

    me = SimpleNamespace(build=B(), main_skill=lambda: "Explosive Shot", throw_rate=lambda n: (0.5, "flask"),
                         acidic_factor=1.0, detonator_rate=lambda index: (0.0, "no Detonator in the build"))
    me.acidic_cloud_inputs = lambda hits, share=None: seen.setdefault("cloud", Assumptions.acidic_cloud_inputs(
        me, hits, share))
    me.acidic_main_share = lambda skills, main: Assumptions.acidic_main_share(me, skills, main)
    mods, notes = Assumptions.acidic_burst_lines(me)
    assert seen["cloud"][2] == pytest.approx(2.0 * 0.6)  # (the Detonations a second: 2 hits x 60% of the fight)
    assert "1.20 hits a second (x0.60: its share of the fight" in notes[0]["basis"]
    me.build.objective = SimpleNamespace(press_scales={}, busy=lambda: 0.0)  # (pressed all fight: as before)
    seen.clear()
    Assumptions.acidic_burst_lines(me)
    assert seen["cloud"][2] == pytest.approx(2.0)
