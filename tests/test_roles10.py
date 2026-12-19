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


def test_bounty_is_tried_in_the_main_skill_when_the_fight_has_kills(monkeypatch):
    """The manager 19 Dec 05:36 (2): on a request with kills (a mapping request's packs) the Bounty support (the 1.0
    rework: charm charges on kill; Charm Bounty can't be had, context.GONE_GEMS) is TRIED in the main skill, in place of
    its least valuable support (a what-if removal of each; a required one never taken out), with with / without rows,
    and the build restored. A lone boss (no kills): not tried, 0 said."""
    import copy

    from builder.search import flasks
    from tests.test_roles8 import _Build, _Gear, _charges  # noqa: F401
    from builder.search import charm_feed, wildwood10

    monkeypatch.setattr(flasks, "CHARM_SLOTS", ["Charm 1", "Charm 2"])
    monkeypatch.setattr(wildwood10, "charm_slots", lambda build, limit: limit)
    monkeypatch.delenv("POE2_CHARGE_SOURCES", raising=False)
    kills = {"n": 0.5}

    def bounty(build):
        return any(g["name"] == "Bounty" for g in build.groups_[1]["gems"])

    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, build: SimpleNamespace(
        charm=_charges(build) + (0.6 if bounty(build) else 0.0), charm_limit=2, add_kills=kills["n"])))
    monkeypatch.setattr(flasks, "uses_per_second", lambda info, gain, raw, pool: (gain.charm / 40 + 2 / 162, ""))

    class Build(_Build):
        def __init__(self):
            super().__init__()
            self.groups_.append({"index": 1, "main": True, "enabled": True, "gems": [
                {"name": "Spark", "support": False, "level": 20, "quality": 0},
                {"name": "Controlled Destruction", "support": True, "level": 20, "quality": 0},
                {"name": "Deliberation", "support": True, "level": 20, "quality": 0},
                {"name": "Elemental Focus", "support": True, "level": 20, "quality": 0}]})

        def main_group(self):
            return self.groups_[1]

        def gem_deltas(self, cases, skip_ehp=True):  # (Deliberation's removal costs least)
            return [(self.score - (0.1 if self.groups_[1]["gems"][c["slot"] - 1]["name"] == "Deliberation" else 1.0),
                     {}) for c in cases]

        def set_group(self, index, gems):
            self.groups_[1]["gems"] = [{"support": g["name"] != "Spark", **g} for g in gems]

        def snapshot(self):
            return super().snapshot(), copy.deepcopy(self.groups_)

        def restore(self, snap):
            super().restore(snap[0])
            self.groups_ = copy.deepcopy(snap[1])

    class G(_Gear):
        def settle(self):
            super().settle()
            self.build.score += 4.0 * (0.6 if bounty(self.build) else 0.0)

    gems = SimpleNamespace(families=lambda n: {"Bounty"} if "Bounty" in n else {n},
                           candidates=lambda index, groups: ["Bounty", "Magnified Effect"],
                           usable_level=lambda n: 18, required_supports={"Elemental Focus"})

    def make():
        build = Build()
        req = SimpleNamespace(require=SimpleNamespace(uniques=["Bijouborne"]))
        return SimpleNamespace(build=build, gear=G(build, {}), gems=gems, ctx=SimpleNamespace(request=req, budget=10.0))

    search = make()
    rows = charm_feed.charge_source_round(search, deadline=1e18)
    row = next(r for r in rows if r.get("kind") == "support")
    assert row["source"] == "the Bounty support in Spark, in place of Deliberation" and row["where"] == "your main skill"
    assert row["kept"] and row["with"]["score"] > row["without"]["score"]
    assert "charges a second from kills" in row["value"]
    assert [g["name"] for g in search.build.groups_[1]["gems"]] == ["Spark", "Controlled Destruction", "Deliberation",
                                                                    "Elemental Focus"]  # (restored)
    notes = charm_feed.source_notes(rows)
    assert any("Bounty" in n for n in notes)
    # a lone boss: no kills, Bounty not tried, said why
    kills["n"] = 0.0
    rows = charm_feed.charge_source_round(make(), deadline=1e18)
    assert not any(r.get("kind") == "support" for r in rows)
    assert any("Bounty support" in r["source"] and "nothing else to kill" in r["why"] for r in rows)


def test_the_charm_charge_notes_read_plainly():
    """The manager 19 Dec 05:36 (4): a plain headline first (how many charges the charms gain now, why, what was tried,
    what came of it); game-file ids left out of the names shown; the verdict short."""
    from builder.search import charm_feed

    assert charm_feed.plain_source("a belt prefix, Amanamu's (AbyssModBeltAmanamuPrefixCharmsGainChargesPerSecond)") \
        == "a belt prefix, Amanamu's"
    assert charm_feed.plain_source("its own suffix (FlaskFillChargesPerMinute1-3)") == "its own suffix"
    for kept in ("Elevore's 'Charms use no Charges' (helmet unique)", "Vale Shelter (tree notable)"):
        assert charm_feed.plain_source(kept) == kept
    without = {"charges": 0.0, "score": 10.0, "uses": [], "spells": []}
    rows = [{"source": "a gloves essence suffix (HandWrapsEssenceGoldDropped1)", "where": "Gloves", "kind": "line",
             "value": "0.27", "range": (0.13, 0.27), "with": {**without, "charges": 0.27}, "without": without,
             "kept": False, "why": "the score not higher"}]
    notes = charm_feed.source_notes(rows)
    assert notes[0].startswith("Your charms gain no charges during this fight: a charm refills only when you kill")
    assert "None of them raises your score" in notes[0]
    assert "HandWraps" not in notes[1] and "it doesn't raise your score (no change)" in notes[1]
    rows[0].update(kept=True, **{"with": {**without, "charges": 0.27, "score": 11.0}})
    assert "Worth taking: a gloves essence suffix (+10.0%)" in charm_feed.source_notes(rows)[0]


def test_the_weakness_notes_say_what_is_weak_in_plain_words():
    """The manager 19 Dec 06:09 (1): what is weak, what is offered, why, what it needs; no weights, no "PoB's number"."""
    from builder.search import charm_feed

    assert charm_feed.weak_plain("Ignite", 0.0, 0.0, "Ailment Threshold", 1124) == (
        "nothing protects you from being Ignited: no chance to avoid it, and your Ailment Threshold (1,124) has "
        "nothing added to its base")
    assert "you can still be Stunned: 30% chance to avoid it" in charm_feed.weak_plain("Stun", 30, 0.2, "Stun Threshold", 900)
    state = {"score": 10.0, "uses": [("Thawing Charm", 0.02, 0.0)], "spells": []}
    rows = [{"weakness": "Freeze", "weight": 1.0, "how": "0% Freeze avoidance, ...",
             "plain": charm_feed.weak_plain("Freeze", 0, 0, "Ailment Threshold", 1124), "charm": "Thawing Charm",
             "slot": "Charm 3", "was": "Natural Ruby Charm", "source": "a gloves essence suffix (HandWrapsEssence1)",
             "with": state, "without": {**state, "uses": []}}]
    note = charm_feed.weakness_notes(rows)[0]
    assert note.startswith("Weakness: nothing protects you from being Frozen")
    assert "Offered: a Thawing Charm in Charm 3, in place of your Natural Ruby Charm." in note
    assert "It needs charges to fire: a gloves essence suffix would feed your charms" in note
    assert "the boss this build is scored against doesn't" in note
    assert "weight" not in note and "PoB's number" not in note and "HandWraps" not in note
