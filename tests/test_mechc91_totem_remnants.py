"""MECHC91 (MECH133 / MECHC90; the manager's held note 4 Dec 15:30): a Remnant source a TOTEM uses (a Spell Totem's
Frost Bomb / Living Bomb) costs the player no press in remnant_presses, as MECHB100's triggered source doesn't."""
from types import SimpleNamespace

from builder.search.assumptions import Assumptions


class _Build:
    ctx = SimpleNamespace(gems={})

    def __init__(self, stats):
        self.stats = stats

    def call(self, method, **kw):
        return self.stats

    def main_group(self):
        return {"index": 1}

    def groups(self):
        return []


def _bomb(**kw):
    return {"name": "Frost Bomb", "disabled": False, "group": 3, "castTime": 1.0, "cooldownRecovery": 1.0,
            "triggered": False, **kw}


def test_a_totem_used_remnant_source_costs_no_press():
    a = Assumptions(_Build({"Speed": 2.0, "HitChance": 100}))
    assert a.remnant_presses([_bomb()], "Transmutation Explosion")[0]  # pressed by hand: charged
    assert a.remnant_presses([_bomb(byTotem=True)], "Transmutation Explosion") == ([], [])  # PoB's totem flag
    meta = {"name": "Spell Totem", "disabled": False, "group": 3, "castTime": 0.0, "cooldownRecovery": 1.0}
    assert a.remnant_presses([_bomb(), meta], "Transmutation Explosion") == ([], [])  # in a Spell Totem group
    other = {**meta, "group": 4}
    assert a.remnant_presses([_bomb(), other], "Transmutation Explosion")[0]  # a totem in ANOTHER group: still pressed
    assert a.remnant_presses([_bomb(), {**meta, "disabled": True}], "Transmutation Explosion")[0]
