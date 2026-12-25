"""R10 MODEL13: the 1.0 Readied / Ready Stance lines (r10_models10.readied_share / readied_mods). Pure."""
from __future__ import annotations

import pytest

from builder.search import r10_models10 as r

LINES = ["Skills used while Readied have 50% increased Critical Damage Bonus",
         "Skills used while Readied have 40% increased Bleeding Magnitude",
         "Skills used while Readied have 10% increased Area of Effect",
         "Skills used while Readied Gain 5% of Damage as Extra Physical Damage",
         "15% increased Damage if you have used a skill from Ready Stance Recently",
         "Sword Skills used from Ready Stance have 20% chance to be Echoed",
         "Skills used while Readied have 30% increased amount Leeched",
         "25% reduced Movement Speed Penalty while Readied"]


def test_the_readied_share_follows_the_entering_skills_uses():
    r_, used, how = r.readied_share("Rake", 2.0, {"Sand Scour": (0.5, "its group")})
    assert r_ == pytest.approx(0.25) and used == pytest.approx(0.5) and "25%" in how
    assert r.readied_share("Sand Scour", 1.2, {})[:2] == (1.0, 1.2)
    r_, used, how = r.readied_share("Rake", 2.0, {"Sand Scour": (0.0, "")})
    assert (r_, used) == (0.0, 0.0) and "no skill that enters Ready Stance" in how


def test_each_line_enters_at_its_share_and_the_echo_only_on_a_sword():
    mods, notes = r.readied_mods(LINES, "Rake", 0.25, 0.5, "how", sword=True)
    lines = {m["line"]: m["scale"] for m in mods if m.get("kind") == "Line"}
    assert lines["1% increased Critical Damage Bonus"] == pytest.approx(12.5)
    assert lines["1% increased Magnitude of Bleeding you inflict"] == pytest.approx(10)
    assert lines["1% increased Area of Effect"] == pytest.approx(2.5)
    assert lines["Gain 1% of Damage as Extra Physical Damage"] == pytest.approx(1.25)
    assert lines["1% increased Damage"] == pytest.approx(15 * min(1.0, 4 * 0.5))
    assert all(m.get("skill") == "Rake" for m in mods if m.get("line") != "1% increased Damage")
    more = [m for m in mods if m.get("type") == "MORE"]
    assert more and more[0]["value"] == pytest.approx(100 * 0.5 * 0.2 * 0.25)
    assert "Leeched" in notes[0]["basis"] and "Movement" in notes[0]["basis"]
    assert not [m for m in r.readied_mods(LINES, "Rake", 0.25, 0.5, "how", sword=False)[0] if m.get("type") == "MORE"]


def test_no_entering_skill_no_mods():
    assert r.readied_mods(LINES, "Rake", 0.0, 0.0, "none")[0] == []
    assert r.readied_mods(["10% increased Damage"], "Rake", 1.0, 1.0, "") == ([], [])


def test_the_ledger_hands_the_read_readied_lines_to_the_model():
    from builder.ledger import model_entry

    ids = {t: (model_entry(t).id if model_entry(t) else None) for t in LINES[:6]}
    assert set(ids.values()) == {"tree10-models-readied", "tree10-models-ready-stance-recently",
                                 "tree10-models-readied-echo"}, ids
    assert model_entry(LINES[7]) is None  # (not read: no claim of a model)
    assert model_entry(LINES[6]).id == "model-missing7-recovery-lines"  # (MISSING7 11: the Leech while Readied is read now)
