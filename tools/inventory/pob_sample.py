"""Draws PoB-counted rows by kind, with PoB's own reading beside the game's text, to be read by hand (INVENTORY1).

    python tools/inventory/pob_sample.py <PoB dump folder> <out dir> [n a kind] [seed]

Writes pob_sample.tsv (no | kind | name | the game's stat and value | the game's line | PoB's reading | where it is asked)
and checks every line PoB parses, not only the drawn ones, for one thing a program can judge: that each number the
game's text shows is in PoB's modifiers (as it stands, negated, or as the excess over 100).
"""
from __future__ import annotations

import csv
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from builder.ledger import coverage  # noqa: E402

csv.field_size_limit(10**8)
KINDS = {"active skill": "active gem", "item or passive skill": "active gem", "meta gem": "meta or spirit gem", "spirit gem": "meta or spirit gem",
         "support gem": "support gem", "lineage support": "support gem", "minion skill": "minion skill", "quality": "gem quality",
         "alternate quality": "alternate quality", "item modifier": "item modifier", "jewel modifier": "jewel modifier",
         "socketable (Rune)": "rune", "socketable (SoulCore)": "soul core, idol, eye", "socketable (Idol)": "soul core, idol, eye",
         "socketable (AbyssalEye)": "soul core, idol, eye", "unique": "unique", "small passive": "small passive", "notable": "notable",
         "ascendancy passive": "ascendancy, keystone", "keystone": "ascendancy, keystone", "flask or charm modifier": "flask or charm",
         "base item implicit": "base implicit", "base implicit modifier": "base implicit", "corruption modifier": "corruption",
         "desecrated modifier": "desecrated", "essence modifier": "essence", "coin modifier (Prospero)": "coin"}


def show(m: dict) -> str:
    flags = f" f{m['f']}" if m.get("f") else ""
    kw = f" k{m['k']}" if m.get("k") else ""
    return f"{m['n']} {m['t']} {m['v']}{flags}{kw}" + (" [" + ",".join(map(str, m["g"])) + "]" if m.get("g") else "")


def main(dump: Path, out: Path, n: int = 30, seed: int = 27643583) -> None:
    raw = json.loads((dump / "coverage.json").read_text(encoding="utf-8"))
    parsed = {}
    for key in ("affixes", "passives", "uniques", "base_implicits"):
        for x in raw[key]:
            if x.get("names") and x.get("supported") is not False:
                parsed.setdefault(coverage.template(x["line"]), x)
    groups = defaultdict(dict)
    with open(out / "everything.tsv", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if r["kind"] in KINDS and r["counts"] == "COUNTED" and r["obtain"] != "no" and r["evidence"].startswith("PoB at"):
                key = r["stat"] if "gem" in KINDS[r["kind"]] or "skill" in KINDS[r["kind"]] or "quality" in KINDS[r["kind"]] else coverage.template(r["line"])
                key = re.sub(r"(?:Level|Quality) of (?:all )?.* (?:Skills?|Gems?)$", "of a skill", key)  # one draw for "+# to Level of all <any> Skills"
                groups[KINDS[r["kind"]]].setdefault(key, r)
    rng, no = random.Random(seed), 0
    with open(out / "pob_sample.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("no\tkind\tname\tstat\tvalue\tline\tpob\tevidence\n")
        for kind, rows in sorted(groups.items()):
            for r in rng.sample(list(rows.values()), min(n, len(rows))):
                no += 1
                x = parsed.get(coverage.template(r["line"])) if r["line"] else None
                pob = "; ".join(show(m) for m in x["mods"][:4]) if x and "gem" not in kind and "skill" not in kind and "quality" not in kind else r["number"]
                f.write("\t".join([str(no), kind, r["name"], r["stat"], r["value"], r["line"], pob, r["evidence"]]) + "\n")
            print(kind, "distinct", len(rows), "drawn", min(n, len(rows)))
    # the whole list, by program: is every number of the text in the modifiers?
    good, bad, by = 0, [], Counter()
    for key in ("affixes", "passives", "uniques", "base_implicits"):
        for x in raw[key]:
            if not x.get("mods"):
                continue
            text = re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", lambda m: m.group(2), x["line"])
            nums = [abs(float(v)) for v in re.findall(r"\d+(?:\.\d+)?", text)]
            have = " ".join(json.dumps(m) for m in x["mods"])
            vals = {abs(float(v)) for v in re.findall(r"-?\d+(?:\.\d+)?", have)}
            wrong = [v for v in nums if not any(abs(v * k - w) < 0.51 if v * k > 50 else abs(v * k - w) < 0.02 for w in vals for k in (1, 100, 60, 1000, 10, 0.01)) and
                     v - 100 not in vals and 100 - v not in vals]
            if wrong:
                bad.append((key, x["line"], "; ".join(show(m) for m in x["mods"][:3]), wrong))
                by[key] += 1
            else:
                good += 1
    seen = {}
    for b in bad:
        seen.setdefault(coverage.template(b[1]), b)
    (out / "pob_numbers.tsv").write_text("list\tline\tpob\tnumbers not found\n" + "\n".join("\t".join(map(str, b)) for b in seen.values()), encoding="utf-8")
    print("numbers found", good, "not found", len(bad), dict(by), "wordings", len(seen))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]), Path(a[1]), *(int(x) for x in a[2:]))
