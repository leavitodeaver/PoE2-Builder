"""GEMR21 (17 Dec): Swift Affliction I / II's 1.0 '30% more Magnitude of Damaging Ailments' as PoB's AilmentMagnitude
MORE on the main skill (r10_gemr1.swift_affliction_magnitude_for), pure."""
from types import SimpleNamespace


def test_swift_affliction_magnitude_for(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    rows = [{"name": "Fire Trap", "supportStats": {g.SWIFT_MAGNITUDE_STAT: 30}}]
    build = SimpleNamespace(call=lambda what, **kw: {"skills": rows}, main_group=lambda: None)
    asm, main = SimpleNamespace(build=build), SimpleNamespace(name="Fire Trap")
    mods, notes = g.swift_affliction_magnitude_for(asm, main)
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("AilmentMagnitude", "MORE", 30)]
    assert "modFlags" not in mods[0] and notes[0]["value"].startswith("x1.30")
    assert g.swift_affliction_magnitude_for(asm, main, {g.SWIFT_MAGNITUDE_ENTRY}) == ([], [])
    rows[0]["supportStats"] = {}
    assert g.swift_affliction_magnitude_for(asm, main) == ([], [])
    rows[0]["supportStats"] = {g.SWIFT_MAGNITUDE_STAT: 30}
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.swift_affliction_magnitude_for(asm, main) == ([], [])
