"""FIX1 on real PoB (the newest 1.0 overlay): what Path of Building lost or never counted, asked of it directly."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27643583"
MACE = "Rarity: Rare\nProbe Mace\nSlim Mace\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"


@pytest.fixture(scope="module")
def engine():
    if not (OVERLAY / "stubs.tsv").exists():
        pytest.skip("no 1.0 PoB data overlay 27643583")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_TREE")}
    os.environ.pop("POE2_RULES", None)
    os.environ.update({"POE2_TREE": "1.0", "POE2_POB_DATA": "1.0", "POE2_POB_DATA_DIR": str(OVERLAY)})
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        made = PobEngine()
        try:
            yield made
        finally:
            made.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def used(engine, weapon, *gems, fields=()):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    if weapon:
        engine.call("equip", slot="Weapon 1", raw=weapon)
    engine.call("addSkillGroup", text="\n".join(gems), main=True)
    return engine.call("stats", fields=["AverageDamage", "TotalDPS", "Speed", *fields])


@pytest.mark.parametrize("support, times", [("Fist of War I", 1), ("Fist of War II", 1), ("Fist of War III", 2)])
def test_an_attacks_boosted_slams_deal_their_extra_damage(engine, support, times):
    """(U333) 30% more on the boosted share, double with III; before, PoB worked it out and each hand's hit read x1."""
    plain = used(engine, MACE, "Rolling Slam 20/0 1")
    got = used(engine, MACE, "Rolling Slam 20/0 1", f"{support} 1/0 1", fields=["FistOfWarUptimeRatio", "FistOfWarDamageMultiplier"])
    share, more = got["FistOfWarUptimeRatio"] / 100, got["FistOfWarDamageMultiplier"]
    assert more == pytest.approx(0.3 * times) and 0 < share <= 1
    assert got["AverageDamage"] / plain["AverageDamage"] == pytest.approx(1 + more * share, rel=0.02)
    # without the support nothing is left behind
    assert used(engine, MACE, "Rolling Slam 20/0 1")["AverageDamage"] == pytest.approx(plain["AverageDamage"])


def test_both_hands_of_a_dual_wielder_have_it(engine):
    engine.call("newBuild")
    plain = {}
    for gems in (("Rolling Slam 20/0 1",), ("Rolling Slam 20/0 1", "Fist of War III 1/0 1")):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("equip", slot="Weapon 1", raw=MACE)
        engine.call("equip", slot="Weapon 2", raw=MACE)
        engine.call("addSkillGroup", text="\n".join(gems), main=True)
        plain[len(gems)] = engine.call("stats", fields=["AverageDamage", "FistOfWarUptimeRatio"])
    share = plain[2]["FistOfWarUptimeRatio"] / 100
    assert plain[2]["AverageDamage"] / plain[1]["AverageDamage"] == pytest.approx(1 + 0.6 * share, rel=0.02)


TALISMAN = "Rarity: Rare\nProbe Talisman\nChangeling Talisman\nImplicits: 0\n"


def cry(engine, gem, lines="", weapon=None):
    """(the useRates row, PoB's Speed) of a Warcry as the main group, with `lines` on the character."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    if weapon:
        engine.call("equip", slot="Weapon 1", raw=weapon)
    engine.call("addSkillGroup", text=gem, main=True)
    engine.call("setConfig", vars={"customMods": lines or "nil"})
    row = next(r for r in engine.call("useRates", indices=[1])["rates"] if r["index"] == 1)
    return row, engine.call("stats", fields=["Speed"])["Speed"]


def test_lunar_blessing_is_timed_as_a_warcry(engine):
    """(U336) its own 1 s at Warcry Speed; Cast Speed does nothing for it."""
    gem = "Lunar Blessing 20/0 1"
    plain = cry(engine, gem, weapon=TALISMAN)[0]
    assert plain["castRate"] == pytest.approx(1.0, rel=0.01) and plain["warcry"] is True
    assert cry(engine, gem, "30% increased Warcry Speed", TALISMAN)[0]["castRate"] == pytest.approx(1.3, rel=0.01)
    assert cry(engine, gem, "30% increased Cast Speed", TALISMAN)[0]["castRate"] == pytest.approx(1.0, rel=0.01)


def test_a_warcry_takes_its_own_time(engine):
    """(U336) Ferocious Roar 1.1 s, Infernal Cry 0.8 s (the game's cast times)."""
    assert cry(engine, "Ferocious Roar 20/0 1", weapon=TALISMAN)[0]["castRate"] == pytest.approx(1 / 1.1, rel=0.01)
    assert cry(engine, "Infernal Cry 20/0 1")[0]["castRate"] == pytest.approx(1 / 0.8, rel=0.01)


def test_a_slowed_warcry_is_slowed_once(engine):
    """(U336) Ancestral Cry has no cooldown, so PoB's Speed is its use rate: 0.8 of it at 20% less action speed, not 0.64."""
    row, speed = cry(engine, "Ancestral Cry 20/0 1")
    slow_row, slow = cry(engine, "Ancestral Cry 20/0 1", "20% reduced Action Speed")
    assert speed == pytest.approx(row["castRate"], rel=0.01) == pytest.approx(1 / 0.8, rel=0.01)
    assert slow / speed == pytest.approx(0.8, rel=0.01)
    assert slow == pytest.approx(slow_row["castRate"], rel=0.01)


# ---- what a quick what-if keeps (PoB reuses one environment for them all)
SWORD = "Rarity: Rare\nProbe Sword\nShortsword\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
IDLE = ["Admixture", "Ambrosia I", "Bounty", "Ambrosia II"]  # (supports that change nothing of his hit or speed)


def tried(engine, index, slot, fields):
    """`fields` for each of IDLE tried in the group, in ONE call: from the second on PoB's environment is a reused one."""
    cases = [{"group": index, "slot": slot, "gem": n, "level": 1} for n in IDLE]
    return engine.call("gemDeltas", cases=cases, fields=fields)["results"]


def group_of(engine, first):
    return next(g["index"] for g in engine.call("groups")["groups"] if g["gems"] and g["gems"][0]["name"] == first)


def test_the_squire_keeps_his_level_in_every_what_if(engine):
    """(FIX1) From the second what-if on he fought at his gem's level (40 at gem level 20), at 0.64 of his damage."""
    fields = ["Minion.AverageDamage", "Minion.Speed"]
    plain = used(engine, SWORD, "Summon Squire 20/0 1", "Perforate 20/0 1", fields=fields)
    rows = tried(engine, group_of(engine, "Summon Squire"), 3, fields)
    assert [r["Minion.AverageDamage"] for r in rows] == pytest.approx([plain["Minion.AverageDamage"]] * len(IDLE), rel=1e-6)


def test_your_banner_stays_with_him_in_every_what_if(engine):
    """(FIX1) War Banner's Attack speed: his own Speed the same in all of them, and higher than without the Banner."""
    fields = ["Minion.Speed"]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=SWORD)
    engine.call("addSkillGroup", text="War Banner 20/0 1", main=False)
    engine.call("addSkillGroup", text="Summon Squire 20/0 1\nPerforate 20/0 1", main=True)
    without = engine.call("stats", fields=fields)["Minion.Speed"]
    engine.call("setConfig", vars={"bannerPlanted": True})
    planted = engine.call("stats", fields=fields)["Minion.Speed"]
    rows = tried(engine, group_of(engine, "Summon Squire"), 3, fields)
    engine.call("setConfig", vars={"bannerPlanted": False})
    assert planted > without * 1.01
    assert [r["Minion.Speed"] for r in rows] == pytest.approx([planted] * len(IDLE), rel=1e-6)


def test_the_weavers_trap_costs_the_same_in_every_what_if(engine):
    """(FIX1) Its throws' summed costs added up from one what-if to the next."""
    from builder.preview import traps

    traps.install(engine)
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw="Rarity: Normal\nSpike Trap\n")
    engine.call("addSkillGroup", text="Weaver's Trap 20/0 1\nFire Trap 20/0 1\nPoison Trap 20/0 1", main=True)
    plain = engine.call("stats", fields=["ManaCost"])["ManaCost"]
    rows = tried(engine, group_of(engine, "Weaver's Trap"), 4, ["ManaCost"])
    assert plain > 0 and rows[1:] == [rows[0]] * (len(IDLE) - 1)


# ---- a skill that only burns (U315)
GRIEF = "Rarity: UNIQUE\nRadiant Grief\nLace Hood\nImplicits: 0\nGrants Skill: Level 20 Radiance\n30% increased Light Radius\n{more}"
FURY = "Rarity: UNIQUE\nBirth of Fury\nWrapped Sandals\nImplicits: 0\nGrants Skill: Level 20 Flamewalker\n{more}"


def burn(engine, slot, raw, name):
    """(the useRates row of the item's own skill, PoB's IgniteDPS with it as the main group)."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Fireball 20/0 1", main=True)
    engine.call("equip", slot=slot, raw=raw)
    group = next(g for g in engine.call("groups")["groups"] if any(s.get("name") == name for s in g.get("skills") or []))
    at = next(i for i, s in enumerate(group["skills"], 1) if s.get("name") == name)
    row = engine.call("useRates", indices=[group["index"]], actives=[at])["rates"][0]
    engine.call("setGroup", index=group["index"], main=True, mainActiveSkill=at)
    return row, engine.call("stats", fields=["IgniteDPS"])["IgniteDPS"]


@pytest.mark.parametrize("slot, raw, name", [("Helmet", GRIEF, "Radiance"), ("Boots", FURY, "Flamewalker")])
def test_what_one_of_its_ignites_deals_is_read(engine, slot, raw, name):
    """(U315) 20% a second of the Fire it Ignites as though dealing, through the enemy's 50%; your Fire in it. It was 0."""
    row, own = burn(engine, slot, raw.format(more=""), name)
    assert row["LedgerBurnDPS"] == pytest.approx(0.2 * row["FireHitAverage"], rel=0.02) and own == 0
    hot = burn(engine, slot, raw.format(more="100% increased Fire Damage\n"), name)[0]
    assert hot["LedgerBurnDPS"] == pytest.approx(2 * row["LedgerBurnDPS"], rel=0.02)
    fierce = burn(engine, slot, raw.format(more="50% increased Ignite Magnitude\n"), name)[0]
    assert fierce["LedgerBurnDPS"] == pytest.approx(1.5 * row["LedgerBurnDPS"], rel=0.02)


def test_light_radius_widens_radiance_in_full(engine):
    """(U315) 2.4 m x the square root of 1.3, and of 2.3 with another 100% Light Radius."""
    assert burn(engine, "Helmet", GRIEF.format(more=""), "Radiance")[0]["areaRadius"] == pytest.approx(24 * 1.3 ** 0.5, abs=1)
    wide = burn(engine, "Helmet", GRIEF.format(more="100% increased Light Radius\n"), "Radiance")[0]["areaRadius"]
    assert wide == pytest.approx(24 * 2.3 ** 0.5, abs=1)


# ---- your minion lines on a skill's own casts (U313)
def test_a_minion_line_by_a_condition_loses_no_other(engine):
    """(U313) One line "with Command Skills" made all the others count 0 for Bone Offering's spike and Wardbound Minions."""
    def more(lines):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("addSkillGroup", text="Bone Offering 20/0 1", main=True)
        engine.call("setConfig", vars={"customMods": lines or "nil"})
        skills = engine.call("activeSkills", levelStats=["Bone Offering"])["skills"]
        return next(s for s in skills if s["name"] == "Bone Offering").get("minionHitMore")

    plain = more("")
    assert plain and plain > 0
    both = more("Minions deal 50% increased Damage\nMinions deal 40% increased Damage with Command Skills")
    engine.call("setConfig", vars={"customMods": "nil"})
    assert both == pytest.approx(plain * 1.5, rel=0.01)


# ---- what the search takes from Path of Building's own way of counting (U332, U337)
def test_a_line_against_shocked_enemies_raises_the_chance_to_shock(engine):
    """(U332) The chance is read from the hit as the box leaves it: with such a line the first Shock is rarer than the next.
    Without one the Shock's own "more damage taken" isn't in the chance."""
    def chances(line):
        used(engine, None, "Spark 20/0 1")
        engine.call("setConfig", vars={"customMods": line or "nil"})
        out = [engine.call("setConfig", vars={"conditionEnemyShocked": on}, fields=["ShockChancePerHit"])["stats"]["ShockChancePerHit"]
               for on in (False, True)]
        engine.call("setConfig", vars={"conditionEnemyShocked": False, "customMods": "nil"})
        return out

    off, on = chances("")
    assert 0 < off == pytest.approx(on)
    line = "100% increased Damage with Hits against Shocked Enemies"
    off, on = chances(line)
    assert 0 < off < on * 0.8
    # what the search asks for that build: the ratio of the two, and the box is left as it was
    from types import SimpleNamespace

    from builder.search import conditions

    reader = conditions.Conditions.__new__(conditions.Conditions)
    reader.build = SimpleNamespace(call=engine.call)
    engine.call("setConfig", vars={"conditionEnemyShocked": True, "customMods": line})
    got = reader._fresh_chances([{"text": line}], {"ShockChancePerHit": on})
    assert got == {"Shock": pytest.approx(off / on, rel=1e-6)}
    assert engine.call("getConfig")["input"].get("conditionEnemyShocked") is True
    assert reader._fresh_chances([{"text": "100% increased Damage"}], {"ShockChancePerHit": on}) == {}
    engine.call("setConfig", vars={"conditionEnemyShocked": False, "customMods": "nil"})


def test_what_the_hits_bring_follows_the_caps_cut_and_reads_back_whole(engine):
    """(U337) Path of Building's gain on hit and Leech hold the cap's cut already; read back, they are the full pace's."""
    from types import SimpleNamespace

    from builder.search import assumptions, models, recovery

    fields = sorted({f for names in models.COST_HIT_FIELDS.values() for f in names} | set(recovery.LEECH_FIELDS))
    lines = "Gain 15 Mana per Enemy Hit with Attacks\nLeeches 7% of Physical Damage as Mana\n"
    used(engine, MACE + lines, "Boneshatter 20/0 1")
    whole = engine.call("setAssumptions", mods=[], fields=fields)["stats"]
    assert whole["ManaOnHitRate"] > 0 and whole["ManaLeechRate"] > 0
    cap = models.raw_mod("DPS", "MORE", -60.0, "Boneshatter", tag=assumptions.MANA_CAP_TAG)
    held = engine.call("setAssumptions", mods=[cap], fields=fields)["stats"]
    assert held["ManaOnHitRate"] == pytest.approx(0.4 * whole["ManaOnHitRate"], rel=1e-6)
    build = SimpleNamespace(call=engine.call)
    back = assumptions.full_pace_income(build, dict(held), 0.4)
    engine.call("setAssumptions", mods=[])
    for f in ("ManaOnHitRate", "ManaLeechRate"):
        assert back[f] == pytest.approx(whole[f], rel=1e-3), f
