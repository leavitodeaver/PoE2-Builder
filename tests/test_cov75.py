"""COV75 (R10, the pre-1.0 mechanics push): unique items' 1.0 lines and the ledger's 0.5 / 1.0 wording. Pure (no PoB)."""
from __future__ import annotations

import pytest

from builder.data import tool_uniques, tool_uniques_for_rules
from builder.search import conditions, models

NEB_10_LINE = "Attacks consume an Endurance Charge to gain 150% of Damage as extra Chaos Damage"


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
    assert models.NEBULOCH_CHAOS_10.match(NEB_10_LINE)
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
    assert entry.id == "uniques-blackflame-withered-fire-taken"
    assert out == ["Enemies take 5% increased Elemental Damage from your Hits for each Withered you have inflicted on them"]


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
    "Nightscale": ("Cannot Regenerate Mana if you haven't dealt a Critical Hit Recently", "(30-40)% increased Critical Hit Chance"),
    "Powertread": ("12% increased Critical Damage Bonus per Power Charge", None),
    "Idle Hands": ("25% increased Attack Speed while on Full Mana", "12% increased Skill Speed while on Full Mana"),
    "Carnage Heart": ("(25-50)% increased Damage while Leeching", "50% increased Damage while Leeching"),
}


@pytest.mark.parametrize("name", sorted(CUTS_1_0))
def test_reworked_uniques_offer_their_1_0_cuts_under_1_0_only(name, monkeypatch):
    old, new = CUTS_1_0[name]
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw10 = {r["name"]: r for r in tool_uniques_for_rules()}[name]["raw"]
    assert old not in raw10 and (new is None or new in raw10)
    monkeypatch.setenv("POE2_RULES", "0.5")
    raw05 = {r["name"]: r for r in tool_uniques_for_rules()}[name]["raw"]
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
    raw10 = {r["name"]: r for r in tool_uniques_for_rules()}[name]["raw"]
    assert (old is None or old not in raw10) and new in raw10
    monkeypatch.setenv("POE2_RULES", "0.5")
    raw05 = {r["name"]: r for r in tool_uniques_for_rules()}[name]["raw"]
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
    "Myris Uxor": ("Culling Strike Threshold", None),
    "Redemption": ("every (2-3) times", "every (1-2) times"),
    "Runeseeker's Call": ("200% increased effect of Socketed Runes", "100% increased effect of Socketed Runes"),
    "The Brass Dome": ("-(5-1)%", "-(10-5)% to all Maximum Elemental Resistances"),
    "The Sentry": ("Accuracy Rating", "+(20-30)% to Fire Resistance"),
}


@pytest.mark.parametrize("name", sorted(CHANGES_1_0_C))
def test_unowned_rebalances_offer_their_1_0_text_under_1_0_only(name, monkeypatch):
    old, new = CHANGES_1_0_C[name]
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw10 = {r["name"]: r for r in tool_uniques_for_rules()}[name]["raw"]
    assert (old is None or old not in raw10) and (new is None or new in raw10)
    monkeypatch.setenv("POE2_RULES", "0.5")
    raw05 = {r["name"]: r for r in tool_uniques_for_rules()}[name]["raw"]
    assert (old is None or old in raw05) and (new is None or new not in raw05)


def test_surefooted_sigil_has_two_10_15_dexterity_lines_at_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw10 = {r["name"]: r for r in tool_uniques_for_rules()}["Surefooted Sigil"]["raw"]
    assert raw10.count("+(10-15) to Dexterity") == 2  # (the implicit and the 1.0 line, 1.0.0 line 326)


# --- New 1.0 uniques with a poe2db 1.0 card (1.0.0 lines 142-188) ------------------------------------------------------
NEW_WITH_TEXT = {"Elysium", "Hand of Weeping Black", "Kaom's Roots", "Siegebreaker", "The Leviathan", "The Wanderer",
                 "Winter's Bite", "Redbeak"}


def test_new_1_0_uniques_are_offered_under_1_0_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = {r["name"]: r for r in tool_uniques_for_rules()}
    assert NEW_WITH_TEXT <= set(rows)
    for name in NEW_WITH_TEXT:
        assert rows[name]["only_1_0"] and rows[name]["raw"].startswith(f"{name}\n{rows[name]['base']}\n")
        assert "poe2db" in rows[name]["sources"][0] and "PROVISIONAL" in rows[name]["sources"][1]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not NEW_WITH_TEXT & {r["name"] for r in tool_uniques_for_rules()}


def test_new_1_0_uniques_have_bases_pob_knows():
    from builder.data import GameData

    try:
        data = GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    bases = {b["name"]: b for b in data.bases}
    for row in (r for r in tool_uniques() if r.get("only_1_0")):
        assert row["base"] in bases and bases[row["base"]]["type"] == row["type"], row["name"]


# --- The ledger's own match texts take the 1.0 "Target" wording (1.0.0 line 587) ---------------------------------------
def test_every_ledger_text_match_naming_an_enemy_also_takes_target():
    """REL1 sweeps the code's regexes; the ledger's match texts are COV-A's (scratch/cov75/target_sweep.py, idempotent).
    Stat-id matches ("_enemies") are left alone; non-capturing groups only, so the replace lines' {n} keep numbering."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "ledger" / "entries"
    bare = []
    for path in sorted(root.glob("*.yaml")):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*match:\s*(.*)$", line)
            if not m:
                continue
            for w in re.finditer(r"\b(enem(?:y|ies))\b", m[1], re.I):
                if not re.match(r"\|targets?\b", m[1][w.end():], re.I):
                    bare.append(f"{path.name}: {m[1][:80]}")
    assert not bare, bare[:5]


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
    assert 'os.getenv("POE2_RULES") ~= "0.5"' in body and "not canUseBonded" in body
    assert '"Fox Idol"' in body and '"to quality of all skills"' in body and 'augmentType = "IdolFoxOwn"' in body
    assert "bridge.installFoxIdolOwnBonded()  -- (COV75" in lua
