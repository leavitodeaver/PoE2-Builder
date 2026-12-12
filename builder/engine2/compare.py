"""ENGINE3 (PLAN area H): the offline comparer. A golden recording (PoB's answers) against a candidate's answers to the
same calls (golden.answer_with), output by output, with tolerances, an expected-differences register and a summary per
area (A1-A12), so a cut-over can say "area X matches on N builds" (PLAN §3.3-3.4).

How an answer is compared:
1. Both sides are NORMALISED by tables/pob_nondeterminism.tsv: what two PoB runs of the same calls are proven to give
   differently (a list PoB fills by walking a text-keyed table, a stopwatch reading). Only those rules; any other
   difference counts.
2. Both are FLATTENED to leaves: a path ("stats.TotalDPS", "groups[2].gems[0].name") and a value.
3. Each path gets an AREA and a TOLERANCE from tables/areas.tsv (for each, the first matching row that sets it):
   "exact" (counts, levels, indices), "rel:<x>" (|a-b| <= x * max(|a|, |b|), or both under 1e-12), or "ignore" (a value
   that names no build number, e.g. a stopwatch). No row: area "A?"; numbers rel:1e-6 (PLAN §3.3). Text, flags and
   null are always compared exactly.
4. A difference outside tolerance is EXPECTED when a row of tables/expected_diffs.tsv covers it (the audit says PoB is
   wrong there; the row must cite its audit row); otherwise UNEXPLAINED.

A build MATCHES on an area when it has at least one compared output there and no unexplained difference there.
"""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from builder.engine2 import golden

TABLES = Path(__file__).resolve().parent / "tables"
AREAS = ("A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11", "A12", "A?")
MISSING = "<missing>"


def _rows(path: Path) -> list[dict]:
    """A TSV with a header; lines starting with # are notes. Read as text (LF or CRLF)."""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    return list(csv.DictReader(lines, delimiter="\t", quoting=csv.QUOTE_NONE))


# -- the tables -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class AreaRule:
    method: re.Pattern
    path: re.Pattern
    area: str  # "" = this row sets no area
    tolerance: str  # exact | rel:<x> | ignore | "" (sets none)
    why: str


def load_areas(path: Path | None = None) -> list[AreaRule]:
    """areas.tsv: method (regex, whole name), path (regex, searched in the path with list positions as "[]"), area,
    tolerance, why. A row may set the area, the tolerance or both (an empty cell sets nothing); for each leaf the
    first row setting each one wins."""
    rules = []
    for row in _rows(path or TABLES / "areas.tsv"):
        tol = (row.get("tolerance") or "").strip()
        if tol and not (tol in ("exact", "ignore") or re.fullmatch(r"rel:[0-9.eE+-]+", tol)):
            raise ValueError(f"areas.tsv: tolerance {tol!r} (exact | rel:<x> | ignore)")
        area = (row.get("area") or "").strip()
        if area and area not in AREAS:
            raise ValueError(f"areas.tsv: area {area!r}")
        if not area and not tol:
            raise ValueError(f"areas.tsv: a row that sets nothing: {row}")
        rules.append(AreaRule(re.compile(row["method"]), re.compile(row["path"]), area, tol, row.get("why", "")))
    return rules


@dataclass(frozen=True)
class OrderRule:
    method: str
    path: str  # dotted path to the value inside the answer ("" = the whole answer)
    rule: str  # order_free | order_free_deep | xml_table_lines | drop_key
    evidence: str


def load_nondeterminism(path: Path | None = None) -> list[OrderRule]:
    rules = []
    for row in _rows(path or TABLES / "pob_nondeterminism.tsv"):
        if row["rule"] not in ("order_free", "order_free_deep", "xml_table_lines", "drop_key"):
            raise ValueError(f"pob_nondeterminism.tsv: rule {row['rule']!r}")
        if not row.get("evidence", "").strip():
            raise ValueError(f"pob_nondeterminism.tsv: {row['method']} {row['path']}: no evidence")
        rules.append(OrderRule(row["method"], row["path"], row["rule"], row["evidence"]))
    return rules


@dataclass(frozen=True)
class Expected:
    id: str
    build: re.Pattern
    method: re.Pattern
    path: re.Pattern
    audit: str
    pob_reading: str
    our_reading: str
    evidence: str


def load_expected(path: Path | None = None) -> list[Expected]:
    """The expected-differences register. Every row must cite the audit row that says PoB is wrong there (PLAN §3.2):
    a row without one is refused, so nothing is let through on say-so."""
    out = []
    for row in _rows(path or TABLES / "expected_diffs.tsv"):
        if not row.get("audit", "").strip():
            raise ValueError(f"expected_diffs.tsv {row.get('id')}: no audit row cited")
        out.append(Expected(row["id"], re.compile(row.get("build") or ".*"), re.compile(row["method"]),
                            re.compile(row["path"]), row["audit"], row.get("pob_reading", ""),
                            row.get("our_reading", ""), row.get("evidence", "")))
    return out


# -- normalising and flattening -------------------------------------------------------------------------------------

def _sorted_list(items: list) -> list:
    return sorted(items, key=lambda item: json.dumps(item, sort_keys=True))


def _deep_sorted(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _deep_sorted(v) for k, v in value.items()}
    if isinstance(value, list):
        return _sorted_list([_deep_sorted(v) for v in value])
    return value


def _drop_key(value: Any, key: str) -> Any:
    if isinstance(value, dict):
        return {k: _drop_key(v, key) for k, v in value.items() if k != key}
    if isinstance(value, list):
        return [_drop_key(v, key) for v in value]
    return value


def _at(value: Any, path: str, change) -> Any:
    """`value` with change() applied to the part at the dotted `path` (unchanged where the path isn't there)."""
    if not path:
        return change(value)
    head, _, rest = path.partition(".")
    if isinstance(value, dict) and head in value:
        return {**value, head: _at(value[head], rest, change)}
    return value


def normalise(method: str, answer: Any, rules: Iterable[OrderRule]) -> Any:
    from builder.pob.replay import table_order_free

    for rule in rules:
        if rule.method not in (method, "*"):
            continue
        if rule.rule == "order_free":
            answer = _at(answer, rule.path, lambda v: _sorted_list(v) if isinstance(v, list) else v)
        elif rule.rule == "order_free_deep":
            answer = _at(answer, rule.path, _deep_sorted)
        elif rule.rule == "xml_table_lines":
            answer = _at(answer, rule.path, lambda v: table_order_free(v) if isinstance(v, str) else v)
        elif rule.rule == "drop_key":
            answer = _drop_key(answer, rule.path)
    return answer


def flatten(value: Any, path: str = "", out: dict | None = None) -> dict[str, Any]:
    """Leaves of an answer by path. Empty dicts / lists are leaves too ({} / []), so a missing table shows."""
    out = {} if out is None else out
    if isinstance(value, dict) and value:
        for k, v in value.items():
            flatten(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(value, list) and value:
        for i, v in enumerate(value):
            flatten(v, f"{path}[{i}]", out)
    elif isinstance(value, str) and "\n" in value:  # a long text (exportXml): line by line, so a diff names the line
        for i, line in enumerate(value.split("\n")):
            out[f"{path}#{i + 1}"] = line
    else:
        out[path] = value
    return out


# -- comparing ------------------------------------------------------------------------------------------------------

@dataclass
class Diff:
    session: str
    index: int  # the call's position in its session
    method: str
    path: str
    pob: Any
    candidate: Any
    area: str
    kind: str  # value | missing | extra | type | error | call
    expected: str | None = None  # the expected_diffs.tsv id that explains it

    def row(self) -> dict:
        return {"session": self.session, "call": self.index, "method": self.method, "path": self.path,
                "pob": self.pob, "candidate": self.candidate, "area": self.area, "kind": self.kind,
                "expected": self.expected}


@dataclass
class Result:
    build: str
    compared: dict[str, int] = field(default_factory=lambda: {a: 0 for a in AREAS})
    diffs: list[Diff] = field(default_factory=list)
    calls: int = 0

    def unexplained(self, area: str | None = None) -> list[Diff]:
        return [d for d in self.diffs if d.expected is None and (area is None or d.area == area)]

    def matches(self, area: str) -> bool:
        return self.compared.get(area, 0) > 0 and not self.unexplained(area)


class Comparer:
    def __init__(self, areas: list[AreaRule] | None = None, order: list[OrderRule] | None = None,
                 expected: list[Expected] | None = None, strict: bool = False) -> None:
        """strict (the determinism check, PoB against PoB): every difference counts, whatever its tolerance (a
        stopwatch's too), and nothing is expected."""
        self.strict = strict
        self.areas = load_areas() if areas is None else areas
        self.order = load_nondeterminism() if order is None else order
        self.expected = load_expected() if expected is None else expected
        self._memo: dict[tuple[str, str], tuple[str, str]] = {}
        self._counts: dict[tuple[str, str], dict[str, int]] = {}  # (method, answer JSON) -> leaves per area

    DEFAULT_TOLERANCE = "rel:1e-6"  # PLAN §3.3: numbers relative 1e-6 unless a row says exact; text and flags are exact anyway

    def rule(self, method: str, path: str) -> tuple[str, str]:
        """(area, tolerance) for one leaf: the first areas.tsv row setting each, matched on the path with list positions
        written "[]" ("groups[].gems[].name"), so one row covers every item of a list. No row: "A?" / rel:1e-6."""
        key = (method, re.sub(r"\[\d+\]", "[]", re.sub(r"#\d+$", "#", path)))
        found = self._memo.get(key)
        if found is None:
            rows = [r for r in self.areas if r.method.fullmatch(method) and r.path.search(key[1])]
            area = next((r.area for r in rows if r.area), "A?")
            tolerance = next((r.tolerance for r in rows if r.tolerance), self.DEFAULT_TOLERANCE)
            found = self._memo[key] = (area, tolerance)
        return found

    def within(self, tolerance: str, a: Any, b: Any) -> bool:
        if isinstance(a, bool) != isinstance(b, bool):  # (True == 1 in Python: a flag never equals a number)
            return False
        if a == b:
            return True
        if self.strict:
            return isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b)
        if tolerance == "ignore":
            return True
        if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            return False
        if tolerance == "exact":
            return False
        if math.isnan(a) and math.isnan(b):
            return True
        x = float(tolerance.partition(":")[2])
        scale = max(abs(a), abs(b))
        return scale < 1e-12 or abs(a - b) <= x * scale

    def explain(self, build: str, diff: Diff) -> str | None:
        if self.strict:
            return None
        for row in self.expected:
            if row.build.search(build) and row.method.fullmatch(diff.method) and row.path.search(diff.path):
                return row.id
        return None

    def compare_answer(self, build: str, session: str, index: int, method: str, pob: golden.Call,
                       cand: golden.Call, result: Result) -> None:
        """One call: PoB's answer against the candidate's, every leaf."""
        result.calls += 1
        if pob.error is not None or cand.error is not None:
            area = self.rule(method, "")[0]
            result.compared[area] += 1
            if (pob.error is None) != (cand.error is None):
                self._add(build, result, Diff(session, index, method, "", pob.error or "<answer>",
                                              cand.error or "<answer>", area, "error"))
            return
        raw_a, raw_b = pob.answer_text(), cand.answer_text()
        if raw_a == raw_b:  # (the common case: the same text, no leaf can differ; nothing decoded is kept)
            self._count(method, raw_a, pob.fresh_answer, result)
            return
        answer_a, answer_b = pob.fresh_answer(), cand.fresh_answer()
        text = json.dumps(answer_a, sort_keys=True)
        if text == json.dumps(answer_b, sort_keys=True):  # (equal but for key order)
            self._count(method, text, lambda: answer_a, result)
            return
        a = flatten(normalise(method, answer_a, self.order))
        b = flatten(normalise(method, answer_b, self.order))
        for path in list(a) + [p for p in b if p not in a]:
            area, tolerance = self.rule(method, path)
            if tolerance == "ignore" and not self.strict:
                continue
            result.compared[area] += 1
            if path not in b:
                self._add(build, result, Diff(session, index, method, path, a[path], MISSING, area, "missing"))
            elif path not in a:
                self._add(build, result, Diff(session, index, method, path, MISSING, b[path], area, "extra"))
            elif not self.within(tolerance, a[path], b[path]):
                kind = "value" if type(a[path]) is type(b[path]) or all(
                    isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a[path], b[path])) else "type"
                self._add(build, result, Diff(session, index, method, path, a[path], b[path], area, kind))

    def _count(self, method: str, text: str, decode, result: Result) -> None:
        """An answer equal on both sides: its leaves counted per area (cached by its text)."""
        counts = self._counts.get((method, text))
        if counts is None:
            counts = self._counts[(method, text)] = self._leaf_areas(method, decode())
            if len(self._counts) > 20000:
                self._counts.clear()
        for area, n in counts.items():
            result.compared[area] += n

    def _leaf_areas(self, method: str, answer: Any) -> dict[str, int]:
        """How many compared leaves an answer has per area (the "ignore" ones left out, unless strict)."""
        counts: dict[str, int] = {}
        for path in flatten(normalise(method, answer, self.order)):
            area, tolerance = self.rule(method, path)
            if tolerance == "ignore" and not self.strict:
                continue
            counts[area] = counts.get(area, 0) + 1
        return counts

    def _add(self, build: str, result: Result, diff: Diff) -> None:
        diff.expected = self.explain(build, diff)
        result.diffs.append(diff)

    def compare(self, pob: golden.Recording, candidate: golden.Recording) -> Result:
        """Every session's calls, paired by position. A pair whose calls differ (method or arguments) is a "call"
        difference and ends that session's comparison: the two engines were not asked the same thing after it."""
        build = str(pob.build.get("name"))
        result = Result(build)
        for session in pob.sessions:
            try:
                other = candidate.session(session.name)
            except KeyError:
                result.diffs.append(Diff(session.name, 0, "", "", "<session>", MISSING, "A?", "call"))
                continue
            for index, (p, c) in enumerate(zip(session.calls, other.calls)):
                if p.key() != c.key():
                    result.diffs.append(Diff(session.name, index, p.method, "", p.key()[:300], c.key()[:300], "A?", "call"))
                    break
                self.compare_answer(build, session.name, index, p.method, p, c, result)
            else:
                if len(session.calls) != len(other.calls):
                    result.diffs.append(Diff(session.name, min(len(session.calls), len(other.calls)), "", "",
                                             f"{len(session.calls)} calls", f"{len(other.calls)} calls", "A?", "call"))
        return result


# -- the summary ----------------------------------------------------------------------------------------------------

def summary(results: list[Result]) -> dict:
    """Per area: outputs compared, differences (expected / unexplained), and the builds it matches on."""
    out = {}
    for area in AREAS:
        compared = sum(r.compared.get(area, 0) for r in results)
        if not compared and not any(d.area == area for r in results for d in r.diffs):
            continue
        out[area] = {
            "outputs_compared": compared,
            "expected": sum(1 for r in results for d in r.diffs if d.area == area and d.expected),
            "unexplained": sum(len(r.unexplained(area)) for r in results),
            "builds_matching": sorted(r.build for r in results if r.matches(area)),
            "builds_with_outputs": sorted(r.build for r in results if r.compared.get(area, 0)),
        }
    return out


def text_summary(results: list[Result], limit: int = 20) -> str:
    lines = []
    for area, row in summary(results).items():
        lines.append(f"{area}: matches on {len(row['builds_matching'])} of {len(row['builds_with_outputs'])} builds; "
                     f"{row['outputs_compared']} outputs compared, {row['unexplained']} unexplained, "
                     f"{row['expected']} expected differences")
    for r in results:
        bad = r.unexplained()
        lines.append(f"{r.build}: {r.calls} calls, {len(bad)} unexplained differences")
        for d in bad[:limit]:
            lines.append(f"  {d.session}#{d.index} {d.method} {d.path} [{d.area} {d.kind}]: "
                         f"PoB {json.dumps(d.pob)[:120]} / candidate {json.dumps(d.candidate)[:120]}")
    return "\n".join(lines)


# -- the modifier level (PLAN §3.3: PoB's modifier store per source; golden.ModDump) --------------------------------------

# A modifier's area by its source's kind (PoB writes "<Kind>:<id>:<name>" or a bare kind; first match wins). Kinds seen in
# POE2T19609's dumps (boneshatter_titan, spark_stormweaver): Base, Tree, Config, Assumption (ours: assumptions.py through
# the bridge), Item, Quest, Unique, Quality, Many Sources, EnemyConfig, Conversion, Ledger, Boss, Skill, Weapon Set,
# Strength / Dexterity / Intelligence, LifeRegen / ManaRegen, ailment and debuff names (Chill, Shock, Critical Weakness,
# "<n> <Name> Touch Stacks", Trauma, bleed), item names (Helmet, Test Belt). Anything unmatched is A0 (the store).
SOURCE_AREAS = (("Tree", "A3"), ("Passive", "A3"), ("Jewel", "A3"), ("Ascendancy", "A3"),
                ("Item", "A4"), ("Unique", "A4"), ("Quality", "A4"), ("Rune", "A4"), ("Flask", "A4"), ("Charm", "A4"),
                ("Weapon Set", "A4"),
                ("Skill", "A2"), ("Gem", "A2"), ("Support", "A2"),
                ("Config", "A9"), ("EnemyConfig", "A9"), ("Assumption", "A9"), ("Boss", "A9"), ("Buff", "A9"),
                ("Aura", "A9"), ("Curse", "A9"),
                ("Base", "A5"), ("Class", "A5"), ("Quest", "A5"), ("Strength", "A5"), ("Dexterity", "A5"),
                ("Intelligence", "A5"),
                ("Conversion", "A6"), ("Physical Damage", "A6"), ("Melee Damage", "A6"),
                ("LifeRegen", "A10"), ("ManaRegen", "A10"),
                ("Chill", "A7"), ("Shock", "A7"), ("Ignite", "A7"), ("Freeze", "A7"), ("Poison", "A7"), ("bleed", "A7"),
                ("Bleed", "A7"), ("Critical Weakness", "A7"), ("Maximum Sustainable Trauma", "A7"),
                ("Minion", "A11"), ("Totem", "A11"), ("Ledger", "A1"))


def _as_list(value: Any) -> list:
    """dkjson writes an empty Lua table as {}: an empty list either way."""
    return value if isinstance(value, list) else []


def source_area(source: str) -> str:
    kind = (source or "").split(":", 1)[0]
    if kind.endswith("Touch Stacks"):  # ("10 Wasting Touch Stacks": the Touch debuffs on the enemy)
        return "A7"
    return next((area for prefix, area in SOURCE_AREAS if kind.startswith(prefix)), "A0")


def mod_text(mod: dict) -> str:
    """A modifier as text without its source (the source is the grouping key)."""
    return json.dumps({k: mod.get(k) for k in ("name", "type", "value", "flags", "keywordFlags", "tags")}, sort_keys=True)


def mod_rows(dump: Any) -> dict[str, list[dict]]:
    """Every modifier list of a dump, by store: "player", "enemy", "minion", "player.parent", "skill <i> <name>"."""
    out: dict[str, list[dict]] = {}
    if not isinstance(dump, dict):
        return out
    actors = dump.get("actors") if isinstance(dump.get("actors"), dict) else {}
    for who, actor in actors.items():
        if isinstance(actor, dict):
            out[who] = _as_list(actor.get("mods"))
            if actor.get("parent"):
                out[f"{who}.parent"] = _as_list(actor.get("parent"))
    for skill in _as_list(dump.get("skills")):
        out[f"skill {skill.get('index')} {skill.get('name')}"] = _as_list(skill.get("mods"))
        if skill.get("base"):  # (its baseSkillModList chain: moddump.lua after POE2T19610)
            out[f"skill {skill.get('index')} {skill.get('name')} base"] = _as_list(skill.get("base"))
    return out


@dataclass
class ModDiff:
    store: str
    source: str
    area: str
    only_pob: list[str]
    only_candidate: list[str]

    def row(self) -> dict:
        return {"store": self.store, "source": self.source, "area": self.area, "only_pob": self.only_pob,
                "only_candidate": self.only_candidate}


def compare_mods(pob: Any, candidate: Any) -> tuple[list[ModDiff], dict[str, int]]:
    """Two modifier dumps, store by store and source by source, each source's modifiers as a multiset (PoB's own order
    is a table walk: it varies between processes). Also each actor's conditions and multipliers (as store
    "<actor> conditions" / "<actor> multipliers", source = the key). Returns the differences and the modifiers
    compared per area."""
    import collections

    diffs: list[ModDiff] = []
    compared: dict[str, int] = {}
    a, b = mod_rows(pob), mod_rows(candidate)
    for store in sorted(set(a) | set(b)):
        group_a: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        group_b: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        for mod in a.get(store, []):
            group_a[mod.get("source") or ""][mod_text(mod)] += 1
        for mod in b.get(store, []):
            group_b[mod.get("source") or ""][mod_text(mod)] += 1
        for source in sorted(set(group_a) | set(group_b)):
            area = source_area(source)
            compared[area] = compared.get(area, 0) + sum(group_a[source].values())
            left, right = group_a[source] - group_b[source], group_b[source] - group_a[source]
            if left or right:
                diffs.append(ModDiff(store, source, area, sorted(left.elements()), sorted(right.elements())))
    for dump_a, dump_b in ((pob, candidate),):
        actors_a = (dump_a or {}).get("actors") if isinstance((dump_a or {}).get("actors"), dict) else {}
        actors_b = (dump_b or {}).get("actors") if isinstance((dump_b or {}).get("actors"), dict) else {}
        for who in sorted(set(actors_a) | set(actors_b)):
            for table in ("conditions", "multipliers"):
                x = (actors_a.get(who) or {}).get(table) or {}
                y = (actors_b.get(who) or {}).get(table) or {}
                x, y = (v if isinstance(v, dict) else {} for v in (x, y))
                compared["A9"] = compared.get("A9", 0) + len(x)
                for key in sorted(set(x) | set(y)):
                    if x.get(key) != y.get(key):
                        diffs.append(ModDiff(f"{who} {table}", key, "A9", [json.dumps(x.get(key))],
                                             [json.dumps(y.get(key))]))
    return diffs, compared
