"""GEMR17: Blade of Night's Ambushing set only on the uses from Stealth (r10_gemr1.ambush_set_model / ambush_set_for)."""
from types import SimpleNamespace

import pytest

from builder.search import models, r10_gemr1 as g

# (POE2T31323) its dagger skeleton: Normal Strikes 24.0 DPS, Ambushing 33.5 (40% more Attack Speed)
BON = [{"label": "Normal Strikes", "TotalDPS": 24.0, "Speed": 1.0}, {"label": "Ambushing", "TotalDPS": 33.6, "Speed": 1.4},
       {"label": "Hidden", "TotalDPS": 24.0, "Speed": 1.0}]


def test_no_stealth_steers_off_the_ambushing_set():
    factor, mix, how = g.ambush_set_model("Blade of Night", "Ambushing", BON, 0.0)
    assert factor == pytest.approx(24.0 / 33.6 * models.FIRESTORM_BOLTS_MARGIN)
    assert mix == {"Normal Strikes": 1.0, "Ambushing": 0.0}
    # Normal Strikes scored, no Stealth: unchanged
    factor, _, _ = g.ambush_set_model("Blade of Night", "Normal Strikes", BON, 0.0)
    assert factor == pytest.approx(1.0)


def test_share_of_uses_ambushing_is_time_weighted():
    # a quarter of the uses Ambush: damage a use 24 both ways; time 0.75 / 1 + 0.25 / 1.4
    factor, mix, _ = g.ambush_set_model("Blade of Night", "Normal Strikes", BON, 0.25)
    assert factor == pytest.approx(24.0 / (0.75 + 0.25 / 1.4) / 24.0)
    assert mix == {"Normal Strikes": 0.75, "Ambushing": 0.25}
    # every use Ambushing: the Ambushing set's DPS
    factor, _, _ = g.ambush_set_model("Blade of Night", "Ambushing", BON, 1.0)
    assert factor == pytest.approx(1.0)


class _Build:
    def __init__(self):
        self.calls = []

    def groups(self):
        return [{"index": 1, "mainActiveSkill": 1}]

    def call(self, what, **kw):
        self.calls.append((what, kw))
        return {"sets": BON}


def test_hook_reads_the_stealth_share_and_writes_set_shares():
    from builder.preview import stealth
    main = SimpleNamespace(name="Blade of Night", group=1, stat_set="Ambushing")
    mods, notes = g.ambush_set_for(_Build(), main, [{"label": stealth.LABEL, stealth.AMBUSH_SHARE: 0.0}])
    assert mods[0]["name"] == "DPS" and mods[0]["value"] < 0
    assert notes[0]["set_shares"]["Ambushing"] == 0.0 and "held 10% under" in notes[0]["basis"]
    # no stealth note at all: share 0 too
    mods2, _ = g.ambush_set_for(_Build(), main, [])
    assert mods2 == mods
    # another skill: nothing
    assert g.ambush_set_for(_Build(), SimpleNamespace(name="Shadow Assault", group=1, stat_set="Strikes"), []) == ([], [])
