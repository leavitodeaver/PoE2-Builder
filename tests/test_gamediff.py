"""DIFF1: tools/gamediff.py on small fixture folders (pure: no game, no PoB)."""

import importlib.util
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gamediff", ROOT / "tools" / "gamediff.py")
gd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gd)

COL = lambda name, type_, **kw: {"name": name, "type": type_, "array": kw.get("array", False),
                                 "unique": kw.get("unique", False), "interval": False,
                                 "references": {"table": kw["ref"]} if "ref" in kw else None}
SCHEMA = {"tables": [
    {"name": "Stats", "validFor": 2, "columns": [COL("Id", "string", unique=True)]},
    {"name": "Mods", "validFor": 2, "columns": [COL("Id", "string", unique=True), COL("Stat1", "foreignrow", ref="Stats"),
                                                 COL("Value", "i32"), COL("Art", "foreignrow", ref="Visuals")]},
    {"name": "Effects", "validFor": 2, "columns": [COL("Id", "string", unique=True)]},
    {"name": "PerLevel", "validFor": 2, "columns": [COL("Effect", "foreignrow", ref="Effects"), COL("Level", "i32"),
                                                     COL("Stats", "foreignrow", array=True, ref="Stats")]},
    {"name": "Loose", "validFor": 2, "columns": [COL("Stat", "foreignrow", ref="Stats"), COL("N", "i32"),
                                                  COL("Blob", "array", array=True)]},
    {"name": "Visuals", "validFor": 2, "columns": [COL("Id", "string", unique=True)]},
]}


def folder(root: Path, tables: dict, files: dict | None = None, report: dict | None = None, full: bool = False) -> Path:
    (root / "tables").mkdir(parents=True)
    (root / "schema.min.json").write_text(json.dumps(SCHEMA), encoding="utf-8")
    for name, rows in tables.items():
        (root / "tables" / f"{name}.json").write_text(
            json.dumps([{"_index": i, **r} for i, r in enumerate(rows)]), encoding="utf-8")
    for rel, data in (files or {}).items():
        p = root / "files" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    (root / "export-report.json").write_text(json.dumps({"tables": report or {}}), encoding="utf-8")
    if full:
        (root / "index").mkdir()
        (root / "index" / "paths.tsv").write_text("data/x.datc64\t10\tb\n", encoding="utf-8")
    return root


def pair_folders(tmp_path):
    old = folder(tmp_path / "old", {
        "Stats": [{"Id": "life"}, {"Id": "mana"}],
        "Mods": [{"Id": "Life1", "Stat1": 0, "Value": 10, "Art": 3}, {"Id": "Mana1", "Stat1": 1, "Value": 5, "Art": 4},
                 {"Id": "Gone1", "Stat1": 1, "Value": 1, "Art": 5}],
        "Effects": [{"Id": "Fireball"}],
        "PerLevel": [{"Effect": 0, "Level": 1, "Stats": [0, 1]}],
        "Loose": [{"Stat": 0, "N": 1, "Blob": []}, {"Stat": 0, "N": 1, "Blob": []}, {"Stat": 1, "N": 2, "Blob": []}],
    })
    # new: a stat inserted at row 0 (every reference to Stats moves +1), Mana1's value changed, Gone1 removed, a new
    # level row; Art points into Visuals, which neither side exported, and its raw row numbers shift
    new = folder(tmp_path / "new", {
        "Stats": [{"Id": "spirit"}, {"Id": "life"}, {"Id": "mana"}],
        "Mods": [{"Id": "Life1", "Stat1": 1, "Value": 10, "Art": 13}, {"Id": "Mana1", "Stat1": 2, "Value": 7, "Art": 14}],
        "Effects": [{"Id": "Fireball"}],
        "PerLevel": [{"Effect": 0, "Level": 1, "Stats": [1, 2]}, {"Effect": 0, "Level": 2, "Stats": [1]}],
        "Loose": [{"Stat": 1, "N": 1, "Blob": "len=0"}, {"Stat": 1, "N": 1, "Blob": "len=0"}, {"Stat": 2, "N": 3, "Blob": "len=0"}],
        "Visuals": [{"Id": "v"}],
    })
    return old, new


def test_rows_are_matched_by_key_and_references_resolved(tmp_path):
    old, new = pair_folders(tmp_path)
    r = gd.run(old, new, log=lambda *_: None)
    t = {d["table"]: d for d in r["tables"]}
    assert [a["key"] for a in t["Stats"]["added"]] == ["spirit"] and not t["Stats"]["changed"]
    mods = t["Mods"]
    assert mods["key"] == {"kind": "Id", "cols": ["Id"]}
    assert [c["key"] for c in mods["removed"]] == ["Gone1"]
    # the Stats shift is NOT a change; Mana1's value is; Life1 differs only in Art (raw numbers into a table the old
    # side lacks): counted apart, not listed
    assert [(c["key"], [(f["field"], f["old"], f["new"]) for f in c["fields"] if not f.get("blind")])
            for c in mods["changed"]] == [("Mana1", [("Value", 5, 7)])]
    assert mods["blind_changed"]["count"] == 1 and mods["blind_changed"]["fields"] == ["Art"]
    # a (row, int) pair key; the stat array resolved to stat ids on both sides
    assert t["PerLevel"]["key"] == {"kind": "pair", "cols": ["Effect", "Level"]}
    assert [a["key"] for a in t["PerLevel"]["added"]] == ["Fireball|2"] and not t["PerLevel"]["changed"]
    assert t["PerLevel"]["added"][0]["row"]["Stats"] == ["life"]
    # no key: matched by content (resolved references; "len=0" equals []): one row changed = one removed + one added
    assert t["Loose"]["key"]["kind"] == "content"
    assert [a["row"]["N"] for a in t["Loose"]["added"]] == [3] and [x["row"]["N"] for x in t["Loose"]["removed"]] == [2]
    # Visuals is only in the new export, which is no full snapshot: not "table added"
    assert t["Visuals"]["status"] == "only the new side exported it"
    assert "Effects" not in t  # unchanged: not listed


def test_a_full_snapshot_side_proves_a_table_added(tmp_path):
    old = folder(tmp_path / "old", {"Stats": [{"Id": "a"}]}, full=True)
    new = folder(tmp_path / "new", {"Stats": [{"Id": "a"}], "Effects": [{"Id": "X"}]}, full=True)
    t = {d["table"]: d for d in gd.run(old, new, log=lambda *_: None)["tables"]}
    assert t["Effects"]["status"] == "table added"


def test_same_treats_a_counted_array_as_its_length():
    assert gd.same("len=2", [1, 2]) and gd.same([], "len=0")
    assert not gd.same("len=1", []) and not gd.same(1, 2)


CSD_OLD = """description
\t1 life
\t1
\t\t# "+{0} to maximum Life"
\tlang "French"
\t1
\t\t# "+{0} a la Vie"

description
\t2 min_dmg max_dmg
\t1
\t\t# # "Adds {0} to {1} Damage"
no_description gone_stat
"""
CSD_NEW = """description
\t1 life
\t1
\t\t# "+{0} to maximum Life"
\tlang "French"
\t1
\t\t# "+{0} a la Vie totale"

description
\t2 min_dmg max_dmg
\t1
\t\t# # "Adds {0} to {1} Physical Damage"

description
\t1 spirit
\t1
\t\t# "+{0} to Spirit"
"""


def test_stat_descriptions_by_stat_ids_english_only():
    d = gd.diff_csd(CSD_OLD, CSD_NEW)
    assert [a["stats"] for a in d["added"]] == ["spirit"]
    assert [(c["stats"], c["new"][-1]) for c in d["changed"]] == [("min_dmg max_dmg", '# # "Adds {0} to {1} Physical Damage"')]
    assert d["no_description_removed"] == ["gone_stat"]
    # a French-only change is not an English change
    assert "life" not in [c["stats"] for c in d["changed"]] and d["other_languages_changed"]


def psg(groups):
    """A .psg in liveness.graph_nodes' layout: header, 1 root, groups of nodes with links."""
    out = bytearray(b"\x03") + struct.pack("<I", 1) + struct.pack("<II", 1, 0) + struct.pack("<I", len(groups))
    for x, y, nodes in groups:
        out += struct.pack("<ff", x, y) + b"\0" * 9 + struct.pack("<I", len(nodes))
        for node, radius, position, links in nodes:
            out += struct.pack("<IIII", node, radius, position, len(links))
            for other in links:
                out += struct.pack("<Ii", other, 0)
    return bytes(out)


def test_passive_graph_nodes_added_removed_moved_relinked():
    old = psg([(0, 0, [(10, 1, 0, [11]), (11, 1, 1, [10]), (12, 0, 0, [])])])
    new = psg([(5, 0, [(10, 1, 0, [11, 13]), (11, 1, 1, [10])]), (0, 0, [(13, 0, 0, [10])])])
    d = gd.diff_psg(old, new, {10: "Life"})
    assert d["added"] == ["13"] and d["removed"] == ["12"]
    assert [m["node"] for m in d["moved"]] == ["10 Life", "11"]  # their group moved from x 0 to x 5
    assert d["relinked"] == [{"node": "10 Life", "links_added": ["13"], "links_removed": []}]


def test_file_index_and_text_files():
    p = gd.diff_paths({"metadata/a/x.ot": 5, "metadata/a/y.ot": 6}, {"metadata/a/x.ot": 7, "metadata/b/z.ot": 1}, depth=2)
    assert p["metadata/a"]["resized"] == 1 and p["metadata/a"]["removed"] == 1 and p["metadata/b"]["added"] == 1
    t = gd.diff_text_file("a\nb\n", "a\nc\n")
    assert (t["plus"], t["minus"], t["lines"]) == (1, 1, ["-b", "+c"])


def test_read_tags():
    words = {"Mods", "Stat1", "Id"}
    assert gd.read_tag(words, "Mods") == "READ"
    assert gd.read_tag(words, "Mods", "Stat1") == "READ (table + field)"
    assert gd.read_tag(words, "Mods", "Value").startswith("READ (table; field")
    assert gd.read_tag(words, "Effects") == "not read"


def test_names_tie_changes_to_note_and_recheck_lines(tmp_path):
    old, new = pair_folders(tmp_path)
    notes = tmp_path / "9.9.9.md"
    notes.write_text("# header\n- Text: the notes\n- Mana1 now grants more Mana.\n- Spirit is new.\n- Frostbolt deals more.\n",
                     encoding="utf-8")
    rc = tmp_path / "recheck"
    rc.mkdir()
    (rc / "JOB.md").write_text("what | reading | why | settles\n---|---|---|---\nGone1 value | 1 | old | Mods row Gone1\n",
                               encoding="utf-8")
    r = gd.run(old, new, notes=[notes], recheck=rc, log=lambda *_: None)
    m = r["mentions"]
    t = {d["table"]: d for d in r["tables"]}
    mana = next(c for c in t["Mods"]["changed"] if c["key"] == "Mana1")
    assert mana["notes"] == ["9.9.9 line 3"]  # an id: a strong name
    gone = t["Mods"]["removed"][0]
    assert gone["recheck"] == ["JOB:3"] and "JOB:3" in m["recheck"]
    # "spirit": one short word -> only a maybe; so the Stats change counts as one no line mentions
    spirit = t["Stats"]["added"][0]
    assert spirit["notes"] == [] and spirit.get("maybe") == ["9.9.9 line 4"]
    assert any(u["table"] == "Stats" and u["key"] == "spirit" for u in m["unmentioned"])
    # a note line naming nothing the data changed
    assert "9.9.9 line 5" in m["notes_without_a_data_change"]
    assert "Mana1" in gd.markdown(r)


def test_strong_names_and_id_words():
    assert gd.strong_name("Sabre Spider") and gd.strong_name("DTTSabreSpiderLeap") and gd.strong_name("Kingsguard")
    assert not gd.strong_name("Dash") and not gd.strong_name("Life")
    assert gd.split_id("DTTSabreSpiderLeap") == "DTT Sabre Spider Leap"
    assert gd.split_id("Fireball") is None


def test_a_content_keyed_row_whose_referenced_table_gains_a_row_in_front(tmp_path):
    """AUDIT74 A67-107's case: Loose has no key; Stats gains a row at index 0, so every raw Stats number in Loose moves.
    Rows that still mean the same stat are unchanged; the one whose N changed is one removed + one added."""
    old, new = pair_folders(tmp_path)
    t = {d["table"]: d for d in gd.run(old, new, log=lambda *_: None)["tables"]}
    assert len(t["Loose"]["added"]) == len(t["Loose"]["removed"]) == 1
    assert t["Loose"]["added"][0]["row"]["Stat"] == "mana" and t["Loose"]["removed"][0]["row"]["Stat"] == "mana"


AMD_OLD = 'version 5\n2\n"attack_01"\n\tonce\n\t2533\n\t0\n\t0\n\t0\n"idle_01"\n\tloop\n\t1000\n\t0\n\t0\n\t0\n\nBoneGroups 0\n'
AMD_NEW = 'version 5\n3\n"attack_01"\n\tonce\n\t2400\n\t0\n\t0\n\t0\n"idle_01"\n\tloop\n\t1000\n\t0\n\t0\n\t0\n"slam_02"\n\tonce\n\t1800\n\t0\n\t0\n\t0\n\nBoneGroups 0\n'
AO_TMPL = """version 3
extends "Metadata/Parent"

AnimationController
{
\tmetadata = "Art/Models/MONSTERS/Boss/rig.amd"
\tanimations = '[
\t\t{
\t\t\t"name": "attack_01",
\t\t\t"events": [
\t\t\t\t{ "type": "StandardEventType", "time": %s, "name": "slam", },
\t\t\t\t{ "type": "MoveEventType", "time": 0.2, "end_time": 0.9, "name": "dash" }
\t\t\t]
\t\t}
\t]'
}

SoundEvents
{
\tanimations = '[
\t\t{ "name": "attack_01", "events": [ { "type": "SoundEventType", "time": %s, "name": "whoosh" } ] }
\t]'
}
"""


def test_animation_lengths_and_event_times():
    d = gd.diff_amd(AMD_OLD, AMD_NEW)
    assert d["changed"] == [{"animation": "attack_01", "old": {"mode": "once", "ms": 2533}, "new": {"mode": "once", "ms": 2400}}]
    assert d["added"] == {"slam_02": {"mode": "once", "ms": 1800}} and d["removed"] == {}
    a = gd.parse_ao(AO_TMPL % ("1.44", "0.1"))
    assert a["rig"] == "art/models/monsters/boss/rig.amd" and a["errors"] == []  # the trailing comma is tolerated
    assert [e["name"] for e in a["events"][("AnimationController", "attack_01")]] == ["slam", "dash"]
    d = gd.diff_ao(AO_TMPL % ("1.44", "0.1"), AO_TMPL % ("1.2", "0.3"))
    # the hit frame is listed; the sound only counted
    assert [(e["animation"], e["name"], e["kind"], e["old"][0], e["new"][0]) for e in d["gameplay"]] == \
        [("attack_01", "slam", "retimed", 1.44, 1.2)]
    assert d["cosmetic"] == {"retimed": 1}


def test_animation_files_in_a_full_run_name_their_monsters(tmp_path):
    def side(name, amd, ao_time):
        root = folder(tmp_path / name, {"Stats": [{"Id": "a"}]}, files={
            "art/models/monsters/boss/rig.amd": amd.encode("utf-16-le"),  # UTF-16 with no byte-order mark, as the client
            "metadata/monsters/boss/boss.ao": AO_TMPL % (ao_time, "0.1")})
        (root / "tables" / "MonsterVarieties.json").write_text(json.dumps(
            [{"_index": 0, "Id": "Metadata/Monsters/Boss/Boss", "Name": "The Boss",
              "AOFiles": ["Metadata/Monsters/Boss/Boss.ao"]}]), encoding="utf-8")
        for r in ("anim-ao", "anim-amd"):
            (root / f"export-report-{r}.json").write_text("{}", encoding="utf-8")
        return root
    r = gd.run(side("old", AMD_OLD, "1.44"), side("new", AMD_NEW, "1.2"), log=lambda *_: None)
    amd, ao = r["anim"]["art/models/monsters/boss/rig.amd"], r["anim"]["metadata/monsters/boss/boss.ao"]
    assert amd["users"] == ["The Boss"] and ao["users"] == ["The Boss"]
    assert amd["changed"][0]["new"]["ms"] == 2400 and ao["gameplay"][0]["new"][0] == 1.2
    md = gd.markdown(r)
    assert "rig.amd (The Boss): attack_01 2533 -> 2400 ms" in md and "slam: retimed 1.44 -> 1.2 s" in md


def test_animation_timing_is_a_blind_spot_when_a_side_lacks_the_set(tmp_path):
    old, new = pair_folders(tmp_path)
    r = gd.run(old, new, log=lambda *_: None)
    assert r["anim"] == {} and "not compared" in r["blind"]["animation timing"]


# ---- AUDIT74 A67-110: loopnoint, delete overrides, arrays that don't parse

def test_a_loopnoint_animation_is_compared():
    old = 'version 5\n1\n"run_01"\n\tloopnoint\n\t900\n\t0\n\t0\n\t0\n'
    d = gd.diff_amd(old, old.replace("900", "750"))
    assert d["changed"] == [{"animation": "run_01", "old": {"mode": "loopnoint", "ms": 900},
                             "new": {"mode": "loopnoint", "ms": 750}}]


AO_DEL = """AnimationController
{
\tanimations = '[
\t\t{ "name": "attack_01", "events": [
\t\t\t{ "type": "StandardEventType", "time": 1.0, "name": "hit" },
\t\t\t%s
\t\t] }
\t]'
}
"""


def test_which_inherited_event_is_deleted_is_compared_and_reported():
    one = AO_DEL % '{ "id": 111, "delete": true }'
    other = AO_DEL % '{ "id": 222, "delete": true }'
    a = gd.parse_ao(one)
    assert a["events"][("AnimationController", "attack_01")][1] == {
        "type": "delete", "name": None, "time": None, "end_time": None, "id": 111, "delete": True}
    d = gd.diff_ao(one, other)  # a different parent event deleted: one restored, one removed
    got = sorted((e["name"], e["kind"]) for e in d["gameplay"])
    assert got == [("id 111", "removed"), ("id 222", "added")]
    d2 = gd.diff_ao(AO_DEL % "", one)  # a delete added: listed, and the report renders it (it used to raise)
    assert [(e["type"], e["kind"]) for e in d2["gameplay"]] == [("delete", "added")]
    md = gd.markdown({"old": "a", "new": "b", "tables": [], "csd": {}, "files": {}, "seconds": {},
                      "blind": {"tables only one side exported": {"old only": [], "new only": []}},
                      "anim": {"x.ao": {"status": "changed", **d2, "users": ["The Boss"]}}})
    assert "deletes inherited event id 111: added" in md


AO_BAD = """SoundEvents
{
\t//animations = '[
\t//\t{ "name": "old_01", "events": [] }
\t//]'
}

Melee
{
\tanimations = '[
\t\t{ "name": "attack_01", "events": [ { "type": "StandardEventType", "time": %s, "name": "hit" } ] },
\t\t//{ "name": "commented_01", "events": [] },
\t\t%s
\t]'
}
"""


def test_commented_lines_are_skipped_and_an_unparsable_array_is_still_compared():
    ok = AO_BAD % ("1.0", '{ "name": "idle_01", "events": [] }')
    a = gd.parse_ao(ok)
    assert a["errors"] == []  # the commented block and line don't break (or swallow) the real array
    assert set(a["events"]) == {("Melee", "attack_01"), ("Melee", "idle_01")}
    bad_old, bad_new = AO_BAD % ("1.0", "{ broken"), AO_BAD % ("1.5", "{ broken")
    d = gd.diff_ao(bad_old, bad_new)
    assert d["errors"] and d["errors"][0].startswith("Melee.animations")
    assert d["other_lines"] and any("1.5" in l for l in d["other_lines"]["lines"])  # the raw text's change is seen
    md = gd.markdown({"old": "a", "new": "b", "tables": [], "csd": {}, "files": {}, "seconds": {},
                      "blind": {"tables only one side exported": {"old only": [], "new only": []}},
                      "anim": {"x.ao": {"status": "changed", **d, "users": []}}})
    assert "NOT PARSED" in md and "Melee.animations" in md
