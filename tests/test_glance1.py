"""GLANCE1 (TIME9 Finding 1, A63-18): a Mirage's share line must reach only the Mirage's own socket group.

7504012345 sockets Glacial Lance as its main (group 3) AND in its Mirage Deadeye (group 2) and Mirage Archer (group 7)
groups. mirage_model scaled each Mirage's copy by "1% more Damage" at (share - 1) x 100, tagged by skill NAME only, so
PoB put Mirage Deadeye's -50% and Mirage Archer's -100% on the main as well: Glacial Lance read 0 DPS (probe
POE2T12004), the time ledger paid it 0 and gave Elemental Sundering 100% of the fight."""
from builder.search import models


def _build():
    main = models.Skill("Glacial Lance", group=3, attack=True)
    eye, eye_copy = models.Skill("Mirage Deadeye", group=2), models.Skill("Glacial Lance", group=2, attack=True)
    archer, archer_copy = models.Skill("Mirage Archer", group=7), models.Skill("Glacial Lance", group=7, attack=True)
    return [main, eye, eye_copy, archer, archer_copy], main


def test_a_mirage_share_line_is_pinned_to_the_mirage_group_not_the_same_name_main():
    skills, main = _build()
    mods, notes, groups = models.mirage_model(skills, main, {"Mirage Deadeye": (20, 0), "Mirage Archer": (20, 0)})
    cuts = [m for m in mods if m.get("line") == "1% more Damage"]
    assert [round(n["value"], 2) for n in notes[:2]] == [0.5, 0.0]
    assert [(m["skill"], m["group"], round(m["scale"])) for m in cuts] == [("Glacial Lance", 2, -50), ("Glacial Lance", 7, -100)]
    assert not any(m.get("group") == main.group for m in cuts)  # the main's own group takes neither cut
    assert groups == {2}


def test_the_switch_off_restores_the_old_name_only_line(monkeypatch):
    monkeypatch.setattr(models, "MIRAGE_IN_GROUP", False)  # (POE2_MIRAGE_IN_GROUP=0)
    skills, main = _build()
    mods, _, _ = models.mirage_model(skills, main, {"Mirage Deadeye": (20, 0), "Mirage Archer": (20, 0)})
    assert all("group" not in m for m in mods if m.get("line") == "1% more Damage")
