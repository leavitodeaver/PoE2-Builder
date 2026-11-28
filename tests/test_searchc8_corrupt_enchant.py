"""SEARCHC8: a Vaal Orb's corruption enchant on a finished rare (POE2_SEARCH_CORRUPT_ENCHANT, OFF by default; the manager
27 Nov 07:54, RESEARCH69 R69-7), and Perfect Flux on a unique that isn't Corrupted or Sanctified (THE USER, 27 Nov)."""
from __future__ import annotations

import faulthandler
import random

import pytest

from builder import clock
from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import anoints, legality
from builder.search.context import Context, ItemOption, make_payload
from builder.search.gear import (
    CORRUPT_ENCHANT_ROUTE, CORRUPT_ENCHANT_SHARE, CORRUPT_ENCHANT_SHARE_PLAIN, corrupt_enchant_enabled,
    corrupt_enchant_share,
)
from builder.search.legality import ILLEGAL
from builder.search.rares import corruption_enchants, rare_text, with_enchant

PEN = "Damage Penetrates 12% Lightning Resistance"


@pytest.fixture(scope="module")
def ctx() -> Context:
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    return Context(make_payload(BuildRequest(main_skill="Spark")))


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_route_is_off_by_default(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_CORRUPT_ENCHANT", raising=False)
    assert not corrupt_enchant_enabled()
    monkeypatch.setenv("POE2_SEARCH_CORRUPT_ENCHANT", "1")
    assert corrupt_enchant_enabled()


def test_gloves_get_the_nine_enchants_research_listed(ctx):
    gloves = next(b for b in ctx.data.bases if b["type"] == "Gloves")
    ids = {m["id"] for m in corruption_enchants(ctx, gloves)}
    assert {"CorruptionFirePenetration1", "CorruptionColdPenetration1", "CorruptionLightningPenetration1",
            "CorruptionMaximumFrenzyCharges1", "CorruptionGlobalMeleeSkillGemsLevel1"} <= ids
    assert len(ids) == 9  # (R69-7 (a): the 9 gloves-eligible enchants)
    amulet = next(b for b in ctx.data.bases if b["type"] == "Amulet")
    assert "CorruptionGlobalSkillGemLevel1" in {m["id"] for m in corruption_enchants(ctx, amulet)}
    assert not any(m["id"].startswith("Special") for m in corruption_enchants(ctx, amulet))  # (no spawn weights)


def test_the_enchant_chance_has_a_special_outcome_only_where_one_exists(ctx):
    gloves = next(b for b in ctx.data.bases if b["type"] == "Gloves")
    ring = next(b for b in ctx.data.bases if b["type"] == "Ring")
    assert corrupt_enchant_share(gloves) == CORRUPT_ENCHANT_SHARE
    assert corrupt_enchant_share(ring) == pytest.approx(CORRUPT_ENCHANT_SHARE_PLAIN)


def test_the_enchant_is_an_implicit_enchant_line_that_an_anoint_keeps(ctx):
    amulet = next(b for b in ctx.data.bases if b["type"] == "Amulet")
    raw = rare_text("Amulet", amulet, 82, [])
    out = with_enchant(raw, ["+1 to Level of all Skills"])
    lines = out.splitlines()
    at = next(i for i, l in enumerate(lines) if l.startswith("Implicits:"))
    count = int(lines[at].split(":")[1])
    assert "{enchant}+1 to Level of all Skills" in lines[at + 1:at + 1 + count]
    assert lines[-1] == "Corrupted" and out.count("Corrupted") == 1
    anointed = anoints.with_anoints(out, ["Zarokh's Gift"])
    assert "{enchant}+1 to Level of all Skills" in anointed and "{enchant}Allocates Zarokh's Gift" in anointed
    assert with_enchant(out, []).count("\nCorrupted") == 1  # (never a second Corrupted line)


def test_pob_reads_the_corruption_enchant(engine):
    ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    gloves = next(b for b in ctx.data.bases if b["type"] == "Gloves")
    engine.call("newBuild")
    engine.call("equip", slot="Gloves", raw=with_enchant(rare_text("Gloves", gloves, 82, []), [PEN]), fields=[])
    slots = engine.call("itemMods")
    lines = [l for l in (slots.get("slots", slots).get("Gloves") or {}).get("lines") or [] if l["line"] == PEN]
    engine.call("equip", slot="Gloves", fields=[])
    assert lines and lines[0]["kind"] == "enchant" and lines[0]["supported"]


def enchant_gear(engine, monkeypatch, *, vaal=0.02):
    from builder.search.gear import Gear, SlotSpec
    from builder.search.objective import Objective
    from builder.search.state import Build

    ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    for rune in ctx.data.runes:
        ctx.augment_prices.setdefault(rune["name"], 0.01)
    ctx.payload["cultivation_prices"] = {"vaal": vaal}
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0  1", main=True, fullDPS=True)
    build = Build(engine, ctx, Objective(ctx))
    gear = Gear(build, SlotSpec("Wand"), None, random.Random(0))
    gear.lam = 0.0
    # (the Lightning Penetration enchant scores highest; any other enchant a little; the plain item least)
    monkeypatch.setattr(gear, "deltas", lambda slot, texts: [
        (100.0 if PEN.split(" 12%")[0] in t and "Lightning" in t else 10.0 if "{enchant}" in t else 1.0, {})
        for t in texts])
    gloves = next(b for b in ctx.data.bases if b["type"] == "Gloves")
    option = ItemOption("Rare Gloves", gloves["name"], "Gloves", None, rare_text("Gloves", gloves, 82, []), False, 2.0,
                        "x", 1, rare=True)
    return ctx, gear, gloves, option


def test_the_best_enchant_is_kept_and_priced_by_its_tries(engine, monkeypatch):
    ctx, gear, gloves, option = enchant_gear(engine, monkeypatch)
    out = gear.corrupt_enchant_trial("Gloves", option, clock.now() + 60)
    assert out is not option
    assert "{enchant}Damage Penetrates 12% Lightning Resistance" in out.raw and out.raw.rstrip().endswith("Corrupted")
    share = CORRUPT_ENCHANT_SHARE / 9
    runes = sum(gear.runes.price(n) or 0.0 for n in out.runes[len(out.bound):])  # (its sockets refilled after)
    assert out.price == pytest.approx((2.0 + 0.02) / share + runes)
    assert out.craft_route[-1].startswith(CORRUPT_ENCHANT_ROUTE + ":") and "LAST step" in out.craft_route[-1]
    found = legality.checker().check(out.describe())
    assert not {f.rule for f in found if f.status == ILLEGAL}
    # (Corrupted now: never a second enchant, never a Perfect Flux)
    assert gear.corrupt_enchant_trial("Gloves", out, clock.now() + 60) is out
    assert gear.perfect_flux_trial("Gloves", out, clock.now() + 60) is None


def test_no_enchant_when_none_beats_its_price(engine, monkeypatch):
    ctx, gear, gloves, option = enchant_gear(engine, monkeypatch)
    gear.lam = 10.0  # (73 div of tries at 10 a div is far above the 99 points it adds)
    assert gear.corrupt_enchant_trial("Gloves", option, clock.now() + 60) is option


@pytest.mark.parametrize("case", ["unique", "corrupted", "ssf", "no vaal price", "unpriced"])
def test_the_route_is_skipped_where_it_cannot_apply(engine, monkeypatch, case):
    import dataclasses

    ctx, gear, gloves, option = enchant_gear(engine, monkeypatch)
    if case == "unique":
        option = dataclasses.replace(option, unique=True, rare=False)
    elif case == "corrupted":
        option = dataclasses.replace(option, raw=option.raw + "\nCorrupted")
    elif case == "ssf":
        monkeypatch.setattr(type(ctx), "ssf", property(lambda self: True), raising=False)
    elif case == "no vaal price":
        ctx.payload["cultivation_prices"] = {}
    else:
        option = dataclasses.replace(option, price=None)
    assert gear.corrupt_enchant_trial("Gloves", option, clock.now() + 60) is option


def test_perfect_flux_on_a_unique_unless_corrupted_or_sanctified(engine, monkeypatch):
    import dataclasses

    ctx, gear, gloves, _ = enchant_gear(engine, monkeypatch)
    ctx.payload["perfect_flux_price"] = 34.0
    gear.lam = 0.001
    monkeypatch.setattr(gear, "deltas", lambda slot, texts: [(100.0 if "Level 20" in t else 1.0, {}) for t in texts])
    staff = next(b for b in ctx.data.bases if b["type"] == "Staff")
    raw = f"Rarity: Unique\nTest Unique\n{staff['name']}\nImplicits: 0\nGrants Skill: Level 18 Freezing Shards"
    unique = ItemOption("Test Unique", staff["name"], "Staff", None, raw, True, 5.0, "x", 1)
    out = gear.perfect_flux_trial("Weapon 1", unique, clock.now() + 60)
    assert out is not None and "Grants Skill: Level 20 Freezing Shards" in out.raw
    assert out.price == pytest.approx(39.0) and "THE USER, 27 Nov" in out.craft_route[-1]
    for seal in ("Corrupted", "Sanctified"):
        sealed = dataclasses.replace(unique, raw=raw + f"\n{seal}")
        assert gear.perfect_flux_trial("Weapon 1", sealed, clock.now() + 60) is None


# The trade job, on recorded answers (never the network in tests) -------------------------------------------------------

class RecordedClient:
    """Answers like TradeClient from canned listings: an enchanted search lists ENCHANTED, a negated one PLAIN."""
    ENCHANTED = [{"listing": {"price": {"amount": a, "currency": "exalted"}}} for a in (100, 120, 150, 200, 300, 900)]
    PLAIN = [{"listing": {"price": {"amount": a, "currency": "exalted"}}} for a in (1, 2, 2, 3, 5, 40)]

    def __init__(self):
        self.searches = []

    def search(self, league, body, max_age=0, **wait):
        self.searches.append(body)
        kind = body["query"]["stats"][0]["type"]
        n = len(self.ENCHANTED if kind == "and" else self.PLAIN)
        return {"id": f"{kind}{len(self.searches)}", "total": 1828 if kind == "and" else 50000,
                "result": [f"{kind}-{i}" for i in range(n)], "url": "u"}

    def fetch(self, ids, query_id, max_age=0, **wait):
        return self.ENCHANTED[:len(ids)] if query_id.startswith("and") else self.PLAIN[:len(ids)]


def test_the_price_job_reads_a_premium_from_enchanted_vs_plain_listings():
    from builder.report import enchant_prices

    client = RecordedClient()
    targets = (("armour.gloves", "CorruptionLightningPenetration1", "818778753"),
               ("armour.gloves", "CorruptionFirePenetration1", "2653955271"))
    rows = enchant_prices.calibrate(client, "Forbidden Rites", {"exalted": 0.01}, targets)
    row = rows["armour.gloves|CorruptionLightningPenetration1"]
    assert row["enchanted"]["price"] == pytest.approx(1.5) and row["plain"]["price"] == pytest.approx(0.02)
    assert row["premium"] == pytest.approx(1.48) and row["enchanted"]["listed"] == 1828
    assert len(client.searches) == 3  # (the class's plain search is shared)
    q = client.searches[0]["query"]
    assert q["stats"][0]["filters"][0]["id"] == "enchant.stat_818778753"
    assert q["filters"]["misc_filters"]["filters"]["corrupted"]["option"] == "true"
    assert q["status"]["option"] == "securable"


def test_the_price_jobs_stat_hashes_are_pobs(ctx):
    from builder.report import enchant_prices

    mods = {m["id"]: m for m in ctx.data.mods["Corruption"]}
    for _, mod_id, stat in enchant_prices.TARGETS:
        assert enchant_prices.trade_hash(mods[mod_id]) == stat, mod_id


def test_the_trade_floor_reading_is_a_row_not_the_price(engine, monkeypatch):
    ctx, gear, gloves, option = enchant_gear(engine, monkeypatch)
    ctx.payload["corrupt_enchant_prices"] = {"armour.gloves|CorruptionLightningPenetration1": {
        "premium": 0.006, "enchanted": {"listed": 1828, "price": 0.0074}, "plain": {"listed": 10000, "price": 0.0015}}}
    out = gear.corrupt_enchant_trial("Gloves", option, clock.now() + 60)
    runes = sum(gear.runes.price(n) or 0.0 for n in out.runes[len(out.bound):])
    assert out.price == pytest.approx((2.0 + 0.02) / (CORRUPT_ENCHANT_SHARE / 9) + runes)  # (the tries cost)
    assert "made by Vaal Orb tries" in out.craft_route[-1]
    assert "a row only, not the price" in out.craft_route[-1] and "1828 listed" in out.craft_route[-1]


# Serle's Grit's "Maximum Quality is 40%" (RESEARCH70 R70-10, the manager 28 Nov 01:50) -------------------------------

def test_a_unique_whose_own_line_raises_the_quality_cap_is_offered_at_that_quality(ctx):
    grit = next(u for u in ctx.data.uniques if u["name"] == "Serle's Grit")
    lines = grit["raw"].splitlines()
    out = ctx._with_quality("Serle's Grit", lines)
    quality = [l for l in out if l.startswith("Quality:")]
    assert quality == ["Quality: 40"]
    assert out.index("Quality: 40") > out.index("{base:2}Runeforged Kalguuran Forgehammer")  # (after the base lines)
    assert ctx._with_quality("Serle's Grit", lines + ["Corrupted"]) == lines + ["Corrupted"]  # (a Corrupted one keeps its own)
    other = next(u for u in ctx.data.uniques if u.get("type") == "One Hand Mace" and "Maximum Quality" not in u["raw"])
    assert ctx._with_quality(other["name"], other["raw"].splitlines()) == ctx._with_quality(
        other["name"], other["raw"].splitlines())  # (unchanged rule for the rest)
    assert not any(l == "Quality: 40" for l in ctx._with_quality(other["name"], other["raw"].splitlines()))
