"""MODEL11 (the manager's 01:23 item from PBEXPORT2): does PoB's ChillEffectMod, which conditions.chill_effect reads,
follow a "more / less / increased Chill effect" modifier on a HIT Chill, or only on ChillingArea / NonHitChill skills?
PoB CalcOffence (vendor/PathOfBuilding-PoE2) sets it in both places: the area branch ((1 + inc) x more) and, for any
skill with a Chill chance on hit and Chilling damage, the hit loop (calcLib.mod(EnemyChillMagnitude, AilmentMagnitude)
x the enemy's SelfChillMagnitude). Checked here on a real engine with Frostbolt (no ChillingArea / NonHitChill type)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

FIELDS = ["ChillEffectMod", "ChillChanceOnHit", "EnemyAilmentThreshold", "ColdHitAverage"]


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _build(engine, main: str):
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    return search.build


@pytest.mark.parametrize("main", ["Frostbolt", "Ice Nova"])
def test_pobs_chill_effect_mod_follows_a_hit_chills_more_and_increased(engine, main):
    from builder.search import conditions, models

    build = _build(engine, main)
    # (PoB Chills on a hit only past 1% of the boss's Ailment Threshold, chillMinimumThreshold: a bare level-90 hit is
    # ~100 against ~713, so a big flat Cold hit is added to every reading)
    cold = [models.raw_mod("ColdMin", "BASE", 20000), models.raw_mod("ColdMax", "BASE", 24000)]
    build.call("setAssumptions", mods=cold, fields=[])
    before = build.call("stats", fields=FIELDS)
    build.call("setAssumptions", mods=cold + [models.raw_mod("EnemyChillMagnitude", "MORE", -30)], fields=[])
    less = build.call("stats", fields=FIELDS)
    build.call("setAssumptions", mods=cold + [models.raw_mod("EnemyChillMagnitude", "INC", 50)], fields=[])
    inc = build.call("stats", fields=FIELDS)
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL11 chill", main, before, less, inc, flush=True)
    assert float(before.get("ChillChanceOnHit") or 0) > 0, "no Chill on hit: the check proves nothing"
    base = float(before.get("ChillEffectMod") or 0)
    assert base > 0
    assert float(less["ChillEffectMod"]) == pytest.approx(base * 0.7, rel=1e-3)
    assert float(inc["ChillEffectMod"]) == pytest.approx(base * 1.5, rel=1e-3) or \
        float(inc["ChillEffectMod"]) == pytest.approx(base + 0.5, rel=1e-3)
    # (conditions.chill_effect follows it: the magnitude it reads moves by the same factor)
    a = conditions.chill_effect({**before, "ChillHitDamage": 1000.0, "ChillCritDamage": 2000.0})[0]
    b = conditions.chill_effect({**less, "ChillHitDamage": 1000.0, "ChillCritDamage": 2000.0})[0]
    assert b == pytest.approx(a * 0.7, rel=1e-3)
