"""GEMMAP1: classify the auto-stubbed gems (PBEXPORT1's stub_new_skills.lua) by what each needs to CALCULATE in PoB.

    python -X utf8 tools/pbexport/classify_stubs.py --src <work>/src [--stubs <work>/pbexport1_stubs.tsv]
        [--out <work>/gemmap1_classes.tsv] [--stats-out <work>/gemmap1_stats.tsv]

A stub block makes PoB KNOW a gem (levels, costs, skill types) but has no statMap, so any stat PoB's global
Data/SkillStatMap.lua doesn't map does nothing. Per stat of each stub skill (every stat set: constant, level and
quality stats), in this order:
  hand      tools/pbexport/stub_statmaps.txt (GEMMAP1's hand blocks, proven in real PoB) maps the skill;
  global    PoB's SkillStatMap.lua maps it (already works in the stub: nothing to do);
  borrow    another skill's statMap in PoB's own templates (Export/Skills/*.txt) maps it, every such mapping the
            same text once its GlobalEffect effectType is ignored (stub_new_skills.lua copies it automatically,
            effectType set from the stub's own skill types);
  conflict  other skills map it, but differently (a hand decision);
  inert     the stat's name says it is presentation / AI / movement-while-casting (KNOWN_INERT below: a list of
            name patterns, each a judgement, UNVERIFIED per stat: listed so a hand can overrule it);
  none      nothing maps it (a hand mapping or a model; ENGINE2's item/tree tables are searched for a hint).
Per skill: "auto" (every stat global / borrow / inert), "hand-done", "needs-hand" (some 'none' / 'conflict'),
plus kind flags PoB's calcs key on (minion, meta/trigger, curse, aura, buff, companion).
Rank (needs-hand first by likely 1.0 use): supports that add damage / more multipliers, then curses, then skills.
"""

from __future__ import annotations

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
TEMPLATES = ["act_str", "act_dex", "act_int", "other", "minion", "spectre", "sup_str", "sup_dex", "sup_int"]
STUB_BEGIN, STUB_END = "-- PBEXPORT1 auto stubs (begin)", "-- PBEXPORT1 auto stubs (end)"

# Name patterns judged to move no number PoB calculates (presentation, AI, animation, movement while acting).
# A judgement per pattern (UNVERIFIED per stat): the TSV lists each stat so a hand can overrule.
KNOWN_INERT = [
    r"^base_deal_no_damage$", r"^can_perform_skill_while_moving$", r"^movement_speed_.*while_performing_action",
    r"^movement_speed_while_performing_action_locked_duration_%$", r"visual", r"^display_", r"_display$",
    r"^skill_is_", r"animation", r"^is_", r"^global_always_hit$", r"^base_skill_show_average_damage_instead_of_dps$",
    r"^quality_display_", r"^ai_", r"_ai_", r"^skill_override_pvp_scaling_time_ms$", r"^cannot_cancel_skill_before_contact_point$",
]


def braces_body(text: str, start: int) -> int:
    """Index just past the '}' matching the '{' at text[start] (Lua strings and comments are simple in templates)."""
    depth, i = 0, start
    while i < len(text):
        c = text[i]
        if c == '"':
            i = text.index('"', i + 1)
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced braces")


def template_statmaps(src: Path) -> dict[str, list[tuple[str, str]]]:
    """stat id -> [(skill id, mapping text)] from PoB's own templates (the PBEXPORT1 stub section excluded)."""
    out: dict[str, list[tuple[str, str]]] = {}
    for name in TEMPLATES:
        text = (src / "Export" / "Skills" / f"{name}.txt").read_text(encoding="utf-8", errors="replace")
        text = re.sub(re.escape(STUB_BEGIN) + ".*?" + re.escape(STUB_END), "", text, flags=re.S)
        for block in re.split(r"\n#skill ", "\n" + text)[1:]:
            skill = block.split(None, 1)[0]
            for m in re.finditer(r"statMap = \{", block):
                end = braces_body(block, m.end() - 1)
                body = block[m.end():end - 1]
                for e in re.finditer(r'\["([^"]+)"\] = \{', body):
                    eend = braces_body(body, e.end() - 1)
                    out.setdefault(e.group(1), []).append((skill, body[e.end():eend - 1].strip()))
    return out


def global_statmap(src: Path) -> set[str]:
    text = (src / "Data" / "SkillStatMap.lua").read_text(encoding="utf-8", errors="replace")
    return set(re.findall(r'^\["([^"]+)"\] = \{', text, re.M))


def normalise(mapping: str) -> str:
    """Mapping text with its GlobalEffect effectType / effectName and whitespace dropped (compared across skills)."""
    m = re.sub(r'effectType = "[^"]*"', 'effectType = ?', mapping)
    m = re.sub(r',?\s*effectName = "[^"]*"', "", m)
    return re.sub(r"\s+", " ", m)


SKILL_SPECIFIC = re.compile(r'SkillName|SkillId|skillName|Condition:|Multiplier:[A-Z]|unscalable|KeywordFlag\.Hit')


def stub_set_ids(src: Path) -> dict[str, list[str]]:
    """Stub skill id -> its stat set ids in order, from the PBEXPORT1 stub sections of the work copy's templates (the
    exported statSets [1], [2] ... follow the same order)."""
    out: dict[str, list[str]] = {}
    for name in TEMPLATES:
        text = (src / "Export" / "Skills" / f"{name}.txt").read_text(encoding="utf-8", errors="replace")
        for section in re.findall(re.escape(STUB_BEGIN) + "(.*?)" + re.escape(STUB_END), text, re.S):
            for block in re.split(r"\n#skill ", "\n" + section)[1:]:
                sid = block.split(None, 1)[0]
                out[sid] = re.findall(r"^#set (\S+)", block, re.M)
    return out


def _set_stats(body: str) -> dict[str, str]:
    stats: dict[str, str] = {}
    for c in re.finditer(r'^\t+\{ "([^"]+)", (-?[\d.]+) \},$', body, re.M):  # constantStats
        stats.setdefault(c.group(1), f"constant {c.group(2)}")
    for s in re.finditer(r"\bstats = \{([^}]*)\}", body):
        for name in re.findall(r'"([^"]+)"', s.group(1)):
            stats.setdefault(name, "level")
    return stats


def stub_skills(src: Path, ids: set[str]) -> dict[str, dict]:
    """Per stub skill id: name, skill types, stats (name -> where) and per-set stats, from the exported
    Data/Skills/*.lua."""
    out = {}
    set_ids = stub_set_ids(src)
    for path in (src / "Data" / "Skills").glob("*.lua"):
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'^skills\["([^"]+)"\] = \{', text, re.M):
            sid = m.group(1)
            if sid not in ids:
                continue
            end = braces_body(text, m.end() - 1)
            body = text[m.end():end]
            info = {"file": path.stem, "name": (re.search(r'\bname = "([^"]*)"', body) or [None, ""])[1],
                    "types": re.findall(r"SkillType\.(\w+)\] = true", (re.search(r"skillTypes = \{([^\n]*)", body)
                                                                         or [None, ""])[1]),
                    "support": "support = true" in body, "desc": (re.search(r'description = "([^"]*)"', body)
                                                                  or [None, ""])[1],
                    "stats": {}, "sets": []}
            quality = {}
            for q in re.finditer(r'\{ "([^"]+)", (-?[\d.]+), \{', body):  # qualityStats (skill level: set 1)
                quality.setdefault(q.group(1), f"quality {q.group(2)}")
            info["stats"].update(quality)
            ss = re.search(r"\n\tstatSets = \{", body)
            starts = [x.start() for x in re.finditer(r"\n\t\t\[\d+\] = \{", body[ss.end():])] if ss else []
            ids_here = set_ids.get(sid, [])
            for i, st in enumerate(starts):
                sbody = body[ss.end() + st:ss.end() + (starts[i + 1] if i + 1 < len(starts) else len(body) - ss.end())]
                stats = _set_stats(sbody)
                if i == 0:
                    stats = {**quality, **stats}
                info["sets"].append((ids_here[i] if i < len(ids_here) else None, stats))
                for k, v in stats.items():
                    info["stats"].setdefault(k, v)
            out[sid] = info
    return out


def engine2_hints() -> dict[str, str]:
    """stat id -> 'Mod TYPE' from ENGINE2's proven item/tree tables (branch engine-2), when git can read them."""
    hints: dict[str, str] = {}
    for table in ("statmap_affix", "statmap_tree", "statmap_jewel", "statmap_exclusive", "statmap_corrupted",
                  "statmap_runes"):
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"engine-2:builder/engine2/tables/{table}.tsv"],
                           capture_output=True, text=True, encoding="utf-8", creationflags=0x08000000)
        if r.returncode:
            continue
        for row in csv.DictReader(r.stdout.splitlines(), delimiter="\t"):
            if row.get("how") in ("single", "multi") and row.get("name"):
                hints.setdefault(row["stats"], f'{row["name"]} {row["type"]}')
    return hints


def our_sources() -> tuple[str, list]:
    """Our own layer: the model code's text (builder/**/*.py, engine/*.lua: a hint only) and the ledger's entries
    (builder.ledger.entries(): gem_stat `match` regexes and `stats` lists, each scoped by its `skill` names). A stub
    stat a ledger entry for that gem (or an unscoped one) already reads must NOT also get a PoB mapping: the bridge
    would count it twice."""
    if str(ROOT) not in sys.path:  # run as a script (regen_pob_data.py), not from the repo root
        sys.path.insert(0, str(ROOT))
    from builder.ledger import entries

    parts = []
    for pattern in ("builder/**/*.py", "engine/*.lua"):
        for path in ROOT.glob(pattern):
            parts.append(path.read_text(encoding="utf-8", errors="replace"))
    ledger = []
    for e in entries():
        names = e.raw.get("skill") or []
        names = {names} if isinstance(names, str) else set(names)
        stats = set(e.raw.get("stats") or [])
        if e.pattern is None and not stats:
            continue
        ledger.append((e.id, e.kind, names, e.pattern, stats, bool(e.replace)))
    return chr(10).join(parts), ledger


def ledger_hit(ledger: list, stat: str, sid: str, gem: str) -> str | None:
    for eid, kind, names, pattern, stats, has_lines in ledger:
        if names and not ({sid, gem} & names):
            continue
        if stat in stats or (kind == "gem_stat" and pattern is not None and pattern.search(stat)):
            return f"{eid} ({kind}{'' if has_lines or kind != 'gem_stat' else ', no-effect'})"
    return None


def hand_map(path: Path) -> dict[str, dict]:
    """The hand file's skills: {skill id: {"mapped": stats its statMaps name, "left": {stat: why}}}. A line
    "-- left: <stat> <why>" in a block names a stat deliberately left unmapped (a model's, or inert, with the reason)."""
    out: dict[str, dict] = {}
    if not path.is_file():
        return out
    for block in re.split(r"^#skill ", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
        sid = block.split(None, 1)[0]
        entry = out.setdefault(sid, {"mapped": set(), "left": {}})
        entry["mapped"] |= set(re.findall(r'^\t\["([^"]+)"\] = \{', block, re.M))
        for m in re.finditer(r"^-- left: (\S+)\s*(.*)$", block, re.M):
            entry["left"][m.group(1)] = m.group(2).strip()
    return out


NL, TAB = chr(10), chr(9)
EFFECT_OF_TYPE = (("AppliesCurse", "Curse"), ("Aura", "Aura"), ("Buff", "Buff"))


def borrow_text(mapping: str, types: list[str]) -> str:
    """A borrowed statMap body with its GlobalEffect effectType set from the stub's own skill types (a curse's
    resistance line must be a Curse, not the Purity aura's Aura); no matching type keeps the source's."""
    want = next((eff for t, eff in EFFECT_OF_TYPE if t in types), None)
    return re.sub(r'effectType = "[^"]*"', f'effectType = "{want}"', mapping) if want else mapping


def kind(info: dict) -> list[str]:
    t = set(info["types"])
    k = []
    if "Minion" in t or "CreatesMinion" in t:
        k.append("minion")
    if {"Meta", "GeneratesEnergy"} & t or "Triggered" in t or "InbuiltTrigger" in t:
        k.append("meta/trigger")
    if "AppliesCurse" in t:
        k.append("curse")
    if "Aura" in t:
        k.append("aura")
    if "Buff" in t:
        k.append("buff")
    if "Companion" in t:
        k.append("companion")
    return k


DAMAGE_WORDS = re.compile(r"damage|_final|more|penetrat|exposure|resist|crit|hit|ailment|ignite|shock|chill|freeze|"
                          r"poison|bleed|electrocut|projectile|area|speed|repeat|chain|fork|pierce|duration|"
                          r"armour_break|break|stun|daze", re.I)


def rank_key(row: dict) -> tuple:
    status = {"needs-hand": 0, "auto": 1, "hand-done": 2}[row["status"]]
    group = 0 if row["support"] == "yes" and row["damage_stats"] else (1 if "curse" in row["kind"] else
                                                                       2 if row["support"] == "yes" else 3)
    return (status, group, -int(row["unmapped"]), row["name"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, type=Path)
    ap.add_argument("--stubs", type=Path)
    ap.add_argument("--hand", type=Path, default=TOOLS / "stub_statmaps.txt")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--stats-out", type=Path)
    ap.add_argument("--no-engine2", action="store_true")
    ap.add_argument("--emit-borrow", type=Path, help="write the borrowed mappings (template syntax) for "
                                                     "stub_new_skills.lua (PBEXPORT1_STUB_BORROW)")
    a = ap.parse_args()
    src = a.src.resolve()
    stubs_tsv = a.stubs or src.parent / "pbexport1_stubs.tsv"
    stubs = [ln.split("\t") for ln in stubs_tsv.read_text(encoding="utf-8").splitlines() if ln.strip()]
    ids = {s[1] for s in stubs}
    glob = global_statmap(src)
    borrowed = template_statmaps(src)
    skills = stub_skills(src, ids)
    hints = {} if a.no_engine2 else engine2_hints()
    hand = hand_map(a.hand)
    inert = [re.compile(p) for p in KNOWN_INERT]
    ours_text, ledger = our_sources()
    ours_tokens = set(re.findall(r"[\w%+\-]+", ours_text))

    rows, stat_rows, emit = [], [], []
    for template, sid, gem, *_ in stubs:
        if template == "template":  # the header row
            continue
        info = skills.get(sid)
        if info is None:
            rows.append({"template": template, "skill": sid, "name": gem, "status": "needs-hand", "kind": "not exported",
                         "support": "?", "stats": 0, "unmapped": 0, "damage_stats": "", "detail": "", "desc": ""})
            continue
        counts, unmapped = {}, []
        mine = hand.get(sid, {"mapped": set(), "left": {}})
        for stat, where in info["stats"].items():
            maps = borrowed.get(stat, [])
            forms = {normalise(m) for _, m in maps}
            if stat in mine["mapped"]:
                cls, note = "hand", "tools/pbexport/stub_statmaps.txt"
            elif stat in mine["left"]:
                cls, note = "left", mine["left"][stat]
            elif stat in glob:
                cls, note = "global", ""
            elif hit := ledger_hit(ledger, stat, sid, gem):
                cls, note = "ours", "ledger " + hit + ": no PoB mapping (it would count twice)"
            elif maps and len(forms) == 1 and not SKILL_SPECIFIC.search(next(iter(forms))):
                cls, note = "borrow", f"from {maps[0][0]} ({len(maps)} skills): {next(iter(forms))[:160]}"
            elif maps:
                cls, note = "conflict", "; ".join(f"{s}: {normalise(m)[:100]}" for s, m in maps[:4])
            elif any(p.search(stat) for p in inert):
                cls, note = "inert", "name judged presentation-only (UNVERIFIED)"
            else:
                cls, note = "none", "; ".join(x for x in (("ENGINE2 hint: " + hints[stat]) if stat in hints else "",
                                                           "our code names it" if stat in ours_tokens else "") if x)
            counts[cls] = counts.get(cls, 0) + 1
            if cls in ("none", "conflict"):
                unmapped.append(stat)
            stat_rows.append({"skill": sid, "name": gem, "stat": stat, "where": where, "class": cls, "note": note})
        if sid in hand:
            status = "hand-done" if not unmapped else "needs-hand"
        else:
            status = "needs-hand" if unmapped or not info["stats"] else "auto"
            for set_id, stats in info["sets"]:  # borrowed lines, per stat set (a hand-mapped skill takes none)
                borrows = [s for s in stats if any(r["skill"] == sid and r["stat"] == s and r["class"] == "borrow"
                                                   for r in stat_rows)]
                lines = [TAB + f'["{s}"] = {{' + NL + TAB + TAB + borrow_text(borrowed[s][0][1], info["types"]) + NL + TAB + "},"
                         for s in borrows]
                if set_id and lines:
                    emit.append(f"#skill {sid}" + NL + f"#set {set_id}" + NL + "statMap = {" + NL + NL.join(lines) + NL
                                + "}," + NL + "#skillEnd")
        if not info["stats"]:
            counts["no-stats"] = 1  # its effect is not in its stat sets (a buff / hard-coded): a model or a hand block
        refs = int(sid in ours_tokens) + len(
            re.findall(r"[\"'(]" + re.escape(gem) + r"[\"' )]", ours_text))
        rows.append({"template": template, "skill": sid, "name": gem, "status": status,
                     "kind": ",".join(kind(info)) or "-", "support": "yes" if info["support"] else "no",
                     "stats": len(info["stats"]), "unmapped": len(unmapped),
                     "damage_stats": ",".join(s for s in unmapped if DAMAGE_WORDS.search(s)),
                     "detail": " ".join(f"{k}={v}" for k, v in sorted(counts.items())), "our_refs": refs, "desc": info["desc"][:200]})
    rows.sort(key=rank_key)
    if a.emit_borrow:
        a.emit_borrow.write_text("-- GEMMAP1 borrowed stub mappings (classify_stubs.py --emit-borrow; regenerated)" + NL
                                 + (NL + NL).join(emit) + NL, encoding="utf-8")
        print(f"borrowed mappings: {len(emit)} stat sets -> {a.emit_borrow}")
    out = a.out or src.parent / "gemmap1_classes.tsv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    sout = a.stats_out or src.parent / "gemmap1_stats.tsv"
    with open(sout, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(stat_rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(stat_rows)
    by = {}
    for r in rows:
        by[r["status"]] = by.get(r["status"], 0) + 1
    print(f"GEMMAP1 classes: {len(rows)} stub skills: " + ", ".join(f"{k} {v}" for k, v in sorted(by.items())))
    print(f"per skill: {out}\nper stat: {sout}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
