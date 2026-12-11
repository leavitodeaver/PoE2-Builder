r"""ENGINE1 (10 Dec 2026): derive builder/engine2/tables/statmap_affix.tsv, the stat id -> PoB-form modifier table for item
affixes (scratch/engine0/PLAN.md section 5).

Three stages, each a subcommand (run from the worktree root, `python -X utf8 tools/engine2/derive_statmap.py <stage>`):

  join     Mods.json affixes (Domain 1, GenerationType 1 prefix / 2 suffix) x PoB's Data/ModItem.lua (same mod Id) x the
           game's English stat descriptions: every ModItem line is matched to the description variant that renders it,
           which gives the stats behind each of its numbers. Writes scratch-free tests/fixtures/engine2/affix_join.json
           and the list of lines to parse (lines.json: each line at its low end, high end, and one variant per stat
           with only that stat moved, rendered by the game's own description).
  (probe)  tools/engine2/probe_parse.py, through the probe server, parses lines.json with PoB's modLib.parseMod and
           writes tests/fixtures/engine2/pob_parse.json (PoB pin inside).
  derive   reads both fixtures and writes builder/engine2/tables/statmap_affix.tsv.

Pure Python; no PoB.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from builder.engine2 import statdesc  # noqa: E402

SNAPSHOT = "snapshot-26744644"
TABLES = ROOT / "data" / SNAPSHOT / "tables"
STAT_DIR = ROOT / "data" / SNAPSHOT / "files" / "data" / "statdescriptions"
MODITEM = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "ModItem.lua"
PIN = ROOT / "engine" / "pob-pin.json"
FIX = ROOT / "tests" / "fixtures" / "engine2"
COVERAGE = Path("C:/PROJECTS/PoE2 Builder/scratch/manager/progress/verify/main175_report.json")
AUDIT = Path("C:/PROJECTS/PoE2 Builder/scratch/manager/pobaudit")
# Later re-checks override the first audit of the same template (POBA2 re-read POBA1's, POBA2B re-read POBA3's).
AUDIT_FILES = ["POBA1_results.tsv", "POBA2_results.tsv", "POBA3_results.tsv", "POBA4_results.tsv",
               "POBA1_by_POBA2_results.tsv", "POBA3_by_POBA2B_results.tsv"]

RANGE = re.compile(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)")
ENTRY = re.compile(r'^\t\["([^"]+)"\] = \{(.*)\},?\s*$')
STRING = re.compile(r'(\w+\s*=\s*)?"((?:[^"\\]|\\.)*)"')


def roll(text: str, end: str) -> str:
    return RANGE.sub(lambda m: m.group(1) if end == "lo" else m.group(2), text)


def moditem() -> dict[str, dict]:
    """PoB's ModItem.lua: mod Id -> {type, lines, statOrder}."""
    out = {}
    for raw in MODITEM.read_text(encoding="utf-8").splitlines():
        m = ENTRY.match(raw)
        if not m:
            continue
        body = m.group(2)
        cut = body.find("statOrder")
        head = body[:cut] if cut >= 0 else body
        lines = [s.group(2).replace('\\"', '"') for s in STRING.finditer(head) if not s.group(1)]
        typ = re.search(r'type = "(\w+)"', body)
        order = re.search(r"statOrder = \{([^}]*)\}", body)
        out[m.group(1)] = {"type": typ.group(1) if typ else None, "lines": lines,
                           "statOrder": [int(x) for x in re.findall(r"\d+", order.group(1))] if order else []}
    return out


def stats_table() -> list[dict]:
    return json.loads((TABLES / "Stats.json").read_text(encoding="utf-8"))


def affixes(stats: list[dict]) -> dict[str, dict]:
    """Mods.json rows with Domain 1 and GenerationType 1 / 2: Id -> {gen, stats: [[id, lo, hi], ...]}."""
    out = {}
    for row in json.loads((TABLES / "Mods.json").read_text(encoding="utf-8")):
        if row["Domain"] != 1 or row["GenerationType"] not in (1, 2):
            continue
        st = []
        for k in range(1, 9):
            ref = row.get(f"Stat{k}")
            if ref is None:
                continue
            lo, hi = row.get(f"Stat{k}Value") or [0, 0]
            st.append([stats[ref]["Id"], lo, hi])
        out[row["Id"]] = {"gen": "prefix" if row["GenerationType"] == 1 else "suffix", "stats": st}
    return out


def coverage_lines() -> dict[str, list[dict]]:
    """The coverage report's affix records (source 'Item <Id>'): Id -> [{line, status, template}]."""
    out: dict[str, list[dict]] = {}
    for rec in json.loads(COVERAGE.read_text(encoding="utf-8"))["records"]:
        if rec.get("source_kind") != "affix" or not rec["source"].startswith("Item "):
            continue
        mod_id = rec["source"][5:].split(" (")[0]
        out.setdefault(mod_id, []).append({"line": rec["line"], "status": rec["status"], "template": rec["template"],
                                           "entry": rec.get("entry")})
    return out


def audit_verdicts() -> dict[str, dict]:
    """template -> {verdict, file, rank, pob_mods, fix} from the PoB audit (POBA1-4 and their re-checks)."""
    import csv
    out = {}
    for name in AUDIT_FILES:
        with open(AUDIT / name, encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                keys = {k.lower().split(" ")[0].split("(")[0]: k for k in row}
                verdict = (row.get(keys.get("verdict", "verdict")) or "").strip()
                out[row["template"]] = {
                    "verdict": verdict, "class": verdict_class(verdict), "file": name, "rank": row.get("rank"),
                    "pob_mods": row.get(keys.get("pob_mods")) or row.get("PoB mod(s)") or "",
                    "fix": row.get("fix_or_routed") or row.get("fix_sha_or_routed") or row.get("fix SHA or routed-to") or ""}
    return out


def verdict_class(verdict: str) -> str:
    """RIGHT, WRONG (over / under / scope / value / silent zero), CONDITION, NOT-PoB (not on PoB), or OTHER."""
    v = verdict.upper()
    if v.startswith("RIGHT"):
        return "RIGHT"
    if v.startswith("NOT"):
        return "NOT-POB"
    if v.startswith("CONDITION"):
        return "CONDITION"
    if any(w in v for w in ("OVERCOUNT", "UNDERCOUNT", "WRONG", "VALUE", "SILENT")):
        return "WRONG"
    return "OTHER"


def describe_index():
    return statdesc.load(str(STAT_DIR))


def match_line(line: str, mod_stats: list[list], index) -> list[dict]:
    """Every description variant rendering `line` from the mod's stats, with the stat values read back."""
    ids = [s[0] for s in mod_stats]
    fallback = {s[0]: s[1] for s in mod_stats}
    found = []
    for m in statdesc.match(line, ids, index, fallback):
        found.append({"stats": list(m.desc.stats), "values": m.values, "shown": m.shown, "text": m.variant.text,
                      "variant": m.variant_no, "pinned": m.pinned,
                      "handlers": m.variant.handlers, "unknown": m.unknown, "file": m.desc.file, "at": m.desc.line_no,
                      "in_mod": [s for s in m.desc.stats if s in ids]})
    return found


def pick(found: list[dict], mod_stats: list[list], end: str) -> list[dict]:
    """Drop duplicate matches (the same stats and values from two blocks), then prefer those whose values lie in the
    mod's own range (e.g. a 'Gain' variant over a negated one)."""
    out, seen = [], set()
    for x in found:
        key = (tuple(x["stats"]), tuple(sorted(x["values"].items())))
        if key not in seen:
            seen.add(key)
            out.append(x)
    rng = {s: (min(lo, hi), max(lo, hi)) for s, lo, hi in mod_stats}

    def inside(x):
        return all(rng[s][0] - 1e-6 <= v <= rng[s][1] + 1e-6 for s, v in x["values"].items() if s in rng)

    good = [x for x in out if inside(x)]
    return good or out


def join() -> None:
    stats = stats_table()
    by_id = {s["Id"]: s for s in stats}
    aff, items, cov = affixes(stats), moditem(), coverage_lines()
    index = describe_index()
    mods, lines_to_parse = {}, set()
    for mod_id in sorted(set(aff) | set(items)):
        game, pob = aff.get(mod_id), items.get(mod_id)
        rec = {"id": mod_id, "in_game": game is not None, "in_pob": pob is not None,
               "gen": game["gen"] if game else None, "stats": game["stats"] if game else [],
               "pob_type": pob["type"] if pob else None, "lines": []}
        texts = pob["lines"] if pob else []
        for i, text in enumerate(texts):
            entry = {"text": text}
            for end in ("lo", "hi"):
                rolled = roll(text, end)
                entry[end] = rolled
                lines_to_parse.add(rolled)
                entry[end + "_match"] = pick(match_line(rolled, rec["stats"], index), rec["stats"], end) if game else []
            rec["lines"].append(entry)
        # A description whose English text holds a line break is two ModItem lines: match the pair, both lines get it.
        for i in range(len(rec["lines"]) - 1):
            a, b = rec["lines"][i], rec["lines"][i + 1]
            if a["hi_match"] and b["hi_match"] or not game:
                continue
            for end in ("lo", "hi"):
                found = pick(match_line(a[end] + "\n" + b[end], rec["stats"], index), rec["stats"], end)
                if found:
                    for x in found:
                        x["joined"] = [i, i + 1]
                    a[end + "_match"] = b[end + "_match"] = found
                    lines_to_parse.add(a[end] + " " + b[end])  # (PoB's Item.lua reads the pair joined)
        rec["coverage"] = cov.get(mod_id, [])
        # Render the per-stat variants (each stat alone at its other end, or doubled if fixed) for the slope reading.
        if game:
            for v in mod_variants(rec, index):
                lines_to_parse.update(v["lines"])
        mods[mod_id] = slim(rec)
    meta = {"snapshot": SNAPSHOT, "moditem": str(MODITEM.relative_to(ROOT)).replace("\\", "/"),
            "pob_pin": json.loads(PIN.read_text(encoding="utf-8")),
            "stat_info": {s: {k: by_id[s][k] for k in ("Semantic", "IsLocal", "IsWeaponLocal")}
                          for m in mods.values() for s, _, _ in m["stats"] if s in by_id}}
    FIX.mkdir(parents=True, exist_ok=True)
    (FIX / "affix_join.json").write_text(json.dumps({"meta": meta, "mods": mods}, sort_keys=True,
                                                    separators=(",", ":")), encoding="utf-8")
    (FIX / "lines.json").write_text(json.dumps(sorted(lines_to_parse), indent=0), encoding="utf-8")
    summary(mods)
    print("lines to parse:", len(lines_to_parse))


def mod_variants(rec: dict, index) -> list[dict]:
    used = {(x["file"], x["at"]) for line in rec["lines"] for x in line["hi_match"] + line["lo_match"]}
    return variants(rec["stats"], index, used)


KEEP = ("stats", "values", "variant", "joined", "file", "at")


def slim(rec: dict) -> dict:
    """The fixture keeps what the proof needs: per line its text, both rolls and the match (block, values, variant)."""
    for line in rec["lines"]:
        for end in ("lo", "hi"):
            line[end + "_match"] = [{k: x[k] for k in KEEP if k in x} for x in line[end + "_match"]]
    rec["coverage"] = [{k: c[k] for k in ("line", "status", "entry")} for c in rec["coverage"]]
    return rec


def variants(mod_stats: list[list], index, used: set | None = None) -> list[dict]:
    """Stat value sets for the slope reading, each with the lines the game's descriptions render for it:
    base = every stat at its low end; one per stat: that stat at its high end (or, when its range is one value v,
    at 2v, or 1 if v is 0), the rest low; and all at the high end."""
    base = {s: float(lo) for s, lo, _ in mod_stats}
    sets = [("lo", dict(base))]
    for s, lo, hi in mod_stats:
        alt = float(hi) if hi != lo else (2.0 * lo if lo else 1.0)
        sets.append(("move:" + s, {**base, s: alt}))
    sets.append(("hi", {s: float(hi) for s, _, hi in mod_stats}))
    out = []
    for name, vals in sets:
        out.append({"name": name, "values": vals, "lines": render(vals, index, used or set())})
    return out


def render(values: dict[str, float], index, used: set) -> list[str]:
    """The lines the game's descriptions show for `values`: per stat, the block that matched PoB's line (`used`: (file,
    line) pairs), else the first block naming the stat."""
    seen, out = set(), []
    for stat in values:
        blocks = index.get(stat, [])
        chosen = [d for d in blocks if (d.file, d.line_no) in used] or blocks[:1]
        for desc in chosen:
            if id(desc) in seen:
                continue
            seen.add(id(desc))
            line = statdesc.render_desc(desc, values)
            if line is not None:
                parts = line.split("\n")
                out.extend(parts)
                out.extend(" ".join(parts[i:i + 2]) for i in range(len(parts) - 1))  # (Item.lua's joined reading)
    return out


def summary(mods: dict) -> None:
    import collections
    c = collections.Counter()
    for m in mods.values():
        c["game" if m["in_game"] else "-"] += 1
        c["pob" if m["in_pob"] else "-pob"] += 0
        if m["in_game"] and m["in_pob"]:
            c["both"] += 1
            for line in m["lines"]:
                c["lines"] += 1
                c["lo_matched" if line["lo_match"] else "lo_unmatched"] += 1
                c["hi_matched" if line["hi_match"] else "hi_unmatched"] += 1
                if len(line["hi_match"]) > 1:
                    c["hi_ambiguous"] += 1
        elif m["in_pob"]:
            c["pob_only"] += 1
        else:
            c["game_only"] += 1
    print(dict(c))


# ---------------------------------------------------------------------------------------------------------------
# derive


def units_of(mod: dict, index) -> list[tuple]:
    """The mod's description blocks: (Description, [ModItem line places]) from PoB's lines, or for a mod PoB doesn't
    have, from the blocks its stats render through (no ModItem line)."""
    out, taken = [], set()
    for i, line in enumerate(mod["lines"]):
        if i in taken:
            continue
        m = line["hi_match"][0]
        places = m.get("joined") or [i]
        taken.update(places)
        desc = next(d for d in index[m["stats"][0]] if (d.file, d.line_no) == (m["file"], m["at"]))
        out.append((desc, places))
    if not mod["in_pob"]:
        seen = set()
        for sid, _, _ in mod["stats"]:
            for desc in index.get(sid, [])[:1]:
                if id(desc) not in seen:
                    seen.add(id(desc))
                    out.append((desc, []))
    return out


def sm_reading(parts, parse):
    from builder.engine2.statmap import pob_reading
    return pob_reading(parts, parse)


def unit_points(mod: dict, desc, places: list[int], parse: dict, index, unrecorded: list | None = None) -> list[dict]:
    """Every recorded reading of one block: {values (read back from the line), texts, parses, source}. PoB's lines
    whose reading isn't recorded go to `unrecorded`."""
    unrecorded = [] if unrecorded is None else unrecorded
    ids = [s[0] for s in mod["stats"]]
    fallback = {s[0]: s[1] for s in mod["stats"]}
    out = []
    for end in ("lo", "hi"):
        if not places:
            break
        m = mod["lines"][places[0]][end + "_match"][0]
        texts = [mod["lines"][j][end] for j in places]
        parses = sm_reading(texts, parse)
        if parses is None:
            unrecorded.append(texts)
            continue
        out.append({"values": m["values"], "texts": texts, "parses": parses, "source": "pob:" + end,
                    "variant": m["variant"]})
    for var in mod_variants(mod, index):
        text, number = statdesc.render_variant(desc, var["values"])
        if text is None:
            continue
        parts = text.split("\n")
        parses = sm_reading(parts, parse)
        if parses is None:
            continue
        # read back through the variant that rendered it (another may show the same text: "+3.5%" at exactly 3)
        found = [x for x in statdesc.match(text, ids, index, fallback) if x.desc is desc and x.variant_no == number]
        if not found:
            continue
        out.append({"values": found[0].values, "texts": parts, "parses": parses,
                    "source": "render:" + var["name"], "variant": found[0].variant_no})
    return out


def derive() -> None:
    from builder.engine2 import statmap as sm
    join_doc = json.loads((FIX / "affix_join.json").read_text(encoding="utf-8"))
    parse_doc = json.loads((FIX / "pob_parse.json").read_text(encoding="utf-8"))
    parse = parse_doc["full"]
    index = describe_index()
    verdicts = audit_verdicts()
    info = {s["Id"]: s for s in stats_table()}
    mf, kf = sm.flag_names()
    blocks: dict[str, dict] = {}
    for mod_id, mod in sorted(join_doc["mods"].items()):
        if not mod["in_game"]:
            continue
        in_block = set()
        for desc, places in units_of(mod, index):
            key = " + ".join(desc.stats)
            in_block.update(desc.stats)
            b = blocks.setdefault(key, {"desc": desc, "mods": {}})
            unrec: list = []
            points = unit_points(mod, desc, places, parse, index, unrec)
            texts = [mod["lines"][j]["text"] for j in places]
            b["mods"][mod_id] = {"points": points, "templates": [sm.template(t) for t in texts], "texts": texts,
                                 "unrecorded": bool(unrec)}
        for sid, lo, hi in mod["stats"]:  # a stat no line shows (no description, or hidden at these values)
            if sid not in in_block:
                desc = next(iter(index.get(sid, [])), None)
                key = " + ".join(desc.stats) if desc else sid
                b = blocks.setdefault(key, {"desc": desc, "mods": {}})
                b["mods"].setdefault(mod_id, {"points": [], "templates": [], "texts": [], "hidden": True,
                                              "zero": lo == 0 and hi == 0, "no_desc": desc is None})
    rows, stats_out = [], {"blocks": 0, "forms": {}, "conflicts": []}
    for key in sorted(blocks):
        b = blocks[key]
        keys = key.split(" + ")
        clusters = cluster(b["mods"], keys, sm)
        for cl in clusters:  # forms read only from mods PoB's ModItem.lua lacks (today's game data, PoB's parser)
            if cl["mods"] and all(not join_doc["mods"][m]["in_pob"] for m in cl["mods"]):
                cl["note"] = "game-only mods (not in PoB's ModItem.lua): read from the game's own text" + (
                    "; " + cl["note"] if cl.get("note") else "")
        stats_out["blocks"] += 1
        if len([c for c in clusters if "variant" not in c]) > 1:
            stats_out["conflicts"].append(key)
        for letter, cl in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", clusters):
            mods = sorted(cl["mods"])
            tpl = sorted({t for m in mods for t in b["mods"][m]["templates"]})
            base = {"stats": key, "semantic": ",".join(str(info[s]["Semantic"]) if s in info else "?" for s in keys),
                    "is_local": ",".join(str(int(info[s]["IsLocal"])) if s in info else "?" for s in keys),
                    "is_weapon_local": ",".join(str(int(info[s]["IsWeaponLocal"])) if s in info else "?" for s in keys),
                    "form": letter, "variant": cl.get("variant", ""), "evidence": cl.get("evidence", ""),
                    "conflict": "yes" if len([c for c in clusters if "variant" not in c]) > 1 else "",
                    "from_mods": ",".join(mods), "n_mods": str(len(mods)), "templates": "|".join(tpl),
                    "verdicts": "|".join(verdicts[t]["class"] if t in verdicts else "none" for t in tpl),
                    "desc": f"{b['desc'].file}:{b['desc'].line_no}" if b["desc"] else "", "note": cl.get("note", "")}
            stats_out["forms"][cl["how"]] = stats_out["forms"].get(cl["how"], 0) + 1
            if cl["how"] in ("special", "unparsed", "unrecorded"):
                rows.append({**base, "how": cl["how"], "mod_no": ""})
                continue
            if not cl["forms"]:  # (ENGINE2) PoB reads the line to NO modifier: a list, nothing in it, nothing left over
                rows.append({**base, "how": "empty", "mod_no": "", "note": "PoB parses the line to NO modifier "
                             "(an empty list, nothing left over): display text, or a line Item.lua acts on by its "
                             "text" + ("; " + base["note"] if base["note"] else "")})
                stats_out["forms"]["empty"] = stats_out["forms"].get("empty", 0) + 1
                continue
            for i, form in enumerate(cl["forms"]):
                rows.append({**base, "how": "multi" if len(keys) > 1 else "single", "mod_no": str(i),
                             "name": form["name"], "type": form["type"], "flags": str(form["flags"]),
                             "flag_names": sm.name_bits(form["flags"], mf),
                             "keyword_flags": str(form["keywordFlags"]),
                             "keyword_flag_names": sm.name_bits(form["keywordFlags"], kf),
                             "value": json.dumps(form["value"], sort_keys=True),
                             "tags": json.dumps(form["tags"], sort_keys=True),
                             "fields": json.dumps(form["fields"], sort_keys=True) if form["fields"] else ""})
    sm.write_table(rows)
    write_wrong(join_doc, verdicts, sm)
    (ROOT / "builder" / "engine2" / "tables" / "statmap_affix.summary.json").write_text(
        json.dumps({"snapshot": SNAPSHOT, "pob_pin": parse_doc["pob_pin"]["commit"], "rows": len(rows), **stats_out},
                   indent=1), encoding="utf-8")
    print("rows", len(rows), "blocks", stats_out["blocks"], stats_out["forms"], "conflicts", len(stats_out["conflicts"]))


WRONG_COLUMNS = ["template", "verdict_class", "verdict", "audit", "fix_or_routed", "ledger_entries", "coverage_status",
                 "lines", "mods"]


def write_wrong(join_doc: dict, verdicts: dict, sm) -> None:
    """builder/engine2/tables/statmap_affix_wrong.tsv: every affix template the audit didn't mark RIGHT, with the audit's verdict,
    its fix commit or routing, and the ledger entries the coverage report applies to its lines. The table still mirrors
    PoB's parse for these (the ledger corrects it, PLAN 3.2); this list is where the corrections are found."""
    by_t: dict[str, dict] = {}
    for mod_id, mod in join_doc["mods"].items():
        cov = {c["line"]: c for c in mod["coverage"]}
        for line in mod["lines"]:
            t = sm.template(line["text"])
            v = verdicts.get(t)
            if not v or v["class"] == "RIGHT":
                continue
            row = by_t.setdefault(t, {"template": t, "verdict_class": v["class"], "verdict": v["verdict"],
                                      "audit": f"{v['file']} rank {v['rank']}", "fix_or_routed": v["fix"],
                                      "ledger_entries": set(), "coverage_status": set(), "lines": 0, "mods": set()})
            row["lines"] += 1
            row["mods"].add(mod_id)
            c = cov.get(line["text"])
            if c:
                row["coverage_status"].add(c["status"])
                if c.get("entry"):
                    row["ledger_entries"].add(c["entry"])
    out = []
    for t in sorted(by_t):
        r = by_t[t]
        out.append({**r, "ledger_entries": ",".join(sorted(r["ledger_entries"])),
                    "coverage_status": ",".join(sorted(r["coverage_status"])), "lines": str(r["lines"]),
                    "mods": ",".join(sorted(r["mods"])),
                    "verdict": " ".join(r["verdict"].split())[:400], "fix_or_routed": " ".join(r["fix_or_routed"].split())})
    path = ROOT / "builder" / "engine2" / "tables" / "statmap_affix_wrong.tsv"
    lines = ["\t".join(WRONG_COLUMNS)] + ["\t".join(sm.cell(r[k]) for k in WRONG_COLUMNS) for r in out]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("wrong / condition / other templates:", len(out))


def cluster(mods: dict, keys: list[str], sm) -> list[dict]:
    """Group one block's mods by the form their PoB parses follow. First one joint fit over every mod's points; when
    that fails, each mod's own fit, merged where one form reproduces another mod's points. A mod PoB doesn't parse
    (its PoB lines unsupported) is its own `unparsed` group; one whose parse isn't linear is `special`."""
    groups: list[dict] = []
    fit_pts: dict[str, list] = {}
    gaps: set[str] = set()  # rendered lines (values no affix of this block rolls) PoB leaves unsupported
    zero: list[str] = []
    for mod_id, m in mods.items():
        if m.get("zero") and any(not x.get("zero") for x in mods.values()):
            zero.append(mod_id)  # a stat at 0 makes no line and no modifier; other mods give the block's form
            continue
        if m.get("unrecorded"):
            add_group(groups, "unrecorded", mod_id, note="PoB reads these two lines joined (Item.lua 1239-1251); "
                      "that reading isn't recorded yet: re-record and re-derive")
            continue
        if m.get("hidden") or not m["points"]:
            why = ("the stat is 0 on every affix carrying it: no line, nothing to parse" if m.get("zero") else
                   "the stat has no English description: it makes no line, so PoB has nothing to parse"
                   if m.get("no_desc") else "the stat makes no line at these values: nothing for PoB to parse")
            add_group(groups, "unparsed", mod_id, note=why)
            continue
        sup = [all(p["supported"] for p in pt["parses"]) for pt in m["points"]]
        pob_sup = [s for s, pt in zip(sup, m["points"]) if pt["source"].startswith("pob:")] or sup
        if not any(pob_sup):
            add_group(groups, "unparsed", mod_id, note="PoB's parseMod leaves the line unsupported")
            continue
        pts = [(pt["values"], [sm.canon(x) for p in pt["parses"] for x in p["mods"]], pt["variant"])
               for s, pt in zip(sup, m["points"]) if s]
        fit_pts[mod_id] = pts
        for s, pt in zip(sup, m["points"]):
            if not s:
                gaps.update(pt["texts"])
    if fit_pts:
        joint = [p for pts in fit_pts.values() for p in pts]
        forms, why = sm.fit_block([p[:2] for p in joint], keys)
        by_variant = {}
        for mod_id, pts in fit_pts.items():
            for p in pts:
                by_variant.setdefault(p[2], {"pts": [], "mods": set()})
                by_variant[p[2]]["pts"].append(p[:2])
                by_variant[p[2]]["mods"].add(mod_id)
        split = None
        if forms is None and len(by_variant) > 1:
            # PoB parses the game's text, and the game picks the text variant by the stat values: one form per variant
            split = {v: sm.fit_block(g["pts"], keys)[0] for v, g in by_variant.items()}
            if any(f is None for f in split.values()):
                split = None
        if forms is not None:
            groups.append({"how": "fit", "forms": forms, "mods": set(fit_pts), "evidence": evidence(joint)})
        elif split is not None:
            for v in sorted(split):
                groups.append({"how": "fit", "forms": split[v], "mods": by_variant[v]["mods"], "variant": str(v),
                               "evidence": evidence(by_variant[v]["pts"])})
        else:
            for mod_id, pts in fit_pts.items():
                pts = [p[:2] for p in pts]
                home = next((g for g in groups if g["how"] == "fit" and reproduces(g["forms"], pts, sm)), None)
                if home:
                    home["mods"].add(mod_id)
                    home["evidence"] = evidence(home.setdefault("pts", []) + pts)
                    home["pts"] += pts
                    continue
                forms, why = sm.fit_block(pts, keys)
                if forms is None:
                    add_group(groups, "special", mod_id, note=why)
                else:
                    groups.append({"how": "fit", "forms": forms, "mods": {mod_id}, "pts": list(pts),
                                   "evidence": evidence(pts)})
    if gaps:
        for g in groups:
            if g["how"] == "fit":
                g["note"] = "PoB leaves unsupported at another value: " + "; ".join(sorted(gaps)[:3])
    order = {"fit": 0, "special": 1, "unparsed": 2, "unrecorded": 3}
    groups.sort(key=lambda g: (order[g["how"]], -len(g["mods"])))
    if zero and groups:
        groups[0]["note"] = (groups[0].get("note", "") + "; " if groups[0].get("note") else "") + \
            "also on these mods at 0 (no line, no modifier): " + ",".join(sorted(zero))
    return groups


def evidence(pts: list) -> str:
    """How many distinct stat value sets the form was verified on (a form seen at 2 always fits a line)."""
    return str(len({tuple(sorted(p[0].items())) for p in pts}))


def add_group(groups: list[dict], how: str, mod_id: str, note: str) -> None:
    for g in groups:
        if g["how"] == how and g.get("note") == note:
            g["mods"].add(mod_id)
            return
    groups.append({"how": how, "mods": {mod_id}, "note": note})


def reproduces(forms: list[dict], pts: list, sm) -> bool:
    return all(sm.same([sm.evaluate(f, vals) for f in forms], mods) for vals, mods in pts)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "join"
    if stage == "join":
        join()
    elif stage == "derive":
        derive()
    else:
        raise SystemExit(f"unknown stage {stage!r}")
