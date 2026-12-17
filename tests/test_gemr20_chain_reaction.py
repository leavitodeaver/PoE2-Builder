"""GEMR20 (17 Dec): Chain Reaction's 10% more a previous Trap in a Stealth sequence (r10_gemr1.chain_reaction_for),
beside its 25% less (the ledger entry support-gem12-chain-reaction-less-damage, not counted twice), pure."""
from types import SimpleNamespace

import pytest


def test_chain_reaction_factor():
    from builder.search import r10_gemr1 as g
    # no Stealth entry: no sequence, x1 (the ledger's 25% less stands alone; never a flat rate)
    assert g.chain_reaction_factor(1.0, 0.0, 5, 3) == (1.0, 0.0, 0.0)
    # 0.5 throws/s, an entry every 6 s, 3 stored uses: N = min(5, 3, 3) = 3, every throw in a sequence
    f, n, s = g.chain_reaction_factor(0.5, 1 / 6, 5, 3)
    assert (n, s) == (pytest.approx(3.0), pytest.approx(1.0))
    assert f == pytest.approx(1 + 0.10 * 2 / 2)  # (traps 0, 1, 2: +0 / +10 / +20%, mean +10%)
    assert g.chain_reaction_factor(0.5, 1 / 6, 5, 3, summed=True)[0] == pytest.approx((0.75 + 0.10) / 0.75)
    # the Trap Limit and the stored uses cap a sequence; the rest of the throws go off alone
    f, n, s = g.chain_reaction_factor(2.0, 0.1, 5, 9)
    assert (n, s) == (pytest.approx(5.0), pytest.approx(0.25))
    assert f == pytest.approx(1 + 0.25 * 0.10 * 4 / 2)
    assert g.chain_reaction_factor(2.0, 0.1, 5, 2)[1] == pytest.approx(2.0)
    # more entries than throws: one Trap a sequence, no bonus
    assert g.chain_reaction_factor(0.1, 1.0, 5, 3) == (pytest.approx(1.0), pytest.approx(1.0), pytest.approx(1.0))
    # at the default limit of 5 a sequence's mean is at most +20% (with the ledger's x0.75: x0.90)
    assert g.chain_reaction_factor(100.0, 1.0, 5, 99)[0] <= 1.2 + 1e-9


def _build(groups, rows, types, limit=5.0):
    def call(what, indices=(), fields=(), **kw):
        if what == "useRates":
            return {"rates": [r for r in rows if r.get("group") in indices]}
        if what == "stats":
            return {"ActiveTrapLimit": limit}
        raise AssertionError(what)
    return SimpleNamespace(groups=lambda: groups, call=call,
                           ctx=SimpleNamespace(gems={"Fire Trap": {"skillTypes": types}}))


def test_chain_reaction_for(monkeypatch):
    from builder import rules10
    from builder.search import models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(models, "at_main_share", lambda st: st)
    main = SimpleNamespace(name="Fire Trap")
    trap = {"index": 1, "enabled": True, "skills": [{"name": "Fire Trap"}],
            "gems": [{"name": "Fire Trap"}, {"name": g.CHAIN_REACTION, "enabled": True}]}
    shroud = {"index": 2, "enabled": True, "skills": [{"name": "Shroud"}], "gems": [{"name": "Shroud"}]}
    rows = [{"group": 1, "name": "Fire Trap", "storedUses": 3}]
    stats = {"Speed": 0.5}
    types = ["ThrowsTrap", "Attack"]
    # no Stealth skill: no mod (the 25% less is the ledger's), a note saying how to feed it
    mods, notes = g.chain_reaction_for(SimpleNamespace(build=_build([trap], rows, types)), main, trap, stats)
    assert mods == [] and notes[0]["value"] == "x1.000" and "no Stealth" in notes[0]["basis"]
    # Shroud at 1/6 a second: three Traps a sequence -> x1.10 beside the ledger's x0.75
    monkeypatch.setattr(g, "stealth_entry_rate", lambda b, grp, name, st: (1 / 6, f"{name} 0.167/s"))
    build = _build([trap, shroud], rows, types)
    mods, notes = g.chain_reaction_for(SimpleNamespace(build=build), main, trap, stats)
    assert mods[0]["value"] == pytest.approx(10.0) and mods[0]["type"] == "MORE"
    assert notes[0]["value"] == "x1.100" and "3.00 Traps a sequence" in notes[0]["basis"]
    assert "Without the sequence x0.750, with it x0.825" in notes[0]["play"]
    # not a Trap skill, no support, rules off, forbidden: nothing
    other = SimpleNamespace(name="Viper Strike")
    assert g.chain_reaction_for(SimpleNamespace(build=SimpleNamespace(
        **{**vars(build), "ctx": SimpleNamespace(gems={"Viper Strike": {"skillTypes": ["Attack"]}})})),
        other, trap, stats) == ([], [])
    bare = {**trap, "gems": [{"name": "Fire Trap"}]}
    assert g.chain_reaction_for(SimpleNamespace(build=build), main, bare, stats) == ([], [])
    assert g.chain_reaction_for(SimpleNamespace(build=build), main, trap, stats,
                                forbidden={g.CHAIN_REACTION_ENTRY}) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.chain_reaction_for(SimpleNamespace(build=build), main, trap, stats) == ([], [])


def test_dark_torture_on_stealth_ambushes():
    """GEMR20: Dark Torture's 30% less effect of Darkness holds on the Stealth model's Ambushes (an OVERCOUNT before)."""
    from builder.preview import stealth
    main = SimpleNamespace(name="Viper Strike", group=3)
    held = [{"index": 3, "gems": [{"name": "Viper Strike"}, {"name": "Dark Torture", "enabled": True}]}]
    assert stealth._dark_torture_less(held, main) == pytest.approx(0.7)
    off = [{"index": 3, "gems": [{"name": "Viper Strike"}, {"name": "Dark Torture", "enabled": False}]}]
    assert stealth._dark_torture_less(off, main) == 1.0
    elsewhere = [{"index": 4, "gems": [{"name": "Dark Torture"}]}, {"index": 3, "gems": [{"name": "Viper Strike"}]}]
    assert stealth._dark_torture_less(elsewhere, main) == 1.0
    # 30 Darkness at 2% each: x1.60 an Ambush; with Dark Torture x1.42
    assert stealth.ambush_more(1.0, 1.0, 30, 0, consume=0.7)[1] == pytest.approx(1 + 0.02 * 30 * 0.7)
