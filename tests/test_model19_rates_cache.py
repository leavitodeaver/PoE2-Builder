"""R10 MODEL19: POE2_READ_CACHE_RATES, useRates' rows kept per group between writes (engine.READ_CACHE_RATES_VARIABLE's
note). Pure: a stand-in PoB whose useRates answers each asked group by (index, active, config)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from builder.pob import engine as engine_mod
from builder.pob.engine import PobError

def _real_class():
    """The real PobEngine class (tests/conftest.py swaps the module's name for the replay stand-in)."""
    import sys
    conf = next((m for name, m in sys.modules.items() if name.endswith("conftest") and hasattr(m, "_RealEngine")), None)
    return conf._RealEngine if conf is not None else engine_mod.PobEngine


def _engine(mode="on", fail=()):
    eng = object.__new__(_real_class())
    eng.lua = SimpleNamespace(calls=0)
    eng._read_cache, eng._cached_reads, eng._reads, eng._reads_at = mode, engine_mod.CACHED_READS, {}, -1
    eng.read_hits, eng._cache_rates, eng.rate_asks, eng.rate_hits = 0, True, 0, 0
    eng._memo = "off"  # (PERF192 row 3: POE2_STATE_MEMO's default, which the skipped __init__ would set)
    eng.sync_rules = lambda: None
    eng.asked, eng.state = [], 1

    def dispatch(method, text):
        eng.lua.calls += 1
        args = json.loads(text)
        eng.asked.append((method, args))
        if method != "useRates":
            if method == "setGroup":
                eng.state += 1
            return b"{}"
        actives = args.get("actives") or [None] * len(args["indices"])
        rows = [{"index": i, "active": a, "speed": i * 10 + (a or 0) + eng.state + len(args.get("config") or {})}
                for i, a in zip(args["indices"], actives) if i not in fail]
        return json.dumps({"rates": rows}).encode()

    eng._dispatch = dispatch
    return eng


def _rates(eng, **kw):
    return eng.call("useRates", **kw)["rates"]


def test_rows_kept_per_group_until_a_write():
    eng = _engine()
    first = _rates(eng, indices=[1, 2], actives=[1, 1])
    again = _rates(eng, indices=[2, 3], actives=[1, 1])  # (group 2 kept: only group 3 asked)
    assert again[0] == first[1] and eng.asked[-1][1]["indices"] == [3] and eng.asked[-1][1]["actives"] == [1]
    n = len(eng.asked)
    assert _rates(eng, indices=[3, 1], actives=[1, 1]) == [again[1], first[0]] and len(eng.asked) == n  # (no call)
    assert eng.rate_hits == 3 and eng.rate_asks == 6
    eng.call("setGroup", index=1)  # (a write: everything dropped)
    after = _rates(eng, indices=[1], actives=[1])
    assert after[0]["speed"] == first[0]["speed"] + 1 and eng.asked[-1][1]["indices"] == [1]


def test_other_arguments_key_the_rows():
    eng = _engine()
    plain = _rates(eng, indices=[1])
    configured = _rates(eng, indices=[1], config={"conditionFoo": True})
    assert configured[0]["speed"] == plain[0]["speed"] + 1 and len(eng.asked) == 2
    assert _rates(eng, indices=[1], actives=[2])[0]["active"] == 2  # (another active: its own row)


def test_unmappable_answers_pass_through_uncached():
    eng = _engine(fail={2})
    assert [r["index"] for r in _rates(eng, indices=[1, 2])] == [1]  # (group 2's calculation failed: no row)
    assert [r["index"] for r in _rates(eng, indices=[1, 2])] == [1] and len(eng.asked) == 2
    assert [r["index"] for r in _rates(eng, indices=[1, 2])] == [1]
    assert _rates(eng, indices=[1, 3]) and eng.asked[-1][1]["indices"] == [1, 3]  # (a short actives list: plain path)
    n = len(eng.asked)
    _rates(eng, indices=[1, 3], actives=[1])
    assert eng.asked[-1][1] == {"indices": [1, 3], "actives": [1]} and len(eng.asked) == n + 1


def test_check_mode_asks_again_and_compares():
    eng = _engine("check")
    _rates(eng, indices=[1, 2])
    _rates(eng, indices=[2])
    assert eng.asked[-1][1]["indices"] == [2] and eng.rate_hits == 1
    eng.state += 5  # (PoB's answer changed without a write the cache saw: check mode catches it)
    with pytest.raises(PobError, match="per-group cache"):
        _rates(eng, indices=[2])


def test_on_by_default(monkeypatch):
    """(MODEL20, the manager 07:21 (1)) on unless "0" / "off"."""
    monkeypatch.delenv(engine_mod.READ_CACHE_RATES_VARIABLE, raising=False)
    assert engine_mod.read_cache_rates() is True
    for text, want in (("1", True), ("on", True), ("0", False), ("off", False)):
        monkeypatch.setenv(engine_mod.READ_CACHE_RATES_VARIABLE, text)
        assert engine_mod.read_cache_rates() is want
    monkeypatch.setenv(engine_mod.READ_CACHE_RATES_VARIABLE, "yes")
    with pytest.raises(PobError):
        engine_mod.read_cache_rates()


def test_a_skills_number_isnt_a_parts_number():
    """(U872) "skill 2 of group 3" and "part 2 of group 3's skill" are two questions."""
    eng = _engine()
    skill = _rates(eng, indices=[3], actives=[2])
    part = _rates(eng, indices=[3], statSets=[2])
    assert len(eng.asked) == 2 and "statSets" in eng.asked[-1][1]
    assert skill[0]["active"] == 2 and part[0]["active"] is None
    assert _rates(eng, indices=[3], actives=[2]) == skill and _rates(eng, indices=[3], statSets=[2]) == part and len(eng.asked) == 2  # (each kept)
