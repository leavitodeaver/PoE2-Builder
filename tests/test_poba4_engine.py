"""POBA4 on real PoB (the manager's 10 Dec 00:00 order 3): the conditions round sets PoB's conditionLowLife /
conditionLowMana boxes from poba4's shares of the build (a Spark build spending Mana, a ring with Low Life / Low Mana
lines and "You count as on Low Life while at 35% of maximum Mana or below"), and the box moves PoB's numbers for those
lines. Needs the game-data dump."""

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
    life_share, life_how = poba4.low_life_share(lines, stats)
    print("LOW MANA", found.get("conditionLowMana"), search.conditions.found_uptimes.get("conditionLowMana"), mana_how)
    print("LOW LIFE", found.get("conditionLowLife"), search.conditions.found_uptimes.get("conditionLowLife"), life_how)
    assert pools, "the round read the pools (a Low Life / Low Mana line of yours)"
    # the box follows the share: off below MIN_SHARE, on all fight at 1, part-time (an uptime) between
    for var, share in (("conditionLowMana", mana_share), ("conditionLowLife", life_share)):
        if share < poba4.MIN_SHARE:
            assert not (found.get(var) or (0,))[0]
        else:
            assert found[var][0] is True
            if share < 1.0 - 1e-9:
                assert search.conditions.found_uptimes[var] == pytest.approx(share, abs=1e-6)
    # Low Life from the Mana test (rank 950's reading): at least the Mana side's share
    assert life_share >= mana_share - 1e-9
    # the box moves PoB's number for the line (PoB's own parse of the ring, Condition:LowMana / LowLife)
    build.set_config({"conditionLowMana": False, "conditionLowLife": False})
    off = build.call("stats", fields=["ManaCost", "Speed"])
    build.set_config({"conditionLowMana": True, "conditionLowLife": True})
    on = build.call("stats", fields=["ManaCost", "Speed"])
    print("OFF", off, "ON", on)
    assert on["ManaCost"] < off["ManaCost"] and on["Speed"] > off["Speed"]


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


def test_buffs_expire_slower_is_one_over_one_minus(engine):
    """POBA4 (4), rank 171: "Buffs on you expire 10% slower" lasts 1 / 0.9 = 11.1% longer; the ledger's line gives PoB 11."""
    from builder.ledger import wrong

    fixed = wrong("Buffs on you expire 10% slower")[1]
    parsed = engine.call("parseLines", lines=[fixed])["results"][0]["parsed"]
    print(fixed, parsed)
    assert parsed[0]["name"] == "Duration" and parsed[0]["value"] == 11
