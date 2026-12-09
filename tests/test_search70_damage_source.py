"""(SEARCH70; COV80's bt3 (k) via the manager 9 Dec 08:56) The result says where the boss DPS comes from: the added
sources completed from the build's added inputs (Guiding Palm's meteors were in the score but not in dps.added), the
DPS by source, and a build whose main skill deals under half of it is labelled by its real source. Pure."""
from types import SimpleNamespace

from builder.search.inner import added_parts_complete, dps_sources
from builder.search.run import damage_source


def derived(name, dps):
    return {"kind": "Derived", "fn": "added", "name": f"Added{name}", "value": dps * 100}


def test_an_added_input_no_named_part_counts_is_listed_under_its_own_name():
    mods = [derived("GuidedMeteor", 4036.5), derived("MeltingMaelstrom", 20.0)]
    out = added_parts_complete({"Melting Maelstrom": 20.0}, mods, 4056.5)
    assert out == {"Melting Maelstrom": 20.0, "Guided Meteor": 4036.5}


def test_named_parts_that_cover_the_total_stay_as_they_are():
    assert added_parts_complete({"Thorns": 50.0}, [derived("Thorns", 50.0)], 50.0) == {"Thorns": 50.0}
    assert added_parts_complete({}, [], 0.0) == {}


def test_sources_by_share_with_full_dps_rows_and_added():
    objective = SimpleNamespace(full=True, entry_scales={"Detonate Dead": 0.0}, press_scales={}, on_death={"Corpse Boom"})
    stats = {"SkillDPS": [{"name": "Detonate Dead", "dps": 500.0}, {"name": "Bleed", "source": "Detonate Dead", "dps": 99.5},
                          {"name": "Corpse Boom", "dps": 1000.0}]}
    rows = dps_sources(objective, stats, {"Guided Meteor": 4036.5})
    assert [r["name"] for r in rows] == ["Guided Meteor (computed outside PoB)", "Bleed (Detonate Dead)"]
    assert abs(sum(r["share"] for r in rows) - 1.0) < 1e-3


def test_a_main_under_half_relabels_the_build_and_says_why():
    final = {"dps": 4136.0, "dps_sources": [{"name": "Guided Meteor (computed outside PoB)", "dps": 4036.5, "share": 0.976},
                                            {"name": "Detonate Dead (Detonate Dead)", "dps": 99.5, "share": 0.024}]}
    note, label = damage_source("Acolyte of Chayula · Detonate Dead · Sceptre + Focus", "Detonate Dead", final)
    assert label.endswith("damage mostly from Guided Meteor (98%)")
    assert note.startswith("WARNING: most of the boss DPS") and "Detonate Dead (2%)" in note


def test_a_main_that_deals_the_damage_keeps_its_label():
    final = {"dps": 1000.0, "dps_sources": [{"name": "Spark", "dps": 900.0, "share": 0.9},
                                            {"name": "Thorns (computed outside PoB)", "dps": 100.0, "share": 0.1}]}
    assert damage_source("L", "Spark", final) == (None, "L")
    assert damage_source("L", "Spark", {"dps": 0}) == (None, "L")
