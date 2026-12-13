"""GEM59 (the manager 1 Dec 21:33): uniques whose current version PoB's vendored text lacks are replaced by
builder/data/tool_uniques.json's "replaces" entries (Nightfall's Glacial Fortress and Soaring Midnight first). The
catch-up test fails once PoB's own export carries the current version: then drop the entry."""
from __future__ import annotations

import json
import re

import pytest

from builder.data import GameData, tool_uniques, tool_uniques_for_rules

REPLACED = {"Nightfall", "Nebuloch", "Hateforge", "Prism Guardian", "Voll's Protector", "Bones of Ullr",
            "Empire's Grasp", "Gloomform",  # (COV75: 1.0 texts, raw_1_0)
            "Rondel of Fragility", "Seed of Cataclysm", "Tangletongue", "The Ordained", "Rathpith Globe",
            "Carnage Heart",  # (COV75 row 122: 1.0 cuts to damage lines; Idle Hands, Nightscale, Powertread: ITEMS1's)
            "Candlemaker", "Tidebreaker", "Edyrn's Tusks", "Guiding Palm of the Eye", "Guiding Palm of the Heart",
            "Guiding Palm of the Mind", "Sacred Flame", "Palm of the Dreamer", "Ryslatha's Coil", "Venopuncture",
            "Glowswarm", "Revered Resin", "Bristleboar",  # (COV75 row 122 batch B)
            "Apron of Emiran", "Beetlebite", "Forgotten Warden", "Hinekora's Sight", "Icetomb", "Quatl's Molt",
            "Radiant Grief", "Surefooted Sigil", "Trampletoe", "Windscream", "Ab Aeterno", "Arakaali's Gift",
            "Corona of the Red Sun", "Decree of Loyalty", "Doryani's Prototype", "Enfolding Dawn", "Ezomyte Peak",
            "Foxshade", "Headhunter", "Irongrasp", "Killjoy", "Meginord's Girdle", "Midnight Braid", "Myris Uxor",
            "Redemption", "Runeseeker's Call", "The Brass Dome", "The Sentry",  # (COV75 row 122 batch C)
            "The Knight-errant", "Immaculate Adherence", "Zerphi's Serape", "Belly of the Beast", "Keeper of the Arc",
            "Dustbloom", "The Infinite Pursuit", "Olroth's Resolve", "Briskwrap", "Splinter of Lorrata",
            "Byrnabas", "The Adorned",
            "Legionstride", "Redflare Conduit", "The Unborn Lich",
            "Birth of Fury", "Thunderstep", "Blackflame", "Doedre's Tenure",
            # (ITEMS2, 10 Dec: RESEARCH106's reworked / rebalanced uniques, 1.0 PREVIEW texts)
            "The Pandemonius", "Blood Price", "Xoph's Blood", "Icefang Orbit", "Umbilicus Immortalis",
            "The Everlasting Gaze", "Stone of Lazhwar", "Keelhaul", "Coward's Legacy", "The Taming", "Igniferis",
            "Alpha's Howl"}  # (COV75: Blackflame / Doedre AUDIT66 A66-33, MECH147; MECHAB1's FOR COV75)  # (COV75 row 122 batch D: AUDIT66 A66-5 / 29, MECHCB1, A66-17(d), RESEARCH101 R101-2 / 22)


def pob_export() -> dict[str, str]:
    """PoB's own unique texts by name (the dump GameData reads, before tool_uniques).
    (RECHECK3E, 11 Dec) data_dir(), not the newest-named pob-*: that was a 1.0-overlay dump (pob-<commit>-d10-<stamp>,
    sorted after pob-<commit>) while no overlay was current (data/pob-data-1_0/current.txt.held), so Rondel of Fragility
    read as "caught up" though every run still read PoB 0.5's text: retiring it then would offer 0.5's (30-50)% Damage
    under the 1.0 rules (an OVERCOUNT)."""
    from builder.data import data_dir

    path = data_dir() / "uniques.json"
    if not path.is_file():
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    return {u["name"]: u["raw"] for u in json.loads(path.read_text(encoding="utf-8"))["uniques"]}


def lines(raw: str) -> set[str]:
    return {re.sub(r"\{[^}]*\}", "", line).strip() for line in raw.splitlines() if line.strip()}


def test_the_replacing_entries_win_over_pobs_copies():
    try:
        data = GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    newer = {e["name"]: e for e in tool_uniques_for_rules() if e.get("replaces")}  # (COV75: the 1.0 text under rules10)
    from builder.pob import data10

    retired = {e["name"] for e in tool_uniques() if e.get("retire_with_overlay")} if data10.active() else set()
    assert set(newer) == REPLACED - retired  # (PBEXPORT6: over the 1.0 overlay a retired entry is PoB's own copy)
    by_name = {}
    for u in data.uniques:
        by_name.setdefault(u["name"], []).append(u)
    from builder.search.items10 import unique_10  # (TRAIN 171: ITEMS1's 1.0 base-implicit swaps reach a unique too)
    from builder.search.unique_lines10 import unique_lines_10  # (ITEMS9: the notes' grants / lines, after unique_10)

    for name, entry in newer.items():
        ours = unique_lines_10(unique_10({key: entry[key] for key in ("base", "key", "name", "raw", "type")}))["raw"]
        assert [u["raw"] for u in by_name[name]] == [ours], name  # (one copy: ours, after unique_10)
        assert len(entry["sources"]) >= 2 and entry["sources"][0].startswith("game files")
    assert by_name["Nightfall"][0]["base"] == "Glacial Fortress"
    assert "Grants Skill: Level (1-20) Soaring Midnight" in by_name["Nightfall"][0]["raw"]
    assert by_name["Nebuloch"][0]["base"] == "Execratus Hammer"


def test_pob_has_not_caught_up_yet():
    """Fails once PoB's export holds the current version (its stale text gone, or every line of ours in it): PoB caught
    up, so remove that entry from tool_uniques.json."""
    from builder.pob import data10

    pob = pob_export()
    for entry in (e for e in tool_uniques() if e.get("replaces")):
        theirs = pob.get(entry["name"])
        assert theirs is not None, f"{entry['name']}: PoB dropped it; check the entry"
        if entry.get("retire_with_overlay") and data10.active():
            # (PBEXPORT6) retired over the 1.0 overlay because PoB's 1.0 export carries every line of its 1.0 text
            missing = {line for line in lines(entry["raw_1_0"]) if line not in lines(theirs)}
            assert not missing, f"{entry['name']}: retired over the overlay, but PoB's copy lacks {sorted(missing)}"
        elif entry["stale"]:
            assert any(s in theirs for s in entry["stale"]), f"{entry['name']}: PoB caught up (stale text gone)"
        else:
            ours = entry.get("raw_1_0") or entry["raw"]  # (COV75: a 1.0 text is caught up once PoB carries its lines)
            missing = {line for line in lines(ours) if line not in lines(theirs)}
            assert missing, f"{entry['name']}: PoB caught up (it now carries every line of ours)"


def test_soaring_midnight_is_offered_as_nightfalls_skill():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.skeletons import skill_problems

    try:
        ctx = Context(make_payload(BuildRequest(main_skill="Soaring Midnight")))
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    assert ("unique", "Nightfall", None) in ctx.granted_by.get("Soaring Midnight", [])
    assert not [p for p in skill_problems(ctx, "Soaring Midnight") if "no passive or unique grants it" in p]
