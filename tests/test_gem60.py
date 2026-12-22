"""GEM60: held notes from GEM59. R82-5 (RESEARCH82, HIGH): Controlled Hazard, Delayed Reaction and Rearm can't support Grim
Pillars (they allow only ActiveSkillType Hazard, which grim_pillars lacks and no support adds), so the search never offers
them there; R82-10's Kaom's Madness note is covered in test_gem37 / test_gem38."""

from __future__ import annotations

import faulthandler

import pytest

HAZARD_SUPPORTS = {"Controlled Hazard", "Delayed Reaction", "Rearm I", "Rearm II"}


@pytest.fixture(scope="module")
def engine():
    from builder import ROOT
    from builder.pob import codes
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    pob = PobEngine()
    code = (ROOT / "benchmarks" / "reference" / "2b75c.txt").read_text(encoding="utf-8").strip()
    pob.call("loadXml", xml=codes.decode(code))
    yield pob
    if enabled:
        faulthandler.enable()


def _candidates(engine, text: str, name: str) -> set[str]:
    engine.call("addSkillGroup", text=text)
    group = next(g for g in reversed(engine.call("groups")["groups"]) if any(x["name"] == name for x in g["gems"]))
    return set(engine.call("supportCandidates", group=group["index"])["names"])


def test_no_hazard_support_is_offered_to_grim_pillars(engine):
    """R82-5: the search's support shortlist is PoB's supportCandidates (calcLib.canGrantedEffectSupportActiveSkill over
    the group's skills; gems.Gems.candidates), and the bridge's earlyHazard reads only supports PoB applied. Grim Pillars
    (GrimPillarsPlayer: no Hazard type) gets none of the three; Spearfield (a Hazard) does, so the check can fail."""
    pillars = _candidates(engine, "Grim Pillars 20/0 1", "Grim Pillars")
    assert pillars and not (pillars & HAZARD_SUPPORTS)
    assert HAZARD_SUPPORTS & _candidates(engine, "Spearfield 20/0 1", "Spearfield") == HAZARD_SUPPORTS


def test_the_fold_never_merges_two_different_items_copies():
    """R83-4 (RESEARCH83, MEDIUM): two DIFFERENT items each granting a skill give two skills with their own supports;
    one item's granted group plus a hand-written copy is one skill (GEM59's fold, MEDIUM-HIGH). granted_twins pairs an
    item group only with a hand-written group, one to one, so two items' groups never fold into each other."""
    from builder.search import assumptions

    def group(index, gems, source=None, full=False):
        return {"index": index, "fromItem": source is not None, "source": source, "fullDPS": full, "enabled": True,
                "gems": [{"name": n, "skillId": i, "support": s, "enabled": True} for n, i, s in gems]}

    bolts, support = ("Coiling Bolts", "CoilingBoltsPlayer", False), ("Chaos Mastery", "S", True)
    ring_a, ring_b = "Item:32:Liminal Coil", "Item:40:Liminal Coil"
    # two items' groups, no hand-written copy: two skills, nothing folded
    assert assumptions.granted_twins([group(1, [bolts], ring_a, True), group(2, [bolts], ring_b, True)], set(), 1) == []
    # two items and two hand-written copies: one pair each, two skills left
    four = [group(1, [bolts], ring_a, True), group(2, [bolts], ring_b, True),
            group(3, [bolts, support], full=True), group(4, [bolts, support], full=True)]
    pairs = assumptions.granted_twins(four, set(), 1)
    assert len(pairs) == 2 and {off for off, _ in pairs} == {1, 2} and {kept for _, kept in pairs} == {3, 4}
    # one hand-written copy and two items: it folds into ONE item's group; the other item's skill stays
    three = [group(1, [bolts], ring_a, True), group(2, [bolts], ring_b, True), group(3, [bolts, support], full=True)]
    assert assumptions.granted_twins(three, set(), 1) == [(1, 3)]


def test_a_stat_set_its_own_model_gives_no_use_is_not_a_choice():
    """MECH128's finding (GEM60): a set whose set_shares share is 0 (models.stun_set_model's Shockwave with no Heavy Stun
    primer) is not a choice for the calculated skill; a note for another skill's sets, or a share above 0, isn't read."""
    from types import SimpleNamespace

    from builder.search import gems as gems_mod

    group = {"mainActiveSkill": 1, "skills": [{"name": "Boneshatter", "statSets": ["Initial Strike", "Shockwave"]},
                                               {"name": "Other", "statSets": ["Shockwave"]}]}
    owner = SimpleNamespace(assumptions=SimpleNamespace(active=[
        {"label": "Boneshatter: its Shockwave only on a Heavy Stun*", "set_shares": {"Initial Strike": 1.0, "Shockwave": 0.0}},
        {"label": "another skill's mix", "set_shares": {"Projectile": 0.0, "Explosion": 1.0}}]))
    never = gems_mod.Gems.never_sets(owner, group)
    assert never == {(1, "Shockwave")}  # (skill 2's own Shockwave is untouched; the Projectile note isn't this skill's)
    owner.assumptions.active[0]["set_shares"]["Shockwave"] = 0.2
    assert gems_mod.Gems.never_sets(owner, group) == set()
    assert gems_mod.NEVER_SETS is True


def test_a_set_whose_share_nobody_read_stays_a_choice():
    """(GEM61; SEARCH56 / SEARCH57's review of never_sets) only a share READ as 0 drops a set: a None share (unknown) keeps
    it a choice, and so does a set the note doesn't name."""
    from types import SimpleNamespace

    from builder.search import gems as gems_mod

    group = {"mainActiveSkill": 1, "skills": [{"name": "Boneshatter", "statSets": ["Initial Strike", "Shockwave"]}]}
    owner = SimpleNamespace(assumptions=SimpleNamespace(active=[
        {"label": "mix", "set_shares": {"Initial Strike": 1.0, "Shockwave": None}}]))
    assert gems_mod.Gems.never_sets(owner, group) == set()
    owner.assumptions.active[0]["set_shares"] = {"Initial Strike": 1.0}  # (the Shockwave not named: unknown)
    assert gems_mod.Gems.never_sets(owner, group) == set()
    owner.assumptions.active[0]["set_shares"] = {"Initial Strike": 1.0, "Shockwave": 0}
    assert gems_mod.Gems.never_sets(owner, group) == {(1, "Shockwave")}


def test_a_ferocious_roar_is_a_rage_source_for_furious_slams_enraged_part():
    """(GEM61; POE2T10813 / 10814) gated_set_share read Furious Slam's Rage from the build's line texts only, so a build
    whose Rage comes from a Ferocious Roar (models.roar_model: 2 Rage per enemy Power x 20 = 40 a roar, average Rage 25)
    read the Enraged share 0, and gems.NEVER_SETS then left the set out as a choice. The roar's gain now counts (Maximum
    Rage the game's 30 where PoB gives 0); a roar that triggers a socketed Warcry makes none."""
    from builder.search import models
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill

    class Stub:
        def call(self, name, **_):
            return {"Speed": 1.0, "MaximumRage": 0} if name == "stats" else {}

    a = Assumptions.__new__(Assumptions)
    a.build = Stub()
    slam = Skill("Furious Slam", 1, attack=True)
    roar = Skill(models.FEROCIOUS_ROAR, 2, cooldown=8.0, cast_time=0.5,
                 level_stats={"bear_warcry_gain_X_centirage_per_enemy_power": 200})
    assert a.gated_set_share("Furious Slam", [], set(), main=slam, skills=[slam])[0] == 0.0  # (no source: 0, as before)
    share, how = a.gated_set_share("Furious Slam", [], set(), main=slam, skills=[slam, roar], power=20)
    # (MECHR59: once a cast + cooldown, 1.0 line 854)
    assert share == pytest.approx(40 / 8.5 / (models.FURIOUS_RAGE_A_SLAM * 1.0)) and "Ferocious Roar" in how
    warcry = Skill("Infernal Cry", 2)  # (the roar triggers a socketed Warcry instead: no Rage of its own)
    assert a.gated_set_share("Furious Slam", [], set(), main=slam, skills=[slam, roar, warcry], power=20)[0] == 0.0


def test_furious_slams_enraged_share_reads_pobs_rage_regeneration_total():
    """(GEM61) Eternal Rage's regeneration is a per-level stat with no line (conditions' RAGE_REGEN_FIELD note): the gate
    read it 0. It now takes PoB's RageRegenRecovery first (conditions.rage_regen_total), and a "Regenerate N Rage per
    second" line isn't read again on top of it."""
    from builder.search import conditions
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill

    class Stub:
        def __init__(self, regen):
            self.regen = regen

        def call(self, name, **_):
            return ({"Speed": 1.0, "MaximumRage": 30, conditions.RAGE_REGEN_FIELD: self.regen} if name == "stats" else {})

    a = Assumptions.__new__(Assumptions)
    slam = Skill("Furious Slam", 1, attack=True)
    a.build = Stub(5.0)
    share, how = a.gated_set_share("Furious Slam", ["Regenerate 5 Rage per second"], set(), main=slam, skills=[slam])
    assert share == pytest.approx(0.5) and "PoB's total" in how  # (5/s over 10 a slam at 1 slam/s; the line not added)
    a.build = Stub(0.0)
    assert a.gated_set_share("Furious Slam", [], set(), main=slam, skills=[slam])[0] == 0.0


def test_rows_read_without_the_models_own_line_are_not_divided_again():
    """(GEM61) bridge setRates' `without` marks each row it read with the tagged lines left out (entry["without"]):
    unscale_own then takes nothing back out (the divide read Boneshatter's Shockwave at x0.52 under the boss's Armour,
    POE2T10812 / 10822); rows read with the line are still divided as before."""
    from builder.search import models

    line = [{"name": "Damage", "type": "MORE", "value": -50.0, "tag": "e"}]
    with_line = [{"label": "A", "TotalDPS": 10.0}, {"label": "B", "TotalDPS": 30.0}]
    assert models.unscale_own(with_line, line, "e") == {"A": 20.0, "B": 60.0}
    clean = [{"label": "A", "TotalDPS": 20.0, "without": ["e"]}, {"label": "B", "TotalDPS": 70.0, "without": ["e"]}]
    assert models.unscale_own(clean, line, "e") == {"A": 20.0, "B": 70.0}
    assert models.unscale_own([{"label": "A", "TotalDPS": 10.0, "without": ["other"]}], line, "e") == {"A": 20.0}


class _Rows:
    """A build whose activeSkills hold two copies of one name: a gem copy in group 2 (first) and the main's in group 9."""

    def __init__(self, rows, main_group):
        self.rows, self.ctx = rows, None
        self._main = {"index": main_group, "gems": [{"name": "Volatility"}, {"name": "Stoicism I"}]}

    def main_group(self):
        return self._main

    def groups(self):
        return [self._main]

    def call(self, method, **kw):
        if method == "stats":
            return {"Speed": 1.0}
        return {"skills": self.rows}


def test_the_mains_own_row_is_read_from_its_own_group_first():
    """d6269bcf's by-name list, GEM's side (A50-35): Volatility's, Stoicism's and a Limit's support stats are read from
    the MAIN group's copy (assumptions.main_row), not the first same-name row (a gem copy elsewhere)."""
    from types import SimpleNamespace

    from builder.search import assumptions, models
    from builder.search.models import Skill

    vol, stoic = models.VOLATILITY_SUPPORT_STAT, assumptions.STOICISM_STAT
    rows = [{"name": "Lightning Bolt", "group": 2, "supportStats": {vol: 10, stoic: 2, "base_limit_+": 1}},
            {"name": "Lightning Bolt", "group": 9, "supportStats": {vol: 25, stoic: 6, "base_limit_+": 3}}]
    main = Skill("Lightning Bolt", 9, spell=True)
    build = _Rows(rows, 9)
    assert assumptions.volatility_support(build, main) == 25
    _, notes = assumptions.stoicism(build, main, {"Attack"}, [])
    assert notes and notes[0]["basis"].startswith("6% more a second")
    owner = SimpleNamespace(build=SimpleNamespace(call=build.call, ctx=SimpleNamespace(gems={}, all_gems={})))
    limit = assumptions.Assumptions.stat_limit
    assert limit(owner, "Lightning Bolt", "x", 1.0, [], 9) == 4.0 and limit(owner, "Lightning Bolt", "x", 1.0, []) == 2.0
