"""FIX3 on real PoB (the newest 1.0 overlay): each mend of tests/test_fix3_offence.py, asked of Path of Building itself."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27643583"
MACE = "Rarity: Rare\nProbe Mace\nSlim Mace\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
SWORD = "Rarity: Rare\nProbe Sword\nCorroded Longsword\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"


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


def fresh(engine, weapon, *gems, lines=()):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    if weapon:
        engine.call("equip", slot="Weapon 1", raw=weapon)
    wear(engine, *lines)
    engine.call("addSkillGroup", text="\n".join(gems), main=True)


def wear(engine, *lines):
    engine.call("equip", slot="Ring 1", raw="Rarity: Rare\nProbe Ring\nIron Ring\nImplicits: 0\n" + "\n".join(lines) + "\n")


def told(engine, *fields):
    return engine.call("stats", fields=list(fields))


def lua(engine, code: str) -> str:
    got = engine.lua.run(code, "fix3_pob")
    said = got[0] if isinstance(got, (list, tuple)) else got
    return said.decode("utf-8") if isinstance(said, bytes) else str(said)


def test_every_mend_is_in(engine):
    assert lua(engine, """return #bridge.offenceMends .. " " .. #bridge.OFFENCE_MENDS .. " " .. #bridge.performMends .. " " .. #bridge.PERFORM_MENDS""").split() \
        == lua(engine, """return #bridge.OFFENCE_MENDS .. " " .. #bridge.OFFENCE_MENDS .. " " .. #bridge.PERFORM_MENDS .. " " .. #bridge.PERFORM_MENDS""").split()


def test_inspiring_ally_leaves_your_skill_its_own_types(engine):
    """(U369) 40 % for Companions reaches your Slam; the Slam is no skill that creates a Companion."""
    fresh(engine, MACE, "Rolling Slam 20/0 1")
    plain = told(engine, "TotalDPS")["TotalDPS"]
    wear(engine, "Increases and Reductions to Companion Damage also apply to you", "Companions deal 40% increased Damage")
    lent = told(engine, "TotalDPS")["TotalDPS"]
    marked = lua(engine, """local main = build.calcsTab.mainEnv.player.mainSkill
        return tostring(main.skillTypes[SkillType.CreatesCompanion] or main.skillCfg.skillTypes[SkillType.CreatesCompanion] or false)""")
    print("FIX3 companion", plain, lent, marked, flush=True)
    assert plain > 0 and lent / plain == pytest.approx(1.4, abs=0.02) and marked == "false"


@pytest.mark.parametrize("line", [
    "Your Skills treat Electrocuted targets as though also Frozen", "Critical Hits have Culling Strike", "Physical Spell Hits inflict Bleeding",
    "35% increased Hazard Critical Hit Damage Bonus", "The final bolt of Crossbow Attacks inflicts Bleeding on Hit", "You are Unaffected by Ignite",
    "100% of damage with Werewolf and Ice Fragment Skills Converted to Lightning Damage"])
def test_a_text_that_nothing_read_is_read(engine, line):
    """(U363)"""
    assert lua(engine, f"""local list, extra = modLib.parseMod([[{line}]]) return (list and #list or 0) .. " " .. tostring(extra)""").split()[1] == "nil"


def test_an_ignite_you_are_unaffected_by_has_no_effect(engine):
    """(U363) Path of Building's own field for it."""
    fresh(engine, MACE, "Rolling Slam 20/0 1")
    assert told(engine, "SelfIgniteEffect")["SelfIgniteEffect"] == 100
    wear(engine, "You are Unaffected by Ignite")
    assert told(engine, "SelfIgniteEffect")["SelfIgniteEffect"] == 0


def test_a_line_for_critical_hits_counts_for_their_share(engine):
    """(U364) 80 % more Shock from Critical Hits alone: with 5 % of them, not with every hit; with 100 %, in full."""
    fresh(engine, MACE, "Rolling Slam 20/0 1", lines=("Adds 200 to 400 Lightning Damage to Attacks",))
    fields = ("MainHand.ShockEffectMod", "MainHand.CritChance", "ShockEffectMod", "CritChance")
    before = told(engine, *fields)
    wear(engine, "Adds 200 to 400 Lightning Damage to Attacks", "80% increased Magnitude of Shock you inflict with Critical Hits")
    few = told(engine, *fields)
    wear(engine, "Adds 200 to 400 Lightning Damage to Attacks", "80% increased Magnitude of Shock you inflict with Critical Hits",
         "+100% to Critical Hit Chance")
    many = told(engine, *fields)
    print("FIX3 critical", before, few, many, flush=True)
    mod = lambda got: got.get("MainHand.ShockEffectMod") or got.get("ShockEffectMod")
    assert mod(before) == pytest.approx(1.0) and 1.0 < mod(few) < 1.4 and mod(many) == pytest.approx(1.8, abs=0.02)


def test_worldcutter_takes_its_own_time(engine):
    """(U365) 2.67 s a use with a sword of any speed, before Attack Speed; Attack Speed still counts."""
    fresh(engine, SWORD, "Worldcutter 20/0 1")
    one = told(engine, "Speed")["Speed"]
    wear(engine, "50% increased Attack Speed")
    fast = told(engine, "Speed")["Speed"]
    print("FIX3 worldcutter", one, fast, flush=True)
    assert one == pytest.approx(1000 / 2666, rel=0.02) and fast / one == pytest.approx(1.5, rel=0.02)


def test_charged_staffs_buff_takes_no_impale_out(engine):
    """(U366) a Buff in the game, an attack in Path of Building's export; an Attack still does."""
    fresh(engine, "Rarity: Rare\nProbe Staff\nWrapped Quarterstaff\nImplicits: 0\nAdds 40 to 80 Physical Damage\n", "Charged Staff 20/0 1")
    assert told(engine, "LedgerImpaleExtract")["LedgerImpaleExtract"] == 0
    fresh(engine, MACE, "Rolling Slam 20/0 1")
    assert told(engine, "LedgerImpaleExtract")["LedgerImpaleExtract"] == 1


def test_an_increase_of_all_damage_counts_once_for_brambleslam(engine):
    """(U360) "Increases and reductions to Thorns Damage apply to Hit Damage with this skill"."""
    fresh(engine, MACE, "Rolling Slam 20/0 1", "Brambleslam 1/0 1")
    skills = [s["name"] for s in next(g for g in engine.call("groups")["groups"])["skills"]]
    at = next(i for i, name in enumerate(skills, 1) if "Brambleslam" in name)
    index = engine.call("groups")["groups"][0]["index"]
    engine.call("setGroup", index=index, main=True, mainActiveSkill=at)
    hit = lambda: (lambda got: got.get("AverageHit") or got.get("MainHand.AverageHit"))(told(engine, "AverageHit", "MainHand.AverageHit"))
    plain = hit()
    wear(engine, "100% increased Damage")
    all_damage = hit()
    wear(engine, "100% increased Thorns Damage")
    thorns = hit()
    print("FIX3 thorns", skills, plain, all_damage, thorns, flush=True)
    assert plain > 0 and all_damage / plain == pytest.approx(2, abs=0.03) and thorns / plain == pytest.approx(2, abs=0.03)


def test_exsanguinate_has_one_part(engine):
    """(U367) and a build that was set to the second one is scored on the first."""
    fresh(engine, None, "Exsanguinate 20/0 1")
    group = engine.call("groups")["groups"][0]
    assert [s.get("statSets") for s in group["skills"]] == [["Tendrils"]] or not group["skills"][0].get("statSets")
    first = told(engine, "TotalDPS")["TotalDPS"]
    engine.call("setGroup", index=group["index"], main=True, mainActiveSkill=1, statSet=2)
    assert first > 0 and told(engine, "TotalDPS")["TotalDPS"] == pytest.approx(first)


def test_a_mark_is_no_curse(engine):
    """(U368) "Targets Cursed by you have at least 15% of Life Reserved" needs a Curse."""
    seen = []
    for gem in ("Sniper's Mark", "Despair"):
        fresh(engine, MACE, "Rolling Slam 20/0 1", lines=("Targets Cursed by you have at least 15% of Life Reserved",))
        engine.call("addSkillGroup", text=f"{gem} 20/0 1", main=False)
        seen.append(told(engine, "ReservationDpsMultiplier")["ReservationDpsMultiplier"])
    assert seen[0] == pytest.approx(1) and seen[1] == pytest.approx(1 / 0.85, abs=0.001), seen
