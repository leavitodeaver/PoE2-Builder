"""ROLES10: a granted-meta trial that ties keeps the variant that costs no button (AUDIT106 A67-469), and the unfed-meta
notes roll back with a trial's restore (FIX186D's side bug). Pure: stand-in builds, no PoB."""
from types import SimpleNamespace

from builder.search import gear as gear_module
from builder.search.context import ItemOption
from builder.search.gear import Gear
from builder.search.inner import Search
from builder.search.state import EPSILON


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
    gear = _gear(monkeypatch, {"Barrier Invocation": 17.0, "Cast on Minion Death": 17.0 + EPSILON / 2})
    assert gear.granted_meta_trials(float("inf"))
    assert gear.build.equipped["Amulet"].name == "Rare Cast on Minion Death"
    assert gear.buttons() == ["Spark"]


def test_a_button_free_meta_that_scores_lower_is_not_kept_for_the_button(monkeypatch):
    gear = _gear(monkeypatch, {"Barrier Invocation": 17.0, "Cast on Minion Death": 17.0 - 2 * EPSILON})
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
