r"""ENGINE2 (10 Dec 2026; the manager's 21:19 ruling): builder/engine2/tables/bridge_corrections.tsv, the register of
engine/bridge.lua's modLib.parseMod wrappers: OUR parse corrections, layered over PoB's own parser at bridge load.
They are corrections, not PoB: at cut-over they move to the native engine's corrections register, never dropped.

One row per wrapper (the chain the probe walked, POE2T19550: tests/fixtures/engine2/tree_parse.json "wrappers"):
  bridge_line       the wrapper's `modLib.parseMod = function` line in engine/bridge.lua (at this branch)
  why               the comment block above it (the lane, probe, ruling, evidence it cites)
  commit            git blame of that line: the commit that added it, its date and subject
  texts_changed     recorded texts whose parse it changes (tree texts and ENGINE1's affix texts; changed_by)
  example, raw, bridge   one such text, PoB's own parse of it and the bridge's
  ledger            ledger entries (ledger/entries/*.yaml) naming the wrapper's subject words, or "none found"
Run from the worktree root: python -X utf8 tools/engine2/bridge_register.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from builder.engine2 import sources  # noqa: E402

BRIDGE = ROOT / "engine" / "bridge.lua"
COLUMNS = ["bridge_line", "why", "commit", "texts_changed", "example", "raw", "bridge", "ledger"]
QUOTE = re.compile(r'"([^"]{8,})"')


def why(lines: list[str], at: int) -> str:
    """The nearest comment block (consecutive `--` lines) above line `at` (1-based), within 40 lines."""
    i = at - 2
    while i >= 0 and at - i < 40 and not lines[i].lstrip().startswith("--"):
        i -= 1
    block = []
    while i >= 0 and lines[i].lstrip().startswith("--"):
        block.append(lines[i].strip()[2:].strip())
        i -= 1
    return " ".join(reversed(block))[:600]


def blame(at: int) -> str:
    out = subprocess.run(["git", "blame", "-L", f"{at},{at}", "--porcelain", str(BRIDGE)], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8").stdout
    sha = out.split(" ", 1)[0][:9]
    summ = re.search(r"^summary (.*)$", out, re.M)
    t = re.search(r"^author-time (\d+)$", out, re.M)
    import time
    when = time.strftime("%Y-%m-%d", time.gmtime(int(t.group(1)))) if t else ""
    return f"{sha} {when} {summ.group(1)[:200] if summ else ''}"


def ledger_hits(words: list[str]) -> str:
    """Ledger entries whose file names one of the wrapper's quoted lines (template form, numbers as #)."""
    hits = set()
    texts = {p: p.read_text(encoding="utf-8", errors="replace") for p in (ROOT / "ledger" / "entries").glob("*.yaml")}
    for w in words:
        key = re.sub(r"[+-]?\d+(?:\.\d+)?", "", w).strip()[:40]
        if len(key) < 12:
            continue
        for p, t in texts.items():
            if key.lower() in re.sub(r"[+-]?\d+(?:\.\d+)?", "", t).lower():
                hits.add(p.stem)
    return ",".join(sorted(hits)[:8]) or "none found"


def main() -> None:
    lines = BRIDGE.read_text(encoding="utf-8").splitlines()
    tree = json.loads((sources.FIX / "tree_parse.json").read_text(encoding="utf-8"))
    affix = json.loads((sources.FIX / "pob_parse_raw.json").read_text(encoding="utf-8"))
    changed: dict[int, list[str]] = {}
    mods = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(sources.FIX.glob("*/pob_parse.json"))]
    for doc in [tree, affix] + mods:
        for text, by in doc["changed_by"].items():
            for b in by:
                changed.setdefault(b, []).append(text)
    rows = []
    for w in tree["wrappers"][:-1]:  # the last is PoB's own (ModParser.lua)
        at = w["line"]
        assert "modLib.parseMod = function" in lines[at - 1], at
        texts = sorted(changed.get(at, []))
        ex = texts[0] if texts else ""
        raw = next((d["raw"][ex] for d in [tree, affix] + mods if ex in d.get("raw", {})), None)
        full = next((d["full"][ex] for d in [tree] + mods if ex in d.get("full", {})), None)
        reason = why(lines, at)
        rows.append({"bridge_line": str(at), "why": reason or "(no comment block found above it)",
                     "commit": blame(at), "texts_changed": str(len(texts)), "example": ex,
                     "raw": json.dumps(raw["mods"] if raw else None, sort_keys=True)[:600],
                     "bridge": json.dumps(full["mods"] if full else None, sort_keys=True)[:600],
                     "ledger": ledger_hits(QUOTE.findall(reason) + texts[:3])})
    sources.write_tsv(sources.TABLES / "bridge_corrections.tsv", COLUMNS, rows)
    print(len(rows), "wrappers;", sum(1 for r in rows if r["texts_changed"] != "0"), "change a recorded text")


if __name__ == "__main__":
    main()
