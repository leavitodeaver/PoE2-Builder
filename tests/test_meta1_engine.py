"""META1 on real PoB, over PoB's 1.0 data (the overlay): engine/bridge.lua installSocketCompanions prices the Demon
Magus' casts of its socketed Spell and the Keeper of the Flame's Quarterstaff skill (PoB alone priced both at 0: probe
POE2T24400). Skipped without a 1.0 overlay folder that holds the Demon Magus."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAYS = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"
OVERLAY = next((OVERLAYS / n for n in ("game-27335028", "game-27312575")
                if (OVERLAYS / n / "Data" / "Skills" / "other.lua").exists()), None)
FIELDS = ["Minion.TotalDPS", "Minion.AverageDamage", "AverageDamage", "FullDPS"]


@pytest.fixture(scope="module")
def engine10():
    if OVERLAY is None or "DemonMagusPlayer" not in (OVERLAY / "stubs.tsv").read_text(encoding="utf-8"):
        pytest.skip("no 1.0 PoB data overlay with the Demon Magus")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_TREE")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_TREE"] = "1.0"  # (the Keeper / Shared Teachings nodes are 1.0's)
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def score(engine, *gems):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="\n".join(gems), main=True)
    return engine.call("stats", fields=FIELDS), {s["name"]: s["disabled"] for s in engine.call("activeSkills")["skills"]}


def test_the_demon_magus_casts_the_socketed_spell_at_its_own_level_with_15_more_per_skill(engine10):
    alone, _ = score(engine10, "Fireball 20/0 1")
    assert alone["AverageDamage"] > 0
    empty, _ = score(engine10, "Demon Magus 20/0 1")
    assert not empty.get("Minion.TotalDPS")  # nothing socketed: it does nothing
    one, skills = score(engine10, "Demon Magus 20/0 1", "Fireball 20/0 1")
    assert skills == {"Summon Demon Magus": False, "Fireball": True}  # you can't cast it yourself
    assert one["Minion.TotalDPS"] > 0
    # the same spell at the same level, 15% more (a bare build: no modifier of yours or a minion's)
    assert one["Minion.AverageDamage"] / alone["AverageDamage"] == pytest.approx(1.15, rel=0.01)
    two, _ = score(engine10, "Demon Magus 20/0 1", "Fireball 20/0 1", "Frostbolt 20/0 1")
    assert two["Minion.AverageDamage"] / one["Minion.AverageDamage"] == pytest.approx(1.30 / 1.15, rel=0.01)
    low, _ = score(engine10, "Demon Magus 1/0 1", "Fireball 20/0 1")  # the copy keeps the socketed gem's level
    assert low["Minion.AverageDamage"] == pytest.approx(one["Minion.AverageDamage"], rel=1e-6)
    gem5, _ = score(engine10, "Demon Magus 20/0 1", "Fireball 5/0 1")
    assert gem5["Minion.AverageDamage"] < 0.5 * one["Minion.AverageDamage"]  # (not the minion level's: up to 40)


def test_the_keeper_of_the_flame_uses_the_socketed_quarterstaff_skill(engine10):
    stats, skills = score(engine10, "Keeper of the Flame 20/0 1", "Falling Thunder 20/0 1")
    assert skills == {"Keeper of the Flame": False, "Falling Thunder": True}
    assert stats["Minion.TotalDPS"] > 0
    stats2, _ = score(engine10, "Keeper of the Flame 20/0 1", "Falling Thunder 20/0 1", "Ice Strike 20/0 1")
    # the Keeper still uses Falling Thunder first: at least 1.4 / 1.2 more (Ice Strike's own effects add a little more:
    # 1.203 on POE2T24402, as Maul's buffs do in Spirit Vessel's test)
    assert stats2["Minion.AverageDamage"] / stats["Minion.AverageDamage"] >= 1.40 / 1.20 * 0.999


def test_a_magus_group_counts_in_full_dps(engine10):
    score(engine10, "Demon Magus 20/0 1", "Fireball 20/0 1")
    group = engine10.call("groups")["groups"][0]
    gems = [{"name": "Demon Magus", "level": 20, "quality": 0}, {"name": "Fireball", "level": 20, "quality": 0}]
    engine10.call("setGroup", index=group["index"], gems=gems, main=True, fullDPS=True, fields=[])
    stats = engine10.call("stats", fields=FIELDS)
    assert stats["FullDPS"] == pytest.approx(stats["Minion.TotalDPS"], rel=0.01) and stats["FullDPS"] > 0


def test_shared_teachings_reads_the_tree_granted_keepers_hits(engine10):
    """Flame Training's inputs on real PoB: Order of the Keepers grants the Keeper group, Shared Teachings' text reaches
    the models, the Keeper's hits a second are its group's useRates minionSpeed (probe POE2T24405: 1.94/s, 5 stacks)."""
    from builder.search import models

    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    engine10.call("setClass", className="Monk", ascendancy="Acolyte of Chayula")
    engine10.call("allocate", add=[18826, 41076], fields=[])  # Order of the Keepers, Shared Teachings (1.0 tree)
    staff = "Rarity: Rare\nProbe Staff\nWrapped Quarterstaff\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
    engine10.call("equip", slot="Weapon 1", raw=staff)
    engine10.call("addSkillGroup", text="Falling Thunder 20/0 1", main=True)
    keeper = next(g for g in engine10.call("groups")["groups"] if g["gems"] and g["gems"][0]["name"] == "Keeper of the Flame")
    assert keeper["fromItem"]  # a granted group the companion round fills
    gems = [{"name": "Keeper of the Flame", "level": 20, "quality": 0}, {"name": "Ice Strike", "level": 20, "quality": 0}]
    engine10.call("setGroup", index=keeper["index"], gems=gems, fullDPS=True, fields=[])
    lines = [x["text"] for x in engine10.call("sourceLines")["lines"]]
    assert any(models.SHARED_TEACHINGS.search(t.strip()) for t in lines)
    rate = engine10.call("useRates", indices=[keeper["index"]])["rates"][0]
    assert models.number(rate.get("minionSpeed")) > 0
    main = models.Skill(name="Falling Thunder", attack=True, melee=True)
    mods, _ = models.flame_training_model(lines, models.number(rate["minionSpeed"]), main)
    before = engine10.call("stats", fields=["AverageDamage"])["AverageDamage"]
    after = engine10.call("setAssumptions", mods=mods, fields=["AverageDamage"])["stats"]["AverageDamage"]
    engine10.call("setAssumptions", mods=[])
    assert mods and after > before
