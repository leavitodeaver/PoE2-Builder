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
STRONG = "Rarity: Rare\nTest Blade\nShortsword\nItem Level: 82\nImplicits: 0\nAdds 20 to 40 Physical Damage"


def _cyclone(engine, dual: bool, off: str = SWORD, fields=("TotalDPS",)) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=SWORD)
    if dual:
        engine.call("equip", slot="Weapon 2", fields=[], raw=off)
    engine.call("addSkillGroup", text="Cyclone 20/0 1", main=True)
    return engine.call("stats", fields=list(fields))


def test_a_dual_sword_cyclone_hits_with_both_weapons(engines):
    on, off = engines
    alone_on, alone_off = _cyclone(on, False)["TotalDPS"], _cyclone(off, False)["TotalDPS"]
    dual_on, dual_off = _cyclone(on, True)["TotalDPS"], _cyclone(off, True)["TotalDPS"]
    assert alone_on == pytest.approx(alone_off) and alone_on > 0  # (one weapon: no change)
    assert dual_off > 0 and dual_on == pytest.approx(2 * dual_off, rel=1e-6)


def test_each_hand_hits_with_its_own_damage(engines):
    """The manager's 20:41 rule: each hand hits separately with its own damage, not one hand's x2: a use deals the
    main hand's hit plus the off hand's, where the alternating reading dealt their average."""
    on, off = engines
    want = ("TotalDPS", "Speed", "MainHand.AverageDamage", "OffHand.AverageDamage")
    got_on, got_off = _cyclone(on, True, STRONG, want), _cyclone(off, True, STRONG, want)
    mh, oh = float(got_on["MainHand.AverageDamage"]), float(got_on["OffHand.AverageDamage"])
    assert oh > mh > 0  # (the off hand's sword hits harder)
    assert float(got_on["TotalDPS"]) == pytest.approx(float(got_on["Speed"]) * (mh + oh), rel=0.02)
    assert float(got_off["TotalDPS"]) == pytest.approx(float(got_off["Speed"]) * (mh + oh) / 2, rel=0.02)
