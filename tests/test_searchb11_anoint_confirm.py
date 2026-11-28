"""SEARCHB11 (the manager 27 Nov 08:30, a correctness fix, default ON): Gear.anointed confirms its picks with the score a
commit gets (Gear.confirmed), not the item what-if alone. On 2b75e's delivered build both what-if paths read Marked for
Sickness x1.100 where the full score gives x1.000 (POE2T8491 / 8498). Pure: no PoB."""
from types import SimpleNamespace

from builder.search import gear
from builder.search.context import ItemOption

AMULET = ItemOption(name="Amulet", base="Stellar Amulet", type="Amulet", sub_type=None, raw="Rarity: RARE\nAmulet\nStellar Amulet",
                    unique=False, price=1.0, confidence="high", level=80)
NOTABLES = ["Marked for Sickness", "Lasting Trauma", "Wasting"]


def fake(what_if: dict, full: dict, base=10.0):
    """what_if / full: notable -> score with it (the item what-if / the committed score); none: `base`."""
    def score_of(raw, table):
        names = [n for n in NOTABLES if n in raw]
        return table[names[-1]] if names else base

    confirmed_calls = []

    def confirmed(slot, versions):
        confirmed_calls.append([tuple(v.anoints) for v in versions])
        return [score_of(v.raw, full) for v in versions]

    build = SimpleNamespace(equipped={}, item_deltas=lambda cases: [(score_of(c["raw"], what_if), {}) for c in cases])
    g = SimpleNamespace(build=build, lam=0.0, anoint_recipes=lambda: {n: (i, None) for i, n in enumerate(NOTABLES)},
                        anoint_screen=lambda: list(NOTABLES), anoint_cost=lambda n: 0.0, left_for=lambda slot: 1e9,
                        confirmed=confirmed, confirm_rows=[])
    return g, confirmed_calls


def test_a_mark_notable_loses_to_a_real_gain(monkeypatch):
    monkeypatch.delenv(gear.SWITCH_ANOINT_CONFIRM, raising=False)  # (ON by default)
    g, calls = fake(what_if={"Marked for Sickness": 11.1, "Lasting Trauma": 11.0, "Wasting": 10.8},
                    full={"Marked for Sickness": 10.0, "Lasting Trauma": 11.0, "Wasting": 10.8})
    out = gear.Gear.anointed(g, "Amulet", AMULET, deadline=float("inf"))
    assert out.anoints == ("Lasting Trauma",)
    assert calls == [[(), ("Marked for Sickness",), ("Lasting Trauma",), ("Wasting",)]]  # (base + the top 3 by what-if)
    assert g.confirm_rows[0]["picked"] == "Lasting Trauma" and g.confirm_rows[0]["tried"]["Marked for Sickness"] == 10.0


def test_switched_off_the_what_if_pick_stands(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_ANOINT_CONFIRM, "0")
    g, calls = fake(what_if={"Marked for Sickness": 11.1, "Lasting Trauma": 11.0, "Wasting": 10.8},
                    full={"Marked for Sickness": 10.0, "Lasting Trauma": 11.0, "Wasting": 10.8})
    assert gear.Gear.anointed(g, "Amulet", AMULET, deadline=float("inf")).anoints == ("Marked for Sickness",)
    assert not calls


def test_nothing_confirmed_no_anoint(monkeypatch):
    monkeypatch.delenv(gear.SWITCH_ANOINT_CONFIRM, raising=False)
    g, _ = fake(what_if={"Marked for Sickness": 11.1, "Lasting Trauma": 11.0, "Wasting": 10.8},
                full={"Marked for Sickness": 10.0, "Lasting Trauma": 10.0, "Wasting": 10.0})
    out = gear.Gear.anointed(g, "Amulet", AMULET, deadline=float("inf"))
    assert out is AMULET and g.confirm_rows[0]["picked"] is None


def test_only_candidates_the_what_if_ranks_above_the_base_are_tried(monkeypatch):
    monkeypatch.delenv(gear.SWITCH_ANOINT_CONFIRM, raising=False)
    g, calls = fake(what_if={"Marked for Sickness": 11.1, "Lasting Trauma": 9.0, "Wasting": 9.5},
                    full={"Marked for Sickness": 10.0, "Lasting Trauma": 12.0, "Wasting": 12.0})
    assert gear.Gear.anointed(g, "Amulet", AMULET, deadline=float("inf")) is AMULET
    assert calls == [[(), ("Marked for Sickness",)]]


def test_confirmed_scores_each_commit_and_puts_everything_back():
    log = []

    class Build:
        def __init__(self):
            self.equipped = {"Amulet": "old amulet", "Ring 1": "ring with filler"}
            self.score = 1.0

        def equip(self, slot, option):
            log.append(("equip", slot, option))
            self.equipped[slot] = option

    build = Build()
    scores = iter([5.0, 7.0, 1.0])

    def put(slot, option):
        build.equip(slot, option)
        build.equipped["Ring 1"] = "ring, filler evicted"  # (put can evict fillers elsewhere: evict_fillers)

    def settle():
        build.score = next(scores)

    g = SimpleNamespace(build=build, put=put, settle=settle, reweigh=lambda: log.append(("reweigh",)),
                        adjusted=lambda score, option: score - option.price)
    versions = [SimpleNamespace(price=1.0), SimpleNamespace(price=2.0)]
    assert gear.Gear.confirmed(g, "Amulet", versions) == [4.0, 5.0]
    assert build.equipped == {"Amulet": "old amulet", "Ring 1": "ring with filler"}
    assert log.count(("reweigh",)) == 3  # (each version, and the restore)


def test_the_polish_confirms_with_its_reweigh_and_clears_it_after(monkeypatch):
    """Inside the polish Gear.confirmed reweighs after each put (put + settle + reweigh = a fresh fair scoring, POE2T8501:
    Marked for Sickness x1.000 both ways); outside it (gear_round) reweigh is None: a commit there scores put + settle."""
    seen = []
    g = SimpleNamespace(reweigh=None)

    def fake_polish(self, deadline, reweigh, build, rows):
        seen.append(self.reweigh)
        raise RuntimeError("stop")  # (the reweigh is cleared even when the polish fails)

    monkeypatch.setattr(gear.Gear, "_polish", fake_polish)
    g.build, g.slots = SimpleNamespace(), []
    marker = lambda: None
    try:
        gear.Gear.polish(g, 0.0, reweigh=marker)
    except RuntimeError:
        pass
    assert seen == [marker]
    assert g.reweigh is None


def test_the_polish_puts_back_the_searchs_own_reweigh(monkeypatch):
    """(SEARCHB12) With the search's reweigh on the gear (inner.py: gear.reweigh = weigh_uptimes, SEARCH45) the polish
    uses its own while it runs and puts the search's back after, so the gear round keeps confirming exactly."""
    seen = []
    search_reweigh, polish_reweigh = (lambda: None), (lambda: None)
    g = SimpleNamespace(reweigh=search_reweigh, build=SimpleNamespace(), slots=[])
    monkeypatch.setattr(gear.Gear, "_polish", lambda self, deadline, reweigh, build, rows: seen.append(self.reweigh) or [])
    gear.Gear.polish(g, 0.0, reweigh=polish_reweigh)
    assert seen == [polish_reweigh] and g.reweigh is search_reweigh
    gear.Gear.polish(g, 0.0)  # (no reweigh given: the search's stays in use)
    assert seen[-1] is search_reweigh and g.reweigh is search_reweigh
