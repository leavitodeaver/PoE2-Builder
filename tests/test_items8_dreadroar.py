"""ITEMS8: Dreadroar's "Lose all Rage when you use a Warcry to empower 1 additional Attack per 15 Rage Lost": each
Warcry resets Rage (conditions.rage_on_shift, the Invigorating Hate reading: the Rage held falls, its cost) and the Rage
lost a cry gives floor(lost / 15) more Empowered Attacks (models.dreadroar_model, PoB's ExtraEmpoweredAttacks BASE)."""
from __future__ import annotations

from builder.search import conditions as c
from builder.search import models

DREAD = "Lose all Rage when you use a Warcry to empower 1 additional Attack per 15 Rage Lost"
GAIN = "Gain 3 Rage on Melee Hit"
STATS = {"Speed": 2.0, "HitChance": 100, "MaximumRage": 30, "_main_types": {"Attack", "Melee"}}


def test_each_warcry_loses_the_rage_built_since_the_last():
    assert c.rage_held([GAIN], dict(STATS))[0] == 30
    stats = dict(STATS, _warcry_uses=(0.25, "Infernal Cry 0.250/s"))
    held, basis = c.rage_held([GAIN, DREAD], stats)
    # 6 Rage/s from 0 for 4 s: 24 lost at each cry, 12 held on average
    assert held == 12 and "Dreadroar" in basis
    each, cries, per, step, how = stats["_dreadroar"]
    assert (each, cries, per, step) == (24.0, 0.25, 1.0, 15.0) and "Infernal Cry" in how
    none = dict(STATS)
    assert c.rage_held([GAIN, DREAD], none)[0] == 30  # no Warcry read: nothing lost
    assert none["_dreadroar"][0] == 0


def test_rage_capped_at_its_steady_level():
    stats = dict(STATS, _warcry_uses=(0.1, "a cry every 10 s"))
    held, _ = c.rage_held([GAIN, DREAD], stats)
    assert stats["_dreadroar"][0] == 30.0  # 60 would come in 10 s: the maximum 30 lost
    assert held < 30


def test_empowered_attacks_per_15_rage_lost():
    mods, notes = models.dreadroar_model((24.0, 0.25, 1.0, 15.0, "test"))
    assert mods == [models.raw_mod("ExtraEmpoweredAttacks", "BASE", 1.0)] and notes[0]["value"] == 1.0
    mods, notes = models.dreadroar_model((30.0, 0.1, 1.0, 15.0, "test"))
    assert mods == [models.raw_mod("ExtraEmpoweredAttacks", "BASE", 2.0)] and notes[0]["value"] == 2.0
    mods, notes = models.dreadroar_model((14.0, 0.25, 1.0, 15.0, "test"))
    assert mods == [] and notes[0]["value"] == 0
    assert models.dreadroar_model(None) == ([], [])


def test_ledger_feeds_the_model():
    from builder import ledger
    entry = ledger.model_entry(DREAD)
    assert entry is not None and entry.raw["model"] == "dreadroar_model"
