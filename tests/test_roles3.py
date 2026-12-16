"""ROLES3: a curse socketed in an item-granted meta (Bijouborne's Cast on Charm Use) is read as triggered, not cast by
hand (conditions.curse_gems; POE2T28924)."""
from types import SimpleNamespace

from builder.search import conditions as c
from builder.search import models

GROUPS = [{"index": 3, "gems": [{"name": "Cast on Charm Use"}, {"name": "Dominate"},
                                {"name": "Heightened Curse", "support": True}]}]
DOMINATE = {"skillTypes": ["AppliesCurse", "Spell"]}
COCU = {"skillTypes": ["Meta", "Triggers", "GeneratesEnergy"]}


def test_without_the_granted_meta_the_curse_reads_cast_by_hand():
    # the old reading (Context.gems leaves item-granted skills out): no meta in the group, so "cast by hand"
    use = models.curse_uses(GROUPS, {"Dominate": DOMINATE}, {}, 2.0, rates={"Dominate": 0.0})[0]
    assert use.by_hand and use.share > 0


def test_with_the_granted_meta_a_zero_trigger_rate_is_zero():
    gems = {"Dominate": DOMINATE, "Cast on Charm Use": COCU}
    use = models.curse_uses(GROUPS, gems, {}, 2.0, rates={"Dominate": 0.0})[0]
    assert not use.by_hand and use.share == 0.0 and "triggered by Cast on Charm Use" in use.how
    fed = models.curse_uses(GROUPS, gems, {"_curse_durations": {"Dominate": 9.0}}, 2.0, rates={"Dominate": 0.05})[0]
    assert abs(fed.share - 0.45) < 1e-9  # (its own rate x its duration)


def test_curse_gems_reads_all_gems(monkeypatch):
    ctx = SimpleNamespace(gems={"Dominate": DOMINATE}, all_gems={"Dominate": DOMINATE, "Cast on Charm Use": COCU})
    assert "Cast on Charm Use" in c.curse_gems(ctx)
    assert c.curse_gems(SimpleNamespace(gems={"Dominate": DOMINATE})) == {"Dominate": DOMINATE}
    monkeypatch.setenv("POE2_CURSE_ALL_GEMS", "0")
    assert "Cast on Charm Use" not in c.curse_gems(ctx)
