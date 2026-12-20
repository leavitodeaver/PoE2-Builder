"""MECHR48 (MECHR47's row (n) left this UNDERCOUNT open): a side skill hitting with both weapons while dual wielding lands
two separate hits a use (1.0.0 notes line 599), but every side reader of useRates' speed x hit chance counted one. The
bridge now marks such a row (doubleHits) and conditions.both_hands_hits gives 2 for it: _skill_hits (Herald of
Chayula's Decay, Fan the Flames, on-hit triggers ...) counts two hits, side_hits_a_use's hitsPerUse carries 2 (so the
once-per-use readers, Glory's and Rage's 0.5 s lock, take one event at the use's chance). Pure: stand-in builds; the
real-PoB check (the bridge marks a dual-sword Cyclone row, not a one-sword one) skips without the 1.0 overlay."""
from __future__ import annotations

import faulthandler
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions


class Fake(SimpleNamespace):
    def call(self, method, **kw):
        if method == "useRates":
            return {"rates": [r for i in kw.get("indices") or [] for r in self.rates.get(i, [])]}
        if method == "groups":
            return {"groups": self.group_list, "mainSocketGroup": 1}
        return {}

    def groups(self):
        return self.group_list


CYCLONE = {"name": "Cyclone", "speed": 2.47, "HitChance": 100.0, "duration": 1.58}


def _build(row: dict):
    groups = [{"index": 1, "skills": [{"name": "Archon"}], "fullDPS": True},
              {"index": 2, "skills": [{"name": row["name"]}], "fullDPS": True}]
    obj = SimpleNamespace(busy=lambda: 0.0, press_scales={})
    return Fake(group_list=groups, rates={1: [{"name": "Archon", "speed": 1.0, "HitChance": 100.0}], 2: [row]},
                objective=obj), groups


def test_both_hands_hits_reads_the_bridge_flag_and_mace_strike_alternates(monkeypatch):
    assert conditions.both_hands_hits({"name": "Cyclone"}) == 1.0
    assert conditions.both_hands_hits({"name": "Cyclone", "doubleHits": True}) == 2.0
    assert conditions.both_hands_hits({"name": "Mace Strike", "doubleHits": True}) == 1.0  # (R10 MECH146)
    assert conditions.both_hands_hits(None) == 1.0
    monkeypatch.setattr(conditions, "BOTH_HANDS_SIDE_HITS", False)
    assert conditions.both_hands_hits({"name": "Cyclone", "doubleHits": True}) == 1.0


def test_skill_hits_counts_each_hands_hit_but_not_for_uses(monkeypatch):
    b, groups = _build({**CYCLONE, "doubleHits": True})
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(2 * 2.47)
    assert assumptions._skill_hits(b, groups[1], 1, {}, per_hit=False)[0] == pytest.approx(2.47)  # (Savage Fury: uses)
    b, groups = _build(CYCLONE)  # (one weapon: PoB doesn't mark it)
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(2.47)
    monkeypatch.setattr(conditions, "BOTH_HANDS_SIDE_HITS", False)  # (the switch off: one hit a use, as before)
    b, groups = _build({**CYCLONE, "doubleHits": True})
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(2.47)


def test_side_hits_a_use_carries_both_hands_with_repeats():
    hits, how = conditions.side_hits_a_use({**CYCLONE, "doubleHits": True}, 1.0)
    assert hits == 2.0 and "each weapon Hits separately" in how
    hits, _ = conditions.side_hits_a_use({**CYCLONE, "doubleHits": True, "repeats": 2}, 1.0)
    assert hits == 4.0
    assert conditions.side_hits_a_use(CYCLONE, 1.0) == (1.0, "")


def test_glory_takes_a_two_hit_use_as_one_event_at_the_uses_chance():
    """Glory's 0.5 s lock (KeywordPopups Glory): the two hands' hits landing together are one Glory event; an ailment
    chance a hit becomes the use's 1 - (1 - c)^2."""
    row = {"name": "Cyclone", "hits": 1.0, "ignite": 0.5, "shock": 0.0, "chill": 0.0, "poison": 0.0,
           conditions.SIDE_PER_USE: 2.0, "how": ""}
    used = conditions._glory_use(row)
    assert used["hits"] == 1.0 and used["ignite"] == pytest.approx(0.75)


@pytest.fixture(scope="module")
def engine():
    from builder.pob import data10

    if not data10.active():
        pytest.skip("no live 1.0 overlay")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    eng = PobEngine()
    yield eng
    eng.close()
    if enabled:
        faulthandler.enable()


SWORD = "Rarity: Normal\nShortsword\nShortsword"


def _row(engine, dual: bool) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=SWORD)
    if dual:
        engine.call("equip", slot="Weapon 2", fields=[], raw=SWORD)
    engine.call("addSkillGroup", text="Cyclone 20/0 1", main=True)
    index = engine.call("groups")["mainSocketGroup"]
    return engine.call("useRates", indices=[index])["rates"][0]


def test_the_bridge_marks_a_dual_sword_cyclone_row(engine):
    assert _row(engine, True).get("doubleHits") is True
    assert not _row(engine, False).get("doubleHits")
