"""ROLES10: a granted-meta trial that ties keeps the variant that costs no button (AUDIT106 A67-469), and the unfed-meta
notes roll back with a trial's restore (FIX186D's side bug). Pure: stand-in builds, no PoB."""
from types import SimpleNamespace

from builder.search import gear as gear_module
from builder.search.context import ItemOption
from builder.search.gear import Gear
from builder.search.inner import Search
from builder.search.state import SETTLE_NOISE


def _amulet(meta: str) -> ItemOption:
    return ItemOption(name=f"Rare {meta}", base="Lament Amulet", type="Amulet", sub_type=None,
                      raw=f"Rarity: RARE\nLament Amulet\nGrants Skill: {meta}", unique=True, price=0.0,
                      confidence="found", level=1)


class _Build:
    """A stand-in build: a score each put sets, snapshots of the equipped items and the score, a button per Invocation."""

    def __init__(self, scores: dict[str, float]):
        self.scores, self.score, self.equipped, self.locked_slots = scores, 0.0, {}, set()

    def snapshot(self):
        return dict(self.equipped), self.score

    def restore(self, snap):
        self.equipped, self.score = dict(snap[0]), snap[1]


def _gear(monkeypatch, scores: dict[str, float]) -> Gear:
    monkeypatch.setattr(gear_module, "VARIANT_META_TRIALS", False)
    gear = Gear.__new__(Gear)
    gear.build = build = _Build(scores)
    gear.slots = {"Amulet": None}
    gear.variant_failed = {}
    options = [_amulet(m) for m in scores]
    gear.candidates = lambda slot: options
    gear.options = lambda slot: []
    gear.settle = lambda: None
    gear.fill_granted = lambda deadline: False

    def put(slot, option):
        build.equipped[slot] = option
        build.score = build.scores[option.raw.rsplit(": ", 1)[1]]

    gear.put = put
    gear.buttons = lambda: ["Spark"] + [o.raw.rsplit(": ", 1)[1] for o in build.equipped.values()
                                        if "Invocation" in o.raw]
    return gear


def test_a_tied_granted_meta_that_costs_no_button_replaces_one_that_does(monkeypatch):
    """A67-469 (t186's empty Amulet, POE2T34221): every Lament variant reads 0 Energy, so the rares tie on their own
    lines; Barrier Invocation (an Invocation: a button) was tried first and kept, Cast on Minion Death (triggered: none)
    tied and was dropped. On a tie the one with fewer buttons is kept."""
    # (POE2T34240 on real PoB: Cast on Minion Death's rare read 0.00017 under Barrier's, inside the settle's noise)
    gear = _gear(monkeypatch, {"Barrier Invocation": 17.0, "Cast on Minion Death": 17.0 - 0.00017})
    assert gear.granted_meta_trials(float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Cast on Minion Death"
    assert gear.buttons() == ["Spark"]


def test_a_button_free_meta_that_scores_lower_is_not_kept_for_the_button(monkeypatch):
    gear = _gear(monkeypatch, {"Barrier Invocation": 17.0, "Cast on Minion Death": 17.0 - 2 * SETTLE_NOISE})
    assert gear.granted_meta_trials(float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Barrier Invocation"


def test_a_tie_with_the_same_buttons_keeps_the_first(monkeypatch):
    gear = _gear(monkeypatch, {"Cast on Minion Death": 17.0, "Cast on Critical": 17.0})
    gear.granted_meta_trials(float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Cast on Minion Death"


def test_without_the_buttons_hook_a_tie_keeps_the_first(monkeypatch):
    gear = _gear(monkeypatch, {"Barrier Invocation": 17.0, "Cast on Minion Death": 17.0})
    gear.buttons = None
    gear.granted_meta_trials(float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Barrier Invocation"


def _search_state(unfed: dict) -> SimpleNamespace:
    search = SimpleNamespace(SCORING_FIELDS=(), ASSUMPTION_FIELDS=(), BUILD_FIELDS=(),
                             build=SimpleNamespace(objective=SimpleNamespace()), assumptions=SimpleNamespace(),
                             conditions=SimpleNamespace(uptimes={}, found_uptimes=None), uptime_cache={},
                             uptime_floor={}, uptime_rows=[], play_notes=[], press_rows={}, upkeep_rows={},
                             gear=SimpleNamespace(charges=None), gems=SimpleNamespace(unfed_metas=unfed))
    return search


def test_the_unfed_meta_notes_roll_back_with_a_restore():
    """FIX186D (POE2T34221): a variant trial seeded Snap in Elemental Invocation's group (gems.unfed_metas), the trial
    lost and the build was restored, but the note still named Elemental Invocation beside the kept Barrier Invocation.
    The unfed rows are part of the scoring state a snapshot saves and a restore puts back."""
    kept = {3: {"meta": "Barrier Invocation", "spell": "Snap", "energy": "0 Energy Shield lost"}}
    search = _search_state(kept)
    saved = Search._scoring_state(search)
    search.gems.unfed_metas = {3: {"meta": "Elemental Invocation", "spell": "Snap", "energy": "0 shocks"}}
    Search._put_scoring_state(search, saved)
    assert search.gems.unfed_metas == kept
    search.gems.unfed_metas[4] = {"meta": "x"}  # (a copy: a later trial's row doesn't reach the saved state)
    Search._put_scoring_state(search, saved)
    assert search.gems.unfed_metas == kept


def test_a_state_saved_without_unfed_rows_leaves_them_alone():
    search = _search_state({1: {"meta": "Cast on Charm Use"}})
    saved = Search._scoring_state(search)
    del saved["unfed_metas"]
    Search._put_scoring_state(search, saved)
    assert search.gems.unfed_metas == {1: {"meta": "Cast on Charm Use"}}


def test_a_button_meta_must_beat_a_kept_button_free_one_by_more_than_the_noise(monkeypatch):
    """POE2T34241 (real PoB): with the tie rule alone, Cast on Minion Death replaced Barrier Invocation and then Reaper's
    Invocation (a button) replaced it for +0.00017, inside the settle's noise. A trial that adds a press must beat the
    kept item by more than the noise."""
    gear = _gear(monkeypatch, {"Barrier Invocation": 17.0, "Cast on Minion Death": 17.0 - 0.00017,
                               "Reaper's Invocation": 17.0})
    gear.granted_meta_trials(float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Cast on Minion Death"
    gear = _gear(monkeypatch, {"Cast on Minion Death": 17.0, "Reaper's Invocation": 17.0 + 2 * SETTLE_NOISE})
    gear.granted_meta_trials(float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Reaper's Invocation"  # (a real gain still takes the button)


def test_an_unfed_note_whose_slot_now_holds_another_meta_is_dropped(monkeypatch):
    """POE2T34242 (real PoB): Barrier Invocation's amulet was kept with Snap seeded (unfed), then a tied Cast on Minion
    Death amulet replaced it (a kept trial: no restore) in the same group index, holding no spell. The note named
    Barrier Invocation holding Snap; the group now holds another meta, so no note. Same meta and spell: the note stays."""
    from builder.search import models
    from tests.test_roles1 import SeedStandIn

    monkeypatch.setattr(models, "energy_gain", lambda meta, stats, main, skill=None: (0.0, "0 Energy Shield lost"))
    g = SeedStandIn({"Snap": (10.0, {})})
    group = {"index": 4, "gems": [{"name": "Barrier Invocation", "support": False}]}
    assert g.seed_unfed_spell(group, ["Barrier Invocation"], [(9.0, "Snap")], 10.0) == "Snap"
    g.build.groups = lambda: [{"index": 4, "gems": [{"name": "Barrier Invocation"}, {"name": "Snap"}]}]
    assert any("Barrier Invocation: holds Snap" in n for n in g.role_notes())
    assert g.unfed_held() == ["Barrier Invocation"]
    g.build.groups = lambda: [{"index": 4, "gems": [{"name": "Cast on Minion Death"}]}]
    assert not any("Barrier Invocation" in n for n in g.role_notes())
    assert g.unfed_held() == []  # (the trace line (inner light supports) reads the kept state too)
    g.build.groups = lambda: []  # (the item and its group gone)
    assert not any("Barrier Invocation" in n for n in g.role_notes())


def _reverse(monkeypatch, kept_score: float, rare_score: float) -> Gear:
    gear = _gear(monkeypatch, {"Barrier Invocation": kept_score})
    plain = ItemOption(name="Rare Amulet", base="Gold Amulet", type="Amulet", sub_type=None,
                       raw="Rarity: RARE\nGold Amulet", unique=False, price=0.0, confidence="found", level=1)
    gear.put("Amulet", _amulet("Barrier Invocation"))
    gear.build.scores["plain"] = rare_score
    real_put = gear.put

    def put(slot, option):
        if option is plain:
            gear.build.equipped[slot] = option
            gear.build.score = rare_score
        else:
            real_put(slot, option)

    gear.put = put
    gear.build_rare = lambda slot, deadline, **k: plain
    gear.fit_requirements = gear.refill_main = None
    return gear


def test_the_reverse_trial_takes_a_button_meta_off_on_a_tie(monkeypatch):
    """The manager 19 Dec 05:36 (1): the reverse trial (the meta item off for a plain rare) keeps the forward trials'
    button rule: a plain rare within the settle's noise that takes the Invocation's press away is kept."""
    gear = _reverse(monkeypatch, 17.0, 17.0 - 0.00017)
    assert gear.reverse_meta_trial("Amulet", float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Amulet" and gear.buttons() == ["Spark"]
    gear = _reverse(monkeypatch, 17.0, 17.0 - 2 * SETTLE_NOISE)  # (lower by more than the noise: the meta stays)
    assert not gear.reverse_meta_trial("Amulet", float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Barrier Invocation"
