"""MECHR40 row 7 (MECHR39's plan, LOW): Sacred Rituals' CURRENT Energy Shield in Armour, which PoB adds from the
maximum: the damage-prevented reader takes the armour part at the share of the fight on Full Energy Shield."""
from builder.search import models

LINES = ["60% of your current Energy Shield is added to your Armour for",
         "determining your Physical Damage Reduction from Armour"]


def test_pct():
    assert models.current_es_armour_pct(LINES) == 60.0
    assert models.current_es_armour_pct(["Your current Energy Shield is added to your Armour for"]) == 0.0
    assert models.current_es_armour_pct([]) == 0.0


def test_cut_at_the_held_share():
    # 1,000 Armour + 60% of 2,000 ES = 2,200 against a 500 hit: 2,200 / 7,200 = 31%; flat 10% on top: PoB's 41%
    full, _ = models.current_es_armour_cut(41.0, 500.0, 1000.0, 2000.0, 60.0, 1.0)
    assert full == 41.0
    none, how = models.current_es_armour_cut(41.0, 500.0, 1000.0, 2000.0, 60.0, 0.0)
    assert none == 41.0 - 31 + 17  # (1,000 / 6,000 = 17%)
    assert "CURRENT" in how
    assert models.current_es_armour_cut(41.0, 500.0, 1000.0, 0.0, 60.0, 0.0)[0] == 41.0
