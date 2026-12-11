"""(SEARCH71; BUILDTEST1 bt03-H2 / bt06-L1) An item-granted MAIN group's supports are the player's to fill."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems as gems_mod
from builder.search.gems import Gems


def groups(from_item: bool):
    return [{"index": 1, "label": "", "main": True, "fromItem": from_item, "enabled": True,
             "gems": [{"name": "Skeletal Warrior", "support": False}]},
            {"index": 2, "label": "", "main": False, "fromItem": False, "enabled": True,
             "gems": [{"name": "Tornado", "support": False}]}]


def fake():
    return SimpleNamespace(hollow_main=Gems.hollow_main)


def test_the_granted_main_group_is_filled():
    assert Gems.supports_group(fake(), groups(True), False)["index"] == 1
    assert Gems.supports_group(fake(), groups(False), False)["index"] == 1
    assert Gems.supports_group(fake(), groups(True), True) is None  # (no meta group here)


def test_the_switch_puts_back_the_old_reading(monkeypatch):
    monkeypatch.setattr(gems_mod, "GRANTED_MAIN_SUPPORTS", False)
    assert Gems.supports_group(fake(), groups(True), False) is None
    assert Gems.supports_group(fake(), groups(False), False)["index"] == 1


def test_a_granted_meta_group_is_not_a_granted_main():
    g = {**groups(True)[0], "label": gems_mod.META_LABEL}
    assert not gems_mod.granted_main(g, False)
    assert gems_mod.granted_main(groups(True)[0], False) and not gems_mod.granted_main(groups(True)[0], True)
