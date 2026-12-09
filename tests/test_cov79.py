"""COV79: coverage list B from the bottom (scratch/manager/r10/coverage82_B.tsv). Pure tests (PoB's data files read as
text; no engine)."""
from builder.ledger import entries
from builder.search import models


def spectre_group(index, mid, skill):
    return {"index": index, "enabled": True,
            "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre", "minion": mid, "minionSkill": skill}]}


def priest():
    mid = next(m for m in models.monster_skill_lists() if m.endswith("/VaalBloodPriestMale"))
    return mid, models.monster_skill_lists()[mid][0].index("VaalBloodPriestDetonateDead") + 1


def test_spike_counts_are_read_from_pobs_spectre_skills():
    counts = models.spectre_spike_counts()
    assert counts == {"VaalBloodPriestDetonateDead": 4.0}  # (its only spectre carrier)


def test_spike_note_keeps_pobs_one_area_with_rows():
    mid, at = priest()
    mods, notes = models.spectre_spike_notes([spectre_group(3, mid, at), spectre_group(4, mid, 1)])
    assert mods == [] and len(notes) == 1  # (the other group's first skill carries no spikes)
    note = notes[0]
    assert note["entry"] == models.SPECTRE_SPIKES_ENTRY and note["value"].startswith("x1.000")
    assert note["rows"] == ["Glacial Cascade's share along a line: x3", "every spike on the boss: x4"]
    assert models.spectre_spike_notes([spectre_group(3, mid, at)], {models.SPECTRE_SPIKES_ENTRY}) == ([], [])
    assert models.spectre_spike_notes([]) == ([], [])


def test_the_ledger_entry_names_the_stat():
    entry = next(e for e in entries() if e.id == models.SPECTRE_SPIKES_ENTRY)
    assert entry.raw["stats"] == ["upheaval_number_of_spikes"] and entry.raw["model"] == "spectre_spike_notes"
