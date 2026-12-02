"""GEM59: an item-granted skill a saved build holds twice is one skill (AUDIT51 A51-20), and a support's line reaches the
socket group it sits in, not every copy of the skill (AUDIT50 A50-35)."""
from types import SimpleNamespace

from builder.search import assumptions, models
from builder.search.models import Skill


def group(index, gems, item=False, full=False, enabled=True):
    return {"index": index, "fromItem": item, "fullDPS": full, "enabled": enabled,
            "gems": [{"name": n, "skillId": i, "support": sup, "enabled": True} for n, i, sup in gems]}


BOLTS, SUPPORT = ("Coiling Bolts", "CoilingBoltsPlayer", False), ("Chaos Mastery", "S", True)


def test_a_granted_skill_written_twice_is_one_skill():
    # PoB gave the item's copy the slot's supports too (28bf2e8c50, POE2T1280): the item's copy is kept
    groups = [group(1, [BOLTS, SUPPORT], item=True, full=True), group(2, [BOLTS, SUPPORT], full=True)]
    assert assumptions.granted_twins(groups, set(), 1) == [(2, 1)]
    # the item's copy bare: the written one, with its supports, is kept
    bare = [group(1, [BOLTS], item=True, full=True), group(2, [BOLTS, SUPPORT], full=True)]
    assert assumptions.granted_twins(bare, set(), 1) == [(1, 2)]
    # a socketable gem is a second skill of the player's, not a twin
    assert assumptions.granted_twins(bare, {"CoilingBoltsPlayer"}, 1) == []
    # neither main nor in Full DPS: left alone
    assert assumptions.granted_twins([group(1, [BOLTS], item=True), group(2, [BOLTS, SUPPORT])], set(), 3) == []
    # another granted effect of the same name is another skill (Lightning Bolt: the gem's and Choir of the Storm's)
    other = [group(1, [("Lightning Bolt", "UniqueBreach", False)], item=True, full=True),
             group(2, [("Lightning Bolt", "LightningBoltPlayer", False), SUPPORT], full=True)]
    assert assumptions.granted_twins(other, set(), 1) == []
    # one written group takes one item group: a second item's skill stays
    two = [group(1, [BOLTS], item=True, full=True), group(3, [BOLTS], item=True, full=True),
           group(2, [BOLTS, SUPPORT], full=True)]
    assert assumptions.granted_twins(two, set(), 1) == [(1, 2)]


class FakeBuild:
    def __init__(self, groups, main):
        self.groups_, self.main, self.ctx = groups, main, SimpleNamespace(gems={})

    def call(self, method):
        return {"groups": self.groups_, "mainSocketGroup": self.main}

    def set_group(self, index, main=False, **kw):
        next(g for g in self.groups_ if g["index"] == index).update(kw)
        self.main = index if main else self.main


def test_the_fold_moves_the_main_and_the_full_dps_tick():
    build = FakeBuild([group(1, [BOLTS], item=True, full=True), group(2, [BOLTS, SUPPORT])], 1)
    assert len(assumptions.fold_granted_twins(build)) == 1
    assert build.main == 2 and build.groups_[1]["fullDPS"]
    assert build.groups_[0]["enabled"] is False and not build.groups_[0]["fullDPS"]
    assert assumptions.fold_granted_twins(build) == []


def test_a_supports_lines_reach_its_own_group_only():
    main = Skill("Comet", 1, spell=True)
    side = Skill("Comet", 2, spell=True, support_stats={models.TRICKSTER_STAT: -50})
    has = lambda s: models.TRICKSTER_STAT in s.support_stats  # noqa: E731
    mods = [models.raw_mod("DPS", "MORE", 50, "Comet")]
    assert models.copy_only(mods, [main, side], side, has)[0]["group"] == 2
    both = Skill("Comet", 1, spell=True, support_stats={models.TRICKSTER_STAT: -50})
    assert models.copy_only(mods, [both, side], side, has) == mods  # every copy has it: on the name, as before
    assert models.copy_only(mods, [side], side, has) == mods


def test_a_gem_stat_supports_line_goes_to_the_copy_that_has_it_only():
    from builder.ledger import gem_stat_entries

    def plain(e):
        r = e.raw
        return (r.get("support") and e.replace and e.pattern is not None and r.get("applies_to", "skill") == "skill"
                and not any(r.get(k) for k in ("to", "uptime", "share", "stat_sets", "additive", "sum", "share_stats")))
    stat = next(s for e in gem_stat_entries() if plain(e) for s in e.raw["support_stats"])
    has, bare = Skill("Comet", 1, support_stats={stat: 10}), Skill("Comet", 2)
    mods = [m for m in models.gem_stat_model([has, bare])[0] if m.get("skill") == "Comet"]
    assert mods and all(m["group"] == 1 for m in mods)
    same = [m for m in models.gem_stat_model([has, Skill("Comet", 2, support_stats={stat: 10})])[0] if m.get("skill") == "Comet"]
    assert len(same) == len(mods) and not any("group" in m for m in same)
    differ = [m for m in models.gem_stat_model([has, Skill("Comet", 2, support_stats={stat: 5})])[0] if m.get("skill") == "Comet"]
    assert {m["group"] for m in differ} == {1, 2}


def test_the_audit_judges_a_quality_stat_across_every_set():
    from builder.ledger import coverage
    reads = coverage.calc_reads()
    skill = {"sets": [{"label": "Melee", "stats": [{"stat": "q", "source": "quality"}, {"stat": "own", "source": "constant"}]},
                      {"label": "Projectile", "stats": {"1": {"stat": "q", "mapped": True, "names": ["Damage"]},
                                                        "2": {"stat": "own", "mapped": True, "names": ["Damage"]},
                                                        "3": {"stat": "x", "mapped": True, "names": []}}}]}
    assert coverage.read_in_sets(skill, reads) == {"q": ["Projectile"], "own": ["Projectile"]}
