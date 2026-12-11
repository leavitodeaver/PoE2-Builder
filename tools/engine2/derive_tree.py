r"""ENGINE2 (10 Dec 2026): derive builder/engine2/tables/statmap_tree.tsv, the stat id -> PoB-form modifier table for
passive tree and ascendancy nodes, by ENGINE1's method (tools/engine2/derive_statmap.py; PLAN.md A1).

Stages (run from the worktree root, `python -X utf8 tools/engine2/derive_tree.py <stage>`):

  join     PoB's tree (vendor TreeData/0_5/tree.json, the version PoB's builds load) x the game's PassiveSkills
           (joined by PoB's stringId = PassiveSkills.Id; class-switch and attribute options by their graph id) x the
           game's passive stat descriptions (passive_skill_stat_descriptions.csd, which includes stat_descriptions.csd).
           Every PoB node line is matched to the description variant that renders it from the node's own stats.
           Nodes on today's game graph (metadata/passiveskillgraph.psg) that PoB's tree lacks join as game-only.
           Writes tests/fixtures/engine2/tree_join.json, tree_lines.json (texts for parseMod) and tree_nodes.json
           (each node's lines, for PoB's own ProcessStats).
  (probe)  tools/engine2/probe_tree.py records PoB's reading once (tests/fixtures/engine2/tree_parse.json).
  derive   writes builder/engine2/tables/statmap_tree.tsv, statmap_tree_special.tsv (lines with no game stat behind
           them), statmap_tree_wrong.tsv (non-RIGHT audit templates), statmap_tree_vs_affix.tsv (blocks both tables
           hold, compared) and statmap_tree.summary.json.
Pure Python; no PoB.
"""

from __future__ import annotations

import dataclasses
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import derive_statmap as ds  # noqa: E402  (ENGINE1's join / fit / cluster helpers)

from builder.data.liveness import graph_nodes  # noqa: E402
from builder.engine2 import sources, statdesc  # noqa: E402
from builder.engine2 import statmap as sm  # noqa: E402

SNAPSHOT = ds.SNAPSHOT
TREE = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "TreeData" / "0_5" / "tree.json"
PSG = ROOT / "data" / SNAPSHOT / "files" / "metadata" / "passiveskillgraph.psg"
FILES = ("passive_skill_stat_descriptions.csd", "stat_descriptions.csd")
TREE_KINDS = ("notable", "small", "keystone", "ascendancy", "jewel socket")
FIX = sources.FIX
OUT = sources.TABLES / "statmap_tree.tsv"
MAX_JOIN = 8  # a game description shown over up to this many tree lines (Runic Meridians: 6)


BULLET = re.compile(r"(^|\n)•\s*")


@lru_cache(maxsize=1)
def index():
    """The passive descriptions, with the list bullets ("• ") a multi-line text starts its lines with taken out:
    PoB's tree.json holds those lines without them (e.g. Wildsurge Incantation's "deal 50% more damage"), so the game's
    text is matched, and rendered for parsing, as PoB's tree shows it."""
    raw = statdesc.load(str(ds.STAT_DIR), FILES)
    memo: dict[int, statdesc.Description] = {}

    def bare(d):
        if id(d) not in memo:
            memo[id(d)] = dataclasses.replace(d, variants=[dataclasses.replace(v, text=BULLET.sub(r"\1", v.text))
                                                           for v in d.variants])
        return memo[id(d)]
    return {sid: [bare(d) for d in descs] for sid, descs in raw.items()}


def game_rows() -> tuple[dict, dict]:
    stats = ds.stats_table()
    by_id, by_gid = {}, {}
    for p in json.loads((ds.TABLES / "PassiveSkills.json").read_text(encoding="utf-8")):
        vals = [p.get(f"Stat{i}Value") or 0 for i in range(1, 8)]
        rec = {"id": p["Id"], "gid": p["PassiveSkillGraphId"], "name": p["Name"],
               "stats": [[stats[ref]["Id"], v, v] for ref, v in zip(p["Stats"], vals)],
               "granted_skill": p.get("GrantedSkill"), "skill_points": p.get("SkillPointsGranted") or 0,
               "ascendancy": p.get("Ascendancy"), "keystone": p.get("IsKeystone"), "notable": p.get("IsNotable")}
        by_id[p["Id"]] = rec
        by_gid.setdefault(p["PassiveSkillGraphId"], rec)
    return by_id, by_gid


def node_kind(n: dict) -> str:
    if n.get("isKeystone"):
        return "keystone"
    if n.get("ascendancyName"):
        return "ascendancy"
    if n.get("isNotable"):
        return "notable"
    if n.get("isJewelSocket"):
        return "jewel socket"
    if n.get("isAttribute"):
        return "attribute"
    return "small"


def split_lines(lines: list[str]) -> list[str]:
    """ProcessStats 482-490: a line holding a line break is split into its lines first."""
    return [part for line in lines for part in line.split("\n")]


def pob_units() -> dict[str, dict]:
    """PoB's tree nodes and their option sub-nodes: unit id -> {name, kind, gid, sid, parts}."""
    tree = json.loads(TREE.read_text(encoding="utf-8"))
    out = {}
    for n in tree["nodes"].values():
        if "stringId" not in n:
            continue
        out["node:" + n["stringId"]] = {"name": n.get("name", ""), "kind": node_kind(n), "gid": n["skill"],
                                        "sid": n["stringId"], "parts": split_lines(n.get("stats") or []),
                                        "ascendancy": n.get("ascendancyName")}
        opts = n.get("options")
        for key, o in (opts.items() if isinstance(opts, dict) else enumerate(opts or [])):
            if "stats" not in o or "id" not in o:
                continue
            out[f"option:{o['id']}"] = {"name": o.get("name", n.get("name", "")), "kind": "option",
                                        "gid": o["id"], "sid": None, "parts": split_lines(o["stats"]),
                                        "option_of": n["stringId"], "for": key if isinstance(key, str) else None,
                                        "label": f"{n.get('name', '')} ({o.get('name', '')})"}
    return out


def match_parts(parts: list[str], stats: list[list], idx) -> list[list[dict]]:
    """Per line: the description matches that render it. A game description holding line breaks is shown over
    several tree lines: consecutive lines are tried joined by '\n' first (longest first); all of them get the match,
    marked `joined`."""
    out: list[list[dict]] = [[] for _ in parts]
    i = 0
    while i < len(parts):
        got = None
        for k in range(min(MAX_JOIN, len(parts) - i), 1, -1):
            found = ds.pick(ds.match_line("\n".join(parts[i:i + k]), stats, idx), stats, "hi")
            if found:
                got = (k, found)
                break
        if got:
            k, found = got
            for x in found:
                x["joined"] = list(range(i, i + k))
            for j in range(i, i + k):
                out[j] = found
            i += k
            continue
        out[i] = ds.pick(ds.match_line(parts[i], stats, idx), stats, "hi") if stats else []
        i += 1
    return out


def nostat_kind(text: str, game: dict | None) -> str:
    if text.startswith("Grants Skill:") and game and game["granted_skill"] is not None:
        return "granted_skill"  # PassiveSkills.GrantedSkill (a field, not a stat)
    if "Passive Skill Point" in text and game and game["skill_points"]:
        return "skill_points"  # PassiveSkills.SkillPointsGranted
    return "unmatched"


def coverage_lines() -> dict[tuple[str, str], list[dict]]:
    """The coverage report's tree records (source kind notable / small / keystone / ascendancy / jewel socket):
    (source, line) -> records. The source is the node's name, or "<node> (<option>)" for a class-switch or attribute
    option's lines."""
    out: dict[tuple[str, str], list[dict]] = {}
    for rec in json.loads(ds.COVERAGE.read_text(encoding="utf-8"))["records"]:
        if rec.get("source_kind") in TREE_KINDS:
            out.setdefault((rec["source"], rec["line"]), []).append(
                {"line": rec["line"], "status": rec["status"], "entry": rec.get("entry"), "kind": rec["source_kind"],
                 "source": rec["source"]})
    return out


def block_renders(unit: dict, desc, idx) -> list[dict]:
    """The value sets for the slope reading (ds.variants: each stat moved alone, 2x a fixed value) and the text the
    game's description renders for each, read back through the variant that rendered it."""
    ids = [s[0] for s in unit["stats"]]
    fallback = {s[0]: s[1] for s in unit["stats"]}
    out = []
    for var in ds.variants(unit["stats"], idx, set()):
        text, number = statdesc.render_variant(desc, var["values"])
        if text is None:
            continue
        found = [x for x in statdesc.match(text, ids, idx, fallback) if x.desc is desc and x.variant_no == number]
        if not found:
            continue
        out.append({"name": var["name"], "values": found[0].values, "parts": text.split("\n"),
                    "variant": found[0].variant_no})
    return out


def join() -> None:
    idx = index()
    by_id, by_gid = game_rows()
    pob = pob_units()
    cov = coverage_lines()
    on_graph = graph_nodes(PSG.read_bytes())
    units, texts, node_lines = {}, set(), {}
    pob_gids = {u["gid"] for u in pob.values()}
    # game-only: on today's graph, with stats, not in PoB's tree (1.0 preview or placeholder nodes)
    game_only = {f"game:{r['id']}": r for gid, r in by_gid.items() if gid in on_graph and gid not in pob_gids
                 and r["stats"]}
    for uid in sorted(set(pob) | set(game_only)):
        p = pob.get(uid)
        game = (by_id.get(p["sid"]) if p and p["sid"] else by_gid.get(p["gid"]) if p else game_only[uid])
        stats = game["stats"] if game else []
        parts = p["parts"] if p else []
        rec = {"id": uid, "in_pob": p is not None, "in_game": game is not None, "game_id": game["id"] if game else None,
               "name": p["name"] if p else game["name"], "kind": p["kind"] if p else "game-only",
               "ascendancy": p.get("ascendancy") if p else game.get("ascendancy"),
               "placeholder": bool(game and "DNT" in (game["name"] or "")), "stats": stats, "lines": [],
               "blocks": [], "coverage": []}
        found_at = match_parts(parts, stats, idx)
        for part, found in zip(parts, found_at):
            rec["lines"].append({"text": part, "matched": bool(found)})
        taken = set()
        for i, line in enumerate(rec["lines"]):
            if i in taken:
                continue
            if not found_at[i]:
                rec["blocks"].append({"key": "", "places": [i], "kind": nostat_kind(line["text"], game)})
                taken.add(i)
                continue
            m = found_at[i][0]
            places = m.get("joined") or [i]
            taken.update(places)
            rec["blocks"].append({"key": " + ".join(m["stats"]), "places": places, "kind": "stat",
                                  "values": m["values"], "variant": m["variant"], "file": m["file"], "at": m["at"]})
        seen_cov = set()
        for part in parts:  # (the report repeats a record per node of the same name: kept once per unit)
            for c in cov.get((p["label"] if p and p.get("label") else rec["name"], part), []):
                k = json.dumps(c, sort_keys=True)
                if k not in seen_cov:
                    seen_cov.add(k)
                    rec["coverage"].append(c)
        if p:
            node_lines[uid] = parts
            texts.update(parts)
            texts.update(sources.tree_joins(parts))
        for desc in unit_descs(rec, idx):
            for r in block_renders(rec, desc, idx):
                texts.update(r["parts"])
                texts.update(sources.tree_joins(r["parts"]))
        units[uid] = rec
    joined = {(c["source"], c["line"]) for u in units.values() for c in u["coverage"]}
    unjoined = sorted({k for k, recs in cov.items() if (k[0], k[1]) not in joined})
    stat_ids = {s for u in units.values() for s, _, _ in u["stats"]}
    info = {s["Id"]: s for s in ds.stats_table() if s["Id"] in stat_ids}
    meta = {"snapshot": SNAPSHOT, "tree": str(TREE.relative_to(ROOT)).replace("\\", "/"), "files": FILES,
            "coverage_unjoined": [{"source": k[0], "line": k[1], "status": sorted({c["status"] for c in cov[k]})}
                                  for k in unjoined],
            "pob_pin": json.loads(ds.PIN.read_text(encoding="utf-8")),
            "stat_info": {s: {k: info[s][k] for k in ("Semantic", "IsLocal", "IsWeaponLocal")} for s in info}}
    FIX.mkdir(parents=True, exist_ok=True)
    (FIX / "tree_join.json").write_text(json.dumps({"meta": meta, "units": units}, sort_keys=True,
                                                   separators=(",", ":")), encoding="utf-8")
    (FIX / "tree_lines.json").write_text(json.dumps(sorted(texts), indent=0), encoding="utf-8")
    (FIX / "tree_nodes.json").write_text(json.dumps(node_lines, indent=0, sort_keys=True), encoding="utf-8")
    import collections
    c = collections.Counter()
    for u in units.values():
        c["units_pob" if u["in_pob"] else "units_game_only"] += 1
        for b in u["blocks"]:
            c["block:" + b["kind"]] += 1
    print(dict(c), "texts", len(texts))


def unit_descs(unit: dict, idx) -> list:
    """The unit's description blocks: those its PoB lines matched, then (game-only units, and stats no PoB line
    shows) the first block naming each stat."""
    out, seen = [], set()
    for b in unit["blocks"]:
        if b["kind"] == "stat":
            d = desc_at(idx, b["key"].split(" + ")[0], b["file"], b["at"])
            if id(d) not in seen:
                seen.add(id(d))
                out.append(d)
    shown = {s for b in unit["blocks"] if b["kind"] == "stat" for s in b["key"].split(" + ")}
    if not unit["in_pob"]:
        for sid, _, _ in unit["stats"]:
            if sid in shown:
                continue
            for d in idx.get(sid, [])[:1]:
                if id(d) not in seen:
                    seen.add(id(d))
                    out.append(d)
    return out


def desc_at(idx, stat: str, file: str, at: int):
    return next(d for d in idx[stat] if (d.file, d.line_no) == (file, at))


# ---------------------------------------------------------------------------------------------------------------
# derive


def unit_points(unit: dict, desc, parse: dict, nodes: dict, idx) -> tuple[list[dict], bool]:
    """Every recorded reading of one block of a unit: PoB's own node reading (ProcessStats, recorded per node) and
    the rendered moved values through tree_reading. Returns (points, crossjoined)."""
    key = " + ".join(desc.stats)
    out, cross = [], False
    if unit["in_pob"]:
        groups = sources.node_groups(nodes[unit["id"]])
        owner = {p: g for g, grp in enumerate(groups) for p in grp["places"]}
        for b in unit["blocks"]:
            if b["kind"] != "stat" or b["key"] != key or (b["file"], b["at"]) != (desc.file, desc.line_no):
                continue
            gs = sorted({owner[p] for p in b["places"]})
            if any(not set(groups[g]["places"]) <= set(b["places"]) for g in gs):
                cross = True
                continue
            out.append({"values": b["values"], "texts": [unit["lines"][p]["text"] for p in b["places"]],
                        "parses": [one(sources.block_reading([groups[g] for g in gs]),
                                       [unit["lines"][p]["text"] for p in range(len(unit["lines"]))])],
                        "source": "pob:node", "variant": b["variant"]})
    for r in block_renders(unit, desc, idx):
        reading = sources.tree_reading(r["parts"], parse)
        if reading is None:
            continue
        out.append({"values": r["values"], "texts": r["parts"],
                    "parses": [one(sources.block_reading(reading), r["parts"])],
                    "source": "render:" + r["name"], "variant": r["variant"]})
    return out, cross


PARTIAL: dict[str, set] = {}  # (filled while deriving) block -> lines PoB drops from it


def one(reading: dict, texts: list[str]) -> dict:
    """A block's PoB reading as ONE parse for the fit (ENGINE1's cluster): the supported lines' modifiers together;
    the lines PoB drops are remembered for the row's note."""
    if reading["supported"] and reading["dropped"]:
        PARTIAL.setdefault(_current[0], set()).update(texts[p] for p in reading["dropped"])
    return {"supported": reading["supported"], "mods": [sources.strnums(m) for m in reading["mods"]]}


_current = [""]


def derive() -> None:
    join_doc = json.loads((FIX / "tree_join.json").read_text(encoding="utf-8"))
    rec = json.loads((FIX / "tree_parse.json").read_text(encoding="utf-8"))
    parse, nodes = rec["full"], rec["nodes"]
    idx = index()
    verdicts = ds.audit_verdicts()
    info = {s["Id"]: s for s in ds.stats_table()}
    blocks: dict[str, dict] = {}
    special = []
    for uid, unit in sorted(join_doc["units"].items()):
        in_block = set()
        for desc in unit_descs(unit, idx):
            key = " + ".join(desc.stats)
            in_block.update(desc.stats)
            b = blocks.setdefault(key, {"desc": desc, "mods": {}})
            _current[0] = key
            points, cross = unit_points(unit, desc, parse, nodes, idx)
            texts = [unit["lines"][p]["text"] for blk in unit["blocks"] if blk["key"] == key for p in blk["places"]]
            entry = {"points": points, "templates": [sm.template(t) for t in texts], "texts": texts}
            if cross and not [p for p in points if p["source"] == "pob:node"]:
                entry["crossjoin"] = True
            b["mods"][uid] = entry
        for sid, lo, hi in unit["stats"]:
            if sid not in in_block:
                desc = next(iter(idx.get(sid, [])), None)
                key = " + ".join(desc.stats) if desc else sid
                b = blocks.setdefault(key, {"desc": desc, "mods": {}})
                b["mods"].setdefault(uid, {"points": [], "templates": [], "texts": [], "hidden": True,
                                           "zero": lo == 0 and hi == 0, "no_desc": desc is None})
        if unit["in_pob"]:
            groups = sources.node_groups(nodes[uid])
            owner = {p: g for g, grp in enumerate(groups) for p in grp["places"]}
            for blk in unit["blocks"]:
                if blk["kind"] == "stat":
                    continue
                gs = sorted({owner[p] for p in blk["places"]})
                special.append({"unit": uid, "name": unit["name"], "node_kind": unit["kind"], "kind": blk["kind"],
                                "line": unit["lines"][blk["places"][0]]["text"],
                                "supported": str(all(groups[g]["supported"] for g in gs)).lower(),
                                "places": ",".join(str(p) for p in sorted({p for g in gs for p in groups[g]["places"]})),
                                "pob_mods": json.dumps([sm.canon(x) for g in gs for x in groups[g]["mods"]],
                                                       sort_keys=True)})
    rows, stats_out = make_rows(blocks, join_doc, verdicts, info)
    for row in rows:
        if row["stats"] in PARTIAL and row["how"] in ("single", "multi"):
            row["note"] = ("PARTIAL: PoB parses only some of this description's lines and drops the others (ProcessStats "
                           "adds what parses): dropped " + "; ".join(sorted(PARTIAL[row["stats"]])[:3]) +
                           ("; " + row["note"] if row["note"] else ""))
    stats_out["partial_blocks"] = sorted(PARTIAL)
    sm.write_table(rows, OUT)
    sources.write_tsv(sources.TABLES / "statmap_tree_special.tsv",
                      ["unit", "name", "node_kind", "kind", "line", "supported", "places", "pob_mods"], special)
    write_wrong(join_doc, verdicts)
    write_bridge(rec, join_doc)
    compare_affix(rows)
    (sources.TABLES / "statmap_tree.summary.json").write_text(json.dumps(
        {"snapshot": SNAPSHOT, "pob_pin": rec["pob_pin"]["commit"], "tree": join_doc["meta"]["tree"],
         "rows": len(rows), "special_lines": len(special), **stats_out}, indent=1), encoding="utf-8")
    print("rows", len(rows), "blocks", stats_out["blocks"], stats_out["forms"], "conflicts",
          len(stats_out["conflicts"]), "special lines", len(special))


def make_rows(blocks: dict, join_doc: dict, verdicts: dict, info: dict) -> tuple[list[dict], dict]:
    """ENGINE1's row writing (derive_statmap.derive), over units instead of mods."""
    mf, kf = sm.flag_names()
    rows, stats_out = [], {"blocks": 0, "forms": {}, "conflicts": [], "crossjoin_units": []}
    for key in sorted(blocks):
        b = blocks[key]
        keys = key.split(" + ")
        crossed = {u for u, m in b["mods"].items() if m.get("crossjoin")}
        stats_out["crossjoin_units"] += sorted(crossed)
        clusters = ds.cluster({u: m for u, m in b["mods"].items() if u not in crossed}, keys, sm)
        for cl in clusters:
            units = [join_doc["units"][u] for u in cl["mods"]]
            if units and all(not u["in_pob"] for u in units):
                ph = all(u["placeholder"] for u in units)
                cl["note"] = ("game-only nodes (on today's passive graph, not in PoB's tree" +
                              ("; [DNT] placeholders" if ph else "; possibly 1.0 preview: LABELLED, RE-CHECK at 1.0") +
                              "): read from the game's own text through PoB's parser" +
                              ("; " + cl["note"] if cl.get("note") else ""))
        if crossed:
            clusters.append({"how": "special", "mods": crossed, "note": "PoB's ProcessStats joined a line of this "
                             "block with a line of another block on these nodes: the node's reading is a special case"})
        stats_out["blocks"] += 1
        fits = [c for c in clusters if c["how"] == "fit" and "variant" not in c]
        if len(fits) > 1:
            stats_out["conflicts"].append(key)
        for letter, cl in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", clusters):
            mods = sorted(cl["mods"])
            tpl = sorted({t for m in mods for t in b["mods"].get(m, {}).get("templates", [])})
            base = {"stats": key, "semantic": ",".join(str(info[s]["Semantic"]) if s in info else "?" for s in keys),
                    "is_local": ",".join(str(int(info[s]["IsLocal"])) if s in info else "?" for s in keys),
                    "is_weapon_local": ",".join(str(int(info[s]["IsWeaponLocal"])) if s in info else "?" for s in keys),
                    "form": letter, "variant": cl.get("variant", ""), "evidence": cl.get("evidence", ""),
                    "conflict": "yes" if len(fits) > 1 and cl in fits else "",
                    "from_mods": ",".join(mods), "n_mods": str(len(mods)), "templates": "|".join(tpl),
                    "verdicts": "|".join(verdicts[t]["class"] if t in verdicts else "none" for t in tpl),
                    "desc": f"{b['desc'].file}:{b['desc'].line_no}" if b["desc"] else "", "note": cl.get("note", "")}
            stats_out["forms"][cl["how"]] = stats_out["forms"].get(cl["how"], 0) + 1
            if cl["how"] in ("special", "unparsed", "unrecorded"):
                rows.append({**base, "how": cl["how"], "mod_no": ""})
                continue
            if not cl["forms"]:  # PoB parses the line, to no modifier at all (ProcessStats: a list, nothing in it)
                rows.append({**base, "how": "empty", "mod_no": "", "note": "PoB parses the line to NO modifier "
                             "(an empty list, nothing left over): display text only" + ("; " + base["note"]
                                                                                       if base["note"] else "")})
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
    return rows, stats_out


WRONG_COLUMNS = ["template", "verdict_class", "verdict", "audit", "fix_or_routed", "ledger_entries", "coverage_status",
                 "lines", "units"]


def write_wrong(join_doc: dict, verdicts: dict) -> None:
    """statmap_tree_wrong.tsv: every tree template the audit didn't mark RIGHT, with its fix / routing / ledger entry.
    The table mirrors PoB on these; the ledger corrects it (PLAN 3.2)."""
    by_t: dict[str, dict] = {}
    for uid, unit in join_doc["units"].items():
        cov = {c["line"]: c for c in unit["coverage"]}
        for line in unit["lines"]:
            t = sm.template(line["text"])
            v = verdicts.get(t)
            if not v or v["class"] == "RIGHT":
                continue
            row = by_t.setdefault(t, {"template": t, "verdict_class": v["class"], "verdict": v["verdict"],
                                      "audit": f"{v['file']} rank {v['rank']}", "fix_or_routed": v["fix"],
                                      "ledger_entries": set(), "coverage_status": set(), "lines": 0, "units": set()})
            row["lines"] += 1
            row["units"].add(uid)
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
                    "units": ",".join(sorted(r["units"])), "verdict": " ".join(r["verdict"].split())[:400],
                    "fix_or_routed": " ".join(r["fix_or_routed"].split())})
    sources.write_tsv(sources.TABLES / "statmap_tree_wrong.tsv", WRONG_COLUMNS, out)
    print("tree wrong / condition / other templates:", len(out))


def write_bridge(rec: dict, join_doc: dict) -> None:
    """statmap_tree_bridge.tsv: the node lines whose parse engine/bridge.lua's parseMod wrappers change (our own
    parse corrections, recorded on POE2T19550 as `changed_by`: each wrapper's bridge.lua line). The table is derived
    from the bridge's parse (what the audit checked and what the product's PoB path reads, as ENGINE1's); this is the
    register of where that differs from PoB's own (`raw`), so PoB's own reading stays recoverable."""
    node_texts = {}
    for uid, unit in join_doc["units"].items():
        for line in unit["lines"]:
            node_texts.setdefault(line["text"], []).append(uid)
    out = []
    for text, lines in sorted(rec["changed_by"].items()):
        raw, full = rec["raw"][text], rec["full"][text]
        out.append({"text": text, "bridge_lines": ",".join(str(x) for x in lines),
                    "on_nodes": ",".join(sorted(node_texts.get(text, []))[:5]) + (
                        f" (+{len(node_texts[text]) - 5})" if len(node_texts.get(text, [])) > 5 else ""),
                    "raw_supported": str(raw["supported"]).lower(), "bridge_supported": str(full["supported"]).lower(),
                    "raw": json.dumps(raw["mods"], sort_keys=True), "bridge": json.dumps(full["mods"], sort_keys=True)})
    sources.write_tsv(sources.TABLES / "statmap_tree_bridge.tsv",
                      ["text", "bridge_lines", "on_nodes", "raw_supported", "bridge_supported", "raw", "bridge"], out)
    print("texts the bridge's parse wrappers change:", len(out), "of them node lines:",
          sum(1 for r in out if r["on_nodes"]))


def compare_affix(rows: list[dict]) -> None:
    """statmap_tree_vs_affix.tsv: each block both this table and ENGINE1's affix table fit, each pair of forms
    evaluated at 7 per stat. Verdicts:
      same                the stat maps the same on the tree and on affixes
      differs:variant     one description block, but the two forms hold for different text variants (e.g. "reduced"
                          against "increased"): PoB's reading follows the wording, not the source
      differs:description the tree shows the stat through its own description (passive_skill_stat_descriptions.csd),
                          worded differently from the item one, and PoB parses the two texts differently
      differs             the same text parses differently by source (none expected: the parse sees only the text)
    Both forms are kept in their tables: a finding, never one picked."""
    affix = sm.StatMap(sm.read_table())
    tree = sm.StatMap(rows)
    first = {}
    for table, name in ((affix, "affix"), (tree, "tree")):
        for key, forms in table.blocks.items():
            for f, rs in forms.items():
                if rs:
                    first[(name, key, f)] = rs[0]
    out = []
    for key in sorted(set(tree.blocks) & set(affix.blocks)):
        for tf in tree.blocks[key]:
            for af in affix.blocks[key]:
                if tree.how[(key, tf)] in ("special", "unparsed", "unrecorded") or                         affix.how[(key, af)] in ("special", "unparsed", "unrecorded"):
                    continue
                tr, ar = first[("tree", key, tf)], first[("affix", key, af)]
                probe = {s: 7.0 for s in key.split(" + ")}
                a = sm.evaluate([strip(r) for r in sorted(affix.blocks[key][af], key=lambda r: int(r["mod_no"]))],
                                probe)
                t = sm.evaluate([strip(r) for r in sorted(tree.blocks[key][tf], key=lambda r: int(r["mod_no"]))],
                                probe)
                tv, av = tr["variant"], ar["variant"]
                if tv and av and tv != av and tr["desc"] == ar["desc"]:
                    continue  # two text variants of one block: not a pair
                if sm.same(a, t):
                    verdict = "same"
                elif tr["desc"] != ar["desc"]:
                    verdict = "differs:description"
                elif tv != av:
                    verdict = "differs:variant"
                else:
                    verdict = "differs"
                out.append({"stats": key, "tree_form": tf, "tree_variant": tv, "tree_desc": tr["desc"],
                            "tree_templates": tr["templates"], "affix_form": af, "affix_variant": av,
                            "affix_desc": ar["desc"], "affix_templates": ar["templates"], "verdict": verdict,
                            "tree": json.dumps(t, sort_keys=True), "affix": json.dumps(a, sort_keys=True)})
    sources.write_tsv(sources.TABLES / "statmap_tree_vs_affix.tsv",
                      ["stats", "verdict", "tree_form", "tree_variant", "tree_desc", "tree_templates", "affix_form",
                       "affix_variant", "affix_desc", "affix_templates", "tree", "affix"], out)
    import collections
    print("blocks in both tables:", len({r["stats"] for r in out}), "pairs by verdict:",
          dict(collections.Counter(r["verdict"] for r in out)))


def strip(row: dict) -> dict:
    return {"name": row["name"], "type": row["type"], "flags": int(row["flags"]),
            "keywordFlags": int(row["keyword_flags"]), "value": json.loads(row["value"]),
            "tags": json.loads(row["tags"]), "fields": json.loads(row["fields"] or "{}")}


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "join"
    {"join": join, "derive": derive}.get(stage, lambda: (_ for _ in ()).throw(SystemExit(f"unknown {stage}")))()
