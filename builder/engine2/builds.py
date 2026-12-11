"""ENGINE3: the golden build set (builder/engine2/tables/golden_builds.tsv): each build's name, where its PoB build comes
from, its family (main-skill kind) and why it was picked. Read by tools/engine2/record_golden.py.

Sources:
  reference:<stem>    benchmarks/reference/<stem>.txt (a PoB build code; the gate builds)
  xml:<path>          a PoB build XML file, relative to the repository root (benchmarks/builds/*.xml)
  code:<path>         a file holding a PoB build code, relative to the repository root
  result:<path>       a saved result JSON (relative to the repository root or absolute) holding the build's code under
                      "code" (the search's saved results)
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

TABLE = Path(__file__).resolve().parent / "tables" / "golden_builds.tsv"
FAMILIES = ("attack", "spell", "minion", "dot", "totem", "trap", "grenade", "ailment", "mixed")


def _root() -> Path:
    from builder import ROOT
    return ROOT


@dataclass(frozen=True)
class Entry:
    name: str
    source: str
    family: str
    why: str

    def result(self) -> dict:
        """A result source's saved JSON (request, skeleton, code ...)."""
        kind, _, where = self.source.partition(":")
        if kind != "result":
            raise ValueError(f"{self.name}: not a result source")
        path = Path(where) if Path(where).is_absolute() else _root() / where
        return json.loads(path.read_text(encoding="utf-8"))

    def xml(self) -> str:
        from builder.pob import codes

        kind, _, where = self.source.partition(":")
        root = _root()
        if kind == "reference":
            return codes.decode((root / "benchmarks" / "reference" / f"{where}.txt").read_text(encoding="utf-8").strip())
        path = Path(where) if Path(where).is_absolute() else root / where
        if kind == "xml":
            return path.read_text(encoding="utf-8")
        if kind == "code":
            return codes.decode(path.read_text(encoding="utf-8").strip())
        if kind == "result":
            return codes.decode(self.result()["code"])
        raise ValueError(f"{self.name}: source kind {kind!r} (reference | xml | code | result)")


def load_builds(path: Path | None = None) -> list[Entry]:
    lines = [l for l in (path or TABLE).read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    out = []
    for row in csv.DictReader(lines, delimiter="\t", quoting=csv.QUOTE_NONE):
        families = row["family"].split("+")
        bad = [f for f in families if f not in FAMILIES]
        if bad:
            raise ValueError(f"golden_builds.tsv {row['name']}: family {bad} (one of {FAMILIES}, joined by +)")
        out.append(Entry(row["name"], row["source"], row["family"], row.get("why", "")))
    names = [e.name for e in out]
    if len(set(names)) != len(names):
        raise ValueError("golden_builds.tsv: a name twice")
    return out
