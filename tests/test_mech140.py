"""MECH140: a spectre's Temporal Chains (PoB gives it no Curse buff, so e3bdac04 puts its mods on the boss) acts only
where PoB's curse-slot rule would let it: not beside your own Temporal Chains (one instance of a curse acts; PoB keeps
yours) and not when the curses on the boss already fill every slot."""
from builder.search import models

RIBRATTLE = "Metadata/Monsters/PitifulFabrications/Canopy/PitifulFabrication02"
HALF = models.bosses.UNIQUE_CURSE_EFFECT


def ribrattle(index=1):
    return {"index": index, "enabled": True,
            "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre", "minion": RIBRATTLE, "minionSkill": 1}]}


def expiry(mods):
    return [m for m in mods if m.get("name") == "BuffExpireFaster"]


def test_the_spectre_curses_pob_name_is_read():
    names = models.spectre_skill_names()
    assert names["AzmeriFabricationTemporalChains"] == "Temporal Chains"
    assert names["AzmeriFabricationDespair"] == "Despair"
    assert models.spectre_skill_names('skills["X"] = {\n\tname = "Y",\n}\n') == {"X": "Y"}


def test_no_answer_or_a_free_slot_keeps_e3bdac04s_mods():
    for slots in (None, {}, {"curses": [], "slotNames": [], "slotsUsed": 0, "curseLimit": 1}):
        mods, _ = models.spectre_stat_mods([ribrattle()], curse_slots=slots)
        assert expiry(mods) == [models.raw_mod("BuffExpireFaster", "MORE", -38 * HALF, tag=models.SPECTRE_ENTRY,
                                               enemy=True)]
        assert len(mods) == 2


def test_your_own_temporal_chains_keeps_the_slot_and_the_spectres_adds_nothing():
    slots = {"curses": [{"name": "Temporal Chains"}], "slotNames": ["Temporal Chains"], "slotsUsed": 1,
             "curseLimit": 2}
    mods, notes = models.spectre_stat_mods([ribrattle()], curse_slots=slots)
    assert mods == []
    assert len(notes) == 2 and all(n["value"] == "0 (not applied)" and "your own Temporal Chains" in n["basis"]
                                   and "acted instead" in n["rows"][0] for n in notes)
    # an older bridge (no slotNames): the player's curses list alone decides
    mods, _ = models.spectre_stat_mods([ribrattle()], curse_slots={"curses": [{"name": "Temporal Chains"}]})
    assert mods == []


def test_a_full_set_of_curses_keeps_the_spectres_out():
    slots = {"curses": [{"name": "Despair"}], "slotNames": ["Despair"], "slotsUsed": 1, "curseLimit": 1}
    mods, notes = models.spectre_stat_mods([ribrattle()], curse_slots=slots)
    assert mods == [] and all("fill all 1 curse slot" in n["basis"] for n in notes)
    slots["curseLimit"] = 2
    assert len(models.spectre_stat_mods([ribrattle()], curse_slots=slots)[0]) == 2


def test_the_slots_are_asked_only_when_a_spectre_carries_a_curse():
    asked = []

    def ask():
        asked.append(1)
        return {"slotNames": ["Temporal Chains"]}

    harpooner = {"index": 2, "enabled": True, "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre",
                                                          "minion": "Metadata/Monsters/KelpDreg/KelpDregCrossbowSniper",
                                                          "minionSkill": 2}]}
    models.spectre_stat_mods([harpooner], curse_slots=ask)
    assert asked == []
    assert models.spectre_stat_mods([ribrattle()], curse_slots=ask)[0] == [] and asked == [1]
