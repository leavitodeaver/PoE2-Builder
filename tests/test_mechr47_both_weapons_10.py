"""MECHR47, REFBUILD1 row (n) (an UNDERCOUNT x2 on every dual-wield build of these skills): 1.0 marks the skills that
hit with both weapons only with display_skill_hits_with_both_weapons_when_dual_wielding, which PoB doesn't read;
engine/data10_patch.lua maps it to PoB's doubleHitsWhenDualWielding (1.0.0 lines 577 / 599: two separate hits a use
at the average attack speed). On real PoB over the live 1.0 overlay: the same dual-sword Cyclone deals x2 with the
patch, and a one-weapon Cyclone is unchanged. Skipped without the overlay."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_the_patch_maps_the_stat():
    text = (ROOT / "engine" / "data10_patch.lua").read_text(encoding="utf-8")
    entry = text.split('["display_skill_hits_with_both_weapons_when_dual_wielding"]')[1].split("},")[0]
    assert 'skill("doubleHitsWhenDualWielding", true)' in entry


def _boot(patch: bool):
    from builder.pob.engine import PobEngine

    keep = os.environ.get("POE2_DATA10_PATCH")
    if patch:
        os.environ.pop("POE2_DATA10_PATCH", None)
    else:
        os.environ["POE2_DATA10_PATCH"] = "off"
    try:
        return PobEngine()
    finally:
        if keep is None:
            os.environ.pop("POE2_DATA10_PATCH", None)
        else:
            os.environ["POE2_DATA10_PATCH"] = keep


@pytest.fixture(scope="module")
def engines():
    from builder.pob import data10

    if not data10.active():
        pytest.skip("no live 1.0 overlay")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    on, off = _boot(True), _boot(False)
    yield on, off
    on.close()
    off.close()
    if enabled:
        faulthandler.enable()


SWORD = "Rarity: Normal\nShortsword\nShortsword"


def _cyclone(engine, dual: bool) -> float:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=SWORD)
    if dual:
        engine.call("equip", slot="Weapon 2", fields=[], raw=SWORD)
    engine.call("addSkillGroup", text="Cyclone 20/0 1", main=True)
    return float(engine.call("stats", fields=["TotalDPS"])["TotalDPS"])


def test_a_dual_sword_cyclone_hits_with_both_weapons(engines):
    on, off = engines
    alone_on, alone_off = _cyclone(on, False), _cyclone(off, False)
    dual_on, dual_off = _cyclone(on, True), _cyclone(off, True)
    assert alone_on == pytest.approx(alone_off) and alone_on > 0  # (one weapon: no change)
    assert dual_off > 0 and dual_on == pytest.approx(2 * dual_off, rel=1e-6)
