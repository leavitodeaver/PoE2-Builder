"""GEMR25 (17 Dec): Heavy Projectiles I / II's 1.0 'Projectiles from Supported Skills deal 10 / 15% more Damage' as PoB's
Damage MORE on ModFlag.Projectile on the main skill (r10_gemr1.heavy_projectiles_for), pure."""
from types import SimpleNamespace


def test_heavy_projectiles_for(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    rows = [{"name": "Lightning Arrow", "supportStats": {g.HEAVY_PROJECTILES_STAT: 15}}]
    build = SimpleNamespace(call=lambda what, **kw: {"skills": rows}, main_group=lambda: None)
    asm, main = SimpleNamespace(build=build), SimpleNamespace(name="Lightning Arrow")
    mods, notes = g.heavy_projectiles_for(asm, main)
    assert [(m["name"], m["type"], m["value"], m["modFlags"]) for m in mods] == [("Damage", "MORE", 15, ["Projectile"])]
    assert mods[0]["skill"] == "Lightning Arrow" and notes[0]["value"].startswith("x1.15")
    assert g.heavy_projectiles_for(asm, main, {g.HEAVY_PROJECTILES_ENTRY}) == ([], [])
    rows[0]["supportStats"] = {}
    assert g.heavy_projectiles_for(asm, main) == ([], [])
    rows[0]["supportStats"] = {g.HEAVY_PROJECTILES_STAT: 15}
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.heavy_projectiles_for(asm, main) == ([], [])
    assert g.heavy_projectiles_for(asm, None) == ([], [])
