"""GEMMAP1: statMaps for PBEXPORT1's auto-stubbed gems (tools/pbexport/classify_stubs.py, stub_statmaps.txt).
Pure: no PoB, no game files. The real-PoB proof is scratch/gemmap1/probe/probe_gemmap1.py (GEMMAP1 report)."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "pbexport"))

import classify_stubs as cs  # noqa: E402

HAND = ROOT / "tools" / "pbexport" / "stub_statmaps.txt"


def test_borrowed_curse_line_takes_the_curse_effect_type():
    aura = 'mod("FireResist", "BASE", nil, 0, 0, { type = "GlobalEffect", effectType = "Aura" }),'
    assert 'effectType = "Curse"' in cs.borrow_text(aura, ["Spell", "AppliesCurse", "Area"])
    assert cs.borrow_text(aura, ["Spell", "Area"]) == aura  # no matching type: the source's kept
    assert cs.borrow_text('mod("Duration", "MORE", nil),', ["AppliesCurse"]) == 'mod("Duration", "MORE", nil),'


def test_normalise_ignores_effect_type_only():
    a = 'mod("X", "BASE", nil, 0, 0, { type = "GlobalEffect", effectType = "Aura", effectName = "Y" })'
    b = 'mod("X", "BASE", nil, 0, 0, { type = "GlobalEffect", effectType = "Curse" })'
    assert cs.normalise(a) == cs.normalise(b)
    assert cs.normalise(a) != cs.normalise(b.replace('"X"', '"Z"'))


def test_hand_file_parses_and_names_its_left_stats():
    hand = cs.hand_map(HAND)
    assert "support_ancestral_call_damage_+%_final" in hand["SupportAncestralCallPlayerThree"]["mapped"]
    assert "projectiles_rain" in hand["SupportFusilladePlayer"]["left"]
    text = HAND.read_text(encoding="utf-8")
    # every block is closed and names one stat set per #set, in PoB's template syntax
    assert text.count("#skill ") == text.count("#skillEnd")
    for block in re.split(r"^#skill ", text, flags=re.M)[1:]:
        assert re.search(r"^#set \S+", block, re.M), block[:60]
        body = block.split("#skillEnd")[0]
        assert body.count("{") == body.count("}"), block[:60]


def test_hand_file_never_maps_a_stat_our_ledger_reads():
    """A stat our ledger already counts for that gem must not also get a PoB mapping (it would count twice)."""
    _, ledger = cs.our_sources()
    for sid, entry in cs.hand_map(HAND).items():
        for stat in entry["mapped"]:
            assert cs.ledger_hit(ledger, stat, sid, "") is None, (sid, stat)


def test_template_statmaps_reads_pob_blocks(tmp_path):
    skills = tmp_path / "Export" / "Skills"
    skills.mkdir(parents=True)
    for name in cs.TEMPLATES:
        (skills / f"{name}.txt").write_text("", encoding="utf-8")
    (skills / "act_int.txt").write_text(
        '#skill PurityOfFirePlayer\n#set PurityOfFirePlayer\n#flags spell aura area\nstatMap = {\n'
        '\t["base_skill_buff_fire_damage_resistance_%_to_apply"] = {\n'
        '\t\tmod("FireResist", "BASE", nil, 0, 0, { type = "GlobalEffect", effectType = "Aura" }),\n\t},\n},\n'
        '#mods\n#skillEnd\n\n' + cs.STUB_BEGIN + '\n#skill X\n#set X\nstatMap = {\n\t["s"] = {\n\t\tmod("A", "BASE", nil),'
        '\n\t},\n},\n#mods\n#skillEnd\n' + cs.STUB_END + '\nend\n', encoding="utf-8")
    maps = cs.template_statmaps(tmp_path)
    assert [s for s, _ in maps["base_skill_buff_fire_damage_resistance_%_to_apply"]] == ["PurityOfFirePlayer"]
    assert "s" not in maps  # the stub section is not a source to borrow from
    assert cs.stub_set_ids(tmp_path) == {"X": ["X"]}
