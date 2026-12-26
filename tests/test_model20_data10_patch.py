"""R10 MODEL20 on real PoB: engine/data10_patch.lua over PoB's 1.0 data (the overlay). (1) the gas clouds' sets keep the
labels the models look them up by ("Poison Cloud", Gas Grenade's "Impact"); (2) 1.0's fake-hit stat on the clouds,
display_fake_attack_hit_gas_poison, Poisons as 0.5's display_fake_attack_hit_poison did; (3) Acidic Concoction gets
the game's Gas Cloud and Explosion sets (engine/data10_sets.lua). Skipped without the 1.0 overlay folder."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27335028"


@pytest.fixture(scope="module")
def engine10():
    if not (OVERLAY / "Data" / "Skills" / "other.lua").exists():
        pytest.skip("no 1.0 PoB data overlay")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_DATA10_PATCH")}
    os.environ.pop("POE2_RULES", None)
    os.environ.pop("POE2_DATA10_PATCH", None)
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()  # (the overlay env is read as PoB boots: put back at once, so under -n 3 the other modules'
        # tests this worker runs while the module's engine lives don't see the 1.0 data forced on: MODEL20's leak)
    finally:
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    yield engine
    engine.close()
    if enabled:
        faulthandler.enable()


def _sets(engine, text, item=None):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    if item:
        engine.call("addItem", raw=f"Rarity: Normal\n{item}\n{item}")
    engine.call("addSkillGroup", text=text, main=True)
    # (E0: since U231's fix a weapon's own attack is a group too, before this one)
    index = next(i for i, group in enumerate(engine.call("groups")["groups"], 1)
                 if any(held["name"] == text.partition(" 20/0")[0] for held in group.get("gems") or []))
    return {row["label"]: row for row in engine.call("setRates", index=index, active=1)["sets"]}


def test_gas_arrow_cloud_keeps_its_label_and_poisons(engine10):
    sets = _sets(engine10, "Gas Arrow 20/0 1", "Shortbow")
    assert list(sets) == ["Arrow", "Poison Cloud", "Explosion"]
    assert sets["Poison Cloud"].get("PoisonDPS", 0) > 0  # (without the patch: no Poison, POE2T21270)
    assert sets["Poison Cloud"]["BaseMultiplier"] == pytest.approx(7.79)


def test_gas_grenade_sets_keep_their_labels(engine10):
    assert list(_sets(engine10, "Gas Grenade 20/0 1")) == ["Impact", "Poison Cloud", "Explosion"]


def test_acidic_concoction_gets_the_game_cloud_and_explosion(engine10):
    sets = _sets(engine10, "Acidic Concoction 20/0 1")
    assert list(sets) == ["Flask", "Gas Cloud", "Explosion"]
    cloud, blast, flask = sets["Gas Cloud"], sets["Explosion"], sets["Flask"]
    # (game 27335028 AcidicConcoctionCloudPlayer BaseMultiplier 55300 / ...CloudExplosionPlayer 63500 at level 20)
    assert cloud["BaseMultiplier"] == pytest.approx(6.53) and blast["BaseMultiplier"] == pytest.approx(7.35)
    assert cloud["Duration"] == pytest.approx(6.0, abs=0.1)  # (base_skill_effect_duration 6000)
    assert cloud.get("PoisonDPS", 0) > 0
    # (each set on the flask's own base damage, as PoB's exporter merges the first set into the later ones: x6.53 / x2.81
    # of it before the enemy's mitigation, more after it, a bigger Physical hit losing a smaller share to Armour; 1,270
    # against 404 on POE2T21271)
    assert cloud["AverageDamage"] > 2 * flask["AverageDamage"] > 0
