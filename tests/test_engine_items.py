"""Item mechanics through a real engine: off-hand weapons, flask and charm slots. Boots one
PoB engine for the module (a few seconds) and needs the game-data dump."""

from __future__ import annotations

import faulthandler
import os
import random
import re
import time

import pytest

from builder import clock
from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload, normal_item
from builder.search.gear import Gear, SlotSpec
from builder.search.objective import Objective
from builder.search.skeletons import offhand_weapon_types
from builder.search.state import Build


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    # LuaJIT raises Lua errors as Windows exceptions that PoB's pcall catches; pytest's
    # faulthandler would print each one as a "fatal exception"
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


class StepClock:
    """The search's clock, moved by the test alone (PERF9, 13 Nov 2026). The deadline tests below gave a task 8 real
    seconds, and on a busy PC the steps before the one under test (setup, the ascendancy step) used them up, so the
    step never ran and the test failed for the PC's speed (the manager's A/B, POE2T946: on main too). Here time
    stands still except where a test's stand-in step moves it: `advance` by hand, or `per_read` seconds at every
    reading of the clock (a real step then gets a fixed number of readings, whatever the PC's speed). What a test
    proves about the stop (when it comes, what the build goes back to, what the task reports) no longer depends on
    how long PoB took to answer."""

    def __init__(self, monkeypatch) -> None:
        self.time, self.per_read = 1000.0, 0.0
        monkeypatch.setattr(clock, "now", self.now)

    def now(self) -> float:
        self.time += self.per_read
        return self.time

    def advance(self, seconds: float) -> None:
        self.time += seconds


def context(**body) -> Context:
    return Context(make_payload(BuildRequest(**body)))


def base_of(ctx: Context, item_type: str) -> dict:
    return max((b for b in ctx.data.bases if b["type"] == item_type and not b.get("hidden")),
               key=lambda b: (b.get("req") or {}).get("level") or 0)


@pytest.mark.parametrize("main", ["Spear", "Wand", "One Hand Mace"])
def test_off_hand_weapons_are_ones_pob_also_accepts(engine, main):
    """The game's rules (game_rules.yaml) are stricter than PoB's: never offer what PoB rejects."""
    from builder import preview

    ctx = context(main_skill="Explosive Spear")
    engine.call("newBuild")
    # (FIX186B, TRAIN186A's FIX REQUEST 18 Dec 22:15) the 1.0 trap bases the context offers (traps.add_bases: TrapTool's
    # Mechanised Trap) exist in PoB only once preview.install has run on this engine, as Gear.__init__ does before any item
    # is tried. Without it the test passed only when an earlier test on the module's engine had built a Gear: alone it
    # failed on main 670dd6f9a too ('validForSlot: ItemsTab.lua:2683: attempt to index field base', probe POE2T33355)
    preview.install(engine, ctx.request)
    engine.call("equip", slot="Weapon 1", raw=normal_item(base_of(ctx, main)), fields=[])
    # (TRAIN177: GAP2 7c751cd60 made 1.0's TrapTool a weapon type; PoB 0.5's dump holds only hidden TrapTool bases (Spike
    # Trap, Brazier Trap), which base_of never picks: a type with no offerable base is no candidate, and TrapTool is
    # two-handed, never an off hand)
    weapons = sorted({b["type"] for b in ctx.data.bases if b["type"] in ctx.data.weapon_types and not b.get("hidden")})
    accepted = [t for t in weapons
                if engine.call("validForSlot", raw=normal_item(base_of(ctx, t)), slot="Weapon 2")["valid"]]
    assert set(offhand_weapon_types(ctx, main)) <= set(accepted)
    if main != "Wand":  # beside a wand PoB, too, takes only a sceptre
        assert len(accepted) > len(offhand_weapon_types(ctx, main))  # PoB also takes daggers, flails, ...


def test_flask_slots_switch_on_only_when_a_boss_fight_sustains_them(engine, monkeypatch):
    from builder.search import flasks

    monkeypatch.setattr(flasks, "STOCK", False)  # (MECHC66: this test reads the charges' RATE alone; the starting stock: test_mechc66)
    ctx = context(main_skill="Spark")
    engine.call("newBuild")
    build = Build(engine, ctx, Objective(ctx))
    gear = Gear(build, SlotSpec("Wand"), None, random.Random(0))
    assert gear.slots["Flask 1"] == SlotSpec("Flask", "Life") and gear.slots["Charm 3"] == SlotSpec("Charm")
    gear.sync_flasks()
    plain = "Rarity: Normal\nUltimate Mana Flask"
    charged = "Rarity: Magic\nUltimate Mana Flask\nItem Level: 82\nGains 0.15 Charges per Second"
    info = gear.flask_info([plain, charged])
    assert info[0]["kind"] == "Flask" and info[0]["manaTotal"] > 0 and info[1]["gainBase"] == pytest.approx(0.15)
    assert not gear.counts("Flask 2", info[0], plain)  # no charges in a boss fight
    option = next(o for o in gear.options("Flask 2") if not o.unique)
    gear.put("Flask 2", option)
    assert build.extra_stats["FlaskManaRecoveryRate"] == 0.0
    xml = engine.call("exportXml")["xml"]
    assert any('name="Flask 2"' in t and 'active="true"' not in t for t in re.findall(r"<Slot [^>]*>", xml))
    # With enough charge generation (and Mana spent faster than it fills: a Mana flask's effect ends at full Mana,
    # MECHC4) the same flask counts, and its slot is switched on
    gear.charges = gear.charges.__class__(flask=10, mana_cost=10_000.0)
    gear.put("Flask 2", option)
    assert build.extra_stats["FlaskManaRecoveryRate"] > 0
    xml = engine.call("exportXml")["xml"]
    assert any('name="Flask 2"' in t and 'active="true"' in t for t in re.findall(r"<Slot [^>]*>", xml))
    # sync_flasks re-reads the build's real (zero) generation and switches it off again
    gear.sync_flasks()
    xml = engine.call("exportXml")["xml"]
    assert any('name="Flask 2"' in t and 'active="true"' not in t for t in re.findall(r"<Slot [^>]*>", xml))
    assert build.extra_stats["FlaskManaRecoveryRate"] == 0.0


# Weapon swap and seeds ------------------------------------------------------------------------


def test_a_required_skill_set_one_cant_use_goes_on_weapon_set_two(engine):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear", ascendancies=["Ritualist"], offhand="weapon",
                  require={"skills": ["Ice Shot"]})
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    groups = {g["gems"][0]["name"]: g for g in search.build.groups() if g["gems"] and not g["fromItem"]}
    assert (groups["Ice Shot"]["set1"], groups["Ice Shot"]["set2"]) == (False, True)
    assert groups["Explosive Spear"]["main"] and groups["Explosive Spear"]["set1"]
    assert search.build.equipped["Weapon 1 Swap"].type == "Bow" and search.build.equipped["Weapon 2 Swap"].type == "Quiver"
    facts = engine.call("facts", fields=[])
    must = context(main_skill="Explosive Spear", offhand="weapon", weapon_swap="must", require={"skills": ["Ice Shot"]})
    check = next(c for c in must.compiled.check(facts) if c.label == "Weapon swap")
    assert check.ok and "Ice Shot" in check.delivered


@pytest.mark.own_pob_engine  # its PoB calls differ run to run (PERF6, POE2T2622 against POE2T2623)
def test_a_seed_keeps_what_the_request_allows_and_never_ends_below_its_start(engine):
    from builder import ROOT
    from builder.search.inner import optimize_task, seed_task

    code = (ROOT / "benchmarks" / "reference" / "2b75c.txt").read_text(encoding="utf-8").strip()
    request = BuildRequest(class_name="Huntress", ascendancies=["Ritualist"], level=90, seed_code=code,
                           forbid={"uniques": ["Ingenuity"]}, budget={"gear_tier": "endgame"}, objective="boss")
    payload = make_payload(request)
    found = seed_task(engine, None, payload)
    skeleton = found["skeleton"]
    assert skeleton["seeded"] and skeleton["main_skill"] == "Explosive Spear" and skeleton["offhand"] == "Sceptre"
    result = optimize_task(engine, None, payload, skeleton, 6, seed=1)
    start = result["seed_start"]
    assert result["score"] >= start["score"] - 1e-9
    assert any("Ingenuity" in note and "banned" in note for note in start["notes"])
    assert any("over a level 90" in note for note in start["notes"])
    assert all(option.name != "Ingenuity" for option in result["state"]["equipped"].values())
    budget = engine.call("pointBudget")
    assert budget["used"] <= budget["passives"]
    # A request that rules the code's ascendancy out gets no seed skeleton, and says why
    other = make_payload(BuildRequest(ascendancies=["Deadeye"], seed_code=code))
    found = seed_task(engine, None, other)
    assert found["skeleton"] is None and "Ritualist" in found["notes"][0]


def test_a_seeds_own_configuration_is_not_evidence(engine):
    """2b75c's config has the boss frozen and shocked at -100% elemental resistances, 6 Frenzy and
    3 Power Charges. After setup_seed only what a new build has and what the resolver found stays."""
    from builder import ROOT
    from builder.search import bosses
    from builder.search.inner import Search, seed_task

    code = (ROOT / "benchmarks" / "reference" / "2b75c.txt").read_text(encoding="utf-8").strip()
    payload = make_payload(BuildRequest(class_name="Huntress", ascendancies=["Ritualist"], level=90, seed_code=code,
                                        objective="boss"))
    engine.call("newBuild")
    fresh = engine.call("getConfig")["input"]
    skeleton = seed_task(engine, None, payload)["skeleton"]
    loaded = engine.call("getConfig")["input"]
    assert loaded["conditionEnemyFrozen"] and loaded["enemyFireResist"] == -100 and loaded["overrideFrenzyCharges"] == 6
    search = Search(engine, None, payload, skeleton, 1)
    search.setup_seed(quests=False)
    config = engine.call("getConfig")["input"]
    for var in ("conditionEnemyFrozen", "enemyFireResist", "enemyColdResist", "enemyLightningResist",
                "overrideFrenzyCharges", "overridePowerCharges", "conditionUsingFlask"):
        # (a charge count may be there only as the resolver's own, from the build's sources: not the seed's 6)
        active = search.conditions.active.get(var)
        if var in bosses.config_vars():  # (MECH50: the boss preset's own resistances replace the seed's -100%)
            assert config[var] == bosses.config_vars()[var], (var, config.get(var))
            continue
        assert var not in config or (active is not None and config[var] == active["value"]), (var, config.get(var))
    changed = {var for var in set(config) | set(fresh) if config.get(var) != fresh.get(var) and not var.startswith("quest")}
    from builder.search import boss_hits
    for var in boss_hits.config_vars():  # (MECHC6: the boss's hits per damage type; MECHD5: the default boss's own,
        assert config.get(var) == bosses.config_vars()[var], (var, config.get(var))  # carried by bosses.config_vars)
    # (COV32: the broken-face count is campaign progress, set to 56 when the code has none: bridge BOSS_FACES_BROKEN)
    assert config["configBossFaceBroken"] == loaded.get("configBossFaceBroken", 56)
    # (MECHD10) the resolver's own inputs for the bridge's boss action speed: the Freeze share (MECH55) and the
    # Electrocute / Heavy Stun / Light Stun stop share (bosses.act_stops), each its own reading, never the seed's
    from builder.search import conditions as conditions_mod
    own = {conditions_mod.FREEZE_SHARE_INPUT: getattr(search.conditions, "freeze_share", None),
           bosses.STOP_SHARE_INPUT: getattr(search.conditions, "stop_written", None),
           conditions_mod.CHILL_MAGNITUDE_INPUT: getattr(search.conditions, "chill_written", None)}  # (TRAIN 175: POBA3E)
    for var, value in own.items():
        assert var not in config or config[var] in (value, False), (var, config.get(var), value)
    assert changed - set(bosses.config_vars()) - set(boss_hits.config_vars()) - {"configBossFaceBroken"} - set(own) \
        <= set(search.conditions.active)


def test_a_loaded_build_never_reads_the_previous_builds_cached_skills(engine):
    """Both builds have Ice Shot on weapon set 2; the second has no Mana (Blood Magic). PoB's skill
    cache carried the first build's Ice Shot Mana cost over to the second when a fresh engine loaded
    them in this order, so PoB warned about Mana (gate 5). A fresh worker process replays it."""
    from pathlib import Path

    from builder.pob import codes
    from builder.pob.pool import EnginePool

    folder = Path(__file__).parent / "fixtures" / "codes"
    first, second = (codes.decode((folder / f"{n}.txt").read_text(encoding="utf-8").strip())
                     for n in ("set2_ice_shot_with_mana", "set2_ice_shot_blood_magic"))
    with EnginePool(1) as pool:
        pool.broadcast("loadXml", xml=first)
        pool.broadcast("facts", fields=[])
        pool.broadcast("loadXml", xml=second)
        assert pool.broadcast("facts", fields=[])[0]["warnings"] == []


def test_changing_a_groups_gems_keeps_the_chosen_stat_set(engine):
    """The skill part and stat set PoB calculates live on the gem; rewriting the group's gems (a
    support swap, or undoing one) used to reset Glacial Lance from Explosion to Spear (1.02M to
    613k on the user's run)."""
    ctx = context(main_skill="Glacial Lance")
    engine.call("newBuild")
    engine.call("setClass", className="Huntress", ascendancy="Amazon")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=normal_item(base_of(ctx, "Spear")), fields=[])
    fields = ["CombinedDPS"]
    group = engine.call("setGroup", gems=[{"name": "Glacial Lance", "level": 20, "quality": 20}], main=True,
                        fields=fields)["group"]
    assert group["skills"][0]["statSets"] == ["Spear", "Explosion"]
    spear = engine.call("stats", fields=fields)["CombinedDPS"]
    explosion = engine.call("setGroup", index=group["index"], statSet=2, fields=fields)["stats"]["CombinedDPS"]
    assert explosion != spear
    with_support = [{"name": "Glacial Lance", "level": 20, "quality": 20}, {"name": "Elemental Focus", "level": 20, "quality": 0}]
    engine.call("setGroup", index=group["index"], gems=with_support, fields=fields)
    undone = engine.call("setGroup", index=group["index"], gems=with_support[:1], fields=fields)["stats"]["CombinedDPS"]
    assert undone == explosion


def test_gem_requirements_per_level_match_pob(engine):
    levels = engine.call("gemRequirements", names=["Elemental Conflux", "Herald of Ice"])["gems"]
    conflux = {entry["level"]: entry for entry in levels["Elemental Conflux"]}
    assert (conflux[20]["levelRequirement"], conflux[20]["int"], conflux[20]["str"]) == (90, 157, 0)
    assert conflux[1]["int"] == 0 and conflux[10]["int"] < conflux[20]["int"]
    herald = {entry["level"]: entry for entry in levels["Herald of Ice"]}
    assert herald[20]["dex"] == herald[20]["int"] == 86


@pytest.mark.own_pob_engine  # its PoB calls differ run to run (PERF6, POE2T2622 against POE2T2623)
def test_a_search_never_ends_below_where_it_started(engine):
    """A pass the deadline cuts short can stop inside a block; before any pass finished without
    improving, nothing restored the start (finalize's short polish ended worse than the build the
    run had chosen)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark", ascendancies=["Stormweaver"])
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    start = search.build.score

    def interrupted_pass(deadline: float) -> bool:
        main = next(g for g in search.build.groups() if g["main"])
        search.build.set_group(index=main["index"], gems=[{"name": "Spark", "level": 1, "quality": 0}])  # half done
        return True

    search.blocks = interrupted_pass
    search.build.objective.escalate = lambda stats: False  # keep the weights, so scores compare
    search.run(clock.now() + 0.3)
    assert search.build.score >= start - 1e-9


def test_a_search_that_raises_requirements_keeps_its_progress_and_ends_cleanly(engine):
    """Raising requirement weights trades score for requirements on purpose, so the start no longer
    bounds the result; with no snapshot kept yet, the search used to crash (max() of nothing)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark", ascendancies=["Stormweaver"], floors={"life": 50000})
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.blocks = lambda deadline: True  # passes that "improve" but never reach the far-off Life floor
    search.run(clock.now() + 0.5)
    assert search.escalations >= 1


# (MECHD24; the manager's 06:52 ruling) A skill you use yourself is now scored at the share of its casts its pools pay
# (Assumptions.mana_cap; before, only triggered skills). The tests of OTHER mechanics on bare builds mean "a build that
# pays": this gives them the Mana, from a test amulet's regeneration line (its named source), so they test what they meant.
PAY_AMULET = chr(10).join(["Rarity: Rare", "Test Mana Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "Regenerate 5000 Mana per second"])


def pay_mana(search) -> None:
    """The regeneration line added to the amulet `search`'s build wears (PAY_AMULET when none), then resolved, so its
    casts are paid (the cost cut is off) and nothing else about the build moves."""
    worn = (getattr(search.build, "equipped", None) or {}).get("Amulet")
    raw = getattr(worn, "raw", None)
    raw = (raw.rstrip() + chr(10) + "Regenerate 5000 Mana per second") if raw else PAY_AMULET
    search.build.call("equip", slot="Amulet", raw=raw, fields=[])
    from dataclasses import replace as _replace

    from builder.search.context import ItemOption
    # (the search's own record too, as the Uhtred's Chalice test does, so a resolve that re-applies gear keeps it)
    search.build.equipped["Amulet"] = (_replace(worn, raw=raw) if raw is not PAY_AMULET and worn is not None else
                                       ItemOption("Test Mana Amulet", "Gold Amulet", "Amulet", None, raw, False, None,
                                                  "found", 82))
    search.build.refresh()  # (resolve alone keeps the committed stats when nothing it tracks moved: POE2T16830)
    search.resolve()


@pytest.mark.own_pob_engine  # its PoB calls differ run to run (PERF6, POE2T2622 against POE2T2623)
def test_finalize_never_trades_a_requirement_for_damage(engine):
    """The score lets a build trade a small shortfall for enough damage; no search ends on such a build when it saw
    one that met every requirement (keep_feasible; before 7 Nov only finalize's feasible_first held that)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark", ascendancies=["Stormweaver"])
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0]
    for feasible_first in (False, True):
        search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
        search.setup(quests=False)
        pay_mana(search)  # (MECHD24)
        main = next(g for g in search.build.groups() if g["main"])
        search.build.set_group(index=main["index"], gems=[{"name": "Spark", "level": 15, "quality": 0}])
        start_dps = search.build.objective.dps(search.build.stats)

        def stronger_but_short(deadline: float) -> bool:
            search.build.set_group(index=main["index"], gems=[{"name": "Spark", "level": 20, "quality": 20}])
            return True

        search.blocks = stronger_but_short
        search.build.objective.escalate = lambda stats: False
        # Stand-in for a floor the stronger build misses: anything above the start's damage is short
        search.shortfall = lambda stats: 1.0 if search.build.objective.dps(stats) > start_dps * 1.0001 else 0.0
        search.run(clock.now() + 0.3, escalate=False, feasible_first=feasible_first)
        end_dps = search.build.objective.dps(search.build.stats)
        assert end_dps == pytest.approx(start_dps)


@pytest.mark.own_pob_engine  # its PoB calls differ run to run (PERF6, POE2T2622 against POE2T2623)
def test_finalize_sweeps_supports_on_full_dps_despite_the_search_shortlist(engine, monkeypatch):
    """The search's shortlist was ranked on the main skill's DPS, blind to a skill a support grants (Deadly Resolve's
    slash): finalize sweeps every support on Full DPS first instead of moving within it (2b75d, POE2T207 vs 231-232)."""
    from builder.search import inner
    from builder.search.inner import Search, finalize_task
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark", ascendancies=["Stormweaver"])
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0].as_dict()
    payload = make_payload(ctx.request)
    search = Search(engine, None, payload, skeleton, 0)
    search.setup(quests=False)
    state = search.state()
    state["shortlist"] = ["Fork"]  # a shortlist from the search: without the sweep only its moves are tried
    monkeypatch.setattr(Search, "run", lambda self, *args, **kwargs: None)  # only finalize's own support step runs
    seconds = inner.FINALIZE_SWEEP_MIN + 10
    # (SEARCH47) the sweep runs only with FINALIZE_SWEEP_MIN left after the Full DPS / press / uptime steps; on a loaded
    # PC those took over 10 s and the sweep never ran (KeyError 'sweeps', MECHC73's POE2T5333): this test checks the
    # sweep despite the shortlist, not the clock, so the time gate is opened
    # (PERF189) -inf, not 0: the polish deadline is set before the state loads, so a setup slower than `seconds` (a
    # loaded PC) left it past and a gate of 0 still skipped the sweep
    least = inner.FINALIZE_SWEEP_MIN
    monkeypatch.setattr(inner, "FINALIZE_SWEEP_MIN", float("-inf"))
    # (TRAIN195, POE2T38582's KeyError 'sweeps') that number is also the time a sweep gets at least, whatever the hard end says (SEARCHB48,
    # inner.finalize_sweep_end): -inf took it away, and the bare gear's step before it, new too, uses this short finish up. It is given here
    sweep_end = inner.finalize_sweep_end

    def at_least(*args):
        end = sweep_end(*args)
        return None if end is None else max(end, clock.now() + least)

    monkeypatch.setattr(inner, "finalize_sweep_end", at_least)
    # (MECHR49, POE2T35349: on a loaded queue PC the steps before the sweep passed the 30 s deadline in WALL time and the
    # sweep never started, KeyError 'sweeps'; in processor seconds mech-r1 and main take the same, 10.4-14.3 s vs
    # 12.2-12.8 s for setup + press + weigh, POE2T35359-35363) the deadline counts this process's own processor time,
    # the clock gates use to compare code, not load (inner.CPU_CLOCK); the 30 s budget is unchanged
    # (TRAIN188 merge: kept beside PERF189's gates; the hard end below (FinalizeClock: clock.now() + hard_end) and
    # sweep_starts read the same patched clock, so every gate counts processor seconds)
    monkeypatch.setattr(clock, "now", time.process_time)
    # (PERF189, POE2T35436's KeyError 'sweeps') the sweep's own first-round check (Gems.optimize_supports: `clock.now() >
    # deadline` before each round) is the other clock gate: given the least time finalize ever starts it with (FINALIZE_SWEEP_MIN's 20 s),
    # its first round, the full sweep the census counts, starts. (TRAIN195: a second was enough until SEARCHB49 let the step fill the
    # open sockets from one ranking first, Gems.first_fill: 8 s here, POE2T38756, and the rounds after it never began)
    from builder.search.gems import Gems

    optimize = Gems.optimize_supports

    def sweep_starts(self, deadline, *args, **kwargs):
        if getattr(self.build, "phase", None) == "supports":
            deadline = max(deadline, clock.now() + least)
        return optimize(self, deadline, *args, **kwargs)

    monkeypatch.setattr(Gems, "optimize_supports", sweep_starts)
    # (TRAIN195, POE2T38732) which supports the step asked about on Full DPS: SEARCHB49's first fill ranks every free one for the open
    # socket before anything else, fills the sockets from that and leaves it as the next rounds' shortlist, so the full sweep of every slot
    # comes last and no longer inside this short finish. What this test is for holds either way: the search's shortlist (Fork) binds nothing
    from builder.search.state import Build

    asked: set[str] = set()
    deltas = Build.gem_deltas

    def asks(self, cases, *args, **kwargs):
        if getattr(self, "phase", None) == "supports" and self.objective.full:
            asked.update(c["gem"] for c in cases if c.get("gem"))
        return deltas(self, cases, *args, **kwargs)

    monkeypatch.setattr(Build, "gem_deltas", asks)
    # (PERF189; PBEXPORT11's POE2T35404: 15-24 min a run) with no hard_end finalize has no hard end and every step ran
    # whole (PERF188's POE2T35434: 723 s, 603,800 PoB calls, no single culprit). The product always passes the hard end
    # run.finalize_hard_seconds gives (seconds + grace): so does the test (POE2T35437: ~265 s). Past it finalize skips the
    # fresh rescore of the exported code (reapply_fresh_skipped), which this test checks: it is run here as finalize runs
    # it with no hard end (fresh_score on the exported code, its virtual state and its delivered presses)
    from builder.search.run import finalize_hard_seconds

    drift_of = inner.reapply_drift

    def drift_with_fresh(search, fresh=None, fresh_out=None):
        if fresh is None and os.environ.get(inner.TEST_SKIP_FRESH_SWITCH, "0") != "1":
            build = search.build
            xml = build.call("exportXml")["xml"]
            virtual, press, fresh_out = inner._virtual_state(build), inner.press_choices(build), {}
            fresh = lambda: inner.fresh_score(engine, payload, skeleton, xml, virtual=virtual, press=press,  # noqa: E731
                                              out=fresh_out)
        return drift_of(search, fresh, fresh_out)

    monkeypatch.setattr(inner, "reapply_drift", drift_with_fresh)
    out = finalize_task(engine, None, payload, skeleton, state, seconds, hard_end=finalize_hard_seconds(seconds, 0.0))
    print("SUPPORTS ASKED ON FULL DPS", len(asked), "census", {k: out["support_census"].get(k) for k in ("sweeps", "swept_cases", "offered", "usable")})
    assert len(asked) > 50 and "Fork" in asked  # (whole rankings, not moves within the shortlist it was handed)
    # (SEARCH32) a plain Spark build is settled: applying the same state again moves nothing (inner.reapply_drift), the
    # same state re-settled and its code scored fresh
    drift = out["reapply_drift"]
    assert drift["after"] and not drift["flagged"] and "error" not in drift, drift
    assert drift["fresh"] is not None or os.environ.get(inner.TEST_SKIP_FRESH_SWITCH, "0") == "1", drift


@pytest.mark.own_pob_engine  # its PoB calls differ run to run (PERF6, POE2T2622 against POE2T2623)
def test_a_step_that_ignores_the_deadline_is_stopped_on_time(engine, monkeypatch):
    """Steps used to finish their own trials past the task's deadline, so a 600 s gate run took about 966 s
    (8 Nov). A step that never looks at the clock is now stopped at its next evaluation a little past the
    deadline, the build goes back to where the last step left it, and the task says which step ran over.
    On the test's own clock (StepClock): the 8 s start when the step under test does, whatever the PC's speed."""
    from builder.search.gems import Gems
    from builder.search.inner import STOP_GRACE_MIN, optimize_task
    from builder.search.skeletons import enumerate_skeletons

    ticks = StepClock(monkeypatch)
    seen = {"late": 0}

    def endless(self, deadline, *args):
        # (armed: gear, a finished step, came first; and at the grace past the deadline, not at the deadline)
        seen["deadline"], seen["stop_at"] = deadline, self.build.stop_at
        until = clock.now() + 60
        while clock.now() < until:
            ticks.advance(0.25)  # each evaluation takes a quarter of a second, and the step never looks at the deadline
            seen["late"] += ticks.time > seen["stop_at"]
            self.build.refresh()
        seen["finished"] = True

    # Gear goes first and finishes at once (the stop is armed only after a finished step); supports never stop
    monkeypatch.setattr(Gear, "gear_round", lambda self, deadline, full=True: False)
    monkeypatch.setattr(Gems, "optimize_supports", endless)
    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0]
    payload = make_payload(ctx.request)
    started = clock.now()
    result = optimize_task(engine, None, payload, skeleton.as_dict(), 8, seed=1)
    took = clock.now() - started
    assert seen["deadline"] == started + 8 and seen["stop_at"] == pytest.approx(started + 8 + STOP_GRACE_MIN), seen
    # stopped at the first evaluation past the stop, not at the step's own end 60 s on
    assert "finished" not in seen and seen["late"] == 1, seen
    assert took < 8 + STOP_GRACE_MIN + 5, took
    assert took == pytest.approx(8 + STOP_GRACE_MIN + 0.25), took
    assert result["overrun"].get("supports") == pytest.approx(STOP_GRACE_MIN + 0.25), result["overrun"]
    assert result["score"] > float("-inf") and result["state"]["equipped"]


# (FIX186B) how far the settle Search.run ends with may move a stopped tree step's score (below: 0.0019 measured on
# settle-1 90e0810aa, POE2T33981); five times that, far under one passive's worth (the step's +22 here)
SETTLE_SLACK = 0.01


@pytest.mark.own_pob_engine  # its PoB calls differ run to run (PERF6, POE2T2622 against POE2T2623)
def test_a_tree_step_the_hard_stop_cuts_keeps_the_passives_it_took(engine, monkeypatch):
    """The stop goes back to the tree's last kept passive (Search.checkpoint), not to the step's start: a probe's tree
    step cut by the stop lost all it had allocated, and the five lines of a gate run started round 1 at 7.8K
    (POE2T225, x0.46). On the test's own clock (StepClock): the real tree step gets 3 s of it at a quarter of a second
    a clock reading (the same few passives on any PC), then a what-if hangs."""
    from builder.search.gems import Gems
    from builder.search.inner import STOP_GRACE_MIN, optimize_task
    from builder.search.skeletons import enumerate_skeletons
    from builder.search.tree import Tree

    ticks = StepClock(monkeypatch)
    grow, seen = Tree.grow, {}

    def grow_then_hang(self, deadline):
        if "grown" in seen:
            return grow(self, deadline)
        seen["before"] = self.build.score
        ticks.per_read = 0.25
        grow(self, min(deadline, clock.now() + 3))
        ticks.per_read = 0.0
        seen["grown"], seen["stop_at"] = self.build.score, self.build.stop_at
        seen["grown_nodes"] = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}
        until = clock.now() + 60  # then a long what-if that never looks at the clock
        while clock.now() < until:
            ticks.advance(0.25)
            self.build.refresh()
        seen["finished"] = True

    monkeypatch.setattr(Gear, "gear_round", lambda self, deadline, full=True: False)
    monkeypatch.setattr(Gems, "optimize_supports", lambda self, deadline, *args: False)
    monkeypatch.setattr(Tree, "grow", grow_then_hang)
    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0]
    started = clock.now()
    result = optimize_task(engine, None, make_payload(ctx.request), skeleton.as_dict(), 8, seed=1)
    took = clock.now() - started
    assert took < 8 + STOP_GRACE_MIN + 5, took
    assert seen.get("stop_at") == pytest.approx(started + 8 + STOP_GRACE_MIN) and "finished" not in seen, seen
    assert "tree" in result["overrun"], result["overrun"]
    assert seen["grown"] > seen["before"], seen
    # What the stop must keep is the PASSIVES the cut step took (Search.checkpoint), all of them
    kept = {n["id"] for n in engine.call("allocatedNodes")["nodes"]}
    assert seen["grown_nodes"] and seen["grown_nodes"] <= kept, (sorted(seen["grown_nodes"] - kept), len(kept))
    # (FIX186B, TRAIN186A's FIX REQUEST 18 Dec 22:40) and its score, up to the settle Search.run ends with: the tree
    # step's reading is taken before the conditions follow its last passives. Since SETTLE1 (gems.SETTLED_INCUMBENT) that
    # final resolve keeps the calculated skill in its own settled state, so the result ends at the build at rest: on
    # settle-1 90e0810aa the stop came back to exactly the grown -85.733806, the final resolve settled it to -85.735686,
    # and four more resolves move nothing (probe POE2T33981); with POE2_SEARCH_SETTLED_INCUMBENT=0 the run ends on the
    # same -85.735686 (POE2T33982: there the grown reading was already settled). The 0.0019 is that settle, not a loss
    assert result["score"] >= seen["grown"] - SETTLE_SLACK, (result["score"], seen["grown"], seen["before"])


def test_a_whole_run_fits_the_time_it_was_given(engine, monkeypatch):
    """The user's minutes are the whole run, finalize's export and reload check included. Here the pool gets fewer
    workers than asked for (in the PC queue it gets the LuaJIT slots still free): planned on the workers asked for,
    the run's searches went in two waves and every stage took twice its time (a 600 s gate run, about 966 s).

    What fails this test is the plan, which no PC's speed changes (PERF9, 13 Nov 2026): every batch of searches is
    planned on the pool the run got, a skeleton's extra searches never make a batch need another wave of the pool, and
    the search seconds the batches were given, wave by wave, fit the run's time less finalize's share. The run's real
    seconds are still measured against the user's limit (13 Nov: 45 s x 1.1 + 5 s for the engines' start + 20 s for a
    shared, busy PC), but a run over it is a warning in the suite's summary, not a failure (the user, 13 Nov ~19:25:
    "Make it a warning"): on a busy PC a run with a sound plan took 55-65 s and more, and the plan checks above catch
    the faults the limit was for."""
    import json
    import math
    import time
    import warnings

    from builder.pob import slots
    from builder.search import run as run_module
    from builder.search.run import Run, optimize

    monkeypatch.setattr(slots, "free", lambda: 2)
    batches, events = [], []
    send = Run._tasks

    def noted(self, pool, tasks):
        batches.append({"planned_on": self.workers, "pool": pool.size, "tasks": len(tasks),
                        "skeletons": len({json.dumps(task[1]["skeleton"], sort_keys=True, default=str) for task in tasks}),
                        "seconds": max(task[1]["seconds"] for task in tasks), "left": round(self.remaining(), 1)})
        return send(self, pool, tasks)

    monkeypatch.setattr(Run, "_tasks", noted)
    request = BuildRequest(class_name="Huntress", ascendancies=["Ritualist"], level=90, main_skill="Explosive Spear",
                           budget={"gear_tier": "endgame"}, objective="boss")
    started = time.perf_counter()
    result = optimize(request, workers=3, seconds=45, on_event=events.append)
    took = time.perf_counter() - started
    assert result["status"] != "invalid" and result.get("code")
    assert result["workers"] == 2  # planned on the pool it got
    assert batches, events
    for batch in batches:
        assert batch["planned_on"] == batch["pool"] == 2, batches
        # one wave of the pool unless there are more skeletons than workers: never a second wave for replicas
        assert math.ceil(batch["tasks"] / batch["pool"]) == math.ceil(batch["skeletons"] / batch["pool"]), batches
    finalize = min(run_module.FINALIZE_MAX, max(run_module.FINALIZE_SHARE * 45, run_module.FINALIZE_WRAP + 5.0))
    planned = sum(math.ceil(batch["tasks"] / batch["pool"]) * batch["seconds"] for batch in batches)
    assert planned <= 45 - finalize + 1e-6, (planned, batches)
    # 5 s for the two engines' start, and 20 s for a shared, busy PC (the user, 13 Nov: "can it not just add 20
    # seconds"; under load it took 55-65 s against the old 54.5 s in five lanes' runs)
    if took >= 45 * 1.1 + 25:
        warnings.warn(f"test_a_whole_run_fits_the_time_it_was_given: a 45 s run took {took:.1f} s (limit {45 * 1.1 + 25:.1f} s); "
                      f"its plan fits its time ({planned:.1f} s of searches in {len(batches)} batch(es) on {batches[0]['pool']} "
                      "workers), so the PC was busy or a stage ran past its own seconds: rerun it alone on a quiet PC to tell")


def test_a_lines_requirement_raises_go_on_with_its_state(engine):
    """A line's next task carries on its raise count: counted from 0 again, every task's second raise cleared and regrew
    the passive tree (Search._ascend), so gate 4's lines spent each task regrowing it (POE2T194-197)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0].as_dict()
    payload = make_payload(ctx.request)
    search = Search(engine, None, payload, skeleton, 0)
    search.setup(quests=False)
    search.escalations = 2
    state = search.state()
    later = Search(engine, None, payload, skeleton, 1)
    later.load(state)
    assert later.escalations == 2


def test_a_full_gear_round_stopped_by_its_time_goes_on_from_that_slot(engine):
    """A full gear round capped by its share of the time (inner.GEAR_SHARE) remembers the slot it stopped at, the line's
    next task carries it, and the next full round starts there: on gate 4's 2b75b one full round took all of a 240 s
    task, and no other step ran (POE2T202)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0].as_dict()
    payload = make_payload(ctx.request)
    search = Search(engine, None, payload, skeleton, 0)
    search.setup(quests=False)
    first = list(search.gear.slots)[0]
    search.gear.gear_round(clock.now() - 1.0, full=True)  # out of time before the first slot
    assert search.gear.resume == first
    later = Search(engine, None, payload, skeleton, 1)
    later.load(search.state())
    assert later.gear.resume == first
    later.gear.gear_round(clock.now() - 1.0, full=False)  # a shortlist round leaves it alone
    assert later.gear.resume == first


def test_a_support_trial_taken_back_below_where_it_was_restores_the_build(engine):
    """Setting a group's old gems again after a trial can leave the build lower than before it (the supports step lost
    score on every line of POE2T202's first focus round): then the snapshot goes back, counted in the reverts."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    build = search.build
    group = build.main_group()
    names = [g["name"] for g in group["gems"]]
    snap = build.snapshot()
    search.gems.take_back(group["index"], names, group, snap["score"] + 1.0, snap)
    assert build.reverts.get("support take-back") == 1
    assert abs(build.score - snap["score"]) < 1e-6


def test_an_infused_stat_set_is_no_choice_without_a_source_and_the_result_says_so(engine):
    """Spark's Cold-Infused cast needs a Cold Infusion from a Remnant: chosen by score alone it counted every cast as
    Infused. With no source in the build it's no choice, and the assumptions name what isn't counted."""
    from builder.search.conditions import stat_set_needs
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    # (FIX186B, TRAIN186A's FIX REQUEST 18 Dec 22:15) MECHR14 be69c7f0d put Skyfall's Verisium-Infused set through the
    # same Infusion gate on purpose (conditions.INFUSED_SET; its share: Assumptions.verisium_set_share, tested in
    # test_mechr14_verisium_set): it needs a source too now. A label naming no Infusion still needs none
    assert stat_set_needs("Cold-Infused") == [None] and stat_set_needs("Verisium-Infused") == [None]
    assert stat_set_needs("Default") == []
    ctx = context(main_skill="Spark")
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    group = search.build.main_group()
    labels = [label for skill in group["skills"] for label in skill.get("statSets") or []]
    assert "Cold-Infused" in labels
    assert not search.conditions.allows("Cold-Infused") and not search.conditions.allows("Cold-Infused", ("x",))
    _, notes = search.assumptions.wanted()
    assert any("Cold-Infused cast not counted" in n["label"] for n in notes)


def test_an_infused_stat_set_counts_at_the_share_of_casts_its_source_covers(engine):
    """With Frost Bomb in the build (Cold Infusions, one per 6 s cooldown) Spark's Cold-Infused set is a choice, its
    damage counted as plain + share x the Infused gain, share = Infusions per second / casts per second."""
    from builder.search.assumptions import REMNANT_SOURCES
    from builder.search.inner import Search
    from builder.search.objective import main_dps
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark")
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    # (TESTFIX1) Mana paid, as MECHD24 did for the other engine tests on bare builds (69a2d6a8d): this bare Spark sustains
    # x0.178 of its casts on Mana (the Mana-cap model, MECHD30's 26a5c8887 on), and the cut differs between the blended
    # state and the every-cast-Infused one, so blended / raw read 0.628 against factor x (1 - busy) 0.564 (POE2T19509;
    # TRAIN172's NEW, every train since). Paid: 0.5614 vs 0.5638 and share 0.2784 vs 0.2778 (POE2T19509). This tests the
    # Infused share, not Mana
    pay_mana(search)
    build, assumptions = search.build, search.assumptions
    build.set_group(gems=[{"name": "Frost Bomb", "level": 20, "quality": 0}])
    search.gems.choose_active_skill()
    speed = build.call("stats", fields=["Speed"])["Speed"]
    infused = assumptions.infused
    if infused is None:  # the plain cast won: the reason names the source and the share
        assert "Frost Bomb" in assumptions.infused_skipped["Cold-Infused"]
        return
    assert infused["label"] == "Cold-Infused" and "Frost Bomb" in infused["basis"]
    supply = REMNANT_SOURCES["Frost Bomb"][0]
    from builder import rules10

    if rules10.on():  # (TRAIN 171: MECHBB3's 1.0 cooldown-at-the-effect cycle, 1.0.0 line 854: a use every use + 6 s)
        fb = next(g for g in build.groups() if any(x["name"] == "Frost Bomb" for x in g.get("gems") or []))
        row = next(r for r in build.call("useRates", indices=[fb["index"]])["rates"] if r.get("name") == "Frost Bomb")
        supply = 1 / (1 / supply + 1 / row["castRate"])
    assert infused["share"] == pytest.approx(min(1.0, supply / speed), rel=0.05)
    blended = main_dps(build.stats)
    _, notes = assumptions.wanted()
    assert any("share of casts that are Cold-Infused" in n["label"] for n in notes)
    # (MECH46: pressing Frost Bomb for its Infusions takes its cast time from Spark's casts)
    busy = next(n["value"] for n in notes if n["label"] == "Time pressing Remnant skills")
    assert busy > 0
    assumptions.infused = None
    assumptions.apply()
    raw = main_dps(build.stats)  # every cast Infused, PoB's own number, no press time
    assert raw > blended and blended / raw == pytest.approx(infused["factor"] * (1 - busy), rel=0.02)


def test_a_skill_tried_on_an_infused_set_and_not_chosen_goes_back_to_its_plain_cast(engine, monkeypatch):
    """A stat set stays on its skill when another skill of the group becomes the calculated one, and Full DPS counts
    it: 2b75e (POE2T244) delivered Mana Flare as the main skill with Ice Nova left Cold-Infused from its trial, every
    cast Infused with no source (2,267,697 against 741,063 plain). Here the lowest DPS scores best, so Mana Flare wins
    and Spark's Infused trial loses."""
    from builder.search.inner import Search
    from builder.search.objective import main_dps
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark")
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    build, assumptions = search.build, search.assumptions
    main = build.main_group()
    build.set_group(index=main["index"], gems=[{"name": "Spark", "level": 20, "quality": 0},
                                               {"name": "Mana Flare", "level": 20, "quality": 0}])
    build.set_group(gems=[{"name": "Frost Bomb", "level": 20, "quality": 0}])
    monkeypatch.setattr(assumptions, "infusion_share", lambda element, ailments: (0.5, "half"))
    monkeypatch.setattr(build.objective, "score", lambda stats: -main_dps(stats))
    # (SEARCH39: the choice reads Objective.choice_key, so it is inverted the same way)
    monkeypatch.setattr(build.objective, "choice_key", lambda stats: (True, 0.0, -main_dps(stats)))
    search.gems.choose_active_skill()
    group = build.main_group()
    assert group["mainActiveSkill"] == 2 and assumptions.infused is None and "Cold-Infused" in assumptions.infused_skipped
    full = build.call("stats", fields=["FullDPS"])["FullDPS"]
    chosen = group["mainActiveSkill"]
    build.set_group(index=group["index"], mainActiveSkill=1, statSet=1)  # Spark on its plain cast, explicitly
    build.set_group(index=group["index"], mainActiveSkill=chosen)
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] == pytest.approx(full)


def test_a_support_sweep_where_nothing_changes_the_score_keeps_no_shortlist(engine, monkeypatch):
    """Explosive Transmutation's first sweep ran before that build's Remnant source (Into the Breach) was in: every support scored exactly the
    same, and the shortlist kept was the alphabet's first names (POE2T206, 216). Such a sweep keeps none, so the
    next round sweeps again; a sweep that ranks something keeps its shortlist."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    build, gems = search.build, search.gems
    monkeypatch.setattr(build, "gem_deltas", lambda cases, **kw: [(build.score, {}) for _ in cases])
    # (MECH97: discover's real trials are not what-ifs; since the boss is on Full Life while its Energy Shield goes,
    # Ambush really gains here, POE2T5120: so they're stubbed too, for a sweep where nothing changes the score)
    monkeypatch.setattr(gems, "discover", lambda *a, **kw: [])
    assert not gems.supports_round(full_sweep=True)
    assert gems.shortlist is None
    monkeypatch.setattr(build, "gem_deltas", lambda cases, **kw: [(build.score - 0.1 * i, {}) for i, _ in enumerate(cases)])
    gems.supports_round(full_sweep=True)
    assert gems.shortlist


def test_only_a_skill_that_spends_glory_switches_on_the_glory_condition(engine, monkeypatch):
    """The Glory conditions (Call Upon the Deep, Thrill of the Fight; GlorySkill until COV14) matched any active skill
    whose description says "Glory", so skills that build or mention Glory without spending it switched them on: an
    overcount. They need the usage rule's active_skill_requires_X_glory. Since COV14 they are shares from the build's
    Glory skill uses (models.glory_uses), not on at one use per 6 s."""
    from builder.search import models
    from builder.search.assumptions import Assumptions
    from builder.search.usage import GLORY, usage_rules

    ctx = context(main_skill="Explosive Spear")
    engine.call("newBuild")
    build = Build(engine, ctx, Objective(ctx))
    rules = usage_rules(build)
    named = [n for n, g in ctx.all_gems.items() if re.search(r"\bGlory\b", g.get("description") or "")
             and not g.get("support")]
    spenders = [n for n in named if GLORY in ((rules.get(n) or {}).get("stats") or {})]
    others = [n for n in named if n not in spenders]
    print("Glory spenders:", spenders, "| mention Glory only:", others)
    assert spenders
    assumptions = Assumptions(build)
    glory = {"GloryUsesPast6s", "GloryBuff6s"}
    # this bare build makes no Glory (models.glory_uses): nothing counted
    assert not glory & set(assumptions.ledger_conditions([{"name": spenders[0], "disabled": False}])[0])
    monkeypatch.setattr(models, "glory_uses", lambda names, stats, main, *more: (1 / 7, "one per 7 s"))
    assert glory <= set(assumptions.ledger_conditions([{"name": spenders[0], "disabled": False}])[0])
    assert assumptions.ledger_shares["GloryUsesPast6s"] == round(600 / 7)  # (was off: slower than one per 6 s)
    for name in others:
        assert not glory & set(assumptions.ledger_conditions([{"name": name, "disabled": False}])[0])


def test_ledger_corrections_on_runes_reach_pob(engine):
    """builder/ledger/items.py through a real engine: a rune line PoB can't parse ("10% chance for Slam Skills ... an
    additional Aftershock", Ancient Rune of the Titan) arrives as its ledger stand-in, which PoB parses; a rune line a
    `pob_wrong` entry corrects (Legacy of Keeper of the Arc's "Take 20% less Damage over time") stays switched off
    after PoB rebuilds the rune lines, and its correction is parsed."""
    from builder.search.rares import with_runes

    ctx = context(main_skill="Boneshatter")
    engine.call("newBuild")
    mace = with_runes(f"Rarity: Rare\nOptimizer Weapon 1\n{base_of(ctx, 'Two Hand Mace')['name']}\nItem Level: 82\n"
                      "Implicits: 0\n+10 to Strength\nSlam Skills have 16% more DPS while wielding a Mace\n"
                      "Slam Skills have 12% more DPS while Shapeshifted", ["Ancient Rune of the Titan"] * 2)
    engine.call("equip", slot="Weapon 1", raw=mace, fields=[])
    helmet = with_runes(f"Rarity: Rare\nOptimizer Helmet\n{base_of(ctx, 'Helmet')['name']}\nItem Level: 82\n"
                        "Implicits: 0\n+10 to Strength", ["Legacy of Keeper of the Arc"])
    engine.call("equip", slot="Helmet", raw=helmet, fields=[])
    mods = engine.call("itemMods")
    weapon = {l["line"]: l for l in mods["Weapon 1"]["lines"]}
    # an Aftershock is a second hit, so a second ailment application, not a bigger one (AUDIT8 A8-1): "more DPS"
    assert weapon["Slam Skills have 20% more DPS"]["supported"] and weapon["Slam Skills have 20% more DPS"]["kind"] == "explicit"
    assert weapon["Slam Skills have 16% more DPS while wielding a Mace"]["supported"]  # aftershock-chance-mace's form
    assert weapon["Slam Skills have 12% more DPS while Shapeshifted"]["supported"]  # aftershock-chance-shapeshift's
    head = {l["line"]: l for l in mods["Helmet"]["lines"]}
    assert head["10% less Damage over Time taken"]["supported"] and head["10% less Damage taken from Hits"]["supported"]
    xml = engine.call("exportXml")["xml"]
    off = [l for l in xml.splitlines() if "Take 20% less Damage over time" in l]
    assert off and all("{disabled}" in l for l in off)


def test_a_staff_with_a_focus_requires_instruments_of_power(engine):
    """A skeleton whose off hand a passive allows (game_rules.yaml off_hand.passive_exceptions) has the search
    allocate that passive, and its off-hand slot takes the Focus."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", offhand="focus", weapon_type="Staff"))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    assert skeleton.requires_passive == "Instruments of Power"
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    assert "Instruments of Power" in search.tree.required_names
    assert search.gear.slots["Weapon 2"].types == ("Focus",)


def test_a_talisman_holds_only_a_non_unique_sceptre_with_lord_of_the_wilds(engine):
    """Lord of the Wilds lets a Talisman hold "a non-Unique Sceptre" (game_rules.yaml off_hand.passive_exceptions):
    the search allocates the keystone and the off-hand slot offers Sceptres but none of the unique ones."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Furious Slam", offhand="weapon", ascendancies=["Shaman"],
                                        budget={"ssf": True}))  # SSF: uniques offered unpriced
    ctx = Context(payload)
    skeleton = enumerate_skeletons(ctx, ["Furious Slam"])[0][0]
    assert (skeleton.weapon, skeleton.offhand, skeleton.requires_passive) == ("Talisman", "Sceptre", "Lord of the Wilds")
    assert any(o.unique for o in ctx.item_options["Sceptre"])  # the game has unique sceptres to keep out
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    assert "Lord of the Wilds" in search.tree.required_names
    gear = search.gear
    assert gear.slots["Weapon 2"].types == ("Sceptre",) and gear.slots["Weapon 2"].non_unique
    options = gear.options("Weapon 2")
    assert options and not any(o.unique for o in options)
    sceptre = next(o for o in ctx.item_options["Sceptre"] if o.unique)
    assert gear.slot_for(sceptre) is None
    held = search.build.equipped.get("Weapon 2")
    assert held is None or not held.unique


def test_spear_throw_from_a_plain_spear_is_the_main_skill(engine):
    """A Spear Throw skeleton granted by any Spear ("base:Spear"): the setup holds a non-unique spear and PoB's
    default-attack group for Spear Throw becomes the main group."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spear Throw", ascendancies=["Amazon"]))
    skeleton = next(s for s in enumerate_skeletons(Context(payload), ["Spear Throw"])[0] if s.granted_by == "base:Spear")
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    weapon = search.build.equipped.get("Weapon 1")
    assert weapon is not None and weapon.type == "Spear" and not weapon.unique
    assert not any("didn't appear" in p for p in search.problems), search.problems
    main = [g for g in search.build.groups() if g["main"]]
    assert main and any(s["name"] == "Spear Throw" for s in main[0]["skills"])


@pytest.mark.parametrize("skill, ascendancy, bases", [
    ("Wither", "Infernalist", {"Primordial Wand"}),  # no unique grants it
    ("Chaos Bolt", "Infernalist", {"Critical Wand", "Frigid Wand", "Torture Wand", "Withered Wand"}),
    # (PoB's gem is "Skeletal Warrior"; the item line and PoB's grantedEffect say "Skeletal Warrior Minion", COV5)
    ("Skeletal Warrior Minion", "Infernalist", {"Aromatic Sceptre", "Devotional Sceptre", "Devouring Sceptre",
                                                "Hallowed Sceptre", "Lupine Sceptre", "Ochre Sceptre", "Pious Sceptre",
                                                "Rattling Sceptre"}),
])
def test_a_skill_some_wand_bases_grant_is_the_main_skill(engine, skill, ascendancy, bases):
    """A "bases:Wand" skeleton: the main-hand slot offers only the bases whose implicit grants the skill, the setup
    holds one, and PoB's group for the granted skill becomes the main group."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=skill, ascendancies=[ascendancy]))
    skeleton = next(s for s in enumerate_skeletons(Context(payload), [skill])[0] if s.granted_by.startswith("bases:")
                    and s.weapon == s.granted_by.split(":")[1])  # (the main hand; the off hand: the Malice test below)
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    from builder import rules10

    if rules10.on() and skill == "Chaos Bolt":  # (ITEMS14, as test_search.py: under the 1.0 rules the Frigid Wand grants
        bases = bases - {"Frigid Wand"}  # Shard of Winter, game-27335028/Data/Bases/wand.lua 82; items10.implicit_10)
    assert search.gear.slots["Weapon 1"].bases == tuple(sorted(bases))
    options = search.gear.options("Weapon 1")
    assert options and {o.base for o in options} <= bases and not any(o.unique for o in options)
    weapon = search.build.equipped.get("Weapon 1")
    assert weapon is not None and weapon.base in bases
    assert not any("didn't appear" in p for p in search.problems), search.problems
    main = [g for g in search.build.groups() if g["main"]]
    assert main and any(s["name"] == skill for s in main[0]["skills"])


def test_compose_requiem_from_the_last_lament_is_the_main_skill(engine):
    """The Last Lament grants "Compose Requiem", PoB's gem "Requiem" (baseTypeName "Compose Requiem"; its effects are
    "Compose Requiem", the ammo, and "Requiem", the shots): the skeleton holds the unique and PoB's group for it is the
    main group (COV5; before, the search said the name didn't match)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Compose Requiem", ascendancies=["Witchhunter"]))
    skeleton = enumerate_skeletons(Context(payload), ["Compose Requiem"])[0][0]
    assert skeleton.granted_by == "unique:The Last Lament"
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    weapon = search.build.equipped.get("Weapon 1")
    assert weapon is not None and weapon.unique and weapon.name == "The Last Lament"
    assert not any("didn't appear" in p for p in search.problems), search.problems
    main = [g for g in search.build.groups() if g["main"]]
    names = {s["name"] for s in main[0]["skills"]} if main else set()
    print("main group skills:", names)
    assert "Compose Requiem" in names
    # COVC11: counted at its share, not barred: the press hook caps the group's Requiem shot at 12 / 42 of PoB's rate
    from builder.search.usage import Usage
    gem = next(g["name"] for g in main[0]["gems"] if not g["support"])
    assert gem == "Requiem" and Usage(search.build, None).blockers(gem) == []
    # COVC12: the bridge's usage rule carries the fill rate and duration (before, only the 100 anguish: rate 0, no cap)
    from builder.search.assumptions import usage_rules
    stats = usage_rules(search.build)["Requiem"]["stats"]
    assert {"rapidshot_requiem_number_of_stacks_per_minute", "rapidshot_requiem_active_duration_ms"} <= set(stats)
    # COVC12 (gems-active-batch8.yaml): the shot fires freely (PoB gave it 0 bolts, so speed 0) and the ammo effect
    # deals no damage (PoB scored it as a crossbow attack), so the shot is the calculated skill, with a real rate
    skills = [s["name"] for s in main[0]["skills"]]
    assert skills[(main[0].get("mainActiveSkill") or 1) - 1] == "Requiem"
    rate = search.build.call("useRates", indices=[main[0]["index"]])["rates"][0]
    assert rate["name"] == "Requiem" and rate["speed"] > 0
    cap = search.assumptions.press_caps(main, {main[0]["index"]}).get(main[0]["index"])
    assert cap is not None and cap.how.startswith("anguish: the Requiem up 29%")
    assert abs(cap.uses / rate["speed"] - 12 / 42) < 1e-6
    mods, notes = search.assumptions.main_cap(main[0], "Requiem")
    assert mods and abs(mods[0]["value"] - 100 * (12 / 42 - 1)) < 0.01 and notes[0]["value"] == "x0.286"


def test_an_off_hand_sceptres_skill_can_be_the_main_skill(engine):
    """A Wand + Sceptre skeleton for Malice (Omen Sceptre): the off-hand slot keeps to the granting base and PoB grants
    the skill from Weapon 2 (CalcSetup 1214-1250 adds every slot's grantedSkills; COV5)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Malice", ascendancies=["Infernalist"]))
    skeleton = next(s for s in enumerate_skeletons(Context(payload), ["Malice"])[0]
                    if s.granted_by == "bases:Sceptre" and s.weapon == "Wand")
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    assert search.gear.slots["Weapon 2"].bases == ("Omen Sceptre",)
    offhand = search.build.equipped.get("Weapon 2")
    assert offhand is not None and offhand.base == "Omen Sceptre"
    assert not any("didn't appear" in p for p in search.problems), search.problems
    main = [g for g in search.build.groups() if g["main"]]
    assert main and any(s["name"] == "Malice" for s in main[0]["skills"])


def test_source_lines_give_a_ranged_unique_line_rolled(engine):
    """COVD1: sourceLines passed a unique's line as written, "Hits Break (30-50) Armour", so the models' and conditions'
    number regexes (conditions.ARMOUR_BREAK_LINE here) missed it. It now gives the rolled line, as PoB's own mod list
    does (itemLib.applyRange at the item's range, PoB's default 0.5 for none)."""
    from builder.search.conditions import ARMOUR_BREAK_LINE

    engine.call("newBuild")
    engine.call("equip", slot="Weapon 1", raw="Rarity: Unique\nWylund's Stake\nSmithing Hammer\nImplicits: 0\n"
                                             "+(10-20) to Strength\nHits Break (30-50) Armour")
    texts = [line["text"] for line in engine.call("sourceLines")["lines"] if line["source"] == "item:Weapon 1"]
    print(texts)
    assert "Hits Break 40 Armour" in texts and "+15 to Strength" in texts
    assert not any("(" in t for t in texts)
    assert any(ARMOUR_BREAK_LINE.search(t) for t in texts)


def test_the_support_rebuild_runs_once_per_task_and_never_lowers_the_score(engine):
    """gems.rebuild_main (2b75d, POE2T645: three of five round-2 tasks stuck where the better set was three supports
    away): after the main group's full sweep, sets rebuilt around the sweep's best new names are kept only if better;
    it runs once per task, and the group keeps at most SUPPORT_SLOTS supports with no two of one family."""
    from builder.search.context import SUPPORT_SLOTS
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    build, gems = search.build, search.gems
    assert not gems.rebuild_main(clock.now() + 600)  # no sweep yet: nothing to rebuild from
    gems.supports_round(full_sweep=True)
    assert gems.swept_ranking
    before = build.score
    gems.rebuild_main(clock.now() + 600)
    assert build.score >= before - 1e-9 and gems.rebuilt
    assert not gems.rebuild_main(clock.now() + 600)
    group = build.main_group()
    supports = [g["name"] for g in group["gems"] if g["support"]]
    assert len(supports) <= SUPPORT_SLOTS
    families = [f for n in supports for f in gems.families(n)]
    assert len(families) == len(set(families))


def test_a_restore_gives_back_its_snapshots_score(engine):
    """Build.restore puts back the search's scoring state with the XML (Build.snapshot_state): finalize's supports guard
    ended 0.021-0.033 ln under its snapshot in POE2T730-732 because the uptime weights and assumed mods stayed as the
    swept build had them. A restore counts its drift (inner.restore_drift); the requirement weights stay as they are."""
    from builder.search.inner import Search, restore_drift
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    build = search.build
    snap = build.snapshot()
    build.objective.uptime_factor *= 0.5
    build.objective.life_factor *= 0.8
    build.objective.multipliers["test floor"] = 4.0
    build.refresh()
    assert build.score < snap["score"] - 0.1
    build.restore(snap)
    assert build.score == pytest.approx(snap["score"], abs=1e-6)
    assert build.objective.multipliers["test floor"] == 4.0  # (an escalation isn't undone)
    drift = restore_drift(build)
    assert drift["restores"] >= 1 and drift["drifted"] == 0


def test_a_flask_up_part_of_the_fight_is_weighed_at_its_share(engine):
    """MECHC5's spec (SEARCH5): the slot stays on, Search.part_time lists it, weigh_uptimes weighs it (one recalculation
    with the slot off, then on again) and the flask report says it counted at its share."""
    from builder.search.gear import FLASK_ON, FLASK_WHOLE
    from builder.search.inner import FLASK_VAR, Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark")
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    gear = search.gear
    option = next(o for o in gear.options("Flask 2") if not o.unique)
    info = gear.flask_info([option.raw])[0]
    gear.charges = gear.charges.__class__(flask=1.0, mana_cost=10_000.0)
    one = gear.share("Flask 2", info, option.raw)
    assert one > 0
    gear.charges = gear.charges.__class__(flask=0.5 / one, mana_cost=10_000.0)
    share = gear.share("Flask 2", info, option.raw)
    assert FLASK_ON <= share < FLASK_WHOLE and gear.counts("Flask 2", info, option.raw)
    gear.put("Flask 2", option)
    effects = search.part_time()
    var = f"{FLASK_VAR}Flask 2:{option.name}"
    assert effects[var][0] == pytest.approx(share)
    search.weigh_uptimes()
    assert any(row["var"] == var and row["uptime"] == pytest.approx(share) for row in search.uptime_rows)
    assert search.build.objective.uptime_factor <= 1.0 + 1e-9
    xml = engine.call("exportXml")["xml"]  # switched back on after the recalculation without it
    assert any('name="Flask 2"' in t and 'active="true"' in t for t in re.findall(r"<Slot [^>]*>", xml))
    search.follow_uptimes()
    row = next(r for r in gear.flask_report() if r["slot"] == "Flask 2")
    assert row["counted"] and row["part_time"]


def test_poison_spores_pustule_explosion_is_held_to_one_a_fuse(engine):
    """Poison Spores' Pustule Explosion (COVC12, POE2T1425: PoB 1.2 explosions/s): the game allows one Pustule per enemy,
    bursting after its 15 s fuse, so its damage is held to (1 / fuse) / PoB's rate (MECHB10). The bridge rates the
    Spores skill beside the group's calculated one (useRates actives) and gives PoB's Detonation Time."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    group = next(g for g in build.groups() if g["main"])
    gems = [dict(x, level=20) for x in group["gems"] if not x["support"]] + [
        {"name": "Poison Spores", "support": True, "level": 1, "quality": 0, "enabled": True}]
    build.call("setGroup", index=group["index"], gems=gems)
    group = next(g for g in build.groups() if g["index"] == group["index"])
    spores = next(i for i, s in enumerate(group["skills"], start=1) if s["name"] == "Poison Spores")
    build.call("setGroup", index=group["index"], mainActiveSkill=spores, statSet=2)  # (the Pustule Explosion)
    build.call("setGroup", index=group["index"], mainActiveSkill=1)  # (Lightning Arrow calculated; Spores keeps set 2)
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    assert models.pustule_groups(found) == [group["index"]]
    rate = build.call("useRates", indices=[group["index"]], actives=[spores])["rates"][0]
    print("Spores rate:", rate)
    assert rate["name"].startswith("Poison Spores") and rate["speed"] > 0 and abs(rate["detonationTime"] - 15) < 1e-6
    # (MECHB16) the granted Explosion takes the supported skill's level (bridge installGrantedLevel; poe2db: "copy the
    # Level of the Gem it is Socketed in"): Lightning Arrow at 20, so level 20's 969, not the support's own level 1's 2
    assert rate["storedPoisonPerPercent"] == 969 and rate["storedPoisonMaxMore"] == 300, rate
    assert build.call("useRates", indices=[group["index"]])["rates"][0]["name"].startswith("Lightning Arrow")  # (put back)
    mods, notes = search.assumptions.pustule_cap(found)
    share = 1 / 15 / rate["speed"]
    assert mods[0] == models.raw_mod("DPS", "MORE", 100 * (share - 1), "Poison Spores"), mods  # (then any stored line)
    assert notes[0]["value"] == f"x{share:.3f}"

def test_tornado_copies_read_tornado_shots_level_and_use_rate(engine):
    """(MECHB17) The Tornado Shot hook reads the gem's level stats from PoB (8 hits, -41% at level 20) and its own use
    rate (useRates), and gives a 4-arrow volley its gain."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    group = next(g for g in build.groups() if g["main"])
    gems = [dict(x, level=20) for x in group["gems"] if not x["support"]] + [
        {"name": "Tornado Shot", "support": False, "level": 20, "quality": 0, "enabled": True}]
    # (R10 MODEL23, TRAIN179B 01:15) the scored set pinned: which of Lightning Arrow's sets the search scores is its own
    # choice (since MODEL20's passes it picks the Beam set on this skeleton; GEM32's LONE_BOSS_SETS scales a Beam-scored
    # use to the arrow's damage), and the fed ProjectileCount stands for the scored set's arrows. Set 1 is the
    # "Projectile" set (the 1.0 overlay's LightningArrowPlayer statSets[1]), the arrow fired at the Tornado
    build.call("setGroup", index=group["index"], gems=gems, statSet=1)
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Lightning Arrow")
    assert main.stat_set == "Projectile", main.stat_set
    # (MECHC39) the boss's Chill and Freeze slow Tornado Shot's use rate (useRates) but not the fixed Speed 2.0 fed
    # below: read both unslowed
    build.call("setAssumptions", mods=[m for m in search.assumptions.mods if m.get("tag") != "BossChill"], fields=[])
    mods, notes = search.assumptions.tornado_copies(found, main, {"ProjectileCount": 4, "Speed": 2.0})
    print(notes)
    assert "8 arrows" in notes[0]["basis"] and "-41% more" in notes[0]["basis"], notes
    assert len(mods) == 1 and mods[0]["skill"] == "Lightning Arrow" and mods[0]["scale"] > 0, mods
    # The Beam set scored (statSets[2]): its beams are made where the arrow hits, not fired at the Tornado, so the
    # arrows counted are the Projectile set's own (models.tornado_fired_count, PoB's setRates), not the fed 4
    build.call("setGroup", index=group["index"], statSet=2)
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Lightning Arrow")
    assert main.stat_set == "Beam", main.stat_set
    mods, notes = search.assumptions.tornado_copies(found, main, {"ProjectileCount": 4, "Speed": 2.0})
    print(notes)
    assert "the scored Beam set's 4 projectiles" in notes[0]["basis"] and "the Projectile set's 1 a use" in notes[0]["basis"]
    # (one arrow a use: its one ring copy at -41% gains nothing over the direct hit, so no mod; POE2T24217)
    assert mods == [] and notes[0]["value"].startswith("x1 (shoot the boss directly)"), (mods, notes)


def test_toxic_growth_explosion_is_held_to_its_pustule_limit(engine):
    """Toxic Growth's Explosion set (MECHB14): PoB rates it at the attack rate; the bridge gives its Pustule Limit
    (number_of_poisonbloom_arrow_bloom_allowed with quality, + AdditionalCooldownUses) and Detonation Time, and the cap
    holds it to Limit / fuse."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    group = next(g for g in build.groups() if g["main"])
    build.call("setGroup", index=group["index"], gems=[{"name": "Toxic Growth", "support": False, "level": 20,
                                                        "quality": 20, "enabled": True}])
    build.call("setGroup", index=group["index"], mainActiveSkill=1, statSet=2)  # (the Explosion)
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    assert models.pustule_groups(found, "Toxic Growth") == [group["index"]], [(s.name, s.stat_set) for s in found]
    rate = build.call("useRates", indices=[group["index"]])["rates"][0]
    print("Toxic Growth rate:", rate)
    assert rate["pustuleLimit"] == 6 and abs(rate["detonationTime"] - 15) < 1e-6 and rate["speed"] > 0.4  # (5 + 20q x 0.05)
    # (MECHB15) the set's stored-Poison stats at gem level 20 (GrantedEffectStatSetsPerLevel: 969; the maximum 300)
    assert rate["storedPoisonPerPercent"] == 969 and rate["storedPoisonMaxMore"] == 300, rate
    mods, notes = search.assumptions.pustule_cap(found)
    # (MECHB44, RESEARCH35 R35-4: of the Limit's 6, those whose burst reaches the default boss a fuse)
    from builder.search import bosses
    # (TRAIN 171: the Limit is models.toxic_growth_limit: 0.5's 6 from PoB, 1.0's 12 + the rows' added Limit, MECHBB1
    # a8dbf31dc, 1.0.0 line 903)
    limit = models.toxic_growth_limit("Toxic Growth", [rate])
    share = models.pustules_on_boss(limit, bosses.hit_radius({"_boss": None})[0]) / 15 / rate["speed"]
    # (MECHB70; the manager's reader rule) x the boss still within the burst a fuse after the cast
    share *= bosses.still_there({"_boss": None}, models.TOXIC_BURST, 15)[0]
    assert mods == [models.raw_mod("DPS", "MORE", 100 * (share - 1), "Toxic Growth")], mods
    assert notes[0]["value"] == f"x{share:.3f}"


def test_rolling_slam_counts_its_first_and_second_slam(engine):
    """Rolling Slam (MECHB15): one use does its First Slam (272% at level 20) and Second Slam (543%); PoB scores one set.
    The bridge's setRates calculates each set on its own and puts the chosen set back; the model adds the other slam."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Rolling Slam", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Rolling Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    group = next(g for g in build.groups() if g["main"])
    position = next(i for i, s in enumerate(group["skills"], start=1) if s["name"] == "Rolling Slam")
    build.call("setGroup", index=group["index"], mainActiveSkill=position, statSet=3)  # (the Second Slam)
    before = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    sets = build.call("setRates", index=group["index"], active=position)["sets"]
    print("Rolling Slam sets:", sets)
    assert [s["label"] for s in sets] == ["Rolling Slam", "First Slam", "Second Slam"]
    first, second = sets[1]["TotalDPS"], sets[2]["TotalDPS"]
    assert 0 < first < second and abs(second - before) <= 1e-6 * before  # (the Second Slam is what PoB scored)
    # (272 / 543 = 0.50, and the Second Slam's "50% more against Heavy Stunned enemies", which PoB applies here: 0.355)
    assert 0.3 < first / second < 0.55
    assert build.call("stats", fields=["TotalDPS"])["TotalDPS"] == before  # (put back)
    main = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"]
                if s["name"] == "Rolling Slam" and not s["disabled"])
    assert main.stat_set == "Second Slam"
    mods, notes = models.multi_set_model(main.name, main.stat_set, sets)
    assert abs(mods[0]["value"] - 100 * first / second) < 1e-2, notes  # (raw_mod keeps 3 decimals)


def test_lucky_spell_crits_are_pobs_own_lucky_on_spell_crits(engine):
    """"N% chance for Spell Damage with Critical Hits to be Lucky" (PoB parses it only in part, so never applies it):
    the bridge makes it PoB's LuckyHitsChance on Spell hits in the crit pass (COV8's patch, POE2T2401; MECHB10). Spark
    with 300% increased spell crit chance and 100% Lucky gains RESEARCH3's chance x crit share x (max-min)/(3(max+min))."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    parsed = engine.call("parseLines", lines=["30% chance for Spell Damage with Critical Hits to be Lucky"])["results"][0]
    assert parsed["supported"] and parsed["parsed"] == [{"flags": 2, "keywordFlags": 0, "name": "LuckyHitsChance",
                                                         "tags": ["Condition:CriticalStrike"], "type": "BASE", "value": 30}]
    ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(index=build.main_group()["index"], gems=[{"name": "Spark", "level": 20, "quality": 0}])
    fields = ["TotalDPS", "CritChance", "LightningStoredCritMin", "LightningStoredCritMax", "LightningStoredCritAvg",
              "LightningStoredHitAvg"]

    def ring(extra: str) -> dict:
        engine.call("equip", slot="Ring 1", raw="Rarity: Rare\nProbe Ring\nAmethyst Ring\n--------\n"
                                                "300% increased Critical Hit Chance for Spells\n" + extra)
        return engine.call("stats", fields=fields)

    base = ring("")
    lucky = ring("100% chance for Spell Damage with Critical Hits to be Lucky\n")
    lo, hi, c = base["LightningStoredCritMin"], base["LightningStoredCritMax"], base["CritChance"] / 100
    share = c * base["LightningStoredCritAvg"] / (c * base["LightningStoredCritAvg"] + (1 - c) * base["LightningStoredHitAvg"])
    expect = 1 + share * (hi - lo) / (3 * (lo + hi))
    print("Lucky spell crits:", lucky["TotalDPS"] / base["TotalDPS"], expect)
    assert expect > 1.01 and abs(lucky["TotalDPS"] / base["TotalDPS"] - expect) < 1e-3
    assert base["LightningStoredHitAvg"] == lucky["LightningStoredHitAvg"]  # (non-crit hits aren't Lucky)


def test_a_new_build_is_scored_against_the_boss_preset(engine):
    """SEARCH6: Search.setup (a build from a skeleton, no seed code) called newBuild only, so it kept PoB's configuration
    (its Pinnacle placeholder resistances); only a seed code's resetConfig set the boss preset's. Now both do."""
    from builder.search import bosses
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark")
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    config = search.build.call("getConfig")["input"]
    from builder.search import boss_hits

    # resetConfig writes args.bossHits first and args.boss over it (bridge.lua), so the boss's own config_vars wins: for
    # the default, the worst-case pinnacle (MECHD5), its hits are each type at the biggest any real preset deals
    # (bosses.worst_hit_sizes), not boss_hits' Arbiter of Ash fallback, which MECHC11's WORST hook replaces in Python.
    name = ctx.request.boss or bosses.DEFAULT  # (None: the bridge's BOSS_HITS_DEFAULT, then BOSS_DEFAULT over it)
    for var, value in {**boss_hits.config_vars(name), **bosses.config_vars(name)}.items():  # resistances, hits per type
        assert config.get(var) == value, var
    if name == bosses.WORST:  # (MECHC31: the highest average hit of any real preset per type, boss_hits.mean_hits)
        for t, size in boss_hits.mean_hits(name).items():
            assert config.get(f"enemy{t}Damage") == round(size), t


def test_freezing_salvo_seals_read_its_level_stats_and_pobs_one_arrow_a_use(engine, monkeypatch):
    """(MECHB18) The Freezing Salvo hook reads the gem's Seal stats from PoB (a Seal every 750 ms, at most 10, one Repeat
    per Seal), and PoB's own DPS is one arrow a use: TotalDPS / (AverageDamage x Speed) is exactly the model's own factor,
    which the setup has already applied (POE2T1058: x2.055 at 1.2 uses/s), so PoB adds no Seal hit of its own."""
    # (MECHC50: this test pins PoB's fixed use speed; the boss's time cuts, red-flash moves and Light Stuns, are off here)
    from builder.search import assumptions as _assumptions
    monkeypatch.setattr(_assumptions, "BOSS_TIME_CUTS", False)
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Freezing Salvo", ascendancies=["Deadeye"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Freezing Salvo"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    pay_mana(search)  # (MECHD24)
    build = search.build
    raw = build.call("activeSkills", levelStats=[models.FREEZING_SALVO])["skills"]
    level = next(s["levelStats"] for s in raw if s["name"] == models.FREEZING_SALVO and s.get("levelStats"))
    assert level[models.SEAL_INTERVAL_STAT] == 750 and level[models.SEAL_MAX_STAT] == 10, level
    assert level[models.SEAL_REPEATS_STAT] == 1, level
    stats = build.call("stats", fields=["Speed", "ProjectileCount", "TotalDPS", "AverageDamage"])
    print(stats)
    main = next(models.Skill.of(s) for s in raw if s["name"] == models.FREEZING_SALVO)
    mods, notes = models.freezing_salvo_model(main, stats, [], level)
    print(notes)
    assert len(mods) == 1 and mods[0]["value"] > 0, mods
    ratio = stats["TotalDPS"] / (stats["AverageDamage"] * stats["Speed"])
    assert abs(ratio - (1 + mods[0]["value"] / 100)) <= 0.005, (ratio, mods, stats)


def test_doom_blast_takes_the_supported_skills_level_in_pobs_damage(engine):
    """(MECHB18, probe POE2T1056) The bridge's installGrantedLevel is what gives Impending Doom's Doom Blast the
    supported skill's level in PoB's own calculation: without it PoB scored it at level 1 (11 damage a hit, against
    349 at level 20). Level 20's base Chaos damage is 304-565 (level 1's: 10-18)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    group = next(g for g in build.groups() if g["main"])
    gems = [dict(x, level=20) for x in group["gems"] if not x["support"]] + [
        {"name": "Impending Doom", "support": True, "level": 1, "quality": 0, "enabled": True}]
    build.call("setGroup", index=group["index"], gems=gems)
    group = next(g for g in build.groups() if g["index"] == group["index"])
    blast = next(i for i, s in enumerate(group["skills"], start=1) if s["name"] == "Doom Blast")
    build.call("setGroup", index=group["index"], mainActiveSkill=blast)
    level = next(s["levelStats"] for s in build.call("activeSkills", levelStats=["Doom Blast"])["skills"]
                 if s["name"] == "Doom Blast" and s.get("levelStats"))
    assert level["spell_minimum_base_chaos_damage"] == 304 and level["spell_maximum_base_chaos_damage"] == 565, level
    stats = build.call("stats", fields=["AverageHit"])
    assert stats["AverageHit"] > 100, stats  # (level 1's base would give ~11 here)


def test_eternal_hunt_is_scored_as_the_wolfs_hunt_and_added_to_the_boss_dps(engine):
    """(MECHB20) PoB scores a minion on its first skill only, so the Azmerian Wolf's Eternal Hunt (1000% of base, 15 s
    cooldown; game files and poe2db) never counted. The bridge's minionSkillHit scores the wolf with the hunt chosen and
    puts the build back; assumptions.eternal_hunt adds 5 wolves' hits per cooldown (MECHB24, the user's play experience;
    "1 wolf / all 7" rows)."""
    from builder.search import models
    from builder.search.assumptions import eternal_hunt
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[{"name": "Azmerian Wolf", "support": False, "level": 20, "quality": 0, "enabled": True}])
    group = next(g for g in build.groups() if any(s["name"] == models.AZMERIAN_WOLF for s in g["skills"]))
    wolf = next(i for i, s in enumerate(group["skills"], start=1) if s["name"] == models.AZMERIAN_WOLF)
    before = build.call("stats", fields=["CombinedDPS"])
    hunt = build.call("minionSkillHit", index=group["index"], active=wolf, skill=models.ETERNAL_HUNT)
    assert hunt.get("name") == "Eternal Hunt" and hunt.get("AverageHit", 0) > 0 and hunt.get("baseDPS", 0) > 0, hunt
    assert hunt["Cooldown"] == pytest.approx(models.ETERNAL_HUNT_COOLDOWN, rel=0.05), hunt
    assert build.call("stats", fields=["CombinedDPS"]) == before  # (the build is put back)
    assert build.call("minionSkillHit", index=group["index"], active=wolf, skill="NoSuchSkill") == {
        "reason": "the minion has no such skill"}
    dps, mods, notes = eternal_hunt(build, None)
    hit = hunt.get("AverageDamage") or hunt["AverageHit"]
    assert dps <= models.ETERNAL_HUNT_HITTING * hit / hunt["Cooldown"] + 1e-6 and notes and notes[0]["confidence"] == "LOW"
    assert "all 7" in notes[0]["basis"] and (not mods or models.added_total(mods) == pytest.approx(dps, abs=0.01))


def test_sacrifice_supplies_corpses_on_a_real_skeleton_build(engine):
    """(MECHB20; MECHC15's finding) On a real Detonate Dead + Sacrifice + Skeletal Warrior Minion build Sacrifice's corpse
    supply (models.sacrifice_corpses) was a silent 0 twice over: PoB gives PoE2's minion gems no limit (the bridge now
    takes the gem's own skill_desired_initial_amount, 2), and Detonate Dead's PoB Speed is corpse_model's own corpse
    rate (0 with no corpses), so the deaths it feeds read 0 (models.own_uses: its base cast time instead)."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Detonate Dead", ascendancies=["Infernalist"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Detonate Dead"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    speed = models.number(build.call("stats", fields=["Speed"])["Speed"])  # (Detonate Dead's, before groups are added)
    for gem in ("Sacrifice", "Skeletal Warrior"):  # (the gem; its skill is "Skeletal Warrior Minion")
        build.call("setGroup", gems=[{"name": gem, "support": False, "level": 20, "quality": 0, "enabled": True}])
    raw = build.call("activeSkills")["skills"]
    warrior = next((s for s in raw if s["name"] == "Skeletal Warrior Minion"), None)
    assert warrior is not None, [s["name"] for s in raw]
    summon = warrior.get("summon") or {}
    assert summon.get("undead") and summon.get("persistent") and models.number(summon.get("limit")) > 0, warrior
    assert not models.number(summon.get("duration")), summon
    # (PoB's limit stat gives PoE2's warriors 0: the bridge takes the gem's own skill_desired_initial_amount, 2)
    assert summon.get("limitFrom") == "desired" and summon["limit"] == 2, summon
    found = [models.Skill.of(s) for s in raw if not s["disabled"]]
    main = next(s for s in found if s.name == "Detonate Dead")
    rate, how = models.sacrifice_corpses(found, main, {"Speed": speed})
    # (PoB's Speed for Detonate Dead is corpse_model's own corpse rate, 0 here: the deaths come from its base cast)
    assert rate > 0 and main.cast_time > 0 and "base" in how, (speed, how[:300], main.cast_time)


def test_skeletons_without_a_count_stat_count_one_each_on_a_real_build(engine):
    """(MECHB20, AUDIT29 A29-2) Only Skeletal Warrior carries a count stat (skill_desired_initial_amount 2): Storm Mages,
    Reavers and the other Skeleton gems carry none in the game files or PoB, so PoB gave them 0 minions and Death Storm,
    Sacrifice's corpses and the minion-death lines read 0. The bridge counts one each (labelled UNVERIFIED)."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Detonate Dead", ascendancies=["Infernalist"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Detonate Dead"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    for gem in ("Sacrifice", "Skeletal Storm Mage", "Skeletal Reaver"):
        build.call("setGroup", gems=[{"name": gem, "support": False, "level": 20, "quality": 0, "enabled": True}])
    raw = build.call("activeSkills")["skills"]
    for name in ("Skeletal Storm Mage Minion", "Skeletal Reaver Minion"):
        summon = next(s for s in raw if s["name"] == name).get("summon") or {}
        assert summon.get("limit") == 1 and summon.get("limitFrom") == "default" and summon.get("skeleton"), (name, summon)
    found = [models.Skill.of(s) for s in raw if not s["disabled"]]
    main = next(s for s in found if s.name == "Detonate Dead")
    rate, how = models.sacrifice_corpses(found, main, {"Speed": 0.0})
    uses, struck, some, storm = models.death_storm(found, main, {"Speed": 0.0})
    assert rate > 0 and "one minion each" in how, how
    assert uses > 0 and struck > 0, storm


def test_unearth_counts_bone_constructs_only_from_the_builds_dead_reviving_minions(engine):
    """(MECHB21, AUDIT28 A28-5) PoB counts one Bone Construct fighting nonstop whatever the corpses (probe POE2T1081). On
    a real Unearth Infernalist with no corpse source the models take it off (its spikes only); with Skeletal Warriors
    and Sacrifice, whose undead Reviving minions die to Unearth's own uses, the constructs alive come from those deaths
    (models.unearth_constructs), with or without Sacrifice counted once (the larger of the two, never their sum)."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Unearth", ascendancies=["Infernalist"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Unearth"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    minion = lambda: models.number(build.call("stats", fields=["Minion.CombinedDPS"]).get("Minion.CombinedDPS"))
    search.assumptions.apply()  # (setup resolves them already; PoB alone counts one construct, 38 DPS: probe POE2T1081)
    note = next(n for n in search.assumptions.active if n["label"].startswith("Unearth's Bone Constructs"))
    assert note["value"] == 0 and minion() == pytest.approx(0.0, abs=1e-6), note
    for gem in ("Sacrifice", "Skeletal Warrior"):
        build.call("setGroup", gems=[{"name": gem, "support": False, "level": 20, "quality": 0, "enabled": True}])
    search.assumptions.apply()
    note = next(n for n in search.assumptions.active if n["label"].startswith("Unearth's Bone Constructs"))
    assert note["value"] > 0 and "dead Reviving" in note["basis"] and minion() > 0, note


def test_pobs_thorns_group_counts_in_no_dps_and_thorns_adds_its_hits(engine):
    """(MECHB22, probe POE2T1087) A Thorns belt makes PoB add its own Thorns group (CalcSetup 2027-2070), whose hit no
    PoB DPS counts (FullDPS unchanged: so no overcount to take out); assumptions.thorns adds its hits on the boss."""
    from builder.search import boss_hits, bosses, models
    from builder.search.assumptions import thorns
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    main = next(g for g in build.groups() if g["main"])
    build.call("setGroup", index=main["index"], fullDPS=True)
    fields = ["FullDPS", "TotalDPS"]
    before = build.call("stats", fields=fields)
    assert thorns(build, None, {}, []) == (0.0, [])
    belt = chr(10).join(["Rarity: RARE", "Probe Cord", "Heavy Belt", "15 to 25 Physical Thorns damage"])
    after = build.call("equip", slot="Belt", raw=belt, fields=fields)["stats"]
    assert after["FullDPS"] == pytest.approx(before["FullDPS"]) and after["TotalDPS"] == pytest.approx(before["TotalDPS"])
    group = next(g for g in build.groups() if g["label"] == models.THORNS_GROUP)
    assert group["fromItem"] and not group["fullDPS"]
    hit = models.thorns_hit(build.call("useRates", indices=[group["index"]])["rates"][0])
    assert hit > 0
    stats = {"_boss": "Arbiter of Ash"}
    dps, notes = thorns(build, None, stats, ["Thorns can Retaliate against all Hits"])
    full = {**stats, **build.call("stats", fields=models.THORNS_FIELDS)}
    # (MECHB29: Blocked hits Retaliate too, the user, 14 Nov: this Titan's shield blocks some)
    retaliating = boss_hits.land_share(full) + boss_hits.block_share(full)
    assert dps == pytest.approx(hit * retaliating / bosses.benefit_skill_time(full))
    assert boss_hits.block_share(full) > 0 and notes and notes[0]["confidence"] == "LOW"
def test_living_bomb_is_a_gem_pob_scores_socketed_at_one_explosion_a_cast(engine):
    """COV26: Living Bomb is a tier 3 gem since 0.3.0 (Context.ITEM_SKILL_GEMS); PoB marks it item-granted but scores it
    socketed as an ordinary gem. PoB has no rule for its seed (no living_bomb stat read in its Modules): it counts an
    explosion every cast (TotalDPS = AverageDamage x Speed), where the game explodes the one seed only after the boss
    takes 200% of its Ailment Threshold from the build's damage, so skeletons.skill_problems keeps it off the main skill
    until a model caps it (MECH-C)."""
    ctx = context(main_skill="Fireball")
    assert "Living Bomb" in ctx.gems
    engine.call("newBuild")
    engine.call("setClass", className="Sorceress", ascendancy="Stormweaver")
    engine.call("setLevel", level=90)
    fields = ["CombinedDPS", "TotalDPS", "AverageDamage", "Speed"]
    group = engine.call("setGroup", gems=[{"name": "Living Bomb", "level": 20, "quality": 0}], main=True,
                        fields=fields)["group"]
    assert group["skills"][0]["name"] == "Living Bomb"
    stats = engine.call("stats", fields=fields)
    print("COV26 probe, Living Bomb socketed:", stats)
    assert stats["CombinedDPS"] > 0 and stats["AverageDamage"] > 0
    assert stats["TotalDPS"] == pytest.approx(stats["AverageDamage"] * stats["Speed"], rel=1e-3)




def test_barbs_and_quill_burst_flat_full_dps_entries_come_out(engine):
    """(MECHB23, probe POE2T1094) With Barbs I in a Full DPS group and any Thorns damage, PoB scores Barbs' hidden
    Thorns skill at Speed 1 (FullDPS 376.99 -> 381.99): an OVERCOUNT on a boss that never Retaliates; Quill Burst's too
    (POE2T1097; it can't hit the boss that triggered it). thorns() gives those SkillDPS entries a 0 scale (Objective.rescaled takes it out) and counts Barbs at its Retaliations."""
    from builder.search import models
    from builder.search.assumptions import thorns
    from builder.search.inner import Search
    from builder.search.objective import Objective
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    main = next(g for g in build.groups() if g["main"])
    gems = [{"name": g["name"], "level": g.get("level") or 20, "quality": g.get("quality") or 0} for g in main["gems"]]
    build.call("setGroup", index=main["index"], gems=gems + [{"name": "Barbs I", "level": 1}, {"name": "Quill Burst", "level": 1}],
               fullDPS=True)
    belt = chr(10).join(["Rarity: RARE", "Probe Cord", "Heavy Belt", "15 to 25 Physical Thorns damage"])
    build.call("equip", slot="Belt", raw=belt, fields=["FullDPS"])
    fields = ["FullDPS", "SkillDPS"]
    stats = build.call("stats", fields=fields)
    entries = [e for e in stats["SkillDPS"] if e["name"] in ("Barbs I", "Quill Burst")]
    assert len(entries) == 2 and all(e["dps"] > 0 for e in entries)  # PoB's flat 1 use a second
    skill = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"] if s["name"] == "Boneshatter")
    dps, notes = thorns(build, skill, {"_boss": models.THORNS_WORST}, [])
    assert dps == 0.0 and notes[0]["full_dps"] == {"Barbs I": 0.0, "Quill Burst": 0.0}
    objective = Objective.__new__(Objective)
    objective.entry_scales, objective.press_scales, objective.cull_scale = dict(notes[0]["full_dps"]), {}, 1.0
    assert objective.rescaled(stats) == pytest.approx(-sum(e["dps"] * (e.get("count") or 1) for e in entries))



def test_brambles_full_dps_entry_follows_the_slams_rate(engine):
    """(MECHB24, probes POE2T1097 / POE2T1101) PoB scores Brambleslam's Brambles in Full DPS at its own Speed 1.4 a
    second, whatever the slam's rate (Earthquake 1.05 slams a second: 3.15 Brambles); assumptions.brambles scales the
    entry to the slams' Brambles. hazard_early_model's -80% line reaches the same entry (7.94 -> 1.56 in the probe)."""
    from builder.search import models
    from builder.search.assumptions import brambles
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.objective.press_scales = {}
    assert brambles(build, None) == []
    new = build.call("setGroup", gems=[{"name": "Earthquake", "level": 20}], fullDPS=True)
    idx = (new.get("index") if isinstance(new, dict) else None) or max(g["index"] for g in build.groups())
    build.call("setGroup", index=idx, gems=[{"name": "Earthquake", "level": 20}, {"name": "Brambleslam", "level": 1}],
               fullDPS=True)
    group = next(g for g in build.groups() if g["index"] == idx)
    rows = {s["name"]: build.call("useRates", indices=[idx], actives=[pos])["rates"][0]
            for pos, s in enumerate(group["skills"], start=1)}
    quake, bramble = rows["Earthquake"], rows[models.BRAMBLES]
    notes = brambles(build, None)
    assert len(notes) == 1 and notes[0]["confidence"] == "LOW"
    want = min(3 * quake["speed"], 1 / bramble["cooldown"]) / bramble["speed"]
    assert notes[0]["full_dps"] == {models.BRAMBLES: pytest.approx(want, abs=1e-3)} and want > 1  # (an undercount fixed)
    build.objective.press_scales = {"Earthquake": 0.5}  # (a pressed side slam: the press model's share)
    assert brambles(build, None)[0]["full_dps"][models.BRAMBLES] == pytest.approx(
        min(1.5 * quake["speed"], 1 / bramble["cooldown"]) / bramble["speed"], abs=1e-3)


def test_barbs_on_a_side_melee_group_reads_that_skills_own_hits(engine, monkeypatch):
    """(MECHB24) Barbs supporting a skill other than the main one counted 0 (an undercount): assumptions.thorns now
    hands thorns_model the supported skill's own hits a second (its group's use rate x hit chance x the press model's
    share) and whether it's a non-triggered Melee Attack. (A second Boneshatter group: POE2T1112 read a side Mace Strike
    at speed 0 on the build's weapon.)"""
    from builder.search import models
    from builder.search.assumptions import thorns
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.objective.press_scales = {"Boneshatter": 0.5}
    new = build.call("setGroup", gems=[{"name": "Boneshatter", "level": 20}, {"name": "Barbs I", "level": 1}], fullDPS=True)
    idx = (new.get("index") if isinstance(new, dict) else None) or max(g["index"] for g in build.groups())
    belt = chr(10).join(["Rarity: RARE", "Probe Cord", "Heavy Belt", "15 to 25 Physical Thorns damage"])
    build.call("equip", slot="Belt", raw=belt, fields=["FullDPS"])
    seen = {}
    monkeypatch.setattr(models, "thorns_model", lambda rate, texts, stats, main, barbs=None, full_broken=None, overrides=None: seen.update(barbs=barbs) or (0.0, []))
    skill = next(sk for sk in map(models.Skill.of, build.call("activeSkills")["skills"])
                 if sk.name == "Boneshatter" and sk.group != idx)  # (the main group's, not the side copy)
    thorns(build, skill, {"_boss": models.THORNS_WORST, "HitChance": 87.0}, [])  # (87: the main skill's hit chance)
    side = next(b for b in seen["barbs"] if b[0] == "Barbs I" and b[3] and b[3]["skill"] == "Boneshatter")
    used = next(r for r in build.call("useRates", indices=[idx], actives=[1])["rates"])
    assert side[2] is False and side[3]["melee_attack"] is True
    # (POE2T1106: real PoB gave this row no HitChance; AUDIT34 A34-9: then the main skill's own, Boneshatter's)
    chance = used.get("HitChance") or 87.0
    assert side[3]["hits"] == pytest.approx(used["speed"] * chance / 100 * 0.5) and side[3]["hits"] > 0, used
    assert ("the main skill's 87%" in side[3]["basis"]) == ("HitChance" not in used)


def test_energy_capacitor_on_a_real_invocation_group_raises_its_store(engine):
    """(MECHB25, GEM4) On a real build, Energy Capacitor in Elemental Invocation's group reaches the Energy model by the
    name PoB gives the gem, and the Invocation's store reads 1080 ((500 + 20% quality x 5) x 1.8; skill_maximum_energy_+% 80,
    game files)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[{"name": "Elemental Invocation", "support": False, "level": 20, "quality": 20, "enabled": True},
                                 {"name": "Comet", "support": False, "level": 20, "quality": 0, "enabled": True},
                                 {"name": "Energy Capacitor", "support": True, "level": 1, "quality": 0, "enabled": True}])
    search.assumptions.apply()
    note = next(n for n in search.assumptions.active if n["label"].startswith("Elemental Invocation triggers per second"))
    # (MECHB26: its 20% quality adds 100, GrantedEffectQualityStats; the bridge's cooldown reaches the press cap, A34-18)
    assert ("store holds 1080 Energy (500 base, +100 from its 20% quality, Energy Capacitor +80% increased Maximum "
            "Energy)") in note["basis"], note
    assert "pressed on its" in note["basis"] and "s cooldown*" in note["basis"], note


def test_fiery_reclamation_explodes_corpses_in_full_dps_with_the_models_settings(engine):
    """(MECHB26, GEM4) Xibaqua's Rending's Fiery Reclamation: PoB maps no corpse_explosion_monster_life_permillage_fire,
    so at any trigger rate it deals nothing; with models.corpse_explosion_mods (explodeCorpse, 6% of the corpse's Life as
    Fire) the same rate adds to Full DPS. On a lone boss the corpse model still gives it 0 corpses a second."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Leap Slam", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Leap Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", fullDPS=True, gems=[
        {"name": "Leap Slam", "support": False, "level": 20, "quality": 0, "enabled": True},
        {"name": "Xibaqua's Rending", "support": True, "level": 1, "quality": 0, "enabled": True}])
    names = {s["name"] for s in build.call("activeSkills")["skills"]}
    assert "Fiery Reclamation" in names, names
    rate = [{"kind": "SkillData", "skill": "Fiery Reclamation", "key": "triggerRate", "value": 1.0},
            {"kind": "SkillData", "skill": "Fiery Reclamation", "key": "triggered", "value": True}]
    found = [models.Skill("Fiery Reclamation")]
    none = build.call("setAssumptions", mods=[], fields=["FullDPS"])["stats"]["FullDPS"]
    bare = build.call("setAssumptions", mods=rate, fields=["FullDPS"])["stats"]["FullDPS"]
    exploding = build.call("setAssumptions", mods=rate + models.corpse_explosion_mods(found),
                           fields=["FullDPS"])["stats"]["FullDPS"]
    assert bare == pytest.approx(none, rel=1e-6), (none, bare)  # (PoB alone: nothing)
    assert exploding > bare * 1.001, (bare, exploding)


def test_fireflower_self_damage_reaches_pob_as_fire_damage_taken(engine):
    """(MECHB25, COV28) Fireflower's line is read by no PoB calculation; the model's "N Fire Damage taken per second"
    line reaches PoB as Fire damage over time taken, at the main skill's Ignite rate (non-zero only if it Ignites)."""
    from builder.search import models
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", ascendancies=["Infernalist"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    amulet = chr(10).join(["Rarity: UNIQUE", "Fireflower", "Solar Amulet", "Take 100 Fire Damage when you Ignite an Enemy"])
    build.call("equip", slot="Amulet", raw=amulet, fields=["FullDPS"])
    search.assumptions.apply()
    burn, ignites = build.ignite_self_damage
    assert ignites > 0 and burn == pytest.approx(100 * ignites)
    note = next(n for n in search.assumptions.active if n["label"].startswith("Fireflower"))
    assert note["confidence"] == "MEDIUM"
    degen = models.number(build.call("stats", fields=["TotalBuildDegen"]).get("TotalBuildDegen"))
    assert degen > 0, degen  # (CalcDefence 3876-3884: the build's own damage-type Degen, after resistances)


def _quiet_gear_round(monkeypatch, built: list, trials: list) -> None:
    """Gear.gear_round with its item work stubbed: records build_rare's slots and assumption_trials' deadlines."""
    monkeypatch.setattr(Gear, "assumption_trials", lambda self, deadline: trials.append(deadline) or False)
    monkeypatch.setattr(Gear, "build_rare", lambda self, slot, deadline, *a, **k: built.append(slot))
    monkeypatch.setattr(Gear, "candidates", lambda self, slot: [])
    monkeypatch.setattr(Gear, "deltas", lambda self, slot, raws: [])
    for name in ("socketed", "anointed", "shard_trial"):
        monkeypatch.setattr(Gear, name, lambda self, slot, option, deadline: option)
    monkeypatch.setattr(Gear, "commit_anoints", lambda self, slot, option, deadline: False)
    monkeypatch.setattr(Gear, "granted_meta_trials", lambda self, deadline: False)


def test_a_full_gear_rounds_source_item_trials_leave_its_slots_time_and_run_once_per_round(engine, monkeypatch):
    """The source-item trials (Gear.assumption_trials) ran first in every full gear round with the round's whole
    deadline: on gate 4's 2b75d they took all of each full round's share (23.5 s of 23.1 s in the probe, 13.7 of
    12.5 s in the next, POE2T2277), the slot loop never reached a slot and six slots stayed empty (SEARCH21). A fresh
    full round now gives them at most TRIAL_SHARE of its time, and a round going on from where the last one stopped
    doesn't run them again."""
    from builder.search import gear as gear_module
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    built, trials = [], []
    _quiet_gear_round(monkeypatch, built, trials)
    gear = search.gear
    gear.resume = None
    start = clock.now()
    gear.gear_round(start + 100.0, full=True)
    assert len(trials) == 1 and trials[0] <= clock.now() + gear_module.TRIAL_SHARE * 100.0
    assert trials[0] < start + 100.0 and gear.resume is None and built  # (the slot loop ran)
    gear.gear_round(clock.now() - 1.0, full=True)  # a fresh round out of time: trials (none left), stopped at slot one
    assert len(trials) == 2 and gear.resume == list(gear.slots)[0]
    gear.gear_round(clock.now() + 100.0, full=True)  # goes on from there: no trials this time
    assert len(trials) == 2 and gear.resume is None


def test_a_partial_gear_round_builds_a_rare_once_for_an_empty_slot_no_full_round_reached(engine, monkeypatch):
    """A partial gear round offered an empty slot only uniques and plain bases unless a full round had built a rare
    for it: 2b75d's six empty slots gained 0 in all five round-2 lines of POE2T2267 (SEARCH21). It now builds one,
    once per empty gear slot (not flasks or charms) between full rounds."""
    from builder.search.flasks import CHARM_SLOTS, is_flask_slot
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Explosive Spear")
    skeleton = enumerate_skeletons(ctx, ["Explosive Spear"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    built, trials = [], []
    _quiet_gear_round(monkeypatch, built, trials)
    gear, build = search.gear, search.build
    empty = {s for s in gear.slots if build.equipped.get(s) is None and not is_flask_slot(s) and s not in CHARM_SLOTS
             and s not in build.locked_slots}
    assert empty
    gear.rares.clear()
    gear.gear_round(clock.now() + 100.0, full=False)
    assert set(built) == empty and not trials
    gear.gear_round(clock.now() + 100.0, full=False)  # (tried once: build_rare found none here)
    assert set(built) == empty and len(built) == len(empty)


def test_martial_artists_runic_meridians_rune_slots_are_listed_tried_and_kept(engine):
    """PATCH_CHECK H5-4 (SEARCH22): Runic Meridians (node 39552, "Can tattoo Runes onto your body, gaining additional
    Rune-only sockets: 1 Helmet socket, 2 Body Armour sockets, 1 Gloves socket, 1 Boots socket") gives five character
    rune slots PoB calculates (SocketRunesOnCharacter) but nothing filled. The bridge lists them, scores a rune in one,
    commits it, and the exported build keeps it."""
    engine.call("newBuild")
    engine.call("setClass", className="Monk", ascendancy="Martial Artist")
    engine.call("setLevel", level=90)
    assert not engine.call("characterRunes")["active"]
    engine.call("allocate", add=[39552])
    info = engine.call("characterRunes")
    assert info["active"]
    slots = {s["slot"]: s for s in info["slots"]}
    assert set(slots) == {"Helmet Rune #1", "Body Armour Rune #1", "Body Armour Rune #2", "Gloves Rune #1",
                          "Boots Rune #1"}
    boots = {r["name"] for r in slots["Boots Rune #1"]["runes"]}
    assert "Greater Desert Rune" in boots and slots["Boots Rune #1"]["rune"] == "None"
    fields = ["FireResist"]
    base = engine.call("stats", fields=fields)["FireResist"]
    (case,) = engine.call("characterRuneDeltas", cases=[{"slot": "Boots Rune #1", "rune": "Greater Desert Rune"}],
                          fields=fields)["results"]
    assert case["FireResist"] > base
    committed = engine.call("setCharacterRune", slot="Boots Rune #1", rune="Greater Desert Rune", fields=fields)
    assert committed["stats"]["FireResist"] == case["FireResist"]
    xml = engine.call("exportXml")["xml"]
    assert 'slotName="Boots Rune #1"' in xml and 'runeName="Greater Desert Rune"' in xml
    engine.call("loadXml", xml=xml)
    assert {s["slot"]: s["rune"] for s in engine.call("characterRunes")["slots"]}["Boots Rune #1"] == "Greater Desert Rune"


def test_pob_counts_the_helmet_armour_and_evasion_passives(engine):
    """MECHC43 (the manager's 11:45, from MECH90's report; LANE_RULES: "PoB already does X" needs a probe): Ruinic Helm
    (node 18959, energy_shield_+_per_8_helmet_armour: "+1 to Maximum Energy Shield per 8 Item Armour on Equipped Helmet")
    and Strong Chin (node 10998, stun_threshold_+_from_lowest_of_base_helmet_evasion_rating_and_armour: "Gain Stun
    Threshold equal to the lowest of Evasion and Armour on your Helmet") are counted by PoB (ModCache PerStat ArmourOnHelmet
    / LowestOfArmourAndEvasionOnHelmet, set in CalcDefence's slot loop before the Energy Shield and Stun Threshold sums):
    removing each node with an Armour / Evasion helmet on takes its amount away."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    helmet = ("Rarity: Rare\nOptimizer Helmet\nVisored Helm\nItem Level: 82\nImplicits: 0\n+60 to Armour\n"
              "+40 to Evasion Rating")
    engine.call("equip", slot="Helmet", raw=helmet, fields=[])
    fields = ["EnergyShield", "StunThreshold", "ArmourOnHelmet", "LowestOfArmourAndEvasionOnHelmet"]
    engine.call("allocate", add=[18959, 10998])
    both = engine.call("stats", fields=fields)
    armour, lowest = both["ArmourOnHelmet"], both["LowestOfArmourAndEvasionOnHelmet"]
    assert armour > 60 and 0 < lowest <= armour
    engine.call("allocate", remove=[18959])
    no_es = engine.call("stats", fields=fields)
    assert both["EnergyShield"] - no_es["EnergyShield"] >= int(armour // 8) > 0
    engine.call("allocate", add=[18959], remove=[10998])
    no_chin = engine.call("stats", fields=fields)
    assert both["StunThreshold"] - no_chin["StunThreshold"] >= lowest * 0.99

