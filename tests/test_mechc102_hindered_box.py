"""(MECHC102; the manager 6 Dec 04:39 from BEAST11) Herald of Plague's quality Hinder share feeds the Hindered box
(conditions.HERALD_HINDER_HOOK's note); inert without BEAST11's helpers."""
import math
from types import SimpleNamespace

import pytest

from builder.search import conditions


def beast11_share(kills, poison_chance, quality_chance, scale=1.0):
    rate = kills * poison_chance * quality_chance / 100.0
    return rate, (1 - math.exp(-rate * 4.0 * scale) if rate > 0 else 0.0)


def test_box_reads_the_builds_numbers():
    up, how = conditions.herald_hinder_box(beast11_share, 20.0, {"PoisonChancePerHit": 50.0}, [], 1.0)
    assert up == pytest.approx(1 - math.exp(-0.1 * 4.0)) and "Herald of Plague's quality" in how
    assert conditions.herald_hinder_box(beast11_share, 20.0, {"PoisonChancePerHit": 50.0}, [], 0.0) is None  # lone boss
    assert conditions.herald_hinder_box(beast11_share, 20.0, {}, [], 1.0) is None  # no Poison chance


def test_box_combines_with_line_sources_as_independent():
    reader = conditions.debuff_uptime("conditionEnemyHindered")
    up, how = conditions.herald_hinder_box(beast11_share, 20.0, {"PoisonChancePerHit": 100.0}, [], 1.0)
    box, basis, _ = reader([], {"_debuff_extra": {"conditionEnemyHindered": (up, how)}})
    assert "Hindered up" in basis and "Herald of Plague" in basis


def test_inert_without_beast11(monkeypatch):
    monkeypatch.delattr(conditions.models, "herald_hinder_share", raising=False)
    me = SimpleNamespace(build=None)
    assert conditions.Conditions._herald_hinder(me, {}, []) is None


def test_a_spells_own_hinder_stat_at_its_hits():
    """(HINDER_HIT_STATS' note) Bonestorm's quality on a spell; an attack carrying the stat doesn't Hinder."""
    class FakeBuild:
        def call(self, name, **k):
            if name == "groups":
                return {"mainSocketGroup": 1}
            return {"skills": [
                {"name": "Bonestorm", "group": 1, "levelStats": {"spells_chance_to_hinder_on_hit_%": 5.0}},
                {"name": "Some Attack", "group": 2, "attack": True,
                 "levelStats": {"spells_chance_to_hinder_on_hit_%": 50.0}}]}

    seen = {}

    def on_hit(found, *a, **k):
        seen["found"] = found
        return [(0.95, 2.0)], ["Bonestorm 2 hits/s at 5%"]

    me = SimpleNamespace(main_skill="Bonestorm", build=FakeBuild(), _on_hit_events=on_hit)
    up, how = conditions.Conditions._skill_hinder(me, {}, set(), [], [])
    assert [f[0] for f in seen["found"]] == ["Bonestorm"] and seen["found"][0][2] == pytest.approx(0.05)
    assert up == pytest.approx(1 - conditions.periodic_absent(1.0 - 0.95, 2.0 * 4.0)) and "Hinder on Hit" in how
