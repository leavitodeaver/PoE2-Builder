"""(GEMR37, real PoB POE2T35051) an item's own curse (Rondel's "Curse Enemies with Enfeeble on Block") is triggered by
its item, never cast by hand: no recasts charged, its rate from the build's Blocks (energy_gain's block reader). Pure."""
import pytest

from builder.search import models

GEMS = {"Enfeeble": {"skillTypes": ["AppliesCurse"]}}
ITEM = [{"index": 1, "fromItem": True, "gems": [{"name": "Enfeeble", "enabled": True}]}]
OWN = [{"index": 1, "fromItem": False, "gems": [{"name": "Enfeeble", "enabled": True}]}]
LINE = "Curse Enemies with Enfeeble on Block"


def _use(groups, lines, monkeypatch, blocks=0.1):
    monkeypatch.setattr(models, "energy_gain", lambda meta, stats, main, skill=None: (
        blocks * models.META_GEMS["Cast on Block"]["per"], f"you block {blocks:.2f} of the boss's hits per second for x"))
    stats = {"PresenceRadius": 0, "_curse_durations": {"Enfeeble": 6.0}}
    return next(u for u in models.curse_uses(groups, GEMS, stats, 3.0, lines) if u.name == "Enfeeble")


def test_an_items_curse_on_block_is_triggered_by_blocks(monkeypatch):
    use = _use(ITEM, [LINE], monkeypatch, blocks=0.1)
    assert not use.by_hand and use.share == pytest.approx(0.6) and use.rate == pytest.approx(0.1)
    assert "on Block" in use.how and "no hand casts" in use.how
    assert _use(ITEM, [LINE], monkeypatch, blocks=1.0).share == 1.0


def test_no_blocks_no_curse(monkeypatch):
    assert _use(ITEM, [LINE], monkeypatch, blocks=0.0).share == 0.0  # (no source: 0)


def test_an_unread_item_trigger_is_flat_and_never_by_hand(monkeypatch):
    use = _use(ITEM, [], monkeypatch)
    assert use.flat and not use.by_hand and use.share == 1.0


def test_a_socketed_gem_is_still_cast_by_hand(monkeypatch):
    assert _use(OWN, [LINE], monkeypatch).by_hand


def test_the_item_curse_is_flagged_for_its_mana_at_its_trigger_rate(monkeypatch):
    use = _use(ITEM, [LINE], monkeypatch, blocks=0.07)
    assert use.item and use.rate == pytest.approx(0.07) and "R60-4" in use.how
    assert not _use(ITEM, [], monkeypatch).item  # (an unread trigger keeps the old charge)


def test_side_mana_spend_charges_the_item_curse_at_its_triggers():
    from builder.search import assumptions

    class B:
        item_curse_rates = {"Enfeeble": 0.07}

        def groups(self):
            return [{"index": 1, "enabled": True, "gems": [{"name": "Boneshatter"}]},
                    {"index": 2, "enabled": True, "fromItem": True, "gems": [{"name": "Enfeeble"}]}]

        def main_group(self):
            return {"index": 1}

        def call(self, name, **kw):
            assert name == "useRates"
            return {"rates": [{"index": 2, "name": "Enfeeble", "manaCost": 41.0, "duration": 8.02}]}

    total, how = assumptions.side_mana_spend(B(), owned={})
    assert total == pytest.approx(41.0 * 0.07) and "its own model" in how
