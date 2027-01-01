"""GEM77 (R10, the 1.0 switch): the gems PoE2 1.0 stops giving (context.GONE_GEMS_10, the 1.0.0 notes' "Can no longer be
obtained" lines) are never offered under the 1.0 rules; under POE2_RULES=0.5 the 0.5 list stands; an imported copy is
still read (any_gems)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import (DELETED_GEMS_10, GONE_GEMS, GONE_GEMS_10, LEAGUE_GEMS, NOBODY_OFFERS, UNLISTED_10, Context,
                                    gone_gems, make_payload)

ROOT = Path(__file__).resolve().parents[1]


def _ctx() -> Context:
    return Context(make_payload(BuildRequest(main_skill="Ice Shot")))


def test_every_1_0_gone_name_is_a_gem_pob_carries_and_a_game_base_item():
    """Each GONE_GEMS_10 name is spelled as PoB's gem list and the game's BaseItemTypes spell it (a misspelt name would
    silently keep the gem offered): the notes' 'Fire Penetration' is 'Fire Penetration I', 'Lighting' is 'Lightning'."""
    pob = {g["name"] for g in json.loads((ROOT / "data/pob-bb52d6b368/gems.json").read_text(encoding="utf-8"))["gems"]}
    rows = json.loads((ROOT / "data/game-26650308/tables/BaseItemTypes.json").read_text(encoding="utf-8"))
    rows = rows if isinstance(rows, list) else rows.get("rows", rows)
    game = {r.get("Name") for r in rows}
    # (+ the 1.0 files' names of Inexorable Critical I / II, THE USER 14 Dec; + Ballistics and Armour Break, the 1.0 names
    # of Projectile Acceleration III and Armour Break I, MAINFIX1 / A67-311 15 Dec; + three names of the 1.0 files with no
    # source at all, MISSING13's U270 26 Dec)
    assert len(GONE_GEMS_10) == 57
    new_10 = {"Frantic Rapid Attacks", "Inexorable Critical", "Avowed Inexorable Critical", "Ballistics",
              "Armour Break", "[DNT-UNUSED] ChargedBladeBolts", "Galvanising Blades", "Rending Blade"}  # (1.0 names: not in the 0.5 data)
    assert not set(GONE_GEMS_10) - pob - new_10 and not set(GONE_GEMS_10) - game - new_10
    assert DELETED_GEMS_10 == {"Catharsis", "Volatility"}
    # (RECHECK1: the 1.0 export's SkillGems.CraftingTypes) Branching Fissures II is gone; Alignment I / II stay cuttable
    assert "Branching Fissures II" in GONE_GEMS_10
    assert not {"Alignment I", "Alignment II", "Bounty I", "Pin I", "Rapid Attacks II"} & set(GONE_GEMS_10)
    assert {"Rapid Attacks III", "Frantic Rapid Attacks"} <= set(GONE_GEMS_10)


def test_1_0_rules_keep_the_gone_gems_out_of_the_offers(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.search.context import BACK_IN_1_0  # (GAP6: Freezefork / Flamepierce, 1.0 Lineage Supports again)
    # (FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) plus, over the approved 1.0 overlay, the stub gems our
    # game data doesn't mark live (context.gone_gems, PBEXPORT1: data10.stub_gems_not_live; none on PoB's own data)
    from builder.pob import data10

    assert set(gone_gems()) == ((set(GONE_GEMS) - set(BACK_IN_1_0)) | set(GONE_GEMS_10) | set(UNLISTED_10)  # (MISSING10)
                                | set(data10.stub_gems_not_live()))
    ctx = _ctx()
    for name in ("Volatility", "Catharsis", "Bleed IV", "Fire Penetration I", "Refutation", "Bounty II", "Syzygy"):
        assert name not in ctx.gems and not ctx.allowed_gem(name)
        # an imported copy is still read, where PoB's data carries the gem (FIXUP11: the 1.0 overlay's Gems.lua drops
        # Fire Penetration I altogether, only II is left)
        assert name in ctx.any_gems or (data10.active() and name == "Fire Penetration I")
    assert ctx.gem_price("Brutus' Brain") is None  # a lineage support 1.0 stops giving is never bought either
    # (FIXUP11: the 1.0 overlay's Gems.lua names them 'Bounty' / 'Pin', both live, offered under those names)
    kept = {"Bounty", "Pin"} if data10.active() else {"Bounty I", "Pin I"}
    assert kept | {"Alignment I", "Leylines"} <= set(ctx.gems)
    assert "Branching Fissures II" not in ctx.gems  # (RECHECK1: no crafting type in the 1.0 export)
    # (MAINFIX1, A67-311) the 1.0 files' names of gone gems, offered by PoB's 1.0 data overlay when it's on
    for name in ("Ballistics", "Armour Break", "Inexorable Critical", "Avowed Inexorable Critical"):
        assert name not in ctx.gems and not ctx.allowed_gem(name)


def test_every_gone_gem_is_kept_out_under_its_1_0_files_name_too():
    """(MAINFIX1, AUDIT96 A67-311) A gem the 1.0 notes say "can no longer be obtained" keeps its game id in the 1.0 files,
    sometimes under a new name (Inexorable Critical I -> Inexorable Critical, Projectile Acceleration III -> Ballistics,
    Armour Break I -> Armour Break), and PoB's 1.0 data overlay offers it by that name. Every gone name's id is followed
    from the 0.5 files (game-26650308) to the 1.0 files (game-27404403): its 1.0 name is gone too, unless the notes
    converted the gem into a new one that is cut from an uncut gem (Elemental Penetration: lines 1213 / 1254 / 1285)."""
    def table(build, name):
        path = ROOT / f"data/game-{build}/tables/{name}.json"
        if not path.exists():
            pytest.skip(f"needs {path}")
        rows = json.loads(path.read_text(encoding="utf-8"))
        return rows if isinstance(rows, list) else rows.get("rows", rows)

    old = {r["Name"]: r["Id"] for r in table("26650308", "BaseItemTypes") if "/Gems/" in r["Id"]}
    new_rows = table("27404403", "BaseItemTypes")
    new = {r["Id"]: r["Name"] for r in new_rows}
    converted = {"Elemental Penetration"}
    cuttable = {new_rows[g["BaseItemType"]]["Name"] for g in table("27404403", "SkillGems") if g["CraftingTypes"]}
    assert converted <= cuttable  # the converted gems' new gem is on offer through an uncut gem
    missed = sorted(f"{name} -> {new[old[name]]}" for name in GONE_GEMS_10
                    if old.get(name) in new and new[old[name]] not in GONE_GEMS_10 and new[old[name]] not in converted)
    assert not missed, missed


def test_0_5_rules_keep_0_5s_offers(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert gone_gems() is GONE_GEMS
    ctx = _ctx()
    assert {"Volatility", "Bleed IV", "Bounty II", "Refutation"} <= set(ctx.gems)
    assert set(LEAGUE_GEMS) <= set(ctx.gems)


TURMOIL = ["Gain 1 Volatility on inflicting an Elemental Ailment", "Take no Damage from Volatility"]
FOUR = {"Speed": 4.0, "HitChance": 100.0, "IgniteChancePerHit": 100.0, "Life": 3000}


def test_1_0_rules_remove_the_volatility_buff_with_a_labelled_row(monkeypatch):
    """1.0.0 line 555: "The Volatility buff is no longer obtainable. All sources of it have been removed": an imported
    build still carrying Inner Turmoil, a Volatility-on-Crit / on-Kill line or the support gets a labelled +0 row (no
    Volatile Power, no explosion), never a silent drop; a build with no source gets nothing."""
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.volatility_model(TURMOIL + ["Gain 1% of Damage as Extra Chaos Damage"], FOUR)
    assert mods == [] and len(notes) == 1 and notes[0]["value"] == "+0"
    assert "removed in 1.0" in notes[0]["label"] and "Inner Turmoil" not in notes[0]["basis"]
    assert "Gain 1 Volatility on inflicting an Elemental Ailment" in notes[0]["basis"]
    mods, notes = models.volatility_model([], FOUR, support_crit=100.0)
    assert mods == [] and "the Volatility support" in notes[0]["basis"]
    # (the manager 11 Dec 10:57) the gloves' Volatility on Kill is still in the 1.0 tables: it WORKS, labelled
    # OBTAINABILITY UNVERIFIED, scored as under 0.5 on its own line; the gone sources beside it stay 0
    kill_line = ["40% chance to gain Volatility on Kill"]
    mods, notes = models.volatility_model(kill_line, FOUR, kills=(1.0, 1.0, "test"))
    monkeypatch.setenv("POE2_RULES", "0.5")
    old_mods, _ = models.volatility_model(kill_line, FOUR, kills=(1.0, 1.0, "test"))
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert mods == old_mods and mods and "OBTAINABILITY UNVERIFIED" in notes[0]["basis"]
    mods, notes = models.volatility_model(kill_line + TURMOIL, FOUR, kills=(1.0, 1.0, "test"))
    assert mods == old_mods and any(n["value"] == "+0" and "removed in 1.0" in n["label"] for n in notes)
    # Kurgal's / Volatile Power's lines: no model yet, a labelled GAP row, never a silent zero
    mods, notes = models.volatility_model(["Gain 1 Volatility when you kill an enemy affected by Abyssal Wasting"], FOUR)
    assert mods == [] and "GAP" in notes[0]["value"] and "OBTAINABILITY UNVERIFIED" in notes[0]["basis"]
    assert models.volatility_model(["Gain 1% of Damage as Extra Chaos Damage"], FOUR) == ([], [])


def test_a80_21_the_vaal_mutated_volatility_lines_work_in_1_0(monkeypatch):
    """(RECHECK3C, AUDIT81 A80-21) UniqueMutatedVaalVolatilityOnCritChance ('(30-50)% chance to grant Volatility on
    Critical Hit') and ...DamageTakenAsColdPercent are still in the 1.0 Mods table: the crit line runs the 0.5 cycle,
    labelled OBTAINABILITY UNVERIFIED, with the Cold line beside it; the Volatility support's own chance stays gone."""
    from builder.search import models

    crits = {"Speed": 10.0, "HitChance": 100.0, "CritChance": 50.0, "Life": 5001.0, "ColdResist": 75.0}
    lines = ["40% chance to grant Volatility on Critical Hit", "75% of Volatility Physical Damage Taken as Cold Damage"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = models.volatility_model(lines, crits)
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.volatility_model(lines, crits)
    assert mods == old[0] and mods and "OBTAINABILITY UNVERIFIED" in notes[0]["basis"]
    assert "2.00 Volatility a second" in notes[0]["basis"] and notes[0]["confidence"] == "LOW"
    assert "UniqueMutatedVaalVolatilityOnCritChance" in models.VOLATILITY_GONE_EVIDENCE_10
    # the support's chance beside it: not counted (its 0 row), the line's cycle only
    with_support = models.volatility_model(lines, crits, support_crit=100.0)
    assert with_support[0] == mods and any("the Volatility support" in n["basis"] for n in with_support[1])
    # the Cold line alone gains nothing: no row
    assert models.volatility_model(lines[1:], crits) == ([], [])


def test_0_5_rules_keep_the_volatility_cycle(monkeypatch):
    from builder.search import models

    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.volatility_gone_10(TURMOIL) is None
    mods, notes = models.volatility_model(TURMOIL + ["Gain 1% of Damage as Extra Chaos Damage"], FOUR)
    assert notes and all("removed in 1.0" not in n["label"] for n in notes)


def test_1_0_combo_falloff_is_6_seconds_for_every_combo_skill(monkeypatch):
    """1.0.0 line 572: "Combo falloff now always occurs after 6 seconds, rather than being set individually by Skill and
    Support gems": Tempest Bell / Mantra drop from 8 s (an OVERCOUNT before), Combo Finisher rises from 4 s, and a Combo
    skill 0.5 knew no delay for gets the check too; "lose Combo N% slower" still lengthens it (UNVERIFIED, kept)."""
    from builder.search import models
    from builder.search.usage import combo_base_delay, combo_decayed, combo_delay

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.COMBO_FALLOFF_10 == 6.0
    for name in ("Tempest Bell", "Mantra of Destruction", "Combo Finisher I", "Combo Finisher II", "Some Other Skill"):
        assert combo_base_delay(name) == 6.0 and combo_delay(name) == 6.0
    assert combo_delay("Tempest Bell", 20) == 7.5
    # a Strike every 7 s: kept Tempest Bell's Combo under 0.5 (8 s), loses it under 1.0
    assert combo_decayed("Tempest Bell", 4, 1 / 7) and not combo_decayed("Tempest Bell", 4, 1 / 5.5)
    # a Strike every 5 s: lost Combo Finisher's under 0.5 (4 s), keeps it under 1.0
    assert not combo_decayed("Combo Finisher II", 5, 0.2)
    assert combo_decayed("Some Other Skill", 4, 0.1)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert combo_base_delay("Tempest Bell") == 8.0 and combo_base_delay("Some Other Skill") is None
    assert not combo_decayed("Tempest Bell", 4, 1 / 7) and combo_decayed("Combo Finisher II", 5, 0.2)


def test_malignant_growth_parts_use_their_own_boss_still_there_share():
    """1.0.0 line 1163: Accelerated Growth II (Malignant Growth in 1.0) explodes 3 s later in 2.5 m: a group supported by
    it carries its own share (assumptions.accelerated_growth sets part["stay"] under the 1.0 rules); tier I keeps the
    shared 1.2 s / 1.8 m one."""
    from builder.search import models

    assert (models.MALIGNANT_GROWTH_DELAY_10, models.MALIGNANT_GROWTH_RADIUS_10) == (3.0, 2.5)
    assert set(models.AG_TIER_TWO) == {"Accelerated Growth II", "Malignant Growth"}
    one = {"source": "Vine Arrow", "uses": 2.0, "blast": 100.0}
    two = dict(one, stay=0.5, stay_how="Malignant Growth (1.0): 2.5 m, 3 s later: test")
    base, _ = models.accelerated_growth_model([one], 1.0, [], there=(0.8, 0.8, "test"))
    late, notes = models.accelerated_growth_model([two], 1.0, [], there=(0.8, 0.8, "test"))
    assert base > 0 and abs(late / base - 0.5 / 0.8) < 1e-9
    assert "Malignant Growth (1.0)" in notes[0]["basis"] or any("Malignant" in str(n) for n in notes)


def test_accelerated_growth_explosions_hit_with_1_0s_base(monkeypatch):
    """AUDIT66 A66-19, 1.0.0 lines 1162 / 1163: the explosion's level-20 base 150-225 (tier I) / 225-338 (Malignant
    Growth), from 111-167: PoB 0.5's hit x375 / 278 and x563 / 278; MEDIUM at level 20, LOW at other levels."""
    from builder.search import models

    monkeypatch.setattr(models, "POB_DATA_05", True)  # (MECHR64: the note's numbers over PoB's 0.5 data only)
    two, how = models.ag_damage_10([{"name": "Malignant Growth", "level": 20}, {"name": "Vine Arrow"}])
    assert two == pytest.approx(563 / 278) and "line 1163" in how and "MEDIUM" in how
    one, how = models.ag_damage_10([{"name": "Accelerated Growth", "level": 15}])
    assert one == pytest.approx(375 / 278) and "line 1162" in how and "LOW: the gem is level 15" in how
    assert models.ag_damage_10([{"name": "Accelerated Growth II", "enabled": False}]) == (1.0, "")
    part = {"source": "Vine Arrow", "uses": 2.0, "blast": 100.0 * two, "blast_how": how}
    dps, notes = models.accelerated_growth_model([part], 1.0, [])
    assert "line 1162" in notes[0]["basis"]


def test_charged_and_polar_sparks_ride_spell_casts_in_1_0():
    """1.0.0 lines 1236 / 1237: Empowered Sparks I / II are Charged / Polar Sparks, and a Power Charge makes the next 3
    Spell casts trigger them (not 3 Attacks): both names are matched, and the model's text says Spell casts."""
    from builder.search import models

    assert {"Charged Sparks", "Polar Sparks", "Empowered Sparks I", "Empowered Sparks II"} <= set(
        models.EMPOWERED_SPARKS_SUPPORTS)
    assert {"Empowered Sparks", "Charged Sparks", "Polar Sparks"} == set(models.EMPOWERED_SPARKS_SKILLS)
    dps, notes = models.empowered_sparks_model(0.2, "test", 1.4, 50.0, "Siphoning Strike", gem="Charged Sparks",
                                               casts="Spell casts")
    assert dps == pytest.approx(0.6 * 50.0)  # min(3 x 0.2, 1.4 casts) x 50
    assert "Spell casts" in notes[0]["label"] and "1.0.0 lines 1236 / 1237" in notes[0]["basis"]
    assert "without spell casts: 0" in notes[0]["play"]
    assert models.empowered_sparks_model(0.2, "t", 0.0, 50.0, "Siphoning Strike", casts="Spell casts")[0] == 0.0


class _InnervateBuild:
    def __init__(self, groups):
        self._groups = groups

    def groups(self):
        return self._groups

    def call(self, what, **_):
        return {"DurationMod": 1.0}


class _InnervateAssumptions:
    def __init__(self, groups, side=()):
        self.build = _InnervateBuild(groups)
        self.side = list(side)

    def _side_rows(self, main_index, pick, fired):
        return self.side


def test_innervate_1_0_buff_at_the_supported_skills_shock_uptime(monkeypatch):
    """1.0.0 line 1278: Innervate's 25% Lightning gain for 5 s comes on Shocking (or Electrocuting) with a supported
    skill, no longer on killing a Shocked enemy: up 1 - e^(-shocks/s x 5 s); PoB's gain under its kill box taken back;
    0.5's rules: nothing (PoB's kill condition, never set on a lone boss)."""
    import math

    from builder.search import assumptions, models

    main = models.Skill("Lightning Arrow", 0, attack=True)
    groups = [{"index": 0, "enabled": True, "gems": [{"name": "Lightning Arrow"}, {"name": "Innervate"}]}]
    skills = [{"group": 0, "supportStats": {assumptions.INNERVATE_GAIN_STAT: 25,
                                            assumptions.INNERVATE_SECONDS_STAT: 5000}}]
    stats = {"Speed": 2.0, "HitChance": 100.0, "ShockChancePerHit": 10.0, "DurationMod": 1.0}
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = assumptions.innervate_10(_InnervateAssumptions(groups), skills, main, stats)
    up = 1 - math.exp(-2.0 * 0.10 * 5.0)
    assert mods[0]["value"] == -25 and mods[0]["name"] == "DamageGainAsLightning"
    gained = [m for m in mods if m is not mods[0]]
    assert len(gained) == 1 and abs(models.number(gained[0].get("value")) - 25 * up) < 1e-3
    assert "1.0.0 line 1278" in notes[0]["basis"] and "Electrocutes counted from its buildup" in notes[0]["basis"]
    # a side group's Shocks feed it too
    side = [({"name": "Spark", "HitChance": 100.0, "ShockChancePerHit": 50.0}, 1.0, "test")]
    groups2 = groups + [{"index": 1, "enabled": True, "gems": [{"name": "Spark"}, {"name": "Innervate"}]}]
    mods2, _ = assumptions.innervate_10(_InnervateAssumptions(groups2, side), skills, main, stats)
    up2 = 1 - math.exp(-(1.0 + 2.5))
    assert abs(models.number(mods2[-1].get("value")) - 25 * up2) < 1e-3
    # no Shocks: only the take-back; 0.5's rules: nothing
    assert len(assumptions.innervate_10(_InnervateAssumptions(groups), skills, main,
                                        {**stats, "ShockChancePerHit": 0.0})[0]) == 1
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.innervate_10(_InnervateAssumptions(groups), skills, main, stats) == ([], [])


class _ChainBuild:
    def __init__(self, groups, rows):
        self._groups, self.rows = groups, rows

    def groups(self):
        return self._groups

    def call(self, what, **_):
        return {"skills": self.rows}


def test_chain_penalty_is_off_the_first_hit_in_1_0(monkeypatch):
    """1.0.0 line 1206: Chain's Damage penalty skips the first hit; every boss hit the tool counts is a first hit (a
    Chain never targets an enemy twice: KeywordPopups Chain), so PoB's -30% MORE on hits is taken back under 1.0."""
    from builder.search import assumptions

    groups = [{"index": 0, "enabled": True, "gems": [{"name": "Lightning Arrow"}, {"name": "Chain I"}]},
              {"index": 1, "enabled": True, "gems": [{"name": "Spark"}]}]
    rows = [{"group": 0, "name": "Lightning Arrow", "supportStats": {assumptions.CHAIN_HIT_STAT: -30}},
            {"group": 1, "name": "Spark", "supportStats": {}}]
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = assumptions.chain_first_hit_10(_ChainBuild(groups, rows))
    assert len(mods) == 1 and mods[0]["name"] == "Damage" and mods[0]["type"] == "MORE"
    assert abs(mods[0]["value"] - 100 * (1 / 0.7 - 1)) < 1e-2  # (0.7 x 1.4286 = 1: the penalty gone)
    assert "1.0.0 line 1206" in notes[0]["basis"]
    assert assumptions.chain_first_hit_10(_ChainBuild(groups[1:], rows[1:])) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.chain_first_hit_10(_ChainBuild(groups, rows)) == ([], [])


def test_gas_clouds_hold_one_necrotic_poison_in_1_0(monkeypatch):
    """1.0.0 lines 548-549: a Gas Cloud keeps ONE Necrotic Poison on the boss while he is inside (no re-applications),
    clouds hold at most one Poison at a time, and Necrotic Poison sits outside the Poison limit: its worth is the time
    inside / PoB's Poison duration, capped at one Poison whatever the limit."""
    from builder.search import models

    assert models.necrotic_cloud_poisons(3.0, 2.0) == pytest.approx(2.5)  # (1.5 inside + its 2 s run on after: R101-2)
    assert models.necrotic_cloud_poisons(3.0, 2.0, after=0.0) == pytest.approx(1.5)  # (the row: ends as he leaves)
    assert models.necrotic_cloud_poisons(3.0, 0.0, born=0.5) == pytest.approx(1.25)  # (D falls back to 2 s)
    cloud = {"PoisonStacksMax": 3, "PoisonStackPotential": 0.5}  # (PoB: 1.5 stacks of a limit of 3)
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.cloud_poison_scale(cloud, 2.0) == pytest.approx(1.0 / 1.5)  # (one cloud Poison at a time)
    assert models.cloud_poison_scale(cloud, 0.5) == pytest.approx(0.75 / 1.5)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.cloud_poison_scale(cloud, 2.0) == pytest.approx(3.0 / 1.5)  # (0.5: up to the limit of 3)


def test_an_ignited_boss_no_longer_sets_a_gas_cloud_off_in_1_0(monkeypatch):
    """1.0.0 line 882: "Poison clouds no longer detonate when they are touching an ignited enemy": under 1.0 only the
    Detonators set Gas Arrow's clouds off; 0.5 keeps the Ignite route (the boss Ignited 60% of the fight)."""
    from builder.search import assumptions as A

    class _Build:
        ailment_others, ailment_ground = {}, {}

        def call(self, what, **kw):
            if what == "stats":
                return {"Speed": 1.0, "HitChance": 100, "IgniteChancePerHit": 0, "IgniteDuration": 4.0}
            return {"sets": []}

    a = object.__new__(A.Assumptions)
    a.build = _Build()
    monkeypatch.setattr(A, "persistent_ground", lambda build, group, name, base, seconds: (seconds, False, 0))
    monkeypatch.setattr(A, "ailment_uptime", lambda read, kind: 0.6)
    monkeypatch.setattr(A.Assumptions, "detonator_rate", lambda self, i: (0.05, "a Detonator 0.05/s"))
    monkeypatch.setattr(A.Assumptions, "skill_spot", lambda self, i, name: None)
    monkeypatch.setattr(A.Assumptions, "cloud_stay", lambda self, *args: None)
    monkeypatch.setattr(A.Assumptions, "cloud_born", lambda self, *args: (1.0, ""))
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, _, _ = a.gas_arrow_share(0, "Explosion")
    monkeypatch.delenv("POE2_RULES", raising=False)
    new, how, _ = a.gas_arrow_share(0, "Explosion")
    assert 0 < new < old
    assert "line 882" in how and "only Detonators" in how


def test_elemental_conflux_1_0_numbers(monkeypatch):
    """AUDIT66 A66-14, 1.0.0 line 1233: Elemental Conflux (Elemental Armament III) deals 5% (was 12%) more Attack Damage
    a ailment on the enemy, and 20% more Elemental Attack damage: the ledger entry's value remapped, and an
    ElementalDamage MORE 20 on each supported skill; 0.5's rules keep both as they were."""
    from types import SimpleNamespace

    from builder.search import assumptions, models

    stat = "support_elemental_armament_attack_damage_+%_final_per_elemental_ailment_on_target"
    entry = SimpleNamespace(id=models.ELEMENTAL_CONFLUX_ENTRY)
    other = SimpleNamespace(id="support-cadence-attack-speed")
    groups = [{"index": 0, "enabled": True, "gems": [{"name": "Lightning Arrow"}, {"name": "Elemental Conflux"}]},
              {"index": 1, "enabled": True, "gems": [{"name": "Spark"}]}]
    rows = [{"group": 0, "name": "Lightning Arrow", "supportStats": {stat: 12}},
            {"group": 1, "name": "Spark", "supportStats": {}}]
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.elemental_conflux_10(entry, {stat: 12.0}) == {stat: 5.0}
    assert models.elemental_conflux_10(entry, {stat: 5.0}) == {stat: 5.0}  # (a 1.0 gem's own value kept)
    assert models.elemental_conflux_10(other, {"x": 12.0}) == {"x": 12.0}
    mods, notes = assumptions.elemental_conflux_more_10(_ChainBuild(groups, rows))
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("ElementalDamage", "MORE", 20.0)]
    assert "1.0.0 line 1233" in notes[0]["basis"] and "Lightning Arrow" in notes[0]["value"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.elemental_conflux_10(entry, {stat: 12.0}) == {stat: 12.0}
    assert assumptions.elemental_conflux_more_10(_ChainBuild(groups, rows)) == ([], [])


def test_imported_penetration_supports_score_as_elemental_penetration_in_1_0(monkeypatch):
    """AUDIT66 A66-7, 1.0.0 lines 1209 / 1250 / 1281: existing Fire / Cold / Lightning Penetration copies become
    Elemental Penetration (30% of every Elemental Resistance, poe2db 1.0): each supported skill's three Penetrations are
    brought to 30; Fire Penetration II is no such gem (U701); deleted gems get a row; 0.5 keeps all."""
    from builder.search import assumptions

    groups = [{"index": 0, "enabled": True, "gems": [{"name": "Spark"}, {"name": "Lightning Penetration"},
                                                     {"name": "Volatility"}]},
              {"index": 1, "enabled": True, "gems": [{"name": "Fireball"}, {"name": "Fire Penetration II"}]},
              {"index": 2, "enabled": True, "gems": [{"name": "Ice Nova"}]}]
    rows = [{"group": 0, "name": "Spark", "supportStats": {"base_reduce_enemy_lightning_resistance_%": 30}},
            {"group": 1, "name": "Fireball", "supportStats": {assumptions.PENETRATION_IGNORE: 1}},
            {"group": 2, "name": "Ice Nova", "supportStats": {}}]
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = assumptions.converted_gems_10(_ChainBuild(groups, rows))
    # (Spark: Fire + Cold, its Lightning already 30; Fireball: Fire Penetration II wasn't converted, U701)
    assert sorted((m["name"], m["value"]) for m in mods) == [("ColdPenetration", 30.0), ("FirePenetration", 30.0)]
    assert "Fireball" not in notes[0]["value"] and "1.0.0 lines 1209" in notes[0]["basis"]
    monkeypatch.setattr(assumptions, "FIRE_PENETRATION_II_KEPT", False)  # (before: Cold and Lightning on top of the ignored Fire)
    before, _ = assumptions.converted_gems_10(_ChainBuild(groups, rows))
    assert sorted((m["name"], m["value"]) for m in before) == [
        ("ColdPenetration", 30.0), ("ColdPenetration", 30.0), ("FirePenetration", 30.0), ("LightningPenetration", 30.0)]
    monkeypatch.setattr(assumptions, "FIRE_PENETRATION_II_KEPT", True)
    assert notes[1]["value"] == "Volatility"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.converted_gems_10(_ChainBuild(groups, rows)) == ([], [])


def test_growing_peril_reads_capped_chaos_resistance_in_1_0(monkeypatch):
    """MECHCB1's routed row, 1.0.0 line 847: Growing Peril is 1% increased Chaos DoT per Capped Chaos Resistance (was
    per Volatility): PoB's line scaled by its (capped) ChaosResist, for either wording; 0.5 leaves it to the Volatility
    cycle."""
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    for text in ("1% increased Chaos Damage over Time per Volatility",
                 "1% increased Chaos Damage over Time per Capped Chaos Resistance"):
        mods, notes = models.growing_peril_10([text])
        assert mods[0]["line"] == "1% increased Chaos Damage over Time" and mods[0]["stat"] == "ChaosResist"
        assert mods[0]["scale"] == 1 and "1.0.0 line 847" in notes[0]["basis"]
    assert models.growing_peril_10(["10% increased Chaos Damage"]) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.growing_peril_10(["1% increased Chaos Damage over Time per Volatility"]) == ([], [])


def test_ice_bite_unique_duration_is_masters_model_not_gems(monkeypatch):
    """AUDIT66 A66-37 (ruled): Ice Bite's 9 s buff against a Unique (lines 1268-1269) is MECH147's on master; GEM77's
    own uptime function is gone, so nothing on this branch adds the buff's share a second time."""
    import inspect

    from builder.search import assumptions

    assert not hasattr(assumptions, "ice_bite_10")
    assert "GEM77IceBite" not in inspect.getsource(assumptions)


def test_inferno_has_its_own_family_in_1_0(monkeypatch):
    """1.0.0 line 1243 (AUDIT65 A65-96): Inferno no longer shares Eternal Flame's support category, so the search's
    one-a-family check lets it beside Eternal Flame I / II; 0.5 keeps the shared family."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    gems = _ctx().gems
    # (FIXUP11: over the 1.0 overlay PoB's data names the gem 'Inferno' itself, its own family there too)
    third = "Eternal Flame III" if "Eternal Flame III" in gems else "Inferno"
    assert gems[third]["families"] == ["Inferno"] and gems["Eternal Flame I"]["families"] == ["EternalFlame"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _ctx().gems["Eternal Flame III"]["families"] == ["EternalFlame"]


def test_innervate_1_0_counts_the_main_skills_electrocutes(monkeypatch):
    """After TRAIN 171: Innervate's buff also comes on Electrocuting (1.0.0 line 1278): the main skill's Electrocutes a
    second from models.buildup_rate, evenly spaced, cover min(1, rate x 5 s); with the Shocks' Poisson part:
    u = 1 - e^(-shocks) x (1 - cover)."""
    import math

    from builder.search import assumptions, models

    main = models.Skill("Lightning Arrow", 0, attack=True)
    groups = [{"index": 0, "enabled": True, "gems": [{"name": "Lightning Arrow"}, {"name": "Innervate"}]}]
    skills = [{"group": 0, "supportStats": {assumptions.INNERVATE_GAIN_STAT: 25,
                                            assumptions.INNERVATE_SECONDS_STAT: 5000}}]
    stats = {"Speed": 2.0, "HitChance": 100.0, "ShockChancePerHit": 10.0, "DurationMod": 1.0}
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "buildup_rate", lambda s, ailment: 0.1 if ailment == "Electrocute" else 0.0)
    mods, notes = assumptions.innervate_10(_InnervateAssumptions(groups), skills, main, stats)
    up = 1 - math.exp(-2.0 * 0.10 * 5.0) * (1 - 0.5)
    assert mods[1]["value"] == pytest.approx(25 * up, abs=1e-3)  # (raw_mod rounds)
    assert "Electrocutes the boss 0.100/s" in notes[0]["basis"]


# --- MISSING10: supports nobody lists in the league ---


def test_each_unlisted_support_carries_its_evidence_and_no_uncut_gem_cuts_into_it():
    assert {"Dazzle", "Desperation", "Excoriate", "Rime", "Leverage"} <= set(UNLISTED_10) and not set(UNLISTED_10) & set(GONE_GEMS_10)
    assert len(UNLISTED_10) == 37 and {"Tumult", "Hoarfrost", "Overabundance III", "Soulbreaker"} <= set(UNLISTED_10)
    assert all(why.startswith(NOBODY_OFFERS) and "Dec 2026" in why for why in UNLISTED_10.values())
    assert sum("0 listings" in why for why in UNLISTED_10.values()) == 29  # (the other eight: the trade site doesn't list the type)
    assert sum("not in the trade site's item list" in why for why in UNLISTED_10.values()) == 8
    folder = ROOT / "data/game-27643583/tables"
    if not (folder / "SkillGems.json").exists():
        pytest.skip("needs the 1.0.1 game export")
    names = {b["_index"]: b["Name"] for b in json.loads((folder / "BaseItemTypes.json").read_text(encoding="utf-8"))}
    cut = {names.get(g.get("BaseItemType", g.get("BaseItemTypesKey"))): g.get("CraftingTypes")
           for g in json.loads((folder / "SkillGems.json").read_text(encoding="utf-8"))}
    assert {n: cut[n] for n in UNLISTED_10 if cut[n]} == {}  # (a name the export lacks fails too)
    assert cut["Rapid Attacks I"]


def test_an_unlisted_support_is_never_offered_and_still_read_in_an_import(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = _ctx()
    legacy = {g["name"] for g in ctx.data.gems if g.get("legacy")}  # (never offered; any_gems leaves those out)
    for name in UNLISTED_10:
        assert name not in ctx.gems and not ctx.allowed_gem(name) and ctx.gem_price(name) is None
        assert name in ctx.any_gems or name in legacy
    assert len(set(UNLISTED_10) - legacy) == 29
    assert {"Rapid Attacks I", "Magnified Area II"} <= set(ctx.gems)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not set(UNLISTED_10) & set(gone_gems())


def _placed(**request):
    """(what add_required_supports and pins.place leave in Boneshatter's group, their complaints, the notes)."""
    from types import SimpleNamespace

    from builder.request.constraints import compile_request
    from builder.search import afford, pins
    from builder.search.gems import Gems

    made = BuildRequest(**request)
    ctx = Context(make_payload(made))
    held = [{"name": "Boneshatter", "support": False}]
    group = {"index": 1, "main": True, "fromItem": False, "label": "", "gems": held}
    build = SimpleNamespace(ctx=ctx, groups=lambda: [group], main_group=lambda: group,
                            call=lambda what, **kw: {"names": ["Dazzle", "Desperation", "Rapid Attacks I"]},
                            set_group=lambda index, gems: group.update(gems=[{**g, "support": g["name"] != "Boneshatter"} for g in gems]))
    gems = Gems.__new__(Gems)
    gems.build, gems.ctx, gems.required_supports = build, ctx, set(made.require.supports)
    problems = [*gems.add_required_supports(), *pins.place(gems)]
    assert "Dazzle" not in gems.candidates(1, [group]) and compile_request is not None
    return [g["name"] for g in group["gems"]], problems, afford.unlisted_notes(ctx)


def test_a_request_that_names_an_unlisted_support_gets_it_and_is_told():
    names, problems, notes = _placed(main_skill="Boneshatter", require={"supports": ["Dazzle"]})
    assert names == ["Boneshatter", "Dazzle"] and problems == []
    assert len(notes) == 1 and notes[0].startswith(f"You ask for Dazzle: {NOBODY_OFFERS}") and "stays in the build" in notes[0]
    names, problems, notes = _placed(main_skill="Boneshatter", skill_supports=[{"skill": "Boneshatter", "supports": ["Desperation"]}])
    assert names == ["Boneshatter", "Desperation"] and problems == [] and "Desperation" in notes[0]
    assert _placed(main_skill="Boneshatter", require={"supports": ["Rapid Attacks I"]})[2] == []
    _, problems, _ = _placed(main_skill="Boneshatter", require={"supports": ["Excoriate"]})  # (one the skill can't take: still said)
    assert problems == ["Excoriate"]
    assert _placed(main_skill="Boneshatter", require={"supports": ["Dazzle"]}, owned_gems=["Dazzle"])[2] == []


def test_the_shopping_list_and_the_budget_row_name_an_imported_builds_unlisted_support():
    from items30_help import game_data
    from builder.report import budget_verdict
    from builder.report.shopping import shopping_list

    result = {"request": {}, "gear": {}, "checks": [{"label": "Budget", "ok": True, "note": ""}],
              "groups": [{"gems": [{"name": "Boneshatter"}, {"name": "Dazzle", "support": True}, {"name": "Rapid Attacks I", "support": True}]}]}
    shop = result["shopping"] = shopping_list(result, game_data(), {}, {})
    (row,) = shop["items"]
    assert (row["name"], row["price"], row["confidence"]) == ("Dazzle", None, NOBODY_OFFERS) and "0 listings" in row["note"]
    assert shop["total"] == 0 and budget_verdict.unpriced_names(result) == ["Dazzle"]
    owned = shopping_list({**result, "request": {"owned_gems": ["Dazzle"]}}, game_data(), {}, {})
    assert (owned["items"][0]["price"], owned["items"][0]["confidence"]) == (0.0, "owned")


def test_the_form_still_offers_an_unlisted_support_marked():
    from builder.web import app as web

    hidden = web.unobtainable_names()["supports"]
    assert all("legacy" in hidden[name] for name in set(UNLISTED_10) & set(hidden))
    assert not {"Dazzle", "Desperation", "Excoriate", "Rime", "Leverage", "Tumult"} & set(hidden)
    page = (ROOT / "builder/web/static/app.js").read_text(encoding="utf-8")
    assert "options.unlisted?.[key]" in page and NOBODY_OFFERS in page
