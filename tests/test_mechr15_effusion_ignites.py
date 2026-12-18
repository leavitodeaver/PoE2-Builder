"""MECHR15, A67-403 b (AUDIT102 pass 406x): Molten Effusion fires only at an Ignited boss, so its own Ignites are not a
source of the Ignited share that sets how often it fires."""
from builder.search import conditions


def _row(name):
    return {"name": name, "IgniteChancePerHit": 50.0, "IgniteDPS": 100.0, "HitChance": 100.0, "triggered": True,
            "speed": 2.0, "IgniteDuration": 4.0}


def test_effusion_row_is_no_ignite_source():
    groups = [{"index": 2, "gems": [{"name": "Burning Effigy"}]}, {"index": 3, "gems": [{"name": "Fireball"}]}]
    rows = {2: _row("Molten Effusion"), 3: _row("Fireball")}
    out, how = conditions.ignite_others(rows, groups, {"Burning Effigy", "Fireball"}, 1)
    assert [o[0] for o in out] == ["Fireball"]
    assert "Molten Effusion" not in how


def test_effusion_alone_gives_no_ignite():
    groups = [{"index": 2, "gems": [{"name": "Burning Effigy"}]}]
    out, _ = conditions.ignite_others({2: _row("Molten Effusion")}, groups, {"Burning Effigy"}, 1)
    assert out == []
    assert "Molten Effusion" in conditions.IGNITED_ONLY_HITTERS
