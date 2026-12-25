"""SYNERGY8 (THE USER, 11 Dec: "synergy was meant to find mechanics and tactics that could boost each other"): the
complement table's two SUM states (builder/search/complements.py): Immobilised (Frozen, Pinned, Heavy Stunned or
Electrocuted) and Elemental Ailments (Ignite, Chill, Freeze, Shock, Electrocute), read by game data. Pure: the game tables
and PoB's gems.json, no PoB engine."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.search import complements

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gems() -> dict[str, dict]:
    # (the gems the search reads, GameData's: on the 1.0 data its PoB export matches the 1.0 game tables; a bare glob
    # of data/pob-*/gems.json picked the 0.5 export beside the 1.0 tables)
    from builder.data import GameData
    if complements._tables() is None:
        pytest.skip("no extracted game tables in this checkout (data/)")
    try:
        found = GameData().gems
    except (FileNotFoundError, OSError):
        pytest.skip("no PoB export in this checkout (data/)")
    return {g["name"]: g for g in found if not g.get("legacy")}


def test_the_sum_states_are_listed_after_the_old_ones():
    names = complements.STATE_NAMES
    assert names[-2:] == ("Immobilised", "Elemental Ailments")
    assert names.index("Heavy Stun") == 0  # (model_order's state order: the old states keep their turns)


def test_a_per_ailment_support_reads_elemental_ailments_and_each_element_builds_them(gems):
    reads = complements.main_reads([gems.get("Elemental Armament III") or gems["Elemental Confluence"]])
    assert "Elemental Ailments" in reads
    for name in ("Ice Nova", "Fireball", "Spark"):
        assert "Elemental Ailments" in complements.builds(gems[name], set(reads)), name
    # (an explicit ailment stat outranks a plain elemental hit)
    assert complements.builds(gems["Fireball"], {"Elemental Ailments"})["Elemental Ailments"][0] == complements.EXPLICIT
    assert complements.builds(gems["Spark"], {"Elemental Ailments"})["Elemental Ailments"][0] == complements.GENERIC


def test_a_skill_that_cannot_inflict_elemental_ailments_builds_none(monkeypatch):
    # (1.0.0 line 1233: Elemental Conflux's "Cannot inflict Elemental Ailments"; the game's stat id)
    ids = {"X": frozenset({"cannot_inflict_elemental_ailments"}), "Y": frozenset()}
    monkeypatch.setattr(complements, "effect_stat_ids", lambda e: ids.get(e, frozenset()))
    gem = {"name": "a Lightning spell", "skillTypes": ["Spell", "Damage", "Lightning"]}
    assert "Elemental Ailments" not in complements.builds({**gem, "grantedEffectId": "X"}, {"Elemental Ailments"})
    assert "Elemental Ailments" in complements.builds({**gem, "grantedEffectId": "Y"}, {"Elemental Ailments"})


def test_immobilised_is_read_by_stat_and_by_a_build_line_and_built_by_its_four_parts(gems):
    assert "Immobilised" in complements.main_reads([gems.get("Leverage") or gems["Pin II"]])
    # (the Tactician's Siege Ballista aura: "25% more Damage against Immobilised Enemies", a build line)
    assert "Immobilised" in complements.main_reads([gems["Siege Ballista"]],
                                                   ["25% more Damage against Immobilised Enemies"])
    built = {name: complements.builds(gems[name], {"Immobilised"}).get("Immobilised") for name in
             ("Ice Nova", "Leap Slam", "Glacial Cascade")}
    assert built["Ice Nova"][0] == complements.EXPLICIT  # (its freeze multiplier)
    assert built["Leap Slam"][0] == complements.EXPLICIT  # (its stun multiplier)
    assert built["Glacial Cascade"][0] == complements.GENERIC  # (its Cold hits fill the Freeze bar)


def test_an_elemental_main_finds_the_ailment_builders_as_payoff_partners(gems):
    # the reverse direction: a main that BUILDS ailments finds a payoff that reads their count
    built = complements.main_builds([gems["Ice Nova"]])
    assert "Elemental Ailments" in built and "Immobilised" in built
    # (the 1.0 data renames them: Elemental Armament III -> Elemental Confluence; Pin II's crit vs Immobilised -> Leverage)
    # (the gem list and the game tables can come from different data generations; any gem that reads the state does)
    readers = {n: g for n, g in gems.items() if {"Elemental Ailments", "Immobilised"} & set(complements.payoff_reads(g))}
    payoffs = {r.name: set(r.states) for r in complements.payoff_relevance(readers, built)}
    found = set().union(*payoffs.values()) if payoffs else set()
    wanted = {s for s in ("Elemental Ailments", "Immobilised") if any(s in complements.payoff_reads(g) for g in readers.values())}
    assert "Elemental Ailments" in wanted and found == wanted


@pytest.mark.parametrize("text, state", [
    # (1.0.0 line 587: "Enemy" became "Target" in most skill text; the 1.0 preview Haemorrhage's own description)
    ("Three extended slashes; Bleeding targets are Ruptured; a gore explosion on Bleeding targets", "Bleed"),
    ("40% more Damage against Stunned Targets", "Heavy Stun"),
    ("20% more Damage against Burning Targets", "Ignite"),
    ("25% more Damage against Immobilised Targets", "Immobilised"),
    ("40% more Damage against Bleeding Enemies", "Bleed"),  # (0.5's wording still reads)
])
def test_the_text_reads_take_targets_as_well_as_enemies(text, state):
    assert state in complements.main_reads([{"name": "x", "description": text}])


def test_each_charge_kind_is_its_own_state_and_a_cannot_gain_stat_builds_none(gems):
    # (BUILDTEST7 F8a: Raise Zombie consumes Power Charges; an Endurance / Frenzy maker can't feed it)
    reads = complements.main_reads([gems["Raise Zombie"]])
    assert "Power Charges" in reads and "Corpse" in reads
    assert "Endurance Charges" not in reads and "Frenzy Charges" not in reads
    kinds = {"Power Charges", "Frenzy Charges", "Endurance Charges"}
    assert set(complements.builds(gems["Killing Palm"], kinds)) == {"Power Charges"}
    assert set(complements.builds(gems["Boneshatter"], kinds)) == {"Endurance Charges"}
    # (cannot_gain_power_charges_during_skill is a block, never a maker)
    assert not complements.builds(gems["Flicker Strike"], kinds)


def _starved_stub(monkeypatch, *, named="Raise Zombie", dps=1.3, short=0.9, gems_=("Raise Zombie",), others=(),
                  flow=None):
    from types import SimpleNamespace
    from builder.search import inner
    main = {"gems": [{"name": n} for n in gems_]}
    objective = SimpleNamespace(dps=lambda stats: dps, involved_short=lambda stats: short)
    build = SimpleNamespace(main_group=lambda: main, objective=objective, stats={}, evals=0, score=1.0,
                            _build_texts=lambda: [], groups=lambda: [main, {"gems": [{"name": n} for n in others]}],
                            charge_flow=flow or {})
    known = {"Raise Zombie": {"name": "Raise Zombie", "skillTypes": ["SkillConsumesPowerChargesOnUse"],
                              "description": "Consume a Corpse or Power Charge to create a short-lived Zombie."},
             "Fireball": {"name": "Fireball", "skillTypes": ["Spell", "Fire"], "description": "a ball of fire"},
             "Corpse Maker": {"name": "Corpse Maker", "skillTypes": ["Spell"], "description": "", "grantedEffectId": "maker"}}
    monkeypatch.setattr(complements, "effect_stat_ids",
                        lambda e: frozenset({"create_corpse_on_hit"}) if e == "maker" else frozenset())
    ctx = SimpleNamespace(request=SimpleNamespace(main_skill=named), any_gems=known)
    return SimpleNamespace(build=build, ctx=ctx), inner


def test_a_starved_named_main_reads_its_resources(monkeypatch):
    search, inner = _starved_stub(monkeypatch)
    assert set(inner.Search.starved_reads(search)) == {"Corpse", "Power Charges"}


FED = dict(short=0.0, others=("Corpse Maker",), flow={"Power": (0.4, "Killing Palm")})


@pytest.mark.parametrize("change", [dict(named=None), FED, dict(gems_=("Fireball",))])
def test_not_starved_without_a_named_main_or_when_involved_and_fed_or_reading_no_resource(monkeypatch, change):
    search, inner = _starved_stub(monkeypatch, **change)
    assert inner.Search.starved_reads(search) == {}


def test_an_involved_main_is_still_starved_of_a_resource_nothing_in_the_build_makes(monkeypatch):
    # (probe POE2T20402, bt7: 1.27 DPS, the involvement floor met, Raise Zombie with no corpse and no Power Charge)
    search, inner = _starved_stub(monkeypatch, short=0.0)
    assert set(inner.Search.starved_reads(search)) == {"Corpse", "Power Charges"}
    search, inner = _starved_stub(monkeypatch, short=0.0, flow={"Power": (0.4, "Killing Palm")})
    assert set(inner.Search.starved_reads(search)) == {"Corpse"}  # (a Power Charge reaches it: fed)
    search, inner = _starved_stub(monkeypatch, short=0.0, others=("Corpse Maker",))
    assert set(inner.Search.starved_reads(search)) == {"Power Charges"}  # (a gem makes corpses)
    search, inner = _starved_stub(monkeypatch, short=0.0, flow={"Power": (0.0, "none")})
    assert set(inner.Search.starved_reads(search)) == {"Corpse", "Power Charges"}  # (a zero flow feeds nothing)


def test_nothing_dealt_at_all_counts_as_starved_and_the_switch_turns_it_off(monkeypatch):
    search, inner = _starved_stub(monkeypatch, dps=0.0, short=0.0)
    assert inner.Search.starved_reads(search)
    monkeypatch.setattr(inner, "STARVED_SOURCES", False)
    assert inner.Search.starved_reads(search) == {}


def test_the_starved_trials_run_the_complement_ranking_alone_on_the_starved_states(monkeypatch):
    search, inner = _starved_stub(monkeypatch)
    seen = {}

    def trials(self, deadline):
        seen.update(only=set(self.complement_only), complements=inner.COMPLEMENTS, payoff=inner.SETUP_PAYOFF,
                    chain=inner.SETUP_CHAIN, side=inner.SIDE_PRESS)
        self.complement_rows = [{"name": "Killing Palm", "states": {"Power Charges": "x"}, "ranked_dps": 900.0}]
        return True

    monkeypatch.setattr(inner.Search, "_side_press_trials", trials)
    monkeypatch.setattr(inner.Search, "starved_persistent", lambda self, states, deadline: {})
    monkeypatch.setattr(inner, "COMPLEMENTS", False)
    assert inner.Search.starved_finish(search, inner.clock.now() + 60) is True
    # (GEMR24 row 2, inner.STARVED_CHAINS: the chain round is on in the starved step, run only when no single rose)
    assert seen == {"only": {"Corpse", "Power Charges"}, "complements": True, "payoff": False,
                    "chain": inner.STARVED_CHAINS, "side": False}
    assert inner.COMPLEMENTS is False and search.complement_only is None  # (put back)
    assert search.starved_row["kept"] and search.starved_row["ranked"][0]["name"] == "Killing Palm"


def _profile(monkeypatch, stats: dict[str, set[str]]):
    monkeypatch.setattr(complements, "effect_stat_ids", lambda e: frozenset(stats.get(e, ())))


def test_decay_is_read_by_its_consumers_and_built_by_its_inflicters(monkeypatch):
    # (1.0 stat ids, game 27335028: Soul Extraction / Soulrend read it, Herald of Chayula reads and grants it, Contagion /
    # the Decaying Hex trigger inflict it; Raise Zombie's zombie_base_decay_rate is the Zombie's life span)
    _profile(monkeypatch, {
        "soul": {"base_chaos_damage_to_deal_per_minute_if_target_has_decay", "base_decay_to_consume_per_minute"},
        "herald": {"cannot_inflict_decay", "skill_deal_X_chaos_damage_per_decay_consumed",
                   "skill_grants_apply_X_decay_on_hit_with_non_herald_attacks"},
        "contagion": {"base_decay_to_inflict_per_minute", "inflict_decay_as_dot_child_buff"},
        "hex": {"curse_triggers_decaying_hex"},
        "zombie": {"zombie_base_decay_rate_permyriad", "zombie_decay_rate_increase_+%_final"}})
    gem = lambda e, *types: {"name": e, "grantedEffectId": e, "skillTypes": list(types), "description": ""}
    assert "Decay" in complements.main_reads([gem("soul", "Spell")])
    assert "Decay" in complements.main_reads([gem("herald", "Buff")])
    assert "Decay" not in complements.main_reads([gem("zombie", "Minion")])
    for maker in ("contagion", "hex", "herald"):
        assert complements.builds(gem(maker, "Spell"), {"Decay"})["Decay"][0] == complements.EXPLICIT
    assert not complements.builds(gem("zombie", "Minion"), {"Decay"})


def test_sacrifice_makes_corpses_by_name(monkeypatch):
    # (probe POE2T20404: its stats name no corpse; its description does, and models.corpse_supply counts it)
    _profile(monkeypatch, {})
    sac = {"name": "Sacrifice", "grantedEffectId": "SacrificePlayer", "skillTypes": ["Buff", "Persistent"],
           "description": ""}
    assert complements.builds(sac, {"Corpse"})["Corpse"][0] == complements.EXPLICIT


def _persistent_stub(monkeypatch, scores: dict[str, float], *, floor=0, unreserved=60.0, kept_score=None,
                     pairs=None, pair_spirit=60.0, supplied=True):
    from types import SimpleNamespace
    from builder.search import inner
    _profile(monkeypatch, {})
    monkeypatch.setattr(inner, "gem_group_limit", lambda build: 9)
    known = {n: {"name": n, "grantedEffectId": n, "skillTypes": ["Buff", "Persistent"], "description": ""}
             for n in ("Sacrifice", "Purity of Fire")}
    state = {"groups": [{"fromItem": False, "gems": [{"name": "Raise Zombie"}]}], "score": 1.0, "added": []}

    def set_group(gems, label):
        state["added"].append((gems[0]["name"], label))
        state["score"] = kept_score if kept_score is not None else scores[gems[0]["name"]]

    build = SimpleNamespace(groups=lambda: state["groups"], stats={"Spirit": 210, "SpiritUnreserved": unreserved},
                            snapshot=lambda: "snap", restore=lambda snap: state.update(score=1.0, restored=snap),
                            set_group=set_group)
    gems = SimpleNamespace(budget_left=lambda: 1.0, allowed=lambda n: True, affordable=lambda n, f, l: True,
                           usable=lambda n: True, weapon_fits=lambda n, seen=None: True, trial_new_group=lambda n: scores[n],
                           persistent_gem=lambda n: [{"name": n}], resolve=None,
                           corpse_offered=lambda present: supplied, usage_stats=lambda: {},
                           _offered=lambda n, l, u: True, usable_level=lambda n: 20,
                           trial_corpse_pair=lambda a, b: ((pairs or {})[b], pair_spirit),
                           commit_corpse_pair=lambda pair, before, snap: (state["added"].extend(
                               (n, inner.PERSISTENT_LABEL) for n in pair), state.update(score=(pairs or {})[pair[1]]),
                               True)[-1])
    minions = {n: {"name": n, "support": False, "skillTypes": ["Minion", "CreatesUndeadMinion", "Persistent"]}
               for n in (pairs or {})}
    ctx = SimpleNamespace(persistent_candidates=list(known), any_gems=known, gems=minions,
                          request=SimpleNamespace(floors=SimpleNamespace(spare_spirit=floor)))

    class B(SimpleNamespace):
        score = property(lambda self: state["score"])

    build = B(**vars(build))
    return SimpleNamespace(build=build, gems=gems, ctx=ctx), inner, state


def test_a_starved_main_gets_the_persistent_maker_of_its_state_when_it_pays(monkeypatch):
    search, inner, state = _persistent_stub(monkeypatch, {"Sacrifice": 3.0, "Purity of Fire": 9.0})
    row = inner.Search.starved_persistent(search, {"Corpse": "Raise Zombie"}, inner.clock.now() + 60)
    # (Purity of Fire makes no corpse: never tried, however it scores)
    assert row == {"tried": {"Sacrifice": 3.0}, "kept": "Sacrifice"}
    assert state["added"] == [("Sacrifice", inner.PERSISTENT_LABEL)] and state["score"] == 3.0


@pytest.mark.parametrize("change", [dict(scores={"Sacrifice": 0.5, "Purity of Fire": 9.0}),
                                    dict(scores={"Sacrifice": 3.0, "Purity of Fire": 9.0}, floor=100)])
def test_the_persistent_maker_is_left_out_when_it_loses_or_breaks_the_spare_spirit_floor(monkeypatch, change):
    search, inner, state = _persistent_stub(monkeypatch, **change)
    row = inner.Search.starved_persistent(search, {"Corpse": "Raise Zombie"}, inner.clock.now() + 60)
    assert row["kept"] is None and state["score"] == 1.0


def test_the_complement_trials_run_on_what_a_kept_persistent_maker_leaves_starved(monkeypatch):
    search, inner = _starved_stub(monkeypatch)
    seen = {}
    monkeypatch.setattr(inner.Search, "starved_persistent", lambda self, states, deadline: {"kept": "Sacrifice"})
    monkeypatch.setattr(inner.Search, "starved_reads",
                        lambda self, _calls=iter([{"Corpse": "x", "Power Charges": "y"}, {"Power Charges": "y"}]):
                        next(_calls))

    def trials(self, deadline):
        seen["only"] = set(self.complement_only)
        self.complement_rows = []
        return False

    monkeypatch.setattr(inner.Search, "_side_press_trials", trials)
    assert inner.Search.starved_finish(search, inner.clock.now() + 60) is True  # (the persistent maker was kept)
    assert seen["only"] == {"Power Charges"}
    assert search.starved_row["persistent"] == {"kept": "Sacrifice"}


def test_the_early_step_runs_only_for_a_named_main_that_reads_a_resource(monkeypatch):
    search, inner = _starved_stub(monkeypatch)
    assert inner.Search.reads_a_resource(search) is True  # (Raise Zombie: Corpse / Power Charges)
    search.ctx.request.main_skill = "Fireball"
    assert inner.Search.reads_a_resource(search) is False
    search.ctx.request.main_skill = None
    assert inner.Search.reads_a_resource(search) is False
    from types import SimpleNamespace
    assert inner.Search.reads_a_resource(SimpleNamespace()) is False  # (a stand-in with no ctx)


def test_the_starved_round_keeps_the_persistent_maker_and_records_it(monkeypatch):
    search, inner = _starved_stub(monkeypatch, short=0.0)
    seen = {}

    def persistent(self, states, deadline):
        seen["states"] = set(states)
        return {"tried": {"Sacrifice": 3.0}, "kept": "Sacrifice"}

    monkeypatch.setattr(inner.Search, "starved_persistent", persistent)
    assert inner.Search.starved_round(search, inner.clock.now() + 60) is True
    assert seen["states"] == {"Corpse", "Power Charges"}
    assert search.starved_rounds == [{"states": ["Corpse", "Power Charges"], "tried": {"Sacrifice": 3.0},
                                      "kept": "Sacrifice"}]
    monkeypatch.setattr(inner.Search, "starved_persistent", lambda self, states, deadline: {})
    assert inner.Search.starved_round(search, inner.clock.now() + 60) is False
    assert len(search.starved_rounds) == 1  # (nothing on offer: no row)


def test_the_starved_round_does_nothing_for_a_fed_main(monkeypatch):
    search, inner = _starved_stub(monkeypatch, short=0.0, others=("Corpse Maker",), flow={"Power": (0.4, "x")})
    monkeypatch.setattr(inner.Search, "starved_persistent", lambda *a: (_ for _ in ()).throw(AssertionError("ran")))
    assert inner.Search.starved_round(search, inner.clock.now() + 60) is False


def test_a_starved_corpse_state_also_tries_sacrifice_with_an_undead_minion(monkeypatch):
    # (queue run POE2T20409: no Undead Reviving minion in the build, so Sacrifice alone makes no corpse; SEARCH72's pair
    # is never offered a Raise Zombie main, models.CORPSE_OPTIONAL)
    search, inner, state = _persistent_stub(monkeypatch, {"Sacrifice": 1.0, "Purity of Fire": 9.0},
                                            pairs={"Skeletal Warrior": 4.0, "Skeletal Sniper": 2.5}, supplied=False)
    row = inner.Search.starved_persistent(search, {"Corpse": "Raise Zombie"}, inner.clock.now() + 60)
    assert row["tried"] == {"Sacrifice": 1.0, "Sacrifice + Skeletal Warrior": 4.0, "Sacrifice + Skeletal Sniper": 2.5}
    assert row["kept"] == "Sacrifice + Skeletal Warrior"
    assert state["added"] == [("Sacrifice", inner.PERSISTENT_LABEL), ("Skeletal Warrior", inner.PERSISTENT_LABEL)]


@pytest.mark.parametrize("change", [dict(supplied=True), dict(pair_spirit=10.0, floor=50),
                                    dict(states={"Power Charges": "Raise Zombie"})])
def test_no_corpse_pair_when_corpses_come_already_or_it_breaks_the_spirit_floor_or_corpses_arent_starved(
        monkeypatch, change):
    states = change.pop("states", {"Corpse": "Raise Zombie"})
    search, inner, state = _persistent_stub(monkeypatch, {"Sacrifice": 0.5, "Purity of Fire": 9.0},
                                            pairs={"Skeletal Warrior": 4.0}, **{"supplied": False, **change})
    row = inner.Search.starved_persistent(search, states, inner.clock.now() + 60)
    assert not any(" + " in name for name in (row.get("tried") or {}))
