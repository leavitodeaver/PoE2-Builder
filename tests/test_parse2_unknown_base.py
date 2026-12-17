"""(PARSE2, the manager 13 Dec 15:04) An item whose base PoB's loaded data doesn't hold.

PoB parses it with item.base nil and builds no mod list for it; its recalculation then fails at Classes/Item.lua 2253
("attempt to index field 'slotModList' (a nil value)", probe POE2T24324), inside OnFrame, which Launch.lua catches into
promptMsg. Before this the numbers silently stayed the last good ones: no assumption line moved them (PARSE1
POE2T24316 / 24322 / 24323). Now: equip / itemDeltas raise and leave the slot as it was; a loadXml (an imported build)
takes such an item out and names it in skippedItems; any failed recalculation raises.

The pure half checks every base the tool itself writes into an item is one PoB holds, so a search never meets it."""

from __future__ import annotations

import faulthandler
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VENDOR_BASES = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "Bases"
OVERLAY_BASES = sorted((ROOT / "data" / "pob-data-1_0").glob("game-*/Data/Bases"))


def _base_names(folder: Path) -> set[str]:
    names: set[str] = set()
    for path in folder.glob("*.lua"):
        names |= set(re.findall(r'itemBases\["([^"]+)"\]', path.read_text(encoding="utf-8")))
    return names


def _raw_base(raw: str) -> str | None:
    """The base line of a unique's raw text (name, then base: the tool_uniques / preview raws carry no Rarity line)."""
    lines = [line for line in raw.split("\n") if line.strip() and not line.startswith("Rarity:")]
    return lines[1] if len(lines) > 1 else None


@pytest.fixture(scope="module")
def pob_bases() -> dict[str, set[str]]:
    if not VENDOR_BASES.is_dir():
        pytest.skip("no vendor PoB")
    from builder import preview
    from builder.preview import traps

    b05 = _base_names(VENDOR_BASES)
    # the 1.0 engine loads the overlay on top of PoB's own data (it keeps e.g. Iron Ring, which the overlay lacks)
    b10 = b05 | (_base_names(OVERLAY_BASES[-1]) if OVERLAY_BASES else set())
    # the preview and trap installs put these into the engine's PoB data (preview/lua.py, traps.install)
    installed = {row["name"] for row in preview.base_rows()} | set(traps.TRAP_BASES)
    return {"0.5": b05 | installed, "1.0": b10 | installed}


def test_every_tool_unique_base_is_one_pob_holds(pob_bases):
    uniques = json.loads((ROOT / "builder" / "data" / "tool_uniques.json").read_text(encoding="utf-8"))["uniques"]
    missing = []
    for row in uniques:
        if row.get("raw"):
            # (TRAIN185, ITEMS25 / AUDIT104 407y) an only_1_0 row's raw IS its 1.0 text, offered under the 1.0 rules
            # only: PoB's 1.0 bases (with the overlay) are the ones it must hold; without them the search skips it
            rules = "1.0" if row.get("only_1_0") else "0.5"
            for base in {row.get("base"), _raw_base(row["raw"])} - {None}:
                if base not in pob_bases[rules]:
                    missing.append((row["name"], "raw", base))
        if row.get("raw_1_0") and OVERLAY_BASES:
            for base in {row.get("base"), _raw_base(row["raw_1_0"])} - {None}:
                if base not in pob_bases["1.0"]:
                    missing.append((row["name"], "raw_1_0", base))
    assert not missing, f"tool uniques on a base PoB lacks (equip would raise): {missing}"


def test_every_preview_unique_base_is_one_pob_holds(pob_bases):
    from builder import preview

    known = pob_bases["0.5"] | pob_bases["1.0"]
    missing = [(row["name"], row["base"]) for row in preview.unique_rows()
               if row.get("base") and row["base"] not in known]
    assert not missing, f"preview uniques on a base neither PoB data nor the preview's bases hold: {missing}"


def test_every_rare_base_the_search_offers_is_one_pob_holds(pob_bases):
    """GameData.bases (PoB's own dump, plus the preview / trap bases) is what rare candidates are written on."""
    from builder.data import GameData

    try:
        data = GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob import data10

    known = pob_bases["1.0" if data10.active() else "0.5"]
    missing = sorted({b["name"] for b in data.bases} - known)
    assert not missing, f"bases the search can write that PoB lacks: {missing[:20]}"


def test_skipped_item_notes_name_slot_and_reason():
    from builder.search.import10 import skipped_item_notes

    assert skipped_item_notes({"className": "Witch"}) == []
    assert skipped_item_notes(None) == []
    note = skipped_item_notes({"skippedItems": [{"slot": "Ring 2", "why": "loadXml Ring 2: unknown base 'X'"}]})
    assert note == ["left out the Ring 2 item: loadXml Ring 2: unknown base 'X' (the build is scored without it)"]


# Real PoB -------------------------------------------------------------------------------------------------------------

LIFE = [{"kind": "Line", "line": "+1 to maximum Life", "scale": 500.0}]
MADE_UP = "Rarity: Rare\nProbe Ring\nNot A Real Ring\n+10 to maximum Life\n"
REAL = "Rarity: Rare\nProbe Ring\nIron Ring\n+10 to maximum Life\n"


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    eng = PobEngine()
    yield eng
    eng.close()
    if enabled:
        faulthandler.enable()


def _spark(engine):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    engine.call("setAssumptions", mods=[], fields=[])


def _life(engine) -> float:
    return engine.call("stats", fields=["Life"])["Life"]


def test_equip_refuses_an_unknown_base_and_keeps_the_old_item(engine):
    from builder.pob.engine import PobError

    _spark(engine)
    engine.call("equip", slot="Ring 2", raw=REAL, fields=[])
    with_real = _life(engine)
    with pytest.raises(PobError, match=r"unknown base 'Not A Real Ring' \(item 'Probe Ring'\)"):
        engine.call("equip", slot="Ring 2", raw=MADE_UP, fields=[])
    assert engine.call("equipped")["slots"].get("Ring 2", "").find("Iron Ring") >= 0
    # the assumptions still reach the numbers (before: frozen)
    engine.call("setAssumptions", mods=LIFE, fields=[])
    assert _life(engine) > with_real + 400  # (+500 base, scaled by the build's increased Life)
    engine.call("setAssumptions", mods=[], fields=[])
    with pytest.raises(PobError, match="unknown base"):
        engine.call("itemDeltas", cases=[{"slot": "Ring 2", "raw": MADE_UP}], fields=["Life"])


def test_an_imported_build_leaves_out_an_unknown_base_and_scores(engine):
    _spark(engine)
    engine.call("equip", slot="Ring 2", raw=REAL, fields=[])
    xml = engine.call("exportXml")
    xml = xml if isinstance(xml, str) else xml["xml"]
    bad = xml.replace("Iron Ring", "Not A Real Ring")
    assert bad != xml
    loaded = engine.call("loadXml", xml=bad)
    assert [row["slot"] for row in loaded.get("skippedItems") or []] == ["Ring 2"]
    assert "unknown base 'Not A Real Ring'" in loaded["skippedItems"][0]["why"]
    base = _life(engine)
    engine.call("setAssumptions", mods=LIFE, fields=[])
    assert _life(engine) > base + 400
    engine.call("setAssumptions", mods=[], fields=[])
    # a good build loads after it (no error kept from the bad one)
    assert not engine.call("loadXml", xml=xml).get("skippedItems")


# The 1.0 bow implicit "Repeatable Attacks have N% chance to Repeat an additional time" (PARSE2, models.lioneye_model)

CHANCE = "Repeatable Attacks have 25% chance to Repeat an additional time"
LIONEYE = "Repeatable Attacks with this Bow Repeat +2 times if no enemies are in your Presence"


def test_a_chance_to_repeat_adds_its_average_repeats_to_a_repeatable_attack():
    import pytest as _pt
    from builder.search import models
    from builder.search.models import Skill

    main = Skill("Lightning Arrow", group=1, attack=True, repeatable_attack=True)
    mods, notes = models.lioneye_model([CHANCE], {"PresenceRadius": 40}, main, 1.0, True)  # (inside the Presence)
    by = {m["name"]: m for m in mods}
    assert "RepeatCount" not in by  # (a fractional count isn't given to PoB)
    assert by["DPS"]["value"] == _pt.approx(25.0)
    assert by["Speed"]["value"] == _pt.approx(100 * (1 / 1.0125 - 1), abs=1e-3)
    assert notes[-1]["value"] == f"x{1.25 / 1.0125:.3f}"
    # two lines sum; at most 100%
    assert models.repeat_chance([CHANCE, CHANCE.replace("25", "20")]) == _pt.approx(0.45)
    assert models.repeat_chance([CHANCE.replace("25", "80")] * 2) == 1.0
    # not an attack that can Repeat: nothing, with a note
    spell = Skill("Spark", group=1, spell=True, repeatable_attack=True)
    assert models.lioneye_model([CHANCE], {}, spell, 1.0, False)[0] == []
    assert models.lioneye_model([CHANCE], {}, Skill("Lightning Arrow", group=1, attack=True), 1.0, True)[0] == []
    trig = Skill("Lightning Arrow", group=1, attack=True, repeatable_attack=True, triggered=True)
    assert models.lioneye_model([CHANCE], {}, trig, 1.0, True)[0] == []


def test_the_chance_adds_to_lioneyes_repeats_in_one_factor():
    """+2 (out of the Presence) and 25%: x(1 + 2.25) / (1 + 0.05 x 2.25), not the two factors multiplied."""
    import pytest as _pt
    from builder.search import models
    from builder.search.models import Skill

    main = Skill("Lightning Arrow", group=1, attack=True, repeatable_attack=True)
    mods, _ = models.lioneye_model([LIONEYE, CHANCE], {"PresenceRadius": 40}, main, 5.0, True)
    by = {m["name"]: m for m in mods}
    assert by["RepeatCount"]["value"] == 2
    assert by["DPS"]["value"] == _pt.approx(225.0)
    assert by["Speed"]["value"] == _pt.approx(100 * (1 / 1.1125 - 1), abs=1e-3)
    # inside the Presence: only the chance
    mods, _ = models.lioneye_model([LIONEYE, CHANCE], {"PresenceRadius": 60}, main, 5.0, True)
    assert {m["name"]: m["value"] for m in mods}["DPS"] == _pt.approx(25.0)


def test_barrage_adds_the_chance_to_repeat_to_its_own_repeats():
    """AUDIT93 A67-297: Barrage's 2 Repeats + a 25% chance to Repeat once more = 3.25 hits on the empowered use, not
    3 x 1.25 = 3.75. Pinned with no cast and no cooldown (every use empowered) and no less damage: the two DPS MOREs
    (lioneye_model's on every use, barrage_model's over it) multiply to 3.25 hits in the use's 1 + 5% x 2.25 time."""
    import pytest as _pt
    from builder.search import models
    from builder.search.models import Skill

    main = Skill("Lightning Arrow", group=1, attack=True, repeatable_attack=True)
    lion, _ = models.lioneye_model([CHANCE], {"PresenceRadius": 40}, main, 1.0, True)
    added = models.repeats_added(lion)
    assert added == _pt.approx(0.25)
    alone = 1.25 / 1.0125  # (lioneye_model's own factor on every use)
    factor, _, how = models.barrage_model(1.0, 2.0, 0.0, 0.0, recovery=1e9, cast=0.0, added=added)
    assert factor * alone == _pt.approx(3.25 / (1 + 0.05 * 2.25))  # (3.25 hits a use, per its time)
    assert factor * alone != _pt.approx(3.75 / (1 + 0.05 * 2.25))  # (the old multiplied reading)
    assert "added, not multiplied" in how
    # without the chance: as before (3 hits in 1.1 the time)
    assert models.barrage_model(1.0, 2.0, 0.0, 0.0, recovery=1e9, cast=0.0)[0] == _pt.approx(3 / 1.1)
    # Lioneye's +2 out of the Presence adds the same way: 2 + 2 + 0.25 Repeats on the empowered use
    lion, _ = models.lioneye_model([LIONEYE, CHANCE], {"PresenceRadius": 40}, main, 5.0, True)
    added = models.repeats_added(lion)
    assert added == _pt.approx(2.25)
    factor = models.barrage_model(1.0, 2.0, 0.0, 0.0, recovery=1e9, cast=0.0, added=added)[0]
    assert factor * (3.25 / 1.1125) == _pt.approx(5.25 / (1 + 0.05 * 4.25))
    # a real cycle (2 s + 410% cooldown, 0.7 s cast; no less damage: at 50% less Barrage is a net loss here, x1):
    # the normal uses keep the chance's x1.25 in their 1.0125 time
    t = 1 / 1.5
    longer, plain = t * (1 + 0.05 * 2.25), t * 1.0125
    cooldown = 2 + 4.1 * t
    normal = (cooldown - 0.7 - longer) / plain
    want = t * (3.25 + normal * 1.25) / cooldown
    factor = models.barrage_model(1.5, 2.0, 0.0, 410.0, added=0.25)[0]
    assert factor * alone == _pt.approx(want)
    assert models.repeats_added([]) == 0.0


# A failed recalculation is THAT CANDIDATE failing (PARSE2; the manager 13 Dec 16:37) ----------------------------------

def _stub_build(error_text: str):
    from builder.pob.engine import PobError
    from builder.search.state import Build

    build = object.__new__(Build)
    build._stonefist = None

    def dispatch(method, kwargs):
        raise PobError(f"{method}: {error_text}")

    build._dispatch = dispatch
    return build


def test_a_failed_recalculation_scores_the_change_as_invalid_and_is_counted():
    from builder.pob.engine import PobError
    from builder.search.state import recalc_failed_row

    msg = ("bridge.lua:6420: PoB's recalculation failed (its numbers stayed the last good ones): ^1Error:\n\n^0In "
           "'OnFrame': Classes/Item.lua:2253: attempt to index field 'slotModList' (a nil value)\n^8v0.23.1")
    build = _stub_build(msg)
    answer = build.call("setConfig", fields=["FullDPS", "Life"])
    assert answer["stats"] == {"FullDPS": 0.0, "Life": 0.0} and "Item.lua:2253" in answer["recalcFailed"]
    build.call("setConfig", fields=["FullDPS"])
    assert build.recalc_failed == {"setConfig: In 'OnFrame': Classes/Item.lua:2253: attempt to index field "
                                   "'slotModList' (a nil value)": 2}
    assert build.call("setGroup", index=3, fields=[])["group"] == 3
    with pytest.raises(PobError):  # (a load, or a new group: no stand-in answer; still counted)
        build.call("loadXml", xml="<x/>")
    with pytest.raises(PobError):
        build.call("setGroup", index=None, fields=[])
    assert sum(build.recalc_failed.values()) == 5
    row = recalc_failed_row(build.recalc_failed)
    assert row.startswith("PoB's calculation failed on 5 tried changes; each was scored as invalid and left out (")
    assert recalc_failed_row({}) is None
    # any other engine error is raised as before
    with pytest.raises(PobError):
        _stub_build("unknown passive node 7").call("setConfig", fields=[])


FAIL_HOOK = """
if PARSE2_FAIL_WRAPPED ~= build.calcsTab then
	PARSE2_FAIL_WRAPPED = build.calcsTab  -- (per build: newBuild makes a new tab)
	local tab = build.calcsTab
	local real = tab.BuildOutput
	tab.BuildOutput = function(self, ...)
		if PARSE2_FAIL then error("forced by the test") end
		return real(self, ...)
	end
end
"""


def test_a_failed_recalculation_on_equip_puts_the_old_item_back(engine):
    from builder.pob.engine import PobError

    _spark(engine)
    engine.call("equip", slot="Ring 2", raw=REAL, fields=[])
    before = _life(engine)
    engine.lua.run(FAIL_HOOK, "parse2_fail_hook")
    engine.lua.run("PARSE2_FAIL = true", "parse2_fail_on")
    try:
        with pytest.raises(PobError, match="(?s)PoB's recalculation failed.*forced by the test"):
            engine.call("equip", slot="Ring 2", raw=REAL.replace("+10 to maximum Life", "+500 to maximum Life"),
                        fields=[])
    finally:
        engine.lua.run("PARSE2_FAIL = nil", "parse2_fail_off")
    assert "+10 to maximum Life" in engine.call("equipped")["slots"]["Ring 2"]
    engine.call("setAssumptions", mods=[], fields=[])
    assert _life(engine) == pytest.approx(before)


def test_after_a_failed_change_no_read_answers_the_old_numbers(engine):
    """AUDIT93 A67-300: a failed recalculation after a change other than an equip (here setLevel) leaves the change in
    PoB; a read (stats, no recalculation) answered the last good build's numbers for it. Now every read is refused
    with the recalculation error until a recalculation succeeds; then it reads the changed build's own numbers."""
    from builder.pob.engine import PobError

    _spark(engine)
    at90 = _life(engine)
    engine.call("setLevel", level=40)
    at40 = _life(engine)
    engine.call("setLevel", level=90)
    assert at40 < at90 and _life(engine) == pytest.approx(at90)
    engine.lua.run(FAIL_HOOK, "parse2_fail_hook")
    engine.lua.run("PARSE2_FAIL = true", "parse2_fail_on")
    try:
        with pytest.raises(PobError, match="(?s)PoB's recalculation failed.*forced by the test"):
            engine.call("setLevel", level=40)
        for _ in range(2):  # (the old numbers were at90: refused, every time)
            with pytest.raises(PobError, match="(?s)PoB's recalculation failed.*none has worked since"):
                _life(engine)
        with pytest.raises(PobError, match="none has worked since"):
            engine.call("outputAll")
        assert engine.call("rules10")  # (a data-only method still answers)
    finally:
        engine.lua.run("PARSE2_FAIL = nil", "parse2_fail_off")
    assert _life(engine) == pytest.approx(at40)  # (the next call's retry succeeds: the changed build's own numbers)
    engine.call("setLevel", level=90)
    assert _life(engine) == pytest.approx(at90)


def test_a_refused_read_answers_empty_not_a_key_error():
    """A67-300: Build.call's stand-in for a refused read (RecalcFailedAnswer): the reader's own keys read empty."""
    from builder.search.state import RecalcFailedAnswer

    build = _stub_build("PoB's recalculation failed (an earlier change's rebuild failed and none has worked since, so "
                        "this answer would be the last good build's numbers): In 'OnFrame': forced")
    answer = build.call("activeSkills", levelStats=["x"])
    assert isinstance(answer, RecalcFailedAnswer)
    assert list(answer["skills"]) == [] and answer.get("Life") is None and answer["rates"]["x"] == {}
    assert build.call("stats", fields=["Life"])["stats"] == {"Life": 0.0}
    assert build.recalc_failed == {"activeSkills: In 'OnFrame': forced": 1, "stats: In 'OnFrame': forced": 1}


# "N% chance to double Projectiles of Merging Skills" (PARSE2; the 1.0 crossbow implicit) ---------------------------

MERGING = "20% chance to double Projectiles of Merging Skills"


def test_merging_double_raises_each_merging_skills_projectile_count():
    import pytest as _pt
    from builder.search import models

    mods, notes = models.merging_double_model(
        [MERGING, "Adds 1 to 2 Fire Damage"],
        [("Incendiary Shot", {"Attack", "Merging"}), ("Explosive Shot", {"Attack"}), ("Incendiary Shot", {"Merging"}),
         ("Shockburst Shards", set())])  # (the name list stands in where the types lack it)
    assert len(mods) == 2  # (one per Merging skill; Explosive Shot isn't one)
    assert all(m["name"] == "ProjectileCount" and m["type"] == "MORE" and m["value"] == _pt.approx(20.0) for m in mods)
    assert notes[0]["value"] == "x1.20 projectiles"
    assert "Incendiary Shot, Shockburst Shards" in notes[0]["basis"]
    # summed, at most doubled
    mods, _ = models.merging_double_model([MERGING, MERGING.replace("20", "25")], [("Permafrost Bolts", {"Merging"})])
    assert mods[0]["value"] == _pt.approx(45.0)
    mods, _ = models.merging_double_model([MERGING.replace("20", "70")] * 2, [("Permafrost Bolts", {"Merging"})])
    assert mods[0]["value"] == _pt.approx(100.0)
    # no Merging skill: nothing, said
    mods, notes = models.merging_double_model([MERGING], [("Explosive Shot", {"Attack"})])
    assert mods == [] and notes[0]["value"] == "+0"
    assert models.merging_double_model(["Adds 1 to 2 Fire Damage"], [("Incendiary Shot", {"Merging"})]) == ([], [])


def test_the_merging_skills_list_matches_the_1_0_data():
    """MERGING_SKILLS is the 1.0 ActiveSkills rows typed Merging (319), where that export is on this PC."""
    from pathlib import Path as _P
    from builder.search import models

    tables = _P(__file__).resolve().parents[1] / "data" / "game-27340507" / "tables"
    if not (tables / "ActiveSkills.json").is_file():
        pytest.skip("no 1.0 game export here")
    rows = json.loads((tables / "ActiveSkills.json").read_text(encoding="utf-8"))
    typed = {r["DisplayedName"] for r in rows if 319 in (r.get("ActiveSkillTypes") or [])}
    assert typed == set(models.MERGING_SKILLS)


# The 1.0 chain-chance lines' stand-ins (PARSE2; real PoB POE2T24339: ChainMax 2 -> 2.3 / 3 / 2.45 on Lightning Arrow) --

# The bow / Alloy line belongs to ITEMS14's entry (it sorts first; items10.IMPLICIT_LEDGER_10 writes its stand-in after a
# base implicit by that id); PARSE2's twin is retired (PARSE3). ITEMS14's "Attacks have ..." is ChainChance with the
# Attack flag (POE2T26015: ChainMax 0 -> 0.3 on bow skills).
@pytest.mark.parametrize("line, entry_id, stand", [
    ("Projectile Attacks have 30% chance to Chain", "items14-projectile-attacks-chain",
     "Attacks have 30% chance to Chain an additional time"),
    ("Projectile Attacks have (25-35)% chance to Chain", "items14-projectile-attacks-chain",
     "Attacks have (25-35)% chance to Chain an additional time"),
    ("Projectile Attacks Chain an additional time", "parse2-local-attack-chain-always",
     "Projectile Attack Skills have 100% chance to chain an additional time"),
    ("Projectiles have 45% additional chance to Chain", "parse2-additional-chain-chance",
     "Projectiles have 45% chance to chain an additional time"),
])
def test_chain_chance_lines_become_pobs_chain_chance(line, entry_id, stand):
    from builder import ledger

    entry, out = ledger.translate(line)
    assert entry is not None and entry.id == entry_id and out == [stand]


def test_no_active_parse_entry_is_shadowed_by_an_earlier_one():
    """Each active parse1- / parse2- / parse3- pob_gap entry is the FIRST match for its own example line (an entry
    another file's entry sorts ahead of never runs: PARSE2's bow chain entry did so silently)."""
    from builder import ledger

    examples = {
        "parse1-local-cold-pen-vs-frozen": "Hits with this Weapon Penetrate 50% Cold Resistance against Frozen Enemies",
        "parse2-local-attack-chain-always": "Projectile Attacks Chain an additional time",
        "parse2-additional-chain-chance": "Projectiles have 45% additional chance to Chain",
    }
    for want, line in examples.items():
        got = ledger.translate(line)
        assert got is not None and got[0].id == want, (want, got and got[0].id)


# The shotgun skills read from the PoB data in use (PARSE2; the manager 13 Dec 17:45: 1.0's Shockburst Shards) -------

def test_the_shotgun_skills_come_from_the_data_in_use(monkeypatch):
    from builder.search import models

    monkeypatch.setenv("POE2_POB_DATA_DIR", "off")
    table = models.shotgun_table()  # (the vendored 0.5 PoB)
    assert set(table) == {"Incendiary Shot", "Fragmentation Rounds", "Permafrost Bolts", "Galvanic Shards"}
    assert table["Galvanic Shards"] == (14.0, ("Projectile",))
    overlay = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27353744"
    if not (overlay / "Data" / "Skills" / "act_str.lua").is_file():
        pytest.skip("no 1.0 overlay here")
    monkeypatch.setenv("POE2_POB_DATA", "1.0")
    monkeypatch.setenv("POE2_POB_DATA_DIR", str(overlay))
    table = models.shotgun_table()
    assert set(table) == {"Incendiary Shot", "Fragmentation Rounds", "Permafrost Bolts", "Shockburst Shards"}
    assert table["Shockburst Shards"] == (14.0, ("Projectile",))
    assert "Shockburst Shards" in models.SHOTGUN_SKILLS and models.SHOTGUN_SPREAD_SD.get("Shockburst Shards") == 14.0
    assert "Galvanic Shards" in models.SHOTGUN_SKILLS  # (the 0.5 name kept)
    assert not {"Ice Fragments", "Ethereal Knives"} & set(models.SHOTGUN_SKILLS)  # (SHOTGUN_NOT_COUNTED)
    from builder.ledger import gem_stat_entries

    entry = next(e for e in gem_stat_entries() if e.raw["id"] == "gem-shotgun-fragments-merge")
    assert "Shockburst Shards" in models._skill_names(entry)
    assert models._entry_stat_sets(entry)["Shockburst Shards"] == ["Projectile"]


def test_the_1_0_name_sweep_fixes():
    """PARSE2's 1.0 name sweep (13 Dec): 1.0 names a 0.5-keyed list missed."""
    from builder.search import conditions, models

    assert "Galvanic Rounds" in models.SEQUENCE_SKILLS and "Shockburst Rounds" in models.SEQUENCE_SKILLS
    assert "Galvanic Rounds" in models.CROSSBOW_SEQUENCE_RATIO
    assert "Galvanic Rounds" in models.ROD_BEAM_MAKERS and "Shockburst Shards" not in models.ROD_BEAM_MAKERS
    assert "Armour Break" in conditions.BREAK_ENDURANCE_10
    assert models._shotgun_skill_files.__wrapped__ is not None  # (cached reader)


def test_a_ledger_skill_list_reaches_the_renamed_1_0_skill():
    """The ledger's skill lists match each listed name's other-patch twin (renames10.names), never a behaviour-changed
    rename's (the crossbow pair stays apart)."""
    from types import SimpleNamespace

    from builder.search import models

    names = models._skill_names(SimpleNamespace(raw={"skill": ["Spiraling Conspiracy", "Shockburst Rounds"]}))
    assert "Spiralling Conspiracy" in names  # (a name-only rename)
    assert "Galvanic Rounds" not in names  # (behaviour: changed)
