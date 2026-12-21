"""(GEMR37, real PoB POE2T35051) an item's own curse (Rondel's "Curse Enemies with Enfeeble on Block") is triggered by
its item, never cast by hand: no recasts charged, its rate from the build's Blocks (energy_gain's block reader). Pure."""
import math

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
    assert not use.by_hand and use.share == pytest.approx(1 - math.exp(-0.6)) and use.rate == pytest.approx(0.1)
    assert "on Block" in use.how and "no hand casts" in use.how
    assert _use(ITEM, [LINE], monkeypatch, blocks=1.0).share == pytest.approx(1 - math.exp(-6.0))


def test_no_blocks_no_curse(monkeypatch):
    assert _use(ITEM, [LINE], monkeypatch, blocks=0.0).share == 0.0  # (no source: 0)


def test_an_unread_item_trigger_is_flat_and_never_by_hand(monkeypatch):
    use = _use(ITEM, [], monkeypatch)
    assert use.flat and not use.by_hand and use.share == 1.0


def test_a_socketed_gem_is_still_cast_by_hand(monkeypatch):
    assert _use(OWN, [LINE], monkeypatch).by_hand


def test_the_item_curse_is_flagged_and_costs_no_mana(monkeypatch):
    # (GEMR39, RESEARCH130 Q3: the mod grants no skill, so its trigger pays nothing; GEMR37 charged each trigger)
    use = _use(ITEM, [LINE], monkeypatch, blocks=0.07)
    assert use.item and use.rate == pytest.approx(0.07) and "no Mana cost" in use.how
    assert models.item_curse_paid(use) == 0.0
    flat = _use(ITEM, [], monkeypatch)  # (an unread trigger is flagged too: never charged as a hand press)
    assert flat.item and models.item_curse_paid(flat) == 0.0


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
    assert total == pytest.approx(41.0 * 0.07) and "its own model" in how  # (the mechanism, at a given rate)
    B.item_curse_rates = {"Enfeeble": 0.0}  # (GEMR39: what conditions records for an item curse now)
    assert assumptions.side_mana_spend(B(), owned={})[0] == 0.0  # (its row's 41 Mana never charged)


def _hit_use(groups, lines, speed=2.0, hit=100.0):
    stats = {"PresenceRadius": 0, "_curse_durations": {"Temporal Chains": 6.0, "Enfeeble": 6.0}, "Speed": speed,
             "HitChance": hit}
    gems = {"Temporal Chains": {"skillTypes": ["AppliesCurse"]}, "Enfeeble": {"skillTypes": ["AppliesCurse"]}}
    return list(models.curse_uses(groups, gems, stats, 3.0, lines))


TC = [{"index": 1, "fromItem": True, "gems": [{"name": "Temporal Chains", "enabled": True}]}]


def test_an_items_curse_on_hit_reads_the_mains_hits_and_counts_once():
    uses = _hit_use(TC, ["Curse Enemies with Temporal Chains on Hit"], speed=0.1)
    assert len(uses) == 1  # (the item group, not again from the line)
    assert uses[0].share == pytest.approx(1 - math.exp(-0.1 * 6)) and uses[0].item and not uses[0].by_hand
    assert _hit_use(TC, ["Curse Enemies with Temporal Chains on Hit"], hit=0.0)[0].share == 0.0  # (no hits: 0)


def test_a_chance_and_non_cursed_line():
    enf = [{"index": 1, "fromItem": True, "gems": [{"name": "Enfeeble", "enabled": True}]}]
    use = _hit_use(enf, ["25% chance to Curse Non-Cursed Enemies with Enfeeble on Hit"], speed=1.0)[0]
    assert use.rate == pytest.approx(0.25) and use.share == pytest.approx(6 / (6 + 1 / 0.25))


def test_an_item_curse_with_no_read_line_is_0_and_never_paid():
    unread = _hit_use(TC, ["something else"])[0]
    assert unread.share == 0.0 and unread.item and models.item_curse_paid(unread) == 0.0
    use = _hit_use(TC, ["Curse Enemies with Temporal Chains on Hit"], speed=5.0)[0]
    assert models.item_curse_paid(use) == 0.0  # (GEMR39, RESEARCH130 Q3: no skill, no cost; GEMR37 read 1 / 6)


def test_a_line_pob_makes_no_skill_for_still_reads_its_hits():
    uses = _hit_use([], ["Curse Enemies with Flammability on Hit"], speed=0.2)
    use = next(u for u in uses if u.name == "Flammability")
    assert 0 < use.share < 1
