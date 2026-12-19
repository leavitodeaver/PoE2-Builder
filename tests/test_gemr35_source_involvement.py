"""GEMR35 (POE2T34617: Spark named + The Watcher in the Dark required; the involvement check credits Spark with 68% by
the Foul Eyes its Hits start (the manager's lineage decision, 19 Dec) and its group's Bleed, yet the result was labelled
"damage mostly from Foul Eye Beam" with a WARNING "not from the main skill Spark (6%)"). THE USER's rule (memory
named-main-involvement) counts what the main triggers, so damage_source keeps the label and says it plainly when the
involvement check credits the named main with over half. Pure."""
from builder.search.run import damage_source

SOURCES = [{"name": "Foul Eye Beam (computed outside PoB)", "dps": 561.0, "share": 0.7782},
           {"name": "Best Bleed DPS (Coursing Current)", "dps": 119.0, "share": 0.1651},
           {"name": "Spark", "dps": 40.8, "share": 0.0566}]


def involvement(share):
    return {"share": share, "required": 0.5, "main": "Spark",
            "sources": [{"name": "Foul Eye Beam (computed outside PoB)", "dps": 561.0, "share": 0.7782, "involved": 0.593,
                         "why": "dealt by Spark 59%, Lightless Stalker 41%: Spark the main skill's own (59%)"}]}


def test_a_main_involved_in_over_half_keeps_its_label_and_no_warning():
    final = {"dps": 709.3, "dps_sources": SOURCES, "involvement": involvement(0.6833)}
    note, label = damage_source("Blood Mage · Spark · Staff", "Spark", final)
    assert label == "Blood Mage · Spark · Staff"
    assert not note.startswith("WARNING") and "involved in 68%" in note and "(78%) comes from Foul Eye Beam" in note


def test_a_main_involved_in_half_or_less_is_still_relabelled_with_the_warning():
    final = {"dps": 709.3, "dps_sources": SOURCES, "involvement": involvement(0.30)}
    note, label = damage_source("Blood Mage · Spark · Staff", "Spark", final)
    assert label.endswith("damage mostly from Foul Eye Beam (78%)") and note.startswith("WARNING")


def test_no_involvement_read_keeps_the_old_reading():
    note, label = damage_source("L", "Spark", {"dps": 709.3, "dps_sources": SOURCES})
    assert note.startswith("WARNING") and "damage mostly from" in label


def test_another_skills_involvement_doesnt_count_for_this_main():
    final = {"dps": 709.3, "dps_sources": SOURCES, "involvement": dict(involvement(0.9), main="Arc")}
    note, _ = damage_source("L", "Spark", final)
    assert note.startswith("WARNING")
