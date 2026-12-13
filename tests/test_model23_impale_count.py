"""R10 MODEL23 (PARSE1's Impale count): the bridge's setImpale and parse hook carry the 1.0 Impale-count lines (source
pins; the behaviour is tests/test_model23_impale_count_engine.py's, real PoB)."""
from pathlib import Path

LUA = Path(__file__).resolve().parents[1].joinpath("engine", "bridge.lua").read_text(encoding="utf-8")


def test_the_parse_hook_reads_each_1_0_form():
    for form in ('"^hits with this weapon impale (%d+) times?$", "LedgerImpaleWeaponTimes", { hand }',
                 '"^hits with this weapon impale frozen enemies (%d+) times?$", "LedgerImpaleWeaponTimes", { hand, frozen }',
                 '"^hits impale frozen enemies (%d+) times?$", "LedgerImpaleTimes", { frozen }',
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
    assert 'skill.weapon2Cfg and skill.skillFlags and skill.skillFlags.bothWeaponAttack' in LUA
    assert 'localExtra = (mh + oh) / 2' in LUA
    assert 'return { modLib.createMod("LedgerImpaleExtraExtract", "BASE", 100, "Impale extract") }, nil' not in LUA
