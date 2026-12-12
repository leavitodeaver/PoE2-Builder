"""POBAFIX1: PoB-audit fixes in parked lanes' code, through a real engine."""
from __future__ import annotations

import faulthandler

import pytest

PLAIN_LIFE = "Rarity: NORMAL\nGargantuan Life Flask"
BLOOD = ("Rarity: UNIQUE\nBlood of the Warrior\nGargantuan Life Flask\n90% less Life Recovered\n"
         "Effect is not removed when Unreserved Life is Filled\n20% of Damage taken during effect Recouped as Life\n"
         "Gain 4 Rage when Hit by an Enemy during effect\nNo Inherent loss of Rage during effect\n30% increased Duration")


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_blood_of_the_warrior_recovers_a_tenth(engine):
    """Rank 689: the flask's own "90% less Life Recovered" (FlaskRecovery MORE -90, unread by PoB's Item.lua) scales the
    lifeTotal every reader of ours takes from bridge.flaskData."""
    plain, blood = engine.call("flaskData", raws=[PLAIN_LIFE, BLOOD])["results"]
    assert plain["lifeTotal"] > 0
    assert blood["recoveryMore"] == pytest.approx(0.1)
    assert blood["lifeTotal"] == pytest.approx(plain["lifeTotal"] * 0.1)
    assert plain.get("recoveryMore", 1) == pytest.approx(1)


RATE_AMULET = ("Rarity: RARE\nRate Charm\nGold Amulet\n30% increased Flask Life Recovery rate\n"
               "20% increased Flask Mana Recovery rate\n15% increased Life Recovery rate")
RATE_FLASK = "Rarity: MAGIC\nUltimate Life Flask\n50% increased Recovery rate"


def test_charge_gain_sends_the_flask_rates(engine):
    """Ranks 49 / 64 / 437 / 466 / 505 / 523: chargeGain sends the build's global flask and pool recovery rates; a
    flask's OWN local Recovery rate stays in its flaskData duration and never reaches the global sum (no double count)."""
    engine.call("equip", slot="Amulet", raw=None, fields=[])
    before = engine.call("chargeGain")
    engine.call("equip", slot="Amulet", raw=RATE_AMULET, fields=["Life"])
    engine.call("equip", slot="Flask 1", raw=RATE_FLASK, active=True, fields=[])
    after = engine.call("chargeGain")
    assert after["lifeFlaskRateInc"] - before["lifeFlaskRateInc"] == pytest.approx(30)
    assert after["manaFlaskRateInc"] - before["manaFlaskRateInc"] == pytest.approx(20)
    assert after["flaskRateInc"] == pytest.approx(before["flaskRateInc"])  # the flask's own 50% not leaked
    assert after["lifeRateMod"] == pytest.approx(before["lifeRateMod"] + 0.15)
    own = engine.call("flaskData", raws=[RATE_FLASK, PLAIN_LIFE.replace("Gargantuan", "Ultimate")])["results"]
    assert own[0]["duration"] == pytest.approx(own[1]["duration"] / 1.5, abs=0.05)
    engine.call("equip", slot="Flask 1", raw=None, active=False, fields=[])
    engine.call("equip", slot="Amulet", raw=None, fields=[])


NEARBY_AURAS = ("Nearby Enemies are Blinded", "Nearby Enemies are Hindered, with 25% reduced Movement Speed",
                "Nearby Enemies are Covered in Ash", "Nearby Enemies take 50 Lightning Damage per second",
                "Nearby Enemies cannot deal Critical Hits")
ASH_AMULET = "Rarity: RARE\nAsh Charm\nGold Amulet\nNearby Enemies are Covered in Ash"


def test_nearby_auras_need_the_boss_in_your_presence(engine):
    """POBAFIX2, ranks 881 / 883: every modifier of the five item auras carries PoB's EnemyInPresence (R103-10's
    Presence reading); our own injected "Nearby Enemies take N% increased" line doesn't. Covered in Ash's 20% increased
    Fire Damage taken reaches the boss at 1 m (inside the default 4 m Presence), not at 10 m."""
    # (RECHECK1: each aura's own radius from the 1.0 export's BuffTemplates.AuraRadius, PoB's enemyDistance units)
    for line in NEARBY_AURAS:
        result = engine.call("parseLines", lines=[line])["results"][0]
        assert result["parsed"], line
        assert all("MultiplierThreshold:enemyDistance" in mod["tags"] for mod in result["parsed"]), line
        assert not any("Condition:EnemyInPresence" in mod["tags"] for mod in result["parsed"]), line
    own = engine.call("parseLines", lines=["Nearby Enemies take 10% increased Physical Damage"])["results"][0]
    assert not any("MultiplierThreshold:enemyDistance" in mod["tags"] for mod in own["parsed"])
    engine.call("newBuild")
    engine.call("equip", slot="Amulet", raw=ASH_AMULET, fields=[])
    taken = {}
    for metres in (1, 3, 3.5, 10):  # Covered in Ash: 30 units (3 m)
        engine.call("setConfig", vars={"enemyDistance": metres * 10}, fields=[])
        taken[metres] = engine.call("enemyTaken", kinds={"fire": {"names": ["FireDamageTaken"]}})["fire"]
    assert taken[1] == pytest.approx(taken[10] * 1.2, rel=1e-3)
    assert taken[3] == pytest.approx(taken[1], rel=1e-6) and taken[3.5] == pytest.approx(taken[10], rel=1e-6)
    engine.call("setConfig", vars={"enemyDistance": 20}, fields=[])
    engine.call("equip", slot="Amulet", raw=None, fields=[])
    engine.call("newBuild")


DURATION_AMULET = ("Rarity: RARE\nLong Charm\nGold Amulet\n15% increased Duration of Ailments on Enemies\n"
                   "15% increased Duration of Elemental Ailments on Enemies\n100% increased Duration of Lightning Ailments")
SHOCK_AMULET = "Rarity: RARE\nShock Charm\nGold Amulet\n50% increased Shock Duration"


def test_electrocute_duration_mod_reads_the_ailment_duration_lines(engine):
    """POBAFIX2, ranks 151 / 165 / 463: ElectrocuteDurationMod sums the Ailment (15), Elemental Ailment (15) and
    Lightning Ailment (100) duration lines; a Shock-only line doesn't reach it."""
    engine.call("newBuild")
    base = engine.call("stats", fields=["ElectrocuteDurationMod"])["ElectrocuteDurationMod"]
    engine.call("equip", slot="Amulet", raw=SHOCK_AMULET, fields=[])
    shock = engine.call("stats", fields=["ElectrocuteDurationMod"])["ElectrocuteDurationMod"]
    engine.call("equip", slot="Amulet", raw=DURATION_AMULET, fields=[])
    longer = engine.call("stats", fields=["ElectrocuteDurationMod"])["ElectrocuteDurationMod"]
    assert shock == pytest.approx(base)
    assert longer == pytest.approx(base + 1.30, rel=1e-6)
    engine.call("equip", slot="Amulet", raw=None, fields=[])
    engine.call("newBuild")


BLEED_AMULET = ("Rarity: RARE\nClot Charm\nGold Amulet\n50% reduced Duration of Bleeding on You\n"
                "Debuffs on you expire 100% faster")


def test_bleed_and_debuff_lengths_on_you_reach_the_fields(engine):
    """POBAFIX2, ranks 86 / 112 / 392: PoB's SelfBleedDuration takes both lines (50% reduced / (1 + 100% faster) = 25)
    and DebuffExpirationModifier the expiration rate only (50); boss_hits reads them."""
    from builder.search import boss_hits

    engine.call("newBuild")
    fields = list(boss_hits.DOT_LENGTH_FIELDS)
    base = engine.call("stats", fields=fields)
    engine.call("equip", slot="Amulet", raw=BLEED_AMULET, fields=[])
    got = engine.call("stats", fields=fields)
    assert base["SelfBleedDuration"] == pytest.approx(100) and base["DebuffExpirationModifier"] == pytest.approx(100)
    assert got["SelfBleedDuration"] == pytest.approx(25)
    assert got["DebuffExpirationModifier"] == pytest.approx(50)
    assert boss_hits.bleed_seconds(got) == pytest.approx(boss_hits.BLEED_SECONDS / 4)
    engine.call("equip", slot="Amulet", raw=None, fields=[])
    engine.call("newBuild")


def test_a_warcry_in_an_unusable_ferocious_roar_gives_no_empowered_uptime(engine):
    """POBAFIX2, the manager's item (6) (POBA1's POE2T18031): Boneshatter + [Ferocious Roar, Infernal Cry] with no
    Talisman in either weapon set: the Roar is never used, so its Infernal Cry Empowers nothing (PoB gave 34.9%). With a
    Talisman on the swap set the group's skills stay."""
    from builder.data import GameData
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    engine.call("newBuild")
    payload = make_payload(BuildRequest(main_skill="Boneshatter"))
    search = Search(engine, None, payload, enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0].as_dict(), 0)
    search.setup(quests=False)
    search.build.set_group(gems=[{"name": "Ferocious Roar", "level": 20, "quality": 20},
                                 {"name": "Infernal Cry", "level": 20, "quality": 0}])
    names = [s["name"] for s in search.build.call("activeSkills")["skills"]]
    assert "Ferocious Roar" in names and "Infernal Cry" not in names
    uptime = search.build.call("stats", fields=["ExertedAttackUptimeRatio"]).get("ExertedAttackUptimeRatio") or 0
    assert uptime == pytest.approx(0)
    search.build.call("equip", slot="Weapon 1 Swap", raw="Rarity: NORMAL\nChangeling Talisman", fields=[])
    names = [s["name"] for s in search.build.call("activeSkills")["skills"]]
    assert "Infernal Cry" in names
    engine.call("newBuild")


def test_a_nearby_aura_carries_the_presence_tag_once(engine):
    """AUDIT71's NIT on a4ffe6acf: parsed again and again, each modifier holds EnemyInPresence once."""
    for _ in range(3):
        parsed = engine.call("parseLines", lines=["Nearby Enemies are Blinded"])["results"][0]["parsed"]
    assert all(mod["tags"].count("MultiplierThreshold:enemyDistance") == 1 for mod in parsed)  # (RECHECK1's radius)
