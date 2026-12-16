"""(FIXUP5, the manager 16 Dec 15:58; an OVERCOUNT) Ahuana's Aid, Frenzied Slicing and Mana Burst: no cutting tier /
source in the 1.0 files, poe2db shows no "From" card and trade lists 0 (16 Dec 2026). The overlay stubs them and the
support weight alone made them "live (inferred)", so the search offered them. liveness.GONE now marks them deprecated
(a GONE gem live only by the support weight); recheck if listings appear."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.data import liveness

THREE = ("Ahuana's Aid", "Frenzied Slicing", "Mana Burst")
LIVE_JSON = Path(__file__).resolve().parents[1] / "data" / "game-27404403" / "live.json"


def test_gone_lists_them_with_dated_evidence_and_a_recheck():
    for name in THREE:
        why = liveness.GONE[name]
        assert "poe2db 16 Dec 2026" in why and "trade 16 Dec 2026" in why and "recheck if listings appear" in why


def test_gone_beats_the_support_weight_but_not_a_firm_source():
    src = Path(liveness.__file__).read_text(encoding="utf-8")
    rule = src[src.index('entry["status"] = ("live" if firm'):]
    rule = rule[:rule.index("\n        if name in GONE")]
    # the order: firm -> live; GONE -> deprecated; inferred only -> live (inferred)
    assert rule.index('"live" if firm') < rule.index('"deprecated" if name in GONE') < rule.index('"live (inferred)"')


def test_live_json_marks_them_deprecated():
    if not LIVE_JSON.is_file():
        pytest.skip("no data/game-27404403/live.json here")
    gems = json.loads(LIVE_JSON.read_text(encoding="utf-8"))["gems"]
    for name in THREE:
        assert gems[name]["status"] == "deprecated" and gems[name]["gone"] == liveness.GONE[name]


def test_the_search_never_offers_them(monkeypatch):
    if not LIVE_JSON.is_file():
        pytest.skip("no data/game-27404403/live.json here")
    from builder.pob import data10

    monkeypatch.setattr(data10, "_vendor_gem_names", lambda: set())
    monkeypatch.setattr(data10, "live_status", lambda name, folder=None: (
        json.loads(LIVE_JSON.read_text(encoding="utf-8"))["gems"].get(name, {}).get("status", "?")))
    stubs = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27404403"
    if not (stubs / data10.STUBS_FILE).is_file():
        pytest.skip("no 1.0 overlay stubs here")
    gone = data10.stub_gems_not_live(stubs)
    for name in THREE:
        assert name in gone


def test_unique_texts_read_the_engines_1_0_lines_else_the_raw_export(tmp_path, monkeypatch):
    """(FIXUP5) liveness reads unique grants from GameData's uniques (the 1.0 lines builder.data applies: Icetomb's
    "Grants Skill: Level (1-20) Arctic Tomb"), and from PoB's raw export when GameData can't read the folder."""
    import builder.data as data_mod

    (tmp_path / "uniques.json").write_text(json.dumps({"uniques": [{"name": "Icetomb", "raw": "Icetomb\nMail Vestments"}]}),
                                           encoding="utf-8")

    class Engine:
        def __init__(self, folder):
            self.uniques = [{"name": "Icetomb", "raw": "Icetomb\nGrants Skill: Level (1-20) Arctic Tomb", "base": "x"}]

    monkeypatch.setattr(data_mod, "GameData", Engine)
    assert liveness.unique_texts(tmp_path) == [{"name": "Icetomb", "raw": "Icetomb\nGrants Skill: Level (1-20) Arctic Tomb"}]

    class Broken:
        def __init__(self, folder):
            raise FileNotFoundError(folder)

    monkeypatch.setattr(data_mod, "GameData", Broken)
    assert liveness.unique_texts(tmp_path)[0]["raw"] == "Icetomb\nMail Vestments"
