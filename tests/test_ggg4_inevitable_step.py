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
    """The same Leap Slam with the Inevitable flag: its crit-damage MORE follows PoB's 30 step under 0.5 and the 50 step
    under 1.0, so the 1.0 bonus is the 0.5 bonus x (1 + 0.5 q) / (1 + 0.7 q + 0.4 q^2 + 0.1 q^3), q = 1 - crit chance."""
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
    mods, _ = r10_mechb3.inevitable_attack_crits(["Inevitable Attack Critical Hits"])
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = build.call("stats", fields=fields)
    monkeypatch.delenv("POE2_RULES", raising=False)
    new = build.call("stats", fields=fields)
    assert models.number(old["CritChance"]) == pytest.approx(100.0)
    assert models.number(new["CritChance"]) == pytest.approx(100.0)
    q = 1 - c
    # (PoB rounds each MORE to a whole percent and the CritMultiplier output to 2 decimals: probe POE2T20469 read
    # 1.08 -> 1.06 at 3.75% crit, want 0.0555 for 0.06; so the bonus is checked to 0.011, and it must fall)
    want = _sum(q, 0.5) / _sum(q, 0.3)
    old_bonus = models.number(old["CritMultiplier"]) - 1
    new_bonus = models.number(new["CritMultiplier"]) - 1
    assert abs(new_bonus - old_bonus * want) <= 0.011, (c, want, old, new)
    assert new_bonus < old_bonus, (old, new)
    assert models.number(new["CombinedDPS"]) < models.number(old["CombinedDPS"])
