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


def test_the_demon_magus_casts_the_socketed_spell_at_most_at_its_minion_levels_cap_with_15_more_per_skill(engine10):
    """(AUDIT90 A67-220) the copy: the socketed gem's level, no higher than PoB's minion rule allows (a level-20 Magus
    is minion level 40: Fireball 10, which needs 36; 11 needs 41)."""
    alone10, _ = score(engine10, "Fireball 10/0 1")
    alone5, _ = score(engine10, "Fireball 5/0 1")
    assert alone10["AverageDamage"] > alone5["AverageDamage"] > 0
    empty, _ = score(engine10, "Demon Magus 20/0 1")
    assert not empty.get("Minion.TotalDPS")  # nothing socketed: it does nothing
    one, skills = score(engine10, "Demon Magus 20/0 1", "Fireball 20/0 1")
    assert skills == {"Summon Demon Magus": False, "Fireball": True}  # you can't cast it yourself
    assert one["Minion.TotalDPS"] > 0
    # Fireball 20 socketed: cast at the cap, 10, with 15% more (a bare build: no modifier of yours or a minion's)
    assert one["Minion.AverageDamage"] / alone10["AverageDamage"] == pytest.approx(1.15, rel=0.01)
    two, _ = score(engine10, "Demon Magus 20/0 1", "Fireball 20/0 1", "Frostbolt 20/0 1")
    assert two["Minion.AverageDamage"] / one["Minion.AverageDamage"] == pytest.approx(1.30 / 1.15, rel=0.01)
    gem5, _ = score(engine10, "Demon Magus 20/0 1", "Fireball 5/0 1")  # under the cap: the gem's own level
    assert gem5["Minion.AverageDamage"] / alone5["AverageDamage"] == pytest.approx(1.15, rel=0.01)
    low, _ = score(engine10, "Demon Magus 1/0 1", "Fireball 20/0 1")  # a low Magus cuts the copy further
    assert 0 < low["Minion.AverageDamage"] < one["Minion.AverageDamage"]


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


class _Build:
    """The two Build calls Assumptions.storm_caster makes, on the bare engine."""

    def __init__(self, engine):
        self.engine = engine

    def call(self, method, **args):
        return self.engine.call(method, **args)

    def groups(self):
        return self.engine.call("groups")["groups"]


def test_byrnabas_storm_caster_tornado_counts_in_full_dps(engine10):
    """The 1.0 Byrnabas text's grant line makes the Storm Caster group; storm_caster reads the tornado's duration and hit
    from PoB, and its rate gives the group's damage in Full DPS (PoB alone: Speed 0, probe POE2T24411)."""
    import json

    from builder.search import granted_rolls, models
    from builder.search.assumptions import Assumptions

    rows = json.loads((Path(__file__).resolve().parents[1] / "builder" / "data" / "tool_uniques.json")
                      .read_text(encoding="utf-8"))
    rows = rows["uniques"] if isinstance(rows, dict) else rows
    raw = next(u["raw_1_0"] for u in rows if u["name"] == "Byrnabas")
    assert "Grants Skill: Level (1-20) Storm Caster" in raw
    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    engine10.call("equip", slot="Belt", raw=granted_rolls.with_level(raw, 20))
    engine10.call("addSkillGroup", text="Fireball 20/0 1", main=True)
    storm = next(g for g in engine10.call("groups")["groups"] if any(x["name"] == "Storm Caster" for x in g["gems"]))
    engine10.call("setGroup", index=storm["index"], fullDPS=True, fields=[])
    found = [models.Skill(name=s["name"], group=s.get("group"), spell=bool(s.get("spell")),
                          cooldown_recovery=models.number(s.get("cooldownRecovery")) or 1.0)
             for s in engine10.call("activeSkills")["skills"]]
    main = next(s for s in found if s.name == "Fireball")
    a = Assumptions.__new__(Assumptions)
    a.build = _Build(engine10)
    mods, notes, groups = a.storm_caster(found, main)
    assert groups == {storm["index"]}
    rate = notes[0]["value"]
    # 6.006 s up / 6 s apart, a hit every 0.2 s: 5 a second if it followed the boss all the way; it chases for one second and is then
    # left behind (U702), so the boss stands in it for about four fifths of its time
    assert 3.5 < rate < 4.9, rate
    hit = float(notes[0]["basis"].split(" of ")[1].split(".")[0].replace(",", "") or 0)
    assert hit > 40  # (level 20: 58.04, probe POE2T24411)
    before = engine10.call("stats", fields=["FullDPS"])["FullDPS"]
    after = engine10.call("setAssumptions", mods=mods, fields=["FullDPS"])["stats"]["FullDPS"]
    engine10.call("setAssumptions", mods=[])
    assert after - before == pytest.approx(rate * hit, rel=0.1)


def test_delayed_reaction_spearfield_reads_the_support_and_raises_the_hazards_on_the_boss(engine10):
    """(META1) on real PoB: Spearfield + Delayed Reaction: the bridge's earlyHazard names Delayed Reaction (atEnd), the
    group's gem is named as models.DELAYED_REACTION, and the field's count a use rises over the touched ones."""
    from builder.search import models

    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    engine10.call("equip", slot="Weapon 1", raw="Rarity: Rare\nProbe Spear\nIronhead Spear\nImplicits: 0\n")
    engine10.call("addSkillGroup", text="Spearfield 20/0 1\nDelayed Reaction 1/0 1", main=True)
    group = next(g for g in engine10.call("groups")["groups"] if any(x["name"] == "Spearfield" for x in g["gems"]))
    assert any(x["name"] == models.DELAYED_REACTION for x in group["gems"])
    raw = next(s for s in engine10.call("activeSkills")["skills"] if s["name"] == "Spearfield")
    main = models.Skill.of(raw)
    assert (main.early_hazard or {}).get("atEnd") == models.DELAYED_REACTION
    stats = engine10.call("stats", fields=["AreaOfEffectRadius", "AreaOfEffectMod", "Speed", "Duration"])
    assert models.number(stats.get("Speed")) > 0 and models.number(stats.get("Duration")) > 0
    plain = models.hazards_on_boss(main, stats)[0]
    count, share, how = models.delayed_reaction_shares(main, stats)
    # (META2, AUDIT92 A67-277) every hazard to its end (the replaced-blast row, or a pace inside the limit) raises the
    # count over the touched ones; at PoB's own Speed the limit picks the better of pacing and full speed
    assert models.delayed_reaction_shares(main, stats, replaced_blast=True)[0] > plain
    assert ("pace your uses to" in how and count > plain and 0 < share < 1) or (
        "at-once hits only" in how and count == pytest.approx(plain) and share == pytest.approx(1.0)) or (
        "inside the limit" in how and count > plain and 0 < share < 1), how
