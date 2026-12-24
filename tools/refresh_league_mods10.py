"""(REL10, 1.0.1) Refresh the two league mod tables made from the game's Mods from a newer export: Prospero's Coin (Domain 40,
builder/data/prospero_coins_10.json; ITEMS24) and the Bloodvial of Eldra's Bloodforged suffixes (Domain 30 suffixes,
builder/data/bloodforged_10.json; ITEMS22).

    python -X utf8 tools/refresh_league_mods10.py 27491293 <new build> [--live | --write]

Only what differs between the two exports is carried over (a row's text, spawn tags, level, group; new rows; rows gone or no
longer rolling), so the hand-written fixes the tables hold (three lines render_desc writes wrong, the PoB gem behind a
"Grants Skill" line) stay. A new or changed row that grants a skill, or whose old text was hand-written, is printed as
CHECK. --live writes the changes beside the new export (its made/ folder): they count from the moment that build is switched
live (builder/live_build.with_changes), with no code push. --write puts them into the committed tables. Neither: it only prints.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from builder.data.tree10 import plain  # noqa: E402
from builder.engine2 import statdesc  # noqa: E402

DATA = ROOT / "builder" / "data"
NUM = re.compile(r"(\d+(?:\.\d+)?)")
KINDS = {1: "Prefix", 2: "Suffix"}


def export(build: str) -> Path:
    """The build's export: data/game-<build>, or data/staging-game-<build> before it is switched live."""
    live = ROOT / "data" / f"game-{build}"
    return live if live.is_dir() else ROOT / "data" / f"staging-game-{build}"


def ranged(low: str, high: str) -> str:
    """Two renderings of one line merged: every differing number as (lo-hi)."""
    a, b = NUM.split(low), NUM.split(high)
    return "".join(x if x == y else f"({x}-{y})" for x, y in zip(a, b)) if len(a) == len(b) else low


def granted(line: str, popups: list[dict]) -> list[str]:
    """(PATCH101) A line that is only a keyword's name ("Hulking Form", the 1.0.1 coin) -> what that keyword's own text says it
    grants ("Hulking Form Grants: * 7% increased Maximum Life ..."), else the line itself. "Maximum 1 Hulking Form": the
    search never wears one modifier group on two coins (builder/search/coins.choose)."""
    for row in popups:
        head, _, body = (row.get("Definition") or "").replace("\r", "").partition("\n")
        if line == row.get("Term") and head.strip() == f"{line} Grants:":
            return [plain(x.strip("\u2022 ")) for x in body.split("\n") if x.startswith("\u2022")] or [line]
    return [line]


def rows(folder: Path, domain: int, kinds: tuple[int, ...]) -> dict[str, dict]:
    """{mod id: {kind, name, level, group, tags, lines, rolls, grants}} of one Mods domain."""
    def table(name: str) -> list[dict]:
        return json.loads((folder / "tables" / f"{name}.json").read_text(encoding="utf-8"))

    mods, stats, tags, families = table("Mods"), table("Stats"), table("Tags"), table("ModFamily")
    granting = {r["Mod"] for r in table("ModGrantedSkills")}
    popups = table("KeywordPopups")
    index = statdesc.load(str(folder / "files/data/statdescriptions"))
    out = {}
    for m in mods:
        if m["Domain"] != domain or m["GenerationType"] not in kinds:
            continue
        low, high = {}, {}
        for k in range(1, 9):
            if (s := m.get(f"Stat{k}")) is not None:
                low[stats[s]["Id"]], high[stats[s]["Id"]] = m.get(f"Stat{k}Value") or [0, 0]
        lines, done = [], set()
        for stat in low:
            for desc in index.get(stat, [])[:1]:
                if desc.stats in done:
                    continue
                done.add(desc.stats)
                a, b = statdesc.render_desc(desc, low), statdesc.render_desc(desc, high)
                if a is not None:
                    lines += granted(a if a == b or b is None else ranged(a, b), popups)
        spawn = [(tags[t]["Id"], w) for t, w in zip(m["SpawnWeight_Tags"], m["SpawnWeight_Values"])]
        out[m["Id"]] = {"kind": KINDS.get(m["GenerationType"]), "name": (m.get("Name") or "").lstrip("- ").strip(),
                        "level": m["Level"], "group": families[m["Families"][0]]["Id"] if m["Families"] else m["Id"],
                        "tags": [t for t, w in spawn if w > 0], "lines": lines,
                        "rolls": sum(w for _, w in spawn) > 0, "grants": m["_index"] in granting}
    return out


def refresh(doc: dict, old: dict[str, dict], new: dict[str, dict], fields: tuple[str, ...]) -> tuple[dict, list[str]]:
    """`doc` with what differs between two exports' rows carried over, and a line per change."""
    log, kept, have = [], [], set()
    for row in doc["mods"]:
        key = row["id"]
        have.add(key)
        now, was = new.get(key), old.get(key)
        if now is None or not now["rolls"] and (was is None or was["rolls"]):
            log.append(f"GONE {key}: {' / '.join(row['lines'])}")
            continue
        row = dict(row)
        for field in fields:
            if was is None or now[field] == was[field]:
                continue
            log.append(f"CHANGED {key} {field}: {row[field]} -> {now[field]}")
            if field == "lines" and row[field] != was[field]:
                log.append(f"  CHECK {key}: its old text was written by hand; the export's own reading: {was[field]}")
            row[field] = now[field]
        kept.append(row)
    for key, now in new.items():
        if key in have or not now["rolls"] or not now["lines"] or key in old and old[key]["rolls"] and old[key]["lines"]:
            continue  # (a row the table left out on purpose stays out)
        row = {"id": key, **{f: now[f] for f in fields}}
        if "pob_gems" in (doc["mods"][0] if doc["mods"] else {}):
            row["pob_gems"] = []
        kept.append(row)
        log.append(f"NEW {key} [{', '.join(now['tags'])}]: {' / '.join(now['lines'])}")
        if now["grants"]:
            log.append(f"  CHECK {key}: grants a skill; write its PoB gem name into pob_gems if PoB has one")
    out = {**doc, "mods": kept}
    if "unrollable" in doc:
        out["unrollable"] = sorted(k for k, r in new.items() if not r["rolls"])
    return out, log


def changes(doc: dict, out: dict, build: str) -> dict:
    """What `out` holds that `doc` doesn't, in builder/live_build.with_changes' form."""
    was, now = ({r["id"]: r for r in d["mods"]} for d in (doc, out))
    return {"build": int(build), "made_by": "tools/refresh_league_mods10.py", "rows": {"mods": {
        "key": "id", "set": [r for k, r in now.items() if was.get(k) != r], "gone": sorted(set(was) - set(now))}}}


TABLES = {"prospero_coins_10.json": (40, (1, 2, 3), ("kind", "name", "group", "lines")),
          "bloodforged_10.json": (30, (2,), ("level", "group", "tags", "lines"))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("old", help="the export the tables stand for now")
    ap.add_argument("new")
    ap.add_argument("--write", action="store_true", help="into builder/data (a commit)")
    ap.add_argument("--live", action="store_true", help="beside the new export (counts once that build is live)")
    a = ap.parse_args()
    for name, (domain, kinds, fields) in TABLES.items():
        doc = json.loads((DATA / name).read_text(encoding="utf-8"))
        old, new = (rows(export(b), domain, kinds) for b in (a.old, a.new))
        own = sum(1 for r in doc["mods"] if (o := old.get(r["id"])) and o["lines"] == r["lines"])
        out, log = refresh(doc, old, new, fields)
        print(f"== {name}: {len(doc['mods'])} rows ({own} exactly as export {a.old} reads) -> {len(out['mods'])}; "
              f"{len(log)} changes")
        print("\n".join(log))
        if a.live:
            made = export(a.new) / "made"
            made.mkdir(exist_ok=True)
            (made / name).write_text(json.dumps(changes(doc, out, a.new), indent=1, ensure_ascii=False), encoding="utf-8",
                                     newline="\n")
        if a.write and log:
            out["_build"] = int(a.new)
            out["_source"] = f"{doc['_source']} REFRESHED from game-{a.new} by tools/refresh_league_mods10.py (REL10)."
            (DATA / name).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
