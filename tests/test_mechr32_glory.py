"""MECHR32: For Honour ("Skills gain N Glory when you use a Boosted Skill", models.GLORY_BOOSTED) at the main skill's
Boosted uses. Pure tests (no PoB)."""
from __future__ import annotations

from builder.search import models, r10_models10

HONOUR = "Skills gain 1 Glory when you use a Boosted Skill"


def _plan(texts, boosted, main_name="Leap Slam"):
    stats = {"Speed": 2.0, "HitChance": 100, "_texts": texts}
    if boosted is not None:
        stats[models.GLORY_BOOSTED_KEY] = boosted
    return models.glory_plan(["War Banner"], stats, models.Skill(name=main_name), [models.Skill(name="War Banner")], texts)


def test_for_honour_glory_at_the_boosted_uses():
    assert models.glory_lines([HONOUR])["boosted"] == 1.0
    bare, _ = _plan([], (0.5, "a Sword implicit"))
    got, how = _plan([HONOUR], (0.5, "a Sword implicit"))
    assert "+1.00/s from Boosted uses" in how and "2.00 main-skill uses/s x 50% Boosted" in how
    assert got["War Banner"][0] > bare.get("War Banner", (0.0, 0))[0]
    none, how = _plan([HONOUR], (0.0, "no boost source"))
    assert none.get("War Banner", (0.0, 0))[0] == bare.get("War Banner", (0.0, 0))[0] and "no Boosted use of the main skill" in how
    unread, how = _plan([HONOUR], None)
    assert unread.get("War Banner", (0.0, 0))[0] == bare.get("War Banner", (0.0, 0))[0] and "wasn't read" in how


def test_for_honour_on_a_glory_main_leaves_its_own_uses_out():
    _, how = _plan([HONOUR], (1.0, "always"), main_name="War Banner")
    assert "its own Boosted uses as the main skill left out" in how


def test_boosted_note_says_the_glory_line_is_read():
    _, notes = r10_models10.boosted_mods([HONOUR], "Leap Slam", 0.5, "x")
    basis = notes[0]["basis"]
    assert "read in the Glory note" in basis and "not read yet" not in basis
