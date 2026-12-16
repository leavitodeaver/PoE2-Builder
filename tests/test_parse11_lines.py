"""PARSE11: the unread 1.0 unique downsides (scratch/parse9/unread_10.tsv)."""
from __future__ import annotations

import json
from pathlib import Path

from builder import ledger

ROOT = Path(__file__).resolve().parents[1]


def _tool_raw(name: str) -> str:
    uniques = json.loads((ROOT / "builder/data/tool_uniques.json").read_text(encoding="utf-8"))["uniques"]
    u = next(u for u in uniques if u["name"] == name)
    return u.get("raw_1_0") or u["raw"]


def test_zerphis_less_regen_reads_as_less_not_more():
    """The tool's '(-50-0)% less' is PoB's 25% MORE at the mid roll (POE2T31119): the game's '(0-50)% less' instead."""
    entry, line = ledger.wrong("(-50-0)% less Life Regeneration Rate", "Zerphi's Serape")
    assert entry.id == "parse11-wrong-zerphi-less-regen" and line == "(0-50)% less Life Regeneration Rate"
    # the game's own text is left alone, and so is the plain reduced line
    assert ledger.wrong("(0-50)% less Life Regeneration Rate") is None
    assert ledger.wrong("(-30-30)% reduced Life Regeneration rate") is None


def test_zerphis_corrected_raw_keeps_the_range_tag():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    raw = _tool_raw("Zerphi's Serape")
    if "(-50-0)% less Life Regeneration Rate" not in raw:  # (ITEMS wrote the game's text: the entry is dormant)
        return
    fixed = Context(make_payload(BuildRequest(main_skill="Spark"))).corrected_raw("Zerphi's Serape", raw).split("\n")
    assert "{range:0.5}(0-50)% less Life Regeneration Rate" in fixed
    assert not any("(-50-0)" in l for l in fixed)
