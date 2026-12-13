"""NEWS1 (R10, the 1.0 Shadow lane): checks that boot PoB (real PoB, short)."""

from __future__ import annotations

import pytest

from builder import preview
from builder.request.schema import BuildRequest

DAGGER = "Rarity: Normal\nCinquedea\n"


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    made = PobEngine()
    preview.install(made, BuildRequest(preview_1_0=True))
    yield made
    made.close()


def _hit(engine, skill: str) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=DAGGER)
    engine.call("addSkillGroup", text=skill, main=True)
    return engine.call("stats", fields=["TotalDPS", "MainHand.AverageHit", "Speed"])


def test_pob_scores_shadow_extraction_from_its_1_0_numbers(engine):
    # poe2db 8 Dec (provisional): 122% a hit (the second hit: skills.py), 55% of base; Shadow Assault 78% at 110%
    extraction = _hit(engine, "Shadow Extraction 13/0 1")
    assault = _hit(engine, "Shadow Assault 13/0 1")
    assert extraction["TotalDPS"] > 0
    ratio = 122 / 78
    from builder.pob import data10

    if data10.active():  # (AUDIT88 pass 36; PBEXPORT6) over PoB's 1.0 data: the data's own level-13 multipliers
        # (game-27353744: ShadowExtractionPlayer 1.33, ShadowAssaultPlayer 0.89 = 1.49; PoB read 1.509), not poe2db's
        # provisional 122 / 78 = 1.56
        got = engine.lua.run('return tostring(data.skills.ShadowExtractionPlayer.levels[13].baseMultiplier / '
                             'data.skills.ShadowAssaultPlayer.levels[13].baseMultiplier)', "pbexport6_shadow")
        ratio = float(got[0])
    assert extraction["MainHand.AverageHit"] / assault["MainHand.AverageHit"] == pytest.approx(ratio, rel=0.02)
    assert extraction["Speed"] / assault["Speed"] == pytest.approx(55 / 110, rel=0.02)


# The two unique traps' poe2db 1.0 cards (8 Dec, provisional) as item text: the uniques themselves are COV75's
# (builder/preview/uniques.json, A67-15 / A67-19); Miracle Apparatus without "Adds 7 to 10 Fire" (its base's, R101-33).
RUNE_GEAR = ("Rarity: Unique\n"
             "Rune Gear\n"
             "Spike Trap\n"
             "LevelReq: 43\n"
             "Implicits: 1\n"
             "Grants Skill: Shrapnel Trap\n"
             "+63 to Accuracy Rating\n"
             "+1 to Level of all Trap Skills\n"
             "Impaling Hits with this Weapon Impale +1 time\n"
             "Leeches 7.18% of Physical Damage as Mana\n"
             "Gain 16 Mana per enemy killed\n")
MIRACLE_APPARATUS = ("Rarity: Unique\n"
                     "Miracle Apparatus\n"
                     "Brazier Trap\n"
                     "LevelReq: 53\n"
                     "Implicits: 1\n"
                     "Grants Skill: Shrapnel Trap\n"
                     "Adds 18 to 35 Physical Damage\n"
                     "12% increased Attack Speed\n"
                     "Grants 3 Life per Enemy Hit\n"
                     "Gain 35 Mana per enemy killed\n"
                     "Ignites you inflict spread to other Enemies that stay within 1.5 metres for 1 second\n")


def test_pob_scores_trap_skills_on_the_two_published_trap_weapons_only(engine):
    # AUDIT67 A67-9: Rune Gear / Miracle Apparatus carry poe2db's numbers (provisional); a plain trap base has none.
    from builder.preview import traps

    traps.install(engine)
    traps.install(engine)  # (a repeat is a no-op)

    def trap(raw: str, skill: str) -> dict:
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("addItem", raw=raw)
        engine.call("addSkillGroup", text=skill, main=True)
        return engine.call("stats", fields=["TotalDPS", "MainHand.AverageHit", "Speed"])

    rune = trap(RUNE_GEAR, "Fire Trap 13/0 1")
    assert rune["TotalDPS"] > 0
    # cooldown 6 s (2 stored uses recharge one at a time): one throw every 6 s on a long fight (PoB's cooldown cap)
    assert rune["Speed"] == pytest.approx(1 / 6, rel=0.01)
    shrapnel = trap(RUNE_GEAR, "Shrapnel Trap 1/0 1")
    assert shrapnel["TotalDPS"] > 0 and shrapnel["Speed"] == pytest.approx(1 / 3, rel=0.01)
    brazier = trap(MIRACLE_APPARATUS, "Fire Trap 13/0 1")
    # Miracle Apparatus: its 14-19 base plus 18-35 added hits harder than Rune Gear's 19-32
    assert brazier["TotalDPS"] > 0 and brazier["MainHand.AverageHit"] > rune["MainHand.AverageHit"]
    # (RECHECK2 P3; was R101-33's 7-10) the Brazier Trap base's 22-37 with 35% of it as Fire (WeaponTypes row 438 and
    # implicit 1922 of the installed 1.0 files; the split LOW)
    fire = engine.lua.run('local w = data.itemBases["Brazier Trap"].weapon return tostring(w.FireMin) .. "-" .. '
                          'tostring(w.FireMax) .. "/" .. tostring(data.itemBases["Spike Trap"].weapon.FireMin)', "r101_33")
    from builder.pob import data10

    # (AUDIT88 pass 36; PBEXPORT6) over PoB's 1.0 data the base is the game's own WeaponTypes row (traptool.lua:
    # FireMin 7 / FireMax 12), not the preview's 35% split
    assert fire[0] == (b"7-12/nil" if data10.active() else b"7.7-12.95/nil")
    # R101-31: the trap's throw rate is 1 / 0.80 s before its cooldown: the 6 s cooldown still binds (above)
    # (RECHECK2 P3; was R101-32's set-2 Dagger and 36% own Cooldown Recovery) Contingency Plan is cast with the Trap
    # (ActiveSkills contingency_plan WeaponRequirements 'Trap'), at its plain 50 s cooldown
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=RUNE_GEAR)
    engine.call("addSkillGroup", text="Fire Trap 13/0 1", main=True)
    engine.call("addSkillGroup", text="Contingency Plan 13/0 1")
    group = next(g for g in engine.call("groups")["groups"]
                 if any(gem.get("name") == "Contingency Plan" for gem in g.get("gems") or []))
    from types import SimpleNamespace

    from builder.preview import contingency

    bridge = SimpleNamespace(call=engine.call)
    assert contingency.swap_dagger(bridge) is None  # (no weapon set 2 needed any more)
    plan = next(r for r in engine.call("useRates", indices=[group["index"]])["rates"]
                if r.get("name") == "Contingency Plan")
    assert plan["cooldown"] == pytest.approx(50, rel=0.01)
    # (RECHECK2B A80-16) every 1.0 trap base now carries its WeaponTypes row: a plain Clay Trap (8-14) scores, below
    # a plain Arsonist's Trap (59-98, 35% Fire)
    plain = trap("Rarity: Normal\nClay Trap\n", "Fire Trap 13/0 1")
    arsonist = trap("Rarity: Normal\nArsonist's Trap\n", "Fire Trap 13/0 1")
    assert 0 < plain["MainHand.AverageHit"] < arsonist["MainHand.AverageHit"]
    if data10.active():
        # (PBEXPORT6) over PoB's 1.0 data the 0.5 base is gone from PoB's own bases (checked: no "Incense Trap" in the
        # 27353744 overlay's Data nor in data/game-27353744/tables/BaseItemTypes.json), so PoB can't even parse the item
        absent = engine.lua.run('return tostring(data.itemBases["Incense Trap"] == nil)', "pbexport6_incense")
        assert absent[0] == b"true"
    else:
        gone = trap("Rarity: Normal\nIncense Trap\n", "Fire Trap 13/0 1")
        assert (gone.get("TotalDPS") or 0) == 0  # (a 0.5 base not in 1.0: no weapon numbers, never a guess)
    dagger = trap("Rarity: Normal\nCinquedea\n", "Fire Trap 13/0 1")
    assert (dagger.get("TotalDPS") or 0) == 0  # (a trap skill needs a trap)


def test_whispers_of_the_damned_cries_on_its_cooldown_and_feeds_the_main_attack(engine):
    # 1.0.0 line 113: a damage-free Warcry in PoB (cost, 0.8 s, 6 s cooldown); its effect is whispers.py's.
    from types import SimpleNamespace

    from builder.preview import whispers

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=DAGGER)
    engine.call("addSkillGroup", text="Viper Strike 13/0 1", main=True)
    engine.call("addSkillGroup", text="Whispers of the Damned 13/0 1", main=False)
    stats = engine.call("stats", fields=["TotalDPS", "Speed", "HitChance"])
    build = SimpleNamespace(call=engine.call)
    mods, notes = whispers.whispers_model(build, SimpleNamespace(name="Viper Strike"), stats)
    assert len(mods) == 1 and mods[0]["name"] == "DamageGainAsChaos", notes
    # one cry every 6 s, 2 Empowered Attacks a cry (a Unique's 20 Power), over Viper Strike's uses a second
    # (TRAIN171) under 1.0 MECH148 b9f9f6a19 times a single-use cry as its cast + its cooldown (1.0.0 line 854)
    from builder.search import conditions

    cry = next(r for r in engine.call("useRates", indices=[whispers._group(build)["index"]])["rates"]
                if r.get("name") == "Whispers of the Damned")
    share = min(1.0, (1 / conditions.cooldown_cycle_10(cry)) * 2 / stats["Speed"])
    assert mods[0]["value"] == pytest.approx(42 * share, rel=0.02)


def test_pob_reserves_the_three_shadow_spirit_buffs(engine):
    # NEWD1's installer (model.spirit -> spiritReservationFlat): Grim Bargain / Cloak of Darkness 60, Scrap Collector 30
    for name, level, spirit in (("Grim Bargain", 8, 60), ("Cloak of Darkness", 14, 60), ("Scrap Collector", 12, 30)):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        before = engine.call("stats", fields=["SpiritUnreserved"])["SpiritUnreserved"]
        engine.call("addSkillGroup", text=f"{name} {level}/0 1")
        after = engine.call("stats", fields=["SpiritUnreserved", "ManaCost"])
        assert before - after["SpiritUnreserved"] == pytest.approx(spirit), name
        assert not after.get("ManaCost")


def test_pob_shortens_whirling_blades_added_time_with_attack_speed(engine):
    # 1.0.0 line 852: (base + 0.6 s) / m, so 10% increased Attack Speed is 10% more uses (0.5's base / m + 0.6 s: less)
    ring = "Rarity: Rare\nSwift Band\nIron Ring\n10% increased Attack Speed\n"

    def speed(extra: str | None) -> float:
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("equip", slot="Weapon 1", fields=[], raw=DAGGER)
        if extra:
            engine.call("equip", slot="Ring 1", fields=[], raw=extra)
        engine.call("addSkillGroup", text="Whirling Blades 13/0 1", main=True)
        return engine.call("stats", fields=["Speed"])["Speed"]

    bare, quick = speed(None), speed(ring)
    assert bare > 0 and quick / bare == pytest.approx(1.10, rel=0.005)


def test_pob_scores_blade_vortexs_25_percent_hit_with_a_dagger(engine):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=DAGGER)
    engine.call("addSkillGroup", text="Blade Vortex 13/0 1", main=True)
    stats = engine.call("stats", fields=["TotalDPS", "Speed"])
    assert stats["TotalDPS"] > 0 and stats["Speed"] > 0  # (the blades' scaling is vortex.py's, from the build's Impales)
    # (RECHECK2B A80-17) PoB takes the files' damage by level: L20's 21% / L13's 16%, same dagger and speed
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=DAGGER)
    engine.call("addSkillGroup", text="Blade Vortex 20/0 1", main=True)
    at20 = engine.call("stats", fields=["TotalDPS", "Speed"])
    assert at20["Speed"] == pytest.approx(stats["Speed"])
    # (RECHECK2B, the manager's ruling: the files' AttackSpeedMultiplier 100 = 200% of base) Cinquedea x 2: 0.5's 1.55,
    # or under the 1.0 rules its own 1.0 row (RECHECK1B 8794baf93: 1.75), the table the engine reads (TRAIN176F)
    from builder.search import items10

    rate = items10.base_overrides_10().get("Cinquedea", {}).get("AttackRateBase", 1.55)
    assert stats["Speed"] == pytest.approx(rate * 2.0, rel=0.01)
    assert at20["TotalDPS"] / stats["TotalDPS"] == pytest.approx(21 / 16, rel=0.02)


def test_pob_reads_the_infiltrator_lines_written_for_its_parser(engine):
    # infiltrator.json's pob_text: the lines PoB reads itself once the node is in the 1.0 tree
    import json

    from builder import preview as _preview

    data = json.loads((_preview.HERE / "infiltrator.json").read_text(encoding="utf-8"))
    texts = [t for n in data["nodes"] for t in n.get("pob_text") or []]
    assert texts
    parsed = engine.call("parseLines", lines=texts)["results"]
    assert all(r["supported"] for r in parsed), [r["line"] for r in parsed if not r["supported"]]


def test_pob_gives_the_dart_traps_cap_the_builds_cooldown_recovery(engine):
    # AUDIT68 A67-50 (4): the cap's recovery is read off a trap's PoB cooldown against its row's 6 s
    from types import SimpleNamespace

    from builder.preview import infiltrator

    ring = "Rarity: Rare\nQuick Band\nIron Ring\n30% increased Cooldown Recovery Rate\n"
    bridge = SimpleNamespace(call=engine.call)
    seen = []
    for extra in (None, ring):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("addItem", raw=RUNE_GEAR)
        if extra:
            engine.call("equip", slot="Ring 1", fields=[], raw=extra)
        engine.call("addSkillGroup", text="Fire Trap 13/0 1", main=True)
        groups = engine.call("groups")["groups"]
        seen.append(infiltrator.recovery_ratio(bridge, groups)[0])
    assert seen[0] == pytest.approx(1.0, rel=0.01) and seen[1] == pytest.approx(1.3, rel=0.01)


def test_pob_links_hazard_supports_to_the_1_0_traps(engine):
    # poe2db 1.0 (re-read 9 Dec): every trap card is tagged Hazard, so the rows carry PoB's Hazard skill type and a
    # Hazard support (Rearm I) now supports a trap (before: PoB left it unlinked, an UNDERCOUNT)
    from builder.preview import traps

    traps.install(engine)
    seen = []
    for text in ("Fire Trap 13/0 1", "Fire Trap 13/0 1\nRearm I 1/0 1"):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("addItem", raw=RUNE_GEAR)
        engine.call("addSkillGroup", text=text, main=True)
        seen.append(engine.call("stats", fields=["HazardRearmChance", "TotalDPS"]))
    # (the rows' is_hazard stat gives PoB's CanCreateHazards: Rearm's chance is PoB's "Chance To Rearm" DPS more)
    assert not seen[0].get("HazardRearmChance") and seen[1].get("HazardRearmChance", 0) > 0
    assert seen[1]["TotalDPS"] > seen[0]["TotalDPS"]


def test_pob_reads_the_assassin_lines_written_for_its_parser(engine):
    # assassin.json's pob_text (Reaper's Touch's 15% more vs Unique, Lethal Venom's 30% faster Poison): PoB's own
    import json

    from builder import preview as _preview

    data = json.loads((_preview.HERE / "assassin.json").read_text(encoding="utf-8"))
    texts = [t for n in data["nodes"] for t in n.get("pob_text") or []]
    assert len(texts) == 2
    parsed = engine.call("parseLines", lines=texts)["results"]
    assert all(r["supported"] for r in parsed), [r["line"] for r in parsed if not r["supported"]]


def test_pob_reads_the_1_0_trap_base_implicits(engine):
    """(RECHECK2B, the manager's 11:17 NEXT) the 1.0 trap bases' implicit lines (traps.TRAP_IMPLICITS_10), through the
    trap installer's parse hook: every line parses; Lead Trap's 100% Surpassing Rearm doubles a trap skill's DPS (PoB's
    HazardRearmChance); Clockwork Trap's +1 Cooldown Use adds a stored use; Refined Trap's +1 Trap Limit adds one. The
    granted skills (Conduit, Release Toxins) parse only with PoB's 1.0 data (PoB 0.5 lacks both gems)."""
    from builder.pob import data10
    from builder.preview import traps

    traps.install(engine)
    lines = sorted({line for group in traps.TRAP_IMPLICITS_10.values() for line in group})
    if not data10.active():
        lines = [line for line in lines if not line.startswith("Grants Skill:")]
    # (POE2T21069) parseLines reads a line as written; an item first resolves "Level (1-20)" to its roll (PoB's middle
    # roll, 11, without a {range:}), so the grant lines are parsed at that roll, as the item does
    lines = [line.replace("Level (1-20)", "Level 11") for line in lines]
    parsed = engine.call("parseLines", lines=lines)["results"]
    assert all(r["supported"] for r in parsed), [r["line"] for r in parsed if not r["supported"]]

    def trap(base: str, implicits: list[str]) -> dict:
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        raw = "\n".join(["Rarity: Normal", base, f"Implicits: {len(implicits)}", *implicits, ""])
        engine.call("addItem", raw=raw)
        engine.call("addSkillGroup", text="Fire Trap 13/0 1", main=True)
        out = engine.call("stats", fields=["TotalDPS", "ActiveTrapLimit"])
        # (POE2T21071) the stored uses are the THROW's: on the 1.0 data Fire Trap's main skill is the damage the trap
        # triggers (FireTrapPlayer, no cooldown) and the throw (FireTrapThrowPlayer) holds the cooldown; PoB 0.5's
        # preview Fire Trap is one skill
        group = next(g for g in engine.call("groups")["groups"] if g.get("main"))
        skills = group.get("skills") or []
        k = next((i for i, s in enumerate(skills, 1) if "Throw" in (s.get("id") or "")), group.get("mainActiveSkill") or 1)
        row = engine.call("useRates", indices=[group["index"]], actives=[k])["rates"][0]
        return {**out, "StoredUses": row.get("storedUses")}

    lead = trap("Lead Trap", traps.TRAP_IMPLICITS_10["Lead Trap"])
    bare = trap("Lead Trap", [])
    assert bare["TotalDPS"] > 0 and lead["TotalDPS"] / bare["TotalDPS"] == pytest.approx(2.0, rel=0.01)
    clock = trap("Clockwork Trap", traps.TRAP_IMPLICITS_10["Clockwork Trap"])
    plain = trap("Clockwork Trap", [])
    assert clock["StoredUses"] == plain["StoredUses"] + 1
    assert clock["TotalDPS"] == pytest.approx(plain["TotalDPS"], rel=1e-6)  # (PoB: uses recharge one at a time)
    assert trap("Refined Trap", ["+1 to Trap Limit"])["ActiveTrapLimit"] == trap("Refined Trap", [])["ActiveTrapLimit"] + 1


def test_pob_fires_conduit_trap_s_conduit_at_the_trap_skill_s_triggers(engine):
    """(RECHECK2B) a Conduit Trap grants Conduit (the 1.0 files' ItemInherentSkills): PoB makes the item's group and
    calculates it; traps.granted_model adds it at Fire Trap's own throws (one trigger a throw, at most one a 1 s
    cooldown), not PoB's nonstop rate. PoB 0.5 lacks the gem: only with the 1.0 data."""
    from builder.pob import data10
    from builder.preview import traps

    if not data10.active():
        pytest.skip("PoB 0.5 has no Conduit gem (the line is dropped)")
    traps.install(engine)
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    lines = traps.TRAP_IMPLICITS_10["Conduit Trap"]
    engine.call("addItem", raw="\n".join(["Rarity: Normal", "Conduit Trap", f"Implicits: {len(lines)}", *lines, ""]))
    engine.call("addSkillGroup", text="Fire Trap 13/0 1", main=True)
    groups = engine.call("groups")["groups"]
    item = [g for g in groups if g.get("fromItem") and any(s["name"] == "Conduit" for s in g.get("skills") or [])]
    assert item, [(g.get("label"), [s["name"] for s in g.get("skills") or []]) for g in groups]
    row = next(r for r in engine.call("useRates", indices=[item[0]["index"]])["rates"] if r["name"] == "Conduit")
    assert row["speed"] > 0 and (row.get("combinedDPS") or row.get("totalDPS") or 0) > 0, row

    class Build:
        ctx = None
        call = staticmethod(engine.call)

    class Main:
        name = "Fire Trap"

    stats = engine.call("stats", fields=["Speed", "HazardRearmChance"])
    mods, notes, added = traps.granted_model(Build(), Main(), stats)
    print("CONDUIT", row, stats, [n.get("basis") for n in notes])
    per_use = (row.get("combinedDPS") or row["totalDPS"]) / row["speed"]
    throws = traps.throw_speed(Build(), engine.call("groups")["groups"])  # (1.0: the throw skill's uses)
    throws = stats["Speed"] if throws is None else throws
    assert added == pytest.approx(per_use * min(throws, 1 / (row.get("cooldown") or 1.0)), rel=1e-6), notes
    assert added > 0 and mods
