"""Re-fetch the two tables the tool scrapes from poe2db (R10 REL1, 11 Dec readiness; PATCH1 IMPACT.md checklist item 8):

- builder/data/runeforging.json  <- https://poe2db.tw/us/Runeforging   ('Unique Runeforging /N' and 'Runeforging /N')
- builder/data/stonefist_uniques.json <- https://poe2db.tw/us/Fists_of_Stone   ('Fists of Stone Uniques /N')
- builder/data/runeforging_10.json <- the first page as it stands in 1.0, with 1.0's base names (FIX2, 31 Dec 2026): `recipes10`
  below. The two files above are 0.5's now (runeforging.json serves the 0.5 rules, and the glove table is renewed by hand since).

The parsers are COV33's (scratch/cov33/parse_unique_runeforging.py + build_runeforging_json.py, in PoE2-Builder-cov) and
COV34's (scratch/cov34/parse_fists.py), folded into one script: run on COV33's / COV34's saved pages (--from-saved) they
rebuild today's two files exactly (tests/test_refetch_poe2db_tables.py), so a diff after a re-fetch shows only what
poe2db changed (1.0: Aerisvane's Wings -> Pledge of Absolution, Kingsguard -> The Biting Gale, The Dancing Mirage -> Vow
of Naoma, base moves, Radiant Grief's Runemastered Lace Hood: PATCH1 item 8).

Run (from the repo root):
    python tools/refetch_poe2db_tables.py fetch  [--dl <folder>]        # download both pages (one at a time), then build
    python tools/refetch_poe2db_tables.py build  --dl <folder>           # build from pages already saved in <folder>
    python tools/refetch_poe2db_tables.py recipes10 --dl <folder> [--fetch]   # 1.0's recipes alone (runeforging.html)
    options: --out <folder> (default builder/data), --date YYYY-MM-DD (the fetch date written into the files)
The downloaded pages are untrusted data: they go in their own folder (default scratch/poe2db_refetch/<date>), are only
read as text, and nothing in them is run. Fetch once, at human pace; a bot check or an error stops the script (never
worked around). Check the diff (git diff builder/data) before committing; poe2db keeps unmarked deprecated entries.
"""
from __future__ import annotations

import datetime
import html as H
import json
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = {"runeforging.html": "https://poe2db.tw/us/Runeforging", "fists_of_stone.html": "https://poe2db.tw/us/Fists_of_Stone"}
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) poe2-build-tool-refetch"
TAG = re.compile(r"<[^>]+>")


def fetch(folder: Path, pause: float = 5.0, pages: dict[str, str] | None = None, expect: str | None = None) -> None:
    """`pages` ({file name: address}) with the words each must hold (`expect`): build_cultivated.py's page, instead of PAGES."""
    folder.mkdir(parents=True, exist_ok=True)
    for i, (name, url) in enumerate((pages or PAGES).items()):
        if i:
            time.sleep(pause)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read().decode("utf-8", errors="replace")
        if not any(word in body for word in ([expect] if expect else ["Runeforging", "Fists of Stone"])):
            raise SystemExit(f"{url}: the page doesn't look like poe2db's (a bot check?): stopped, nothing written")
        (folder / name).write_text(body, encoding="utf-8")
        print(f"{url} -> {folder / name} ({len(body):,} chars)")


def _section(page: str, title_pattern: str) -> str:
    """The cards after the SECOND heading matching title_pattern (the first is the page's tab list), up to the next
    </h5> heading (COV33's cut)."""
    hits = [m.start() for m in re.finditer(title_pattern, page)]
    if len(hits) < 2:
        raise SystemExit(f"no '{title_pattern}' section on the page")
    start = hits[1]
    end = page.find("</h5>", start + 200)
    return page[start:end if end > 0 else len(page)]


def _materials(cost: str) -> list[list]:
    # (FIX2, 31 Dec 2026: the page writes the count as <span class="itemQuantity">N</span> now, " xN" before)
    return [[H.unescape(TAG.sub("", a)).strip(), int(n)] for a, n in re.findall(
        r'<span>(<a class="item_currency.*?</a>)(?: x|\s*<span class="itemQuantity">)(\d+)</span>', cost, re.S)]


def parse_runeforging(page: str) -> tuple[list[dict], list[dict]]:
    """(unique recipes, base recipes) as COV33's unique_recipes.json / base_recipes.json."""
    uniques, bases = [], []
    for title, out in ((r"Unique Runeforging /\d+", uniques), (r"(?<!Unique )Runeforging /\d+", bases)):
        for col in _section(page, title).split('<div class="col">')[1:]:
            m = re.search(r'<div><a [^>]*href="([^"]+)">([^<]+)</a></div><div>Cost:(.*?)</div>', col, re.S)
            if not m:
                continue
            result, cost = H.unescape(m.group(2)), m.group(3)
            cost_text = re.sub(r"\s+", " ", H.unescape(TAG.sub("", cost))).strip()
            if out is uniques:
                u = re.search(r'class="UniqueItems UniqueItem"[^>]*>([^<]+)</a>\s*<a [^>]*>([^<]+)</a>', cost)
                out.append({"result": result, "unique": H.unescape(u.group(1)) if u else None,
                            "from_base": H.unescape(u.group(2)) if u else None, "materials": _materials(cost),
                            "cost_text": cost_text})
            else:
                b = re.search(r'^\s*<a [^>]*>([^<]+)</a>', cost)
                out.append({"result": result, "from": H.unescape(b.group(1)) if b else None,
                            "materials": _materials(cost), "cost_text": cost_text})
    return uniques, bases


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def runeforging_doc(uniques: list[dict], bases: list[dict], fetched: str) -> dict:
    """COV33's build_runeforging_json.py: the [DNT] placeholder and repeats dropped, recipes without materials left out."""
    unique_recipes, seen = [], set()
    for r in uniques:
        if not r["unique"]:
            continue
        key = (r["unique"], r["from_base"], r["result"], tuple(map(tuple, r["materials"])))
        if key in seen:
            continue
        seen.add(key)
        unique_recipes.append({"unique": _ascii(r["unique"]), "from": r["from_base"], "to": r["result"],
                               "materials": {m: n for m, n in r["materials"]}})
    base_recipes = [{"from": r["from"], "to": r["result"], "materials": {m: n for m, n in r["materials"]}}
                    for r in bases if r["from"] and r["materials"]]
    n_unique = len(uniques)
    return {
        "source": f"poe2db.tw/us/Runeforging, fetched {fetched}: 'Unique Runeforging /{n_unique}' (a unique + Verisium / "
                  f"Exceptional Verisium + one Kalguuran Crest) and 'Runeforging /{len(bases)}' (a base + Verisium or "
                  "Exceptional Verisium). Recipes with no materials (Starlit Ores, the Shattered Triskelion: they make a "
                  "unique, not upgrade one) are left out.",
        "unique_recipes": unique_recipes,
        "base_recipes": base_recipes,
    }


def _lines(fragment: str) -> list[str]:
    t = re.sub(r'<span class="secondary">.*?</span>', "", fragment, flags=re.S)  # hidden stats
    t = re.sub(r"<br\s*/?>", "\n", t)
    t = H.unescape(re.sub(r"<[^>]+>", "", t)).replace("—", "-")
    return [re.sub(r"\s+", " ", x).strip().replace("( ", "(").replace(" )", ")") for x in t.split("\n") if x.strip()]


def parse_fists(page: str) -> list[dict]:
    """COV34's parse_fists.py: the Fists of Stone Uniques pane, name / implicit / explicit lines, hidden stats dropped."""
    out = []
    pane = page.split('id="FistsofStoneUniques"', 1)[1].split('<div id="', 1)[0]
    for block in re.split(r'<div class="col"><div class="d-flex border-top rounded">', pane)[1:]:
        name = re.search(r'<span class="uniqueName">(.*?)</span>', block)
        base = re.search(r'<span class="uniqueTypeLine">(.*?)</span>', block)
        if not name or not base or H.unescape(base.group(1)) != "Fists of Stone":
            continue
        implicit = [x for m in re.findall(r'<div class="implicitMod">(.*?)</div>', block, re.S) for x in _lines(m)]
        explicit = [x for m in re.findall(r'<div class="explicitMod">(.*?)</div>', block, re.S) for x in _lines(m)]
        out.append({"name": H.unescape(name.group(1)), "implicit": implicit, "explicit": explicit})
    return out


def stonefist_doc(uniques: list[dict], fetched: str, about: str | None = None) -> dict:
    when = datetime.date.fromisoformat(fetched)
    return {"_about": about or (
        "Gloves uniques as Way of the Stonefist (Martial Artist) transforms them: base Fists of Stone, explicit mods "
        f"transformed (COV34). Source: poe2db https://poe2db.tw/us/Fists_of_Stone 'Fists of Stone Uniques /{len(uniques)}', "
        f"fetched {when.day} {when.strftime('%b')} {when.year} (tools/refetch_poe2db_tables.py; hidden stats dropped). "
        "Implicit lists hold the item's own implicits as poe2db shows them (a granted skill; per-level lines where they "
        "differ from the base's)."), "uniques": uniques}


def build(folder: Path, out: Path, fetched: str) -> None:
    uniques, bases = parse_runeforging((folder / "runeforging.html").read_text(encoding="utf-8"))
    doc = runeforging_doc(uniques, bases, fetched)
    (out / "runeforging.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(doc['unique_recipes'])} unique recipes, {len(doc['base_recipes'])} base recipes -> {out / 'runeforging.json'}")
    fists = parse_fists((folder / "fists_of_stone.html").read_text(encoding="utf-8"))
    (out / "stonefist_uniques.json").write_text(json.dumps(stonefist_doc(fists, fetched), indent=1, ensure_ascii=False)
                                                + "\n", encoding="utf-8")
    print(f"{len(fists)} Fists of Stone uniques -> {out / 'stonefist_uniques.json'}")


def build_recipes_10(folder: Path, out: Path, fetched: str) -> None:
    """runeforging_10.json. An empty cost means that the page's form changed (31 Dec 2026: the counts), so it stops there."""
    uniques, bases = parse_runeforging((folder / "runeforging.html").read_text(encoding="utf-8"))
    doc = runeforging_doc(uniques, bases, fetched)
    bare = [r for r in doc["unique_recipes"] if not r["materials"]]
    if bare or len(doc["base_recipes"]) < 400:
        raise SystemExit(f"{len(bare)} unique recipes without materials, {len(doc['base_recipes'])} base recipes: nothing written")
    (out / "runeforging_10.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(doc['unique_recipes'])} unique recipes, {len(doc['base_recipes'])} base recipes -> {out / 'runeforging_10.json'}")


def _flag(argv: list[str], name: str, default: str | None = None) -> str | None:
    if name in argv:
        i = argv.index(name)
        return argv[i + 1]
    return default


def main(argv: list[str]) -> None:
    if not argv or argv[0] not in ("fetch", "build", "recipes10"):
        raise SystemExit(__doc__)
    fetched = _flag(argv, "--date", datetime.date.today().isoformat())
    dl = Path(_flag(argv, "--dl", str(ROOT / "scratch" / "poe2db_refetch" / fetched)))
    out = Path(_flag(argv, "--out", str(ROOT / "builder" / "data")))
    if argv[0] == "recipes10":
        if "--fetch" in argv:
            fetch(dl, pages={"runeforging.html": PAGES["runeforging.html"]}, expect="Unique Runeforging")
        return build_recipes_10(dl, out, fetched)
    if argv[0] == "fetch":
        fetch(dl)
    build(dl, out, fetched)


if __name__ == "__main__":
    main(sys.argv[1:])
