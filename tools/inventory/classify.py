"""Says for every row of things_*.tsv whether a number moves, and shows the evidence (INVENTORY1).

    python tools/inventory/classify.py <PoB dump folder> <pobaudit folder> <out dir>      (after readers.py and things.py)

Writes everything.tsv: the listing's columns plus
  state     COUNTED / PARTLY / CARRIED / NOT COUNTED / NOT OFFERED / NOT OBTAINABLE NOW
  counts    the counting state alone, before "not offered" and "not obtainable" are laid over it
  boss, boss_adds, mapping   the counting state for a lone boss, a boss with adds, and mapping
  offered   yes / no with the switch or list that decides
  number    what moves (PoB's modifier, the ledger's text, or our function)
  proof     audited (POBA1-4 read it against the game) / test (a test names its reader) / static (a reader only) / none
  evidence  file:line of the reader, or what was searched
  missing   what is missing, or why it doesn't count
There is no state for "ignored". coverage.py's FLAVOUR filter is not used here.
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
import warnings
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from builder.ledger import coverage, entries  # noqa: E402
from builder.web import switched_off  # noqa: E402

csv.field_size_limit(10**8)
MORE = ["state", "counts", "boss", "boss_adds", "mapping", "offered", "number", "proof", "evidence", "missing"]
# files that hold item or gem TEXT, or the audit itself: a line found there is not a reader of it
LISTS = re.compile(r"builder/(?:web|report|data|engine2|ledger)/|search/(?:items10|unique_lines10|pool_uniques|loreweave"
                   r"|unique_line_variants|bloodforged|support10_data|refbuild2|known_build|import10|pasted_items|essences|alloys"
                   r"|desecrated|influence|cultivated)\.py|\.json")
C, P, H, N = "COUNTED", "PARTLY", "CARRIED", "NOT COUNTED"
GEMS = {"active skill", "support gem", "lineage support", "spirit gem", "meta gem", "item or passive skill", "quality",
        "alternate quality", "player skill without a gem", "minion skill"}
WORLD = {"monster modifier", "map modifier", "tablet modifier", "chest modifier", "strongbox modifier", "atlas modifier",
         "map fragment modifier", "relic modifier (Sekhemas)", "expedition modifier", "Trial of Chaos modifier",
         "Trial of the Sekhemas effect", "shrine", "map content", "ground effect", "map item", "map item implicit", "boss skill",
         "atlas passive", "Genesis Tree or other passive", "buff or debuff", "boss in the game"}
# PoB works these out and shows them, and nothing else in its calculation asks for the result (checked: Calc*.lua text
# search for output.LightRadiusMod / LootRarity / LootQuantity readers, 24 Dec 2026; our own readers are looked up below)
SHOWN = {"LightRadius", "LootRarity", "LootQuantity", "GoldQuantity", "ExperienceGain", "LootRarityNormalEnemies"}
ADMITS = re.compile(r"(undercount|not counted|isn't counted|isn't read|not read|not modelled|unread)[^.;]*", re.I)
KILL = re.compile(r"\bkill|\bslain\b|\bslay|\bdeath\b|\bcorpse|_kill|_death|corpse_|on_slaying", re.I)
KILL_READ = {"kill_rate", "kills_per_second", "kill_stats", "near_kills", "kills_note", "event_kills", "add_waves", "kill_rows", "map_near"}
SWITCH_KINDS = {"essence modifier": "POE2_SEARCH_ESSENCES", "desecrated modifier": "POE2_SEARCH_DESECRATED",
                "Genesis Tree modifier": "POE2_SEARCH_DESECRATED_BREACH", "influence modifier": "POE2_SEARCH_INFLUENCE",
                "corruption modifier": "POE2_SEARCH_CORRUPT_ENCHANT", "Timeless jewel passive": "POE2_SEARCH_TIMELESS"}
UNRELEASED = {"Claw", "One Hand Axe", "Two Hand Axe", "Flail"}  # game_rules.yaml weapon_classes.unreleased, less 1.0's
GEM_DATA = {"gem:CostAmounts": ("Cost", "CalcOffence.lua"), "gem:Cooldown": ("cooldown", "CalcActiveSkill.lua:846"),
            "gem:StoredUses": ("stored uses", "CalcActiveSkill.lua:849"), "gem:Reservation": ("Spirit reserved", "CalcDefence.lua:218"),
            "gem:AttackSpeedMultiplier": ("Speed", "CalcActiveSkill.lua:843"), "gem:AttackTime": ("Speed", "CalcActiveSkill.lua:840"),
            "gem:CostMultiplier": ("Cost", "CalcActiveSkill.lua"), "gem:ReservationMultiplier": ("Spirit reserved", "CalcActiveSkill.lua:833"),
            "gem:CastTime": ("Speed", "CalcOffence.lua")}
BASE_DATA = {"base:AttackRate": "Item.lua:2507", "base:Speed": "Item.lua:2507", "base:RangeMax": "Item.lua:2509",
             "base:ReloadTime": "Item.lua:2512", "base:DamageMin": "Item.lua:2534", "base:DamageMax": "Item.lua:2534",
             "base:CritChance": "Item.lua:2541", "base:Armour": "Item.lua:2586", "base:Evasion": "Item.lua:2586",
             "base:EnergyShield": "Item.lua:2586", "base:Ward": "Item.lua:2586", "base:Block": "Item.lua:2599",
             "base:IncreasedMovementSpeed": "Item.lua:2601"}


GENERIC = {"SEARCH", "PRESETS", "UNVERIFIED", "PREVIEW", "THROW_CHARGES", "ENTRIES", "PATTERNS", "RETIRED", "SOURCES", "ACTIVE"}  # names ledger notes use as plain words
DULL = {"support", "supported", "skill", "skills", "active", "damage", "final", "chance", "display", "maximum", "minimum", "constant", "number", "with", "while", "secondary", "additional", "effect", "weapon", "triggered", "trigger"}
INNER = re.compile(r"^(?:quality_display|dummy_display|is_|skill_is|should_|play_)|animation|_visual|art_variation|aiming|placement|_angle|acceleration|_height|turn_rate|targeting|_is_gem|collision|pathing|_statset|_epk|tooltip|ballistic", re.I)
HELPERS = {"All", "StrDex", "StrInt", "DexInt"}  # sent beside Str / Dex / Int for the tree's attribute choice; the single names carry the number
SORTS = re.compile(r"NOT_|_NOT|WORSE|ECONOMY|CATEGORY|EVENT_WORDS|STATES")  # patterns that sort lines, not readers of one
COMMON = {"increased", "reduced", "with", "your", "have", "the", "you", "and", "for", "chance", "damage", "maximum", "skills", "skill"}


def sure_part(pat: str) -> str:
    """A pattern's text without its optional groups: the words every match holds."""
    pat = re.sub(r"\\[^\s]", " ", re.sub(r"\(\?P<\w+>", "(", pat))
    while (m := re.search(r"\((?:\?:)?([^()]*)\)([?*])?", pat)):
        pat = pat[:m.start()] + (" " if m.group(2) or "|" in m.group(1) else f" {m.group(1)} ") + pat[m.end():]
    return pat


def parser_pieces(source: str):
    """A test of a line against PoB's phrase tables: can the line be cut into phrases they hold?"""
    warnings.simplefilter("ignore", FutureWarning)  # (Lua's "[[...]" sets)
    lua = {"%d": r"\d", "%D": r"\D", "%a": "[a-z]", "%s": r"\s", "%w": r"\w", "%%": "%", "%+": r"\+", "%-": "-", "%.": r"\.",
           "%(": r"\(", "%)": r"\)"}
    found = []
    for key in {k.lower() for k in re.findall(r'\["((?:[^"\\]|\\.)+)"\]\s*=', source)}:
        key, text, i = key.lstrip("^").rstrip("$"), "", 0
        while i < len(key):
            if key[i:i + 2] in lua:
                text, i = text + lua[key[i:i + 2]], i + 2
                continue
            c = key[i]
            text += "*?" if c == "-" and text[-1:] in ("]", "d", ".", "a") else c if c in "()[]+*?.^" else re.escape(c)
            i += 1
        try:
            found.append(re.compile(text))
        except re.error:
            continue

    @lru_cache(None)
    def test(line: str) -> bool:
        t = re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", r"\2", line.lower().replace(" | ", " ").strip())
        t = re.sub(r"^[+-]?\d+(?:\.\d+)?%? (?:to |(?:increased|reduced|more|less) )?", "", t)
        seen, todo = set(), [0]
        while todo:
            i = todo.pop()
            if i >= len(t):
                return True
            if i in seen:
                continue
            seen.add(i)
            if t[i] == " ":
                todo.append(i + 1)
                continue
            todo += [m.end() for x in found if (m := x.match(t, i)) and m.end() > i and (m.end() == len(t) or t[m.end()] == " ")]
        return False
    return test


def closed_findings(poba: Path) -> dict:
    """{(audit, rank): "FIXED ..."} for the audit's wrong readings put right since: its own later list (OPEN_10DEC.tsv), and the
    commits that name the finding's rank ("POBA4 ranks 227 / 228")."""
    got = {}
    old = poba / "OPEN_10DEC.tsv"
    if old.exists():
        for r in csv.DictReader(open(old, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
            st = r["status"] or ""
            if st.startswith("fixed") or st.startswith("no-fix-needed") and re.search(r"cover|our layer", st):
                got[r["audit"], r["rank"].strip()] = "FIXED " + st[:60]
    log = subprocess.run(["git", "log", "--format=%x01%h %cs %s%n%b", "--grep=POBA[1-4]", "-E", "--since=2026-12-10"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    for c in log.split("\x01")[1:]:
        for m in re.finditer(r"(POBA[1-4])[A-F]?(?:'s)?(?: redo)? ranks? ((?:\d+(?:\s*[/,]\s*(?:and )?|\s+and\s+|-)?)+)", c):
            for a in re.findall(r"\d+(?:-\d+)?", m[2]):
                lo, _, hi = a.partition("-")
                for n in range(int(lo), min(int(hi or lo), int(lo) + 30) + 1):
                    got.setdefault((m[1], str(n)), "FIXED commit " + c.split(" ", 1)[0])
    return got


def dropped_numbers(tmpl) -> tuple[dict[str, str], dict[str, list]]:
    """(wordings PoB reads whole, yet with a number of the text nowhere in its modifiers: {wording: what is left out},
    every wording PoB's cache holds a whole reading of: {wording: the modifiers' names})."""
    known: dict[str, list] = {}
    pat = re.compile(r'^c\["((?:[^"\\]|\\.)*)"\]=\{(nil|\{.*\}),(nil|"(?:[^"\\]|\\.)*")\}\s*$')
    got: dict[str, str] = {}
    for ln in (ROOT / "vendor/PathOfBuilding-PoE2/src/Data/ModCache.lua").open(encoding="utf-8", errors="replace"):
        m = pat.match(ln.rstrip())
        if not m or m.group(2) in ("nil", "{}") or m.group(3) != "nil":
            if m and m.group(2) == "{}":
                got.setdefault(tmpl(m.group(1)), "PoB recognises the line and does nothing with it")
            continue
        known.setdefault(tmpl(m.group(1)), list(dict.fromkeys(re.findall(r'name="([^"]+)"', m.group(2)))))
        if re.search(r"Jewel(?:Func|Data)|ExtraSkill|ExtraSupport", m.group(2)):
            continue
        line, body = m.group(1), re.sub(r"(?:flags|keywordFlags)=\d+|\[\d+\]=", "", m.group(2))
        vals = {abs(float(v)) for v in re.findall(r"-?\d+(?:\.\d+)?", body)}
        miss = []
        for n in re.finditer(r"\d+(?:\.\d+)?", line):
            v = float(n.group())
            if v == 1 and "value=true" in body or re.search(r"(?:past|last) $", line[:n.start()]) or re.search(r"to fire $", line[:n.start()]):
                continue
            if not any(abs(v * k - w) < 0.02 or (v * k > 50 and abs(v * k - w) < 0.51) for w in vals for k in (1, 60, 100, 1000, 10, 0.1, 0.01)) and abs(v - 100) not in vals:
                miss.append(n.group())
        if miss:
            got.setdefault(tmpl(line), f"PoB leaves out the number {' and '.join(miss)} of \"{line[:90]}\"" + (": it only notes that this can happen" if "value=true" in body else ": it recognises the line and does nothing" if body == "{}" else ""))
    return got, known


def main(dump: Path, poba: Path, out: Path) -> None:
    R = json.loads((out / "readers.json").read_text(encoding="utf-8"))
    raw = json.loads((dump / "coverage.json").read_text(encoding="utf-8"))
    reads = coverage.calc_reads()
    tmpl = lru_cache(None)(coverage.template)
    read = lru_cache(None)(lambda n: n in HELPERS or n == "SkillData" or coverage.name_read(n, reads))

    # --- our own functions: which reach the score, which only a note ---------------------------------------------
    funcs, users = R["funcs"], defaultdict(set)
    for f, d in funcs.items():
        for r in d["refs"]:
            if r in funcs and r != f:
                users[r].add(f)
    note_file = re.compile(r"builder/(?:report|web|request|preview/flags)|play_guide\.py|advice\.py|legality\.py")
    kills = set(KILL_READ)
    grew = True
    while grew:  # who asks for kills, up to three calls away
        more = {f for f, d in funcs.items() if f not in kills and kills & set(d["refs"]) and re.search(r"kill|death|corpse|charge|flask|soul", f)}
        grew, kills = bool(more - kills), kills | more

    @lru_cache(None)
    def scores(fn: str) -> str:
        """score / note / unused: does anything outside the notes use this function?"""
        if not fn:
            return "score"
        seen, todo, note = {fn}, [fn], False
        while todo:
            f = todo.pop()
            at = funcs.get(f, {}).get("at", "")
            if at.startswith("engine/bridge.lua") or re.search(r"search/(?:assumptions|conditions|objective|inner|gems|gear|rares|jewels|tree|flasks|recovery|state|run|context)\.py", at):
                return "score"
            note |= bool(note_file.search(at))
            for u in users.get(f, ()):
                if u not in seen and len(seen) < 400:
                    seen.add(u)
                    todo.append(u)
        return "note" if note else "unused"

    def proof(*names: str) -> tuple[str, str]:
        for n in names:
            if n and n in R["tests"]:
                return "test", R["tests"][n]
        return "static", ""

    # --- the ledger ------------------------------------------------------------------------------------------------
    at = {}
    for f in sorted((ROOT / "ledger/entries").glob("*.yaml")):
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            m = re.match(r"\s*-?\s*id:\s*['\"]?([\w.\-]+)", line)
            if m:
                at.setdefault(m.group(1), f"ledger/entries/{f.name}:{i}")
    book = [e for e in entries() if e.pattern is not None and e.status not in ("rejected", "retired")]
    by_id = {e.id: e for e in book}
    line_book = [e for e in book if e.kind != "gem_stat"]

    # --- what PoB makes of each line and each gem stat (the 1.0.1 dump) -------------------------------------------
    parsed: dict[str, dict] = {}
    half: dict[str, list] = {}
    dropped, cached = dropped_numbers(tmpl)
    tree10, gaps10 = {}, {}  # the 1.0 tree the search uses: its lines, and those PoB's parser could not read when the tree was dumped
    for f in sorted(dump.glob("tree-1_0-*.json"), key=lambda f: f.stat().st_mtime):
        d = json.loads(f.read_text(encoding="utf-8"))
        nodes = d["nodes"].values() if isinstance(d["nodes"], dict) else d["nodes"]
        tree10 = {tmpl(x): f.name for n in nodes for y in n.get("stats") or [] for x in y.split("\n")}
        gaps10 = {tmpl(g["line"]): f.name for g in d.get("passiveGaps") or []}
    for key in ("affixes", "passives", "uniques", "base_implicits", "legion"):
        for x in raw[key]:
            t = tmpl(x["line"])
            if x.get("names") and x.get("supported") is False:  # half understood = not applied (Item.lua:2761, PassiveTree.lua:534)
                half.setdefault(t, x["names"])
                x = {**x, "names": [], "mods": []}
            if t not in parsed or (x.get("names") and not parsed[t].get("names")):
                parsed[t] = x
    skills: dict[tuple[str, str], dict] = {}
    known_skills = set()
    for s in raw["skills"]:
        known_skills.add(s["id"])
        for st in s["sets"]:
            for x in st["stats"]:
                k = (s["id"], x["stat"])
                if k not in skills or (x["names"] and not skills[k]["names"]):
                    skills[k] = x
    report = json.loads((dump / "coverage-report.json").read_text(encoding="utf-8"))["records"]
    old_t, old_g, old_id, seen_t = {}, {}, {}, defaultdict(Counter)
    for r in report:
        if r["category"] == "gem-stat":
            old_g.setdefault((r["group"], r["line"]), r)
        elif r["category"] not in ("skill-zero", "unique-missing", "granted"):
            t = tmpl(r["line"])
            seen_t[t][r["category"], r["status"]] += 1
            old_t.setdefault((t, r["category"], r["status"]), r)
            old_id.setdefault((r["source"].split(" ")[-1], t), r)
            old_id.setdefault((r["source"], t), r)
    old_t = {t: old_t[(t, *c.most_common(1)[0][0])] for t, c in seen_t.items()}  # a wording's usual record, not its oddest
    audit, closed = {}, closed_findings(poba)
    pieces = parser_pieces((ROOT / "vendor/PathOfBuilding-PoE2/src/Modules/ModParser.lua").read_text(encoding="utf-8", errors="replace"))
    for f in sorted(poba.glob("POBA[1-4]_results.tsv")):
        for r in csv.DictReader(open(f, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
            audit[r.get("template", "")] = (r.get("verdict") or "", re.sub(r"^.*?(?:CHANGED from RIGHT \(bulk\); |checked by meaning[^:]*: |DEPTH SAMPLE \([^)]*\): |read \w+\.lua:\d+; )", "", r.get("evidence") or "")[:200], closed.get((f.name[:5], (r.get("rank") or "").strip())) or next((r[k] for k in r if k and k.lower().startswith("fix")), "") or "", f.name)

    # --- our own line patterns, looked up by their longest word ----------------------------------------------------
    by_word, plain = defaultdict(list), re.compile(r"[A-Za-z]{4,}")
    for pat, file, line, fn in R["regexes"]:
        if LISTS.search(file) or "\n" in pat:
            continue
        words = plain.findall(re.sub(r"\\[a-zA-Z]", " ", re.sub(r"\(\?P<\w+>", "(", pat)))
        if len(words) >= 2 and not SORTS.search(fn or ""):
            keys = {max(words, key=len).lower()}
            sure = plain.findall(sure_part(pat))  # (its longest word may sit in an optional part)
            keys |= {max(sure, key=len).lower()} if sure else set()
            if pat.startswith("^"):  # a pattern for the whole line: any of its words finds it
                keys |= {w.lower() for w in words} - COMMON
            for w in keys:
                by_word[w].append((pat, file, line, fn))

    @lru_cache(None)
    def comp(pat: str):
        try:
            return re.compile(pat, re.I)
        except (re.error, OverflowError):
            return None

    def our_reader(line: str) -> list:
        line = re.sub(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)", r"\2", line).replace(" | ", " ")  # (a roll as one number; our readers take a broken line whole)
        found = []
        for w in {w.lower() for w in plain.findall(line)}:
            for pat, file, ln, fn in by_word.get(w, ()):
                rx = comp(pat)
                m = rx.search(line) if rx else None
                if m and m.end() - m.start() >= 0.55 * len(line):
                    found.append((file, ln, fn))
        return sorted(set(found), key=lambda x: ({"score": 0, "note": 1, "unused": 2}[scores(x[2])], "models" not in x[0], x))

    def comp_covers(who: tuple, some: list, text: str) -> bool:
        """Does one of the reader's patterns run over the break between the lines (and not just sit in one of them)?"""
        text = re.sub(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)", r"\2", text)
        first = len(re.sub(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)", r"\2", some[0]["line"]))
        last = len(text) - len(re.sub(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)", r"\2", some[-1]["line"]))
        for pat, file, ln, fn in R["regexes"]:
            if (file, ln, fn) == who and not re.search(r"\.[*+]|\]\+", pat) and (rx := comp(pat)) and (m := rx.search(text)) and m.start() < first and m.end() > last + 1:
                return True
        return False

    lines_of = lru_cache(None)(lambda f: (ROOT / f).read_text(encoding="utf-8", errors="replace").splitlines())

    def stat_reader(stat: str, value: str = "") -> tuple | None:
        """(state, number, proof, evidence, missing) from the places our code names this stat id."""
        hits = R["stats"].get(stat)
        if not hits:
            return None
        code = [h for h in hits if h[3] == "code" and not LISTS.search(h[0])]
        code.sort(key=lambda h: ({"score": 0, "note": 1, "unused": 2}[scores(h[2])], h[1]))
        if code:
            f, ln, fn, _ = code[0]
            use, (pr, test) = scores(fn), proof(stat, fn)
            ev = f"{f}:{ln} {fn}" + (f"; {test}" if test else "")
            if use == "score":
                return C, fn or "our model", pr, ev, ""
            return (H, fn, "static", ev, "read for a note only: no number moves") if use == "note" else \
                (N, "", "none", ev, "the function that reads it is used by nothing (UNVERIFIED)")
        note = [h for h in hits if h[3] != "code" and h[0].startswith(("builder/search", "builder/preview", "engine/"))]
        v = (value.split() or [""])[0].lstrip("+-")
        for f, ln, fn, _ in note[:12]:
            near = lines_of(f)[max(0, ln - 5):ln + 6]
            if re.search(r"not read|isn't read|unread|read nowhere|display|ignored|no effect", " ".join(near), re.I):
                continue
            if v and v not in ("0", "1") and any(re.search(rf"(?<![\d.]){re.escape(v)}(?![\d.])", x.split("#")[0]) for x in near):
                return P, fn or "our model", "static", f"{f}:{ln} {fn}", "its number is typed in our code, not read from the game's files: it goes stale at a patch"
        if note:
            f, ln, fn, _ = note[0]
            return N, "", "none", f"{f}:{ln} {fn}", "our code only names it in a note"
        return None

    @lru_cache(None)
    def body(fn: str, deep: int = 1) -> str:
        """A function's (or constant's) own text and that of what it uses, one step down."""
        where = funcs.get(fn, {}).get("at", "")
        f, _, ln = where.rpartition(":")
        if not f or not ln.isdigit():
            return ""
        lines, i = lines_of(f), int(ln)
        j = i
        while j < len(lines) and j < i + 400 and not re.match(r"(?:def |class |@|[A-Za-z_]\w* *(?::[^=]+)?= |local function |function )", lines[j]):
            j += 1
        text = "\n".join(lines[max(0, i - 4):j])
        if deep:
            text += "\n".join(body(r, 0) for r in funcs[fn]["refs"] if r != fn and r in funcs)
        return text.lower()

    @lru_cache(None)
    def speaks_of(fn: str, line: str) -> bool:
        """Does the reader's text hold the stat id, or two neighbouring words of the line (one of them long)?"""
        text = body(fn)
        if re.fullmatch(r"[\w+%\-]+", line):
            return line.lower() in text
        words = [w.lower() for w in re.findall(r"[A-Za-z']+", line)]
        plain_text = re.sub(r"[\\?()|:+*\[\]]+", " ", text)
        pairs = [(a, b) for a, b in zip(words, words[1:]) if max(len(a), len(b)) >= 6 and min(len(a), len(b)) >= 3 and {a, b}.isdisjoint(COMMON)]
        hit = sum(f"{a} {b}" in plain_text for a, b in pairs)
        return hit >= 2 or hit == 1 and len(pairs) <= 2

    def from_entry(e, line: str) -> tuple:
        ev = f"{at.get(e.id, 'ledger')} {e.id}"
        rep = [x for x in e.replace if x]
        pr, test = proof(e.id)
        if rep:
            adm = ADMITS.search(e.notes or "")
            low = P if adm and "used to" not in (e.notes or "") else C
            ours = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", re.sub(r"\{[^}]*\}\d*|\w+:\S+", "", " ".join(rep)))}
            if low == C and e.kind != "gem_stat" and ours - {0, 1, 2, 100, 1000} - {float(x) for x in re.findall(r"\d+(?:\.\d+)?", line)}:
                return P, "; ".join(rep)[:110], pr, ev + (f"; {test}" if test else ""), "a number in our wording is typed by us, not read from the game"
            return low, "; ".join(rep)[:110], pr, ev + (f"; {test}" if test else ""), adm.group(0)[:140] if adm and low == P else ""
        said = f"{e.title} {e.notes or ''} {e.raw.get('absorbed_by') or ''}"
        dull = re.search(r"no effect|\bdisplay|visual|\bart\b|animation|aiming|not read|nothing reads|0 against", e.title, re.I)
        if not dull:
            words = [w for w in dict.fromkeys(re.findall(r"[A-Za-z_]\w{5,}", said))
                     if ("_" in w or w.isupper() or re.search(r"[a-z][A-Z]", w)) and w not in GENERIC and w in funcs and scores(w) == "score"]
            sure = next((w for w in words if speaks_of(w, line)), None)
            if words:
                word, adm = sure or words[0], ADMITS.search(said)
                pr, test = proof(word, e.id)
                return (P if adm or not sure else C), word, pr if sure else "none", f"{funcs[word]['at']} {word}; {ev}" + (f"; {test}" if test and sure else ""), \
                    adm.group(0)[:140] if adm else "" if sure else "the ledger names a reader, but nothing in it speaks of this line: not proven"
        return N, "", "none", ev, "the old check called it covered, but the entry adds nothing: " + e.title[:150]

    @lru_cache(None)
    def by_line(line: str, rid: str = "") -> tuple:
        whole = by_one_line(line, rid)
        if whole[0] == N and " | " in line and (who := our_reader(line)) and scores(who[0][2]) == "score":
            return C, who[0][2] or "our model", proof(who[0][2])[0], f"{who[0][0]}:{who[0][1]} {who[0][2]}", ""
        parts = [x.strip() for x in line.split(" | ") if x.strip()]
        if whole[0] != N or len(parts) < 2:
            return whole
        got = [(x, by_one_line(x, rid)) for x in parts if not x.endswith(":")]
        good = [g for _, g in got if g[0] != N]
        if not good:
            return whole
        left = [f"{x[:70]} ({g[4][:60] or g[0]})" for x, g in got if g[0] != C]
        state = C if not left else H if all(g[0] == H for g in good) and len(good) == len(got) else P
        best = next((g for g in good if g[0] == C), good[0])
        weakest = next((g[2] for g in good if g[2] == "none"), next((g[2] for g in good if g[2] == "static"), best[2]))
        return state, best[1], weakest, f"{len(good)} of its {len(got)} lines are read: " + best[3], "; ".join(left)[:300]

    @lru_cache(None)
    def by_one_line(line: str, rid: str = "") -> tuple:
        t = tmpl(line)
        p, old, au = parsed.get(t), old_id.get((rid, t)) or old_t.get(t), audit.get(t)
        if not (p or {}).get("names") and t not in half and t not in gaps10 and cached.get(t):
            p = {"names": cached[t], "mods": []}
        entry = next((e for e in line_book if e.pattern.search(line) and ("bonded" not in e.kind or "bonded" in rid)), None)
        entry = entry or (by_id.get(old["entry"]) if old and old.get("entry") else None)
        first = None
        if entry is not None and entry.kind == "parse_checked":  # PoB's parse was read by hand and is right
            au, entry = au or ("RIGHT", "", "", f"ledger {entry.id}"), None
        if entry is not None:
            got = from_entry(entry, line)
            if got[0] != N:
                return got
            first = got
            held = [n for n in (p or {}).get("names", [])]
            if held == ["MovementSpeed"]:
                return C, "MovementSpeed", "static", "builder/search/objective.py:1316 clear_score (EffectiveMovementSpeedMod), 867 the movement speed floor; assumptions.py:2197, 23785", \
                    "on a boss it counts for the floor and a few mechanics only, not for dodging or reaching the boss; our ledger's old entry no-effect-movement-speed calls it 'no effect'"
            if held and p.get("mods") and all(read(n) for n in held) and t not in dropped:
                return H, ", ".join(held)[:110], "static", f"{got[3]}; PoB holds it: {', '.join(held)[:80]}", "PoB holds the value and shows it; our ledger says it moves nothing we calculate: " + entry.title[:120]
            if re.search(r"choice-headers|heading", entry.id + entry.title):
                return H, "", "static", got[3], "a heading: the choices under it have their own rows"
        names = [n for n in (p or {}).get("names", [])]
        on = old is None or old["reason"].startswith("PoB's parse read by hand and right") or old["category"] not in ("never-on", "misparse", "affix-noop", "passive-noop", "unique-noop", "base-implicit-noop")
        if names and on and entry is None:
            unread = [n for n in names if not read(n)]
            where = next((R["pob"][n.split(":")[-1]] for n in names if n.split(":")[-1] in R["pob"]), "asked for by a built name (coverage.calc_reads)")
            if not unread:
                if set(names) <= SHOWN:
                    who = our_reader(line)
                    ev = f"PoB {', '.join(names)} at {where}"
                    if who and scores(who[0][2]) == "score":
                        return H, ", ".join(names), "static", ev + f"; {who[0][0]}:{who[0][1]} {who[0][2]}", "shown, and read by our own code for what converts it; it moves no number by itself"
                    return H, ", ".join(names), "static", ev, "shown; it moves no number by itself"
                if t in dropped or all(m.get("t") == "FLAG" for m in p.get("mods") or [{}]) and re.search(r"\d(?!\d* seconds)[\d.)]*% chance|Gain \(?[\d.]+", line):
                    who = our_reader(line)
                    if who and scores(who[0][2]) == "score":
                        return C, who[0][2] or "our model", *proof(who[0][2])[:1], f"PoB at {where}; {who[0][0]}:{who[0][1]} {who[0][2]}", ""
                    return P, ", ".join(names)[:110], "static", f"PoB at {where}", dropped.get(t) or "PoB only notes that this can happen; the number isn't used"
                few = re.match(r"(\d+) of (\d+) lines", au[1]) if au else None  # the audit's finding is about a few carriers of this wording
                if few and int(few.group(1)) * 5 < int(few.group(2)):
                    return C, ", ".join(names)[:110], "audited", f"PoB at {where}; {au[3]}: right but for {au[1][:110]}", ""
                if au and not re.match(r"RIGHT", au[0]):
                    fixed = re.search(r"FIXED|[0-9a-f]{8}", au[2])
                    later = None if fixed else next((w for w in our_reader(line) if scores(w[2]) == "score" and w[2] and w[2] not in au[1]), None)
                    if later:  # a reader the audit doesn't name: written after it
                        return C, later[2], proof(later[2])[0], f"{later[0]}:{later[1]} {later[2]}; {au[3]}: was {au[0]}", ""
                    return (C if fixed else P), ", ".join(names)[:110], "audited", f"PoB at {where}; {au[3]}: {au[0]}; {au[2][:60]}", "" if fixed else f"{au[0]}: {au[1]}"
                return C, ", ".join(names)[:110], "audited" if au else "static", f"PoB at {where}" + (f"; {au[3]}: RIGHT" if au else ""), ""
        who = our_reader(line)
        if who:
            f, ln, fn = who[0]
            use, (pr, test) = scores(fn), proof(fn)
            ev = f"{f}:{ln} {fn}" + (f"; {test}" if test else "")
            if use == "score":
                adm = ADMITS.search(entry.notes or "") if entry else None
                return (P if adm else C), fn or "our model", pr, ev, adm.group(0)[:140] if adm else ""
            if use == "note":
                return H, fn, "static", ev, "read for a note only: no number moves"
        if entry is not None and entry.kind == "model":
            m = str(entry.raw.get("model") or "")
            fn = next((x for x in (m, m + "_model", m + "_uses", "_" + m) if x in funcs), "")
            if fn and scores(fn) == "score":
                return P, fn, "none", f"{funcs[fn]['at']} {fn}; {at.get(entry.id)}", "a model is named for it, but no text of ours that reads this line was found: not proven"
        if first:
            return first
        if names:
            unread = [n for n in names if not read(n)]
            if unread and len(unread) < len(names):
                return P, ", ".join(names)[:110], "static", "PoB's parse", "nothing asks for " + ", ".join(unread)[:120]
            why = "PoB's empty reading" if not names else f"nothing in PoB's calculation asks for {', '.join(unread)[:100]}" if unread else "PoB parses it behind a condition nothing switches on: " + (old or {}).get("reason", "")[:120]
            return N, "", "none", "searched: PoB's calculation, the ledger, builder/, bridge.lua", why
        if old and old["status"] == "model":
            return P, "a model", "none", "the old check: " + old["reason"][:110], "the old check says a model of ours covers it, but no text of ours that reads this line was found: not proven"
        if t in tree10 and t not in gaps10 and not p:
            return P, "PoB's parser", "none", f"{tree10[t]}: on the 1.0 tree and not among its passiveGaps", "PoB's parser read this line on the 1.0 tree; what it makes of it is in no file here, so not proven"
        if t in gaps10:
            return N, "", "none", f"{gaps10[t]} passiveGaps; the ledger, builder/, bridge.lua searched", "PoB can't read the line (the 1.0 tree's own list)"
        old_why = f" (old check: {old['status']}, {old['reason'][:90]})" if old else ""
        if not p and not old and t not in half and len(line) < 160 and pieces(line):
            return P, "PoB's parser", "none", "vendor/PathOfBuilding-PoE2/src/Modules/ModParser.lua (its phrase tables)", \
                "PoB's parser knows every piece of this wording, but no list here shows it reading the whole line: not proven"
        return N, "", "none", "searched: PoB's 1.0.1 parse, the ledger, builder/, bridge.lua", (f"PoB understands only a part of the line, so it leaves it out (it would have read it as {', '.join(half[t])[:60]})" if t in half else "PoB can't read the line" if p or old else "the line is in no list PoB reads") + old_why

    @lru_cache(None)
    def by_stat(skill: str, stat: str, value: str) -> tuple:
        x, old, au = skills.get((skill, stat)), old_g.get((skill, stat)), audit.get(stat)
        entry = by_id.get(old["entry"]) if old and old.get("entry") else None
        got = from_entry(entry, stat) if entry is not None else None
        if got and got[0] != N:
            return got
        if x and x["mapped"] and x["names"]:
            names = [n for n in x["names"]]
            unread = [n for n in names if not read(n)]
            where = next((R["pob"][n.split(":")[-1]] for n in names if n.split(":")[-1] in R["pob"]), "asked for by a built name (coverage.calc_reads)")
            if au and not au[0].startswith("RIGHT") and not re.search(r"FIXED|[0-9a-f]{8}", au[2]):
                return P, ", ".join(names)[:110], "audited", f"PoB at {where}; {au[3]}", f"{au[0]}: {au[1]}"
            if not unread:
                if all(n.startswith("Condition:") for n in names) and re.match(r"-?\d", value or "") and not re.match(r"1(?:\.0)?(?:$| )", value):
                    ours = stat_reader(stat, value)
                    if ours and ours[0] == C:
                        return ours
                    return P, ", ".join(names)[:110], "static", f"PoB at {where}", f"PoB only notes that this can happen; the amount ({value}) isn't used"
                return C, ", ".join(names)[:110], "audited" if au else "static", f"PoB at {where}" + (f"; {au[3]}" if au else ""), ""
            if len(unread) < len(names):
                return P, ", ".join(names)[:110], "static", f"PoB at {where}", "nothing asks for " + ", ".join(unread)[:120]
        ours = stat_reader(stat, value)
        if ours and ours[0] in (C, P, H):
            if ours[0] == C and len(shared[stat]) > 1 and not (old and old["status"] in ("model", "ledger", "pob")):
                return P, ours[1], ours[2], ours[3], f"our code reads this stat, but {len(shared[stat])} skills carry it and no record says it is read for this one"
            return ours
        if x is None and skill in known_skills and stat in every_skill:  # (an alternate quality or a level-only stat: PoB's map for all skills holds it)
            names = every_skill[stat]
            if names and all(read(n) for n in names):
                return C, ", ".join(names)[:110], "static", "PoB SkillStatMap.lua, the map for every skill" + ("; its value is 0" if (value.split() or [""])[0] in ("0", "0.0") else ""), ""
            if not names:
                return N, "", "none", "PoB's SkillStatMap.lua lists it with no modifier", "PoB marks it as known and does nothing with it"
        if x and x["mapped"] and not x["names"]:
            if old and old["status"] == "pob" and old["reason"]:
                return C, "a skill setting", "static", "SkillStatMap: " + old["reason"][:120], ""
            return N, "", "none", "PoB's stat map lists it with no modifier", "PoB marks it as known and does nothing with it"
        if entry is not None and entry.kind == "model" or old and old["status"] == "model":
            return P, str((entry.raw.get("model") if entry else "") or "a model"), "none", at.get(entry.id, "the old check") if entry else "the old check: " + old["reason"][:80], "a model is named for it, but no text of ours that reads this stat was found: not proven"
        if got:
            return got
        if ours:
            return ours
        why = "PoB never reads this stat" if skill in known_skills else "the skill is not in PoB's data"
        return N, "", "none", "searched: PoB's stat maps, the ledger, builder/, bridge.lua", why

    every_skill, smap = {}, (ROOT / "vendor/PathOfBuilding-PoE2/src/Data/SkillStatMap.lua").read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r'^\["([^"\]]+)"\] = \{(.*?)^\},', smap, re.S | re.M):
        every_skill[m.group(1)] = list(dict.fromkeys(re.findall(r'(?:mod|flag)\("([\w:]+)"', m.group(2)) + (["SkillData"] if "skill(" in m.group(2) else [])))
    shared = defaultdict(set)
    for part in ("gems", "monsters"):
        with open(out / f"things_{part}.tsv", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                shared[r["stat"]].add(r["part"].split(":")[0])

    # --- what the search and the form can choose --------------------------------------------------------------------
    off = {s: t for s, t in switched_off.ROWS}
    gems = {g["name"] for g in json.loads((dump / "gems.json").read_text(encoding="utf-8"))["gems"]}
    extra = (ROOT / "builder/data/tool_gems.json").read_text(encoding="utf-8") + "".join(
        p.read_text(encoding="utf-8") for p in (ROOT / "builder/preview").glob("*.json"))
    bases = (dump / "bases.json").read_text(encoding="utf-8") + (ROOT / "builder/data/weapon_bases_10.json").read_text(encoding="utf-8")
    uniq = (dump / "uniques.json").read_text(encoding="utf-8") + (ROOT / "builder/data/tool_uniques.json").read_text(encoding="utf-8")
    boss_ids = (ROOT / "builder/data/boss_skill_hits.json").read_text(encoding="utf-8") + (ROOT / "builder/data/boss_skill_areas.json").read_text(encoding="utf-8")

    @lru_cache(None)
    def offered(kind: str, name: str, part: str) -> str:
        if kind in SWITCH_KINDS and SWITCH_KINDS[kind] in off:
            return f"no: {SWITCH_KINDS[kind]} is off (switched_off.py: {off[SWITCH_KINDS[kind]]})"
        if name.startswith(("Alloy",)) or "Alloy" in part:
            return "no: POE2_SEARCH_ALLOYS is off (switched_off.py)"
        if kind in GEMS and kind not in ("minion skill", "player skill without a gem"):
            return "yes" if name in gems or json.dumps(name)[1:-1] in extra else "no: in no gem list the search uses (dump gems.json, tool_gems.json, preview)"
        if kind.startswith(("base item", "flask or charm base")):
            return "yes" if json.dumps(name)[1:-1] in bases else "no: in no base list the search uses (bases.json, weapon_bases_10.json)"
        if kind == "unique":
            return "yes" if json.dumps(name)[1:-1] in uniq or json.dumps(name, ensure_ascii=False)[1:-1] in uniq else "no: in no unique list the search uses"
        if kind in ("map modifier", "tablet modifier", "map item", "map item implicit", "atlas passive", "atlas modifier", "map fragment modifier",
                    "relic modifier (Sekhemas)", "Trial of Chaos modifier", "Trial of the Sekhemas effect", "map content", "expedition modifier"):
            return "no: the form only offers a plain map or a tier-15 map with 3 tablets (packs.py JUICE)"
        return "yes"

    def contexts(kind: str, row: dict, got: tuple) -> tuple[str, str, str]:
        st, number = got[0], got[1]
        if kind == "boss preset":
            return st, st, N
        if kind == "boss skill":
            return st, st, N
        if kind in WORLD and kind != "buff or debuff":
            return N if kind != "ground effect" else st, N if kind != "ground effect" else st, st
        if number == "MovementSpeed":
            return P, P, st
        if st in (C, P) and KILL.search(row["line"] + " " + row["stat"]):
            fn = got[3].split(" ")[1].rstrip(";") if got[3].startswith("builder/") and " " in got[3] else ""
            if fn in kills:
                return st, st, st
            return st, P, P
        return st, st, st

    # --- our code's own text without its comments, to look a buff or keyword up by name ------------------------------
    text_of, owners = {}, defaultdict(list)
    for f, d in funcs.items():
        file, _, ln = d["at"].rpartition(":")
        if ln.isdigit():
            owners[file].append((int(ln), f))
    for file in list(owners):
        if file.startswith(("builder/search/", "builder/preview/", "engine/")) and not LISTS.search(file) and (ROOT / file).exists():
            owners[file].sort()
            text_of[file] = [re.sub(r"(?:^|\s)(?:#|--).*$", "", x).lower() for x in lines_of(file)]
    where_word = defaultdict(set)
    for file, ls in text_of.items():
        for i, x in enumerate(ls):
            for w in set(re.findall(r"[a-z']{4,}", x)):
                where_word[w].add((file, i))

    @lru_cache(None)
    def named_in_code(name: str) -> tuple | None:
        """(place, function) of a line of ours that holds this name and can move the score."""
        low = name.lower().strip()
        words = re.findall(r"[a-z']{4,}", low)
        if not words or len(low) < 5 or low in COMMON:
            return None
        spots = set.intersection(*(where_word.get(w, set()) for w in words))
        for file, i in sorted(spots)[:400]:
            if not re.search(rf"(?<![a-z]){re.escape(low)}(?![a-z])", text_of[file][i]):
                continue
            fn = next((f for ln, f in reversed(owners[file]) if ln <= i + 1), "")
            if fn and scores(fn) == "score":
                return f"{file}:{i + 1}", fn
        return None

    @lru_cache(None)
    def models_of(name: str) -> tuple:
        """Every (place, function) of ours that names this gem outside a comment and can move the score."""
        low = re.sub(r" (?:i|ii|iii|iv|v)$", "", name.lower().strip())
        words = re.findall(r"[a-z']{4,}", low)
        if not words:
            return ()
        got = {}
        for file, i in sorted(set.intersection(*(where_word.get(w, set()) for w in words)))[:600]:
            if re.search(rf"(?<![a-z]){re.escape(low)}(?![a-z])", text_of[file][i]):
                fn = next((f for ln, f in reversed(owners[file]) if ln <= i + 1), "")
                if fn and scores(fn) == "score":
                    got.setdefault(fn, f"{file}:{i + 1}")
        return tuple(got.items())

    @lru_cache(None)
    def by_gem_name(name: str, stat: str, what: str = "gem") -> tuple | None:
        """A model of ours for this gem whose text speaks of this stat's own words."""
        own = set(re.findall(r"[a-z]{4,}", name.lower()))
        words = [w for w in re.findall(r"[a-z]{5,}", stat.lower()) if w not in own and w not in DULL]
        for fn, place in models_of(name):
            text = body(fn, 0)
            hit = next((w for w in words if w[:7] in text), None)
            if hit or not words and what == "gem":
                return P, fn, "none", f"{place} {fn}", f"a model of ours is written for this {what} by its name" + (f" and speaks of '{hit}'" if hit else "") + "; that it counts this stat is not proven"
        return None

    # --- the walk ----------------------------------------------------------------------------------------------------
    unique_lines = {tmpl(u["line"]) for u in raw["uniques"]}
    rows_in = []
    for part in ("gems", "monsters", "mods", "items", "passives", "world", "keywords"):
        with open(out / f"things_{part}.tsv", encoding="utf-8") as f:
            rows_in += list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    base_names = {r["name"] for r in rows_in if r["kind"] in ("base item", "flask or charm base")}
    base_names |= {f"{x} {n}" for n in base_names for x in ("Runeforged", "Runemastered")}
    unique_lines |= {tmpl(r["line"]) for r in rows_in if r["kind"] == "unique" and r["obtain"] == "yes"}
    joined: dict[str, tuple] = {}  # a sentence the game breaks over two or three lines, read by our code as one
    for i, r in enumerate(rows_in):
        if r["kind"] != "unique" or not r["line"]:
            continue
        for n in (2, 3):
            some = rows_in[i:i + n]
            if len(some) == n and all(x["name"] == r["name"] and x["part"].split(",")[0] == r["part"].split(",")[0] and x["line"] for x in some):
                text = " ".join(x["line"] for x in some)
                who = [w for w in our_reader(text) if scores(w[2]) == "score" and comp_covers(w, some, text)]
                for x in some if who else ():
                    joined.setdefault(x["line"], who[0])
    done, terms = [], defaultdict(Counter)
    grams: dict[str, set] = {}
    keyword = {r["name"].lower() for r in rows_in if r["kind"] == "keyword" and r["name"]}

    def words_in(line: str) -> set:
        if line not in grams:
            w = re.findall(r"[a-z']+", line.lower())
            grams[line] = {g for n in range(1, 5) for i in range(len(w) - n + 1) if (g := " ".join(w[i:i + n])) in keyword}
        return grams[line]

    base_ok = defaultdict(set)
    for r in rows_in:
        if r["kind"] in ("base item", "flask or charm base", "map item"):
            base_ok[r["name"]].add(r["obtain"] != "no")
    for r in rows_in:
        if r["id"].startswith("ExpeditionRelic") and r["kind"] == "unique or implicit modifier":
            r["kind"] = "expedition modifier"
        if r["kind"] == "base implicit modifier" and r["why"].startswith("implicit of ") and r["obtain"] != "no":
            base = r["why"][12:]
            if base_ok.get(base) == {False} or r["id"].startswith("Heist"):
                r["obtain"], r["why"] = "no", f"implicit of {base}, which a player can't get now" + (" (Heist, a Path of Exile 1 league)" if r["id"].startswith("Heist") else "")
        kind, stat, line = r["kind"], r["stat"], r["line"]
        if kind == "keyword":
            continue
        skill = r["part"].split(":")[0]
        if stat in GEM_DATA:
            what, where = GEM_DATA[stat]
            ok = skill in known_skills
            got = (C, what, "static", f"PoB {where} from the skill's level data", "") if ok else (N, "", "none", "dump coverage.json skills", "the skill is not in PoB's data")
        elif stat.startswith("base:"):
            where = BASE_DATA.get(stat)
            got = (C, stat[5:], "static", f"PoB {where}", "") if where else (C, stat[5:], "static", "PoB Item.lua flaskData; builder/search/flasks.py", "")
        elif stat.startswith("boss:"):
            got = (C, stat[5:], "static", "builder/search/bosses.py", "")
        elif stat == "grants_skill":
            ok = r["value"] in gems or json.dumps(r["value"])[1:-1] in extra
            got = (C, "the granted skill", "static", "its own rows under the skill's name", "") if ok else (N, "", "none", "dump gems.json, tool_gems.json", "the granted skill is in no list we use")
        elif kind == "boss skill":
            hit = f'"{skill}"' in boss_ids
            if hit and re.search(r"damage|attack|crit|penetrat|area|radius|duration|cooldown|speed", stat):
                got = (P, "the boss's hits on you", "static", "builder/data/boss_skill_hits.json / boss_skill_areas.json, boss_hits.py:412", "the skill's hit is in our table; this stat's own part was not checked one by one")
            else:
                got = (N, "", "none", "boss_skill_hits.json, boss_skill_areas.json, builder/", "this boss skill is in no table of ours" if not hit else "the skill's hit is counted, this stat isn't")
        elif kind in GEMS and stat:
            got = by_stat(skill, stat, r["value"])
            if got[0] == P and line and "only notes that this can happen" in got[4] and (who := our_reader(line)) and scores(who[0][2]) == "score":
                got = (C, who[0][2], proof(who[0][2])[0], f"{got[3]}; {who[0][0]}:{who[0][1]} {who[0][2]} (the gem's own text is among the lines it reads)", "")
            if got[0] == N and not INNER.search(stat) and "adds nothing" not in got[4]:
                got = by_gem_name(r["name"], stat) or got
        elif kind in WORLD:
            got = stat_reader(stat, r["value"]) if stat else None
            if got is None or got[0] == N:
                l2 = by_line(line) if kind in ("atlas passive", "Genesis Tree or other passive", "buff or debuff") and line else None
                got = l2 if l2 and l2[0] != N and l2[3].startswith("builder") else got or (N, "", "none", "searched: builder/, bridge.lua, the ledger", "nothing of ours names it")
        elif kind == "unique" and (line in base_names or re.match(r"(?:Armour|Evasion(?: Rating)?|Energy Shield|Runic Ward|Ward|Quality|Sockets|LevelReq|Limited to|Radius|Source|Implicits|Variant|League)\b.*:|Requires ", line)):
            got = (H, "", "static", "the item's own rows (its base, its totals)", "its base's name or a shown total: the base has its own rows, the total is worked out from them")
        elif kind == "jewel socket" or line == "Jewel Socket":
            got = (C, "the jewel in it", "static", "coverage.py SOCKET_LABEL (probe POE2T6993): PoB's tree makes the node a socket", "")
        elif line == "(no stats)":
            got = (H, "", "static", "the tree file PoB and our search read holds the node", "the game gives the node no stat: it is held and shown, and moves nothing by itself")
        elif line and not re.match(r"\((?![-+]?\d)", line):  # "(no stats)" is a note, "(50-100)% increased" is a line
            got = by_line(line, r["id"] + (" bonded" if r["part"].endswith(" bonded") else ""))
            if got[0] == N and stat:
                got = (lambda s: s if s and s[0] != N else got)(stat_reader(stat, r["value"]))
            if got[0] == N and kind == "unique" and line in joined:
                f, ln, fn = joined[line]
                got = (C, fn or "our model", proof(fn)[0], f"{f}:{ln} {fn} (the sentence runs over several lines)", "")
            if got[0] == N and kind in ("unique", "notable", "ascendancy passive") and len(r["name"]) > 7 and r["name"].lower() not in keyword:
                got = by_gem_name(r["name"], line, "item" if kind == "unique" else "passive") or got
        elif stat:
            got = stat_reader(stat, r["value"]) or (N, "", "none", "searched: builder/, bridge.lua, the ledger", "a stat the game shows no text for; nothing of ours names it")
        else:
            got = (N, "", "none", "", "the files give no stat for it: " + (line or "nothing"))
        if kind in WORLD and got[0] == C and kind not in ("buff or debuff", "atlas passive", "Genesis Tree or other passive") and not re.search(r"packs\.py|boss", got[3]):
            got = (P, *got[1:4], "our code reads this stat on your side (a tamed beast, a spectre or your own gear), not on the monsters or the area you fight in")
        if kind == "quest reward" and got[0] == N and r["part"].startswith("offer"):
            got = (H, "", "static", "the item has its own rows in this table", "a quest hands out this item: the item is judged in its own rows; that a quest gives it moves nothing")
        if kind == "buff or debuff" and got[0] == N and (seen := named_in_code(r["name"])):
            got = (P, seen[1], "none", f"{seen[0]} {seen[1]}", "our code works with this buff by name; whether it counts this stat of it is not proven")
        if kind == "buff or debuff" and got[0] == C:
            got = (P, *got[1:4], "the stat is read somewhere; whether it is read for this buff was not checked")
        if got[0] == N and stat.startswith("quality_display"):
            got = (*got[:4], "the game's switch for showing a text: the number it shows is worked out from this skill's other stats, which have their own rows")
        b, a, m = contexts(kind, r, got)
        if r["kind"] == "unique or implicit modifier" and line and tmpl(line) in unique_lines:
            r["obtain"], r["why"] = "yes", "a live unique carries this line (PoB's or our own list)"
        if kind in ("base item", "base item implicit") and r["part"] in UNRELEASED:
            r["obtain"], r["why"] = "no", "weapon class not released (builder/data/game_rules.yaml weapon_classes.unreleased)"
        if line and r["obtain"] != "no":  # who carries it was looked up by hand in the old check
            t = tmpl(line)
            o = old_id.get((r["id"], t)) or (old_t.get(t) if r["why"].startswith("GenerationType unique") else None)
            au = audit.get(t)
            if au and au[0].startswith("NOT REACHED") and r["why"].startswith("GenerationType unique"):
                r["obtain"], r["why"] = "no", f"{au[3]}: {au[0]}: {au[1]}"
            if o and o["status"] == "unreachable":
                r["obtain"], r["why"] = "no", f"coverage.py's carrier research: {o['reason'][:200]}"
        offer = offered(kind, r["name"], r["part"])
        state = "NOT OBTAINABLE NOW" if r["obtain"] == "no" else "NOT OFFERED" if offer.startswith("no") and got[0] != N else got[0]
        done.append({**r, "state": state, "counts": got[0], "boss": b, "boss_adds": a, "mapping": m, "offered": offer, "number": got[1],
                     "proof": got[2], "evidence": got[3], "missing": got[4]})
        if line and r["obtain"] != "no":
            for w in words_in(line):
                terms[w][got[0]] += 1
    catalog = {}
    for m in json.loads((dump / "mechanics.json").read_text(encoding="utf-8"))["mechanics"]:
        for t in [m["name"], *m.get("terms", [])]:
            catalog.setdefault(t.lower(), m)
    for r in rows_in:
        if r["kind"] != "keyword":
            continue
        c, m = terms.get(r["name"].lower(), Counter()), catalog.get(r["name"].lower())
        n = sum(c.values())
        st = N if not n or not (c[C] + c[P] + c[H]) else C if c[C] == n else P
        ev = f"{c[C]} of {n} lines that name it are counted, {c[P]} partly, {c[H]} carried, {c[N]} not" if n else "no line in the inventory names it"
        if m:
            ev += f"; catalog {m['id']}: {str(m.get('pob'))}"
        why = "" if st == C else "its lines that don't count: filter this table by the word" if n else "no line names it, and our code doesn't either"
        if st == N and (seen := named_in_code(r["name"])):
            st, ev, why = P, f"{ev}; {seen[0]} {seen[1]}", "our code works with it by name; how much of its rule is counted is not proven"
        done.append({**r, "state": "NOT OBTAINABLE NOW" if r["obtain"] == "no" else st, "counts": st, "boss": st, "boss_adds": st, "mapping": st,
                     "offered": "yes", "number": "", "proof": "none" if not n else "static", "evidence": ev,
                     "missing": why})
    cols = [k for k in done[0]]
    with open(out / "everything.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(cols) + "\n")
        for r in done:
            f.write("\t".join(re.sub(r"[\t\r\n]+", " | ", str(r[k])) for k in cols) + "\n")
    print("rows", len(done), Counter(r["state"] for r in done))
    print("counts", Counter(r["counts"] for r in done), "proof", Counter(r["proof"] for r in done if r["counts"] == C))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:4]))
