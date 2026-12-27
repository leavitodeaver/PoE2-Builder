"""GGG4 (1.0.0 line 621): Inevitable Critical Hits lose 50% of the Critical Damage Bonus per re-roll under the 1.0
rules (PoB 0.5 hardcodes 30%; engine/bridge.lua BRIDGE_R10.installInevitableStep). Real PoB: booked through the probe
server, never locally."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _sum(q: float, step: float) -> float:
    total, k = 0.0, 0
    while 1 - step * k > 0:
        total += (1 - step * k) * q ** k
        k += 1
    return total


def test_inevitable_crits_lose_half_the_bonus_per_reroll_on_1_0(engine, monkeypatch):
    """The same Leap Slam with the Inevitable flag: its crit damage bonus is the ordinary one x c (1 + 0.5 q), q = 1 - crit chance c: half
    the bonus is lost a reroll."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    payload = make_payload(BuildRequest(main_skill="Leap Slam", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Leap Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    fields = ["CritChance", "CritMultiplier", "CombinedDPS"]
    c = models.number(build.call("stats", fields=fields)["CritChance"]) / 100
    assert 0 < c < 1, c
    # (a build with a crit bonus of a few percent would hide the step in PoB's rounding: 300% more of it)
    more = [models.raw_mod("CritMultiplier", "BASE", 300)]
    build.call("setAssumptions", mods=search.assumptions.mods + more, fields=[])
    full = models.number(build.call("stats", fields=fields)["CritMultiplier"]) - 1  # (the bonus of an ordinary crit)
    mods, _ = r10_mechb3.inevitable_attack_crits(["Inevitable Attack Critical Hits"])
    build.call("setAssumptions", mods=search.assumptions.mods + more + mods, fields=[])
    new = build.call("stats", fields=fields)
    print("PROBE inevitable", c, full, new)
    assert models.number(new["CritChance"]) == pytest.approx(100.0)
    # a crit that took k rerolls keeps 1 - 0.5 k of the bonus (0.5's rule: 1 - 0.3 k). (TRAIN196: the rule is asked by its value; reading the
    # same build under the 0.5 rules, as this test did, is over: the live tree is the tool's own and always goes by 1.0)
    want, before = (full * c * _sum(1 - c, step) for step in (0.5, 0.3))
    bonus = models.number(new["CritMultiplier"]) - 1
    near = full * 0.005 + 0.006  # (PoB rounds the MORE to a whole percent and the output to 2 decimals)
    assert before - want > 2 * near and abs(bonus - want) <= near, (c, full, want, before, new)
