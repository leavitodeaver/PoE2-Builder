"""MECHD30 (the manager 09 Dec 14:06; TRAIN172's probe POE2T16491): the Mana-cap cost cut (Assumptions.mana_cap) comes
from the build being scored, with no state carried from the previous settle.

Before: the cut read Build.stats (the last COMMIT's, which an equip(fields=[]) trial leaves one change behind) and divided
the fight's DPS by self.cost_scale (the last cut computed, not restored with a snapshot). So the first settle after an
amulet that pays the Mana still carried the old cut, and a trial, a what-if or a restore scored differently from a commit
of the same build.
"""
from __future__ import annotations

import faulthandler
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import MANA_CAP_TAG, Assumptions


def test_the_cut_reads_the_cut_pob_holds_not_the_last_one_computed():
    """The fight's full pace divides PoB's DPS by the cut installed (self.mods' MANA_CAP_TAG line), not cost_scale."""
    calls = {}

    def call(method, **kw):
        calls[method] = calls.get(method, 0) + 1
        return {"lines": []}

    stats = {"ManaPerSecondCost": 1000.0, "ManaRegenRecovery": 100.0}
    main = models.Skill("Comet", group=1, spell=True, triggered=True)
    fake = SimpleNamespace(build=SimpleNamespace(stats=stats, call=call), cost_scale=0.123, mods=[])
    mods, _ = Assumptions.mana_cap(fake, main, {})
    assert mods and mods[0]["tag"] == MANA_CAP_TAG and mods[0]["value"] == pytest.approx(-90.0)
    # (a stale cost_scale on the object moves nothing: the same answer from a fresh object)
    fresh = SimpleNamespace(build=SimpleNamespace(stats=stats, call=call), mods=[])
    assert Assumptions.mana_cap(fresh, main, {})[0] == mods


def test_cap_stats_reads_the_pob_state_not_the_last_commit():
    """With an objective (a real Build), the cut's stats are PoB's now, prepared as a commit's: not Build.stats."""
    seen = {}

    class Objective:
        fields = ["ManaRegenRecovery"]

        @staticmethod
        def prepare(s):
            seen["prepared"] = True
            return s

    build = SimpleNamespace(stats={"ManaRegenRecovery": 1.0}, objective=Objective(),
                            call=lambda method, **kw: {"ManaRegenRecovery": 5000.0},
                            added_stats=lambda: {"FlaskManaRecovery": 2.0})
    got = Assumptions.cap_stats(build)
    assert got["ManaRegenRecovery"] == 5000.0 and got["FlaskManaRecovery"] == 2.0 and seen["prepared"]
    assert Assumptions.cap_stats(SimpleNamespace(stats={"a": 1.0}))["a"] == 1.0  # (a double with no objective)


# --- real PoB ----------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def spark(engine, extra=()):
    from builder.request.schema import BuildRequest, Choices
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                        require=Choices(skills=list(extra))))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def rare(base: str, *lines: str) -> str:
    return "\n".join(["Rarity: Rare", "Test Item", base, "Item Level: 82", "Implicits: 0", *lines])


def settled(search) -> tuple[float, float]:
    """(score, the cut) after one settle of the PoB state as it is."""
    search.settle()
    build = search.build
    build.refresh()
    return build.score, float(getattr(build, "mana_cap_scale", 1.0))


def test_two_settles_agree_and_a_paying_amulet_lifts_the_cut_at_once(engine):
    search = spark(engine, ["Mana Tempest"])
    build = search.build
    # A Mana-short start: an amulet that costs the build its Mana regeneration ... (any amulet the slot accepts)
    old = build.call("equipped")["slots"].get("Amulet")
    short = rare("Gold Amulet", "+10 to maximum Mana")
    build.call("equip", slot="Amulet", raw=short, fields=[])
    first = settled(search)
    second = settled(search)
    print(f"\nshort: {first} then {second}")
    assert second[0] == pytest.approx(first[0], rel=1e-9, abs=1e-9)
    assert second[1] == pytest.approx(first[1], rel=1e-9)
    # An amulet that pays 5000 Mana a second, put on the way a trial does (fields=[]: Build.stats one change behind)
    paying = rare("Gold Amulet", "+10 to maximum Mana", "Regenerate 5000 Mana per second")
    build.call("equip", slot="Amulet", raw=paying, fields=[])
    paid1 = settled(search)
    paid2 = settled(search)
    print(f"paid: {paid1} then {paid2}")
    assert paid1[1] == pytest.approx(1.0) and paid2[1] == pytest.approx(1.0)  # (lifted at the FIRST settle)
    assert paid2[0] == pytest.approx(paid1[0], rel=1e-9, abs=1e-9)
    # Back to the short amulet: the first settle gives the short build's cut and score again
    build.call("equip", slot="Amulet", raw=short, fields=[])
    back = settled(search)
    print(f"back: {back}")
    assert back[1] == pytest.approx(first[1], rel=1e-6)
    assert back[0] == pytest.approx(first[0], rel=1e-6, abs=1e-6)
    if old is not None:
        build.call("equip", slot="Amulet", raw=old, fields=[])


def test_the_charm_path_reads_the_empowered_threshold_too(monkeypatch):
    """(AUDIT66 A66-64, an OVERCOUNT) flasks.Charges.from_bridge hands boss_stuns the same (N, q) Empowered threshold as
    the Assumptions' stun reader, so "when you become Stunned" charms read the cut Light Stun rate."""
    from builder.search import flasks, recovery

    seen = []
    monkeypatch.setattr(recovery, "boss_stuns", lambda hit: (seen.append(dict(hit)), (0.0, "test"))[1])
    data = {"enemySkillTime": 2.0, "stunThreshold": 100.0}
    flasks.Charges.from_bridge(data, empowered=(50.0, 0.25))
    assert seen and seen[-1]["_empowered_threshold"] == (50.0, 0.25)
    flasks.Charges.from_bridge(data, empowered=(50.0, 0.0))  # (no Empowered uses: nothing)
    assert "_empowered_threshold" not in seen[-1]


def test_bounty_under_1_0_gives_flat_charges_per_kill_and_no_more(monkeypatch):
    """(AUDIT66 A66-56; 1.0.0 lines 1191-1192) the reworked Bounty: no "more", 5 + 10 charges per add kill in each of the
    Life Flask, Mana Flask and Charm pools, counted ONCE (GAP4: bounty_charges adds them, bounty_kill_more only takes the
    more away); Bounty II not reworked (the 1.0 files keep its 100% more, GAP4); under 0.5 the old more stands."""
    from dataclasses import replace

    from builder.search import flasks

    def fake(name):
        group = {"index": 1, "gems": [{"name": "Spark", "support": False},
                                      {"name": name, "support": True, "enabled": True}]}
        return SimpleNamespace(main_group=lambda: group)

    monkeypatch.delenv("POE2_RULES", raising=False)
    base = replace(flasks.Charges.from_bridge({}), add_kills=0.2, kill_more_life=50.0, main_skill="Spark")
    got = flasks.bounty_kill_more(fake("Bounty I"), base)
    assert got.kill_more_life == 0.0 and got.bounty_flat == 0.0  # (RECHECK4, A80-10: no flat here, one path)
    plain = flasks.kill_charges(replace(base, kill_more_life=0.0))
    assert flasks.kill_charges(got, "Life") == pytest.approx(plain)
    # (AUDIT80 A80-10) both readers in the order Charges.from_bridge runs them: 15 a kill in each pool, ONCE, not 30
    both = flasks.bounty_kill_more(fake("Bounty I"), flasks.bounty_charges(fake("Bounty I"), base))
    none = flasks.bounty_charges(fake("Spark"), replace(base, kill_more_life=0.0))  # (no Bounty: no PoB more read)
    for info, pool in (({"kind": "Flask"}, "Life"), ({"kind": "Flask"}, "Mana"), ({"kind": "Charm"}, "Charm")):
        assert (flasks.charges_per_second(info, both, pool) - flasks.charges_per_second(info, none, pool)
                == pytest.approx(0.2 * 15.0)), pool
    # (RECHECK4: the 1.0 data keeps Bounty II's 100% more from killing blows, PoB's own path; no flat charges)
    assert flasks.bounty_10(fake("Bounty II")) == (None, 0.0)
    assert flasks.bounty_charges(fake("Bounty II"), base) is base  # (GAP4's: no flat charges for Bounty II)
    assert flasks.charges_per_second({"kind": "Charm"}, both, None) == pytest.approx(  # (GAP4's: pool None too)
        flasks.charges_per_second({"kind": "Charm"}, none, None) + 0.2 * 15.0)
    assert flasks.bounty_10(fake("Charm Bounty")) == (None, 0.0)  # (not in the 1.0 notes: it stands)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert flasks.bounty_10(fake("Bounty I")) == (None, 0.0)


def test_heartstopper_reads_your_dots_together():
    """(AUDIT66 A66-55) one DoT already running means a new one doesn't 'start' your DoT: each DoT's fresh share comes from
    the starts of all of them (objective.heartstopper_together); alone it is the old 1 / L reading."""
    import math

    from builder.search import boss_hits, objective

    hs = {objective.HEARTSTOPPER_LESS: 50.0, objective.HEARTSTOPPER_MORE: 50.0}
    # alone and rare: the old per-DoT reading (5 s Bleed 1.3x)
    alone = objective.heartstopper_together({"Bleed": (0.001, 5.0)}, 50.0, 50.0)["Bleed"]
    assert alone == pytest.approx(objective.heartstopper_scale(hs, 5.0), abs=2e-3)
    # a Bleed 60% of the fight and a boss Ignite 50%: both nearer the constant 1.5x than alone
    both = objective.heartstopper_together({"Bleed": (0.6, 5.0), "Ignite": (0.5, 4.0)}, 50.0, 50.0)
    assert 1.3 < both["Bleed"] < 1.5 and 1.25 < both["Ignite"] < 1.5
    # by hand for the Bleed: rho = -ln 0.4 - ln 0.5, starts = -ln0.4/5 - ln0.5/4
    rho = -math.log(0.4) - math.log(0.5)
    starts = -math.log(0.4) / 5 - math.log(0.5) / 4
    fresh = (math.exp(-rho) * 1 + starts * math.exp(-rho) * 0.5) / 5
    assert both["Bleed"] == pytest.approx(0.5 * fresh + 1.5 * (1 - fresh))
    assert objective.heartstopper_together({}, 50.0, 50.0) == {}
    # the factor reaches the DoT taken; without it, the DoT alone
    stats = {**hs, objective.SELF_BLEED_PER_SECOND: 100.0}
    assert objective.self_bleed_taken(stats) == pytest.approx(130.0)
    stats[objective.HEARTSTOPPER_KIND["Bleed"]] = both["Bleed"]
    assert objective.self_bleed_taken(stats) == pytest.approx(100.0 * both["Bleed"])
    # the sources' hidden uptimes are popped from the notes, the largest of a kind kept
    notes = [{"label": "a", boss_hits.DOT_UPTIME_KEY: ("Ignite", 0.2, 4.0)},
             {"label": "b", boss_hits.DOT_UPTIME_KEY: ("Ignite", 0.3, 4.0)}, {"label": "c"}]
    assert boss_hits.pop_dot_uptimes(notes) == {"Ignite": (0.3, 4.0)}
    assert all(boss_hits.DOT_UPTIME_KEY not in n for n in notes)


def test_the_storm_overgrows_only_the_pustules_landing_in_it():
    """(AUDIT66 A66-71) Toxic Growth's 5 Pustules spread over 4.5 m; the Thunderstorm (2.3 m, on the boss) Overgrows only
    those inside it, the chance lines every one."""
    share, how = models.pustules_overgrown(1.0, 0.0)
    assert share == pytest.approx((2.3 / 4.5) ** 2) and "A66-71" in how  # (about 1 in 4)
    assert models.pustules_overgrown(0.0, 0.3)[0] == pytest.approx(0.3)  # (chance alone: every Pustule)
    inside = (2.3 / 4.5) ** 2
    assert models.pustules_overgrown(0.5, 0.2)[0] == pytest.approx(inside * (1 - 0.5 * 0.8) + (1 - inside) * 0.2)
    assert models.pustules_overgrown(1.0, 0.0, area_mod=4.0)[0] == pytest.approx((2.3 / 9.0) ** 2)  # (a wider spread)
    # overgrown_share is the two parts combined, as before
    groups = {}
    storm, chance, _, _ = models.overgrown_parts([], groups, ["Plants have a 20% chance to immediately Overgrow"])
    assert (storm, chance) == (0.0, pytest.approx(0.2))
    assert models.overgrown_share([], groups, ["Plants have a 20% chance to immediately Overgrow"])[0] == pytest.approx(0.2)


def test_recap_reinstalls_the_cut_read_under_the_mods_just_installed():
    """(MECHD30, probe POE2T16862) after a pass installs its mods, the Mana-cap cut is read again under them and its line
    and row replaced in place (the spend moved with the pass's own time lines); unchanged: nothing reinstalled."""
    main = models.Skill("Sunder", group=1)
    old_row, new_row = {"label": "cap", "value": "x0.377"}, {"label": "cap", "value": "x0.397"}
    old = models.raw_mod("DPS", "MORE", -62.3, "Sunder", tag=MANA_CAP_TAG)
    installs = []
    build = SimpleNamespace(objective=SimpleNamespace(fields=[]), call=lambda m, **kw: installs.append(kw) or {"stats": {}},
                            _committed=lambda r: None)
    reads = iter([([models.raw_mod("DPS", "MORE", -60.3, "Sunder")], [new_row])] * 3)

    fake = SimpleNamespace(build=build, mods=[{"a": 1}, {**old, "group": 1}, {"b": 2}], active=["x", old_row, "y"],
                           cap_pass=(main, {}, None, [old_row]), RECAP_ROUNDS=2,
                           mana_cap=lambda main, feeders: (lambda m, n: ([{**m[0], "tag": MANA_CAP_TAG}], n))(*next(reads)))
    Assumptions.recap(fake)
    assert fake.mods[1]["value"] == pytest.approx(-60.3) and fake.mods[1]["group"] == 1 and len(fake.mods) == 3
    assert fake.active == ["x", new_row, "y"] and len(installs) == 1  # (the second read matched: one install)
    assert build.mana_cap_scale == pytest.approx(0.397)


def test_your_reflected_poison_hands_its_uptime_to_heartstopper():
    """(the manager 15:17) the reflected Poison's Poisoned share, 1 - e^-n of poisons_on_you's count, joins Heartstopper's
    DoTs-together reading; no stack read: none."""
    import math

    from builder.search import boss_hits, recovery

    line = ["Poison you inflict is Reflected to you"]
    stats = {"TotalPoisonDPS": 500.0, "PoisonStackPotential": 0.5, "PoisonStacksMax": 2.0, "SelfPoisonDuration": 150.0}
    dps, notes = recovery.reflected_poison(line, stats)
    kind, up, length = notes[0][boss_hits.DOT_UPTIME_KEY]
    n = recovery.poisons_on_you(stats)[1]
    assert kind == "Poison" and up == pytest.approx(1 - math.exp(-n)) and length == pytest.approx(boss_hits.poison_seconds() * 1.5)
    assert boss_hits.pop_dot_uptimes(notes) == {"Poison": (pytest.approx(up), pytest.approx(length))}
    assert boss_hits.DOT_UPTIME_KEY not in recovery.reflected_poison(line, {"TotalPoisonDPS": 500.0})[1][0]


def test_riven_armour_lasts_its_5_s_times_skill_effect_duration(monkeypatch):
    """(RESEARCH102 R102-45) Riven Armour's 5 s is base_skill_effect_duration: High Velocity Rounds' Skill Effect Duration
    scales it, so it is up longer and outlasts the Full Break more. The 0.5 rules: under 1.0 (MECH146, 1.0.0 lines 883 /
    918) Riven lasts as long as the Broken Armour and is renewed by each hit, so the 5 s isn't read (TRAIN173 pin)."""
    from builder.search.conditions import _riven_cycle

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert _riven_cycle(2.0, 0.0, 12.0, 2.0, 7.5)[:2] == _riven_cycle(2.0, 0.0, 12.0, 2.0)[:2]
    monkeypatch.setenv("POE2_RULES", "0.5")

    base = _riven_cycle(2.0, 0.0, 12.0, 2.0)
    longer = _riven_cycle(2.0, 0.0, 12.0, 2.0, 7.5)
    assert longer[1] > base[1] and "7.5 s of Riven Armour" in longer[2]
    assert _riven_cycle(2.0, 0.0, 12.0, 2.0, 0.0)[:2] == base[:2]  # (none read: the base 5 s)


def test_natures_archon_raises_toxic_growths_pustule_limit_while_up():
    """(MECHD29's next step) "Plant Skills have +2 to Limit": Toxic Growth's Pustules held (and so bursting a fuse) rise
    while Nature's Archon is up, a time mix at its uptime."""
    rates = [{"speed": 0.3, "detonationTime": 15.0, "pustuleLimit": 5}]

    def share(u):
        mods, notes = models.pustule_cap(rates, "Toxic Growth", 0.0, 1.0, {"_archon_limit": (u, 2.0)})
        return 1 + next(m["value"] for m in mods if m["name"] == "DPS") / 100, notes

    none, _ = share(0.0)
    half, notes = share(0.5)
    full, _ = share(1.0)
    assert none < half < full and half == pytest.approx((none + full) / 2, rel=1e-2)
    assert "Nature's Archon's +2 Plant Limit" in notes[0]["basis"]
