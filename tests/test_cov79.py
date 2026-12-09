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


LINE = "Recover 1% of maximum Life per Poison affecting Enemies you Kill"


def test_poison_kill_income_is_an_owner_tagged_life_entry():
    poisons = models.poisons_per_kill(10000.0, 2500.0, 50.0, 0.0)  # 4 hits x 50% = 2 Poisons a kill
    assert poisons[0] == 2.0
    entries_, how = models.poison_kill_income([LINE], 5000.0, 0.5, poisons)
    assert len(entries_) == 1 and entries_[0]["pool"] == "Life" and entries_[0]["owner"] == models.POISON_KILL_OWNER
    assert entries_[0]["per_second"] == 0.01 * 5000 * 2 * 0.5  # 50 Life/s
    assert models.poison_kill_income([LINE], 5000.0, 0.0, poisons)[0] == []  # (a lone boss: no kills)
    assert models.poison_kill_income(["Something else"], 5000.0, 0.5, poisons)[0] == []


class _Build:
    def __init__(self, extra=None):
        self.extra_income = extra or []
        self.ctx = None

    def call(self, name, **kw):
        assert name == "stats"
        return {"Life": 5000.0, "AverageHit": 2500.0, "PoisonChance": 50.0, "PoisonStacksMax": 0.0}


def test_cov79_extra_income_keeps_other_lanes_entries(monkeypatch):
    from builder.search import assumptions, bosses

    other = {"pool": "Mana", "per_second": 3.0, "owner": "someone-else"}
    build = _Build([other, {"pool": "Life", "per_second": 9.0, "owner": models.POISON_KILL_OWNER}])
    monkeypatch.setattr(bosses, "kill_stats", lambda name: {models.ADD_KILLS_STAT: 0.5})
    monkeypatch.setattr(bosses, "add_life", lambda name: (10000.0, "", []))
    me = assumptions.Assumptions.__new__(assumptions.Assumptions)
    me.build = build
    added = me.cov79_extra_income([LINE])
    assert len(added) == 1 and added[0]["per_second"] == 50.0
    assert build.extra_income == [other] + added  # (its own old entry replaced, the other kept)
    assert me.cov79_extra_income(["no line"]) == [] and build.extra_income == [other]
