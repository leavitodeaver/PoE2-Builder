"""SEARCHB20 coverage (SEARCH-B's affix share): pure tests, no PoB engine."""
import pytest

from builder.ledger import model_entry, translate
from builder.search import models


def test_armature_rune_adds_pct_of_the_weapons_summed_maximum_damage_as_ward_base():
    """Warding Rune of Armature (models.weapon_ward_mods): 15% of (120 Physical + 40 Fire) max = +24 Ward BASE; rows
    Physical only (18) and unscaled; no weapon holding it, nothing."""
    read = {"scale": 1.5, "weapons": [{"slot": "Weapon 1", "name": "Test Mace", "pct": 15,
                                         "max": {"Physical": 120, "Fire": 40, "Cold": 0, "Lightning": 0, "Chaos": 0}}]}
    mods, notes = models.weapon_ward_mods(read)
    assert len(mods) == 1 and mods[0]["name"] == "Ward" and mods[0]["type"] == "BASE"
    assert mods[0]["value"] == pytest.approx(24.0)
    basis = notes[0]["basis"]
    assert "Physical maximum only +18" in basis and "x1.50: 36 in the pool" in basis
    assert models.weapon_ward_mods({"weapons": [], "scale": 1}) == ([], [])
    assert models.weapon_ward_mods({"weapons": {}, "scale": 1}) == ([], [])  # (an empty Lua table may come as {})


def test_armature_rune_two_weapons_sum():
    read = {"scale": 1, "weapons": [
        {"slot": "Weapon 1", "pct": 15, "max": {"Physical": 100}},
        {"slot": "Weapon 2", "pct": 15, "max": {"Physical": 60, "Cold": 40}}]}
    mods, _ = models.weapon_ward_mods(read)
    assert mods[0]["value"] == pytest.approx(30.0)


def test_armature_line_is_model_read_and_matches():
    line = "Gain maximum Runic Ward equal to 15% of this Weapon's maximum damage"
    assert models.WEAPON_WARD.match(line)
    entry = model_entry(line)
    assert entry is not None and entry.id == "weapon-max-damage-as-maximum-ward" and entry.raw["model"] == "weapon_ward_mods"
    assert translate(line)[1] == []


def test_burning_explode_counts_burning_adds_dying_near_the_boss():
    """models.burning_explode_model: 0.5 add kills/s, 0.2/s within reach, 50% Ignite, 20% chance, add Life 10,000,
    boss Fire resist 50%: 0.2 x 0.5 x 0.2 x 500 = 10 DPS; every add beside: 25; no adds or no Ignite: 0, said."""
    line = "Burning Enemies you kill have a (10-20)% chance to Explode, dealing a"
    stats = {"AddKillsPerSecond": 0.5, "IgniteChanceOnHit": 50, "IgniteChanceOnCrit": 50, "CritChance": 0}
    mods, notes = models.burning_explode_model([line, "tenth of their maximum Life as Fire Damage"], stats,
                                               (0.2, 0.4, "test"), 10_000.0, 50.0)
    assert len(mods) == 1 and notes[0]["value"] == "10.0 DPS" and "25.0 DPS" in notes[0]["basis"]
    assert models.burning_explode_model([line], {**stats, "AddKillsPerSecond": 0}, (0, 0, ""), 10_000.0, 50.0)[0] == []
    none = models.burning_explode_model([line], {**stats, "IgniteChanceOnHit": 0, "IgniteChanceOnCrit": 0},
                                        (0.2, 0.4, ""), 10_000.0, 50.0)
    assert none[0] == [] and "doesn't Ignite" in none[1][0]["basis"]
    assert models.burning_explode_model(["Enemies you kill with Empowered Attacks have a 10% chance to Explode, dealing "
                                         "a tenth of their maximum Life as Fire Damage"], stats, (0.2, 0.4, ""),
                                        10_000.0, 50.0) == ([], [])


def test_burning_explode_lines_are_model_read():
    for line in ("Burning Enemies you kill have a 5% chance to Explode, dealing a",
                 "Burning Enemies you kill have a 5% chance to Explode, dealing a tenth of their maximum Life as Fire Damage",
                 "tenth of their maximum Life as Fire Damage"):
        entry = model_entry(line)
        assert entry is not None and entry.id == "model-searchb20-burning-explode-on-kill", line


def test_projectile_hits_taken_counts_at_the_bosss_projectile_share():
    """models.projectile_taken_mods: 10% reduced x Xesht's 50% Projectile share = DamageTaken INC -5."""
    mods, notes = models.projectile_taken_mods(["10% reduced Damage taken from Projectile Hits"],
                                               {"_boss": "Xesht, We That Are One"})
    assert mods[0]["name"] == "DamageTaken" and mods[0]["type"] == "INC" and mods[0]["value"] == pytest.approx(-5.0)
    assert "Rows: no Projectile hits 0; all Projectile 10%" in notes[0]["basis"]
    assert models.projectile_taken_mods(["10% reduced Damage taken"], {}) == ([], [])
    assert model_entry("10% reduced Damage taken from Projectile Hits").id == "model-searchb20-projectile-hits-taken"


def test_crafting_runes_close_as_no_effect():
    for line in ("Can have 1 additional Crafted Modifier", "Upgrades a socketed Rune"):
        entry, out = translate(line)
        assert entry.id == "no-effect-searchb20-crafting-runes" and out == [], line


def test_banner_regen_counts_under_banner_placed_only_with_a_banner():
    line = "Banners also grant 2% of Life Regenerated per second to affected targets"
    mods, notes = models.banner_regen_mods([line], ["War Banner"])
    assert mods[0]["line"] == "Regenerate 1% of maximum Life per second" and mods[0]["scale"] == 2
    assert mods[0]["when"] == [{"pob": "BannerPlanted"}]
    none_mods, none_notes = models.banner_regen_mods([line], [])
    assert none_mods == [] and "places no Banner" in none_notes[0]["basis"]
    assert model_entry(line).id == "model-searchb20-banner-life-regen"


def test_crit_enemy_regen_is_no_effect_against_the_presets():
    entry, out = translate("Enemies you Critically Hit get 100% reduced Life Regeneration Rate for 4 seconds")
    assert entry.id == "no-effect-searchb20-crit-enemy-life-regen" and out == []


def test_heart_ward_regen_from_reprieve_blocked_hits():
    """models.heart_ward_regen_mods: 0.25 channels/s x 200 Ward x 4 s = 200 of 1,000 (20%) -> 1% per 2%: 10% more;
    capped at 100%; no Reprieve: 0."""
    line = "1% more Runic Ward Regeneration rate per 2% of maximum Runic Ward lost from Hits Recently, up to 100% more"
    mods, _ = models.heart_ward_regen_mods([line], 0.25, 200.0, 1000.0)
    assert mods[0]["name"] == "WardRegen" and mods[0]["type"] == "MORE" and mods[0]["value"] == pytest.approx(10.0)
    capped, _ = models.heart_ward_regen_mods([line], 10.0, 1000.0, 1000.0)
    assert capped[0]["value"] == pytest.approx(50.0)  # (all of the pool lost: 100% / 2 = 50%, under the 100% cap)
    none, notes = models.heart_ward_regen_mods([line], 0.0, 200.0, 1000.0)
    assert none == [] and "no Runic Reprieve" in notes[0]["basis"]
    assert model_entry(line).id == "model-searchb20-heart-ward-regen"


def test_grasping_mail_is_catalysable_behind_an_off_switch(monkeypatch):
    """(SEARCHB20; the manager's 15:10 lead) rares.catalysable: Rings / Amulets and a base with "Catalysts can be applied
    to this item" (Grasping Mail); gear.SWITCH_CATALYST_BODY OFF by default; catalysed_body_text drops the defence
    quality (the lower reading)."""
    from builder.search import gear, rares

    mail = {"name": "Grasping Mail", "type": "Body Armour",
            "implicit": "Can roll Ring Modifiers\nCatalysts can be applied to this item"}
    assert rares.catalysable(mail) and rares.catalysable({"type": "Ring"})
    assert not rares.catalysable({"name": "Hexer's Robe", "type": "Body Armour", "implicit": ""})
    monkeypatch.delenv(gear.SWITCH_CATALYST_BODY, raising=False)
    assert not gear.catalyst_body_enabled()
    monkeypatch.setenv(gear.SWITCH_CATALYST_BODY, "1")
    assert gear.catalyst_body_enabled()
    text = "Rarity: Rare\nX\nGrasping Mail\nItem Level: 82\nQuality: 20\nCatalyst: Neural\nCatalystQuality: 20"
    assert "Quality: 0\n" in rares.catalysed_body_text(text) and "CatalystQuality: 20" in rares.catalysed_body_text(text)


def test_grasping_mail_base_data_carries_the_catalyst_implicit():
    from builder.data import GameData
    from builder.search import rares

    bases = [b for b in GameData().bases if b["name"].endswith("Grasping Mail")]
    assert bases and all(rares.catalysable(b) for b in bases)
    assert not any(rares.catalysable(b) for b in GameData().bases
                   if b["type"] not in rares.CATALYST_TYPES and not b["name"].endswith("Grasping Mail"))


# (SEARCHB21) ---------------------------------------------------------------------------------------------------------

def test_ailment_explode_counts_bleeding_and_shocked_adds_near_the_boss():
    """models.ailment_explode_model: 0.5 add kills/s, 0.2/s within reach, add Life 10,000. Shocked 5%: 40% Shock, boss
    Lightning 50%: 0.2 x 0.4 x 250 = 20 DPS. Bleeding 5%: 50% Bleed, Armour 5,000 vs a 500 hit (cut 0.5), 0% reduction:
    0.2 x 0.5 x 250 = 25 DPS. No adds / no ailment: 0 with a reason."""
    stats = {"AddKillsPerSecond": 0.5, "ShockChanceOnHit": 40, "ShockChanceOnCrit": 40, "BleedChanceOnHit": 50,
             "BleedChanceOnCrit": 50, "CritChance": 0}
    shock = ["Shocked Enemies you Kill Explode, dealing 5% of", "their Life as Lightning Damage which cannot Shock"]
    mods, notes = models.ailment_explode_model(shock, stats, (0.2, 0.4, "test"), 10_000.0, 50.0, 5_000.0, 0.0)
    assert len(mods) == 1 and notes[0]["value"] == "20.0 DPS" and "50.0 DPS" in notes[0]["basis"]
    bleed = ["Bleeding Enemies you Kill Explode, dealing 5% of their Maximum Life as Physical Damage"]
    mods, notes = models.ailment_explode_model(bleed, stats, (0.2, 0.4, "test"), 10_000.0, 50.0, 5_000.0, 0.0)
    assert notes[0]["value"] == "25.0 DPS"
    both, _ = models.ailment_explode_model(shock + bleed, stats, (0.2, 0.4, ""), 10_000.0, 50.0, 5_000.0, 0.0)
    assert len(both) == 1
    none = models.ailment_explode_model(bleed, {**stats, "AddKillsPerSecond": 0}, (0, 0, ""), 10_000.0, 50.0, 0.0, 0.0)
    assert none[0] == [] and "no enemy dies" in none[1][0]["basis"]
    no_bleed = models.ailment_explode_model(bleed, {**stats, "BleedChanceOnHit": 0, "BleedChanceOnCrit": 0},
                                            (0.2, 0.4, ""), 10_000.0, 50.0, 0.0, 0.0)
    assert no_bleed[0] == [] and "doesn't Bleed" in no_bleed[1][0]["basis"]
    assert models.ailment_explode_model(["Burning Enemies you kill have a 5% chance to Explode, dealing a"], stats,
                                        (0.2, 0.4, ""), 10_000.0, 50.0, 0.0, 0.0) == ([], [])


def test_ailment_explode_lines_are_model_read():
    for line in ("Bleeding Enemies you Kill Explode, dealing 5% of", "their Maximum Life as Physical Damage",
                 "Shocked Enemies you Kill Explode, dealing 5% of", "their Life as Lightning Damage which cannot Shock",
                 "Shocked Enemies you Kill Explode, dealing 5% of their Life as Lightning Damage which cannot Shock"):
        entry = model_entry(line)
        assert entry is not None and entry.id == "model-searchb21-ailment-explode-on-kill", line
        assert translate(line)[1] == []


def test_fallen_formation_valour_line_is_no_effect():
    line = "Banners always have maximum Valour"
    out = translate(line)
    assert out[1] == [] and model_entry(line) is None


def test_rage_fill_line_is_linked_to_the_rage_climb_reader():
    from builder.search import conditions

    for line in ("4% chance that if you would gain Rage on Hit, you instead gain up to your maximum Rage",
                 "14% chance that if you would gain Rage on Hit, you instead gain up to your maximum Rage"):
        entry = model_entry(line)
        assert entry is not None and entry.id == "model-searchb21-rage-fill-on-hit-link" and entry.raw["model"] == "conditions"
        assert conditions.RAGE_FILL_ON_HIT.match(line)


def test_bloodbarrier_corrupted_blood_at_the_block_rate():
    """models.bloodbarrier_model: 0.5 Blocks/s, 5 s each -> refresh-all climbs to the cap of 10 (a long fight); 50% of
    5,000 Life = 2,500 a stack: ~25,000 DPS at the cap; own timers min(10, 2.5) = 2.5 stacks. No Block: 0, said."""
    lines = ["Inflict Corrupted Blood for 5 seconds on Block, dealing 50% of",
             "your maximum Life as Physical damage per second"]
    mods, notes = models.bloodbarrier_model(lines, 0.5, 5_000.0, 0.0, 600.0)
    assert len(mods) == 1 and mods[0]["name"] == "AddedBloodbarrier"
    refresh, own = models.cry_stacks(0.5, 600.0, 5.0, 10.0)
    assert notes[0]["value"] == f"{refresh * 2_500:,.1f} DPS" and refresh > 9.5 and own == pytest.approx(2.5)
    halved, _ = models.bloodbarrier_model(lines[:1], 0.5, 5_000.0, 50.0, 600.0)
    assert halved[0]["value"] == pytest.approx(mods[0]["value"] / 2)
    none = models.bloodbarrier_model(lines, 0.0, 5_000.0, 0.0, 600.0)
    assert none[0] == [] and "Block none" in none[1][0]["basis"]
    assert models.bloodbarrier_model(["+20% to Fire Resistance"], 0.5, 5_000.0, 0.0, 600.0) == ([], [])


def test_bloodbarrier_line_is_model_read_and_keeps_its_join():
    line = "Inflict Corrupted Blood for 5 seconds on Block, dealing 50% of"
    entry = model_entry(line)
    assert entry is not None and entry.id == "model-searchb21-bloodbarrier-corrupted-blood"
    assert translate(line)[0].id == "uniques-bloodbarrier-corrupted-blood"  # (the join stays)


def test_bloodbarrier_scales_by_physical_dot_modifiers_r93_18():
    """(SEARCHB22, R93-18) With PoB's sums for the Bloodbarrier skill: 100% increased, x1.2 more, +10% DoT multiplier,
    the boss taking x0.9 -> each stack 2,500 x 2 x 1.2 x 1.1 x 0.9; the boss's config reduction is then not applied a
    second time. Without the skill in PoB (found false): the old lower reading, said."""
    lines = ["Inflict Corrupted Blood for 5 seconds on Block, dealing 50% of",
             "your maximum Life as Physical damage per second"]
    plain, _ = models.bloodbarrier_model(lines, 0.5, 5_000.0, 0.0, 600.0)
    scale = {"found": True, "inc": 100.0, "more": 1.2, "mult": 10.0, "eff": 0.9}
    scaled, notes = models.bloodbarrier_model(lines, 0.5, 5_000.0, 50.0, 600.0, scale=scale)
    assert scaled[0]["value"] == pytest.approx(plain[0]["value"] * 2 * 1.2 * 1.1 * 0.9)
    assert "not Bleeding ones" in notes[0]["basis"] and "R93-18" in notes[0]["basis"]
    missing, notes2 = models.bloodbarrier_model(lines, 0.5, 5_000.0, 50.0, 600.0, scale={"found": False})
    assert missing[0]["value"] == pytest.approx(plain[0]["value"] / 2)
    assert "not read" in notes2[0]["basis"]


def test_fen_toad_on_the_adds_deaths():
    """(SEARCHB22) models.fen_toad_model: 0.4 adds killed/s, 0.3/s of them in reach, 25% -> 0.075 toads/s x 2,000 a hit =
    150 DPS; a lone boss 0, said; an import's ticked group left to PoB."""
    rate = {"AverageHit": 2_000.0}
    mods, notes = models.fen_toad_model(rate, 25.0, (0.4, 0.4, "preset"), (0.3, 0.75, "near"))
    assert mods[0]["name"] == "AddedFenToad" and models.added_total(mods) == pytest.approx(150.0)
    assert notes[0]["value"] == "150.0 DPS" and "Poison" in notes[0]["basis"]
    none, why = models.fen_toad_model(rate, 25.0, (0.0, 0.0, "a lone boss"), (0.0, 0.0, "near"))
    assert none == [] and "nothing dies" in why[0]["basis"]
    ticked, said = models.fen_toad_model(rate, 25.0, (0.4, 0.4, "preset"), (0.3, 0.75, "near"), ticked=True)
    assert ticked == [] and "PoB counts it" in said[0]["value"]
    hand = models.fen_toad_model({"MainHand.AverageHit": 1_000.0}, 25.0, (0.4, 0.4, "p"), (0.4, 1.0, "n"))[0]
    assert models.added_total(hand) == pytest.approx(100.0)
    assert models.fen_toad_model(None, 25.0, (0.4, 0.4, "p"), (0.4, 1.0, "n")) == ([], [])


def test_fen_toad_stat_is_model_read():
    from builder.ledger import entries

    found = [e for e in entries() if e.id == models.FEN_TOAD_ENTRY]
    assert len(found) == 1 and found[0].kind == "model"
    assert models.FEN_TOAD_CHANCE_STAT in (getattr(found[0], "stats", None) or found[0].raw.get("stats", []))
