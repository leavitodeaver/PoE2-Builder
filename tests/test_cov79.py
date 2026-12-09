"""COV79: coverage list B from the bottom (scratch/manager/r10/coverage82_B.tsv). Pure tests (PoB's data files read as
text; no engine)."""
import pytest

from builder.ledger import entries
from builder.search import models

CRAB = "Metadata/Monsters/ShellMonster/ShellMonster"
PRIEST = "Metadata/Monsters/VaalMonsters/Living/BloodPriests/VaalBloodPriestMale"
WRETCH = "Metadata/Monsters/Statue/StatueWretch"


def spectre_group(index, mid, skill):
    return {"index": index, "enabled": True,
            "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre", "minion": mid, "minionSkill": skill}]}


def monster_id(tail):
    """The full Spectres.lua id ending in `tail` (the folders aren't all as above)."""
    hits = [m for m in models.monster_skill_lists() if m.endswith("/" + tail.rsplit("/", 1)[-1])]
    assert hits, tail
    return hits[0]


def test_use_band_facts_are_read_from_pobs_spectre_skills():
    f = models.spectre_reach_facts()
    assert f["ShellMonsterFirehose"]["min"] == pytest.approx(2.0) and f["ShellMonsterFirehose"]["damage"]
    assert f["DTTKaruiBloodFeverButcherLeap"]["min"] == pytest.approx(2.8)
    assert f["DTTKaruiBloodFeverButcherLeap"]["emerge"] == pytest.approx(-0.5)
    assert f["DTTKaruiBloodFeverButcherLeap"]["damage"]  # (an attack: Attack + Movement)
    assert not f["DTTMantisRatLeap"]["damage"] and not f["DTTParasiteSwarmLeap"]["damage"]  # (no Damage type)
    assert not f["BlackStriderMassMortar"]["damage"] and f["BlackStriderWebProjectile"]["min"] == pytest.approx(1.5)
    assert f["BurdenedWretchSlam"]["max"] == pytest.approx(5.1)
    assert f["VaalBloodPriestDetonateDead"]["spikes"] == 4 and f["VaalBloodPriestDetonateDead"]["damage"]


def test_band_share_cuts_only_damaging_skills_whose_minimum_is_past_the_monsters_range():
    crab = models.spectre_reach_facts()["ShellMonsterFirehose"]  # 2.0 m, castTime 3
    assert models.spectre_band_share(crab, 2.5, 0.1, 3.0)[0] == 1.0  # (it fights past the minimum)
    share, how = models.spectre_band_share(crab, 0.9, 0.1, 3.0)
    assert share == pytest.approx(0.1 * 3) and "relocation" in how  # (once per relocation, against one per 3 s)
    assert models.spectre_band_share(crab, 0.9, 1.0, 3.0)[0] == 1.0  # (never above PoB's own rate)
    assert models.spectre_band_share(crab, 0.9, 0.1, 0.5)[0] == 0.0  # (no relocation takes it 2 m away: 0)
    assert models.spectre_band_share(crab, 0.9, 0.0, 0.0)[0] == 0.0  # (no relocations at all: no source, 0)
    rat = models.spectre_reach_facts()["DTTMantisRatLeap"]
    assert models.spectre_band_share(rat, 1.3, 0.0, 0.0) == (1.0, "")  # (no damage: nothing to cut)


def test_reach_mods_cut_the_crab_and_leave_the_others(monkeypatch):
    monkeypatch.setattr(models.bosses, "relocations", lambda boss, gain=True: (0.05, 3.0, "tally"))
    crab, wretch, priest = monster_id(CRAB), monster_id(WRETCH), monster_id(PRIEST)
    skills = {m: models.monster_skill_lists()[m][0] for m in (crab, wretch, priest)}
    groups = [spectre_group(1, crab, skills[crab].index("ShellMonsterFirehose") + 1),
              spectre_group(2, wretch, skills[wretch].index("BurdenedWretchSlam") + 1),
              spectre_group(3, priest, skills[priest].index("VaalBloodPriestDetonateDead") + 1)]
    mods, notes = models.spectre_reach_mods(groups)
    assert len(mods) == 1 and mods[0]["group"] == 1 and mods[0]["name"] == "Damage"
    assert mods[0]["value"] == pytest.approx(100 * (0.05 * 3 - 1))
    by_group = {n["label"].split(":")[0]: n for n in notes}
    assert len(notes) == 3 and all(n["entry"] == models.SPECTRE_REACH_ENTRY for n in notes)
    priest_note = next(n for n in notes if "VaalBloodPriestDetonateDead" in n["label"])
    assert priest_note["value"] == "x1.000" and any("x4" in r for r in priest_note["rows"])
    wretch_note = next(n for n in notes if "BurdenedWretchSlam" in n["label"])
    assert "within it" in wretch_note["basis"] and "rows" not in wretch_note
    assert by_group  # (labels carry the gem name)
    assert models.spectre_reach_mods(groups, {models.SPECTRE_REACH_ENTRY}) == ([], [])
    assert models.spectre_reach_mods([]) == ([], [])


def test_the_ledger_entry_names_the_five_stats():
    entry = next(e for e in entries() if e.id == models.SPECTRE_REACH_ENTRY)
    assert set(entry.raw["stats"]) == {"leap_slam_minimum_distance", "projectile_minimum_range",
                                       "main_hand_base_maximum_attack_distance", "walk_emerge_extra_distance",
                                       "upheaval_number_of_spikes"}
    assert entry.raw["model"] == "spectre_reach_mods"
