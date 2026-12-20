"""GEMR38 (MECHR10's L270 offer, an UNDERCOUNT): Lunar Bombardment's per-skill Frenzy reader passes the charge model's
full inputs (conditions.charge_stats) to _charge_rate, so a supported skill's 'on Kill' line reads the kills. Pure."""
from types import MappingProxyType, SimpleNamespace

import pytest


def test_a_kill_line_on_the_supported_skill_reads_the_published_kills(monkeypatch):
    from builder import rules10
    from builder.search import conditions, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    lines = [{"source": "gem:Disengage", "text": "Gain a Frenzy Charge on Kill"}]

    class B:
        consume_gains = {}

        def groups(self):
            return [{"index": 2, "enabled": True, "gems": [{"name": "Disengage"}, {"name": "Lunar Bombardment"}],
                     "skills": [{"name": "Disengage", "id": "DisengagePlayer"},
                                {"name": "Moonbeam", "id": "TriggeredLunarBombardmentPlayer"}]}]

        def call(self, what, **kw):
            return {"rates": [{"AverageHit": 200.0, "HitChance": 100, "speed": 1.0}]}

    main = SimpleNamespace(name="Whirling Blades", attack=True)
    stats = {"Speed": 1.0, "_main_share": 1.0}
    before, _, held = g.lunar_bombardment(B(), main, stats, lines)
    assert held and before == 0.0  # (no kills on the lighter stats: 0)
    b = B()
    setattr(b, conditions.CHARGE_STATS, MappingProxyType({"_kills": (0.25, 0.25, "the preset's adds"),
                                                          "Speed": 99.0}))
    after, _, _ = g.lunar_bombardment(b, main, stats, lines)
    assert after == pytest.approx(0.25 * 200.0)  # (0.25 kills/s under the 0.5/s cooldown; the reader's own Speed kept)
