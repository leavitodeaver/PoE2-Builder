"""COV75 (R10, the pre-1.0 mechanics push): unique items' 1.0 lines and the ledger's 0.5 / 1.0 wording. Pure (no PoB)."""
from __future__ import annotations

import pytest

from builder.data import tool_uniques, tool_uniques_for_rules
from builder.search import conditions, models


@pytest.fixture(autouse=True)
def _our_texts(monkeypatch):
    """(ITEMS17) These tests pin OUR 1.0 texts: read them as without PoB's 1.0 overlay, under which an entry marked
    retire_with_overlay is left out of tool_uniques_for_rules (PoB's own copy stands; that retirement is pinned by
    tests/test_pbexport6_retire_with_overlay.py). Before, every retired entry here raised KeyError on a PC whose data
    uses the overlay (data/pob-data-1_0/current.txt)."""
    from builder.pob import data10

    monkeypatch.setattr(data10, "active", lambda: False)


def _tool_rows(monkeypatch) -> list[dict]:
    """(FIXUP9: STALE: since PBEXPORT6 (dbc4af3dc, 13 Dec) 19 tool_uniques.json entries carry "retire_with_overlay" and
    leave tool_uniques_for_rules() while PoB's 1.0 overlay is in use (builder/data/__init__.py 103-104), which it now is
    by default; their 1.0 text is PoB's own then, exact-line identical (FIXUP9 helpers/items_a.py: all 19 SAME against
    data/pob-bb52d6b368-d10-2331fa03/uniques.json, overlay game-27464856; test_pbexport6 checks it on 27353744). These
    tests check the entries' own 0.5 / 1.0 texts, so they read them with the overlay switched off.)"""
    from builder.pob import data10

    monkeypatch.setattr(data10, "active", lambda: False)
    return tool_uniques_for_rules()

# (RECHECK3D) the 1.0 export's own words (Mods UniqueConsumeEnduranceChargeChaosDamage1; "Charges" sic); the note's
# wording (NEB_NOTE_LINE) stays read
NEB_10_LINE = ("Damaging Attacks which do not already consume Endurance Charges consume an Endurance Charges if able to "
               "Gain 150% of damage as Chaos damage")
NEB_NOTE_LINE = "Attacks consume an Endurance Charge to gain 150% of Damage as extra Chaos Damage"


# --- Nebuloch (1.0.0 lines 286-288) -----------------------------------------------------------------------------------
def _nebuloch(rows):
    return next(r for r in rows if r["name"] == "Nebuloch")


def test_nebuloch_offers_its_1_0_text_under_the_1_0_rules(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw = _nebuloch(tool_uniques_for_rules())["raw"]
    assert NEB_10_LINE in raw and "(40-75)% increased Critical Hit Chance" in raw
    assert "Attacks consume an Endurance Charge to Critically Hit" not in raw  # (no longer on new drops)
    assert _nebuloch(tool_uniques_for_rules())["replaces"] is True


def test_nebuloch_keeps_its_0_5_text_under_the_0_5_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _nebuloch(tool_uniques_for_rules())["raw"] == _nebuloch(tool_uniques())["raw"]
    assert "Attacks consume an Endurance Charge to Critically Hit" in _nebuloch(tool_uniques_for_rules())["raw"]


def test_the_1_0_line_is_not_the_0_5_forced_crit_line():
    assert not conditions.NEBULOCH_CRIT.match(NEB_10_LINE)
    assert models.NEBULOCH_CHAOS_10.match(NEB_10_LINE) and models.NEBULOCH_CHAOS_10.match(NEB_NOTE_LINE)
    assert not conditions.NEBULOCH_CRIT.match(NEB_NOTE_LINE)
    assert models.NEBULOCH_CHAOS_10.match("Attacks consume an Endurance Charge to gain 150% of Damage with Hits as Extra "
                                          "Chaos Damage")
    assert not models.NEBULOCH_CHAOS_10.match("Attacks consume an Endurance Charge to Critically Hit")


def test_nebuloch_chaos_at_the_share_of_uses_finding_a_charge():
    mods, notes = models.nebuloch_chaos_model([NEB_10_LINE], "Boneshatter", (0.6, "Endurance from X", 0.8, 0.75))
    assert len(mods) == 1
    assert mods[0]["name"] == "DamageGainAsChaos" and mods[0]["type"] == "BASE"
    assert mods[0]["value"] == pytest.approx(models.NEBULOCH_CHAOS_GAIN_10 * 0.6)
    assert notes[0]["entry"] == models.NEBULOCH_CHAOS_ENTRY
    assert "row" in notes[1]["label"] and "+120.0%" in notes[1]["value"]  # (only hits spend: 150 x 0.8)


def test_nebuloch_chaos_without_the_charge_flow_is_0_and_said():
    mods, notes = models.nebuloch_chaos_model([NEB_10_LINE], "Boneshatter", None)
    assert mods == [] and notes and "not read yet" in notes[0]["value"]
    assert models.nebuloch_chaos_model(["Adds 1 to 2 Chaos damage"], "Boneshatter", (1.0, "")) == ([], [])


def test_the_ledger_entry_feeds_the_1_0_line_to_its_model():
    from builder.ledger import model_entry

    entry = model_entry(NEB_10_LINE)
    assert entry is not None and entry.id == models.NEBULOCH_CHAOS_ENTRY


# --- Blackflame (1.0.0 line 381) --------------------------------------------------------------------------------------
@pytest.mark.parametrize("line", ["Withered you inflict also increases Fire Damage taken",  # (0.5)
                                  "Withered you inflict also increases Fire Hit Damage taken",  # (1.0, provisional)
                                  "Withered you inflict also increased Fire Hit Damage Taken"])
def test_blackflames_line_is_read_in_both_wordings(line):
    from builder.ledger import translate

    entry, out = translate(line)
    assert entry.id == "uniques-blackflame-withered-fire-taken" and out == []  # (U602: a model counts it, no stand-in line)
    mods, notes = conditions.blackflame_mods([line], 10, False)
    assert mods == [models.raw_mod("FireDamageTaken", "INC", 50, enemy=True, hit_only=True)] and "not Cold" in notes[0]["basis"]


# --- Aftershock chance lines at 1.0: "Surpassing" (1.0.0 lines 838, 617, 1779) ----------------------------------------
@pytest.mark.parametrize("line, entry_id", [
    ("35% Surpassing chance for Slam Skills you use yourself to cause an additional Aftershock", "aftershock-chance"),
    ("25% chance for Slam Skills you use yourself to cause an additional Aftershock", "aftershock-chance"),
    ("10% Surpassing chance for Mace Slam Skills you use yourself to cause an additional Aftershock", "aftershock-chance-mace"),
    ("15% Surpassing chance for Shapeshift Slam Skills you use yourself to cause an additional Aftershock",
     "aftershock-chance-shapeshift"),
    ("20% Surpassing chance for Slam Skills to cause an additional Aftershock", "aftershock-chance-any")])
def test_aftershock_chance_lines_read_in_both_wordings(line, entry_id):
    from builder.ledger import translate

    entry, out = translate(line)
    assert entry.id == entry_id and out and "more DPS" in out[0]


# --- Empire's Grasp (1.0.0 lines 408-411) and Gloomform (250-252): 1.0 texts for new drops ------------------------------
def test_empires_grasp_loses_its_global_physical_line_at_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = {r["name"]: r for r in tool_uniques_for_rules()}
    assert "Global Physical Damage" not in rows["Empire's Grasp"]["raw"]
    assert "Knockback direction is reversed" in rows["Empire's Grasp"]["raw"]
    assert "Smoke Cloud" not in rows["Gloomform"]["raw"]
    assert "(100-150)% increased Evasion and Energy Shield" in rows["Gloomform"]["raw"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    rows = {r["name"]: r for r in tool_uniques_for_rules()}
    assert "(10-20)% increased Global Physical Damage" in rows["Empire's Grasp"]["raw"]
    assert "Smoke Cloud" in rows["Gloomform"]["raw"]


# --- Row 122 batch A: reworked uniques whose damage lines 1.0 cuts (1.0.0 lines 265-501) ---------------------------------
CUTS_1_0 = {  # name: (a 0.5 line gone at 1.0, a 1.0 line in its place or None)
    "Rondel of Fragility": ("(30-50)% increased Damage", "(20-30)% increased Damage"),
    "Seed of Cataclysm": ("(30-50)% increased Critical Hit Chance for Spells", "(25-40)% increased Critical Hit Chance for Spells"),
    "Tangletongue": ("+(5-8)% to Critical Hit Chance", "+(4-6)% to Critical Hit Chance"),
    "The Ordained": ("(150-250)% increased Physical Damage", "(100-150)% increased Physical Damage"),
    "Rathpith Globe": ("{variant:2}Non-Channelling Spells have 3% increased", "{variant:2}Non-Channelling Spells have 1% increased"),
    "Carnage Heart": ("(25-50)% increased Damage while Leeching", "50% increased Damage while Leeching"),
}


@pytest.mark.parametrize("name", sorted(CUTS_1_0))
def test_reworked_uniques_offer_their_1_0_cuts_under_1_0_only(name, monkeypatch):
    old, new = CUTS_1_0[name]
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw10 = {r["name"]: r for r in _tool_rows(monkeypatch)}[name]["raw"]
    assert old not in raw10 and (new is None or new in raw10)
    monkeypatch.setenv("POE2_RULES", "0.5")
    raw05 = {r["name"]: r for r in _tool_rows(monkeypatch)}[name]["raw"]
    assert old in raw05


def test_the_1_0_texts_reach_game_data(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.data import GameData
    try:
        data = GameData()
        uniques = data.uniques
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    raws = {u["name"]: u["raw"] for u in uniques if u["name"] in CUTS_1_0}
    assert set(raws) == set(CUTS_1_0)
    assert "(100-150)% increased Physical Damage" in raws["The Ordained"]


# --- Row 122 batch B: Spirit cuts, removed ailment chances, numeric rebalances (1.0.0 lines 234-531) ----------------------
CHANGES_1_0_B = {  # name: (a 0.5 line gone at 1.0 or None, a 1.0 line or None)
    "Candlemaker": ("(20-40)% increased Fire Damage", "(30-50)% increased Fire Damage"),
    "Tidebreaker": ("(120-150)% increased Physical Damage", "(140-180)% increased Physical Damage"),
    "Edyrn's Tusks": ("50% chance to inflict Bleeding on Hit", "Cannot be Heavy Stunned while Sprinting"),
    "Guiding Palm of the Eye": (None, "50% reduced Spirit"),
    "Guiding Palm of the Heart": (None, "50% reduced Spirit"),
    "Guiding Palm of the Mind": (None, "50% reduced Spirit"),
    "Sacred Flame": (None, "50% reduced Spirit"),
    "Palm of the Dreamer": (None, "100% reduced Spirit"),
    "Ryslatha's Coil": ("(30-40)% less minimum", "30% less minimum Physical Attack Damage"),
    "Venopuncture": ("chance to inflict Bleeding on Hit", "Bleeding Enemies you Kill with Hits Shatter"),
    "Glowswarm": ("(0.17-0.25)", "Mana Flasks gain (0.3-0.5) charges per Second"),
    "Revered Resin": ("(0.17-0.25)", "Life Flasks gain (0.3-0.5) charges per Second"),
    "Bristleboar": ("(3-5) Life Regeneration per second", "Gain 30 Rage when Critically Hit by an Enemy"),
}


@pytest.mark.parametrize("name", sorted(CHANGES_1_0_B))
def test_rebalanced_uniques_offer_their_1_0_text_under_1_0_only(name, monkeypatch):
    old, new = CHANGES_1_0_B[name]
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw10 = {r["name"]: r for r in _tool_rows(monkeypatch)}[name]["raw"]
    assert (old is None or old not in raw10) and new in raw10
    monkeypatch.setenv("POE2_RULES", "0.5")
    raw05 = {r["name"]: r for r in _tool_rows(monkeypatch)}[name]["raw"]
    assert (old is None or old in raw05) and new not in raw05


# --- Row 122 batch C: unowned numeric rebalances (1.0.0 lines 200-518) ---------------------------------------------------
CHANGES_1_0_C = {  # name: (a 0.5 line gone at 1.0 or None, a 1.0 line)
    "Apron of Emiran": ("(30-50)% increased Evasion and Energy Shield", "(100-150)% increased Evasion and Energy Shield"),
    "Beetlebite": ("100% increased Thorns damage", "(15-20)% increased Movement Speed"),
    "Forgotten Warden": ("(200-300)%", "(150-200)% increased Evasion and Energy Shield"),
    "Hinekora's Sight": ("+(300-600) to Accuracy Rating", "+(500-1000) to Evasion Rating"),
    "Icetomb": ("Thorns Damage", "+75% to Cold Resistance"),
    "Quatl's Molt": ("+(17-23)%", "+(17-31)% to Chaos Resistance"),
    "Radiant Grief": ("(30-50)% increased Ignite Magnitude", "+(25-35)% to Fire Resistance"),
    "Surefooted Sigil": ("+(5-15) to Dexterity", None),  # (its 1.0 +(10-15) is also its Jade Amulet implicit: counted below)
    "Trampletoe": ("{variant:2}15% increased Movement Speed", "{variant:2}20% increased Movement Speed"),
    "Windscream": ("(10-20)% increased Movement Speed", "Whispers of Doom"),
    "Ab Aeterno": ("(15-30)% increased Movement Speed", "30% increased Movement Speed"),
    "Arakaali's Gift": ("Recover Life equal to (15-20)%", "Recover Life equal to (40-60)%"),
    "Corona of the Red Sun": ("Accuracy Rating", None),
    "Decree of Loyalty": ("(200-300)%", "(100-200)% increased Armour and Energy Shield"),
    "Doryani's Prototype": (None, "-(40-20)% to Lightning Resistance"),
    "Enfolding Dawn": ("+(5-15)%", "+(10-20)% to all Elemental Resistances"),
    "Ezomyte Peak": ("(10-20)% increased Area of Effect", "+(100-160) to Stun Threshold"),
    "Foxshade": ("10% increased Movement Speed", "+(80-120) to Evasion Rating"),
    "Headhunter": ("+(20-40) to Strength", "+(10-20) to Dexterity"),
    "Irongrasp": ("+(20-30) to Strength", "+100 to Strength"),
    "Killjoy": ("+(30-50) to maximum Life", "(70-100)% increased Evasion and Energy Shield"),
    "Meginord's Girdle": ("+(10-15)%", "+(30-45)% to Cold Resistance"),
    "Midnight Braid": ("+(5-10)%", "+(10-15)% to all Elemental Resistances"),
    "Myris Uxor": (chr(10) + "100% increased Culling Strike Threshold", None),  # (its own line; 1.0's Executioner names it)
    "Redemption": ("every (2-3) times", "every (1-2) time"),  # (ITEMS17: the game's own "(1-2) time", PoB overlay 27404403)
    "Runeseeker's Call": ("200% increased effect of Socketed Runes", "100% increased effect of Socketed Runes"),
    "The Brass Dome": ("-(5-1)%", "-(10-5)% to all Maximum Elemental Resistances"),
    "The Sentry": ("Accuracy Rating", "+(20-30)% to Fire Resistance"),
}


@pytest.mark.parametrize("name", sorted(CHANGES_1_0_C))
def test_unowned_rebalances_offer_their_1_0_text_under_1_0_only(name, monkeypatch):
    old, new = CHANGES_1_0_C[name]
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw10 = {r["name"]: r for r in _tool_rows(monkeypatch)}[name]["raw"]
    assert (old is None or old not in raw10) and (new is None or new in raw10)
    monkeypatch.setenv("POE2_RULES", "0.5")
    raw05 = {r["name"]: r for r in _tool_rows(monkeypatch)}[name]["raw"]
    assert (old is None or old in raw05) and (new is None or new not in raw05)


def test_surefooted_sigil_has_two_10_15_dexterity_lines_at_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw10 = {r["name"]: r for r in _tool_rows(monkeypatch)}["Surefooted Sigil"]["raw"]
    assert raw10.count("+(10-15) to Dexterity") == 2  # (the implicit and the 1.0 line, 1.0.0 line 326)


# --- Row 122 batch D: the uniques AUDIT66 / MECHCB1 / RESEARCH101 name, read by the lanes' 1.0 models --------------------
def _resolved(raw: str) -> list[str]:
    """The lines a model reads: tags off, each "(a-b)" roll at its low end."""
    import re
    out = []
    for line in raw.splitlines():
        text = re.sub(r"^(?:\{[^}]*\})*", "", line)
        out.append(re.sub(r"\((-?\d+(?:\.\d+)?)--?\d+(?:\.\d+)?\)", r"\1", text))
    return out


def _raws(monkeypatch, rules: str | None) -> dict[str, str]:
    if rules is None:
        monkeypatch.delenv("POE2_RULES", raising=False)
    else:
        monkeypatch.setenv("POE2_RULES", rules)
    return {r["name"]: r["raw"] for r in _tool_rows(monkeypatch)}


# Each reader's regex, copied from the lane that owns it (their branch, 8 Dec), so a wording drift shows here.
READERS_D = {
    "The Knight-errant": [r"\b(\d+(?:\.\d+)?) Valour (?:for every|per|each) (?:(\d+(?:\.\d+)?) )?met(?:re|er)s? travell?ed",  # mech3-rb valour.VALOUR_GAIN
                          r"\bAlternating every (\d+(?:\.\d+)?) seconds?\b"],  # valour.VALOUR_ALTERNATING
    "Immaculate Adherence": [r"^50% reduced maximum Divinity per Corrupted Item Equipped$"],
    "Zerphi's Serape": [r"^life (?:regeneration|recovery from regeneration) (?:can )?overflows? maximum life$"],  # recovery OVERFLOW_LINES
    "Belly of the Beast": [r"^life (?:recovery|recovered) from flasks can overflow(?: maximum life)?$"],  # recovery OVERFLOW_LINES
    "Olroth's Resolve": [r"^Lose (\d+(?:\.\d+)?)% of (?:your )?Current Runic Ward when (?:its |the )?Effect ends to "
                         r"gain (\d+(?:\.\d+)?)% of that amount as Guard for (\d+(?:\.\d+)?) seconds$"],  # mech3-rb WARD_END_GUARD_10
    "Briskwrap": [r"^Consume a Corpse in your Presence every (\d+(?:\.\d+)?) seconds?$",  # flasks.BRISK_TICK (RECHECK3D: 1.0's order)
                  r"^Gain \+?(\d+(?:\.\d+)?) (Life|Mana) Flask Charges? when you Consume a Corpse$"],  # flasks.BRISK_CHARGES
    "Bristleboar": [r"^Rage grants (\d+(?:\.\d+)?) Life Regenerat(?:ed|ion) per second$"],  # mech3-rb recovery.RAGE_LIFE_REGEN
    "Corona of the Red Sun": [r"^Leech ([\d.]+)% of (\w+) Attack Damage as Life against (\w+) Enemies$",  # mech3-rb bridge parseMod
                              r"^Life Leech recovers based on your Fire damage as well as Physical damage$"],
    "Dustbloom": [r"^Gain (\d+) Fragile Regrowth each second$", r"^Maximum (\d+) Fragile Regrowth$",  # conditions.FRAGILE_*
                  r"^Lose all Fragile Regrowth when Hit$",
                  r"^Recover 10% of maximum Life and Mana per Fragile Regrowth lost over 4 seconds$"],  # (1.0 only)
    "Keeper of the Arc": [r"^Runic Influx: "],
    "The Infinite Pursuit": [r"^15% increased Movement Speed$", r"Hazard Critical Hit Chance$"],
    "Splinter of Lorrata": [r"^Poison inflicted with this weapon is Necrotic$"],  # (ITEMS14: the live, weapon-local line)
    "Byrnabas": [r"^\+1 to Limit of Storm Skills$"],
    "Gloomform": [r"^Enemies in your Presence are Blinded$"],
}
GONE_D = {  # a 0.5 line gone from the 1.0 text
    "The Knight-errant": "Iron Reflexes", "Immaculate Adherence": "20% reduced maximum Divinity",
    "Keeper of the Arc": "Take 40% less Damage from Hits", "Dustbloom": "per second per Fragile Regrowth",
    "The Infinite Pursuit": "while affected by an Ailment", "Olroth's Resolve": "Gain Guard equal to Current Runic Ward",
    "Briskwrap": "increased Flask Life Recovery rate", "Splinter of Lorrata": "Any number of Poisons",
    "Corona of the Red Sun": "Accuracy Rating", "Zerphi's Serape": "reduced Life Regeneration rate",
}


@pytest.mark.parametrize("name", sorted(READERS_D))
def test_the_1_0_text_carries_the_line_each_model_reads(name, monkeypatch):
    import re
    lines10 = models.join_split_lines(_resolved(_raws(monkeypatch, None)[name]))  # (RECHECK3D: two-line 1.0 mods)
    for pattern in READERS_D[name]:
        assert any(re.search(pattern, line, re.I) for line in lines10), (name, pattern)
    if name in GONE_D:
        assert not any(GONE_D[name] in line for line in lines10), name
    lines05 = _resolved(_raws(monkeypatch, "0.5")[name])
    assert not all(any(re.search(p, line, re.I) for line in lines05) for p in READERS_D[name]), name
    if name in GONE_D:
        assert any(GONE_D[name] in line for line in lines05), name


def test_radiant_grief_has_no_implicit_at_1_0(monkeypatch):
    assert "Implicits: 0" in _raws(monkeypatch, None)["Radiant Grief"]
    assert "Implicits: 1" in _raws(monkeypatch, "0.5")["Radiant Grief"]


def test_the_search_offers_the_1_0_text_under_rules10(monkeypatch):
    """(AUDIT66 A66-5) The gear search's unique options (Context.unique_option, the same data.uniques the gear step lists)
    carry the overlay's 1.0 text under rules10, and PoB's 0.5 text under POE2_RULES=0.5."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    def option_raw(name: str) -> str:
        try:
            ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
        except FileNotFoundError:
            pytest.skip("no game-data dump")
        option = ctx.unique_option(name)
        assert option is not None, name
        return option.raw

    monkeypatch.delenv("POE2_RULES", raising=False)
    knight, adherence = option_raw("The Knight-errant"), option_raw("Immaculate Adherence")
    assert "Valour for every metre travelled" in knight and "Iron Reflexes" not in knight
    assert "50% reduced maximum Divinity per Corrupted Item Equipped" in adherence
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "Iron Reflexes" in option_raw("The Knight-errant")
    assert "20% reduced maximum Divinity per Corrupted Item Equipped" in option_raw("Immaculate Adherence")


# --- New 1.0 uniques with a poe2db 1.0 card (1.0.0 lines 142-188) ------------------------------------------------------
NEW_WITH_TEXT = {"Elysium", "Hand of Weeping Black", "Kaom's Roots", "Siegebreaker", "The Leviathan", "The Wanderer",
                 "Winter's Bite", "Redbeak"}


def test_new_1_0_uniques_are_offered_under_1_0_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = {r["name"]: r for r in tool_uniques_for_rules()}
    assert NEW_WITH_TEXT <= set(rows)
    for name in NEW_WITH_TEXT:
        assert rows[name]["only_1_0"] and rows[name]["raw"].startswith(f"{name}\n{rows[name]['base']}\n")
        # (ITEMS3, 11 Dec: refreshed from THE USER's uniques page data, live listings / the 1.0 card, first; the old
        # provisional poe2db source line dropped)
        assert "uniques-1-0.json" in rows[name]["sources"][0] and "ITEMS3" in rows[name]["sources"][1]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not NEW_WITH_TEXT & {r["name"] for r in tool_uniques_for_rules()}


def test_new_1_0_uniques_have_bases_pob_knows():
    from builder.data import GameData

    try:
        data = GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    bases = {b["name"]: b["type"] for b in data.bases}
    # (ITEMS25, TRAIN185B: Echo of Kalandra's 'Primordial Blade' is a 1.0-only base: PoB holds it only with the 1.0
    # overlay, the data an only_1_0 unique is offered under; the search skips a unique whose base the loaded data lacks)
    import re

    from builder.pob import data10

    overlay = data10.overlay_dir()
    if overlay is not None:
        for path in sorted((overlay / "Data" / "Bases").glob("*.lua")):
            for name, kind in re.findall(r'itemBases\["([^"]+)"\] = \{\s*type = "([^"]+)"', path.read_text(encoding="utf-8")):
                bases.setdefault(name, kind)
    for row in (r for r in tool_uniques() if r.get("only_1_0")):
        assert row["base"] in bases and bases[row["base"]] == row["type"], row["name"]


# --- The ledger's own match texts take the 1.0 "Target" wording (1.0.0 line 587) ---------------------------------------
def test_every_ledger_text_match_naming_an_enemy_also_takes_target():
    """REL1 sweeps the code's regexes; the ledger's match texts are COV-A's (scratch/cov75/target_sweep.py, idempotent).
    Stat-id matches ("_enemies") are left alone; non-capturing groups only, so the replace lines' {n} keep numbering."""
    import re
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parents[1] / "ledger" / "entries"
    # (MECHR35) an entry may say `enemy_only: <why, with its evidence>` where its match is PoB's own "enemy" wording
    # AND the game text keeps "Enemy": a "target" form there would mark lines read that nothing reads
    exempt = set()
    for path in sorted(root.glob("*.yaml")):
        for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            for item in doc if isinstance(doc, list) else [doc]:
                if isinstance(item, dict) and item.get("match") and len(str(item.get("enemy_only") or "")) > 40:
                    exempt.add(str(item["match"]))
    texts = _game_10_texts()
    bare = []
    for path in sorted(root.glob("*.yaml")):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*match:\s*(.*)$", line)
            if not m:
                continue
            try:
                pattern = str(yaml.safe_load(m[1]))
                if pattern in exempt or _the_game_keeps_enemy(pattern, texts):
                    continue
            except yaml.YAMLError:  # (a match written over several lines: checked as text, as before)
                pass
            for w in re.finditer(r"\b(enem(?:y|ies))\b", m[1], re.I):
                # (MECHR54) either order of the alternation takes both words: "(?:targets|enemies)" too
                if not (re.match(r"\|targets?\b", m[1][w.end():], re.I)
                        or re.search(r"\btargets?\|$", m[1][:w.start()], re.I)):
                    bare.append(f"{path.name}: {m[1][:80]}")
    assert not bare, bare[:5]


def _game_10_texts() -> set[str]:
    """(MECHR54; main's cov75 failure, POE2T34340 / 34328) the 1.0 game's own texts, from the PoB 1.0 overlay named in
    data/pob-data-1_0/current.txt: its stat descriptions, Mod*.lua and Uniques (placeholders read as 1, line breaks as
    spaces, a mod's two quoted halves joined). Empty without the overlay: then only `enemy_only` exempts a match."""
    import re
    from pathlib import Path

    base = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"
    try:
        data = base / (base / "current.txt").read_text(encoding="utf-8").strip() / "Data"
    except OSError:
        return set()
    quoted = re.compile(r'"((?:[^"\\]|\\.)*)"')
    texts: set[str] = set()
    for f in [data / "StatDescriptions" / "stat_descriptions.lua", *data.glob("Mod*.lua"), *data.glob("Uniques/*.lua")]:
        if not f.is_file():
            continue
        body = f.read_text(encoding="utf-8", errors="replace")
        for s in quoted.findall(body):
            s = re.sub(r"\{\d+(?::[^}]*)?\}|#", "1", s).replace("\\n", " ")
            texts.add(re.sub(r"^(\{[^}]*\})+", "", s).strip())
        for a, b in re.findall(r'"((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)"', body):
            texts.add((a + " " + b).strip())
    return texts


def _the_game_keeps_enemy(pattern: str, texts: set[str]) -> bool:
    """(MECHR54) a match the 1.0 game's own text needs as written: it reads at least one 1.0 line, and its "target" form
    reads no 1.0 line it misses. 1.0.0 line 587 renamed only some "enemy" lines: 'Generate Glory when Hit by an Enemy',
    'Recover Mana when you Kill an Enemy with a Critical Hit' and the like keep the word in the 1.0 files. The automatic
    form of MECHR35's `enemy_only` note, for the 1.0 item entries copied from the 1.0 export."""
    import re

    if not texts:
        return False
    try:
        own = re.compile(pattern)
        swapped = re.compile(re.sub(r"\b[Ee]nem(y|ies)\b", lambda x: "target" if x[1] == "y" else "targets", pattern))
    except re.error:
        return False
    read = {x for x in texts if own.search(x)}
    return bool(read) and not any(swapped.search(x) for x in texts - read)


@pytest.mark.parametrize("old, new", [
    ("Projectiles Pierce all Ignited enemies", "Projectiles Pierce all Ignited targets"),
    ("Recover 3% of maximum Life on Killing a Poisoned Enemy", "Recover 3% of maximum Life on Killing a Poisoned Target"),
])
def test_both_wordings_meet_the_same_entry(old, new):
    from builder.ledger import translate

    a, b = translate(old), translate(new)
    assert a is not None and b is not None and a[0].id == b[0].id and a[1] == b[1]


# --- Fox Idol's own Bonded line (1.0.0 line 1427) ---------------------------------------------------------------------
@pytest.fixture(scope="module")
def game():
    from builder.data import GameData

    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")


FOX_BODY = """Rarity: RARE
Optimizer Body Armour
Austere Garb
Item Level: 82
Sockets: S S
Rune: Fox Idol
Rune: Rabbit Idol
Implicits: 3
{enchant}{rune}Idols socketed in this item gain the benefits of their Bonded modifiers
{enchant}{rune}Bonded: +5% to Quality of all Skills
+44% to Cold Resistance"""


def _fox(game, build_unlocked):
    from builder.report import bonded

    base = bonded.base_of(FOX_BODY, game)
    return {e["name"]: e for e in bonded.rune_effects(["Fox Idol", "Rabbit Idol"], base, build_unlocked=build_unlocked)}


def test_fox_idols_own_bonded_line_counts_no_more_at_1_0(game, monkeypatch):
    from builder.report import bonded

    monkeypatch.delenv("POE2_RULES", raising=False)
    fx = _fox(game, False)
    assert fx["Fox Idol"]["bonded"] and not any(b["active"] for b in fx["Fox Idol"]["bonded"])
    assert fx["Rabbit Idol"]["bonded"] and all(b["active"] for b in fx["Rabbit Idol"]["bonded"])  # (other Idols still)
    marked = bonded.mark_text(FOX_BODY, bonded.base_of(FOX_BODY, game), False)
    assert "{enchant}{rune}Bonded: +5% to Quality of all Skills" + bonded.FOX_OWN_INACTIVE in marked.splitlines()
    assert bonded.mark_text(marked, bonded.base_of(FOX_BODY, game), False) == marked  # (marking twice: no change)
    # Wisdom of the Maji unlocks every Bonded line, the Fox Idol's own too (MEDIUM)
    assert all(b["active"] for b in _fox(game, True)["Fox Idol"]["bonded"])


def test_fox_idols_own_bonded_line_counts_under_the_0_5_rules(game, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert all(b["active"] for b in _fox(game, False)["Fox Idol"]["bonded"])


def test_the_bridge_marks_the_fox_idols_own_line_under_1_0_only():
    from pathlib import Path

    lua = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    body = lua.split("function bridge.installFoxIdolOwnBonded()", 1)[1].split("\nend", 1)[0]
    assert "bridge.cov75Rules10()" in body and "not canUseBonded" in body and "os.getenv" not in body
    rules = lua.split("function bridge.cov75Rules10()", 1)[1].split(chr(10) + "end", 1)[0]  # (AUDIT67 A67-30: ITEMS1's flag first)
    # (TRAIN 171: r10-rel is on the train, so the pass-through calls REL1's one accessor, which reads BRIDGE_RULES10
    # first, else POE2_RULES; the fallback reads are gone, as this pass-through's comment planned)
    assert "return rules10_on()" in rules and "os.getenv" not in rules
    assert '"Fox Idol"' in body and '"to quality of all skills"' in body and 'augmentType = "IdolFoxOwn"' in body
    assert "bridge.installFoxIdolOwnBonded()  -- (COV75" in lua


# --- AUDIT67 A67-17: the Fox Idol's own line under Wisdom of the Maji, a row -------------------------------------------
FOX_WISDOM_BODY = chr(10).join(["Austere Garb", "Sockets: S S", "Rune: Fox Idol", "Rune: Rabbit Idol"])


def test_fox_idol_under_wisdom_gets_a_row_at_1_0_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = models.fox_idol_wisdom_row(FOX_WISDOM_BODY, {"Wisdom of the Maji", "Life"})
    assert len(rows) == 1 and "row" in rows[0]["label"] and "-5% Quality of all Skills" in rows[0]["value"]
    assert models.fox_idol_wisdom_row(FOX_WISDOM_BODY, {"Life"}) == []  # (no Wisdom: the headline already has it off)
    assert models.fox_idol_wisdom_row("Austere Garb Rune: Rabbit Idol", {"Wisdom of the Maji"}) == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.fox_idol_wisdom_row(FOX_WISDOM_BODY, {"Wisdom of the Maji"}) == []


# --- Coverage under the rules in force: GEM77's 1.0 gone gems, Blueflame's mod obtainable at 1.0 -----------------------
def test_coverage_reads_gem77s_1_0_gone_gems_under_rules10(monkeypatch):
    from builder.ledger import coverage
    from builder.search import context

    monkeypatch.setattr(context, "GONE_GEMS_10", {"Syzygy": "can no longer be obtained in 1.0 (line 1357)",
                                                  "Volatility": "deleted at login in 1.0 (lines 1371 and 555)"},
                        raising=False)
    monkeypatch.delenv("POE2_RULES", raising=False)
    gone = coverage.gone_gems()
    assert "Syzygy" in gone and "Volatility" in gone
    monkeypatch.setenv("POE2_RULES", "0.5")
    gone = coverage.gone_gems()
    assert "Syzygy" not in gone and "Volatility" not in gone


def test_blueflames_mod_is_obtainable_at_1_0_only(monkeypatch):
    from builder.ledger import coverage

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert "ColdDamageIgnitesUnique__1" not in coverage.not_obtainable()
    assert "UniqueReflectCurses1" in coverage.not_obtainable()
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "ColdDamageIgnitesUnique__1" in coverage.not_obtainable()


# --- AUDIT67 A67-26: Idle Hands, Nightscale and Powertread are ITEMS1's rows (265, 291, 308) ----------------------------
def test_items1s_three_uniques_have_no_overlay_here():
    names = {r["name"] for r in tool_uniques()}
    assert not names & {"Idle Hands", "Nightscale", "Powertread"}


def test_the_adorned_rolls_13_127_at_1_0(monkeypatch):
    assert "(13-127)% increased Effect of Jewel Socket Passive Skills" in _raws(monkeypatch, None)["The Adorned"]
    assert "(0-150)% increased Effect" in _raws(monkeypatch, "0.5")["The Adorned"]


def test_batch_e_rebalances_carry_their_1_0_lines(monkeypatch):
    raws = _raws(monkeypatch, None)
    assert "100% increased Block chance while Sprinting" in raws["Legionstride"]
    assert "+3 to Maximum Power Charges" in raws["Redflare Conduit"]
    assert "(40-50)% increased Pin Buildup" in raws["The Unborn Lich"]
    assert "chance to inflict Bleeding on Hit" not in raws["The Unborn Lich"]
    old = _raws(monkeypatch, "0.5")
    assert "while Sprinting" not in old["Legionstride"] and "chance to inflict Bleeding on Hit" in old["The Unborn Lich"]


# --- A67-19 (the manager's 22:27 decision): Rune Gear and Miracle Apparatus adopted into builder/preview/uniques.json ---
def test_the_two_trap_uniques_are_offered_under_the_1_0_preview_only():
    from builder import preview
    from builder.data import GameData

    rows = {r["name"]: r for r in preview.unique_rows()}
    assert {"Rune Gear", "Miracle Apparatus"} <= set(rows)
    assert not rows["Rune Gear"].get("changed") and not rows["Miracle Apparatus"].get("changed")
    # (R101-33) the 7-10 Fire is the Brazier Trap base's own damage, not a line
    assert "Fire Damage" not in rows["Miracle Apparatus"]["raw"]
    assert "Adds 18 to 35 Physical Damage" in rows["Miracle Apparatus"]["raw"]
    try:
        plain = {u["name"] for u in GameData().uniques}
        data = preview.add_uniques(GameData())
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    assert not plain & {"Rune Gear", "Miracle Apparatus"}  # (0.5 / switch off: not there)
    names = [u["name"] for u in data.uniques]
    assert names.count("Rune Gear") == 1 and names.count("Miracle Apparatus") == 1  # (one copy, with the switch on)


# --- MECHAB1's FOR COV75 (the manager 8 Dec 23:05): each 1.0 line against mecha2.py's regex (r10-mecha2, copied) ------
MECHAB1_READERS = {
    "Radiant Grief": [r"Increases and Reductions to Light Radius also apply to Ignite Magnitude",  # LIGHT_RADIUS_IGNITE_LINE
                      r"Grants Skill: Level (\d+) Radiance\b"],  # RADIANCE_LINE
    "Myris Uxor": [r"\b(?:grants?|you have)(?: the)? Executioner\b"],  # EXECUTIONER_LINE
    "The Sentry": [r"Ignites (?:you inflict )?deal Damage (\d+)% faster per Ignite you\s+have inflicted Recently, "
                   r"up to (?:a maximum of )?(\d+)%"],  # (RECHECK3D: the 1.0 text, two lines joined)
    "Birth of Fury": [r"Grants Skill: Level (\d+) Flamewalker\b"],  # FLAMEWALKER_SKILL_LINE
    "Thunderstep": [r"Skills which leap into the air Trigger Thunderous Impact when you land"],  # THUNDEROUS_IMPACT_LINE
    "Empire's Grasp": [r"(?:Inflict|grants?) Sundered Armour (?:when you|on) Knock(?:ing)? ?Back"],  # KNOCKBACK_SUNDER_LINE
}


@pytest.mark.parametrize("name", sorted(MECHAB1_READERS))
def test_mechab1s_lines_are_in_the_1_0_text_only(name, monkeypatch):
    import re
    lines10, lines05 = _resolved(_raws(monkeypatch, None)[name]), _resolved(_raws(monkeypatch, "0.5")[name])
    lines10, lines05 = models.join_split_lines(lines10), models.join_split_lines(lines05)  # (RECHECK3D)
    for pattern in MECHAB1_READERS[name]:
        assert any(re.search(pattern, line, re.I) for line in lines10), (name, pattern)
        assert not any(re.search(pattern, line, re.I) for line in lines05), (name, pattern)


def test_the_1_0_texts_drop_what_mechab1_names(monkeypatch):
    raws = _raws(monkeypatch, None)
    assert "Ignited as though dealt" not in raws["Radiant Grief"] and "+(30-50) to maximum Life" in raws["Radiant Grief"]
    assert "Drop Ignited Ground while moving" not in raws["Birth of Fury"]
    assert next(l for l in raws["Myris Uxor"].splitlines() if "Executioner" in l) == "You have Executioner"  # (RECHECK3D: Mods UniqueHasExecutioner1)
    assert "(80-100)% increased Evasion Rating" in raws["Thunderstep"]


def test_thunderstep_is_offered_again_under_1_0_only(monkeypatch):
    """AUDIT67 A67-35 (the manager 09 Dec 00:04): ITEMS1's return (r10-items context.gone_unique / BACK_IN_10: offered
    when its text holds "Thunderous Impact") is the one kept; COV75's copy is dropped. The 1.0 text carries ITEMS1's
    word and the 0.5 text doesn't; on cov until the train merges r10-items, ITEMS1's function isn't here (skipped)."""
    from builder.search import context

    raw10, raw05 = _raws(monkeypatch, None)["Thunderstep"], _raws(monkeypatch, "0.5")["Thunderstep"]
    assert "Thunderous Impact" in raw10 and "Thunderous Impact" not in raw05
    assert not hasattr(context, "RETURNED_UNIQUES_10") and not hasattr(context, "gone_uniques")  # (one copy, ITEMS1's)
    if not hasattr(context, "gone_unique"):
        pytest.skip("ITEMS1's gone_unique arrives with the r10-items merge")
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert not context.gone_unique("Thunderstep", raw10) and context.gone_unique("Forbidden Gaze", None)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert context.gone_unique("Thunderstep", raw05)


# --- THE USER's rule (8 Dec; the manager 09 Dec 00:04): item-granted skills roll up to 20; the level-20 roll modelled ---
ROLLS_TO_20 = {"Radiant Grief": "Radiance", "Birth of Fury": "Flamewalker", "Thunderstep": "Thunderous Impact",
               "Quatl's Molt": "Serpent Bearer", "Elysium": "Siege of Sands", "Beetlebite": "Beetle Swarm"}
PREVIEW_ROLLS = {"Windripper": "Perfect Squall", "Blueflame Bracers": "Frostflame", "Riptide": "Tasalio's Charge",
                 "Oro's Sacrifice": "Infernal Step", "Agnar": "Fangs of Agnar", "Ashcaller": "Burning Effigy"}


def _modelled_level(name: str, raw: str, skill: str) -> int:
    from builder.search import granted_rolls, models

    text = granted_rolls.with_level(raw, granted_rolls.assumed_level(name))  # (what Context's item options load)
    return next(models.granted_level(m)[0] for m in models.GRANTED_RANGE.finditer(text) if m.group(4) == skill)


@pytest.mark.parametrize("name", sorted(ROLLS_TO_20))
def test_overlay_grants_roll_1_20_and_model_level_20_at_1_0(name, monkeypatch):
    raw = _raws(monkeypatch, None)[name]
    assert f"Grants Skill: Level (1-20) {ROLLS_TO_20[name]}" in raw and "Level 19" not in raw
    assert _modelled_level(name, raw, ROLLS_TO_20[name]) == 20
    monkeypatch.setenv("POE2_RULES", "0.5")
    from builder.search import granted_rolls

    assert granted_rolls.assumed_level(name) == granted_rolls.TOP_LEVEL == 20  # (0.5 too since 09 Dec 00:16)


@pytest.mark.parametrize("name", sorted(PREVIEW_ROLLS))
def test_preview_grants_roll_1_20_and_model_level_20(name, monkeypatch):
    import json
    from pathlib import Path

    monkeypatch.delenv("POE2_RULES", raising=False)
    path = Path(__file__).resolve().parents[1] / "builder" / "preview" / "uniques.json"
    raw = next(u["raw"] for u in json.loads(path.read_text(encoding="utf8"))["uniques"] if u["name"] == name)
    assert f"Grants Skill: Level (1-20) {PREVIEW_ROLLS[name]}" in raw
    assert _modelled_level(name, raw, PREVIEW_ROLLS[name]) == 20


def test_no_fixed_level_19_grant_left_in_cov75s_1_0_texts(monkeypatch):
    import re
    from pathlib import Path

    for rel in (("builder", "data", "tool_uniques.json"), ("builder", "preview", "uniques.json")):
        text = Path(__file__).resolve().parents[1].joinpath(*rel).read_text(encoding="utf8")
        assert not re.search(r"Grants Skill: Level 19 ", text), rel


def test_the_guide_names_the_level_20_roll(monkeypatch):
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    raw = _raws(monkeypatch, None)["Radiant Grief"]
    from builder.search import granted_rolls

    notes = models.granted_level_notes([("Radiant Grief", granted_rolls.with_level(raw, 20), "endgame")])
    assert notes and notes[0]["value"] == 20 and "roll up to level 20" in notes[0]["basis"]


# --- AUDIT66 A66-33's lines and MECH147's line 381 note (the manager 8 Dec 23:16): each reader's regex, copied -----------
A66_33_READERS = {
    # (RECHECK1: the 1.0 export's wording, Mods UniqueGenerateGloryIfLifeFlaskUsed1 / ...RageOnLifeFlaskEnded...)
    "Meginord's Girdle": [r"^skills which require glory generate (\d+(?:\.\d+)?) glory every (?:(\d+(?:\.\d+)?) )?seconds? if you have used a life flask recently$",  # r10-mechc2 GLORY_IF_LIFE_FLASK_RECENTLY
                          r"\bwhen (?:an?|any) (life |mana )?flask(?:'s)?(?: effect)? ends\b",  # r10-mechc2 FLASK_ENDS
                          r"\bif you have at least (\d+) (Strength|Dexterity|Intelligence)\b"],  # r10-mechc2 ATTRIBUTE_AT_LEAST
    "Hinekora's Sight": [r"^Inevitable Attack Critical (?:Hits|Strikes)$"],  # r10-mechb3 INEVITABLE_ATTACK_CRITS
    "Doedre's Tenure": [r"^(?:(Spells|Attacks|Skills) have )?\+(\d+(?:\.\d+)?) seconds? to (Total|Added) (Cast|Attack) Time$"],  # r10-mechb2 ITEM_USE_TIME
    "Quatl's Molt": [r"^Grants Skill: Level (\d+) Serpent Bearer$"],
    "Midnight Braid": [r"^Gain Arcane Surge when you use a Mana Flask$"],  # (RECHECK1: Mods UniqueArcaneSurgeOnManaFlask1)
    "Blackflame": [r"^Withered you inflict also increases Fire Hit Damage Taken$"],  # (RECHECK1: the 1.0 Mods wording)
}


@pytest.mark.parametrize("name", sorted(A66_33_READERS))
def test_a66_33s_lines_are_in_the_1_0_text_only(name, monkeypatch):
    import re
    lines10, lines05 = _resolved(_raws(monkeypatch, None)[name]), _resolved(_raws(monkeypatch, "0.5")[name])
    for pattern in A66_33_READERS[name]:
        assert any(re.search(pattern, line, re.I) for line in lines10), (name, pattern)
        assert not any(re.search(pattern, line, re.I) for line in lines05), (name, pattern)


def test_a66_33s_1_0_texts_drop_the_old_lines(monkeypatch):
    import re
    raws = _raws(monkeypatch, None)
    assert "Future-Past" not in raws["Hinekora's Sight"]
    assert "reduced Cast Speed" not in raws["Doedre's Tenure"]
    assert "increases Fire Damage taken" not in raws["Blackflame"]
    ledger = r"^Withered you inflict also increase[sd] Fire (?:Hit )?Damage taken(?: from Hits)?$"  # (uniques-batch8's match)
    assert any(re.search(ledger, line, re.I) for line in _resolved(raws["Blackflame"]))


# --- Killjoy (the manager 8 Dec 23:24): ONE entry, COV75's, holds both 1.0 lines 442 and 443 --------------------------
@pytest.mark.parametrize("line", ["Gain 25 Life per enemy killed",  # line 442 (ITEMS1's string, low end)
                                  "70% increased Evasion and Energy Shield", "+60 to maximum Life"])  # line 443
def test_killjoys_two_1_0_lines_in_the_one_entry(line, monkeypatch):
    assert line in _resolved(_raws(monkeypatch, None)["Killjoy"])
    assert line not in _resolved(_raws(monkeypatch, "0.5")["Killjoy"])


def test_killjoy_has_one_overlay_entry():
    from pathlib import Path
    text = Path(__file__).resolve().parents[1].joinpath("builder", "data", "tool_uniques.json").read_text(encoding="utf8")
    assert text.count('"name": "Killjoy"') == 1
    assert "Gain (25-35) Life per enemy killed" in text  # (ITEMS1's exact string, so its reader and test still match)


def test_beetlebites_1_0_text_keeps_mech148s_aggravate_line(monkeypatch):
    """MECH148 (131324497, the manager 8 Dec 23:28): its reader models.BEETLEBITE works from the item text."""
    from builder.search import models

    assert any(models.BEETLEBITE.match(line) for line in _resolved(_raws(monkeypatch, None)["Beetlebite"]))
