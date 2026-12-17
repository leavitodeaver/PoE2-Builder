"""R10 GEMR15: Frozen Vortex's icy vortices from Shattered adds (r10_gemr1.FROZEN_VORTEX's note)."""
import math
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import r10_gemr1 as g


def test_frozen_vortex_model():
    # one 3,000 hit kills a 1,000-Life add with 2,000 Overkill: a vortex 30% x 2,000 = 600 Cold a second (0% resist)
    dps, stacked, how = g.frozen_vortex_model(0.1, 0.5, 3000.0, 1000.0, 0.0)
    rate = 0.05
    assert dps == pytest.approx(600.0 * (1 - math.exp(-rate * 3.0)))
    assert stacked == pytest.approx(rate * 600.0 * 3.0)
    # a hit under the add's Life: the last hit's Overkill uniform on (0, H): H / 2; resist cuts it
    dps2, _, _ = g.frozen_vortex_model(0.1, 1.0, 500.0, 1000.0, 50.0)
    assert dps2 == pytest.approx(250.0 * 0.3 * 0.5 * (1 - math.exp(-0.3)))
    assert g.frozen_vortex_model(0.0, 1.0, 500.0, 1000.0, 0.0)[0] == 0.0  # (no adds)
    assert g.frozen_vortex_model(0.1, 0.0, 500.0, 1000.0, 0.0)[0] == 0.0  # (nothing Frozen)


def test_frozen_vortex_gate(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    main = SimpleNamespace(name="Ice Nova")
    plain = SimpleNamespace(main_group=lambda: {"gems": [{"name": "Ice Nova"}]})
    assert g.frozen_vortex(plain, main, {"AddKillsPerSecond": 0.1}) == (0.0, [])
    held = SimpleNamespace(main_group=lambda: {"gems": [{"name": "Ice Nova"}, {"name": "Frozen Vortex"}]})
    dps, notes = g.frozen_vortex(held, main, {"AddKillsPerSecond": 0.0})
    assert dps == 0.0 and "no killable adds" in notes[0]["basis"]
