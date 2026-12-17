"""GEMR26 row 2 (an UNDERCOUNT): Heavy Projectiles I / II on a SIDE group raise that group's own copy (a group-tagged
Damage MORE on ModFlag.Projectile), beside the main skill's (GEMR25). Pure."""
from types import SimpleNamespace

from builder import rules10
from builder.search import r10_gemr1 as g


def _asm(rows, main_group=1):
    build = SimpleNamespace(call=lambda what, **kw: {"skills": rows}, main_group=lambda: {"index": main_group})
    return SimpleNamespace(build=build)


def test_side_groups_take_it_on_their_own_copy(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    rows = [{"name": "Lightning Arrow", "group": 1, "supportStats": {}},
            {"name": "Ice Shot", "group": 3, "supportStats": {g.HEAVY_PROJECTILES_STAT: 15}},
            {"name": "Spark", "group": 4, "supportStats": {g.HEAVY_PROJECTILES_STAT: 10}, "disabled": True},
            {"name": "Rain of Arrows", "group": 5, "supportStats": {}}]
    mods, notes = g.heavy_projectiles_for(_asm(rows), SimpleNamespace(name="Lightning Arrow"))
    assert [(m["skill"], m["value"], m.get("group"), m["modFlags"]) for m in mods] == [
        ("Ice Shot", 15, 3, ["Projectile"])]
    assert len(notes) == 1 and "Ice Shot 15%" in notes[0]["label"]


def test_main_and_side_both(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    rows = [{"name": "Lightning Arrow", "group": 1, "supportStats": {g.HEAVY_PROJECTILES_STAT: 10}},
            {"name": "Lightning Arrow", "group": 2, "supportStats": {g.HEAVY_PROJECTILES_STAT: 15}}]
    mods, notes = g.heavy_projectiles_for(_asm(rows), SimpleNamespace(name="Lightning Arrow"))
    assert [(m["value"], m.get("group")) for m in mods] == [(10, None), (15, 2)]
    assert len(notes) == 2
    # (a same-named copy with no group isn't tagged: it would raise the main skill too, so it's left out)
    rows[1].pop("group")
    mods, _ = g.heavy_projectiles_for(_asm(rows), SimpleNamespace(name="Lightning Arrow"))
    assert [m["value"] for m in mods] == [10]
