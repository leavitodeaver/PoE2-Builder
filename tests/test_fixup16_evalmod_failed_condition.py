"""FIXUP16 (21 Dec 2026; SEARCHB42's POE2T35579 on THE USER's reference build): PoB's ModStoreClass:EvalMod ends in a
bare `return` (no value at all) when a mod's tag condition fails (vendor ModStore.lua, the `return` lines in EvalMod),
and bridge.stunAvoidWithoutCharms passed that straight to tonumber(), which raises "bad argument #1 to 'tonumber' (value
expected)": chargeGain died and the run with it, at setup. The bridge now reads a failed condition as 0 (the mod
doesn't apply), so a conditional AvoidStun line whose condition is off adds nothing (no OVERCOUNT) and the read matches
PoB's own StunAvoidChance with no charm on. Real PoB; boots one engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.search import models


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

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


def test_a_failed_condition_on_an_avoid_stun_line_reads_as_not_applying(engine):
    from test_engine_models import spark_with  # (tests/ is on sys.path under pytest)

    search = spark_with(engine, [])
    build = search.build
    base = list(search.assumptions.mods or [])
    bare = build.call("chargeGain")
    assert bare["stunAvoidNoCharm"] == pytest.approx(bare["stunAvoid"]) and bare["stunAvoid"] < 70

    # THE USER's line (Perpetual Motion, notable 15435: "50% chance to Avoid being Stunned while Channelling", POE2T36061)
    # with its condition off (Spark is no Channelling skill): EvalMod returns nothing; on main this call raised (PobError)
    off = models.raw_mod("AvoidStun", "BASE", 50, tag="FIXUP16Off", condition="Channelling")
    build.call("setAssumptions", mods=base + [off], fields=[])
    failed = build.call("chargeGain")
    assert failed["stunAvoid"] == pytest.approx(bare["stunAvoid"])  # PoB's own: the line doesn't apply
    assert failed["stunAvoidNoCharm"] == pytest.approx(bare["stunAvoidNoCharm"])  # ours: nor here (no overcount)

    # the same line with no condition does apply, in PoB and in the bridge's read alike
    on = models.raw_mod("AvoidStun", "BASE", 30, tag="FIXUP16On")
    build.call("setAssumptions", mods=base + [off, on], fields=[])
    applied = build.call("chargeGain")
    assert applied["stunAvoid"] > bare["stunAvoid"]
    assert applied["stunAvoidNoCharm"] == pytest.approx(applied["stunAvoid"])
    build.call("setAssumptions", mods=base, fields=[])
