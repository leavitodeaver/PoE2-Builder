"""POBA4 on real PoB (the manager's 10 Dec 00:00 order 3; 02:05 ruling): the conditions round sets PoB's
conditionLowMana box (Mana spent down) and the bridge's Low Life flag (counted as) from poba4's shares of the build (a
Spark build spending Mana, a ring with Low Life / Low Mana lines and "You count as on Low Life while at 35% of maximum
Mana or below"), and they move PoB's numbers for those lines; plus the ledger fixes' checks. Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

RING = "\n".join(["Rarity: Rare", "Doom Loop", "Iron Ring", "--------",
                  "30% increased Cast Speed when on Low Life",
                  "40% increased Mana Cost Efficiency while on Low Mana",
                  "You count as on Low Life while at 35% of maximum Mana or below"])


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


def test_low_life_and_low_mana_boxes_from_the_build(engine):
    """(AUDIT69 A67-75, the manager's 10 Dec 02:05 ruling) Spark SPENDS Mana down: PoB's conditionLowMana box; the ring's
    "You count as on Low Life while at 35% of maximum Mana or below" COUNTS it as on Low Life while Life is full: the
    bridge's Condition flag, never conditionLowLife, whose cap would cut the hit pool (LifeRecoverable) to 35% of Life."""
    from builder.request.schema import BuildRequest
    from builder.search import poba4
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Ring 1", raw=RING, fields=[])
    found = search.conditions.evidence()
    stats = dict(search.conditions._share_stats)
    pools = stats.get(poba4.POOLS_KEY) or {}
    print("POOLS", {k: pools.get(k) for k in poba4.LOW_FIELDS})
    lines = [t for t in stats.get("_texts") or []] or [ln for ln in RING.split("\n")[4:]]
    mana_share, mana_how = poba4.low_mana_share(lines, stats)
    count_share, count_how = poba4.low_life_count_as(lines, stats)
    for var in ("conditionLowMana", "conditionLowLife", poba4.LIFE_FLAG_VAR):
        print(var, found.get(var), search.conditions.found_uptimes.get(var))
    print("LOW MANA", mana_how, "| COUNT AS", count_how)
    assert pools, "the round read the pools (a Low Life / Low Mana line of yours)"
    assert mana_share >= poba4.MIN_SHARE, "Spark spends Mana down (the spent-down build keeps the box)"
    assert found["conditionLowMana"][0] is True
    assert not (found.get("conditionLowLife") or (0,))[0], "Life isn't spent: never PoB's Low Life box"
    assert found[poba4.LIFE_FLAG_VAR][0] is True and count_share == pytest.approx(mana_share)
    fields = ["ManaCost", "Speed", "LifeRecoverable", "LifeUnreserved", "Life"]
    off_all = {"conditionLowMana": False, "conditionLowLife": False, poba4.LIFE_FLAG_VAR: False}
    build.set_config(off_all)
    off = build.call("stats", fields=fields)
    build.set_config({**off_all, "conditionLowMana": True, poba4.LIFE_FLAG_VAR: True})
    on = build.call("stats", fields=fields)
    build.set_config({**off_all, "conditionLowMana": True, "conditionLowLife": True})
    box = build.call("stats", fields=fields)
    print("OFF", off, "FLAG", on, "OLD BOX", box)
    # the lines count (Low Mana's efficiency, Low Life's cast speed through the flag) ...
    assert on["ManaCost"] < off["ManaCost"] and on["Speed"] > off["Speed"]
    assert on["Speed"] == pytest.approx(box["Speed"])
    # ... and the count-as build's hit pool is unchanged; the old box cut it to 35% of Life
    assert on["LifeRecoverable"] == pytest.approx(off["LifeRecoverable"])
    assert box["LifeRecoverable"] == pytest.approx(0.35 * box["Life"], rel=0.02)
    assert box["LifeRecoverable"] < off["LifeRecoverable"]


def test_erians_cobble_bonded_defences_are_global(engine):
    """POBA4 (4), ranks 3-5: Legacy of Erian's Cobble's Bonded "+20 to Armour" is the GLOBAL stat in the game; PoB adds it
    to the helmet's local Armour (x the helmet's local 100% increased). With the ledger's bonded_wrong stand-ins
    (items.corrected_item) the helmet's local part cancels and the character gets +20 global. Bonded on: Wisdom of the Maji
    (Shaman, node 42253, PoB's CanUseBonded)."""
    from builder.ledger.items import _bases, corrected_item

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setClass", className="Druid", ascendancy="Shaman")
    helm = next(n for n, b in _bases().items() if b["type"] == "Helmet" and not b.get("hidden")
                and (b.get("armour") or {}).get("Armour") and not (b.get("armour") or {}).get("EnergyShield"))
    head = ["Rarity: Rare", "Test Helm", helm]
    body = ["Implicits: 0", "100% increased Armour"]

    def read(lines):
        engine.call("equip", slot="Helmet", raw="\n".join(lines), fields=[])
        return engine.call("stats", fields=["Armour", "EnergyShield", "Evasion"])

    def all_three(bonded_on):
        engine.call("allocate", add=[42253] if bonded_on else [], remove=[] if bonded_on else [42253], attribute=1)
        plain = read(head + body)
        raw = "\n".join(head + ["Sockets: S", "Rune: Legacy of Erian's Cobble"] + body)
        pob = read(raw.split("\n"))
        fixed = read(corrected_item(raw).split("\n"))
        return plain, pob, fixed

    plain, pob, fixed = all_three(True)
    print("BONDED ON", helm, plain, pob, fixed)
    assert "LedgerBonded:Rune +20 to Global Armour" in corrected_item(
        "\n".join(head + ["Sockets: S", "Rune: Legacy of Erian's Cobble"] + body))
    # PoB: local, x the helmet's 100% increased (then the character's global increases g); the game: 20 x g only
    d_pob, d_fixed = pob["Armour"] - plain["Armour"], fixed["Armour"] - plain["Armour"]
    assert d_fixed >= 20 - 1 and d_pob / d_fixed == pytest.approx(2.0, abs=0.1)
    assert fixed["EnergyShield"] - plain["EnergyShield"] == pytest.approx(d_fixed, abs=1.5)  # the same global g here
    assert fixed["Evasion"] - plain["Evasion"] == pytest.approx(d_fixed, abs=1.5)
    plain, pob, fixed = all_three(False)
    print("BONDED OFF", plain, pob, fixed)
    assert pob["Armour"] == pytest.approx(plain["Armour"]) and fixed["Armour"] == pytest.approx(plain["Armour"])


def test_rank41_and_rank45_replacements_parse_as_meant(engine):
    """POBA4 full redo: rank 41's weapon leech becomes PoB's Attack-flagged form (Item.lua 2546 then localises it);
    rank 45's Bonded Block stand-ins: the cancel is plain BlockChance INC (folded local on a shield like the rune's),
    the global one carries PoB's Global tag."""
    from builder.ledger import bonded_wrong
    from builder.ledger.items import _bases, corrected_item

    mace = next(n for n, b in _bases().items() if b["type"] == "One Hand Mace" and not b.get("hidden"))
    raw = "\n".join(["Rarity: Rare", "Test Mace", mace, "Implicits: 0", "Leeches 8% of Physical Damage as Life"])
    fixed = corrected_item(raw)
    assert "Leeches 8% of Physical Attack Damage as Life" in fixed
    old, new = engine.call("parseLines", lines=["Leeches 8% of Physical Damage as Life",
                                                "Leeches 8% of Physical Attack Damage as Life"])["results"]
    print("LEECH", old["parsed"], new["parsed"])
    assert old["parsed"][0]["flags"] == 0 and new["parsed"][0]["name"] == "PhysicalDamageLifeLeech"
    assert new["parsed"][0]["flags"] != 0 and new["supported"]
    entry, lines = bonded_wrong("15% increased Block chance")
    assert lines == ["15% reduced Block chance", "15% increased Global Block chance"]
    cancel, glob = engine.call("parseLines", lines=lines)["results"]
    print("BLOCK", cancel["parsed"], glob["parsed"])
    assert cancel["supported"] and glob["supported"]
    assert cancel["parsed"][0]["name"] == "BlockChance" and cancel["parsed"][0]["value"] == -15
    assert glob["parsed"][0]["name"] == "BlockChance" and glob["parsed"][0]["value"] == 15
    assert "Global" in glob["parsed"][0]["tags"] and "Global" not in cancel["parsed"][0]["tags"]


def test_rank69_and_rank76_replacements_parse_as_meant(engine):
    """POBA4 full redo batch 3: rank 69's Mana leech twin becomes the Attack-flagged form; rank 76's Svalinn Bonded Ward
    stand-ins: a plain Ward BASE cancel (folded local on the shield) and a Global-tagged Ward BASE."""
    from builder.ledger import bonded_wrong, wrong

    assert wrong("Leeches (4-5)% of Physical Damage as Mana")[1] == "Leeches (4-5)% of Physical Attack Damage as Mana"
    old, new = engine.call("parseLines", lines=["Leeches 5% of Physical Damage as Mana",
                                                "Leeches 5% of Physical Attack Damage as Mana"])["results"]
    print("MANA LEECH", old["parsed"], new["parsed"])
    assert old["parsed"][0]["flags"] == 0 and new["parsed"][0]["name"] == "PhysicalDamageManaLeech"
    assert new["parsed"][0]["flags"] != 0 and new["supported"]
    entry, lines = bonded_wrong("+50 to maximum Runic Ward")
    assert lines == ["-50 to maximum Runic Ward", "+50 to Global maximum Runic Ward"]
    cancel, glob = engine.call("parseLines", lines=lines)["results"]
    print("WARD", cancel["parsed"], glob["parsed"])
    assert cancel["supported"] and glob["supported"]
    assert (cancel["parsed"][0]["name"], cancel["parsed"][0]["value"]) == ("Ward", -50)
    assert (glob["parsed"][0]["name"], glob["parsed"][0]["value"]) == ("Ward", 50)
    assert "Global" in glob["parsed"][0]["tags"] and "Global" not in cancel["parsed"][0]["tags"]


def test_weapon_stun_buildup_is_the_weapons_own(engine):
    """POBA4 (4), rank 60: "Causes N% increased Stun Buildup" (local_hit_damage_stun_multiplier_+%) is the weapon's hits'
    only. PoB applies it to every skill (a spell's buildup too); the ledger's replacement ("Hits with this Weapon have ...",
    items.corrected_item) keeps it on the mace's attacks and off the spell."""
    from builder.ledger.items import _bases, corrected_item

    mace = next(n for n, b in _bases().items() if b["type"] == "One Hand Mace" and not b.get("hidden"))
    raw = "\n".join(["Rarity: Rare", "Test Mace", mace, "Implicits: 0", "Causes 50% increased Stun Buildup"])
    plain_raw = "\n".join(["Rarity: Rare", "Test Mace", mace, "Implicits: 0"])
    assert "Hits with this Weapon have 50% increased Stun Buildup" in corrected_item(raw)

    def buildup(skill, text):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("equip", slot="Weapon 1", raw=text, fields=[])
        engine.call("addSkillGroup", text=f"{skill} 20/0 1", main=True)
        return engine.call("stats", fields=["HeavyStunBuildupAvg"]).get("HeavyStunBuildupAvg") or 0.0

    for skill, moves in (("Spark", False), ("Rolling Slam", True)):
        plain, pob, fixed = buildup(skill, plain_raw), buildup(skill, raw), buildup(skill, corrected_item(raw))
        print(skill, plain, pob, fixed)
        assert pob > plain  # PoB: every skill
        assert (fixed > plain) if moves else fixed == pytest.approx(plain)
    # (rank 249, full redo batch 11) "Causes Double Stun Buildup": the same, doubled on the mace's attacks only
    raw = "\n".join(["Rarity: Rare", "Test Mace", mace, "Implicits: 0", "Causes Double Stun Buildup"])
    assert "Attacks with this Weapon cause Double Stun Buildup" in corrected_item(raw)
    for skill, moves in (("Spark", False), ("Rolling Slam", True)):
        plain, pob, fixed = buildup(skill, plain_raw), buildup(skill, raw), buildup(skill, corrected_item(raw))
        print("DOUBLE", skill, plain, pob, fixed)
        assert pob == pytest.approx(2 * plain, rel=0.02)  # PoB: every skill doubled
        assert fixed == pytest.approx(2 * plain if moves else plain, rel=0.02)


def test_buffs_expire_slower_is_one_over_one_minus(engine):
    """POBA4 (4), rank 171: "Buffs on you expire 10% slower" lasts 1 / 0.9 = 11.1% longer; the ledger's line gives PoB 11."""
    from builder.ledger import wrong

    fixed = wrong("Buffs on you expire 10% slower")[1]
    parsed = engine.call("parseLines", lines=[fixed])["results"][0]["parsed"]
    print(fixed, parsed)
    assert parsed[0]["name"] == "Duration" and parsed[0]["value"] == 11

def test_part_time_low_life_box_and_flag_weigh_as_one(engine):
    """(POBA4B, AUDIT69 A67-80, an OVERCOUNT when both are part-time) PoB's conditionLowLife box (Life spent down) and the
    bridge's Low Life flag (counted as) both set Condition:LowLife. Each measured alone with the other still on read ~1,
    so a Low Life line counted whole. With or_flags.flags_for they are one linked group: on while EITHER is up, here
    1 - 0.5 x 0.5 = 75% of the fight. (A second ring's "50% increased Damage while on Low Life" moves the DPS: this bare
    Spark's DPS doesn't follow its cast speed, diagnosis POE2T18316.)"""
    from builder.request.schema import BuildRequest
    from builder.search import inner, poba4
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Ring 1", raw=RING, fields=[])
    build.call("equip", slot="Ring 2", raw="\n".join(["Rarity: Rare", "Grim Loop", "Iron Ring", "--------",
                                                      "50% increased Damage while on Low Life"]), fields=[])
    pair = ("conditionLowLife", poba4.LIFE_FLAG_VAR)

    def dps(box: bool, flag: bool) -> float:
        inner._switch(search, {"conditionLowMana": False, pair[0]: box, pair[1]: flag})
        inner._apply_to_rest(search)
        return build.objective.dps(build.stats)

    both_off, box_only, flag_only, both_on = dps(False, False), dps(True, False), dps(False, True), dps(True, True)
    conditions = search.conditions
    for var in pair:
        conditions.active[var] = {"label": var, "value": True, "evidence": "test: half the fight"}
    conditions.uptimes = dict.fromkeys(pair, 0.5)
    search.weigh_uptimes()
    rows = {row["var"]: row for row in search.uptime_rows}
    group = search.uptime_groups.get(frozenset(pair))
    print("DPS off", both_off, "box", box_only, "flag", flag_only, "on", both_on,
          "ROWS", {v: (r["ratio"], r["factor"]) for v, r in rows.items() if v in pair},
          "GROUP", group, "FACTOR", build.objective.uptime_factor)
    assert both_on > both_off * 1.1, "the Low Life damage moves Spark"
    assert box_only == pytest.approx(both_on, rel=0.01) and flag_only == pytest.approx(both_on, rel=0.01)
    assert all(rows[v]["ratio"] == pytest.approx(1.0, abs=0.01) for v in pair), "alone, the other keeps Low Life on"
    assert group is not None and group < 0.97, "weighed as one group (before the fix: no group, the pair counted whole)"
    product = rows[pair[0]]["factor"] * rows[pair[1]]["factor"]
    assert product * group == pytest.approx(0.75 + 0.25 * both_off / both_on, rel=0.01)


def test_decree_conversion_floors_at_zero_chaos_resistance(engine):
    """(POBA4C, rank 778) Decree of Loyalty's "Convert 1% of maximum Life to twice as much Armour per 1% Chaos Resistance
    above 0%": PoB's PerStat has no floor, so at NEGATIVE Chaos Resistance it raised base Life (base x (1 - conv / 100)).
    The bridge's StatThreshold ChaosResist >= 1 (engine/bridge.lua, POBA4C block): at -17% nothing; at +20% unchanged
    (Life down, Armour up)."""
    from builder.ledger.items import _bases

    body = next(n for n, b in _bases().items() if b["type"] == "Body Armour" and not b.get("hidden"))
    decree = "Convert 1% of maximum Life to twice as much Armour per 1% Chaos Resistance above 0%"
    parsed = engine.call("parseLines", lines=[decree])["results"][0]["parsed"]
    print("PARSE", parsed)
    assert len(parsed) == 2 and all("StatThreshold" in m["tags"] for m in parsed)  # (tag types only: the stat is checked below)

    def pools(chaos, with_line):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
        engine.call("equip", slot="Ring 1", fields=[],
                    raw=f"Rarity: Rare\nProbe Ring\nAmethyst Ring\n--------\n{chaos:+d}% to Chaos Resistance")
        engine.call("equip", slot="Body Armour", fields=[],
                    raw="\n".join(["Rarity: Rare", "Probe Coat", body, "Implicits: 0"] + ([decree] if with_line else [])))
        return engine.call("stats", fields=["Life", "Armour", "ChaosResist"])

    for chaos in (-17, 20):
        plain, fixed = pools(chaos, False), pools(chaos, True)
        print("CHAOS", chaos, "plain", plain, "with Decree", fixed)
        assert fixed["ChaosResist"] == pytest.approx(chaos, abs=1)
        if chaos < 0:
            assert fixed["Life"] == pytest.approx(plain["Life"]) and fixed["Armour"] == pytest.approx(plain["Armour"])
        else:
            assert fixed["Life"] < plain["Life"] * 0.9 and fixed["Armour"] > plain["Armour"]


def test_cannot_inflict_elemental_ailments_stops_electrocute(engine):
    """(POBA4C, rank 769) "Cannot inflict Elemental Ailments" (Plaguefinger): Electrocute is an Elemental Ailment
    (KeywordPopups ElementalAilments); PoB's parse missed CannotElectrocute, so the buildup stayed."""
    line = "Cannot inflict Elemental Ailments"
    names = [m["name"] for m in engine.call("parseLines", lines=[line])["results"][0]["parsed"]]
    print("PARSE", names)
    assert {"CannotIgnite", "CannotChill", "CannotFreeze", "CannotShock", "CannotElectrocute"} <= set(names)

    def buildup(lines):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
        engine.call("equip", slot="Ring 1", fields=[],
                    raw="Rarity: Rare\nProbe Ring\nAmethyst Ring\n--------\n" + "\n".join(lines))
        return engine.call("stats", fields=["ElectrocuteBuildupAvg"]).get("ElectrocuteBuildupAvg") or 0

    source = "Lightning Damage from Hits also Contributes to Electrocute Buildup"  # (Kitoko's Current, ledger-fixed form)
    able = buildup([source])
    print("ELECTROCUTE", able, buildup([source, line]))
    assert able > 0
    assert buildup([source, line]) == 0
