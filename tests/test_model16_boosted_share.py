"""R10 MODEL16 (AUDIT82 A67-173, the manager 19:49): ONE Boosted-share function, r10_models10.main_boosted_share, feeds
MECHD34's "Boosted Skills have N% chance to Intimidate on hit" under 1.0: a build Boosted only by a 1.0 source PoB
doesn't parse (a timer line, Vampiric after a Life Flask, Bell Strikes) no longer reads Intimidate 0. One test per
source. Pure (a stand-in build)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, context, passive_models, r10_models10

INTIMIDATE = "Boosted Skills have a 25% chance to Intimidate on hit"
STATS = {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Attack", "Melee", "Strike"}}


def _build(monkeypatch, pob=None, flask=0.0, name="Boneshatter", kalguur=None):
    monkeypatch.setattr(context, "skill_types_of", lambda ctx, n: ["Attack", "Melee"])
    monkeypatch.setattr(passive_models, "flask_uses", lambda build: {"Life": (flask, "a stand-in Life Flask")})
    seen = {"Speed": 2.0, **(pob or {})}
    ctx = SimpleNamespace(gems={name: {"tags": ["attack", "melee", "strike"]}})
    return SimpleNamespace(ctx=ctx, call=lambda method, **kw: dict(seen), kalguur_boosted=kalguur)


def _intimidate(share):
    return conditions._debuff_source(INTIMIDATE, "conditionEnemyIntimidated", [INTIMIDATE],
                                     {**STATS, "_boosted_share": share})


@pytest.mark.parametrize("line, expected", [
    ("Your Strikes are Vampirically Boosted once every 4 seconds", 1 / (4 * 2.0)),
    ("Strikes are Ancestrally Boosted, no more than once every 2 seconds", 1 / (2 * 2.0 + 0.5)),
])
def test_a_timer_source_alone_boosts_and_rolls_intimidate(monkeypatch, line, expected):
    share = r10_models10.main_boosted_share(_build(monkeypatch), "Boneshatter", [line, INTIMIDATE])
    assert share[0] == pytest.approx(expected)
    # MECHD34's own share reads 0 here (no PoB field): before A67-173 Intimidate read 0
    assert conditions.boosted_share({}, None, "Boneshatter")[0] == 0.0
    got = _intimidate(share)
    assert got is not None and got[0] > 0


def test_vampiric_after_each_life_flask_use(monkeypatch):
    line = "Your next Strike Skill is Vampirically Boosted after using a Life Flask"
    share = r10_models10.main_boosted_share(_build(monkeypatch, flask=0.25), "Boneshatter", [line])
    assert share[0] == pytest.approx(0.25 / 2.0)
    assert _intimidate(share)[0] > 0
    none = r10_models10.main_boosted_share(_build(monkeypatch, flask=0.0), "Boneshatter", [line])
    assert none[0] == 0.0 and _intimidate(none)[0] == 0.0  # (no Life Flask use: no source, 0)


def test_bell_strikes(monkeypatch):
    line = "Strike skills which create Bells are Ancestrally Boosted"
    bell = "Forge Hammer Bell"  # (a Strike whose name holds "bell", as boosted_share reads it)
    share = r10_models10.main_boosted_share(_build(monkeypatch, name=bell), bell, [line])
    assert share[0] == pytest.approx(1.0)
    assert _intimidate(share)[0] > 0
    assert r10_models10.main_boosted_share(_build(monkeypatch), "Boneshatter", [line])[0] == 0.0


def test_pobs_boost_fields_all_six_still_count(monkeypatch):
    # MECHD34's six PoB fields (MODEL13 read three): Ancestral Call alone still Boosts, as MECHD34 read it
    share = r10_models10.main_boosted_share(_build(monkeypatch, pob={"AncestralCallUptimeRatio": 30.0}), "Boneshatter",
                                            [INTIMIDATE])
    assert share[0] == pytest.approx(0.3)
    assert share[0] == pytest.approx(conditions.boosted_share({"AncestralCallUptimeRatio": 30.0}, None, "Boneshatter")[0])


def test_a_non_strike_main_takes_no_strike_source(monkeypatch):
    line = "Your Strikes are Vampirically Boosted once every 4 seconds"
    build = _build(monkeypatch)
    build.ctx.gems["Boneshatter"]["tags"] = ["attack", "melee", "slam"]
    assert r10_models10.main_boosted_share(build, "Boneshatter", [line])[0] == 0.0
