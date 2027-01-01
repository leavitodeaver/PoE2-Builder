"""(FIX3, U703) A Shade's 6 seconds grow with the build's Skill Effect Duration, beside "increased Shade duration" (27643583,
KeywordPopups Shade: "affected by modifiers to Skill Effect Duration")."""
import math

import pytest

from builder.preview import rules10, stealth
from builder.search import mechr1


class B:
    def __init__(self, texts=(), inc=0.0, more=1.0, found=True):
        self.lines = [{"text": t, "source": f"passive:{i}"} for i, t in enumerate(texts)]
        self.read = {"found": found, "inc": inc, "more": more}

    def call(self, name, **_):
        return {"sourceLines": {"lines": self.lines}, "playerDuration": self.read}[name]


def test_the_two_increases_add():
    assert stealth.shade_inputs(B())[0] == 6.0
    assert stealth.shade_inputs(B(inc=20))[0] == pytest.approx(7.2)
    seconds, _, how = stealth.shade_inputs(B(["15% increased Shade duration"], inc=20))
    assert seconds == pytest.approx(6 * 1.35) and "with Skill Effect Duration" in how
    assert stealth.shade_inputs(B(["15% increased Shade duration"], inc=20, more=1.1))[0] == pytest.approx(6 * 1.35 * 1.1)
    assert stealth.shade_inputs(B(inc=-50))[0] == pytest.approx(3.0)
    assert stealth.shade_inputs(B(["Shade duration is infinite"], inc=20))[0] == math.inf


def test_no_reading_and_the_switch_keep_the_old_six_seconds(monkeypatch):
    assert stealth.shade_inputs(B(inc=20, found=False))[0] == 6.0
    monkeypatch.setattr(stealth, "SHADE_SKILL_DURATION", False)
    assert stealth.shade_inputs(B(["15% increased Shade duration"], inc=20))[0] == pytest.approx(6.9)


def test_void_illusions_own_seconds_hold_it_once(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    # PoB's 2.4 s = 2 s with 20 % more of it; 15 % Shade duration joins that sum: 2 x 1.35
    assert mechr1.void_shade_seconds(B(["15% increased Shade duration"], inc=20), {"duration": 2.4})[0] == pytest.approx(2.7)
    assert mechr1.void_shade_seconds(B(inc=20), {"duration": 2.4})[0] == pytest.approx(2.4)
    assert mechr1.void_shade_seconds(B(inc=20, more=1.5), {"duration": 3.6})[0] == pytest.approx(3.6)
    # without PoB's seconds: the 2 s base with both
    assert mechr1.void_shade_seconds(B(["15% increased Shade duration"], inc=20), {})[0] == pytest.approx(2.7)
    monkeypatch.setattr(stealth, "SHADE_SKILL_DURATION", False)
    assert mechr1.void_shade_seconds(B(["15% increased Shade duration"], inc=20), {"duration": 2.4})[0] == pytest.approx(2.76)
