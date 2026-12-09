"""COV81 (9 Dec 2026) through a real PoB engine: Blueflame Bracers' 1.0 Cold-to-Ignite stand-in (coverage.
preview_unique_gaps) and the group-tagged minion Speed mod Tecrod's Revenge's undying share adds (cov81.tecrod_undying_mods).
Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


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


def _search(engine, main: str):
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    ctx = Context(payload)
    skeleton = enumerate_skeletons(ctx, [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return ctx, search


def test_blueflame_bracers_1_0_cold_hits_ignite(engine, monkeypatch):
    """Under the 1.0 rules the search's Blueflame Bracers carry their 1.0 text; corrected_raw adds "Your Cold Damage can
    Ignite" for the line PoB ignores, and a Cold-hit main skill's Ignite rises with it."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx, search = _search(engine, "Ice Nova")
    blue = next(u for u in ctx.data.uniques if u["name"] == "Blueflame Bracers")
    line = "Cold Damage from Hits also Contributes to Flammability and Ignite Magnitudes"
    assert line in blue["raw"]
    corrected = ctx.corrected_raw(blue["name"], blue["raw"])
    assert "Your Cold Damage can Ignite" in corrected.split("\n")
    build = search.build
    fields = ["IgniteDPS", "TotalDPS", "FullDPS"]
    build.call("equip", slot="Gloves", raw=blue["raw"], fields=[])
    before = build.call("stats", fields=fields)
    build.call("equip", slot="Gloves", raw=corrected, fields=[])
    after = build.call("stats", fields=fields)
    print("PROBE blueflame", before, after, flush=True)
    assert after.get("IgniteDPS", 0) > before.get("IgniteDPS", 0)  # (POE2T17400: 0 -> 0.0135 on this bare skeleton)


def test_group_tagged_minion_speed_raises_the_minion_main(engine):
    """The mod form cov81.tecrod_undying_mods gives (a MinionModifier Speed INC on one socket group's minions) moves
    that group's minion DPS; tagged to another group, nothing."""
    _, search = _search(engine, "Skeletal Brute")
    build = search.build
    group = next(x for x in build.groups() if any(y["name"].startswith("Skeletal Brute") for y in x["gems"]))
    base = list(search.assumptions.mods or [])
    build.call("setAssumptions", mods=base, fields=[])
    before = build.call("stats", fields=["Minion.TotalDPS"]).get("Minion.TotalDPS", 0)
    mod = models.raw_mod("Speed", "INC", 50, tag="COV81TecrodUndying", minion=True)
    build.call("setAssumptions", mods=base + [{**mod, "group": group["index"]}], fields=[])
    after = build.call("stats", fields=["Minion.TotalDPS"]).get("Minion.TotalDPS", 0)
    build.call("setAssumptions", mods=base + [{**mod, "group": group["index"] + 50}], fields=[])
    other = build.call("stats", fields=["Minion.TotalDPS"]).get("Minion.TotalDPS", 0)
    print("PROBE tecrod", before, after, other, flush=True)
    assert before > 0 and after > before * 1.2
    assert other == pytest.approx(before, rel=1e-6)
