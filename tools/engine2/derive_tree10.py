r"""ENGINE2B (10 Dec 2026): the stat -> modifier table for the 1.0.0 PREVIEW passive tree (statmap_tree10.tsv), by
the 0.5 tree table's own code (tools/engine2/derive_tree.py), pointed at the 1.0 tree. EVERY ROW IS 1.0 PREVIEW: GGG's
preview file (github.com/grindinggear/poe2-skilltree-export 73854d1d34, 11 Dec 2026), subject to change at launch.

Inputs:
  * the 1.0 tree: TREE10UI's conversion of GGG's data.json (branch tree10-ui, builder/data/tree10.py) in our tree
    shape: data/tree-1_0-73854d1/tree.json (nodes: id = graph id, gggId = PassiveSkills.Id, stats = the node's lines,
    markup taken out; `variants`: class-specific swaps and multiple-choice options, each with its own id and stats);
  * GGG1's diff against 0.5.5h (scratch/ggg1/TREE_DIFF_1_0.tsv): each node's change (ADDED / CHANGED + fields), named
    on every row;
  * the game's stat descriptions of today's snapshot (the 1.0 game data isn't out: DIFF1).

THE ONE NEW STEP: which stats stand behind a node's 1.0 lines. Today's PassiveSkills row (by gggId) gives them for
nodes whose text the 0.5 data still renders; an added node, or a line whose wording changed, has no game row that
renders it. Such a line is matched against EVERY description of the snapshot whose text has its words (`skeleton`:
the text without numbers / placeholders), and the stats are read back from the line through the description that
renders it (statdesc.match, exactly as for a node row). On a node GGG1's diff marks ADDED / CHANGED (and on every
variant: the diff doesn't track them), a stat of today's row that no 1.0 line shows is NOT taken as a 1.0 stat (it is
0.5's: the join keeps it as `dropped_0_5`); an unchanged node keeps its hidden stats, as the 0.5 table does. A unit whose stats came (in part) that way is marked in the
join (`stat_source`), and its rows say so. Where several descriptions render one line, today's PassiveSkills stats
come first, then stats some passive node carries, then the rest (`ambiguous` lists them).

Stages (from the worktree root): `python -X utf8 tools/engine2/derive_tree10.py join`, then the probe
(`tools/engine2/probe_tree.py --dir tree10`, PoB's parseMod + ProcessStats of every 1.0 node), then `derive`.
Fixtures in tests/fixtures/engine2/tree10/; tables builder/engine2/tables/statmap_tree10*.
"""

from __future__ import annotations

import csv
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import derive_statmap as ds  # noqa: E402
import derive_tree as dt  # noqa: E402

from builder.engine2 import sources, statdesc  # noqa: E402
from builder.engine2 import statmap as sm  # noqa: E402

TREE10 = ROOT / "data" / "tree-1_0-73854d1" / "tree.json"
DIFF = Path("C:/PROJECTS/PoE2 Builder/scratch/ggg1/TREE_DIFF_1_0.tsv")
FIX10 = sources.FIX / "tree10"
LABEL = "1.0 PREVIEW (GGG poe2-skilltree-export 73854d1, 11 Dec 2026; subject to change)"
KIND = {"Normal": "small", "Notable": "notable", "Keystone": "keystone", "Socket": "jewel socket"}
NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")


def skeleton(text: str) -> str:
    text = statdesc.PLACEHOLDER.sub(" ", text)
    text = NUM.sub(" ", text).lower()
    return " ".join(re.sub(r"[^a-z% ]", " ", text).split())


MARKUP = re.compile(r"<\w+>\{([^}]*)\}")
BULLET = re.compile(r"^•\s*")


def clean(lines: list[str]) -> list[str]:
    """A 1.0 line as PoB's tree shows a line: list bullets ("• ") taken out (PoB's 0.5 tree.json holds its multi-line
    descriptions without them: derive_tree.index), and the converter's left-over `<underline>{Skill}` markup as its
    text."""
    return [BULLET.sub("", MARKUP.sub(r"", x)) for x in dt.split_lines(lines)]


def pob_units() -> dict[str, dict]:
    """The 1.0 tree's nodes and their variants as derive_tree's units (sid = the unit id: the join's key)."""
    tree = json.loads(TREE10.read_text(encoding="utf-8"))
    out = {}
    for n in tree["nodes"]:
        uid = "node:" + (n.get("gggId") or f"#{n['id']}")
        kind = "ascendancy" if n.get("ascendancy") else "attribute" if n.get("isAttribute") else \
            KIND.get(n["type"], n["type"].lower())
        out[uid] = {"name": n.get("name", ""), "kind": kind, "gid": n["id"], "sid": uid, "ggg": n.get("gggId"),
                    "parts": clean(n.get("stats") or []), "ascendancy": n.get("ascendancy")}
        for key, v in (n.get("variants") or {}).items():
            vid = f"variant:{v['id']}:{n['id']}"
            out[vid] = {"name": v.get("name", n.get("name", "")), "kind": "option", "gid": v["id"], "sid": vid,
                        "ggg": None, "parts": clean(v.get("stats") or []), "option_of": uid, "for": key,
                        "label": f"{n.get('name', '')} ({key})", "ascendancy": n.get("ascendancy")}
    return out


def resolve(units: dict[str, dict]) -> dict[str, dict]:
    """Each unit's stats (derive_tree's game record shape, keyed by the unit id)."""
    idx = dt.index()
    by_id, _ = dt.game_rows()
    passive = {s for r in by_id.values() for s, _, _ in r["stats"]}
    skel: dict[str, list[str]] = {}
    seen = set()
    for descs in idx.values():
        for d in descs:
            if id(d) in seen:
                continue
            seen.add(id(d))
            for v in d.variants:
                for line in v.text.split("\n"):
                    lst = skel.setdefault(skeleton(line), [])
                    if d.stats[0] not in lst:
                        lst.append(d.stats[0])
    out = {}
    ch = changes()
    for uid, u in units.items():
        base_row = by_id.get(u["ggg"]) if u["ggg"] else None
        if base_row is None and u.get("option_of"):
            base_row = None
        base = [list(s) for s in base_row["stats"]] if base_row else []
        found = dt.match_parts(u["parts"], base, idx) if base else [[] for _ in u["parts"]]
        extra, ambiguous = [], []
        for i, f in enumerate(found):
            if f:
                continue
            cands = skel.get(skeleton(u["parts"][i]), [])
            cands = sorted(cands, key=lambda s: (s not in passive, s))
            if cands:
                extra += [c for c in cands if c not in extra and c not in {b[0] for b in base}]
        wide = base + [[s, -1e9, 1e9] for s in extra]
        found = dt.match_parts(u["parts"], wide, idx) if wide else found
        values: dict[str, float] = {}
        used_extra = set()
        for i, f in enumerate(found):
            if not f:
                continue
            keys = {tuple(x["stats"]) for x in f}
            if len(keys) > 1:
                ambiguous.append({"line": u["parts"][i], "stats": [list(k) for k in sorted(keys)]})
            m = f[0]
            values.update(m["values"])
            used_extra.update(s for s in m["stats"] if s in extra)
        stats, dropped = [], []
        shown = {s for f in found if f for s in f[0]["stats"]}
        same = ch.get(u["gid"], {}).get("change") is None and not u.get("option_of")
        for s, lo, _ in base:
            if s in shown or same:
                stats.append([s, values.get(s, lo), values.get(s, lo)])
            else:
                dropped.append(s)  # a 0.5 stat no 1.0 line of a changed / added node shows: not taken as a 1.0 stat
        for s in extra:
            if s in used_extra:
                stats.append([s, values.get(s, 0.0), values.get(s, 0.0)])
        src = "passiveskills" if not used_extra else ("text" if not base else "passiveskills+text")
        out[uid] = {"id": base_row["id"] if base_row else uid, "gid": u["gid"], "name": u["name"], "stats": stats,
                    "granted_skill": base_row["granted_skill"] if base_row else None,
                    "skill_points": base_row["skill_points"] if base_row else 0,
                    "ascendancy": u.get("ascendancy"), "keystone": None, "notable": None,
                    "stat_source": src, "ambiguous": ambiguous, "dropped_0_5": dropped}
    return out


def changes() -> dict[int, dict]:
    """GGG1's diff: graph id -> {change, fields}."""
    out = {}
    with open(DIFF, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            out[int(row["node"])] = {"change": row["change"], "fields": row["fields"]}
    return out


_ORIG_PATTERN = statdesc._pattern


def _pattern_any_case(text: str) -> re.Pattern:
    """GGG's 1.0 text changes capitals of some lines (e.g. "25% reduced duration of Ailments on you" against the
    description's "Duration ... You"). PoB's parseMod lower-cases a line first (ModParser), so capitals never change
    PoB's reading: the 1.0 join matches descriptions without regard to case."""
    return re.compile(_ORIG_PATTERN(text).pattern, re.IGNORECASE)


def point() -> None:
    statdesc._pattern = _pattern_any_case
    units = pob_units()
    res = resolve(units)
    dt.pob_units = lambda: units
    dt.game_rows = lambda: (res, {})
    dt.coverage_lines = lambda: {}
    dt.graph_nodes = lambda _b: set()
    dt.TREE = TREE10
    dt.FIX = FIX10


def join() -> None:
    point()
    dt.join()
    path = FIX10 / "tree_join.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    res = dt.game_rows()[0]
    ch = changes()
    for uid, u in doc["units"].items():
        r = res.get(uid, {})
        u["stat_source"] = r.get("stat_source")
        u["ambiguous"] = r.get("ambiguous", [])
        u["dropped_0_5"] = r.get("dropped_0_5", [])
        gid = dt.pob_units()[uid]["gid"]
        u["change"] = ch.get(gid, {"change": "same", "fields": ""})
    doc["meta"]["label"] = LABEL
    doc["meta"]["diff"] = str(DIFF)
    path.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    import collections
    print("stat sources", collections.Counter(u["stat_source"] for u in doc["units"].values()),
          "ambiguous lines", sum(len(u["ambiguous"]) for u in doc["units"].values()),
          "changes", collections.Counter(u["change"]["change"] for u in doc["units"].values()))


NAMES = {"statmap_tree.tsv": "statmap_tree10.tsv", "statmap_tree_special.tsv": "statmap_tree10_special.tsv",
         "statmap_tree_wrong.tsv": "statmap_tree10_wrong.tsv", "statmap_tree_bridge.tsv": "statmap_tree10_bridge.tsv",
         "statmap_tree_vs_affix.tsv": "statmap_tree10_vs_affix.tsv",
         "statmap_tree.summary.json": "statmap_tree10.summary.json"}


def derive() -> None:
    point()
    tmp = Path(tempfile.mkdtemp(prefix="engine2_t10_"))
    real_tables, real_out = sources.TABLES, dt.OUT
    try:
        sources.TABLES = tmp
        dt.OUT = tmp / "statmap_tree.tsv"
        dt.derive()
    finally:
        sources.TABLES, dt.OUT = real_tables, real_out
    for a, b in NAMES.items():
        if (tmp / a).exists():
            shutil.move(str(tmp / a), sources.TABLES / b)
    shutil.rmtree(tmp, ignore_errors=True)
    label_rows()
    compare_05()


def label_rows() -> None:
    """Every row: the 1.0 PREVIEW label, the GGG1 diff's changes of the units it was read from, and whether their
    stats were read back from the 1.0 text."""
    doc = json.loads((FIX10 / "tree_join.json").read_text(encoding="utf-8"))
    path = sources.TABLES / "statmap_tree10.tsv"
    rows = sm.read_table(path)
    for row in rows:
        us = [doc["units"][u] for u in row["from_mods"].split(",") if u in doc["units"]]
        import collections
        c = collections.Counter(u["change"]["change"] for u in us)
        txt = sum(1 for u in us if u.get("stat_source", "").endswith("text"))
        amb = sorted({a["line"] for u in us for a in u.get("ambiguous", [])
                      if any(" + ".join(s) == row["stats"] for s in a["stats"])})
        note = LABEL + "; units by GGG1's diff: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items()))
        if txt:
            note += f"; stats of {txt} unit(s) read back from the 1.0 text (no game row renders it today)"
        if amb:
            note += "; AMBIGUOUS: other descriptions render " + "; ".join(amb[:2])
        row["note"] = note + ("; " + row["note"] if row["note"] else "")
    sm.write_table(rows, path)
    for name in ("statmap_tree10_special.tsv",):
        p = sources.TABLES / name
        if p.exists():
            r = sources.read_tsv(p)
            cols = (p.read_text(encoding="utf-8").splitlines()[0].split("\t"))
            if "label" not in cols:
                cols = cols + ["label"]
            for x in r:
                x["label"] = "1.0 PREVIEW"
            sources.write_tsv(p, cols, r)
    print("rows labelled", len(rows))


def compare_05() -> None:
    """statmap_tree10_vs_05.tsv: each block the 1.0 and the 0.5 tree tables both fit, forms compared at 7 per stat
    (as derive_tree.compare_affix); blocks only 1.0 has are listed as new."""
    t10 = sm.read_table(sources.TABLES / "statmap_tree10.tsv")
    t05 = sm.read_table(sources.TABLES / "statmap_tree.tsv")
    a, b = sm.StatMap(t10), sm.StatMap(t05)
    out = []
    for key in sorted(a.blocks):
        vals = {s: 7.0 for s in key.split(" + ")}
        forms10 = sorted(a.blocks[key])
        if key not in b.blocks:
            out.append({"stats": key, "verdict": "new in 1.0", "how_10": ",".join(a.how[(key, f)] for f in forms10),
                        "how_05": ""})
            continue
        hows10 = {a.how[(key, f)] for f in forms10}
        hows05 = {b.how[(key, f)] for f in b.blocks[key]}
        fit10 = [a.modifiers(key, vals, None) if len(forms10) == 1 else None]
        fit05 = [b.modifiers(key, vals, None) if len(b.blocks[key]) == 1 else None]
        if fit10[0] is not None and fit05[0] is not None:
            verdict = "same" if sm.same(fit10[0], fit05[0]) else "DIFFERENT"
        else:
            verdict = "same kind" if hows10 == hows05 else "DIFFERENT kind"
        out.append({"stats": key, "verdict": verdict, "how_10": ",".join(sorted(hows10)),
                    "how_05": ",".join(sorted(hows05))})
    sources.write_tsv(sources.TABLES / "statmap_tree10_vs_05.tsv", ["stats", "verdict", "how_10", "how_05"], out)
    import collections
    print("vs 0.5:", collections.Counter(r["verdict"] for r in out))


if __name__ == "__main__":
    stage = sys.argv[1]
    {"join": join, "derive": derive}[stage]()
