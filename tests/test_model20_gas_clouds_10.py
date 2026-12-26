"""R10 MODEL20 (the manager 12 Dec 08:52 (3)): 1.0's Poison Trap / Release Toxins / Pestilent Volley gas clouds. PoB
scores their "Gas Cloud" set as an Attack hit the game never deals; the cloud explodes only when a Detonator hits it. As
Gas Grenade's (models.NO_HIT_PLAIN, DETONATED_SETS): the cloud set is never the scored set, its Poison is added beside
the scored set (models.GAS_CLOUD_10_INPUT), the Explosion counts at the share Detonated. Pure tests on POE2T21281 /
POE2T21282's rows, then real PoB on the 1.0 overlay (skipped without it)."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

from builder.search import conditions, models

_OVERLAYS = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"  # (E0: the live overlay, was game-27335028)
OVERLAY = _OVERLAYS / ((_OVERLAYS / "current.txt").read_text(encoding="utf-8").strip()
                       if (_OVERLAYS / "current.txt").is_file() else "none")

# (real PoB, the data10 patch on, level 90, gem 20: POE2T21280 / POE2T21282)
TRAP = [{"label": "Gas Cloud", "TotalDPS": 21.32, "PoisonDPS": 22.6, "PoisonStacksMax": 1, "PoisonStackPotential": 4},
        {"label": "Explosion", "TotalDPS": 34.58}]
VOLLEY = [{"label": "Projectiles", "TotalDPS": 2.07}, {"label": "Hidden", "TotalDPS": 2.07},
          {"label": "Gas Cloud", "TotalDPS": 2.07, "PoisonDPS": 2.34, "PoisonStacksMax": 1, "PoisonStackPotential": 4.56},
          {"label": "Gas Explosion", "TotalDPS": 57.46}]


def _model(name, sets, scored, detonations, cloud=(1.0, 1.0)):
    return models.detonated_set_model(models.Skill(name), scored, sets, 1.0, detonations, "test", cloud=cloud)


def _added(mods):
    return sum(m["value"] / 100 for m in mods if m.get("name") == "Added" + models.GAS_CLOUD_10_INPUT)


def _more(mods):
    return [m for m in mods if m.get("type") == "MORE" and m.get("name") in ("DPS", "Damage")]


def test_the_three_clouds_are_never_scored_as_hits():
    assert {"Poison Trap", "Pestilent Volley", "Release Toxins"} <= conditions.NO_HIT_STAT_SETS["Gas Cloud"]
    for name in ("Poison Trap", "Release Toxins", "Pestilent Volley"):
        assert models.NO_HIT_PLAIN[name] == "Gas Cloud"
    assert _model("Poison Trap", TRAP, "Gas Cloud", 1.0) == ([], [])


def test_poison_trap_without_a_detonator_keeps_its_cloud_poison():
    mods, notes = _model("Poison Trap", TRAP, "Explosion", 0.0)
    assert _added(mods) == pytest.approx(22.6)  # (nothing zeroes: the cloud's Poison stays)
    assert [m["value"] for m in _more(mods)] == [pytest.approx(-100.0)]  # (no Detonation: no Explosion)
    assert "1.0 gas cloud" in notes[0]["basis"]


def test_poison_trap_detonated_gets_its_explosion_and_poison():
    mods, _ = _model("Poison Trap", TRAP, "Explosion", 0.5)  # (every cloud lying when a Detonation comes: share 1)
    assert _added(mods) == pytest.approx(22.6)
    assert _more(mods) == []  # (the Explosion whole: factor 1)


def test_poison_trap_cloud_poison_follows_its_share_of_the_fight():
    mods, _ = _model("Poison Trap", TRAP, "Explosion", 0.0, cloud=(1.0, 0.5))
    assert _added(mods) == pytest.approx(11.3)


def test_pestilent_volley_cuts_the_explosion_pob_counted_every_throw():
    mods, _ = _model("Pestilent Volley", VOLLEY, "Projectiles", 0.0)
    # (no Detonator: each knife's hit + its own explosion, PoB's "Hidden" set, models.PLAIN_SUM: x2 of the knife set)
    assert 1 + _more(mods)[0]["value"] / 100 == pytest.approx(2.0, rel=1e-3)
    assert _added(mods) == pytest.approx(2.34)
    mods, _ = _model("Pestilent Volley", VOLLEY, "Gas Explosion", 0.0)
    factor = 1 + _more(mods)[0]["value"] / 100
    # (steered to the knives: PoB's 57 a second of a cloud blast that needs a Detonator is gone)
    assert factor * 57.46 == pytest.approx(2 * 2.07 * models.FIRESTORM_BOLTS_MARGIN, rel=1e-3)
    mods, _ = _model("Pestilent Volley", VOLLEY, "Projectiles", 0.5)  # (Detonated: every cloud lying, share 1)
    assert 1 + _more(mods)[0]["value"] / 100 == pytest.approx((2 * 2.07 + 57.46) / 2.07, rel=1e-3)


def test_news1_preview_line_stays_off_the_real_1_0_sets():
    from types import SimpleNamespace

    from builder.preview import skills

    for label in ("Projectiles", "Gas Explosion"):
        build = SimpleNamespace(call=lambda name, **_: {"groups": []})
        mods, notes, _ = skills.skill_model(build, SimpleNamespace(name="Pestilent Volley", stat_set=label),
                                            {"AverageHit": 100.0, "Speed": 1.0})
        assert not any("Pestilent Volley" in n.get("label", "") for n in notes)


def test_pestilent_volley_cloud_needs_the_boss_poisoned():
    assert "Pestilent Volley" in models.GAS_CLOUD_10_POISONED
    mods, _ = _model("Pestilent Volley", VOLLEY, "Projectiles", 0.0, cloud=(1.0, 0.0))
    assert _added(mods) == 0.0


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
    from builder.preview import traps

    traps.install(engine)  # (E0: PoB knows no trap item until our layer gives it the bases, as every search does)
    yield engine
    engine.close()
    if enabled:
        faulthandler.enable()


@pytest.mark.parametrize("gem,item,labels", [
    ("Poison Trap", "Spike Trap", ["Gas Cloud", "Explosion"]),  # (E0: a trap skill needs a trap in hand since PBEXPORT6)
    ("Release Toxins", "Shortbow", ["Gas Cloud", "Explosion"]),
    ("Pestilent Volley", "Simple Dagger", ["Projectiles", "Hidden", "Gas Cloud", "Gas Explosion"])])
def test_each_cloud_poisons_on_real_pob(engine10, gem, item, labels):
    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    engine10.call("addItem", raw=f"Rarity: Normal\n{item}\n")
    engine10.call("addSkillGroup", text=f"{gem} 20/0 1", main=True)
    # (E0: since U231's fix a weapon's own attack is a group too, before this one)
    index = next(i for i, group in enumerate(engine10.call("groups")["groups"], 1)
                 if any(held["name"] == gem for held in group.get("gems") or []))
    sets = {row["label"]: row for row in engine10.call("setRates", index=index, active=1)["sets"]}
    assert list(sets) == labels
    det = models.DETONATED_SETS[gem][1]
    assert det in sets
    # (the fake hit's display_fake_attack_hit_gas_poison, mapped by engine/data10_patch.lua: Poison Trap 22.6, Release
    # Toxins 8.4, Pestilent Volley 2.3 on POE2T21280 / 21282)
    assert sets["Gas Cloud"].get("PoisonDPS", 0) > 0
