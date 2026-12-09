"""ITEMS1 (1.0.0 line 1752; the user 8 Dec: "Retire it with 1.0"; AUDIT67 A67-12; RESEARCH101 R101-8 MEDIUM for
Impurity): under 1.0 a Purity / Impurity group's supports are no longer free. gems.free_groups is empty, the side fill
leaves those groups out (PoB 0.5 would still score their supports at no Spirit), and free_notes says so. 0.5 unchanged."""
from types import SimpleNamespace

from builder.search import gems as gems_mod


def _groups():
    return [
        {"index": 1, "enabled": True, "main": True, "label": "", "gems": [{"name": "Spark", "support": False}],
         "skills": [{"reservationMultiplier": 1}]},
        {"index": 2, "enabled": True, "main": False, "label": "", "skills": [{"reservationMultiplier": 0, "extraSpirit": 30}],
         "gems": [{"name": "Purity of Fire", "support": False}, {"name": "Vitality II", "support": True}]},
        {"index": 3, "enabled": True, "main": False, "label": "", "skills": [{"reservationMultiplier": 0, "extraSpirit": 0}],
         "gems": [{"name": "Impurity", "support": False}]},
        {"index": 4, "enabled": True, "main": False, "label": "", "skills": [{"reservationMultiplier": 1}],
         "gems": [{"name": "Discipline", "support": False}]},
    ]


def _gems():
    g = gems_mod.Gems.__new__(gems_mod.Gems)
    g.build = SimpleNamespace(groups=_groups)
    g.filled_granted_groups = lambda: []
    return g


def test_10_no_group_is_free_and_the_side_fill_takes_them_like_any_other(monkeypatch):
    """1.0: nothing filled for free; with SIDE_SUPPORTS the Purity / Impurity groups are side groups like any other (the
    bridge charges their supports' Spirit: test_items1_purity10_pob)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    g = _gems()
    assert g.free_groups() == []
    assert [x["index"] for x in g.zero_groups()] == [2, 3]
    assert [x["index"] for x in g.side_fill_groups()] == [2, 3, 4]
    assert not any(kind == "free" for _, _, kind in g.fill_targets(side=False))
    assert [(i, kind) for _, i, kind in g.fill_targets(side=True)][2:] == [(2, "side"), (3, "side"), (4, "side")]
    notes = g.free_notes()
    assert len(notes) == 1 and notes[0].startswith("Purity of Fire: Vitality II pay their Spirit")
    assert "1.0.0 line 1752" in notes[0]


def test_05_purity_and_impurity_groups_are_free_as_before(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    g = _gems()
    assert [x["index"] for x in g.free_groups()] == [2, 3]
    assert [x["index"] for x in g.side_fill_groups()] == [2, 3, 4]
    assert [(i, kind) for _, i, kind in g.fill_targets(side=False)][2:] == [(2, "free"), (3, "free")]
    assert g.free_notes() == ["Purity of Fire: Vitality II cost no Spirit (Purity / Impurity's 0% cost multiplier makes "
                              "supports in it free; recheck at 1.0)"]

