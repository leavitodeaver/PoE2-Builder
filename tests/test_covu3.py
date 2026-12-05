"""COVU3 (the affix / unique coverage lane after COVU2, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
import pytest

from builder.ledger import model_entry
from builder.search import models


def test_hollow_mask_life_remnants_heal_minions():
    line = "Remnants you create affect Allies in your Presence as well as you when collected"
    assert models.ALLY_REMNANTS.match(line)
    assert model_entry(line).id == "model-covu3-hollow-mask-remnants-to-allies"
    # neither the Mask nor Selfless Remnants: nothing
    assert models.ally_remnant_life(500, 3.0, 2.0) == (0.0, "")
    # one Remnant per 3 s cooldown + the wait for the next hit (2 hits/s): 1 / 3.5 a second, 500 Life each
    life, how = models.ally_remnant_life(500, 3.0, 2.0, as_well=True)
    assert life == pytest.approx(500 / 3.5)
    assert "The Hollow Mask" in how
    # kills (25% chance each) and the additional-Remnant lines add
    more, _ = models.ally_remnant_life(500, 3.0, 2.0, kills=1.0, on_kill=0.25, multiplier=1.5, as_well=True)
    assert more == pytest.approx((1 / 3.5 + 0.25) * 1.5 * 500)
    # Selfless Remnants on Life Remnants gives the same heal to the minions
    assert models.ally_remnant_life(500, 3.0, 2.0, instead=True)[0] == pytest.approx(life)
    # no hits, no kills: 0 with a note
    zero, how = models.ally_remnant_life(500, 3.0, 0.0, as_well=True)
    assert zero == 0 and "(0)" in how


class _Build:
    def __init__(self, life_remnants: bool):
        self.life_remnants = life_remnants
        self.kills = (0.0, 0.0, "")

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{"name": "Life Remnants", "disabled": False, "remnantGain": {"Life": 400},
                                "levelStats": {}, "supportStats": {}}] if self.life_remnants else []}
        if name == "stats":
            return {"Speed": 4.0, "HitChance": 100}
        raise KeyError(name)


def test_ally_remnant_heal_reads_the_build():
    from builder.search import assumptions
    texts = ["Remnants you create affect Allies in your Presence as well as you when collected"]
    life, how = assumptions.ally_remnant_heal(_Build(True), texts)
    assert life == pytest.approx(400 / (3.0 + 0.25))
    assert assumptions.ally_remnant_heal(_Build(True), []) == (0.0, "")
    life, how = assumptions.ally_remnant_heal(_Build(False), texts)
    assert life == 0 and "no Life Remnants" in how


def test_melee_extra_projectiles_closed_as_a_row():
    from builder.ledger import play_row_entry
    for line in ("Melee Attacks fire an additional Projectile", "Melee Attacks fire 3 additional Projectiles"):
        assert play_row_entry(line).id == "model-read-covu3-melee-extra-projectiles"
        assert model_entry(line) is None  # (no headline number: items aren't re-scored)
        assert models.MELEE_PROJECTILES.match(line)
