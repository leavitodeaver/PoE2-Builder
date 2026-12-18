"""ROLES8 (18 Dec 2026): THE USER's charm request (17 Dec) and the manager's 18 Dec decision on protective charms."""


def _freeze(boss, monkeypatch=None, on=True):
    from builder.search import flasks

    if monkeypatch is not None:
        monkeypatch.setattr(flasks, "PROTECT_AT_INFLICTER", on)
    hit = {"enemySkillTime": 1.0, "EvadeChance": 0.0, "EffectiveBlockChance": 0.0, "ColdTakenHit": 3000.0,
           "FireTakenHit": 3000.0, "LightningTakenHit": 3000.0, "PhysicalTakenHit": 3000.0}
    data = {"ailmentThreshold": 4000, "life": 5000}
    return {r[0]: r[1:] for r in flasks.boss_ailments({**hit, "_boss": boss}, data)}


def test_a_protective_charm_trigger_reads_the_boss_that_inflicts_its_ailment_on_the_worst_case(monkeypatch):
    """The manager's 18 Dec decision: on the worst-case pinnacle a charm "Used when you become Frozen" (Thawing, and
    the other ailment charms) reads the real preset that inflicts the ailment most, every boss's own rate in the note;
    before (and with POE2_CHARM_PROTECT_INFLICTER=0) the lowest real boss's (AUDIT29 A29-1), where it never fired."""
    from builder.search import boss_hits, bosses, flasks

    on = _freeze(bosses.WORST, monkeypatch, True)
    off = _freeze(bosses.WORST, monkeypatch, False)
    hit = {"enemySkillTime": 1.0, "EvadeChance": 0.0, "EffectiveBlockChance": 0.0, "ColdTakenHit": 3000.0,
           "FireTakenHit": 3000.0, "LightningTakenHit": 3000.0, "PhysicalTakenHit": 3000.0,
           "_boss": bosses.WORST}
    for ailment in ("Freeze", "Ignite", "Shock"):
        rate, how = on[ailment]
        assert rate >= off[ailment][0]
        if rate > 0:
            assert "inflicts it most" in how and "per boss, a minute" in how
    assert on["Freeze"][0] > 0 and off["Freeze"][0] == 0.0  # (the lowest real boss deals no Cold: never fired before)
    # the headline is the highest real preset's own rate (each read as protect_read reads it)
    stats = {**hit, "AilmentThreshold": 4000.0, "Life": 5000.0}

    def one(read):
        read = {**read, "enemySkillTime": bosses.benefit_skill_time(read)}
        return boss_hits.ailment_rate(read, "Freeze", boss_hits.landing_hits(read))

    each = [one(s)[0] for _, s in boss_hits.real_readings(stats)]
    assert abs(on["Freeze"][0] - max(each)) < 1e-12
    assert flasks.protect_read(stats, one)[0] == max(each)


def test_a_named_boss_reads_its_own_rate_either_way(monkeypatch):
    from builder.search import bosses

    name = next(n for n in bosses.REAL)
    assert _freeze(name, monkeypatch, True) == _freeze(name, monkeypatch, False)


# ---- the charm-charge source offer (charm_feed.charge_source_round), on stand-ins ----
from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402

SOURCE_SLOTS = ["Helmet", "Gloves", "Amulet", "Belt", "Charm 1", "Charm 2"]


class _Objective:
    def deficits(self, stats):
        return []

    def _weight(self, deficits):
        return 0.0


class _Build:
    def __init__(self):
        o = lambda n, raw="": SimpleNamespace(name=n, raw=raw, base=n, price=0.0, confidence=None)  # noqa: E731
        self.equipped = {"Helmet": o("Plain Hood"), "Gloves": o("Plain Gloves"), "Amulet": o("Plain Amulet"),
                         "Belt": o("Bijouborne"), "Charm 1": o("Ruby Charm"), "Charm 2": o("Topaz Charm")}
        self.locked_slots = set()
        self.groups_ = [{"index": 3, "enabled": True, "gems": [{"name": "Cast on Charm Use"}, {"name": "Despair"}]}]
        self.score, self.stats, self.objective, self.trigger_rates = 10.0, {}, _Objective(), {"Despair": 0.027}

    def groups(self):
        return self.groups_

    def spent(self):
        return 0.0

    def refresh(self):
        return self.score

    def snapshot(self):
        import copy
        return copy.deepcopy((self.equipped, self.score, self.trigger_rates))

    def restore(self, snap):
        import copy
        self.equipped, self.score, self.trigger_rates = copy.deepcopy(snap)


def _charges(build):
    trial = getattr(build, "charm_charge_trial", 0.0) or 0.0
    item = sum(float(m.group(1)) for o in build.equipped.values() if o is not None
               for m in __import__("builder.search.charm_feed", fromlist=["x"]).SOURCE_PER_SECOND.finditer(o.raw))
    return trial + item


class _Gear:
    def __init__(self, build, pool):
        self.build, self.pool, self.slots = build, pool, {s: None for s in SOURCE_SLOTS}
        self.charges, self.reweigh, self.put_log = SimpleNamespace(charm_limit=2), None, []

    def candidates(self, slot):
        return list(self.pool.get(slot, []))

    def allowed(self, slot, option):
        return True

    def flask_info(self, raws):
        return [{"kind": "Charm"} for _ in raws]

    def put(self, slot, option):
        self.put_log.append((slot, option.name))
        self.build.equipped[slot] = option

    def sync_flasks(self):
        pass

    def settle(self):  # (the score and Cast on Charm Use's rate follow the charges the charms gain)
        c = _charges(self.build)
        self.build.score = 10.0 + 4.0 * c
        self.build.trigger_rates = {"Despair": 0.027 + c * 0.1}


@pytest.fixture
def sources(monkeypatch):
    from builder.search import charm_feed, flasks

    monkeypatch.setattr(flasks, "CHARM_SLOTS", ["Charm 1", "Charm 2"])
    monkeypatch.setattr(flasks.Charges, "of", classmethod(
        lambda cls, build: SimpleNamespace(charm=_charges(build), charm_limit=2)))
    monkeypatch.setattr(flasks, "uses_per_second", lambda info, gain, raw, pool: (gain.charm / 40 + 2 / 162, ""))
    monkeypatch.delenv("POE2_CHARGE_SOURCES", raising=False)

    def make(pool, required=("Bijouborne",)):
        build = _Build()
        req = SimpleNamespace(require=SimpleNamespace(uniques=list(required)))
        return SimpleNamespace(build=build, gear=_Gear(build, pool), gems=SimpleNamespace(),
                               ctx=SimpleNamespace(request=req, budget=10.0))
    return make, charm_feed


def test_each_charge_source_the_build_can_take_is_tried_and_the_build_restored(sources):
    make, charm_feed = sources
    elevore = SimpleNamespace(name="Elevore", raw="Charms gain 1 charge per Second", base="Hunter Hood", price=1.0,
                              confidence=None)
    search = make({"Helmet": [elevore, SimpleNamespace(name="Dud Hood", raw="x", base="y", price=0.0, confidence=None)]})
    rows = charm_feed.charge_source_round(search, deadline=1e18)
    tried = {r["source"]: r for r in rows if "with" in r}
    # the helmet: the whole unique put on; the others' lines at the top of their range; the required belt not tried
    assert tried["Elevore"]["kind"] == "item" and tried["Elevore"]["with"]["charges"] == 1.0
    assert tried["Elevore"]["with"]["score"] == pytest.approx(14.0) and tried["Elevore"]["kept"]
    assert tried["Vale Shelter (tree notable)"]["with"]["charges"] == pytest.approx(0.2)
    assert any("gloves essence" in s and tried[s]["with"]["charges"] == pytest.approx(0.27) for s in tried)
    assert any("amulet corruption" in s and tried[s]["with"]["charges"] == pytest.approx(0.17) for s in tried)
    assert not any("belt" in s.lower() for s in tried)
    assert any("belt" in r["source"].lower() and "your Belt is your own, required or locked" in r["why"] for r in rows)
    # with / without: the charms' uses and Cast on Charm Use's trigger rate
    assert tried["Elevore"]["without"]["spells"] == [("Despair", 0.027)]
    assert tried["Elevore"]["with"]["spells"] == [("Despair", pytest.approx(0.127))]
    assert tried["Elevore"]["with"]["uses"][0][1] > tried["Elevore"]["without"]["uses"][0][1]
    assert any("Gloves" in r["where"] and "carries a charm-charge line" in r["why"] for r in rows if "with" not in r)
    # the build as it was, no trial attribute left
    b = search.build
    assert b.equipped["Helmet"].name == "Plain Hood" and b.score == 10.0 and b.trigger_rates == {"Despair": 0.027}
    assert not hasattr(b, charm_feed.CHARM_CHARGE_TRIAL)
    notes = charm_feed.source_notes(rows)
    assert any(n.startswith("Charm charges: Elevore in Helmet") and "With it:" in n and "Without it:" in n
               and "Cast on Charm Use triggers Despair" in n for n in notes)
    assert any("Vale Shelter" in n and "what it displaces not priced: LOW" in n for n in notes)


def test_no_charm_worn_or_switched_off_no_round(sources, monkeypatch):
    make, charm_feed = sources
    search = make({})
    search.build.equipped["Charm 1"] = search.build.equipped["Charm 2"] = None
    assert charm_feed.charge_source_round(search, deadline=1e18) == []
    monkeypatch.setenv("POE2_CHARGE_SOURCES", "0")
    assert charm_feed.charge_source_round(make({}), deadline=1e18) == []


def test_charges_of_adds_the_trial_only_while_set():
    """flasks.Charges.of's last step: build.charm_charge_trial is added to the charms' charges a second."""
    import inspect

    from builder.search import flasks

    src = inspect.getsource(flasks.Charges.of)
    assert 'getattr(build, "charm_charge_trial", 0.0)' in src and "charm=gain.charm + float(trial)" in src
    assert 'getattr(build, "charm_free_trial", False) is True' in src and "charms_free=True" in src


def test_no_charges_line_is_tried_when_no_helmet_carries_it(sources):
    """POE2T33701: with no helmet candidate carrying "Charms use no Charges" (Elevore in 1.0), the line alone is tried
    through build.charm_free_trial; Charges.of reads it as charms_free (test_charges_of_adds_the_trial_only_while_set);
    the build restored."""
    make, charm_feed = sources
    search = make({})
    seen = []
    settle = search.gear.settle

    def settle_free():
        settle()
        if getattr(search.build, charm_feed.CHARM_FREE_TRIAL, False):
            seen.append(True)
            search.build.score += 5.0
    search.gear.settle = settle_free
    rows = charm_feed.charge_source_round(search, deadline=1e18)
    free = next(r for r in rows if r.get("value") == "Charms use no Charges")
    assert free["kind"] == "line" and free["kept"] and free["with"]["score"] == pytest.approx(15.0) and seen == [True]
    assert not hasattr(search.build, charm_feed.CHARM_FREE_TRIAL) and search.build.score == 10.0
    assert any("Elevore's 'Charms use no Charges' (helmet unique) (the line alone" in n
               for n in charm_feed.source_notes(rows))


def test_a_protective_charm_is_tried_with_the_best_source_in_place_of_the_least_used_charm(sources):
    """POE2T33702: a protective charm is up a few % without a charge source; the round tries the source that made the
    worn charms fire most TOGETHER with each protective charm that fires (one per base), in place of the worn charm used
    least; advice only, restored."""
    make, charm_feed = sources
    thaw = SimpleNamespace(name="Thawing Charm", raw="thaw", base="Thawing", price=0.0, confidence=None)
    douse = SimpleNamespace(name="Dousing Charm", raw="douse", base="Dousing", price=0.0, confidence=None)
    search = make({"Charm 1": [thaw, douse], "Charm 2": [thaw, douse]})
    settle = search.gear.settle

    def settle_protect():
        settle()
        search.build.score += sum(3.0 for o in search.build.equipped.values() if o is not None and o.raw == "thaw")
    search.gear.settle = settle_protect
    rows = charm_feed.charge_source_round(search, deadline=1e18)
    combos = [r for r in rows if r.get("kind") == "combo"]
    assert [r["source"].split(" + ")[1].split(" in ")[0] for r in combos] == ["Dousing Charm", "Thawing Charm"]
    thawing = next(r for r in combos if "Thawing" in r["source"])
    assert "gloves essence" in thawing["source"] and "in Charm 1 (in place of your Ruby Charm)" in thawing["source"]
    assert thawing["kept"] and thawing["with"]["score"] == pytest.approx(10.0 + 4 * 0.27 + 3.0)
    b = search.build
    assert b.equipped["Charm 1"].name == "Ruby Charm" and b.score == 10.0 and not hasattr(b, charm_feed.CHARM_CHARGE_TRIAL)
    assert any("a charge source and a protective charm together" in n for n in charm_feed.source_notes(rows))
