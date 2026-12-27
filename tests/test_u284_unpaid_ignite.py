"""MISSING13, U284 (E7's find, V1-UNPAID-IGNITE): the Ignite or Bleeding of a skill with two parts is renewed by the uses the
build can pay for, not by Path of Building's full pace: an overcount of up to 1 / the paid share before. Pure; the real reading
is in test_u284_unpaid_ignite_engine.py."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions as a
from builder.search import models
from builder.search.models import Skill


def cap(share: float, tag: str, **more) -> dict:
    return {**models.raw_mod("DPS", "MORE", 100 * (share - 1), "Boneshatter", tag=tag), **more}


def build_with(mods: list[dict]) -> SimpleNamespace:
    build = SimpleNamespace(main_cost_cut_of=("Boneshatter", 1))
    a.publish_cost_cut(build, mods)
    return build


def sets(multiplier: float) -> list[dict]:
    """Two parts as PoB reads them under DPS lines of `multiplier`: its count of applications holds them (CalcOffence 5254)."""
    parts = {"Strike": (10.0, 0.8), "Shockwave": (50.0, 0.4)}
    return [{"label": k, "IgniteDPS": full * min(1.0, n * multiplier), "IgniteStackPotential": n * multiplier, "Speed": 2.0,
             "DpsMultiplier": multiplier} for k, (full, n) in parts.items()]


def test_the_cut_is_the_product_of_what_holds_the_uses():
    mods = [cap(0.3, a.MANA_CAP_TAG)]
    assert a.ailment_use_cut(build_with(mods), mods, "Boneshatter") == pytest.approx(0.3)
    mods = [cap(0.5, a.PRESS_CAP_TAG)]
    assert a.ailment_use_cut(build_with(mods), mods, "Boneshatter") == pytest.approx(0.5)
    mods = [cap(0.3, a.MANA_CAP_TAG), cap(0.5, a.PRESS_CAP_TAG)]
    assert a.ailment_use_cut(build_with(mods), mods, "Boneshatter") == pytest.approx(0.15)
    assert a.ailment_use_cut(build_with([]), [], "Boneshatter") == 1.0


def test_the_time_of_the_side_skills_is_not_taken_twice():
    # (the objective takes it off the main's whole damage, its Ignite with it: the line's own cut only)
    mods = [cap(0.4, a.MANA_CAP_TAG, time=0.7)]
    assert a.ailment_use_cut(build_with(mods), mods, "Boneshatter") == pytest.approx(0.4)


def test_a_use_that_is_not_paid_renews_nothing():
    skill = Skill("Boneshatter", 1, attack=True, melee=True, stat_set="Shockwave")
    shares = {"Strike": 1.0, "Shockwave": 1.0}

    def total(multiplier: float, uses: float) -> float:
        rows = sets(multiplier)
        mods, _ = models.strongest_ailment_model(skill, rows, shares, uses)
        return rows[1]["IgniteDPS"] * (1 + (mods[0]["value"] / 100 if mods else 0.0))

    # every use paid: the Shockwave's 50 up 40%, the Strike's 10 up 80% of the rest
    assert total(1.0, 2.0) == pytest.approx(50 * 0.4 + 10 * 0.8 * 0.6)
    # Mana pays 30%: 0.6 uses a second, 12% and 24%. At the full 2.0 the same rows gave the 24.8 of a build that pays all
    paid = total(0.3, 2.0 * 0.3)
    assert paid == pytest.approx(50 * 0.12 + 10 * 0.24 * 0.88)
    assert total(0.3, 2.0) == pytest.approx(24.8, rel=1e-4) and total(0.3, 2.0) / paid > 3


def test_wind_serpent_is_not_cut_twice():
    import inspect

    source = inspect.getsource(a.Assumptions.wind_serpent)
    assert 'note["set_uses_paid"] = True' in source  # (its uses come from main_time_share, which holds the cut)
