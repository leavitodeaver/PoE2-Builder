"""SEARCHC9: Glimpse of Chaos's special corruption enchants (POE2_SEARCH_GLIMPSE_ENCHANT, OFF by default; RESEARCH70 R70-7,
the manager's ruling in SEARCHC9's brief): a unique that "Can be modified while Corrupted" tries one of the eight
"SpecialCorrupted" enchants as an UNPRICED upgrade labelled with R70-9's odds."""
from __future__ import annotations

import dataclasses
import faulthandler
import random
import re

import pytest

from builder import clock
from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, ItemOption, make_payload
from builder.search.gear import GLIMPSE_ENCHANT_ROUTE, glimpse_enchant_enabled
from builder.search.rares import special_corruption_enchants, with_enchant

CHAOS = "of Damage as Extra Chaos Damage"
# (R70-7: game Mods 2280-2287; poe2db "Glimpse of Chaos Modifiers /8")
EIGHT = {"SpecialCorruptionWarcrySpeed1", "SpecialCorruptionCurseEffect1", "SpecialCorruptionAreaOfEffect1",
         "SpecialCorruptionPresenceRadius1", "SpecialCorruptionCooldownRecovery1", "SpecialCorruptionSkillEffectDuration1",
         "SpecialCorruptionEnergyGeneration1", "SpecialCorruptionDamageGainedAsChaos1"}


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


def test_the_trial_is_off_by_default(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_GLIMPSE_ENCHANT", raising=False)
    assert not glimpse_enchant_enabled()
    monkeypatch.setenv("POE2_SEARCH_GLIMPSE_ENCHANT", "1")
    assert glimpse_enchant_enabled()


def test_the_pool_is_the_eight_research_listed(ctx):
    assert {m["id"] for m in special_corruption_enchants(ctx)} == EIGHT


def test_pob_reads_the_extra_chaos_enchant_on_glimpse_of_chaos(engine, ctx):
    option = ctx.unique_option("Glimpse of Chaos")
    assert option is not None and "Can be modified while Corrupted" in option.raw
    line = "Gain 6% of Damage as Extra Chaos Damage"
    engine.call("newBuild")
    engine.call("equip", slot="Helmet", raw=with_enchant(option.raw, [line]), fields=[])
    slots = engine.call("itemMods")
    lines = [l for l in (slots.get("slots", slots).get("Helmet") or {}).get("lines") or [] if l["line"] == line]
    engine.call("equip", slot="Helmet", fields=[])
    assert lines and lines[0]["kind"] == "enchant" and lines[0]["supported"]


def glimpse_gear(engine, ctx, monkeypatch, *, vaal=0.02):
    from builder.search.gear import Gear, SlotSpec
    from builder.search.objective import Objective
    from builder.search.state import Build

    ctx.payload["cultivation_prices"] = {"vaal": vaal}
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0  1", main=True, fullDPS=True)
    build = Build(engine, ctx, Objective(ctx))
    gear = Gear(build, SlotSpec("Wand"), None, random.Random(0))
    gear.lam = 10.0  # (unpriced: a high divine weight changes nothing)
    # (the Extra Chaos enchant scores highest; any other enchant a little; the plain item least)
    monkeypatch.setattr(gear, "deltas", lambda slot, texts: [
        (100.0 if CHAOS in t else 10.0 if "{enchant}" in t else 1.0, {}) for t in texts])
    option = dataclasses.replace(ctx.unique_option("Glimpse of Chaos"), price=3.0)
    return gear, option


def test_the_best_special_enchant_is_kept_unpriced_and_labelled(engine, ctx, monkeypatch):
    gear, option = glimpse_gear(engine, ctx, monkeypatch)
    out = gear.glimpse_enchant_trial("Helmet", option, clock.now() + 60)
    assert out is not option
    assert re.search(r"^\{enchant\}Gain 6% " + CHAOS + "$", out.raw, re.M)  # (5-8 at the middle)
    assert out.raw.rstrip().endswith("Corrupted")
    assert out.price == option.price  # (UNPRICED: the manager, 28 Nov)
    note = out.craft_route[-1]
    assert note.startswith(GLIMPSE_ENCHANT_ROUTE + ":") and "UNPRICED" in note and "R70-9" in note
    assert "3.1% a try" in note and "ASSUMPTION, LOW" in note and "R71-3" in note  # (25% an enchant x 1 in 8)
    assert "BOUGHT, not crafted" in note and "if it turns into another helmet, the Glimpse is lost" in note
    assert "with the enchant, score +99" in note and "score +0 " in note  # (the mocked scores: 100 / 1 / 1)
    from builder.search import legality
    from builder.search.legality import ILLEGAL

    assert not {f.rule for f in legality.checker().check(out.describe()) if f.status == ILLEGAL}
    # (one special enchant only: a helmet holding one is left as it is)
    assert gear.glimpse_enchant_trial("Helmet", out, clock.now() + 60) is out


def test_no_enchant_when_none_beats_the_item(engine, ctx, monkeypatch):
    gear, option = glimpse_gear(engine, ctx, monkeypatch)
    monkeypatch.setattr(gear, "deltas", lambda slot, texts: [(1.0, {}) for _ in texts])
    assert gear.glimpse_enchant_trial("Helmet", option, clock.now() + 60) is option


@pytest.mark.parametrize("case", ["not modifiable", "rare", "none"])
def test_the_trial_is_skipped_where_it_cannot_apply(engine, ctx, monkeypatch, case):
    gear, option = glimpse_gear(engine, ctx, monkeypatch)
    if case == "not modifiable":
        option = dataclasses.replace(option, raw=option.raw.replace("Can be modified while Corrupted\n", ""))
    elif case == "rare":
        option = dataclasses.replace(option, unique=False, rare=True)
    else:
        option = None
    assert gear.glimpse_enchant_trial("Helmet", option, clock.now() + 60) is option




def test_a_glimpse_with_the_enchant_is_priced_by_the_trade_job_and_refused_when_too_dear(engine, ctx, monkeypatch):
    gear, option = glimpse_gear(engine, ctx, monkeypatch)
    ctx.payload["corrupt_enchant_prices"] = {"glimpse|SpecialCorruptionDamageGainedAsChaos1": {
        "premium": 4.0, "enchanted": {"listed": 6, "price": 7.0}, "plain": {"listed": 40, "price": 3.0}}}
    gear.lam = 1.0  # (99 points for 4 div: kept)
    out = gear.glimpse_enchant_trial("Helmet", option, clock.now() + 60)
    assert CHAOS in out.raw and out.price == pytest.approx(option.price + 4.0)
    assert "priced at the item + 4 div" in out.craft_route[-1] and "6 listed" in out.craft_route[-1]
    gear.lam = 30.0  # (120 points of price for the Extra Chaos one; the unpriced others score 10: one of them)
    out = gear.glimpse_enchant_trial("Helmet", option, clock.now() + 60)
    assert out is not option and CHAOS not in out.raw and "UNPRICED" in out.craft_route[-1]
