"""The lines with a text of their own that nothing counts: one wording a row, the sure ones first.

    python tools/inventory/gaps.py <out dir> [MISSING_LIST.md]      (after classify.py)

real_gaps.tsv: where / who names it (nobody, named in a note, ledger says no effect) / MISSING_LIST (on the list, NEW) /
carriers / example / line / our code names it at (the first place builder, engine or the ledger names the example: read
it before you build anything, since some of the rows that have a place turn out to be read there).
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from pathlib import Path

csv.field_size_limit(10**8)
ROOT = Path(__file__).resolve().parents[2]
KINDS = {"unique": "unique", "notable": "tree", "small passive": "tree", "ascendancy passive": "ascendancy", "keystone": "tree",
         "item modifier": "roll", "jewel modifier": "roll", "base item implicit": "base", "socketable (Rune)": "rune",
         "socketable (Idol)": "rune", "socketable (SoulCore)": "rune", "coin modifier (Prospero)": "coin",
         "support gem": "support", "lineage support": "support", "active skill": "skill", "spirit gem": "skill",
         "meta gem": "skill", "item or passive skill": "skill", "quality": "quality", "alternate quality": "alt quality"}
LABEL = re.compile(r"^(?:Has Alt Variant|Version: Current|Rune: None|Historic|Extra gore|Bejewelled|Wayfarer|Raven-Touched|"
                   r"Hulking Form|UniqueCriticals\w+|(?:Runeforged |Runemastered )?(?:Heavy Belt|Steeltoe Boots|Armoured Cap)$)")


def main(out: Path, known: Path | None = None) -> None:
    listed = known.read_text(encoding="utf-8") if known and known.exists() else ""
    rows: dict[tuple, list] = {}
    with open(out / "everything.tsv", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            line = r["line"]
            if r["state"] != "NOT COUNTED" or r["kind"] not in KINDS or not line or LABEL.match(line):
                continue
            if re.match(r"\((?![-+]?\d)", line) or "DNT" in line + r["name"] or "Ranger2Not" in r["name"] or r["stat"].startswith("quality_display"):
                continue
            rows.setdefault((KINDS[r["kind"]], re.sub(r"[\d.]+", "#", line)), [r, []])[1].append(r["name"])
    text = {}
    for d in ("builder/search", "builder/preview", "engine", "ledger/entries"):
        for p in sorted((ROOT / d).rglob("*")):
            if p.suffix in (".py", ".lua", ".yaml"):
                text[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8", errors="replace").lower().splitlines()

    def named(name: str) -> str:
        n = re.sub(r" (?:i|ii|iii|iv|v)$", "", re.sub(r"^- ", "", name).strip().lower())
        if len(n) < 5 or not re.search(r"[a-z]", n):
            return ""
        rx, book = re.compile(rf"(?<![a-z]){re.escape(n)}(?![a-z])"), ""
        for file, lines in text.items():
            for i, x in enumerate(lines, 1):
                if n in x and rx.search(x):
                    if not file.endswith(".yaml"):
                        return f"{file}:{i}"
                    book = book or f"{file}:{i}"
        return book

    got = []
    for (kind, _), (r, names) in rows.items():
        who = "ledger says no effect" if r["evidence"].startswith("ledger") else "named in a note" if "note" in r["missing"] else "nobody"
        on = "on the list" if any(len(n) > 4 and n in listed for n in set(names)) else "NEW"
        got.append((kind, who, on, len(names), names[0], r["line"][:170], named(names[0])))
    order = {"nobody": 0, "named in a note": 1, "ledger says no effect": 2}
    got.sort(key=lambda x: (bool(x[6]) and ".yaml:" not in x[6], order[x[1]], x[0], -x[3]))
    with open(out / "real_gaps.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("where\twho names it\tMISSING_LIST\tcarriers\texample\tline\tour code names it at\n")
        f.writelines("\t".join(map(str, x)) + "\n" for x in got)
    print(len(got), "wordings nobody counts;", dict(Counter(x[1] for x in got)), dict(Counter(x[2] for x in got)),
          "with no place in our code:", sum(not x[6] or ".yaml:" in x[6] for x in got))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]))
