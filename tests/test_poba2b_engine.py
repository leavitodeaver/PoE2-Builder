"""POBA2B: the enemy's "chance to be inflicted with Bleeding when Hit" (SelfBleedChance) through a real engine.
Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import models

FIELDS = ["BleedChanceOnHit", "BleedChanceOnCrit", "BleedChancePerHit", "CritChance", "EnemySelfBleedChance:Incision",
          "EnemySelfBleedChance:Other"]


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_pob_reads_the_enemys_self_bleed_chance(engine):
    """CalcOffence 5540 adds enemyDB "Self".."Bleed".."Chance" (BASE) to every hitting skill's Bleed chance, before the
    skill's INC / MORE: Serpent Clan's Vulnerability (SelfBleedChance on the cursed enemy) and Incision's stacks
    (CalcPerform 721) both reach BleedChanceOnHit."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Spark", "level": 20}], main=True, fields=[])
    alone = engine.call("stats", fields=FIELDS)
    engine.call("setAssumptions", mods=[models.raw_mod("SelfBleedChance", "BASE", 20, enemy=True)], fields=[])
    serpent = engine.call("stats", fields=FIELDS)
    engine.call("setAssumptions", mods=[models.raw_mod("SelfBleedChance", "BASE", 20, enemy=True),
                                        models.raw_mod("BleedChance", "INC", 100)], fields=[])
    scaled = engine.call("stats", fields=FIELDS)
    engine.call("setAssumptions", mods=[models.raw_mod("Condition:CanInflictIncision", "FLAG", 1)], fields=[])
    zero = engine.call("setConfig", vars={"multiplierIncisionStackCount": 0}, fields=FIELDS)["stats"]
    five = engine.call("setConfig", vars={"multiplierIncisionStackCount": 5}, fields=FIELDS)["stats"]
    engine.call("setConfig", vars={"multiplierIncisionStackCount": 0}, fields=[])
    engine.call("setAssumptions", mods=[], fields=[])
    print("PROBE POBA2B Spark Bleed chance: alone", alone, "| enemy SelfBleedChance 20", serpent,
          "| + 100% increased Bleed chance", scaled, "| Incision 0 stacks", zero, "| 5 stacks", five)
    assert serpent.get("BleedChanceOnHit", 0) == pytest.approx(alone.get("BleedChanceOnHit", 0) + 20)
    assert five.get("BleedChanceOnHit", 0) == pytest.approx(zero.get("BleedChanceOnHit", 0) + 50)
    # the bridge's split (conditions.INCISION_PART_FIELD): Incision's stacks apart from Serpent Clan's chance
    assert five.get("EnemySelfBleedChance:Incision") == pytest.approx(50)
    assert not zero.get("EnemySelfBleedChance:Incision") and not five.get("EnemySelfBleedChance:Other")
    assert serpent.get("EnemySelfBleedChance:Other") == pytest.approx(20)
    assert not serpent.get("EnemySelfBleedChance:Incision")


@pytest.mark.parametrize("name", ["The Coming Calamity", "Cospri's Will", "Sands of Silk"])
def test_unique_granted_skills_reserve_no_spirit_probe(engine, name):
    """POBA1 ranks 568 / 571-573 / 576 (POBA2B): the game's unique variants (UniqueHeraldOf*Player,
    UniqueWitheringPresencePlayer, BlinkSandPlayer) have GrantedEffectsPerLevel Reservation 0 (the gems 30 / 60; poe2db's
    unique cards print no Reservation), but PoB grants the namesake gem (ModCache ExtraSkill HeraldOfAshPlayer /
    WitheringPresencePlayer / BlinkReservationPlayer): PoB reserved 90 / 30 / 60 (POE2T18106); bridge
    .uniqueGrantNoReservation zeroes them."""
    from builder.data import GameData

    raw = next(u["raw"] for u in GameData().uniques if u["name"] == name)
    spirit = "Rarity: Rare\nProbe\nGold Amulet\nImplicits: 0\n+200 to Spirit"
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Amulet", fields=[], raw=spirit)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    before = engine.call("stats", fields=["Spirit", "SpiritUnreserved"])
    engine.call("equip", slot="Body Armour", fields=[], raw=raw)
    after = engine.call("stats", fields=["Spirit", "SpiritUnreserved"])
    rows = [(s["name"], s.get("spiritReserved"), s.get("disabled")) for s in engine.call("activeSkills")["skills"]]
    print("PROBE POBA2B", name, "before", before, "after", after, "skills", rows)
    # (TRAIN176F) + the endgame Boons' Spirit the engine adds under the 1.0 rules (GGG5: Uhtred's Boon, +10 to Spirit)
    boons = engine.call("questOptions").get("boons") or []
    boon = sum(10 for b in boons if b.get("name") == "Uhtred's Boon")
    assert after.get("SpiritUnreserved") == before.get("SpiritUnreserved") == 300 + boon


def test_not_poisoned_line_taken_off_for_the_poisoned_share(engine):
    """POBA2B (pob_audit2.not_poisoned_lines): PoB counts "on targets that are not Poisoned" on every Poison (its
    PoisonStacks count is unset; the box that sets it also moves PoB's own stack count: POE2T18110). Our correction at a
    Poisoned share of 1 gives the build without the line; at 0.5 half the gain."""
    from builder.search import pob_audit2

    ring = ("Rarity: Rare\nProbe\nGold Ring\nImplicits: 0\n100% chance to Poison on Hit\n"
            "Adds 20 to 30 Chaos damage to Spells\n{line}")
    line = "80% increased Magnitude of Poison you inflict on targets that are not Poisoned"
    fields = ["PoisonDPS"]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    engine.call("equip", slot="Ring 1", fields=[], raw=ring.format(line=""))
    plain = engine.call("stats", fields=fields)["PoisonDPS"]
    engine.call("equip", slot="Ring 1", fields=[], raw=ring.format(line=line))
    raw = engine.call("stats", fields=fields)["PoisonDPS"]
    totals = engine.call("stats", fields=list(pob_audit2.NOT_POISONED_FIELDS))
    got = {}
    for share in (1.0, 0.5):
        mods, _ = pob_audit2.not_poisoned_lines(*(totals.get(f, 0) for f in pob_audit2.NOT_POISONED_FIELDS), share)
        engine.call("setAssumptions", mods=mods, fields=[])
        got[share] = engine.call("stats", fields=fields)["PoisonDPS"]
    engine.call("setAssumptions", mods=[], fields=[])
    print("PROBE POBA2B not-Poisoned: without", plain, "| with (PoB)", raw, "| PoB's totals", totals,
          "| ours by Poisoned share", got)
    assert totals["NotPoisoned:Magnitude"] == pytest.approx(80) and not totals.get("NotPoisoned:Chance")
    assert raw > plain > 0
    assert got[1.0] == pytest.approx(plain, rel=1e-6)
    assert plain < got[0.5] < raw


def test_plague_bearer_alt_quality_reaches_every_skill_and_is_taken_back(engine):
    """A67-76 (AUDIT69): PoB gives Plague Bearer's alternate quality (poison_effect_+%_vs_non_poisoned_enemies, a
    GlobalEffect Buff merged into the player's modDB) to OTHER skills' Poisons too: a Spark main's Poison rises with it
    (POE2T18117). Gemling Legionnaire with Advanced Thaumaturgy (14429; its path's two "Skill Gem Quality" nodes raise
    the gem to quality 24: 60%). The bridge's NotPoisoned:Magnitude reads PoB's 60, and the take-back at a Poisoned
    share of 1 gives Spark's Poison without Plague Bearer."""
    from builder.search import pob_audit2

    ring = ("Rarity: Rare\nProbe\nGold Ring\nImplicits: 0\n100% chance to Poison on Hit\n"
            "Adds 20 to 30 Chaos damage to Spells\n+300 to Spirit")
    fields = ["PoisonDPS"]
    engine.call("newBuild")
    engine.call("setClass", className="Mercenary", ascendancy="Gemling Legionnaire")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Ring 1", fields=[], raw=ring)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    alone = engine.call("stats", fields=fields)
    engine.call("addSkillGroup", text="Plague Bearer 20/20 1")
    beside = engine.call("stats", fields=fields)
    engine.call("allocate", add=[34882, 11641, 45248, 14429])  # (the path from Gemling Legionnaire's start, 55536)
    nodes = engine.call("stats", fields=["Flag:GemlingQuality"])
    gemling = engine.call("stats", fields=fields)
    totals = engine.call("stats", fields=list(pob_audit2.NOT_POISONED_FIELDS))
    mods, _ = pob_audit2.not_poisoned_lines(*(totals.get(f, 0) for f in pob_audit2.NOT_POISONED_FIELDS), 1.0)
    engine.call("setAssumptions", mods=mods, fields=[])
    taken = engine.call("stats", fields=fields)
    engine.call("setAssumptions", mods=[], fields=[])
    groups = engine.call("groups")["groups"]
    index = next(g.get("index", i + 1) for i, g in enumerate(groups)
                 if any(x.get("name") == "Plague Bearer" for x in g["gems"]))
    engine.call("setGroup", index=index, enabled=False, fields=[])
    no_plague = engine.call("stats", fields=fields)
    print("PROBE POBA2B Plague Bearer alt quality on Spark: alone", alone, "| + Plague Bearer q20", beside,
          "| + Advanced Thaumaturgy", gemling, "| PoB's totals", totals, "| taken back at share 1", taken,
          "| Plague Bearer's group off", no_plague, "| nodes", nodes)
    assert nodes.get("Flag:GemlingQuality")
    assert gemling["PoisonDPS"] > no_plague["PoisonDPS"]  # (PoB: the alternate quality reaches Spark's Poison)
    assert totals["NotPoisoned:Magnitude"] == pytest.approx(60)  # (2.5 x quality 24)
    assert taken["PoisonDPS"] == pytest.approx(no_plague["PoisonDPS"], rel=1e-6)


@pytest.mark.parametrize("skill, area", [("Rapid Shot", False), ("Explosive Shot", True)])
def test_zerphis_infamy_more_damage_on_every_supported_skill_and_increased_area(engine, skill, area):
    """POBA1 ranks 533-534: Zerphi's Infamy gives every supported skill 50% more Damage and 50% INCREASED Area (game
    26650308 stat set and descriptions; poe2db). PoB gated both on SkillType Warcry / Area and read the Area as MORE;
    the bridge corrects its mods in place. A crossbow attack without the Area type (Rapid Shot) now gets the 50% more;
    one with it (Explosive Shot) keeps it, and its Area is increased, not more."""
    bow = "\n".join(["Rarity: RARE", "Zerphi Probe", "Makeshift Crossbow", "Item Level: 80", "Implicits: 0",
                     "Adds 20 to 40 Physical Damage", "+300 to maximum Life"])
    fields = ["TotalDPS", "MainHand.AverageHit", "AreaOfEffectRadius", "MainHand.AreaOfEffectRadius", "AreaOfEffectMod", "MainHand.AreaOfEffectMod"]
    engine.call("newBuild")
    engine.call("setClass", className="Mercenary")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=bow)
    engine.call("addSkillGroup", text=f"{skill} 20/0 1", main=True)
    plain = engine.call("stats", fields=fields)
    engine.call("newBuild")
    engine.call("setClass", className="Mercenary")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=bow)
    engine.call("addSkillGroup", text=f"{skill} 20/0 1\nZerphi's Infamy 1/0 1", main=True)
    zerphi = engine.call("stats", fields=fields)
    print("PROBE POBA2B Zerphi's Infamy on", skill, ": without", plain, "| with", zerphi)
    # (x1.5 within PoB's per-hit rounding: 1.504 on both skills, POE2T18121; before, Rapid Shot read x1.0: no Area type)
    assert zerphi["MainHand.AverageHit"] == pytest.approx(plain["MainHand.AverageHit"] * 1.5, rel=1e-2)
    for key in ("AreaOfEffectMod", "MainHand.AreaOfEffectMod"):
        if area and plain.get(key):  # (50% increased: + 0.5 on the area multiplier with no other Area modifier)
            assert zerphi[key] == pytest.approx(plain[key] + 0.5, rel=1e-3)


def test_ferocious_roar_empowered_damage_read_and_unused_by_pob(engine):
    """POBA1 rank 538: the Warcry socketed in Ferocious Roar carries the Roar's support stat
    warcry_grant_damage_+%_to_exerted_attacks (87 at level 20: activeSkills supportStats, which our reader takes), and
    PoB never adds it to the Empowered attack: the main attack's damage is the same at Roar level 1 (30) and 20 (87).
    Our layer adds it (pob_audit2.roar_empowered_lines)."""
    from builder.search import pob_audit2

    mace = "\n".join(["Rarity: RARE", "Roar Probe", "Temple Maul", "Item Level: 80", "Implicits: 0",
                      "Adds 20 to 40 Physical Damage"])
    got = {}
    for level in (1, 20):
        engine.call("newBuild")
        engine.call("setClass", className="Warrior")
        engine.call("setLevel", level=90)
        engine.call("equip", slot="Weapon 1", fields=[], raw=mace)
        # (TRAIN 175: POBAFIX2 fddc2e9da removes a Ferocious Roar group neither weapon set can use: a Talisman on swap)
        engine.call("equip", slot="Weapon 1 Swap", fields=[], raw="Rarity: NORMAL\nChangeling Talisman")
        engine.call("addSkillGroup", text="Boneshatter 20/0 1", main=True)
        engine.call("addSkillGroup", text=f"Ferocious Roar {level}/0 1\nInfernal Cry 20/0 1")
        skills = engine.call("activeSkills", supportStats=[pob_audit2.ROAR_EMPOWERED_STAT])["skills"]
        roar = [s for s in skills if (s.get("supportStats") or {}).get(pob_audit2.ROAR_EMPOWERED_STAT)]
        got[level] = (engine.call("stats", fields=["TotalDPS", "ExertedAttackUptimeRatio"]),
                      [(s["name"], s["supportStats"][pob_audit2.ROAR_EMPOWERED_STAT]) for s in roar])
    print("PROBE POBA2B Ferocious Roar levels 1 / 20:", got)
    assert got[20][1] and got[20][1][0][1] == pytest.approx(87)
    assert got[1][1] and got[1][1][0][1] == pytest.approx(30)
    assert got[20][0]["TotalDPS"] == pytest.approx(got[1][0]["TotalDPS"], rel=1e-9)


def test_breachlords_rift_break_stat_reaches_our_break_reader(engine):
    """POBA1 rank 444: the main skill supported by Breachlord's Rift carries support_break_%_armour_on_freeze_or_
    electrocute (50) in activeSkills' supportStats, the stats our Armour Break reader takes (conditions.BREAK_STATS ->
    'Break 50% of Armour when Freezing or Electrocuting', rated at the Freeze + Electrocute rate). Before, the stat was in
    no list and broke nothing."""
    from builder.search import conditions

    stat = "support_break_%_armour_on_freeze_or_electrocute"
    engine.call("newBuild")
    engine.call("setClass", className="Sorceress")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Frostbolt 20/0 1\nBreachlord's Rift 1/0 1", main=True)
    skills = engine.call("activeSkills", supportStats=list(conditions.BREAK_STATS))["skills"]
    main = next(s for s in skills if s["name"] == "Frostbolt")
    print("PROBE POBA2B Breachlord's Rift on Frostbolt:", main.get("supportStats"))
    assert (main.get("supportStats") or {}).get(stat) == pytest.approx(50)
    assert conditions.BREAK_STATS[stat].format("50") == "Break 50% of Armour when Freezing or Electrocuting"


@pytest.mark.parametrize("main, melee", [("Spark 20/0 1", False), ("Boneshatter 20/0 1", True)])
def test_styrns_mountain_more_damage_only_for_melee_skills(engine, main, melee):
    """POBA1 rank 404: Styrn's Mountain's '[Melee] Skills that don't raise a Shield deal 20% more Damage if you've Blocked
    while using Supported Skills Recently'. PoB had no Melee gate (other.lua 17848), so Spark got the 20% too; the
    bridge adds it. With Blocked Recently on: Spark x1.0, Boneshatter x1.2."""
    mace = "\n".join(["Rarity: RARE", "Styrn Probe", "Wooden Club", "Item Level: 80", "Implicits: 0",
                      "Adds 20 to 40 Physical Damage"])
    shield = "\n".join(["Rarity: RARE", "Styrn Shield", "Splintered Tower Shield", "Item Level: 80", "Implicits: 0",
                        "+50 to maximum Life"])
    got = {}
    for styrn in (False, True):
        engine.call("newBuild")
        engine.call("setClass", className="Warrior")
        engine.call("setLevel", level=90)
        engine.call("equip", slot="Weapon 1", fields=[], raw=mace)
        engine.call("equip", slot="Weapon 2", fields=[], raw=shield)
        engine.call("addSkillGroup", text=main, main=True)
        engine.call("addSkillGroup", text="Raise Shield 20/0 1" + ("\nStyrn's Mountain 1/0 1" if styrn else ""))
        got[styrn] = engine.call("setConfig", vars={"conditionBlockedRecently": True},
                                 fields=["AverageHit", "MainHand.AverageHit"])["stats"]
    print("PROBE POBA2B Styrn's Mountain on", main, ": without", got[False], "| with", got[True])
    hit = lambda s: s.get("AverageHit") or s.get("MainHand.AverageHit")
    assert hit(got[True]) == pytest.approx(hit(got[False]) * (1.2 if melee else 1.0), rel=1e-2)  # (PoB per-hit rounding: x1.202, POE2T18123)


def test_roar_line_reaches_only_its_own_groups_copy(engine):
    """AUDIT70's note on 90433c000 (real PoB): two socket groups each holding Boneshatter; the Roar's line tagged to the
    main group (pob_audit2.roar_empowered_lines(group=...)) raises that group's Boneshatter only, not the other copy."""
    from builder.search import pob_audit2

    engine.call("newBuild")
    engine.call("setClass", className="Warrior")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw="\n".join(["Rarity: RARE", "Roar Probe", "Temple Maul",
                                                                    "Item Level: 80", "Implicits: 0",
                                                                    "Adds 20 to 40 Physical Damage"]))
    engine.call("addSkillGroup", text="Boneshatter 20/0 1", main=True)
    engine.call("addSkillGroup", text="Boneshatter 20/0 1")
    groups = [g["index"] for g in engine.call("groups")["groups"]
              if any(s["name"] == "Boneshatter" for s in g["skills"])]
    main, other = groups[0], groups[1]

    def dps(mods):
        engine.call("setAssumptions", mods=mods, fields=[])
        rows = engine.call("useRates", indices=[main, other])["rates"]
        return [float(r.get("totalDPS") or 0) for r in rows]

    before = dps([])
    mods, _ = pob_audit2.roar_empowered_lines(87, 1.0, 1.0, "Boneshatter", group=main)
    pinned = dps(mods)
    loose = dps(pob_audit2.roar_empowered_lines(87, 1.0, 1.0, "Boneshatter")[0])
    engine.call("setAssumptions", mods=[], fields=[])
    print("PROBE POBA2D Roar line, Boneshatter main / other group TotalDPS: before", before, "| pinned", pinned,
          "| by name only", loose)
    assert pinned[0] > before[0] * 1.2
    assert pinned[1] == pytest.approx(before[1], rel=1e-9)  # (the other group's copy untouched)
    assert loose[1] > before[1] * 1.2  # (by name alone it reached the copy: what AUDIT70 noted)
