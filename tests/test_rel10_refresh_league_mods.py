"""(REL10, 1.0.1) tools/refresh_league_mods10.py: the coin and Bloodvial tables take only what a new export changes."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import refresh_league_mods10 as R  # noqa: E402

FIELDS = ("level", "group", "tags", "lines")


def _row(*lines, tags=("ring",), rolls=True, grants=False):
    return {"level": 65, "group": "G", "tags": list(tags), "lines": list(lines), "rolls": rolls, "grants": grants}


def test_only_what_the_patch_changes_is_carried():
    doc = {"_source": "s", "mods": [
        {"id": "A", "level": 65, "group": "G", "tags": ["ring"], "lines": ["(7-10)% more Damage"], "pob_gems": []},
        {"id": "B", "level": 65, "group": "G", "tags": ["ring"], "lines": ["by hand"], "pob_gems": ["Unleash"]},
        {"id": "C", "level": 65, "group": "G", "tags": ["ring"], "lines": ["gone"], "pob_gems": []}]}
    old = {"A": _row("(7-10)% more Damage"), "B": _row("(1 glitch"), "C": _row("gone"), "D": _row("left out on purpose")}
    new = {"A": _row("(9-10)% more Damage"), "B": _row("(1 glitch", tags=("ring", "shield")), "D": old["D"],
           "E": _row("Grants Skill: X", tags=("shield",), grants=True), "F": _row("never rolls", rolls=False)}
    out, log = R.refresh(doc, old, new, FIELDS)
    assert [m["id"] for m in out["mods"]] == ["A", "B", "E"]
    assert out["mods"][0]["lines"] == ["(9-10)% more Damage"]
    assert out["mods"][1] == {**doc["mods"][1], "tags": ["ring", "shield"]}  # (its hand-written line and gem stay)
    assert out["mods"][2]["pob_gems"] == [] and any("CHECK E" in x for x in log) and any(x.startswith("GONE C") for x in log)
    assert R.refresh(doc, old, old, FIELDS) == (doc, [])


def test_a_range_is_merged():
    assert R.ranged("7% more Damage", "10% more Damage") == "(7-10)% more Damage"
    assert R.ranged("+2.5% to X", "+3.5% to X") == "+(2.5-3.5)% to X"


@pytest.mark.skipif(not (R.export("27491293") / "tables" / "Mods.json").is_file(), reason="no game export in data/")
def test_today_s_export_gives_today_s_coin_table():
    doc = json.loads((R.DATA / "prospero_coins_10.json").read_text(encoding="utf-8"))
    if "REFRESHED" in doc["_source"]:
        pytest.skip("the table stands for a newer export")
    rows = R.rows(R.export("27491293"), 40, (1, 2, 3))
    assert all(rows[m["id"]]["lines"] == m["lines"] and rows[m["id"]]["group"] == m["group"] for m in doc["mods"])
    assert doc["unrollable"] == sorted(k for k, r in rows.items() if not r["rolls"])
