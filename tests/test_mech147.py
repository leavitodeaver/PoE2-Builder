"""MECH147 (R10, MECH-A lane): pins for the 1.0 changes and audit fixes of this job."""
import pytest

from builder.search import models


def test_a_minion_main_divides_critical_weakness_by_its_minions_crit_scale():
    """AUDIT65 A65-16 (1.0.0 line 559): a summon's damage is its minions' hits, so 1.0's total Critical Weakness is
    divided by the minions' own crit scale (minionCritScale), not the summoning gem's x1."""
    row = {"critScale": 1.0, "minionCritScale": 3.0}
    assert models.crit_weakness_scale(row, True) == 3.0
    assert models.crit_weakness_scale(row, False) == 1.0  # (a player main: its own scale)
    assert models.crit_weakness_scale({"critScale": 2.5}, True) == 2.5  # (no minion read: the skill's own)
    assert models.crit_weakness_scale({}, False) == 1.0


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_minions_crit_scale_turns_a_total_add_into_their_right_base(engine):
    """A65-16 on real PoB: with +200% Critical Hit Chance on the minions, minionCritScale reads it (x3 at least) and the
    BASE it gives adds exactly +4% total to the minions' crit (the summoning gem's own critScale stays near 1)."""
    def minion_crit(mods):
        engine.call("setAssumptions", mods=mods, fields=[])
        return models.number(engine.call("stats", fields=["Minion.CritChance"]).get("Minion.CritChance"))

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Raise Zombie", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    try:
        inc = [models.raw_mod("CritChance", "INC", 200.0, minion=True)]
        engine.call("setAssumptions", mods=inc, fields=[])
        row = next(s for s in engine.call("activeSkills", critScale=True)["skills"] if s["name"] == "Raise Zombie")
        scale = models.number(row.get("minionCritScale"))
        before = minion_crit(inc)
        after = minion_crit(inc + [models.raw_mod("SelfCritChance", "BASE", 4.0 / scale, enemy=True)])
        print("PROBE minionCritScale", scale, "critScale", row.get("critScale"), "minion crit", before, "->", after)
        assert scale >= 3.0
        if before or after:  # (PoB's minion crit output where it lists it; the scale above is the pin either way)
            assert after - before == pytest.approx(4.0, abs=0.05)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")


def test_pob_takes_the_1_0_poison_duration_override_on_a_poisoning_hit(engine):
    """AUDIT65 A65-60 (1.0.0 line 547): the Poison half of the duration pin. Fireball with 100% chance to Poison and added
    Chaos damage (both raw mods, no weapon needed) Poisons, for 1.0's 4 s. (E0: the live 1.0.1 data has the 4 s itself, so
    the override changes nothing. Was: twice 0.5's 2 s.)"""
    from builder.search import conditions

    poisons = [models.raw_mod("PoisonChance", "BASE", 100.0), models.raw_mod("ChaosMin", "BASE", 50.0),
               models.raw_mod("ChaosMax", "BASE", 100.0)]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    try:
        engine.call("setAssumptions", mods=poisons, fields=[])
        before = engine.call("stats", fields=["PoisonDuration"])
        engine.call("setAssumptions", mods=poisons + conditions.ailment_duration_mods([]), fields=[])
        after = engine.call("stats", fields=["PoisonDuration"])
        print("PROBE poison duration", before, after)
        p0, p1 = models.number(before.get("PoisonDuration")), models.number(after.get("PoisonDuration"))
        assert p0 == pytest.approx(4.0, rel=0.02) and p1 == pytest.approx(p0)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")


def test_twisted_pact_under_1_0_inflicts_into_the_one_pool_and_has_no_dot(monkeypatch):
    """1.0.0 line 544 (R101-3): Corrupted Blood deals no damage: Twisted Pact's PoB DoT zeroed; its Corrupted Blood (best
    judgment: Corrupting Cry's amount a trigger at its warcry's level, x1.5 on a Unique) joins Corrupting Cry's pool, so
    its gain is the pool's with both less the Cry's alone."""
    from builder.search import bosses, conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    dps = conditions.boss_pool(bosses.of({}).name) / 100
    stats = {"FullDPS": dps}
    part = {"rate": 0.2, "where": "Infernal Cry", "level": 20.0}
    alone, mods, notes = models.twisted_pact_10([part], stats)
    assert mods == [models.raw_mod("Damage", "MORE", -100, models.TWISTED_PACT)]
    each = 2372.0 * 10.0  # (RECHECK4: Twisted Pact's own 1.0 table at 20, x20 Power x 50% less on a Unique)
    share = bosses.life_share_of_pool(bosses.of({}).name)
    pool = conditions.boss_pool(bosses.of({}).name)
    assert alone == pytest.approx(models.corrupted_blood_extra(0.2 * each, dps, pool * share, pool * (1 - share))[0])
    assert "RECHECK4" in notes[0]["basis"] and notes[0]["confidence"] == "LOW"
    beside, _, _ = models.twisted_pact_10([part], stats, cry_inflict=0.3 * each)
    both = models.corrupted_blood_extra(0.5 * each, dps, pool * share, pool * (1 - share))[0]
    cry = models.corrupted_blood_extra(0.3 * each, dps, pool * share, pool * (1 - share))[0]
    assert beside == pytest.approx(both - cry) and beside <= alone + 1e-9  # (one pool: never two)
    assert models.twisted_pact_10([], stats) == (0.0, [], [])


def test_twisted_pact_reads_its_more_per_10_upfront_life_cost(monkeypatch):
    """RECHECK4 (the 1.0 files): Twisted Pact inflicts 1.05-2.5% more per 10 upfront Life cost of its warcry, and
    Paquate's Pact makes the warcry cost 10% of maximum Life a use Recently, up to 30%: the build's rate decides."""
    from builder.search import bosses, conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    # 0.5 uses a second: 2 in 4 s -> 20% of 5,000 = 1,000 Life; at 20 2% per 10 -> 1 + 0.02 x 100 = x3.
    assert models.twisted_pact_life_more_10(0.5, 5000.0, 20)[:2] == pytest.approx((1000.0, 3.0))
    assert models.twisted_pact_life_more_10(2.0, 5000.0, 1)[:2] == pytest.approx((1500.0, 1 + 0.0105 * 150))  # (cap 30%)
    assert models.twisted_pact_life_more_10(0.1, 5000.0, 40)[:2] == pytest.approx((200.0, 1 + 0.025 * 20))
    assert models.twisted_pact_life_more_10(0.0, 5000.0, 20)[1] == 1.0  # (no use Recently: no Life cost, no more)
    pool = conditions.boss_pool(bosses.of({}).name)
    dps = pool / 100
    part = {"rate": 0.5, "where": "Infernal Cry", "level": 20.0}
    share = bosses.life_share_of_pool(bosses.of({}).name)
    added, _, notes = models.twisted_pact_10([part], {"FullDPS": dps, "Life": 5000.0})
    each = 2372.0 * 10.0 * 3.0
    assert added == pytest.approx(models.corrupted_blood_extra(0.5 * each, dps, pool * share, pool * (1 - share))[0])
    assert "Life cost 20% of 5,000" in notes[0]["basis"]


def test_anaemia_raises_corrupted_bloods_extra_life_loss_under_1_0(monkeypatch):
    """RECHECK4 (the 1.0 files): 'Inflict Anaemia on Hit, increasing additional Life Loss from Corrupted Blood by N%'
    (GenesisTreeAmuletAnaemiaOnHit, 2-3; KeywordPopups Anaemia, 60 s): each point removed from the pool takes 1 + N%
    extra Life; the 0.5 '+N debuffs' line counts nothing under 1.0."""
    from builder.search import bosses, conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    line = "Inflict Anaemia on Hit, increasing additional Life Loss from Corrupted Blood by 3%"
    assert models.anaemia_10([line], {"Speed": 1.0})[0] == 3.0
    assert models.anaemia_10([line], {"Speed": 0.0})[0] == 0.0  # (no hits: never inflicted)
    assert models.anaemia_10(["Anaemia allows +3 Corrupted Blood debuffs to be inflicted on enemies"], {"Speed": 1})[0] == 0
    # the pool arithmetic: inflict >= dps, no shield: the Life phase runs at (1 + k) x dps
    assert models.corrupted_blood_extra(200.0, 100.0, 1000.0, 0.0, 1.03)[0] == pytest.approx(1000 / (1000 / 203) - 100)
    assert models.corrupted_blood_extra(200.0, 100.0, 1000.0, 0.0)[0] == pytest.approx(100.0)  # (doubled, as before)
    spark = models.Skill("Spark", 1, spell=True)
    cry, cc = models.Skill("Infernal Cry", 2), models.Skill("Corrupted Cry", 2, triggered=True)
    stats = {"Speed": 1.4, "FullDPS": conditions.boss_pool(bosses.of({}).name) / 100, models.CRY_LEVELS: {2: 20}}
    groups = {2: {"speed": 0.25, "_press": None, "name": "Infernal Cry"}}
    _, plain = models.corrupting_cry_model([spark, cry, cc], stats, spark, groups)
    _, old = models.corrupting_cry_model([spark, cry, cc], stats, spark, groups, anaemia=(2.0, "Anaemia (+3)"))
    assert plain[0]["value"] == old[0]["value"]  # (a 0.5 reading's tuple: no boost under 1.0)
    _, with_a = models.corrupting_cry_model([spark, cry, cc], stats, spark, groups,
                                            anaemia=models.anaemia_10([line], stats))
    gain = lambda n: float(n[0]["value"].strip("+ DPS").replace(",", ""))
    assert gain(with_a) > gain(plain) and "Anaemia:" in with_a[0]["basis"]
    assert plain[0]["cb_inflict"] == pytest.approx(0.25 * 1458.0 * 10.0)  # (RECHECK4: the 1.0 data)
    part = {"rate": 0.2, "where": "Infernal Cry", "level": 20.0}
    assert (models.twisted_pact_10([part], stats, anaemia=3.0)[0] > models.twisted_pact_10([part], stats)[0])


def test_pob_scores_no_twisted_pact_dot_with_the_1_0_zero(engine):
    """1.0.0 line 544 on real PoB: Twisted Pact inflicts no Corrupted Blood DoT any more. (E0: the live 1.0.1 data has no
    such DoT, so PoB counts none and twisted_pact_10's zero mod changes nothing. Was: the mod took 0.5's DoT out.)"""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0}], main=True, fullDPS=True, fields=[])
    engine.call("setGroup", gems=[{"name": "Infernal Cry", "level": 20, "quality": 0},
                                  {"name": "Paquate's Pact", "level": 1, "quality": 0}], fullDPS=True, fields=[])
    try:
        engine.call("setAssumptions", mods=[], fields=[])
        before = engine.call("stats", fields=["FullDPS", "CorruptingBloodDPS"])
        zero = models.twisted_pact_10([{"rate": 0.1, "where": "x", "level": 20}], {"FullDPS": 1.0})[1]
        engine.call("setAssumptions", mods=zero, fields=[])
        after = engine.call("stats", fields=["FullDPS", "CorruptingBloodDPS"])
        print("PROBE twisted pact", before, after)
        assert models.number(before.get("FullDPS")) == pytest.approx(models.number(after.get("FullDPS"))) and before["FullDPS"] > 0
        assert not models.number(before.get("CorruptingBloodDPS")) and not models.number(after.get("CorruptingBloodDPS"))
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")


def _value(mods, name):
    return next(m["value"] for m in mods if m["name"] == name) / 100


def test_a_gas_clouds_necrotic_poison_is_outside_the_limit_under_1_0(monkeypatch):
    """1.0.0 lines 548 / 549: a gas cloud's Poison is Necrotic: the headline's Poisons at the limit don't cut it, and it
    pushes none of them out (0.5: cut, test_mech115)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods = [models.added_input("GasArrowCloud", 40.0)]
    notes = [{"poison_pool": ("AddedGasArrowCloud", 40.0, 1.0)}]
    out, rows = models.poison_pool_model(mods, notes, (100.0, 1.0, "main"), 1.0)
    assert _value(out, "AddedGasArrowCloud") == pytest.approx(40.0) and rows == []
    # a regular source beside it still shares the limit
    mods2 = mods + [models.added_input("BlockPoison", 30.0)]
    notes2 = notes + [{"poison_pool": ("AddedBlockPoison", 30.0, 1.0)}]
    out, rows = models.poison_pool_model(mods2, notes2, (100.0, 1.0, "main"), 1.0)
    assert _value(out, "AddedGasArrowCloud") == pytest.approx(40.0) and _value(out, "AddedBlockPoison") == 0.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    out, _ = models.poison_pool_model(mods, notes, (100.0, 1.0, "main"), 1.0)
    assert _value(out, "AddedGasArrowCloud") == pytest.approx(0.0)


def test_splinter_of_lorrata_under_1_0_makes_every_poison_necrotic(monkeypatch):
    """1.0.0 line 538: Splinter of Lorrata 'causes Poison you inflict to be Necrotic': PoB's limit lifted for every skill,
    the pool unlimited, and Herald of Plague's spread 0 (Necrotic can't be Spread: poe2db 1.0, best judgment)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    old = "Any number of Poisons from this Weapon can affect a target at the same time"
    for text in (old, "Poison you inflict is Necrotic", "Causes Poison you inflict to be Necrotic"):
        assert models.all_poison_necrotic([text]), text
    assert not models.all_poison_necrotic(["Targets can be affected by +1 of your Poisons at the same time"])
    mods = [models.added_input("HeraldOfPlague", 25.0)]
    out, notes, limit = models.necrotic_poison_model(mods, [old])
    assert limit == float("inf") and _value(out, "AddedHeraldOfPlague") == 0.0
    assert models.raw_mod("PoisonStacks", "OVERRIDE", models.NECROTIC_STACKS) in out
    assert models.raw_mod("PoisonCanStack", "FLAG", 1) in out
    assert "RE-CHECK" in notes[0]["basis"] and "+25.0" in notes[0]["basis"]
    assert models.necrotic_poison_model(mods, ["something else"]) == (mods, [], None)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.necrotic_poison_model(mods, [old]) == (mods, [], None)  # (0.5: PoB's own weapon-only parse)


def test_necrotic_poison_dps_is_base_magnitude_over_the_base_duration(monkeypatch):
    """Plague Bearer's nova (line 1063) and other unscalable Necrotic sources: 20% of the hit a second for the base
    Poison duration (4 s under 1.0), less the boss's Chaos resistance, every one acting."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    dps, how = models.necrotic_poison_dps(0.5, 10_000.0, 25.0)
    assert dps == pytest.approx(0.5 * 10_000 * 0.2 * 4 * 0.75) and "outside the limit" in how
    assert models.necrotic_poison_dps(0.0, 1.0)[0] == 0.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.necrotic_poison_dps(1.0, 100.0)[0] == pytest.approx(100 * 0.2 * 2)


def test_an_electrocute_rate_already_exists_for_innervate():
    """GEM77's find (Innervate 1.0, line 1278) said no Electrocute rate exists: models.buildup_rate / immobilise_rate
    already give the boss's Electrocutes a second from the build's buildup (MECH41); pinned here for GEM77's reader."""
    stats = {"Speed": 4.0, "HitChance": 100, "ElectrocuteBuildupAvg": 10.0}
    rate = models.buildup_rate(stats, "Electrocute")
    assert rate == pytest.approx(1 / models.immobilise_period(stats, "Electrocute")) and rate > 0
    assert models.immobilise_rate(stats, {"electrocute"})[0] == pytest.approx(rate)


def test_corrupted_blood_held_on_average_follows_the_pool_phases():
    """For Blood Boil (line 744) / Bloodbarrier's parry (217): the pool held over the fight (corrupted_blood_extra's
    phases)."""
    # no shield, inflicting slower than the damage: every point is removed at once: nothing held
    assert models.corrupted_blood_held(100.0, 1000.0, 100_000.0, 0.0)[0] == pytest.approx(0.0)
    # inflicting faster than the damage on a 100k Life boss: the pool climbs at 4000/s to its 50k cap
    held, how = models.corrupted_blood_held(5000.0, 1000.0, 100_000.0, 0.0)
    t = 100_000 / 2000  # (every Life point doubled)
    area = 50_000 / 2 * 12.5 + 50_000 * (t - 12.5)
    assert held == pytest.approx(area / t) and "held" in how
    # a shield phase: banked linearly (100/s for 100 s = 10k), then drained at 900/s in the Life phase
    held = models.corrupted_blood_held(100.0, 1000.0, 100_000.0, 100_000.0)[0]
    bank, t_full = 10_000.0, 10_000 / 900
    t_life = t_full + (100_000 - 2000 * t_full) / 1100
    assert held == pytest.approx((bank / 2 * 100 + bank / 2 * t_full) / (100 + t_life))
    assert models.corrupted_blood_held(0.0, 1.0, 1.0, 0.0)[0] == 0.0


def test_bloodbarrier_under_1_0_inflicts_twice_your_life_a_block_into_the_one_pool(monkeypatch):
    """1.0.0 line 216 (existing items affected): 200% of your maximum Life of Corrupted Blood a Block, at the boss's
    blocked hits a second; its gain beside other sources is the pool's with all less without it; 0.5: nothing here."""
    from builder.search import boss_hits, bosses, conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(boss_hits, "block_share", lambda stats: 0.5)
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: 2.0)
    pool = conditions.boss_pool(bosses.of({}).name)
    share = bosses.life_share_of_pool(bosses.of({}).name)
    stats = {"Life": 5000.0, "FullDPS": pool / 100}
    old = "Inflict Corrupted Blood for 5 seconds on Block, dealing 50% of your maximum Life as Physical damage per second"
    new = "Inflict Corrupted Blood equal to 200% of your maximum Life when you Block"
    inflict = 0.25 * 2.0 * 5000.0
    for text in (old, new):
        gain, notes = models.bloodbarrier_10([text], stats)
        assert notes[0]["cb_inflict"] == pytest.approx(inflict)
        assert gain == pytest.approx(models.corrupted_blood_extra(inflict, pool / 100, pool * share, pool * (1 - share))[0])
    beside, _ = models.bloodbarrier_10([new], stats, other_inflict=1000.0)
    both = models.corrupted_blood_extra(inflict + 1000, pool / 100, pool * share, pool * (1 - share))[0]
    alone = models.corrupted_blood_extra(1000.0, pool / 100, pool * share, pool * (1 - share))[0]
    assert beside == pytest.approx(both - alone)
    assert models.bloodbarrier_10(["nothing"], stats) == (0.0, [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.bloodbarrier_10([old], stats) == (0.0, [])


def test_eternal_flame_iii_names_include_inferno():
    """1.0.0 line 1243 (REL1 / GEM77 routing): Eternal Flame III's 1.0 name Inferno matches, through renames10 when
    present."""
    names = models.eternal_flame_iii_names()
    assert "Eternal Flame III" in names and "Inferno" in names


def test_thrashing_vines_lock_on_faster_with_cast_speed_under_1_0(monkeypatch):
    """1.0.0 line 1001: the vines' 0.5 s lock-on interval scales with cast speed modifiers (x2 cast speed: 0.25 s);
    0.5 keeps 0.5 s."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.vines_retarget(2.0, 1.0) == pytest.approx(0.25)
    assert models.vines_retarget(1.0, 1.0) == pytest.approx(0.5)
    assert models.vines_retarget(0.0, 1.0) == models.VINES_RETARGET
    assert models.vines_hits_per_second(10.0, 100.0, 0.25) == pytest.approx(10.0)  # (a huge boss: every vine)
    assert models.vines_hits_per_second(10.0, 0.0, 0.25) > models.vines_hits_per_second(10.0, 0.0, 0.5)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.vines_retarget(2.0, 1.0) == models.VINES_RETARGET


def test_grim_pillars_make_5_crystals_for_creeping_chill_under_1_0(monkeypatch):
    """1.0.0 line 1042 (routed from MECHBB1): Grim Pillars creates 5 pillars (was 8): Creeping Chill's crystals a use."""
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert conditions.CREEPING_CRYSTALS.get("Grim Pillars", 1) == 5
    assert conditions.CREEPING_CRYSTALS.get("Frozen Locus", 1) == 1
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.CREEPING_CRYSTALS.get("Grim Pillars", 1) == 8


def test_evidence_publishes_the_bosss_poisoned_share():
    """MECHBB1's ask: build.ailment_uptimes carries "Poisoned" (the Poisoned box's own share function)."""
    import inspect

    from builder.search import conditions

    src = inspect.getsource(conditions)
    assert '"Poisoned": _ailment_share("Poison")(stats)' in src


def test_a_trap_thrown_reads_the_builds_trap_skills_use_rates():
    """NEWS1's find (conditions.event_rates): "when you throw a Trap" reads the build's trap skills (type Trapped, or a
    gem tagged Trap), on their own use rates; none: 0, said."""
    from builder.search import conditions

    texts = ["Gain Arcane Surge when you throw a Trap"]
    groups = [{"index": 2, "gems": [{"name": "Poison Trap"}]}]
    gems = {"Poison Trap": {"tags": ["Trap", "Chaos"], "skillTypes": []}}
    rates = conditions.event_rates(groups, gems, "Spark", {"Spell"}, 2.0,
                                   lambda idx: [{"index": 2, "cooldown": 4.0}], texts)
    assert rates["Trapped"][0] == pytest.approx(0.25) and "Poison Trap" in rates["Trapped"][1]
    none = conditions.event_rates([], {}, "Spark", {"Spell"}, 2.0, lambda idx: [], texts)
    assert none["Trapped"] == (0.0, "no Trap skill in the build's enabled groups: 0")
    main = conditions.event_rates([], {}, "Fire Trap", {"Trapped"}, 1.5, lambda idx: [], texts)
    assert main["Trapped"][0] == 1.5
    assert conditions.EVENT_WORDS["Trapped"].search("when your Traps are thrown")
    assert not conditions._event_kind_of({"tagString": "Trappable, Spell"}, "Trapped")


def test_decay_on_the_boss_for_a_remover_follows_the_sources_rates(monkeypatch):
    """Row 545 (NEWD1's Soul Extraction): Decay inflicted a second by the build's sources against the remover's rate;
    the note's numbers per level; 0.5: no Decay."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.decay_per_second_10("Contagion", 20) == pytest.approx(47.0, abs=0.05)
    assert models.decay_per_second_10("Contagion", 1) == pytest.approx(58 / 60)
    assert models.decay_per_second_10("Profane Ritual", 7) == pytest.approx(39.0)
    # (RECHECK4: the 1.0 data; Essence Drain now has its table, Profane Decay 246-11,896 a minute at 1-20)
    assert models.decay_per_second_10("Essence Drain", 20) == pytest.approx(13644 / 60)
    assert models.decay_per_second_10(models.PROFANE_DECAY, 20) == pytest.approx(11896 / 60)
    assert models.decay_per_second_10("Soul Extraction", 20) == 0.0  # (a remover, not a source)
    share, how = models.decay_on_target([("Profane Ritual", 326.1, 0.5)], 334.5)
    assert share == pytest.approx(326.1 * 0.5 / 334.5) and "RE-CHECK" in how
    assert models.decay_on_target([("Profane Ritual", 326.1, 1.0), ("Contagion", 47.0, 1.0)], 334.5)[0] == 1.0
    # a bank from the walk-in covers the start of the channel
    banked = models.decay_on_target([("Contagion", 47.0, 1.0)], 334.5, bank_seconds=10.0, channel=20.0)[0]
    lasts = 470.0 / (334.5 - 47.0)
    assert banked == pytest.approx((lasts + 47 / 334.5 * (20 - lasts)) / 20)
    assert models.decay_on_target([], 334.5)[0] == 0.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.decay_on_target([("Contagion", 47.0, 1.0)], 334.5)[0] == 0.0


def test_long_fuse_no_longer_waits_out_the_fuse_under_1_0(monkeypatch):
    """1.0.0 line 1282: Long Fuse I / II no longer make Grenades detonate only at the end of their duration."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.grenade_wait_only() == ()
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.grenade_wait_only() == ("Long Fuse I", "Long Fuse II")


def test_garukhans_resolve_joins_the_combo_gems_under_1_0(monkeypatch):
    """1.0.0 line 1260 (MECHCB1's ask): Garukhan's Resolve is used at Combo, so evidence reads _combo_on_use for it."""
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert "Garukhan's Resolve" in conditions.combo_gems()
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "Garukhan's Resolve" not in conditions.combo_gems()


def test_enduring_impact_gains_a_charge_per_heavy_stun_at_the_bosss_power_under_1_0(monkeypatch):
    """1.0.0 lines 1239 / 1240 (MECHCB1's ask): +10% / +15% Surpassing Chance per enemy Power on Heavily Stunning, read
    at the boss's Power (BOSS_POWER 20: 2 / 3 charges a Heavy Stun)."""
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    sup = conditions.endurance_supports()
    assert sup["Enduring Impact I"] == ("stun", pytest.approx(0.10 * models.BOSS_POWER))
    assert sup["Enduring Impact II"] == ("stun", pytest.approx(0.15 * models.BOSS_POWER))
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.endurance_supports()["Enduring Impact I"] != sup["Enduring Impact I"]


def test_ancestral_spirits_alive_reads_the_main_skills_totem_limit():
    """MECHCB1's ask (1.0.0 line 609): one Ancestral Spirit a Totem up, the main skill's Totem Limit; 0 with none."""
    from builder.search import conditions

    class Build:
        def __init__(self, rows):
            self.rows = rows

        def call(self, name, **_):
            return {"skills": self.rows}

    c = conditions.Conditions.__new__(conditions.Conditions)
    c.main_skill = "Shockwave Totem"
    c.build = Build([{"name": "Shockwave Totem", "totemLimit": 2}])
    n, how = c._ancestral_spirits_alive()
    assert n == 2 and "Totem Limit 2" in how
    c.build = Build([{"name": "Shockwave Totem"}])
    assert c._ancestral_spirits_alive()[0] == 0


def test_ice_bite_under_1_0_counts_its_own_9_s_buff_not_the_4_s_box(monkeypatch):
    """1.0.0 lines 1268 / 1269: Ice Bite's buff lasts 6 s x 1.5 against a Unique; the shared 'Frozen Recently' box
    weighs it at a 4 s window, so the gap is added as the same gain-as on the supported skill."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.ice_bite_10(25, 0.1, 0.4, "Ice Shot")  # one Freeze every 10 s: 9 s of buff (90%), box 40%
    assert len(mods) == 1 and mods[0]["value"] == pytest.approx(25 * (0.9 - 0.4))
    assert notes[0]["share"] == pytest.approx(0.9)
    assert models.ice_bite_10(25, 0.0, 0.0, "Ice Shot") == ([], [])  # (no Freeze: nothing)
    mods, _ = models.ice_bite_10(25, 0.1, 0.03, "Ice Shot")  # (a box under 5% is off: the whole share added)
    assert mods[0]["value"] == pytest.approx(25 * 0.9)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.ice_bite_10(25, 0.1, 0.4, "Ice Shot") == ([], [])


def test_pob_reads_ice_bites_gain_and_takes_the_gap_mod(engine):
    """1.0.0 lines 1268 / 1269 on real PoB: the bridge reads Ice Bite's gain-as stat off the supported skill, and the
    gap mod ice_bite_10 returns raises that skill's DPS."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Frostbolt", "level": 20, "quality": 0},
                                  {"name": "Ice Bite I", "level": 1, "quality": 0}], main=True, fullDPS=True, fields=[])
    try:
        row = next(s for s in engine.call("activeSkills", supportStats=[models.ICE_BITE_GAIN_STAT])["skills"]
                   if s.get("name") == "Frostbolt")
        gain = models.number((row.get("supportStats") or {}).get(models.ICE_BITE_GAIN_STAT))
        engine.call("setAssumptions", mods=[], fields=[])
        before = models.number(engine.call("stats", fields=["TotalDPS"]).get("TotalDPS"))
        mods, _ = models.ice_bite_10(gain, 0.1, 0.0, "Frostbolt")
        engine.call("setAssumptions", mods=mods, fields=[])
        after = models.number(engine.call("stats", fields=["TotalDPS"]).get("TotalDPS"))
        print("PROBE ice bite", gain, mods, before, after)
        assert gain == 25
        assert after > before * 1.1
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")


def test_static_shocks_takes_electrocutes_only_through_its_sources(monkeypatch):
    """1.0.0 line 1160 (AUDIT66 A66-39, ruled by the manager 08 Dec 23:28): the boss's Electrocutes reach Static Shocks
    through MECHBC1's source in `sources` (r10-mechb3); MECH147's own part["electrocutes"] feed is removed (MECH148), so
    such a key adds nothing. A source with no hits read still doesn't divide by zero."""
    part = {"group": "g", "sources": [("Spark", 2.0, 0.1)], "electrocutes": ("Spark", 0.3), "duration": 4.0,
            "pulse": 100.0}
    monkeypatch.delenv("POE2_RULES", raising=False)
    with_key, notes = models.static_shocks_model([part])
    without, _ = models.static_shocks_model([{k: v for k, v in part.items() if k != "electrocutes"}])
    assert with_key == pytest.approx(without) == pytest.approx(6 / (4.0 + 1 / 0.2 - 0.25) * 100.0)
    assert "Electrocuting" not in notes[0]["basis"]
    # (an Electrocute source as MECHBC1 adds it: 0.3 a second at chance 1, no hits of its own read)
    only = {**part, "sources": [("Spark: Electrocute", 0.0, 1.0)]}
    assert models.static_shocks_model([only])[0] == 0.0  # (no attach events: 0, no division by zero)


def test_find_weakness_under_1_0_trades_the_more_crit_for_critical_weakness_on_full_life(monkeypatch):
    """1.0.0 line 1171: Ambush (renamed Find Weakness) loses its 100% more crit vs Full Life (cancelled: x0.5 under the
    same condition) and inflicts 5 Critical Weakness a hit on a Full Life boss: 2 hits a second hold the cap (10) in its
    window, 30% of the fight -> 3 stacks on average (3 / 8 s as an on-hit rate)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, hits, notes = models.find_weakness_10(100, 0.3, 2.0, "Spark")
    assert mods[0]["value"] == pytest.approx(-50) and mods[0]["enemyCondition"] == "FullLife"
    assert hits[0][1] == pytest.approx(3.0 / 8)
    stacks, _ = models.critical_weakness_stacks([], [], {}, None, 1.0, on_hit=hits)
    assert stacks == pytest.approx(3.0)
    _, slow, _ = models.find_weakness_10(100, 0.3, 0.1, "Spark")  # (0.1 hits/s: 5 x 0.8 = 4 held in the window)
    assert slow[0][1] * 8 == pytest.approx(4 * 0.3)
    _, none, _ = models.find_weakness_10(100, 0.0, 2.0, "Spark")  # (no Full Life window: the MORE still cancelled)
    assert none == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.find_weakness_10(100, 0.3, 2.0, "Spark") == ([], [], [])


def test_pob_drops_ambushs_more_crit_on_full_life_with_the_1_0_cancel(engine):
    """1.0.0 line 1171 on real PoB: with the Full Life box on, Ambush's 100% more crit is cancelled by find_weakness_10's
    mod (the crit chance back to the unsupported value's). (MECHR29, FIXUP10 item 3) Over the 1.0 data the gem is "Find
    Weakness" with no MORE at all (FIND_WEAKNESS_STAT in no stat list) and 5 stacks in FIND_WEAKNESS_STACKS_STAT: no
    cancel, and the stacks reach the model (before, its gate read 0)."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    gem = "Find Weakness"
    try:
        engine.call("setGroup", gems=[{"name": "Spark", "level": 20, "quality": 0}, {"name": gem, "level": 1, "quality": 0}],
                    main=True, fullDPS=True, fields=[])
    except Exception:  # (0.5 data: the old name)
        gem = "Ambush"
        engine.call("setGroup", gems=[{"name": "Spark", "level": 20, "quality": 0}, {"name": gem, "level": 1, "quality": 0}],
                    main=True, fullDPS=True, fields=[])
    try:
        engine.call("setConfig", vars={"conditionEnemyFullLife": True}, fields=[])
        row = next(s for s in engine.call("activeSkills", supportStats=[
            models.FIND_WEAKNESS_STAT, models.FIND_WEAKNESS_STACKS_STAT])["skills"] if s.get("name") == "Spark")
        more = models.number((row.get("supportStats") or {}).get(models.FIND_WEAKNESS_STAT))
        stacks = models.number((row.get("supportStats") or {}).get(models.FIND_WEAKNESS_STACKS_STAT))
        engine.call("setAssumptions", mods=[], fields=[])
        on = models.number(engine.call("stats", fields=["CritChance"]).get("CritChance"))
        mods, hits, _ = models.find_weakness_10(more, 0.3, 2.0, "Spark", stacks=stacks)
        engine.call("setAssumptions", mods=mods, fields=[])
        cut = models.number(engine.call("stats", fields=["CritChance"]).get("CritChance"))
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("setConfig", vars={"conditionEnemyFullLife": False}, fields=[])
        off = models.number(engine.call("stats", fields=["CritChance"]).get("CritChance"))
        print("PROBE find weakness", gem, more, stacks, on, cut, off, hits)
        if gem == "Find Weakness":
            assert more == 0 and stacks == 5 and on == pytest.approx(off) and mods == [] and hits
        else:
            assert more == 100 and on > off
        assert cut == pytest.approx(off, rel=1e-3)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("setConfig", vars={"conditionEnemyFullLife": False}, fields=[])
        engine.call("newBuild")


def test_frostfire_under_1_0_boosts_the_ignite_that_consumes_all_three_freeze_consumptions(monkeypatch):
    """1.0.0 line 1257: 25% + 3 x 25% = 100% more on the Ignite consuming a Unique's Freeze; held for its duration: one
    Freeze every 10 s, a 4 s Ignite -> 40% of the fight -> 40% more on average; PoB's 0.5 50% more vs Frozen cancelled."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.frostfire_10(50, 0.1, 4.0, "Fireball")
    cancel, boost = mods
    assert cancel["value"] == pytest.approx(100 / 1.5 - 100, abs=0.01) and cancel["enemyCondition"] == "Frozen"
    assert cancel["keywordFlags"] == ["Ignite"] and "enemyCondition" not in boost
    assert boost["value"] == pytest.approx(40.0)
    assert len(models.frostfire_10(50, 0.0, 4.0, "Fireball")[0]) == 1  # (no Freezes: only the cancel)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.frostfire_10(50, 0.1, 4.0, "Fireball") == ([], [])


def test_frostfire_ends_the_freeze_on_the_first_consuming_hit_under_1_0(monkeypatch):
    """1.0.0 lines 1257 / 566: Frostfire consumes all a Unique's Freeze consumptions at once: the Frozen share is the
    next-hit reading (shorter than the 3-hit one)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    stats = {"Speed": 2.0, "HitChance": 100.0, "FreezeBuildupAvg": 30.0, "_consumes": {"Freeze": "a support of it"}}
    three, how3 = models._immobilised_share(stats, "Freeze")
    one, how1 = models._immobilised_share({**stats, "_consumes_whole": {"Freeze"}}, "Freeze")
    assert 0 < one < three and "next hit" in how1 and "3rd hit" in how3


def test_pob_cancels_frostfires_0_5_more_against_frozen_with_the_1_0_mod(engine):
    """1.0.0 line 1257 on real PoB: with the Frozen box on, Frostfire's more Ignite magnitude (25% on the live 1.0.1 data,
    0.5's was 50%) is cancelled by frostfire_10's first mod (the Ignite back to its box-off value), and the model puts it
    back at its share of the fight."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0},
                                  {"name": "Frostfire", "level": 1, "quality": 0}], main=True, fullDPS=True, fields=[])
    try:
        row = next(s for s in engine.call("activeSkills", supportStats=[models.FROSTFIRE_STAT])["skills"]
                   if s.get("name") == "Fireball")
        more = models.number((row.get("supportStats") or {}).get(models.FROSTFIRE_STAT))
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("setConfig", vars={"conditionEnemyFrozen": True}, fields=[])
        on = models.number(engine.call("stats", fields=["IgniteDPS"]).get("IgniteDPS"))
        engine.call("setAssumptions", mods=models.frostfire_10(more, 0.0, 4.0, "Fireball")[0], fields=[])
        cut = models.number(engine.call("stats", fields=["IgniteDPS"]).get("IgniteDPS"))
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("setConfig", vars={"conditionEnemyFrozen": False}, fields=[])
        off = models.number(engine.call("stats", fields=["IgniteDPS"]).get("IgniteDPS"))
        print("PROBE frostfire", more, on, cut, off)
        assert more == 25 and on > off > 0
        # (POE2T14120: on 0.13304, cut 0.08914, off 0.08870: x1.5 exact on / off; a 0.5% residue inside PoB's Ignite on
        # this 0.09-DPS Ignite, not the mod's rounding (5 significant digits))
        assert cut == pytest.approx(off, rel=1e-2)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("setConfig", vars={"conditionEnemyFrozen": False}, fields=[])
        engine.call("newBuild")


def test_withered_under_1_0_raises_damage_over_time_taken_not_chaos(monkeypatch):
    """1.0.0 line 568: each Withered stack 5% increased Damage over Time Taken (PoB 0.5's Chaos Damage Taken cancelled),
    x (1 + Withered Magnitude) floored; at most 10."""
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = conditions.withered_10_mods(["20% increased Withered Magnitude"], 12, False)
    by = {m["name"]: m for m in mods}
    assert by["DamageTakenOverTime"]["value"] == 60 and by["DamageTakenOverTime"]["enemy"]
    assert by["ChaosDamageTaken"]["value"] == -60 and "Damage" not in by
    mods, _ = conditions.withered_10_mods(["20% increased Withered Magnitude"], 4, True)  # (minions only: 5 a stack)
    assert {m["name"]: m["value"] for m in mods}["DamageTakenOverTime"] == 20
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.withered_10_mods([], 10, False) == ([], [])


def test_withering_disintegration_keeps_chaos_hits_taken_and_zeroes_your_dot(monkeypatch):
    """1.0.0 line 830: the keystone keeps Withered's Chaos (hit) Damage Taken and you deal no Damage over Time."""
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    lines = ["Withered you inflict also causes increased Chaos Hit Damage Taken", "You deal no Damage over Time"]
    mods, _ = conditions.withered_10_mods(lines, 10, False)
    by = {m["name"]: m for m in mods}
    assert "ChaosDamageTaken" not in by and by["Damage"]["value"] == -100 and by["Damage"]["modFlags"] == ["Dot"]
    assert by["AilmentMagnitude"]["value"] == -100
    assert by["DamageTakenOverTime"]["value"] == 50


def test_pob_reads_withered_dot_taken_and_the_no_dot_zero(engine):
    """1.0.0 lines 568 / 830 on real PoB: the enemy's DamageTakenOverTime INC raises an Ignite (Fireball's), and the
    no-DoT mods (Damage MORE -100 under ModFlag.Dot + AilmentMagnitude MORE -100) zero it while the hit stays."""
    from builder.search import conditions

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0}], main=True, fullDPS=True, fields=[])
    try:
        engine.call("setAssumptions", mods=[], fields=[])
        base = engine.call("stats", fields=["IgniteDPS", "TotalDPS"])
        taken = [m for m in conditions.withered_10_mods([], 10, False)[0] if m["name"] == "DamageTakenOverTime"]
        engine.call("setAssumptions", mods=taken, fields=[])
        up = engine.call("stats", fields=["IgniteDPS", "TotalDPS"])
        zero = [m for m in conditions.withered_10_mods(["You deal no Damage over Time"], 0, False)[0]]
        engine.call("setAssumptions", mods=zero, fields=[])
        cut = engine.call("stats", fields=["IgniteDPS", "TotalDPS"])
        print("PROBE withered", base, up, cut)
        assert models.number(base["IgniteDPS"]) > 0
        assert models.number(up["IgniteDPS"]) == pytest.approx(1.5 * models.number(base["IgniteDPS"]), rel=1e-2)
        assert not models.number(cut.get("IgniteDPS"))  # (PoB drops the field once it is 0: POE2T14122)
        assert models.number(cut["TotalDPS"]) == pytest.approx(models.number(base["TotalDPS"]))
        # a skill's own DoT (Contagion's first stat set; Essence Drain's DoT is its second set, unscored: POE2T14123)
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("setGroup", gems=[{"name": "Contagion", "level": 20, "quality": 0}], main=True, fullDPS=True,
                    fields=[])

        def dot_of(got):
            return max(models.number(got.get("TotalDot")), models.number(got.get("TotalDotDPS")))
        dot = dot_of(engine.call("stats", fields=["TotalDot", "TotalDotDPS"]))
        engine.call("setAssumptions", mods=zero, fields=[])
        dot_cut = dot_of(engine.call("stats", fields=["TotalDot", "TotalDotDPS"]))
        print("PROBE contagion dot", dot, dot_cut)
        assert dot > 0 and not dot_cut
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")


def test_garukhans_resolve_makes_its_supported_main_skill_use_12_combo_under_1_0(monkeypatch):
    """1.0.0 line 1260: Garukhan's Resolve (a support, now a Combo Finisher) 'requires 12 Combo to use Supported Skills';
    its 0.5 stats carry no Combo need, so the main skill it supports reads 12 under 1.0 (0 under 0.5)."""
    from builder.search import conditions

    class Build:
        def call(self, name, **_):
            return {"skills": [{"name": "Boneshatter"}]}

    monkeypatch.setattr(conditions, "main_entry", lambda build, name, rows: rows[0])
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build, c.main_skill = Build(), "Boneshatter"
    monkeypatch.delenv("POE2_RULES", raising=False)
    need, how = c._combo_on_use({"Boneshatter", "Garukhan's Resolve"})
    assert need == 12 and "Garukhan's Resolve" in how
    assert c._combo_on_use({"Boneshatter"})[0] == 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert c._combo_on_use({"Boneshatter", "Garukhan's Resolve"})[0] == 0


def test_pandemonius_inverts_resistances_on_the_frozen_share_under_1_0(monkeypatch):
    """1.0.0 line 303: 'Hits against Frozen Enemies treat Monster Elemental Resistances values as inverted' at the
    boss's Frozen share (PoB's invert chance, averaged linearly)."""
    from builder.search import conditions

    line = ["Hits against Frozen Enemies treat Monster Elemental Resistances values as inverted"]
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = conditions.frozen_invert_mods(line, 0.3)
    assert mods[0]["name"] == "HitsInvertEleResChance" and mods[0]["value"] == pytest.approx(0.3)
    assert conditions.frozen_invert_mods(line, 0.0)[0] == []
    assert conditions.frozen_invert_mods(["Blind Chilled enemies on Hit"], 0.3) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.frozen_invert_mods(line, 0.3) == ([], [])


def test_pob_averages_the_frozen_share_of_inverted_resistance(engine):
    """1.0.0 line 303 on real PoB: HitsInvertEleResChance at a share moves a cold hit on a resistant boss between its
    plain and fully inverted values, linearly."""
    from builder.search import conditions

    line = ["Hits against Frozen Enemies treat Monster Elemental Resistances values as inverted"]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Frostbolt", "level": 20, "quality": 0}], main=True, fullDPS=True, fields=[])
    try:
        engine.call("setConfig", vars={"enemyColdResist": 30}, fields=[])
        got = []
        for share in (0.0, 0.5, 1.0):
            engine.call("setAssumptions", mods=conditions.frozen_invert_mods(line, share)[0], fields=[])
            got.append(models.number(engine.call("stats", fields=["TotalDPS"]).get("TotalDPS")))
        print("PROBE pandemonius", got)
        assert got[2] > got[0] > 0
        assert got[1] == pytest.approx((got[0] + got[2]) / 2, rel=1e-3)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("setConfig", vars={"enemyColdResist": 0}, fields=[])
        engine.call("newBuild")


def test_splinter_of_lorrata_1_0_line_is_weapon_local(monkeypatch):
    """(RECHECK4, the 1.0 files) Splinter's 1.0 line: local_hits_with_this_weapon_ignore_poison_limit "Poison inflicted
    with this weapon is Necrotic" (snapshot-27312575 stat_descriptions.csd): counted only with an Attack main skill; the
    unscoped skill-implicit 'Poison you inflict is Necrotic' stays build-wide."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    new = "Poison inflicted with this weapon is Necrotic"
    old = "Any number of Poisons from this Weapon can affect a target at the same time"
    for text in (new, old):
        assert models.all_poison_necrotic([text])  # (main skill unknown: as before)
        assert models.all_poison_necrotic([text], main_attack=True)
        assert not models.all_poison_necrotic([text], main_attack=False)  # (a spell main: the spear's hits don't Poison)
    assert models.all_poison_necrotic(["Poison you inflict is Necrotic"], main_attack=False)
    mods = [models.added_input("HeraldOfPlague", 25.0)]
    assert models.necrotic_poison_model(mods, [new], main_attack=False) == (mods, [], None)
    assert models.necrotic_poison_model(mods, [new], main_attack=True)[2] == float("inf")


def test_a_main_skill_with_frostfire_settles(engine):
    """Every build whose main skill held Frostfire stopped with a ValueError in Conditions.evidence (two models shared one key)."""
    from builder import rules10
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    if not rules10.on():
        pytest.skip("Frostfire's 1.0 rule")
    payload = make_payload(BuildRequest(main_skill="Ice Nova", ascendancies=["Stormweaver"]))
    search = Search(engine, None, payload, enumerate_skeletons(Context(payload), ["Ice Nova"])[0][0].as_dict(), 0)
    search.setup(quests=False)
    group = search.build.main_group()
    search.build.set_group(index=group["index"], gems=[{"name": "Ice Nova", "level": 20, "quality": 20}, {"name": models.FROSTFIRE}])
    search.settle()
    assert search.build.consume_all == {} and models.FROSTFIRE in {g["name"] for g in search.build.main_group()["gems"]}
