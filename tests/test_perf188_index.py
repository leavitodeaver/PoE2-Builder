"""PERF188 row 2: the finish's coverage-audit index ("blind spots (index built)", 36-88 s past the hard end in PERF187's
gate) is built from one read of each text: coverage.box_only_vars and gem_stat_pattern_entry give what the old
per-variable scans gave (the whole index was compared byte for byte on the real files: 78.3 s -> 2.0 s)."""
import re

import pytest

from builder.ledger import coverage


def _old_quoted_hit(name: str, text: str, quotes: str) -> bool:
    q = "[" + re.escape(quotes) + "]"
    return re.search(q + re.escape(name) + q, text) is not None


def test_quoted_runs_match_the_old_search_on_every_shape():
    text = 'a "x" b \'y\' "z\' "" \'\' "w"x"v" "Condition:Foo" \'mixed" end "unclosed'
    for quotes in ('"', "\"'"):
        runs = coverage._quoted(text, quotes)
        for name in ("x", "y", "z", "", "w", "v", "Condition:Foo", "mixed", "end", "unclosed", "nope", "Foo"):
            assert (name in runs) == _old_quoted_hit(name, text, quotes), (name, quotes)


def _old_box_only_vars(src, limit):
    config = src / "Modules" / "ConfigOptions.lua"
    boxes, by_default = {}, set()
    for option in re.split(r"\n\t\{ (?=var = |section = )", config.read_text(encoding="utf-8", errors="replace")):
        if m := re.match(r'var = "(\w+)"', option):
            head = option.split("apply = function", 1)[0]
            default = 'type = "list"' in head or re.search(r"defaultState = (?:true|[1-9])", head)
            for kind, var in re.findall(r'NewMod\("(Condition|Multiplier):(\w+)"', option):
                boxes.setdefault((kind, var), set()).add(m.group(1))
                if default:
                    by_default.add((kind, var))
    pob = "\n".join(p.read_text(encoding="utf-8", errors="replace") for f in ("Modules", "Classes")
                    for p in sorted((src / f).glob("*.lua")) if p.name != "ConfigOptions.lua")
    ours = coverage._our_sources()
    found, asked = {}, []
    for (kind, var), names in list(boxes.items())[:limit]:
        asked.append((kind, var))
        setters = (rf'"{kind}:{var}"', rf'(?:conditions|multipliers)\["{var}"\]\s*=',
                   rf'(?:conditions|multipliers)\.{var}\s*=', *((rf'condList\["{var}"\]\s*=',) if kind == "Condition" else ()))
        if (kind, var) in by_default or any(re.search(p, pob) for p in setters):
            continue
        names_all = set(names) | ({f"bridgeCondition{var}"} if kind == "Condition" else set())
        ours_names = {f"{kind}:{var}", *names_all,
                      *(coverage._ELEMENT_TAIL.sub("", n) for n in names_all if coverage._ELEMENT_TAIL.search(n))}
        if any(re.search(r"[\"']" + re.escape(n) + r"[\"']", ours) for n in ours_names):
            continue
        found[(kind, var)] = tuple(sorted(names))
    return found, asked


def test_box_only_vars_gives_the_old_scans_answer_on_the_real_files():
    if not (coverage.POB_SRC / "Modules" / "ConfigOptions.lua").exists():
        pytest.skip("no PoB source")
    old, asked = _old_box_only_vars(coverage.POB_SRC, 40)  # (all 412 take ~85 s: compared once, see the docstring)
    new = coverage.box_only_vars()
    assert asked and {k: v for k, v in new.items() if k in asked} == old
    assert old  # (the slice holds box-only variables, so the check has teeth)


def test_gem_stat_pattern_entry_is_the_first_matching_entry_as_before():
    every = coverage.entries()
    picked = [e for e in every if e.kind == "gem_stat" and e.pattern is not None]
    if not picked:
        pytest.skip("no gem_stat pattern entries")

    def old(stat, skill=None):
        for entry in every:
            if (entry.kind == "gem_stat" and entry.pattern is not None and entry.pattern.search(stat)
                    and (skill is None or not entry.raw.get("skill") or skill in (
                        [entry.raw["skill"]] if isinstance(entry.raw["skill"], str) else entry.raw["skill"]))):
                return entry
        return None

    stats = [e.pattern.pattern.strip("^$").replace("\\", "") for e in picked[:30]] + ["no_such_stat_at_all"]
    skills = [None, "Fireball", *(e.raw["skill"] if isinstance(e.raw.get("skill"), str) else None
                                  for e in picked[:5])]
    for stat in stats:
        for skill in skills:
            assert coverage.gem_stat_pattern_entry(stat, skill) is old(stat, skill)
