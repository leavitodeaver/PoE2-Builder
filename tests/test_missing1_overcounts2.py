"""(MISSING1 for TRAIN193, the MISSING_LIST's O rows, second half) O4: your other damage kept a curse Hexblast had removed.
O5: one charm use gave Cast on Charm Use more Energy than it holds. O6: Rage and Darkness share one space. O7: a Freeze on
you cost no time under "Your speed is unaffected by Slows". No PoB."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import boss_hits, conditions, models
from builder.search.assumptions import Assumptions

ROOT = Path(__file__).resolve().parents[1]


# O4 -------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def rules10_on(monkeypatch):
    from builder import rules10

    monkeypatch.setattr(rules10, "on", lambda: True)


def hexed(hand=True, duration=9.0):
    return models.CurseUse("Vulnerability", 1.0, "x", hand, duration, hexblast=True, delay=1.5)


def test_the_boss_carries_a_detonated_curse_from_its_landing_to_the_detonation(rules10_on):
    skills = [models.Skill("Vulnerability", group=2, spell=True, cast_time=0.7)]
    # waited for: 4.5 s of each 0.7 + 1.5 + 4.5 s; detonated as it lands (put back by itself): none of the fight
    assert models.hexblast_on_shares(skills, [hexed()]) == {"Vulnerability": (pytest.approx(4.5 / 6.7), False)}
    assert models.hexblast_on_shares(skills, [hexed(hand=False)]) == {"Vulnerability": (0.0, True)}
    assert models.hexblast_on_shares(skills, [models.CurseUse("Despair", 1.0, "aura")]) == {}


def test_your_other_damage_loses_the_curse_for_the_time_it_is_off():
    gains = {"Vulnerability": {("Herald of Blood", ""): 200.0, ("Best Bleed DPS", "Slam"): 100.0}}
    scale = {("Herald of Blood", ""): 1.0, ("Best Bleed DPS", "Slam"): 0.5}
    mods, notes = models.hexblast_curse_gap({"Vulnerability": (0.6, False)}, gains, lambda *key: scale[key])
    assert models.added_total(mods) == pytest.approx(-250.0 * 0.4)
    assert notes[0]["entry"] == models.HEXBLAST_GAP_ENTRY and notes[0]["value"] == "-100 DPS" and notes[0]["play"]
    assert "on the boss 60% of the fight" in notes[0]["basis"] and "Best Bleed DPS from Slam 50" in notes[0]["basis"]
    assert models.hexblast_curse_gap({"Vulnerability": (1.0, False)}, gains, lambda *key: 1.0) == ([], [])
    # a curse nobody gave a share is read as on (nothing taken off unread)
    assert models.hexblast_curse_gap({}, gains, lambda *key: 1.0) == ([], [])


def hex_search(full=True):
    target = SimpleNamespace(full=full, entry_scales={"Herald of Blood": 0.5},
                             press_scales={"Best Bleed DPS from Slam": 0.25}, on_death=set())
    entries = [{"name": "Hexblast", "dps": 900.0}, {"name": "Best Ignite DPS", "source": "Hexblast", "dps": 90.0},
               {"name": "Herald of Blood", "dps": 300.0, "count": 2}, {"name": "Best Bleed DPS", "source": "Slam", "dps": 80.0}]
    without = [{"name": "Hexblast", "dps": 700.0}, {"name": "Herald of Blood", "dps": 200.0, "count": 2},
               {"name": "Best Bleed DPS", "source": "Slam", "dps": 40.0}]

    def call(method, **kw):
        if method == "gemDeltas":
            assert "SkillDPS" in kw["fields"]
            return {"results": [{"FullDPS": 1000.0, "CombinedDPS": 700.0, "SkillDPS": without}]}
        return {"FullDPS": 1670.0, "CombinedDPS": 990.0, "Speed": 1.0, "SkillDPS": entries}

    groups = [{"index": 2, "gems": [{"name": "Vulnerability"}]}]
    return SimpleNamespace(build=SimpleNamespace(call=call, groups=lambda: groups, objective=target, ctx=None), mods=[],
                           hex_entries=Assumptions.hex_entries)


def test_the_gap_reads_each_other_entry_at_the_scale_the_score_gives_it():
    me = hex_search()
    Assumptions.hexblast_other(me, [hexed()])
    assert me.hex_gains == {"Vulnerability": {("Herald of Blood", ""): 200.0, ("Best Bleed DPS", "Slam"): 40.0}}
    me.hex_on = {"Vulnerability": (0.75, False)}
    mods, notes = Assumptions.hexblast_gap(me)
    assert models.added_total(mods) == pytest.approx(-(200 * 0.5 + 40 * 0.25) * 0.25) and notes
    # a score of the main skill alone holds no other damage; a request can forbid the entry
    alone = hex_search(full=False)
    Assumptions.hexblast_other(alone, [hexed()])
    alone.hex_on = me.hex_on
    assert Assumptions.hexblast_gap(alone) == ([], [])
    me.build.ctx = SimpleNamespace(request=SimpleNamespace(forbid_ledger_entries=[models.HEXBLAST_GAP_ENTRY]))
    assert Assumptions.hexblast_gap(me) == ([], [])


def test_an_effect_on_death_isnt_in_the_score_so_loses_nothing():
    me = hex_search()
    me.build.objective.on_death = {"Herald of Blood", "Slam"}
    Assumptions.hexblast_other(me, [hexed()])
    me.hex_on = {"Vulnerability": (0.0, True)}
    assert Assumptions.hexblast_gap(me) == ([], [])


def test_no_curse_note_still_calls_the_gap_not_modelled():
    text = (ROOT / "builder" / "search" / "models.py").read_text(encoding="utf-8")
    assert "OVERCOUNT of that share, not modelled" not in text and '"OVERCOUNT of that share' not in text


# O5 -------------------------------------------------------------------------------------------------------------------
def charm_side(uses, cast=0.8):
    main = models.Skill("Spark", group=2, spell=True, cast_time=0.7)
    meta = models.Skill("Cast on Charm Use", group=6, energy=True, level=20)
    spell = models.Skill("Fireball", group=6, spell=True, triggered=True, cast_time=cast)
    stats = {"_boss_power": (20.0, ""), "Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "_charm_uses": uses,
             "_charm_charges": sum(r * n for r, n in uses), "_charm_basis": "test"}
    mods, notes, _ = models.energy_model(models.Inputs(), stats, [main, meta, spell], main)
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate" and m["skill"] == "Fireball")
    return rate, next(n for n in notes if n["label"].startswith("Cast on Charm Use triggers"))["basis"]


def test_one_charm_use_fills_the_gem_at_most_once(monkeypatch):
    # Energy a charge at level 20: 2 x the gem's own increase; a 0.8 s Spell's round costs 80
    each = 2.0 * models.energy_multiplier("Cast on Charm Use", {k: 0.0 for k in models.ENERGY_INPUTS}, False, False, 20)
    assert 80 * each > 80 > 20 * each  # (an 80-charge use overfills it, a 20-charge one doesn't fill it)
    rate, basis = charm_side([(0.05, 80.0)])
    assert rate == pytest.approx(0.05, abs=1e-3) and "one charm use fills Cast on Charm Use at most once" in basis
    # small uses: whole uses a round, the rest lost
    small, _ = charm_side([(0.2, 20.0)])
    whole = -(-80 // (20 * each))
    assert small == pytest.approx(0.2 / whole, abs=1e-3)
    monkeypatch.setattr(models, "META_ENERGY_EVENT_LIMIT", False)
    assert charm_side([(0.05, 80.0)])[0] == pytest.approx(0.05 * 80 * each / 80, abs=1e-3)  # (before)


def test_each_charm_is_a_source_of_its_own():
    stats = {"_charm_uses": [(0.05, 80.0), (0.2, 20.0)]}
    assert models.event_sources("charm", stats, 16.0) == [(pytest.approx(8.0), 0.05), (pytest.approx(8.0), 0.2)]
    assert models.event_sources("charm", {}, 16.0) == [(16.0, 0.0)]  # (uses not read: no limit, said in the note)
    assert "weren't read here" in models.energy_gain("Cast on Charm Use", {"_charm_charges": 1.5}, "Spark")[1]
    assert "weren't read" not in models.energy_gain("Cast on Charm Use", {**stats, "_charm_charges": 8.0}, "Spark")[1]
    assert models.event_sources("block", {}, 50.0) == [(50.0, pytest.approx(2.0))]


def test_the_charms_uses_come_from_the_flask_models_own_reading():
    from builder.search import flasks

    charm = {"kind": "Charm", "chargesUsed": 20, "duration": 4.0, "gainBase": 0}
    uses, how = flasks.charm_uses([(charm, "Rarity: Magic\nCharm")], flasks.Charges(charm=10.0))
    assert uses == [(pytest.approx(0.25), 20)] and "0.250 uses/s x 20 charges" in how
    assert flasks.charm_charges_used([(charm, "Rarity: Magic\nCharm")], flasks.Charges(charm=10.0)) == (pytest.approx(5.0), how)


# O6 -------------------------------------------------------------------------------------------------------------------
def test_rage_and_darkness_share_one_space():
    space = conditions.shared_space
    # nothing spends the Darkness: the faster one ends up with the space
    assert space(4.0, 30.0, 3.0, 30.0, None) == (30.0, 0.0) and space(2.0, 30.0, 3.0, 30.0, None) == (0.0, 30.0)
    # an Ambush every 10 s, 2 Rage against 3 Darkness a second: from 13.3 Rage up to 20 while there is room, back to 13.3
    rage, dark = space(2.0, 30.0, 3.0, 30.0, 10.0)
    assert rage == pytest.approx(16.667, abs=0.01) and dark == pytest.approx(16.667, abs=0.01)
    # Rage that comes faster keeps its maximum and leaves the Ambush none
    assert space(5.0, 30.0, 3.0, 30.0, 10.0) == (pytest.approx(30.0), pytest.approx(0.0))
    # a higher maximum Rage keeps the room above the Darkness's; no Rage: the Darkness as it comes
    assert space(2.0, 45.0, 3.0, 30.0, None) == (15.0, 30.0)
    assert space(0.0, 30.0, 3.0, 30.0, 5.0) == (0.0, 15.0) and space(4.0, 30.0, 0.0, 30.0, 5.0) == (30.0, 0.0)
    for cycle in (0.5, 2.0, 7.0, 30.0):  # (never more than the space, never less than nothing)
        for net in (0.5, 3.0, 9.0):
            rage, dark = space(net, 30.0, 3.0, 30.0, cycle)
            assert 0.0 <= rage <= 30.0 + 1e-6 and 0.0 <= dark <= min(30.0, 3.0 * cycle) + 1e-6


def test_dark_fortune_pushes_out_the_rage_it_outruns(monkeypatch):
    stats = {"MaximumRage": 30.0, conditions.RAGE_REGEN_FIELD: 2.0}
    assert conditions.rage_held([], dict(stats))[0] == 30.0
    flow = {conditions.RAGE_DARKNESS_KEY: (3.0, None, 30, "Dark Fortune 3/s")}
    seen = {**stats, **flow}
    held, basis = conditions.rage_held([], seen)[:2]
    assert held == 0.0 and "share one space" in basis and "Dark Fortune 3/s" in basis
    assert seen[conditions.RAGE_NET_KEY] == (2.0, 30.0, 30.0) and seen["_rage_steady"] is None
    held, basis = conditions.rage_held([], {**stats, conditions.RAGE_REGEN_FIELD: 5.0, **flow})[:2]
    assert held == 30.0 and "Rage comes faster" in basis
    monkeypatch.setattr(conditions, "RAGE_DARKNESS", False)
    assert conditions.rage_held([], {**stats, **flow})[0] == 30.0


def test_an_ambush_finds_only_the_darkness_the_rage_leaves():
    from builder.preview import stealth

    build = SimpleNamespace(rage_net=(5.0, 30.0, 30.0))
    # Dark Fortune's 15 over 5 s is pushed out; Conceal's 10 come one attack before the Ambush
    found, how = stealth.darkness_beside_rage(build, 25.0, 15.0, 10.0, 5.0, 30)
    assert found == pytest.approx(10.0) and "10.0 Darkness an Ambush, not 25.0" in how
    build.rage_net = None
    assert stealth.darkness_beside_rage(build, 25.0, 15.0, 10.0, 5.0, 30) == (25.0, "")
    build.rage_net = (5.0, 30.0, 12.0)  # (a Rage that keeps decaying at 12: 18 are free)
    assert stealth.darkness_beside_rage(build, 25.0, 15.0, 10.0, 5.0, 30) == (25.0, "")


def test_the_darkness_a_build_makes_is_published_for_its_rage(monkeypatch):
    from builder.preview import assassin, stealth
    from builder.search import valour

    build = SimpleNamespace(call=lambda m, **kw: {"lines": []} if m == "sourceLines" else {"groups": []}, ambush_darkness=None)
    monkeypatch.setattr(stealth, "ambush_inputs", lambda b: {"max": 30})
    monkeypatch.setattr(assassin, "dark_fortune_regen", lambda b: 3.0)
    assert stealth.darkness_flow(build, {}) == (3.0, None, 30, "Dark Fortune 3/s")
    build.ambush_darkness = (25.0, 5.0, "the row")
    assert stealth.darkness_flow(build, {}) == (5.0, 5.0, 30, "the row")
    monkeypatch.setattr(valour, "blocks_rage", lambda texts: True)
    assert stealth.darkness_flow(build, {}) is None
    monkeypatch.setattr(valour, "blocks_rage", lambda texts: False)
    monkeypatch.setattr(assassin, "dark_fortune_regen", lambda b: 0.0)
    build.ambush_darkness = None
    assert stealth.darkness_flow(build, {}) is None


# O7 -------------------------------------------------------------------------------------------------------------------
UNSLOWED = "Your speed is unaffected by Slows"


def test_a_freeze_still_stops_you_when_slows_dont(monkeypatch):
    stats = {"_boss": "Pinnacle (worst case)", "enemySkillTime": 0.7, "AilmentThreshold": 2500.0, "Life": 5000.0,
             "ColdTakenHit": 1900.0, "FreezeAvoidChance": 0, "SelfFreezeDuration": 100}
    up, bare, _ = boss_hits.boss_freeze_on_you(stats, [])
    held_up, held_bare, row = boss_hits.boss_freeze_on_you(stats, [UNSLOWED])
    assert (held_up, held_bare) == (up, bare) and up > 0 and "taken as less Speed" in row["basis"]
    monkeypatch.setattr(boss_hits, "FROZEN_UNSLOWED", False)
    assert boss_hits.boss_freeze_on_you(stats, [UNSLOWED])[:2] == (0.0, 0.0)  # (before)


def test_the_frozen_time_is_speed_pob_cant_drop():
    assert boss_hits.frozen_speed_mod(-16.0, [UNSLOWED]) == ("Speed", "MORE", -16.0)
    assert boss_hits.frozen_speed_mod(-30.0, ["5% increased Attack Speed"]) == ("ActionSpeed", "INC", -30.0)
    st = {"Life": 1857.0, "AilmentThreshold": 929.0, "ColdTakenHit": 1070.0, "enemySkillTime": 0.51, "EvadeChance": 0,
          "EffectiveBlockChance": 0, "ActionSpeedMod": 1.0, "_boss": "Olroth, Origin of the Fall"}
    plain, frozen, _ = boss_hits.chill_and_freeze_on_you(dict(st), dict(st), [])
    inc, same, _ = boss_hits.chill_and_freeze_on_you(dict(st), dict(st), [UNSLOWED])
    # the Chill is gone with that line, the Frozen time isn't
    assert same == pytest.approx(frozen) and inc == pytest.approx(-100 * frozen) and plain < inc < 0
