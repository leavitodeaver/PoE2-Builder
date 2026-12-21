"""R10 MODEL23 (PARSE1's Impale count): the bridge's setImpale and parse hook carry the 1.0 Impale-count lines (source
pins; the behaviour is tests/test_model23_impale_count_engine.py's, real PoB)."""
from pathlib import Path

import pytest

LUA = Path(__file__).resolve().parents[1].joinpath("engine", "bridge.lua").read_text(encoding="utf-8")


def test_the_parse_hook_reads_each_1_0_form():
    for form in ('"^hits with this weapon impale (%d+) times?$", "LedgerImpaleWeaponTimes", { hand }',
                 # (PARSE10: the Frozen forms are their own stats, split by models.impale_frozen, not the Frozen box)
                 '"^hits with this weapon impale frozen enemies (%d+) times?$", "LedgerImpaleWeaponFrozenTimes", { hand }',
                 '"^hits impale frozen enemies (%d+) times?$", "LedgerImpaleFrozenTimes", { }',
                 '"^hits impale (%d+) times?$", "LedgerImpaleTimes", { }',
                 'text:match("^extracts? an additional impale on hit$") and 1',
                 'tonumber(text:match("^extracts? up to (%d+) additional impales on hit$"))'):
        assert form in LUA, form
    assert 'local hand = { type = "Condition", var = "{Hand}Attack" }' in LUA  # (PoB's own "with this weapon" tag)


def test_set_impale_takes_the_largest_count_and_the_main_hand_s_weapon_line():
    assert 'mods:Sum("BASE", skill.weapon1Cfg, "LedgerImpaleWeaponTimes")' in LUA
    assert 'num(gem["inflict_impale_X_times_on_hit"]), times)' in LUA
    assert 'effectCarries(granted, "extract_up_to_X_additional_impale_stacks_on_hit")' in LUA


def test_the_weapons_own_extract_line_is_local_to_that_weapon():
    """(R10 MODEL24, AUDIT92 A67-255, an OVERCOUNT) "Extracts an additional Impale on Hit" is the dagger implicit's
    LOCAL stat (local_extract_up_to_X_additional_impale_stacks_on_hit, group ExtractAdditionalImpaleLocal): tagged
    {Hand}Attack, read through the weapon cfgs, the two hands averaged when the skill strikes with both. Two daggers
    read +1 an Extracting hit (2 Impales), not +2; the global "Extract ..." form stays untagged."""
    assert 'if text:match("^extracts ") then\n\t\t\t\t\tmod[#mod + 1] = copyTable(hand)' in LUA
    assert 'mods:Sum("BASE", skill.weapon1Cfg, "LedgerImpaleExtraExtract")' in LUA
    # (MECHR54 c2f1d12b0) the flags now come from the stat set (current PoB keeps them there; v0.23's
    # skill.skillFlags is nil): the bridge's `flags` local reads skill.skillFlags or the stat set's
    assert 'skill.weapon2Cfg and flags.bothWeaponAttack' in LUA
    assert 'skill.weapon2Cfg and skill.skillFlags and skill.skillFlags.bothWeaponAttack' not in LUA
    assert 'localExtra = (mh + oh) / 2' in LUA
    assert 'return { modLib.createMod("LedgerImpaleExtraExtract", "BASE", 100, "Impale extract") }, nil' not in LUA


def test_his_vile_intrusion_counts_the_game_files_and_rows_the_patch_notes(monkeypatch):
    """(R10 MODEL24, AUDIT92 A67-256's ruling) the headline is the game files' count (VileDisruptionPlayer's constant 1
    + its per-level 1 / 2 / 3 = 2 / 3 / 4, PoB's sum); the bridge publishes the 1.0.0 notes' per-level count as
    LedgerImpaleCountNotes and models.impale_model rows it."""
    from builder.search import models

    # (MECHR55 row 4) the notes' row reads the additional count from before PBEXPORT4's fold of the gem's X
    assert 'output.LedgerImpaleCountNotes = math.max(1 + additionalOwn, perLevel, times)' in LUA
    assert 'local additionalOwn = num(gem["number_of_additional_impaled_debuffs_to_apply"])' in LUA
    assert '"LedgerImpaleCount", "LedgerImpaleCountNotes", "LedgerImpaleExtract"' in LUA
    assert "LedgerImpaleCountNotes" in models.IMPALE_FIELDS
    row = {"AverageHit": 100.0, "TotalDPS": 200.0, "CritChance": 0.0, "LedgerImpaleChance": 100.0,
           "LedgerImpaleChanceCrit": 100.0, "PhysicalHitAverage": 100.0, "LedgerImpaleEffect": 1.0,
           "LedgerImpaleCount": 3.0, "LedgerImpaleExtract": 1.0, "LedgerImpaleExtractEach": 4.0,
           "LedgerImpaleCountNotes": 2.0}
    monkeypatch.setenv("POE2_RULES", "0.5")  # (self-Extraction: 1.0 bars a hit that can Impale from Extracting)
    dps, how = models.impale_model(row)
    assert dps == pytest.approx(2 * 3 * 30)  # (2 hits/s x 3 Impales x 30 stored: the game files')
    assert "row, the 1.0.0 patch notes' count (2 Impale(s) a hit, not the game files' 3): 120 DPS" in how
    assert "patch notes" not in models.impale_model({**row, "LedgerImpaleCountNotes": None})[1]


def test_his_vile_intrusion_s_impales_extracted_by_an_attack_row_the_patch_notes_count():
    """(R10 MODEL24, A67-256) HVI's Impales count where an Attack beside it Extracts them (models.impale_others): the
    headline at the game files' 3 a hit, the row at the notes' 2."""
    from builder.search import models

    hvi = {"AverageHit": 100.0, "TotalDPS": 100.0, "speed": 1.0, "CritChance": 0.0, "LedgerImpaleChance": 100.0,
           "LedgerImpaleChanceCrit": 100.0, "PhysicalHitAverage": 100.0, "LedgerImpaleEffect": 1.0,
           "LedgerImpaleCount": 3.0, "LedgerImpaleExtract": 0.0, "LedgerImpaleCountNotes": 2.0}
    attack = {"AverageHit": 50.0, "TotalDPS": 500.0, "speed": 10.0, "CritChance": 0.0, "LedgerImpaleChance": 0.0,
              "LedgerImpaleChanceCrit": 0.0, "LedgerImpaleExtract": 1.0, "LedgerImpaleExtractEach": 1.0}
    dps, how = models.impale_others(None, [("His Vile Intrusion", 1.0, hvi), ("Attack", 10.0, attack)])
    assert dps == pytest.approx(3 * 30)  # (3 Impales a second, each 30 stored; 10 Extractions a second take them all)
    assert "row, the 1.0.0 patch notes' Impale count" in how and how.endswith(": 60 DPS")
    plain, how2 = models.impale_others(None, [("His Vile Intrusion", 1.0, {**hvi, "LedgerImpaleCountNotes": None}),
                                              ("Attack", 10.0, attack)])
    assert plain == pytest.approx(dps) and "patch notes" not in how2
