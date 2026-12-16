"""MECHR1: the 1.0 readers of builder/search/mechr1.py through a real PoB engine (booked through the probe server / the
queue, never locally)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import mechr1
from builder.search.context import Context, ItemOption, make_payload
from builder.search.inner import Search
from builder.search.models import Skill, raw_mod
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


# (MECHR2) a plain 1.0 Two Hand Sword base (the overlay's Bases/sword.lua), for Cyclone's RequiresBothHands
TWO_HAND_SWORD = "Rarity: NORMAL\nCorroded Longsword"


def search_for(engine, main: str) -> Search:
    payload = make_payload(BuildRequest(main_skill=main))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def row_of(build, name: str) -> dict:
    return next(r for r in build.call("activeSkills")["skills"] if r.get("name") == name and not r.get("disabled"))


def test_bow_rain_more_projectiles_reach_rain_of_arrows(engine, monkeypatch):
    """ProjectileCount MORE 50 on Rain of Arrows: PoB's projectile count x1.5 (and whatever its DPS does with it)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    search = search_for(engine, "Rain of Arrows")
    build = search.build
    fields = ["CombinedDPS", "ProjectileCount"]
    plain = build.call("stats", fields=fields)
    mods, _ = mechr1.bow_rain_projectiles(["Bow Rain Skills fire 50% increased number of Projectiles"],
                                          Skill("Rain of Arrows", 1, attack=True), {"Rain", "Bow"})
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    on = build.call("stats", fields=fields)
    print("Rain of Arrows", plain, "->", on)
    assert on["ProjectileCount"] == pytest.approx(plain["ProjectileCount"] * 1.5)
    assert on["CombinedDPS"] >= plain["CombinedDPS"]
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])


def test_totem_kind_limit_reaches_shockwave_totems_limit(engine, monkeypatch):
    """ActiveTotemLimit +1 tagged to Shockwave Totem raises the bridge's totemLimit by one."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    search = search_for(engine, "Shockwave Totem")
    build = search.build
    before = row_of(build, "Shockwave Totem")
    group = before.get("group")
    mods, _ = mechr1.totem_kind_limits(
        [{"source": "item:Weapon 1", "text": "+1 to maximum number of Summoned Totems which use Melee Attacks"}],
        [Skill("Shockwave Totem", group, totem_limit=1)])
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    after = row_of(build, "Shockwave Totem")
    print("Shockwave Totem totemLimit", before.get("totemLimit"), "->", after.get("totemLimit"))
    assert after["totemLimit"] == pytest.approx(before["totemLimit"] + 1)
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])


def test_hazard_rearm_raw_passes_pobs_cap_and_surpassing_rearm_restores_it(engine, monkeypatch):
    """A Hazard skill with 150% rearm: PoB gives x2 (capped); the bridge reports 150 uncapped and surpassing_rearm's
    MORE makes it x2.5 against no rearm."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    search = search_for(engine, "Spark")
    build = search.build
    base = search.assumptions.mods
    fields = ["CombinedDPS"]
    none = build.call("stats", fields=fields)["CombinedDPS"]
    hazard = [raw_mod("CanCreateHazards", "FLAG", 1, "Spark"), raw_mod("HazardRearmChance", "BASE", 150, "Spark")]
    build.call("setAssumptions", mods=base + hazard, fields=[])
    capped = build.call("stats", fields=fields)["CombinedDPS"]
    raw = row_of(build, "Spark").get("hazardRearmRaw")
    mods, _ = mechr1.surpassing_rearm(Skill("Spark", 1, spell=True), raw)
    build.call("setAssumptions", mods=base + hazard + mods, fields=[])
    full = build.call("stats", fields=fields)["CombinedDPS"]
    print("Spark rearm: none", none, "capped", capped, "raw", raw, "full", full)
    assert raw == pytest.approx(150)
    assert capped == pytest.approx(none * 2, rel=1e-3)
    assert full == pytest.approx(none * 2.5, rel=1e-3)
    build.call("setAssumptions", mods=base, fields=[])



def test_electrified_impale_lines_parse_and_reach_setimpale(engine, monkeypatch):
    """Both Electrified wordings parse to LedgerImpaleElectrified; with it on an Impaling attack, setImpale publishes the
    share, the boss's Lightning multiplier and PoB's pre-mitigation Physical hit (>= the mitigated one)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    search = search_for(engine, "Rain of Arrows")
    build = search.build
    parsed = build.call("parseLines", lines=["Impales you inflict are Electrified",
                                              "Impales inflicted with this Weapon are Electrified"])["results"]
    print("parseLines", parsed)
    assert all(r["supported"] and r["parsed"][0]["name"] == "LedgerImpaleElectrified" for r in parsed)
    assert any("Condition:{Hand}Attack" in t or "Attack" in t for t in parsed[1]["parsed"][0]["tags"])
    base = search.assumptions.mods
    impaling = [raw_mod("ImpaleChance", "BASE", 100, "Rain of Arrows"), raw_mod("LedgerImpaleElectrified", "BASE", 1)]
    build.call("setAssumptions", mods=base + impaling, fields=[])
    from builder.search import models

    row = build.call("stats", fields=models.IMPALE_FIELDS)
    print("impale row", row)
    assert row["LedgerImpaleElectrified"] == pytest.approx(1)
    assert 0 < row["LedgerImpaleLightningMult"] <= 1.5
    stored = row.get("PhysicalStoredHitAvg") or row.get("MainHand.PhysicalStoredHitAvg")
    hit = row.get("PhysicalHitAverage") or row.get("MainHand.PhysicalHitAverage")
    assert stored and stored >= hit > 0
    build.call("setAssumptions", mods=base, fields=[])


def test_blocking_skill_lines_parse_in_pobs_active_block_form(engine, monkeypatch):
    """The ledger's Active Block forms parse with Condition:ActiveBlockedRecently (the box MECHR1 fills)."""
    from builder import ledger

    monkeypatch.delenv("POE2_RULES", raising=False)
    search = search_for(engine, "Spark")
    lines = []
    for raw in ("50% increased Attack Damage if you've Blocked a Hit with a Blocking Skill Recently",
                "+5% to maximum Block chance if you've Blocked a Hit with a Blocking Skill Recently"):
        lines += ledger.translate(raw)[1]
    parsed = search.build.call("parseLines", lines=lines)["results"]
    print("parseLines", parsed)
    assert [r["parsed"][0]["name"] for r in parsed] == ["Damage", "BlockChanceMax"]
    assert all(r["supported"] and "Condition:ActiveBlockedRecently" in r["parsed"][0]["tags"] for r in parsed)


def test_wind_blade_model_reads_pobs_physical_hit_and_raises_dps(engine, monkeypatch):
    """wind_blade_model on a real Physical attack: PoB's stats row gives hits/s and the Physical hit, the DPS MORE
    lands on the main skill. (Reading the support's stat from a socketed Wind Blades gem isn't covered here.)"""
    monkeypatch.setenv("POE2_RULES", "1.0")
    search = search_for(engine, "Rain of Arrows")
    build = search.build
    base = search.assumptions.mods
    row = build.call("stats", fields=mechr1.WIND_BLADE_FIELDS + ["CombinedDPS"])
    print("wind blade row", row)
    mods, notes = mechr1.wind_blade_model("Rain of Arrows", True, 1, [], row)
    print(notes)
    assert mods and mods[0]["value"] > 0
    build.call("setAssumptions", mods=base + mods, fields=[])
    on = build.call("stats", fields=["CombinedDPS"])["CombinedDPS"]
    assert on == pytest.approx(row["CombinedDPS"] * (1 + mods[0]["value"] / 100), rel=2e-2)
    build.call("setAssumptions", mods=base, fields=[])


def test_pob_per_impale_on_enemy_line_reads_five_unless_overridden(engine, monkeypatch):
    """(MECHR1, the manager 16 Dec 05:08) PoB scores "for each Impale on Enemy" at its own flat 5 Impales (no Impale at
    all here); r10_models10's OVERRIDE of the enemy's Multiplier:ImpaleStacks sets it to the model's 0."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.search import models, r10_models10

    search = search_for(engine, "Rain of Arrows")
    build = search.build
    base = search.assumptions.mods
    fields = ["CombinedDPS", "MainHand.PhysicalMin", "MainHand.PhysicalMax", "PhysicalMin", "PhysicalMax"]
    plain = build.call("stats", fields=fields)
    adds = [models.line("Adds 10 to 10 Physical Damage for each Impale on Enemy")]
    build.call("setAssumptions", mods=base + adds, fields=[])
    flat = build.call("stats", fields=fields)
    over, _ = r10_models10.impale_stack_mods(["Adds 10 to 10 Physical Damage for each Impale on Enemy"], 0.0, 0.0)
    build.call("setAssumptions", mods=base + adds + over, fields=[])
    fixed = build.call("stats", fields=fields)
    print("per-Impale line: plain", plain, "PoB's flat", flat, "overridden", fixed)
    assert flat["CombinedDPS"] > plain["CombinedDPS"] * 1.01  # (PoB's 5 Impales from nothing)
    assert fixed["CombinedDPS"] == pytest.approx(plain["CombinedDPS"], rel=1e-6)
    build.call("setAssumptions", mods=base, fields=[])


def test_stance_variant_sets_reach_setrates_and_the_more_lands(engine, monkeypatch):
    """(MECHR1, the manager 16 Dec 05:21) Perforate under the 1.0 rules: PoB's setRates lists its stance sets (Drill,
    Blood Waves, Sand Disks) with damage and speed; stance_variant_model's MORE at half the uses Readied lands on its
    CombinedDPS as computed."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    search = search_for(engine, "Perforate")
    build = search.build
    group = build.main_group()
    sets = build.call("setRates", index=group["index"], active=group.get("mainActiveSkill") or 1)["sets"]
    print("Perforate sets", [(s.get("label"), s.get("TotalDPS"), s.get("Speed")) for s in sets])
    labels = {s.get("label") for s in sets}
    assert {"Strikes", "Drill", "Blood Waves", "Sand Disks"} <= labels
    assert all(s.get("Speed") for s in sets if s.get("label") in ("Strikes", "Drill"))
    scored = next(s.get("label") for s in sets if s.get("label") in ("Strikes", "Drill"))
    main = search.assumptions.found[0] if getattr(search.assumptions, "found", None) else None
    scored = getattr(main, "stat_set", None) or scored
    mods, notes = mechr1.stance_variant_model("Perforate", scored, sets,
                                              {"plain": 0.5, "ready": 0.2, "blood": 0.2, "sand": 0.1})
    print(notes)
    assert mods
    base = search.assumptions.mods
    before = build.call("stats", fields=["TotalDPS"])["TotalDPS"]  # (the hit DPS PoB's DPS MORE scales; Bleeding not)
    build.call("setAssumptions", mods=base + mods, fields=[])
    after = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    print("Perforate", before, "->", after, "x", mods[0]["value"])
    assert after == pytest.approx(before * (1 + mods[0]["value"] / 100), rel=2e-2)
    build.call("setAssumptions", mods=base, fields=[])


def test_cyclone_window_shares_reach_pob(engine, monkeypatch):
    """(MECHR1, the manager 16 Dec 05:35) Cyclone under the 1.0 rules: setRates lists Cyclone / Blood-Enhanced /
    Sand-Enhanced with speed and the ailment fields; one Blood Stance entry every 20 s (6 s of 20 enhanced) gives a time
    share whose hit MORE lands on TotalDPS as computed. (MECHR2) 1.0 Cyclone is RequiresBothHands (the overlay's
    act_str.lua CyclonePlayer): the skeleton's one weapon gave every set TotalDPS 0 (POE2T30107, skipped), so the test
    wields a Two Hand Sword (Weapon 2 emptied) and the hits must be there."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    search = search_for(engine, "Cyclone")
    build = search.build
    # (through Build.equip, so the search's own record of the weapons follows: the weapon rule reads it, and with the
    # skeleton's sword and shield it held "Cyclone can't be used with these weapons", DPS MORE -100: POE2T30110 / 30111)
    build.equip("Weapon 2", None)
    build.equip("Weapon 1", ItemOption(name="Corroded Longsword", base="Corroded Longsword", type="Two Hand Sword",
                                       sub_type=None, raw=TWO_HAND_SWORD, unique=False, price=0.0, confidence="found",
                                       level=1))
    search.settle_still()
    group = build.main_group()
    sets = build.call("setRates", index=group["index"], active=group.get("mainActiveSkill") or 1)["sets"]
    print("Cyclone sets", [(s.get("label"), s.get("TotalDPS"), s.get("BleedDPS"), s.get("Speed")) for s in sets])
    labels = {s.get("label") for s in sets}
    assert {"Cyclone", "Blood-Enhanced", "Sand-Enhanced"} <= labels
    assert all(float(s.get("TotalDPS") or 0) > 0 for s in sets if s.get("label") in labels), "a weapon that hits"
    # (MECHR2, A67-332) the hand reading mechr1.hand_weight relies on: one Two Hand Sword, a main-hand hit chance only
    hands = build.call("stats", fields=mechr1.HAND_FIELDS)
    print("hands", hands)
    assert mechr1.hand_weight("item:Weapon 1", hands) == 1.0 and mechr1.hand_weight("item:Weapon 2", hands) == 0.0
    shares = mechr1.channel_shares(mechr1.CHANNEL_WINDOW["Cyclone"], blood=0.05, sand=0.0)
    before = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    scored = min((s for s in sets if s.get("label") in ("Cyclone", "Blood-Enhanced", "Sand-Enhanced")),
                 key=lambda s: abs(float(s.get("TotalDPS") or 0) - before)).get("label")  # (the set PoB scores now)
    mods, notes = mechr1.stance_variant_model("Cyclone", scored, sets, shares, by_time=True)
    print("scored", scored, notes)
    more = next((m for m in mods if m.get("name") == "DPS"), None)
    assert more is not None, "Blood-Enhanced's blood waves change the hits"
    base = search.assumptions.mods
    build.call("setAssumptions", mods=base + mods, fields=[])
    after = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    print("Cyclone", before, "->", after, "MORE", more["value"])
    assert after == pytest.approx(before * (1 + more["value"] / 100), rel=2e-2)
    build.call("setAssumptions", mods=base, fields=[])


def test_sand_ingrained_reaches_the_stance_row_end_to_end(engine, monkeypatch):
    """(MECHR2) Perforate under the 1.0 rules wearing "You are Sand-Ingrained": the settled search's stance-variant row
    reads a use finding Sand-Ingrained 100% (coat_chances through the assumptions hook), every use Readied, and its
    MORE is installed (the hooks run without error on a real build)."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    search = search_for(engine, "Perforate")
    build = search.build
    amulet = "\n".join(["Rarity: RARE", "Coat Test", "Amber Amulet", "Implicits: 0", "You are Sand-Ingrained"])
    build.equip("Amulet", ItemOption(name="Coat Test", base="Amber Amulet", type="Amulet", sub_type=None, raw=amulet,
                                     unique=False, price=0.0, confidence="found", level=1))
    search.settle_still()
    rows = [n for n in search.assumptions.active if "its uses by stance" in str(n.get("label"))]
    print("ROWS", rows)
    assert rows and "Sand-Ingrained 100%" in rows[0]["basis"] and "100% sand" in rows[0]["basis"]
    assert any(m.get("tag") == mechr1.STANCE_VARIANT_ENTRY for m in search.assumptions.mods)


def test_any_condition_applies_once_on_any_listed_weapon(engine, monkeypatch):
    """(MECHR2, A67-331 (a)) the bridge's anyCondition (PoB's Condition varList): on a sword build a MORE under
    "UsingSword or UsingAxe" lands once; under "UsingAxe or UsingDagger" it doesn't."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    search = search_for(engine, "Perforate")
    build = search.build
    base = search.assumptions.mods
    plain = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    on = [raw_mod("Damage", "MORE", 50, tag="AnyTest", any_condition=["UsingSword", "UsingAxe"])]
    build.call("setAssumptions", mods=base + on, fields=[])
    hit = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    off = [raw_mod("Damage", "MORE", 50, tag="AnyTest", any_condition=["UsingAxe", "UsingDagger"])]
    build.call("setAssumptions", mods=base + off, fields=[])
    miss = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    build.call("setAssumptions", mods=base, fields=[])
    print("any_condition", plain, hit, miss)
    assert plain > 0 and hit == pytest.approx(plain * 1.5, rel=2e-2) and miss == pytest.approx(plain, rel=1e-6)
