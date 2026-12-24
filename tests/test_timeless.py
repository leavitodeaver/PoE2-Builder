"""Timeless jewels (TIMELESS1): the game-table data, the expected conquered notable, and the bridge's replacement of
the conquered notables PoB keeps with their original stats (research timeless-jewels-t1.md)."""

from __future__ import annotations

import faulthandler
import os
import json

import pytest

from builder import ROOT
from builder.search import timeless

REFERENCE = ROOT / "benchmarks" / "reference"


# The data (no PoB) ----------------------------------------------------------------------------------------------

def test_the_two_jewels_and_their_notables_come_from_the_game_tables():
    tragedy, hate = timeless.jewel(6), timeless.jewel(7)
    assert (tragedy["name"], tragedy["conqueror"], tragedy["seed"]) == ("Heroic Tragedy", "kalguur", [100, 8000])
    assert (hate["name"], hate["conqueror"], hate["seed"]) == ("Undying Hate", "abyss", [79, 30977])  # not PoB's 100-8000
    assert len(tragedy["notables"]) == 37 and len(hate["notables"]) == 30
    assert tragedy["notable_replacement_weight"] == hate["notable_replacement_weight"] == 100  # always replaced
    # the keystone follows the conqueror (patch 0.2.0: Olroth = Knightly Tenets, Medved = Circular Teachings, Vorana =
    # Black Scythe Training; PoB's conquerorList ids 1-3)
    assert [tragedy["keystones"][i]["name"] for i in "123"] == ["Black Scythe Training", "Circular Teachings",
                                                                 "Knightly Tenets"]
    assert len(hate["keystones"]) == 5
    assert [s["id"] for s in hate["small"]] == ["abyss_small_tribute"]
    assert [s["id"] for s in hate["attribute_additions"]] == ["abyss_attribute_tribute"]
    assert not tragedy["small"] and not tragedy["attribute_additions"]


def test_a_conquered_notable_is_a_known_lottery():
    for version, count, total in ((6, 37, 21250), (7, 29, 2900)):
        odds = timeless.notable_odds(version)
        assert len(odds) == count  # Undying Hate's Buried Animosity has weight 0: never drawn
        assert sum(o.chance for o in odds) == pytest.approx(1.0)
        weights = {n["id"]: n["weight"] for n in timeless.jewel(version)["notables"]}
        assert sum(weights.values()) == total
    scorched = next(o for o in timeless.notable_odds(6) if o.name == "Scorched Earth")
    assert scorched.chance == pytest.approx(1000 / 21250) and scorched.stats == {"fire_damage_+%": 40, "base_intelligence": 15}
    expected = timeless.expected_stats(6)
    assert expected["fire_damage_+%"] == pytest.approx(40 * 1000 / 21250)  # only Scorched Earth carries it
    assert expected["melee_damage_+%"] == pytest.approx(40 * 500 / 21250)


def _tables_in_force():
    """(MECHR24, FIXUP9) The export the rules in force read: 1.0, the overlay's game build (data/game-<build>/tables);
    0.5, the newest data/timeless-*/tables (TIMELESS1's 0.5 export). None: not in this checkout."""
    from builder import rules10
    from builder.pob import data10

    if rules10.on():
        build = data10.manifest().get("game_build")
        folder = ROOT / "data" / f"game-{build}" / "tables"
        return folder if build and (folder / "AlternatePassiveSkills.json").exists() else None
    found = sorted((ROOT / "data").glob("timeless-*/tables/AlternatePassiveSkills.json"))
    return found[-1].parent if found else None


def test_the_data_file_matches_the_exported_game_tables():
    folder = _tables_in_force()
    if folder is None:
        pytest.skip("no exported timeless tables for the rules in force in this checkout (python -m builder.data.gamefiles)")
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_timeless", ROOT / "tools" / "build_timeless.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    built = module.build(folder)  # also checks PoB's legion values against the game's
    saved = timeless.data()
    assert built["jewels"] == saved["jewels"]
    assert built["historic_additions"] == saved["historic_additions"]
    assert built["historic_overrides"] == saved["historic_overrides"]


def test_the_historic_override_notables_carry_the_games_lines():
    # (TIMELESS2, A42-3) PoB has no data for them: their stats and English lines come from the game's files
    rows = {o["name"]: o for o in timeless.data()["historic_overrides"]}
    assert len(rows) == 25
    assert rows["Grand Tribute"]["stats"] == {"remnant_pickup_range_+%_if_you_have_at_least_100_tribute": 80}
    assert rows["Grand Tribute"]["lines"] == ["Remnants can be collected from 80% further away if you have at least 100 "
                                              "Tribute"]
    assert rows["Twice Bled"]["lines"] == ["20% of Physical Damage prevented Recouped as Life if you have at least 100 "
                                           "Tribute"]
    assert rows["Kingslayer"]["lines"] == ["50% increased Damage with Hits against Rare and Unique Enemies if you have at "
                                           "least 100 Tribute"]
    assert rows["Uncompromising Efficacy"]["lines"] == ["+1 to Maximum Power Charges if you have at least 100 Tribute"]
    assert rows["Toll of Agony"]["lines"][0] == "5% of Thorns Damage Leeched as Life if you have at least 100 Tribute"
    assert rows["Stratified Wards"]["lines"][1] == "Charms gain 1 charges per Second if you have at least 200 Tribute"
    assert all("{" not in line and "[" not in line for o in rows.values() for line in o["lines"])


def test_a_flag_only_rage_candidate_is_averaged_as_an_outcome():
    # (TIMELESS2, A42-4) p x (Rage held with the gain) + (1 - p) x (held without it), not a gain on p of the hits
    from builder.search import conditions

    stats = {"MaximumRage": 30, "_main_types": {"Melee", "Attack"}, "_main_skill": "X", "Speed": 2.0, "HitChance": 100}
    line = "Timeless outcome 2.353%: Vorana's Fury [1 Rage on Melee Hit]"
    full = conditions.rage_held(["Gain 1 Rage on Melee Hit"], dict(stats))[0]
    assert full == 30
    held, how = conditions.rage_held([line], dict(stats))
    assert held == pytest.approx(0.02353 * 30) and "A42-4" in how
    # two allocated conquered notables: either may be Vorana's Fury (one copy of the gain counted)
    assert conditions.rage_held([line, line], dict(stats))[0] == pytest.approx((1 - (1 - 0.02353) ** 2) * 30)
    assert conditions.rage_held([], dict(stats))[0] == 0


def test_no_outcome_is_known_without_the_game_showing_it():
    assert timeless.observed() == {} and timeless.known(6, 1589, 3188) is None


# The bridge (real PoB) -------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    # (R10 TREE1) These pins were made on 0.5's jewel radii: the module runs under the 0.5 rules (1.0.0 line 1514's -30%
    # radius is pinned in test_tree1's PoB test). For the module's whole life: the bridge follows the rules at each call
    # (BRIDGE_RULES10 from builder.rules10, AUDIT67 A67-30), at its start until that flag is set
    held = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = "0.5"
    try:
        engine = PobEngine()
        assert engine.call("radiusScale")["scale"] == 1
        yield engine
    finally:
        if held is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = held
    if enabled:
        faulthandler.enable()


def load(engine, name: str) -> None:
    from builder.pob import codes

    engine.call("loadXml", xml=codes.decode((REFERENCE / f"{name}.txt").read_text(encoding="utf-8").strip()))


FIELDS = ["FullDPS", "TotalEHP"]


def test_conquered_notables_take_the_expected_outcome_not_their_original_stats(engine):
    load(engine, "2b75c")  # Heroic Tragedy 5630 (Vorana), For the Jugular allocated in its radius
    info = engine.call("setTimeless")
    assert info["loaded"] and info["on"]
    allocated = [n for n in info["nodes"] if n["allocated"]]
    assert [n["id"] for n in allocated] == [20677] and allocated[0]["mode"] == "expected"
    assert allocated[0]["name"] == "Expected conquered notable"
    lines = next(n["lines"] for n in engine.call("conqueredNodes")["nodes"] if n["id"] == 20677)
    assert "seed effects unproven" in lines[0] and lines[1].startswith("Possible: Scorched Earth 4.7%")
    # Vorana's Fury's "Gain 1 Rage on Melee Hit" is a flag in PoB (unscalable): kept as an OUTCOME line the Rage reader
    # averages (TIMELESS2, A42-4); no word "gain", so no other Rage reader counts it as a sure gain
    assert "Timeless outcome 2.353%: Vorana's Fury [1 Rage on Melee Hit]" in lines
    from builder.search.conditions import RAGE_SOURCE, TIMELESS_OUTCOME

    assert not RAGE_SOURCE.search(lines[-1])
    assert float(TIMELESS_OUTCOME.match(lines[-1]).group(1)) == pytest.approx(100 * 500 / 21250, abs=1e-3)
    on = engine.call("stats", fields=FIELDS)
    off = engine.call("setTimeless", on=False)
    original = engine.call("stats", fields=FIELDS)
    engine.call("setTimeless", on=True)
    assert engine.call("stats", fields=FIELDS) == on
    # probe POE2T9205: 3,657,437 (For the Jugular's own stats) -> 3,534,840 expected
    assert on["FullDPS"] < original["FullDPS"] * 0.98
    assert not off["on"]


def test_the_best_and_worst_rows_bracket_the_expected_reading(engine):
    load(engine, "2b75c")
    before = engine.call("stats", fields=["FullDPS"])
    rows = engine.call("timelessRange", field="FullDPS")
    assert rows["allWorst"] <= rows["expected"] <= rows["allBest"]
    assert rows["expected"] == pytest.approx(before["FullDPS"])
    assert [r["id"] for r in rows["nodes"]] == [20677]
    assert engine.call("stats", fields=["FullDPS"]) == before  # the what-ifs put every node back


def test_a_build_without_a_timeless_jewel_is_untouched(engine):
    load(engine, "2b75b")
    assert engine.call("setTimeless")["nodes"] == []


def test_the_result_names_how_each_conquered_notable_is_scored(engine):
    load(engine, "2b75e")  # Undying Hate 7232 (Amanamu): 8 conquered notables allocated
    jewel = next(j for j in engine.call("radiusJewels")["jewels"] if j["name"] == "Undying Hate")
    scored = jewel["timeless"]
    assert scored["on"] and "seed effects unproven" in scored["label"]
    assert len(scored["notables"]) == 8 and {n["mode"] for n in scored["notables"]} == {"expected"}


def test_undying_hates_override_lines_take_conquered_notables(engine):
    # (TIMELESS2, AUDIT42 A42-3) 2b75e's jewel: "One Conquered Notable Passive Skill becomes Grand Tribute" and "... Twice
    # Bled". They land inside the radius (THE USER, in game); which notables is random: each conquered notable in the
    # radius counts each at 1/N (LOW)
    load(engine, "2b75e")
    info = engine.call("setTimeless")
    labels = [o["label"] for o in info["overrides"]]
    assert len(labels) == 1 and "become Grand Tribute / Twice Bled" in labels[0] and "inside the radius" in labels[0] and "random" in labels[0]
    count = int(labels[0].split("of the ")[1].split()[0])
    conquered = [n for n in info["nodes"] if n["mode"] == "expected"]
    assert count == len(conquered) >= 8  # every conquered notable in the radius, allocated or not
    lines = next(n["lines"] for n in engine.call("conqueredNodes")["nodes"] if n["id"] == conquered[0]["id"])
    assert lines[1] == labels[0]
    # neither override adds damage, so the expected damage falls below the plain draw's (probe POE2T9205: 52,278)
    rows = engine.call("timelessRange", field="CombinedDPS")
    assert rows["expected"] < 52278 * 1.0001
    assert rows["allWorst"] <= rows["expected"] <= rows["allBest"]


def test_a_timeless_candidate_has_one_conqueror_and_a_concrete_seed():
    from builder.data import GameData
    from builder.search.jewels import SEED_RANGE
    from builder.search.radius import compact, variants_of

    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Undying Hate")
    variants = variants_of(raw)
    assert variants.label(variants.usable) == ("Amanamu", "Kulemak", "Kurgal", "Tecrod", "Ulaman")
    text = SEED_RANGE.sub(lambda m: f"79{m.group(3)}", compact(raw, (3,)))
    assert "Glorifying the defilement of 79 souls in tribute to Kurgal" in text and "Amanamu" not in text


def test_a_really_socketed_timeless_jewel_conquers_and_is_scored_expected(engine):
    from builder.data import GameData
    from builder.search.jewels import SEED_RANGE
    from builder.search.radius import compact

    load(engine, "2b75b")  # no timeless jewel
    sockets = [n["id"] for n in engine.call("allocatedNodes")["nodes"] if n["type"] == "Socket"]
    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Heroic Tragedy")
    text = SEED_RANGE.sub(lambda m: f"100{m.group(3)}", compact(raw, (1,)))
    engine.call("equip", slot=f"Jewel {sockets[0]}", raw=text)
    jewel = next(j for j in engine.call("radiusJewels")["jewels"] if j["name"] == "Heroic Tragedy")
    assert jewel["conquers"] and jewel["timeless"]["on"]
    replaced = engine.call("setTimeless")["nodes"]
    assert replaced and {n["mode"] for n in replaced} == {"expected"}  # the conquest ran on a real socketing


def test_the_historic_rows_a_patch_changed_come_with_its_build(tmp_path):
    """(PATCH101) tools/build_timeless.changed -> made/timeless10.json -> live_build.with_changes: only the changed rows, and
    only from that build on."""
    import copy
    import importlib.util

    from builder import live_build

    spec = importlib.util.spec_from_file_location("build_timeless", ROOT / "tools" / "build_timeless.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    saved = {"jewels": {"6": {"name": "x"}}, "historic_additions": [{"jewel_stat": "a", "v": 1}],
             "historic_overrides": [{"id": "o1", "lines": ["+1 Cooldown Use"]}, {"id": "o2", "lines": ["same"]}]}
    now = copy.deepcopy(saved)
    now["historic_overrides"][0]["lines"] = ["+1 Cooldown use"]
    told = tool.changed(now, saved, 28000000)
    assert [r["id"] for r in told["rows"]["historic_overrides"]["set"]] == ["o1"]
    assert told["rows"]["historic_additions"] == {"key": "jewel_stat", "set": [], "gone": []}
    (tmp_path / "made").mkdir()
    (tmp_path / "made" / "timeless10.json").write_text(json.dumps(told), encoding="utf-8")
    assert live_build.with_changes("timeless10.json", saved, tmp_path) == now
    assert live_build.with_changes("timeless10.json", saved, tmp_path / "none") == saved
    with pytest.raises(SystemExit):
        tool.changed({**now, "jewels": {"6": {"name": "y"}}}, saved, 28000000)
