"""COVU5 (the affix / unique coverage lane after COVU4, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
import pytest

from builder.search import assumptions, conditions, models


def test_kaom_fire_more():
    mods, notes = models.kaom_fire_more(10.0, 0.5, "x", "Boneshatter")
    assert mods == [models.line("1% more Fire Damage", 5.0, skill="Boneshatter")] and "5.00%" in notes[0]["value"]
    assert models.kaom_fire_more(10.0, 2.0, "x", "B")[0][0]["scale"] == 10.0  # (the share at most 1)
    mods, notes = models.kaom_fire_more(10.0, 0.0, "no Glory", "B")
    assert mods == [] and notes[0]["value"] == "0"  # (no uses: 0, said)
    assert models.kaom_fire_more(0.0, 0.5, "x", "B") == ([], [])  # (no Advanced Thaumaturgy: nothing)


class _S:
    def __init__(self, name, group, cast_time=0.8):
        self.name, self.group, self.cast_time, self.triggered = name, group, cast_time, False


class _Build:
    def __init__(self, level):
        self.level = level

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Ancestral Cry", "levelStats": self.level}]}
        if what == "useRates":
            return {"rates": [{"duration": 8.0, "castTime": 0.8}]}
        if what == "stats":
            return {"RemovableEnduranceCharges": 2}
        raise AssertionError(what)


class _Assume:
    def __init__(self, level, uses=0.05):
        self.build, self.uses = _Build(level), uses

    def glory_caps(self):
        return {models.ANCESTRAL_CRY: (self.uses, "Glory")}

    def inhibited(self):
        return set()


def test_kaom_fire_quality_reader():
    cry, main = _S("Ancestral Cry", 1), _S("Fireball", 2)
    alt = {models.KAOM_ALT_FIRE: 10}
    # a non-boosted main: the uptime is computed here (0.05 uses/s x 8 s x (1 + 0.5 x 2) = 0.8)
    mods, _ = assumptions.kaom_fire_quality(_Assume(alt), [cry, main], main, (0.0, ""))
    assert mods == [models.line("1% more Fire Damage", 8.0, skill="Fireball")]
    # MECHB29's embodiment taken as it is where computed
    mods, _ = assumptions.kaom_fire_quality(_Assume(alt), [cry, main], main, (0.25, "y"))
    assert mods[0]["scale"] == 2.5
    assert assumptions.kaom_fire_quality(_Assume({}), [cry, main], main, (0.5, "y")) == ([], [])  # (no notable)
    assert assumptions.kaom_fire_quality(_Assume(alt), [main], main, (0.0, "")) == ([], [])  # (no cry)
    mods, notes = assumptions.kaom_fire_quality(_Assume(alt, uses=0.0), [cry, main], main, (0.0, ""))
    assert mods == [] and notes[0]["value"] == "0"


def test_kaom_fire_entry_matches():
    from builder.ledger import coverage
    found = coverage.gem_stat_pattern_entry(models.KAOM_ALT_FIRE, "Ancestral Cry")
    assert found is None or found.id == "model-covu5-ancestral-cry-alt-quality-fire-more"
    from builder.ledger import entries
    assert any(e.id == "model-covu5-ancestral-cry-alt-quality-fire-more" for e in entries())


def test_curse_alt_delay_factors():
    groups = [{"gems": [{"name": "Temporal Chains", "quality": 20}, {"name": "Spark", "quality": 20}]},
              {"enabled": False, "gems": [{"name": "Elemental Weakness", "quality": 20}]},
              {"gems": [{"name": "Elemental Weakness", "quality": 10}, {"name": "Elemental Weakness", "quality": 20, "enabled": False}]}]
    assert models.curse_alt_delay_factors(groups, True) == {"Temporal Chains": 0.5, "Elemental Weakness": 0.75}
    assert models.curse_alt_delay_factors(groups, False) == {}
    assert models.curse_alt_delay_factors([{"gems": [{"name": "Temporal Chains", "quality": 50}]}], True) == {"Temporal Chains": 0.0}


class _CurseBuild:
    def __init__(self, lines, groups):
        self._lines, self._groups = lines, groups

    def call(self, what, **kw):
        assert what == "sourceLines"
        return {"lines": [{"text": t} for t in self._lines]}

    def groups(self):
        return self._groups


def test_curse_alt_delays_reader():
    groups = [{"gems": [{"name": "Temporal Chains", "quality": 20}]}]
    b = _CurseBuild(["Gem Quality grants Socketed Skills an additional effect"], groups)
    assert assumptions.curse_alt_delays(b, {"Temporal Chains": 1.5, "Despair": 1.5}) == {"Temporal Chains": 0.75, "Despair": 1.5}
    assert assumptions.curse_alt_delays(_CurseBuild([], groups), {"Temporal Chains": 1.5}) == {"Temporal Chains": 1.5}
    assert assumptions.curse_alt_delays(b, {"Despair": 1.5}) == {"Despair": 1.5}


def test_eye_return_factor(monkeypatch):
    rows = [{"name": "Eye of Winter", "levelStats": {models.EYE_RETURN_STAT: 50}}, {"name": "Spark", "levelStats": {models.EYE_RETURN_STAT: 90}}]
    f, how = models.eye_return_factor(rows)
    assert f == 1.5 and "50%" in how
    assert models.eye_return_factor([{"name": "Eye of Winter", "levelStats": {}}]) == (1.0, "")
    assert models.eye_return_factor([{"name": "Eye of Winter", "disabled": True, "levelStats": {models.EYE_RETURN_STAT: 50}}])[0] == 1.0
    # the shard model is linear in the shard rate: x1.5 rate = x1.5 shards a cast
    base = dict(AverageDamage=100, Speed=1, TotalDPS=100, ProjectileCount=30)
    main = models.Skill.of({"name": "Eye of Winter", "group": 1}) if hasattr(models.Skill, "of") else None
    if main is not None:
        # (TRAIN171) MECHBB1 05c77273a: under 1.0 over 0.5 gem data the rate is 10 shards fewer (eye_shard_rate), so the
        # x1.5 is 0.5 data's; under 1.0 more shards still give more
        n10 = [float(models.eye_shards_model(main, {**base, "ProjectileCount": c}, 1.0, 5.0, 1.0)[1][0]["label"]
                     .split("about ")[1].split(" ")[0]) for c in (30, 45)]
        assert n10[1] > n10[0]
        monkeypatch.setenv("POE2_RULES", "0.5")
        one = models.eye_shards_model(main, base, 1.0, 5.0, 1.0)[1][0]["label"]
        two = models.eye_shards_model(main, {**base, "ProjectileCount": 45}, 1.0, 5.0, 1.0)[1][0]["label"]
        n1, n2 = (float(s.split("about ")[1].split(" ")[0]) for s in (one, two))
        assert abs(n2 / n1 - 1.5) < 0.1


def test_verisium_alt_extra():
    assert models.verisium_alt_extra({models.VERISIUM_ALT_EXTRA: 20}) == 0.2
    assert models.verisium_alt_extra({}) == 0.0 and models.verisium_alt_extra(None) == 0.0
    assert models.verisium_alt_extra({models.VERISIUM_ALT_EXTRA: 300}) == 1.0


def test_own_empower_keep():
    class B:
        def call(self, what, **kw):
            return {"skills": [{"name": "Arctic Howl", "levelStats": {models.EMPOWER_KEEP_STAT: 20}},
                               {"name": "Infernal Cry", "levelStats": {}}]}
    assert models.own_empower_keep(B(), "Arctic Howl") == 20.0
    assert models.own_empower_keep(B(), "Infernal Cry") == 0.0 and models.own_empower_keep(B(), None) == 0.0


def test_toxic_linger_seconds():
    class B:
        def __init__(self, v):
            self.v = v

        def call(self, what, **kw):
            return {"skills": [{"name": "Toxic Domain", "levelStats": self.v}]}
    assert models.toxic_linger_seconds(B({models.TOXIC_LINGER_STAT: 2000})) == 2.0
    assert models.toxic_linger_seconds(B({})) == 0.0


def test_own_random_charges():
    lines = [{"source": "gem:Cull The Weak", "text": "If this Attack kills at least one enemy, it grants you a Frenzy Charge"},
             {"source": "gem:Spark", "text": "x"}]
    rows = [{"name": "Cull The Weak", "levelStats": {conditions.OWN_RANDOM_CHARGE_STAT: 20}}]
    assert conditions.own_random_charges(rows, lines, {}) == {lines[0]["text"]: (0.0, 0.2)}
    assert conditions.own_random_charges(rows, lines, {lines[0]["text"]: (0.3, 0.15)}) == {lines[0]["text"]: (0.3, 0.35)}
    assert conditions.own_random_charges([{"name": "Cull The Weak", "levelStats": {}}], lines, {}) == {}


def test_fortify_guard_more():
    assert models.fortify_guard_more([{"name": "Fortifying Cry", "levelStats": {models.FORTIFY_ALT_MORE: 20}}]) == 1.2
    assert models.fortify_guard_more([{"name": "Fortifying Cry", "levelStats": {}}]) == 1.0
    assert models.fortify_guard_more([]) == 1.0


def test_ward_efficiency_alt():
    mods, notes = models.ward_efficiency_alt([{"name": "Transmutation Explosion", "levelStats": {models.WARD_EFFICIENCY_STAT: 30}},
                                              {"name": "Spark", "levelStats": {}}])
    assert mods == [models.line("1% increased Runic Ward Cost Efficiency", 30, skill="Transmutation Explosion")]
    assert len(notes) == 1
    assert models.ward_efficiency_alt([{"name": "Transmutation Explosion", "levelStats": {}}]) == ([], [])


def test_mean_stages():
    assert models.mean_stages(5, 1.38, 0.0) == 5.0
    assert models.mean_stages(0, 1.38, 0.5) == 0.0
    m = models.mean_stages(5, 1.0, 1.0)  # (r = 1: uniform on 0..5)
    assert abs(m - 2.5) < 1e-9
    assert 4.0 < models.mean_stages(5, 1.38, 0.3) < 5.0  # (gains well above losses: near the top)


def test_arctic_armour_stage_armour_no_alt():
    assert models.arctic_armour_stage_armour({}, 0.25, {}) == ([], [])


def test_own_channel_stun_texts():
    rows = [{"name": "Resonating Shield", "levelStats": {models.CHANNEL_STUN_ALT: 100}}]
    texts = models.own_channel_stun_texts(rows)
    assert texts == ["100% increased Stun Threshold while Channelling"]
    mods, notes = models.channelling_lines_model(texts, 0.4, False, "x")
    assert len(mods) == 1 and abs(mods[0]["value"] - 40) < 1e-9 and notes
    assert models.own_channel_stun_texts([{"name": "Resonating Shield", "levelStats": {}}]) == []


def test_cast_on_dodge_roll_texts():
    rows = [{"name": "Cast on Dodge", "levelStats": {models.COD_ROLL_ALT: 10}}]
    texts = models.cast_on_dodge_roll_texts(rows)
    assert texts == ["+1 metres to Dodge Roll distance"]
    base = models.dodge_roll([], {})["base_metres"]
    assert abs(models.dodge_roll(texts, {})["base_metres"] - base - 1.0) < 1e-9
    assert models.cast_on_dodge_roll_texts([{"name": "Cast on Dodge", "levelStats": {}}]) == []


def test_cone_set_model():
    main = models.Skill.of({"name": "Incendiary Shot", "group": 1})
    mods, notes = models.cone_set_model(main, 3.0, "big")
    assert mods[0]["value"] == 100.0 and mods[0][models.HIT_CUT_PER_USE] == 2.0 and "x2.00" == notes[0]["value"]
    mods, _ = models.cone_set_model(main, 1.0, "man-sized")
    assert mods[0]["value"] == 50.0
    assert models.cone_set_model(models.Skill.of({"name": "Spark", "group": 1}), 3.0) == ([], [])
    assert models.cone_set_model(main, 3.0, "", {models.CONE_SET_ENTRY}) == ([], [])


def test_cov76_verisium_alt_quality_adds_to_its_infusions_a_cast():
    """COV76 wires COVU5's hook: Powered by Verisium's alternate quality (20% at 20) adds 0.2 Infusions a cast."""
    from types import SimpleNamespace

    from builder.search import assumptions

    class B(SimpleNamespace):
        def call(self, name, **_):
            return {"skills": [{"name": assumptions.VERISIUM, "levelStats": {
                assumptions.VERISIUM_COUNT_STAT: 4, models.VERISIUM_ALT_EXTRA: self.alt}}]}

    plain = assumptions.verisium_infusions(B(alt=0, ward_sustain={assumptions.VERISIUM: (0.2, 0.1, 155)}))[0]
    alt, how, *_ = assumptions.verisium_infusions(B(alt=20, ward_sustain={assumptions.VERISIUM: (0.2, 0.1, 155)}))
    assert plain == pytest.approx(0.4) and alt == pytest.approx(0.42) and "4.2 a cast" in how


def test_cov76_toxic_domain_linger_lengthens_the_bloom_share():
    """COV76 wires COVU5's hook: Toxic Domain's alternate-quality linger (2 s) holds a cooldown-bound Bloom's effects
    on you for duration + linger: one Bloom every 10 s lasting 4 s, 40% -> 60%."""
    from types import SimpleNamespace

    from builder.search import assumptions
    from builder.search.assumptions import Assumptions

    class B(SimpleNamespace):
        def groups(self):
            return [{"index": 2, "enabled": True, "gems": [{"name": assumptions.TOXIC_DOMAIN}],
                     "skills": [{"name": assumptions.TOXIC_DOMAIN}]}]

        def call(self, name, **_):
            if name == "useRates":
                return {"rates": [{"index": 2, "name": assumptions.TOXIC_DOMAIN, "cooldown": 10.0, "duration": 4.0,
                                   "speed": 1.0}]}
            return {"skills": [{"name": "Toxic Domain", "levelStats": {models.TOXIC_LINGER_STAT: self.linger}}]}

    def share(linger):
        a = Assumptions.__new__(Assumptions)
        a.build = B(linger=linger)
        return a.bloom_share(None)

    assert share(0)[0] == pytest.approx(0.4)
    got, how = share(2000)
    assert got == pytest.approx(0.6) and "2 s linger" in how


def test_cov76_rakes_alternate_quality_aggravate_is_read_as_its_own_line():
    """COV76: Rake's alternate quality (base_aggravate_bleeding_on_attack_hit_chance_% 1 a point) joins MECH135's own-stat
    reader (the gate now takes models.OWN_AGGRAVATE_ALT_SKILLS); without it, no line."""
    assert "Rake" in models.OWN_AGGRAVATE_ALT_SKILLS
    raw = {"skills": [{"name": "Rake", "levelStats": {models.OWN_AGGRAVATE_STAT: 20}}]}
    assert models.own_aggravate_line(raw, "Rake") == "20% chance to Aggravate Bleeding on targets you Hit with Attacks"
    assert models.own_aggravate_line({"skills": [{"name": "Rake", "levelStats": {}}]}, "Rake") is None
