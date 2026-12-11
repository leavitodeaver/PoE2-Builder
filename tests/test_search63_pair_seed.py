"""SEARCH63 (the manager 5 Dec 15:09; SEARCH62's 2b75d seed spread): POE2_SEARCH_PAIR_SEED (OFF) tries supports that pay
only as a PAIR, one whose text reads an enemy state (Poison III: "more powerful Poisons against Bleeding Enemies") with
one that sets it (Bleed III: "causing it to inflict Bleeding"), when a full sweep's single moves keep nothing. Pure."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems
from builder.search.gems import Gems, pair_states, state_pairs

POISON3 = ("Supports any skill that Hits enemies, giving it a chance to Poison enemies and causing it to inflict more "
           "powerful Poisons against Bleeding Enemies.")
BLEED3 = "Supports any skill that Hits enemies, causing it to inflict Bleeding."
EXPLOIT = ("Supports any skill that Hits enemies, causing them to deal more Damage against enemies with Broken Armour but "
           "preventing them from Breaking Armour themselves. Cannot support skills that Consume Broken Armour.")
IMMOLATE = ("Supports Attacks, granting them extra Fire damage against Ignited enemies but making them unable to Ignite "
            "enemies themselves.")
TEXTS = {"Poison III": POISON3, "Bleed III": BLEED3, "Exploit Weakness": EXPLOIT, "Immolate": IMMOLATE,
         "Armour Break I": "Supports any skill that Hits enemies, causing it to Break Armour.",
         "Concentrated Area": "Supports any skill with an area of effect, making it smaller but deal more damage."}


def test_a_support_reads_and_sets_states_by_its_own_text():
    assert pair_states(POISON3) == ({"Bleeding"}, {"Poisoned"})
    assert pair_states(BLEED3) == (set(), {"Bleeding"})
    # "preventing them from Breaking Armour themselves" / "unable to Ignite" don't make a setter
    assert pair_states(EXPLOIT) == ({"Broken Armour"}, set())
    assert pair_states(IMMOLATE) == ({"Ignited"}, set())
    assert pair_states(TEXTS["Concentrated Area"]) == (set(), set())


def test_pairs_leave_out_halves_already_in_and_rank_by_what_if():
    pairs = state_pairs(TEXTS, set())
    assert ("Poison III", "Bleed III", "Bleeding") in pairs and ("Exploit Weakness", "Armour Break I", "Broken Armour") in pairs
    assert all(r != s for r, s, _ in pairs)
    assert not [p for p in state_pairs(TEXTS, {"Bleed III"}) if "Bleed III" in p]  # (one half in: a single move)
    ranked = state_pairs(TEXTS, set(), {"Exploit Weakness": 5.0, "Armour Break I": 1.0, "Poison III": 0.5})
    assert ranked[0][:2] == ("Exploit Weakness", "Armour Break I")


def _gems(score_after: float, names_seen: list):
    """A Gems with every PoB-facing step stubbed: the build scores `score_after` once a pair is committed."""
    g = object.__new__(Gems)
    build = SimpleNamespace(score=10.0, snapshot=lambda: {"snap": True})
    g.build = build
    g.ctx = SimpleNamespace(gems={n: {"description": t} for n, t in TEXTS.items()})
    g.weakest_slot = lambda index, slots: slots[-1]
    g.budget_left = lambda: 100.0
    g.gem_cost = lambda name: 1.0 if name else 0.0
    g.families = lambda name: {name}
    g.resting = lambda: False

    def commit(index, names, group=None, resolve=True):
        names_seen.append(list(names))
        build.score = score_after

    def take_back(index, names, group, before, snap):
        names_seen.append(("back", list(names)))
        build.score = before

    g.commit, g.take_back = commit, take_back
    return g


def test_a_pair_that_gains_stays_in_the_weakest_slots():
    seen: list = []
    g = _gems(12.0, seen)
    names = ["Mace Strike", "Concentrated Area", "Deadly Resolve"]
    kept = g.pair_round(1, names, None, replaceable=[2, 3], free=0, candidates=["Poison III", "Bleed III"],
                        scores={"Poison III": 9.9, "Bleed III": 9.9})
    assert kept and sorted(seen[0][1:]) == ["Bleed III", "Poison III"]  # (the two weakest slots, 3 then 2)
    assert g.pair_tally["kept"] == 1 and g.pair_tally["last"]["pair"] == ["Poison III", "Bleed III"]


def test_a_pair_goes_into_free_sockets_first_and_back_out_when_it_gains_nothing():
    seen: list = []
    g = _gems(10.0, seen)
    names = ["Mace Strike", "Concentrated Area"]
    kept = g.pair_round(1, names, None, replaceable=[2], free=3, candidates=["Poison III", "Bleed III"], scores={})
    assert not kept
    assert seen[0] == ["Mace Strike", "Concentrated Area", "Poison III", "Bleed III"]
    assert seen[1] == ("back", names)


def test_no_pair_without_room_or_partners():
    seen: list = []
    g = _gems(12.0, seen)
    assert not g.pair_round(1, ["Mace Strike", "Poison III"], None, replaceable=[], free=0,
                            candidates=["Bleed III"], scores={})  # (no room for two)
    assert not g.pair_round(1, ["Mace Strike"], None, replaceable=[], free=5, candidates=["Concentrated Area"], scores={})
    assert seen == []


def test_the_switch_is_off_by_default():
    import os

    assert gems.PAIR_SEED is (os.environ.get("POE2_SEARCH_PAIR_SEED", "0") == "1")
