"""MECHR39 (GEMR33's two unread 1.0 effects on Seething Metal, UNDERS): the build's Cooldown Recovery on the skill
shortens its 2 s liquefy interval, and each extra projectile on the sword skill gives +0.5 swords a liquefied Blade
(Surpassing chance), with no extra Blade used."""
from types import SimpleNamespace

import pytest

from builder.preview import buried

GROUP = {"index": 2, "skills": [{"name": "Seething Metal"}, {"name": "Floating Sword Projectile"}]}


class B:
    def __init__(self, recovery=1.0, count=1.0):
        self.recovery, self.count = recovery, count

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Seething Metal", "group": 2, "cooldownRecovery": self.recovery},
                               {"name": "Seething Metal", "group": 7, "cooldownRecovery": 9.0}]}
        assert what == "setRates" and kw == {"index": 2, "active": 2}
        return {"sets": [{"Speed": 3.0, "AverageDamage": 1000.0, "ProjectileCount": self.count}]}


@pytest.fixture
def seething(monkeypatch):
    monkeypatch.setattr("builder.preview.duplicity._group", lambda build, name: GROUP if name == "Seething Metal" else None)
    monkeypatch.setattr(buried, "blade_supply",
                        lambda *a, **k: buried.Supply(rate=2.0, makers=[("Rain of Steel", 2.0, "t")]))


def test_cooldown_recovery_shortens_the_interval(seething):
    _, notes, added = buried.seething_model(B(recovery=1.5), SimpleNamespace(name="Slicing Winds"), {})
    assert added == pytest.approx(0.75 * 1000.0)  # (1 Blade every 2 / 1.5 s)
    assert "x1.50 Cooldown Recovery" in notes[0]["basis"]


def test_extra_projectiles_add_half_a_sword_each_without_more_blades(seething):
    _, notes, added = buried.seething_model(B(count=3.0), SimpleNamespace(name="Slicing Winds"), {})
    assert added == pytest.approx(0.5 * 2.0 * 1000.0)  # (0.5 Blades/s x (1 + 0.5 x 2))
    assert "0.50 Buried Blades liquefied a second" in notes[0]["basis"]


def test_liquefied_capped_by_the_blades_and_plain_reading_unchanged():
    assert buried.liquefied(B(recovery=4.0), GROUP, 0.3)[0] == pytest.approx(0.3)
    assert buried.liquefied(B(), GROUP, 5.0)[0] == pytest.approx(0.5)
    assert buried.liquefied(object(), GROUP, 5.0)[0] == pytest.approx(0.5)  # (a stand-in build: x1)
