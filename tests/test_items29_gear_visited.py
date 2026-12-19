"""ITEMS29 (SEARCHB34's ask, 18 Dec ~17:30): Gear.last_round_visited is the round's own visited set, exact whether the
round ends or is cut (coarse_fill.mark_gear_round reads it)."""
from types import SimpleNamespace


def _gear(seen):
    build = SimpleNamespace(locked_slots=set(), equipped={}, score=1.0, worse=lambda before: False)
    return SimpleNamespace(
        build=build, slots=["Weapon 1", "Helmet", "Gloves", "Boots", "Belt"], resume="Helmet",
        sync_flasks=lambda: None, charges=SimpleNamespace(charm_limit=0), shortlist={}, rares={}, rare_tried=set(),
        candidates=lambda slot: seen.append(slot) or [], build_rare=lambda slot, deadline: None,
        deltas=lambda slot, raws: [], adjusted=lambda score, item: score,
        assumption_trials=lambda deadline: False, character_rune_round=lambda deadline: False,
        granted_meta_trials=lambda deadline: False, fill_granted=None, update_lambda=lambda: None,
        squire_gear_round=lambda *a, **k: False, _anoint_screen="kept")


def test_last_round_visited_holds_the_rounds_slots(monkeypatch):
    from builder import clock
    from builder.search.gear import Gear

    monkeypatch.setattr(clock, "now", lambda: 0.0)
    seen = []
    gear = _gear(seen)
    Gear.gear_round(gear, 100.0, True, ["Gloves", "Belt"])
    assert gear.last_round_visited == {"Gloves", "Belt"}
    Gear.gear_round(gear, 100.0, True)
    assert gear.last_round_visited == {"Helmet", "Gloves", "Boots", "Belt", "Weapon 1"}


def test_a_cut_round_keeps_what_it_reached(monkeypatch):
    from builder import clock
    from builder.search.gear import Gear

    monkeypatch.setattr(clock, "now", lambda: 0.0)
    seen = []
    gear = _gear(seen)

    def cut(slot):
        seen.append(slot)
        if slot == "Gloves":
            raise KeyboardInterrupt  # (a stop inside a slot)
        return []

    gear.candidates = cut
    try:
        Gear.gear_round(gear, 100.0, True)
    except KeyboardInterrupt:
        pass
    assert {"Helmet", "Gloves"} <= gear.last_round_visited <= {"Helmet", "Gloves"}
