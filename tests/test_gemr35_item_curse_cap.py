"""GEMR35 (ROLES11 POE2T34247 via GEM13; RESEARCH90 R90-4): an ITEM's own curse (Rondel de Ezo's "Curse Enemies with
Enfeeble on Block", granted by PoB at level 1, cap 20) is counted on the boss (the headline R90-4 recommends,
MEDIUM-LOW), the cap a row, and never "Level the gem"; a curse gem the player socketed (or socketed into an item's meta)
keeps its cap. Pure."""
from builder.search import models

STATS = {"_curse_level_caps": {"Enfeeble": 20}, "_boss_level": 84, "PresenceRadius": 0}


def _uses(groups):
    gems = {"Enfeeble": {"skillTypes": ["AppliesCurse"]}, "Cast on Charm Use": {"skillTypes": ["Meta"]}}
    return models.curse_uses(groups, gems, dict(STATS), 3.0)


def test_an_items_own_curse_keeps_its_share_and_names_the_cap_as_a_row():
    use = models.CurseUse("Enfeeble", 0.6, "on Block")
    got = models.curse_level_capped(use, STATS, item=True)
    assert got.share == 0.6 and "R90-4" in got.how and "level 20" in got.how and "Level the gem" not in got.how


def test_a_gem_curse_is_still_capped():
    got = models.curse_level_capped(models.CurseUse("Enfeeble", 0.6, "by hand"), STATS)
    assert got.share == 0.0 and "Level the gem to 18" in got.how


def test_curse_uses_tells_an_items_curse_from_a_socketed_one():
    item = [{"index": 1, "fromItem": True, "gems": [{"name": "Enfeeble", "enabled": True}]}]
    own = [{"index": 1, "fromItem": False, "gems": [{"name": "Enfeeble", "enabled": True}]}]
    meta = [{"index": 1, "fromItem": True, "gems": [{"name": "Cast on Charm Use", "enabled": True},
                                                    {"name": "Enfeeble", "enabled": True}]}]
    assert [u.share for u in _uses(item) if u.name == "Enfeeble"][0] > 0
    assert [u.share for u in _uses(own) if u.name == "Enfeeble"][0] == 0
    assert [u.share for u in _uses(meta) if u.name == "Enfeeble"][0] == 0
