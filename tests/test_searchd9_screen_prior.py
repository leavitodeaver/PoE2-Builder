"""SEARCHD9: the open main-skill screen's damage prior (builder/search/screen_prior.py). No PoB engine."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import screen_order, screen_prior

MACE = (100.0, 1.0)


def effect(values=None, multiplier=0, implicit=(), cast=1000, cooldown=0, speed=0, attack_time=0, more=()):
    return {"cast": cast, "cooldown": cooldown, "speed": speed, "attack_time": attack_time, "more": list(more),
            "sets": [(multiplier, values or {}, set(implicit))]}


FAKE = {"Big": effect({"spell_minimum_base_fire_damage": 400, "spell_maximum_base_fire_damage": 600}),
        "Small": effect({"spell_minimum_base_fire_damage": 40, "spell_maximum_base_fire_damage": 60}),
        "Slow": effect({"spell_minimum_base_fire_damage": 400, "spell_maximum_base_fire_damage": 600}, cooldown=5000),
        "Slam": effect(multiplier=10000),
        "Load": effect(implicit=["base_deal_no_damage"], more=["Bolt"]),
        "Bolt": effect(multiplier=30000),
        "Spectre": effect(), "Aura": effect(),
        "Curse": effect({"base_chaos_damage_to_deal_per_minute": 6000})}


def gem(name, *types, kind="Spell"):
    return {"grantedEffectId": name, "skillTypes": list(types), "gemType": kind}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(screen_prior, "effects", lambda: FAKE)


def test_the_tables_damage_per_use_time(fake):
    assert screen_prior.damage(gem("Big", "Spell"), MACE) == 500
    assert screen_prior.damage(gem("Slow", "Spell"), MACE) == 100  # (held to its 5 s cooldown)
    assert screen_prior.damage(gem("Slam", "Attack", kind="Attack"), MACE) == 200  # (the weapon's 100 x (1 + 100%))
    assert screen_prior.damage(gem("Curse", "Spell"), MACE) == 100  # (6,000 a minute)


def test_a_crossbow_skills_bolt_counts_as_the_skills_own(fake):
    """The gem's own effect only loads ("base_deal_no_damage"); its damage is in GemEffects.AdditionalGrantedEffects."""
    assert screen_prior.damage(gem("Load", "Attack", kind="Attack"), MACE) == 400


def test_damage_the_tables_dont_hold_is_unknown_not_zero(fake):
    assert screen_prior.damage(gem("Spectre", "CreatesMinion", kind="Minion"), MACE) is None
    assert screen_prior.damage(None, MACE) is None  # (a skill no gem grants)
    assert screen_prior.damage(gem("Aura", "Buff", kind="Buff"), MACE) == 0.0
    gems = {"Big": gem("Big", "Spell"), "Small": gem("Small", "Spell"), "Curse": gem("Curse", "Spell"),
            "Spectre": gem("Spectre", "CreatesMinion", kind="Minion"), "Aura": gem("Aura", "Buff", kind="Buff")}
    ctx = SimpleNamespace(data=SimpleNamespace(bases=[]), gems=gems, any_gems={})
    names = list(gems)
    place = dict(zip(names, screen_prior.ranks(ctx, names, lambda s: s, lambda s: None)))
    assert place["Big"] == 1.0 and place["Aura"] == 0.0
    assert place["Small"] < place["Spectre"] < place["Big"] and place["Spectre"] == place["Curse"]  # (the median)


def test_no_game_tables_no_prior(monkeypatch):
    monkeypatch.setattr(screen_prior, "effects", lambda: {})
    ctx = SimpleNamespace(data=SimpleNamespace(bases=[]), gems={}, any_gems={})
    assert screen_prior.ranks(ctx, ["a", "b"], lambda s: s, lambda s: None) == [0.0, 0.0]


def test_the_best_released_base_is_the_weapon():
    def base(hit, hidden=None):
        return {"type": "Bow", "hidden": hidden, "weapon": {"PhysicalMin": hit, "PhysicalMax": hit, "AttackRateBase": 1.2}}
    assert screen_prior.weapon_bases([base(50), base(80), base(300, True), {"type": "Helmet"}]) == {"Bow": (80.0, 1.2)}


def test_the_order_draws_big_hitters_earlier_and_drops_nothing(fake, monkeypatch):
    monkeypatch.setenv(screen_order.SWITCH, "1")
    gems = {"Big": gem("Big", "Spell"), "Small": gem("Small", "Spell"), "Aura": gem("Aura", "Buff", kind="Buff")}
    ctx = SimpleNamespace(data=SimpleNamespace(bases=[]), gems=gems, any_gems={})
    firsts = []
    for seed in range(400):
        order, _ = screen_order.order(list(gems), lambda s: s, ctx, None, seed=seed, rel={}, weapon_of=lambda s: None)
        assert sorted(order) == sorted(gems)
        firsts.append(order[0])
    assert firsts.count("Big") > firsts.count("Small") > 0 and firsts.count("Aura") > 0


def test_real_tables_know_plasma_blast_and_leave_spectres_unknown():
    if not screen_prior.effects():
        pytest.skip("no extracted game tables")
    assert screen_prior.damage(gem("PlasmaBlastAmmoPlayer", "Attack", kind="Attack"), MACE) > 0
    comet, frostbolt = (screen_prior.damage(gem(e, "Spell"), MACE) for e in ("CometPlayer", "FrostDartsPlayer"))
    assert comet > 0 and frostbolt > 0
    assert screen_prior.damage(gem("NoSuchEffectPlayer", "Spell"), MACE) is None
