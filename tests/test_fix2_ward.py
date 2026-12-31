"""FIX2, U349: one throw of a trap pays Runic Ward once (its burst and its Ice Fragments have no cost), the cut for too
little Ward is laid once on a skill, and a triggered summon has the minions of the uses that Ward pays for."""
from types import SimpleNamespace

import pytest

from builder.data import skill_parts
from builder.search import models
from builder.search.assumptions import WARD_CAP_TAG, Assumptions

TRAP = [("FreezingTrapThrowPlayer", "Freezing Trap"), ("FreezingTrapPlayer", "Freezing Trap"),
        ("IceFragmentsFreezingTrapPlayer", "Ice Fragments")]


@pytest.fixture
def ward(monkeypatch):
    """ward_paid on groups of (id, name) skills, every one flagged with a Ward cost of 9 at 0.2 uses a second (a support adds the
    cost to all of them), with `income` Ward a second: (the uses it charges, its cuts)."""
    def run(groups, main, income):
        held = [{"index": n, "enabled": True, "fullDPS": True, "mainActiveSkill": 1,
                 "skills": [{"id": i, "name": s} for i, s in skills]} for n, skills in enumerate(groups, 1)]

        def call(name, indices=(), actives=(), **_):
            assert name == "useRates"
            return {"rates": [{"index": i, "active": a, "name": held[i - 1]["skills"][a - 1]["name"], "speed": 0.2, "wardCost": 9.0}
                              for i, a in zip(indices, actives)]}

        build = SimpleNamespace(groups=lambda: held, main_group=lambda: held[0], call=call, ctx=None,
                                objective=SimpleNamespace(press_scales={}))
        a = Assumptions(build)
        monkeypatch.setattr(a, "_ward_income", lambda skills, mods, main, uses: (income, [], [], 67.0))
        monkeypatch.setattr(a, "ward_freed_time", lambda *args: [])
        rows = [{"name": s, "group": n, "wardCost": True, "disabled": False} for n, skills in enumerate(groups, 1) for _, s in skills]
        mods, _ = a.ward_paid(rows, [], main)
        return {k: v for k, v in build.ward_sustain.items() if isinstance(v, tuple)}, [m for m in mods if m.get("tag") == WARD_CAP_TAG]
    return run


def test_one_throw_pays_once(ward):
    uses, cuts = ward([TRAP], "Freezing Trap", 3.4)
    assert uses == {"Freezing Trap": (0.2, 0.2, 9.0)} and cuts == []  # (1.8 Ward a second of 3.4)


def test_too_little_ward_cuts_the_trap_once(ward):
    """The parts' own share of Full DPS is cut by Assumptions.child_entry_cuts, from the same plan."""
    uses, cuts = ward([TRAP], "Freezing Trap", 0.9)
    assert uses["Freezing Trap"][1] == pytest.approx(0.1)
    assert [(m["skill"], m["value"]) for m in cuts] == [("Freezing Trap", pytest.approx(-50.0))]


def test_two_groups_of_one_skill_pay_twice_and_are_cut_once(ward):
    _, cuts = ward([TRAP[:1], TRAP[:1]], "Freezing Trap", 1.8)
    assert [(m["skill"], m["value"]) for m in cuts] == [("Freezing Trap", pytest.approx(-50.0))]


def test_a_crossbow_pays_for_the_shot_not_for_loading(ward):
    uses, _ = ward([[("ExplosiveShotAmmoPlayer", "Load Explosive Shot"), ("ExplosiveShotPlayer", "Explosive Shot")]], "Explosive Shot", 9.0)
    assert set(uses) == {"Explosive Shot"}


def test_a_part_with_a_ward_cost_of_its_own_still_pays(ward):
    free = skill_parts.free_parts()
    assert {i for i, _ in TRAP[1:]} <= free and "FreezingTrapThrowPlayer" not in free
    assert not free & {"ConcussiveRunesPlayer", "RainOfBladesTriggeredPlayer", "TriggeredFistOfKalguurPlayer"}
    uses, _ = ward([[("SomeAttackPlayer", "Some Attack"), ("ConcussiveRunesPlayer", "Concussive Runes")]], "Some Attack", 9.0)
    assert set(uses) == {"Some Attack", "Concussive Runes"}


def test_the_share_that_ward_pays_for():
    sustain = {"Wardbound Minions": (0.5, 0.1, 40.0), "Nothing planned": (0.0, 0.0, 40.0), "_share": 0.2}
    assert models.ward_paid_share(sustain, "Wardbound Minions") == pytest.approx(0.2)
    assert models.ward_paid_share(sustain, "Nothing planned") == models.ward_paid_share(sustain, "Fireball") == 1.0
    assert models.ward_paid_share(None, "Wardbound Minions") == models.ward_paid_share(sustain, "_share") == 1.0
