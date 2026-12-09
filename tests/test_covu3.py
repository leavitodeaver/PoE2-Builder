"""COVU3 (the affix / unique coverage lane after COVU2, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
import pytest

from builder.ledger import model_entry
from builder.search import models


def test_hollow_mask_life_remnants_heal_minions():
    line = "Remnants you create affect Allies in your Presence as well as you when collected"
    assert models.ALLY_REMNANTS.match(line)
    assert model_entry(line).id == "model-covu3-hollow-mask-remnants-to-allies"
    # neither the Mask nor Selfless Remnants: nothing
    assert models.ally_remnant_life(500, 3.0, 2.0) == (0.0, "")
    # one Remnant per 3 s cooldown + the wait for the next hit (2 hits/s): 1 / 3.5 a second, 500 Life each
    life, how = models.ally_remnant_life(500, 3.0, 2.0, as_well=True)
    assert life == pytest.approx(500 / 3.5)
    assert "The Hollow Mask" in how
    # kills (25% chance each) and the additional-Remnant lines add
    more, _ = models.ally_remnant_life(500, 3.0, 2.0, kills=1.0, on_kill=0.25, multiplier=1.5, as_well=True)
    assert more == pytest.approx((1 / 3.5 + 0.25) * 1.5 * 500)
    # Selfless Remnants on Life Remnants gives the same heal to the minions
    assert models.ally_remnant_life(500, 3.0, 2.0, instead=True)[0] == pytest.approx(life)
    # no hits, no kills: 0 with a note
    zero, how = models.ally_remnant_life(500, 3.0, 0.0, as_well=True)
    assert zero == 0 and "(0)" in how


class _Build:
    def __init__(self, life_remnants: bool):
        self.life_remnants = life_remnants
        self.kills = (0.0, 0.0, "")

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{"name": "Life Remnants", "disabled": False, "remnantGain": {"Life": 400},
                                "levelStats": {}, "supportStats": {}}] if self.life_remnants else []}
        if name == "stats":
            return {"Speed": 4.0, "HitChance": 100}
        raise KeyError(name)


def test_ally_remnant_heal_reads_the_build():
    from builder.search import assumptions
    texts = ["Remnants you create affect Allies in your Presence as well as you when collected"]
    life, how = assumptions.ally_remnant_heal(_Build(True), texts)
    assert life == pytest.approx(400 / (3.0 + 0.25))
    assert assumptions.ally_remnant_heal(_Build(True), []) == (0.0, "")
    life, how = assumptions.ally_remnant_heal(_Build(False), texts)
    assert life == 0 and "no Life Remnants" in how


def test_melee_extra_projectiles_closed_as_a_row():
    from builder.ledger import play_row_entry
    for line in ("Melee Attacks fire an additional Projectile", "Melee Attacks fire 3 additional Projectiles"):
        assert play_row_entry(line).id == "model-read-covu3-melee-extra-projectiles"
        # (no headline number: items aren't re-scored. TRAIN 170 merge: MECHB108's 8210407f4 links the line to MECHB59's
        # melee_projectiles_note, a no-headline reader too)
        assert model_entry(line).id == "model-read-mechb59-melee-projectiles"
        assert models.MELEE_PROJECTILES.match(line)


def test_nightscale_stonefist_line_sets_no_mana_regen():
    from builder.ledger import translate
    entry, lines = translate("You have no Mana Regeneration")
    assert entry.id == "covu3-nightscale-stonefist-no-mana-regeneration" and lines == ["mod:NoManaRegen FLAG 1"]


def test_remove_bleed_on_life_flask_shortens_self_bleed(monkeypatch):
    import math
    from builder.search import boss_hits
    line = "Remove Bleeding when you use a Life Flask"
    assert model_entry(line).id == "model-covu3-remove-bleed-on-life-flask"
    assert boss_hits.bleed_length(0.0) == boss_hits.BLEED_SECONDS
    assert boss_hits.bleed_length(0.5) == pytest.approx((1 - math.exp(-2.5)) / 0.5)
    # the self-Bleed with fixed boss numbers: the flask's uses cut the Bleeding share
    monkeypatch.setattr(boss_hits, "type_shares", lambda name: {"Physical": 1.0})
    monkeypatch.setattr(boss_hits, "mean_hits", lambda name: {"Physical": 1000.0})
    monkeypatch.setattr(boss_hits, "hit_sizes", lambda name: {"Physical": 2000.0})
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 1.0)
    stats = {"enemySkillTime": 2.0}
    texts = ["50% chance to be inflicted with Bleeding when Hit"]
    plain, _ = boss_hits.self_bleed(texts, stats)
    same, _ = boss_hits.self_bleed(texts, stats, (0.5, "x"))  # (no Remove line: the uses aren't read)
    cut, notes = boss_hits.self_bleed(texts + [line], stats, (0.5, "x"))
    assert same == pytest.approx(plain)
    rate = 0.5 * 0.5
    assert plain == pytest.approx((1 - math.exp(-rate * 5)) * boss_hits.bleed_share() * 1000)
    assert cut == pytest.approx((1 - math.exp(-rate * boss_hits.bleed_length(0.5))) * boss_hits.bleed_share() * 1000)
    assert cut < plain and "Remove Bleeding" in notes[0]["basis"]
    # no flask uses: the full 5 s
    assert boss_hits.self_bleed(texts + [line], stats, (0.0, "none"))[0] == pytest.approx(plain)


def test_tool_uniques_get_their_ledger_stand_ins():
    """The Master's Reach comes from tool_uniques.json (PoB has no copy), so PoB's gaps.json has no row for its lines:
    coverage.tool_unique_gaps gives its ignored ones, and the Open Weakness recoup's stand-in now applies."""
    from builder.ledger import item_lines, translate
    from builder.ledger.coverage import tool_unique_gaps
    line = "(80-100)% of damage taken from enemies with an Open Weakness Recouped as Life"
    gaps = tool_unique_gaps()
    assert line in gaps["The Master's Reach"]
    # lines PoB parses stay out; GEM59's "replaces" copies are left to PoB's own gap rows
    assert "+(75-125) to maximum Life" not in gaps["The Master's Reach"]
    assert set(gaps) == {"The Master's Reach"} or all(n != "Nightfall" for n in gaps)
    entry, lines = translate(line)
    assert entry.id == "items-recoup-life-open-weakness" and entry.on_items
    assert item_lines(lines) and "Recouped as Life" in item_lines(lines)[0]


def test_master_s_reach_option_carries_the_recoup_stand_in():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    ctx = Context(make_payload(BuildRequest(main_skill="Sunder")))
    reach = next(u for u in ctx.data.uniques if u["name"] == "The Master's Reach")
    lines = ctx.corrected_raw(reach["name"], reach["raw"]).split("\n")
    assert any(t.startswith("LedgerShare:OpenWeakness") and "Recouped as Life" in t for t in lines), lines


def test_dexterity_meets_melee_sources_requirements():
    line = "Dexterity can satisfy other Attribute Requirements of Melee Weapons and Melee Skills"
    sources = [({"Str": 0, "Dex": 50, "Int": 120}, True, "Falling Thunder"),
               ({"Str": 90, "Dex": 0, "Int": 0}, True, "Quarterstaff (Weapon 1)"),
               ({"Str": 0, "Dex": 0, "Int": 60}, False, "Spark"),
               ({"Str": 10, "Dex": 5, "Int": 0}, False, "group 1's supports")]
    stats = {"Dex": 130, "ReqStr": 90, "ReqInt": 120}
    assert models.dex_satisfied_requirements([], stats, sources) == ({}, "")
    out, how = models.dex_satisfied_requirements([line], stats, sources)
    assert out == {"ReqStr": 10, "ReqInt": 60} and "Falling Thunder" in how
    # Dexterity below a melee need: that one stays
    out, _ = models.dex_satisfied_requirements([line], {**stats, "Dex": 100}, sources)
    assert out == {"ReqStr": 10}
    # the rebuild doesn't match PoB's number: PoB's kept
    out, how = models.dex_satisfied_requirements([line], {**stats, "ReqInt": 150}, sources)
    assert "ReqInt" not in out and "PoB's kept" in how


class _ReqBuild:
    equipped = {}

    def groups(self):
        return [{"index": 1, "gems": [{"name": "Falling Thunder", "level": 20}, {"name": "Martial Tempo", "level": 1}]},
                {"index": 2, "enabled": False, "gems": [{"name": "Spark", "level": 20}]}]

    def call(self, name, **kw):
        if name == "stats":
            return {"GlobalGemAttributeRequirements": 1.0}
        if name == "gemRequirements":
            return {"gems": {"Falling Thunder": [{"level": 20, "str": 0, "dex": 98, "int": 98}]}}
        raise KeyError(name)


def test_dex_requirement_sources_reads_gems_and_supports():
    from builder.search import assumptions
    gems = [{"name": "Falling Thunder", "tags": ["melee", "attack"], "support": False},
            {"name": "Martial Tempo", "tags": ["support"], "support": True, "reqStr": 0, "reqDex": 100, "reqInt": 0},
            {"name": "Spark", "tags": ["spell"], "support": False}]
    found = assumptions.dex_requirement_sources(_ReqBuild(), gems)
    assert ({"Str": 0, "Dex": 98, "Int": 98}, True, "Falling Thunder") in found
    assert ({"Str": 0.0, "Dex": 5.0, "Int": 0.0}, False, "group 1's supports") in found
    assert not any(what == "Spark" for _, _, what in found)  # (its group is disabled)
    from builder.ledger import entries
    assert all(e.id != "model-covu3-jarngreipr-dexterity-satisfies-melee" for e in entries())  # (pending_hook)


def test_warcries_damage_is_their_granted_skills_models():
    from builder.ledger import coverage, entries
    ids = {e.id for e in entries()}
    for cry, entry in (("Infernal Cry", "model-mechb46-warcry-side-triggers"),
                       ("Fortifying Cry", "model-mechb46-fortifying-cry-shield-wave")):
        assert coverage.MODELED_SKILLS[cry] == entry and entry in ids
    assert models.SIDE_TRIGGERS["Combust"] == "Infernal Cry" and callable(models.shield_wave_model)


def test_flesh_crucible_keystone_index_rows_are_closed():
    from builder.ledger import coverage
    from builder.search import cultivated
    assert set(coverage.KEYSTONE_INDEX_MODS) == {"UniqueRandomKeystoneFromTable1", "UniqueMutatedVaalRandomKeystoneFromTable"}
    assert coverage.KEYSTONE_INDEX_MODS["UniqueRandomKeystoneFromTable1"][0] == "pob"
    assert len(cultivated.KEYSTONE_TABLE) == 33 and cultivated.KEYSTONE_OUTCOMES == {"UniqueMutatedVaalRandomKeystoneFromTable"}


def test_life_per_poison_on_kill():
    line = "Recover 1% of maximum Life per Poison affecting Enemies you Kill"
    assert models.POISON_KILL_LIFE.match(line)
    count, _ = models.poisons_per_kill(10000, 3000, 50)
    assert count == pytest.approx(4 * 0.5)  # (ceil(10000 / 3000) = 4 hits, half of them Poison)
    assert models.poisons_per_kill(10000, 3000, 100, cap=3)[0] == 3
    assert models.poisons_per_kill(0, 3000, 50)[0] == 0
    life, how = models.poison_kill_life([line], 5000, 0.5, (2.0, "x"))
    assert life == pytest.approx(0.01 * 5000 * 2 * 0.5)
    assert models.poison_kill_life([line], 5000, 0.0, (2.0, "x"))[0] == 0
    assert models.poison_kill_life([], 5000, 0.5, (2.0, "x")) == (0.0, "")
