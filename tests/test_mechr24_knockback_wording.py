"""MECHR24: the 1.0 close-range knockback wording ("... with Hits on targets within 2 metres") counts as the 0.5 one."""
from builder.search import models


def test_both_wordings():
    old, _ = models.knockback_chance(0.0, ["20% chance to Knock Enemies Back with Hits at Close Range"])
    new, said = models.knockback_chance(0.0, ["20% chance to Knock Enemies Back with Hits on targets within 2 metres"])
    assert abs(old - 0.2) < 1e-9 and abs(new - 0.2) < 1e-9 and said
    assert models.knockback_chance(0.0, ["20% chance to Knock Enemies Back with Hits on targets within 5 metres"])[0] == 0
