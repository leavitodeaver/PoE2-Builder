"""GEMR33 (RESEARCH128 F2a, the manager 18 Dec 13:50 item 2): Hobble (the old Blood in the Eyes) and Unsteady Tempo,
deleted in 0.3.0 with empty 1.0 stat sets, are never offered (context.GONE_GEMS)."""
import json
from pathlib import Path

import pytest

from builder.search.context import GONE_GEMS, gone_gems

ROOT = Path(__file__).resolve().parents[1]


def test_both_are_gone_under_either_rules():
    for name in ("Hobble", "Unsteady Tempo"):
        assert name in GONE_GEMS and "0.3.0" in GONE_GEMS[name]
        assert name in gone_gems()


def test_the_evidence_holds_in_the_1_0_files():
    tables = ROOT / "data" / "game-27491293" / "tables" / "GrantedEffectStatSets.json"
    gems = ROOT / "data" / "pob-data-1_0" / "game-27491293" / "Data" / "Gems.lua"
    if not tables.is_file() or not gems.is_file():
        pytest.skip("1.0 game tables / overlay not present")
    rows = {r.get("Id"): r for r in json.loads(tables.read_text(encoding="utf-8"))}
    for sid in ("SupportHobblePlayer", "SupportUnsteadyTempoPlayer"):
        assert not any(isinstance(v, list) and v for v in rows[sid].values())  # (an empty stat set)
    text = gems.read_text(encoding="utf-8")
    hobble = text[text.index('name = "Hobble"'):][:200]
    assert "SupportGemBloodintheEyes" in hobble  # (1.0's Hobble is the old Blood in the Eyes)
