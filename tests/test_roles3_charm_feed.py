"""ROLES3 row 2: charm_feed (charms that fire, for Cast on Charm Use's spell), on stand-ins."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, charm_feed, flasks, wildwood10
from builder.search.gear import OWNED

SLOTS = ["Charm 1", "Charm 2"]


class Objective:
    def deficits(self, stats):
        return []

    def _weight(self, deficits):
        return 0.0


class Build:
    def __init__(self):
        self.equipped = {"Charm 1": SimpleNamespace(name="Ruby Charm", raw="ruby", base="Ruby", price=0.0),
                         "Charm 2": SimpleNamespace(name="Topaz Charm", raw="topaz", base="Topaz", price=0.0)}
        self.locked_slots = set()
        self.groups_ = [{"index": 3, "enabled": True, "fromItem": True, "fullDPS": False,
                         "gems": [{"name": "Cast on Charm Use", "support": False},
                                  {"name": "Dominate", "support": False},
                                  {"name": "Heightened Curse", "support": True}]}]
        self.score, self.stats, self.objective, self.trigger_rates = 10.0, {}, Objective(), {}

    def groups(self):
        return self.groups_

    def spent(self):
        return 0.0

    def snapshot(self):
        import copy
        return copy.deepcopy((self.equipped, self.groups_, self.score, self.trigger_rates))

    def restore(self, snap):
        import copy
        self.equipped, self.groups_, self.score, self.trigger_rates = copy.deepcopy(snap)


CHARGES = {"stun": 0.2, "freeze": 0.1}  # (a charm's own charges a second spent against the boss; else 0)
SPELL_GAIN = {"stun": 1.0, "freeze": 0.4}  # (the score each gives once the meta's spell is chosen again)


class Gear:
    def __init__(self, build, pool):
        self.build, self.pool, self.slots = build, pool, {s: None for s in SLOTS}
        self.charges = SimpleNamespace(charm_limit=2)
        self.reweigh = None
        self.put_log = []

    def candidates(self, slot):
        return list(self.pool)

    def allowed(self, slot, option):
        return True

    def flask_info(self, raws):
        return [{"kind": "Charm"} for _ in raws]

    def deltas(self, slot, raws):
        return [(self.build.score + (0.01 if slot == "Charm 2" else 0.0), {}) for _ in raws]

    def adjusted(self, score, option):
        return score

    def put(self, slot, option):
        self.put_log.append((slot, option.name))
        self.build.equipped[slot] = option

    def settle(self):
        pass


class Gems:
    def __init__(self, build, worse=False):
        self.build, self.unfed_metas, self.worse = build, {3: {"meta": "Cast on Charm Use"}}, worse

    def set_meta_gems(self, group, names, at=None, spell=None):
        group["gems"] = [{"name": n, "support": n != "Cast on Charm Use" and n != "Lightning Warp"
                          and n != "Dominate"} for n in names]

    def granted_meta_round(self, deadline, fill=True, only=None):
        assert only == {3} and not fill
        raw = {o.raw for o in self.build.equipped.values()}
        fed = [k for k in CHARGES if k in raw]
        group = self.build.groups_[0]
        group["gems"].insert(1, {"name": "Lightning Warp", "support": False})
        self.build.trigger_rates = {"Lightning Warp": 0.3 if fed else 0.0}
        self.build.score += (-0.5 if self.worse else max((SPELL_GAIN[k] for k in fed), default=0.0))
        return True


@pytest.fixture
def stubs(monkeypatch):
    monkeypatch.setattr(flasks, "CHARM_SLOTS", SLOTS)
    monkeypatch.setattr(wildwood10, "charm_slots", lambda build, limit: limit)
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, build: SimpleNamespace()))
    monkeypatch.setattr(flasks, "charm_charges_used",
                        lambda charms, gain: (sum(CHARGES.get(raw, 0.0) for _, raw in charms), "its trigger fires"))
    monkeypatch.setattr(assumptions, "charm_stats", lambda build: {
        "_charm_charges": sum(CHARGES.get(o.raw, 0.0) for o in build.equipped.values() if o is not None)})
    monkeypatch.delenv("POE2_CHARM_FEED", raising=False)

    def make(pool, worse=False, request=None):
        build = Build()
        search = SimpleNamespace(build=build, gear=Gear(build, pool), gems=Gems(build, worse),
                                 ctx=SimpleNamespace(request=request or SimpleNamespace(require=SimpleNamespace(uniques=[])),
                                                     budget=10.0))
        return search
    return make


def opt(name, raw, base):
    return SimpleNamespace(name=name, raw=raw, base=base, price=0.0)


def test_a_firing_charm_is_kept_with_the_spell_chosen_again(stubs):
    search = stubs([opt("Stun Charm", "stun", "Stun"), opt("Freeze Charm", "freeze", "Freeze"),
                    opt("Dud Charm", "dud", "Dud")])
    rows = charm_feed.charm_feed_round(search, deadline=1e18)
    kept = [r for r in rows if r["kept"]]
    assert len(kept) == 1 and kept[0]["charm"] == "Stun Charm" and kept[0]["slot"] == "Charm 2"
    assert search.build.equipped["Charm 2"].name == "Stun Charm" and search.build.score == pytest.approx(11.0)
    assert ("Lightning Warp", 0.3) in kept[0]["spells"]
    assert 3 not in search.gems.unfed_metas  # (fed now: no "triggers 0 times" note)
    assert all(name != "Dud Charm" for _, name in search.gear.put_log)  # (a charm that never fires is never tried)
    notes = charm_feed.feed_notes(rows)
    assert any("put in Charm 2" in n and "without it" in n for n in notes)


def test_nothing_kept_when_the_score_falls(stubs):
    search = stubs([opt("Stun Charm", "stun", "Stun")], worse=True)
    rows = charm_feed.charm_feed_round(search, deadline=1e18)
    assert rows and not any(r["kept"] for r in rows)
    assert search.build.equipped["Charm 2"].name == "Topaz Charm" and search.build.score == 10.0
    assert search.gems.unfed_metas == {3: {"meta": "Cast on Charm Use"}}


def test_locked_owned_and_required_slots_untouched(stubs):
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    search.build.locked_slots = {"Charm 1"}
    search.build.equipped["Charm 2"].confidence = OWNED
    rows = charm_feed.charm_feed_round(search, deadline=1e18)
    assert search.gear.put_log == []
    # (ROLES5: none tried, said, with the charms that would fire there: THE USER's run1 left no trace)
    assert len(rows) == 1 and not rows[0].get("charm") and "Charm 1, Charm 2" in rows[0]["why"]
    assert "Stun Charm (0.200 charges a second" in rows[0]["why"]
    assert any("triggers 0 times" in n for n in charm_feed.feed_notes(rows))
    req = SimpleNamespace(require=SimpleNamespace(uniques=["Topaz Charm", "Ruby Charm"]))
    search = stubs([opt("Stun Charm", "stun", "Stun")], request=req)
    rows = charm_feed.charm_feed_round(search, deadline=1e18)
    assert search.gear.put_log == [] and not any(r.get("charm") for r in rows) and rows[0]["why"]


def test_skipped_when_already_fed_or_switched_off(stubs, monkeypatch):
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    search.build.equipped["Charm 1"] = opt("Freeze Charm", "freeze", "Freeze")
    rows = charm_feed.charm_feed_round(search, deadline=1e18)
    assert search.gear.put_log == [] and "already spend 0.100" in rows[0]["why"]
    assert not any("triggers 0 times" in n for n in charm_feed.feed_notes(rows))  # (ROLES5: fed, not 0)
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    monkeypatch.setenv("POE2_CHARM_FEED", "0")
    assert charm_feed.charm_feed_round(search, deadline=1e18) == [] and search.gear.put_log == []


def test_no_cast_on_charm_use_no_round(stubs):
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    search.build.groups_[0]["gems"][0]["name"] = "Cast on Block"
    assert charm_feed.charm_feed_round(search, deadline=1e18) == [] and search.gear.put_log == []


def test_no_firing_candidate_says_so(stubs):
    search = stubs([opt("Dud Charm", "dud", "Dud")])
    rows = charm_feed.charm_feed_round(search, deadline=1e18)
    assert rows and not rows[0]["kept"] and "fires against" in rows[0]["why"]
    assert any("triggers 0 times" in n for n in charm_feed.feed_notes(rows))


def test_a_round_out_of_time_says_so(stubs):
    """(ROLES5) the deadline already past: no try, and the row says the time ran out, not that no charm fires."""
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    rows = charm_feed.charm_feed_round(search, deadline=-1.0)
    assert search.gear.put_log == [] and "time ran out" in rows[0]["why"]


def test_the_step_traces_a_round_that_tried_none(stubs, monkeypatch):
    from builder.search import inner

    search = stubs([opt("Stun Charm", "stun", "Stun")])
    search.build.locked_slots = {"Charm 1", "Charm 2"}
    trace = []
    inner.charm_feed_step(search, SimpleNamespace(clamp=lambda t: t), trace)
    assert trace and trace[0][0].startswith("charm feed (none tried: every charm slot")
