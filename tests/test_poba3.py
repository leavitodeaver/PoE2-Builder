"""POBA3 (pob-audit): an item's "N% chance to gain Onslaught for N seconds on Hit" no longer switches PoB's
"while you have Onslaught" lines on at 100% (probes POE2T18200-18202: Spark + "50% increased Damage while you have
Onslaught" + the 10% line, 132.7 -> 88.4 DPS, buffOnslaught off); our onslaught_uptime decides the buff instead."""
import re
from pathlib import Path

BRIDGE = Path(__file__).resolve().parent.parent / "engine" / "bridge.lua"


def test_onslaught_hit_flag_drop_installed():
    text = BRIDGE.read_text(encoding="utf-8")
    body = text[text.index("function bridge.installOnslaughtHitFlagDrop()"):]
    body = body[:body.index("\nend\n")]
    assert 'mod.name == "Condition:Onslaught"' in body and "mod.flags == ModFlag.Hit" in body and "not mod[1]" in body
    assert "\tbridge.installOnslaughtHitFlagDrop()" in text  # called with the other item installs


def test_bridge_adds_no_top_level_local():
    # engine/bridge.lua is at Lua's 200-local limit (R10_COMMON): the fix is a bridge.* field
    text = BRIDGE.read_text(encoding="utf-8")
    assert len(re.findall(r"^local\b", text, re.M)) == 189  # (main 519eca693 had 190; COV82 0373cf5a4 added GAIN_NAME: 191, TRAIN 175; META2 cb04deb9d moved one into a do-block: 190, TRAIN181; missing-4 took POB_CULL out: 189, TRAIN194)


def test_our_uptime_reads_the_line():
    from builder.search.conditions import onslaught_uptime

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "enemySkillTime": 0.7, "EvadeChance": 100,
             "_main_types": {"Attack"}}
    up = onslaught_uptime(["10% chance to gain Onslaught for 4 seconds on Hit"], stats)
    assert "57%" in up[1]  # 1 - 0.9^(2 hits/s x 4 s): the line counts at its share, not at 100%


def test_leadership_armour_rune_is_damage_taken_not_dealt():
    """POBA3B: Greater Rune of Leadership's armour line "Minions take 10% of Physical Damage as Lightning Damage" (game
    stat minion_physical_hit_and_dot_damage_%_taken_as_lightning) is switched off and replaced by a damage-TAKEN stand-in;
    PoB read it as the minions gaining 10% as extra lightning (probe POE2T18203: Skeletal Warrior 37.42 -> 45.04 DPS with
    the raw rune, 37.42 with the fix). The weapon line (a real gain) is left alone."""
    from builder.ledger import wrong
    from builder.search.rares import with_runes

    entry, line = wrong("Minions take 10% of Physical Damage as Lightning Damage")
    assert entry.id == "pob-audit-3-minions-take-physical-as-lightning"
    assert line == "Minions have 10% of Physical Damage taken as Lightning Damage"
    body = with_runes("Rarity: Normal\nAbyssal Cuirass\nSockets: S\n", ["Greater Rune of Leadership"])
    assert "{rune}{disabled}Minions take 10% of Physical Damage as Lightning Damage" in body
    assert "{custom}Minions have 10% of Physical Damage taken as Lightning Damage" in body
    staff = with_runes("Rarity: Normal\nAshen Staff\nSockets: S\n", ["Greater Rune of Leadership"])
    assert "{disabled}" not in staff and "{custom}" not in staff
    assert wrong("Minions gain 10% of their Physical Damage as Extra Lightning Damage") is None


def test_mark_skill_effect_reaches_marks():
    """POBA3B: "N% increased Effect of your Mark Skills" (mark_effect_+%) parses in PoB to LocalEffect, which only a flask
    or charm reads, so a Mark got nothing (an UNDERCOUNT). It is replaced by CurseEffect INC on Mark skills, PoB's own
    map of the gem stat (probes POE2T18204 / 18205: Sniper's Mark crit multiplier 2.77 -> 2.92 with a 20% line), on
    items (corrected_item) and on the tree (wrong_tree_lines)."""
    from builder.ledger import wrong
    from builder.ledger.items import corrected_item
    from builder.search.passive_models import wrong_tree_lines

    assert wrong("20% increased Effect of your Mark Skills")[1] == "20% increased Curse Effect of Mark Skills"
    assert wrong("8% reduced Effect of your Mark Skills")[1] == "8% reduced Curse Effect of Mark Skills"
    ring = corrected_item("Rarity: Rare\nX\nIron Ring\nImplicits: 0\n(10-20)% increased Effect of your Mark Skills")
    assert ring.splitlines()[-1] == "(10-20)% increased Curse Effect of Mark Skills"
    tree = wrong_tree_lines([{"id": 1, "stats": ["12% increased Effect of your Mark Skills"]}])
    assert tree == [{"id": 1, "entry": "pob-audit-3-mark-skill-effect",
                     "lines": ["12% increased Curse Effect of Mark Skills"],
                     "drop": "12% increased Effect of your Mark Skills"}]


def test_empowered_increase_condition_dropped():
    """POBA3B: "Empowered Attacks deal N% increased Damage" counted 0 (EmpoweredIncrease under Condition:Empowered, which
    nothing in our runs sets); PoB scales it by the Empowered uptime itself (CalcOffence 3747-3757). The bridge's parse
    wrapper drops only that condition from EmpoweredIncrease mods (probes POE2T18206 / 18207: Rolling Slam + Infernal
    Cry 38% uptime + a 50% line, 1.354 -> 1.539 DPS; no Empowered source: unchanged)."""
    text = BRIDGE.read_text(encoding="utf-8")
    at = text.index("(POBA3B, probes POE2T18206 / 18207; an UNDERCOUNT)")
    body = text[at:text.index("\nend\n", at)]
    assert 'mod.name == "EmpoweredIncrease"' in body
    assert 'mod[i].type == "Condition" and mod[i].var == "Empowered"' in body and "table.remove(mod, i)" in body
    assert "modLib.parseMod = function(line, ...)" in body and body.count("\ndo\n") == 1


def test_minion_hit_recently_reads_you():
    """POBA3B: "Minions deal N% increased Damage if you've Hit Recently" (minion_damage_+%_if_enemy_hit_recently) was
    read on the minion, whose own hits set Hit Recently, so a summoner who never hits had it whole (probe POE2T18208:
    Skeletal Warrior 37.42 -> 49.76 DPS). The bridge re-points the inner condition to the minion's owner (POE2T18209:
    37.42 without your Hit Recently, 49.76 with it)."""
    text = BRIDGE.read_text(encoding="utf-8")
    at = text.index("(POBA3B, probes POE2T18208 / 18209; an OVERCOUNT)")
    body = text[at:text.index("\nend\n", at)]
    assert "if you've hit recently$" in body and 'mod.name == "MinionModifier"' in body
    assert 'tag.var == "HitRecently" and not tag.actor' in body
    assert 'tag.type, tag.actor = "ActorCondition", "parent"' in body


def test_radius_jewel_inner_lines_get_the_fixes():
    """POBA3B: a Time-Lost / Conquered jewel's "... Passive Skills in Radius also grant X" parses X with ModParser's own
    local parseMod (ModParser 7170-7203), which our line fixes don't reach: the inner Mark-effect line stayed a flask's
    LocalEffect and the inner Empowered line kept Condition:Empowered. The bridge wraps the jewel function and fixes
    the mods it adds (probes POE2T18212 / 18213: Sniper's Mark crit multiplier 3.40 -> 3.72, the same as the native
    Curse Effect control; Rolling Slam + Infernal Cry 126.94 -> 140.63 DPS at 37% Empowered uptime)."""
    text = BRIDGE.read_text(encoding="utf-8")
    at = text.index("(POBA3B, probes POE2T18212")
    body = text[at:text.index("\nend\n", at)]
    assert 'line:lower():match("also grant ")' in body and 'mod.name == "JewelFunc"' in body
    assert 'tag.skillType == SkillType.Mark' in body and 'mod.name = "CurseEffect"' in body
    assert 'mod[t].var == "Empowered"' in body
    assert 'tag.type, tag.actor = "ActorCondition", "parent"' in body
    assert sum(1 for line in text.splitlines() if line.startswith("local ")) == 189  # (TRAIN181: cb04deb9d, 190; TRAIN194: missing-4 took POB_CULL out)


def test_radius_inner_lines_reach_the_models():
    """POBA3B (the manager's grant, 10 Dec 02:05): a radius jewel's "(Notable|Small) Passive Skills in Radius also grant X"
    reached the models only as its own wrapped text (read once by unanchored regexes, whatever the nodes); now
    bridge.sourceLines gives X once per allocated node of that type in PoB's radius (env.radiusJewelList), as a passive
    line, and drops the wrapped text (probe POE2T18216: 2 Notables -> 2 copies of each line; Rage held at 0.2 hits/s
    2.96 -> 30)."""
    text = BRIDGE.read_text(encoding="utf-8")
    at = text.index("(POBA3B, the manager's grant 10 Dec 02:05; probe POE2T18215")
    body = text[at:text.index("\n\tend\n", at)]
    assert "env.radiusJewelList" in body and "env.allocNodes" in body
    assert 'wanted == "Small"' in body and "rad.effectScale" in body
    assert 'add("passive:" .. tostring(node.dn or id) .. " (radius of "' in body
    drop = text.index("(POBA3B, POE2T18215) a radius jewel's")
    assert "text = nil" in text[drop:drop + 600]
    assert sum(1 for line in text.splitlines() if line.startswith("local ")) == 189  # (TRAIN181: cb04deb9d, 190; TRAIN194: missing-4 took POB_CULL out)


def test_loaded_tree_gets_the_parse_fixes():
    """POBA3B (AUDIT69 A67-72): the passive tree is parsed before the bridge's parse wrappers are installed, so its 15
    "Empowered Attacks deal N% increased Damage" nodes kept Condition:Empowered (probe POE2T18219) and Emboldening Lead's
    minion "if you've Hit Recently" the minion's condition. The bridge runs the same fixes over every loaded node
    (POE2T18220: tags gone; Rolling Slam + Infernal Cry, Bolstering Yell's path 1.416 -> 1.539 DPS with it)."""
    text = BRIDGE.read_text(encoding="utf-8")
    at = text.index("(POBA3B, AUDIT69 A67-72; probes POE2T18219 / 18220)")
    body = text[at:at + 1600]
    assert "__mainObject__.main.tree" in body and "fixRadiusMods(entry.list, 0, node.sd and node.sd[i])" in body
    assert "local function fixRadiusMods(out, start, line)" in text
    assert 'tostring(line or mod.parsedLine or "")' in text


def _rage_stats(speed):
    return {"Speed": speed, "HitChance": 100, "MaximumRage": 30, "CritChance": 0, "_main_types": {"Attack", "Melee"}}


def test_rage_lines_on_one_hit_are_one_gain():
    """POBA3C (the manager's 10 Dec 03:10 grant; conditions.RAGE_OWN_KEY's note): two "Gain N Rage on (Melee) Hit" lines
    add their Rage on the same hit, ONE gain that pauses the loss once. Before, each line added its hit rate to the gain
    events, so 2 lines at 0.2 hits/s read 0.4 gains/s and held the maximum 30 (probe POE2T18216, the radius copies of
    9ffb638c4); now they hold what one gain of 6 Rage every 5 s holds, the same as a single 6-Rage line."""
    from builder.search import conditions as c
    two = c.rage_held(["Gain 3 Rage on Melee Hit"] * 2, _rage_stats(0.2))
    one = c.rage_held(["Gain 6 Rage on Melee Hit"], _rage_stats(0.2))
    assert two[0] < 30 and abs(two[0] - one[0]) < 1e-9
    assert "gain together: 0.20 gain events/s, not 0.40" in two[1]
    mixed = c.rage_held(["Gain 3 Rage on Melee Hit", "Gain 2 Rage on Hit"], _rage_stats(0.2))
    assert abs(mixed[0] - c.rage_held(["Gain 5 Rage on Hit"], _rage_stats(0.2))[0]) < 1e-9
    # a hit every 4 s or faster still holds the maximum, one line or two; one line reads as before
    assert c.rage_held(["Gain 3 Rage on Melee Hit"] * 2, _rage_stats(0.3))[0] == 30
    assert "gain together" not in c.rage_held(["Gain 3 Rage on Melee Hit"], _rage_stats(0.2))[1]


def test_rage_lines_on_one_boss_hit_are_one_gain():
    """POBA3F (conditions.RAGE_STREAM_KEY's note; POBA3E's open item): two "Gain N Rage when Hit by an Enemy" lines add
    their Rage on the same boss hit, one gain that pauses the loss once (KeywordPopups Rage). Before, each line added the
    boss's landed hits to the gain events: 2 lines at 0.24 landed hits/s read 0.48 gains/s, passed the one-gain-per-4-s
    rule and held the maximum 30; now they hold what one 4-Rage line holds."""
    from builder.search import conditions as c
    stats = {**_rage_stats(0.0), "enemySkillTime": 1.0}
    two = c.rage_held(["Gain 2 Rage when Hit by an Enemy"] * 2, dict(stats))
    one = c.rage_held(["Gain 4 Rage when Hit by an Enemy"], dict(stats))
    assert two[0] < 30 and abs(two[0] - one[0]) < 1e-9
    assert "2 Rage lines on the boss's hits gain together" in two[1]
    # a crit line's events are a subset of the hits that land: the union is the hit line's
    crit = c.rage_held(["Gain 2 Rage when Hit by an Enemy", "Gain 10 Rage when Critically Hit by an Enemy"], dict(stats))
    assert "gain together" in crit[1]
    # one line reads as before
    assert "gain together" not in c.rage_held(["Gain 2 Rage when Hit by an Enemy"], dict(stats))[1]


def test_all_damage_contributes_to_freeze_reaches_pob():
    """POBA3C (rank 1049): Grip of Winter's "All Damage from Hits Contributes to Freeze Buildup" is cached by PoB as
    AllCanFreeze, which nothing reads; the ledger replaces it with "All Damage can Freeze" (CanFreeze, read by
    canDoAilment for every type). Real PoB POE2T18224: FreezeBuildupAvg 0 with PoB's reading, > 0 with the stand-in."""
    from builder.ledger import wrong
    from builder.search import stonefist
    fixed = wrong("All Damage from Hits Contributes to Freeze Buildup", "Grip of Winter")
    assert fixed is not None and fixed[0].id == "pob-audit-3-all-damage-contributes-to-freeze"
    assert fixed[1] == "All Damage can Freeze"
    lines = stonefist.ledger_corrected(stonefist.unique_texts()["Grip of Winter"]["explicit"], "Grip of Winter")
    assert "All Damage can Freeze" in lines and "All Damage from Hits Contributes to Freeze Buildup" not in lines
    assert "All Damage from Hits Contributes to Chill Magnitude" in lines  # (its twin PoB reads right: unchanged)
    # the weapon-local twin is read right and not replaced
    assert wrong("All Damage from Hits with this Weapon Contributes to Freeze Buildup", "Frostbreath") is None


def test_chill_magnitude_from_the_builds_hits():
    """POBA3E (POBA3D's job (1); the manager's 04:15 grant): with the Chilled box on, PoB gives the player ChillBase 30
    (CalcSetup 86) scaled by the main skill's Chill magnitude modifiers and capped at MaximumChill, so every Chill read
    the cap (POE2T18226: Frostbolt's 0.1% Chill read 50, Heatshiver 126 -> 189). conditions.chill_magnitude gives the
    build's own magnitude (its hits, the 30% floor) and the bridge swaps PoB's Base ChillBase for a ChillOverride of it."""
    from builder.search import conditions as c
    # hits that Chill under the game's 30% floor: the floor (the lowest Chill that exists), not PoB's 50
    weak = {"ChillChanceOnHit": 0, "EnemyAilmentThreshold": 71303, "ChillHitDamage": 90, "ChillCritDamage": 180,
            "CritChance": 12, "MaximumChill": 50}
    assert c.chill_magnitude(weak)[0] == 30.0
    # hits that Chill 40% (crits 80%, capped at 50) at 10% crit: 0.9 x 40 + 0.1 x 50 = 41
    strong = {"ChillChanceOnHit": 100, "EnemyAilmentThreshold": 1000, "ChillHitDamage": 400, "ChillCritDamage": 800,
              "CritChance": 10, "MaximumChill": 50}
    value, how = c.chill_magnitude(strong)
    assert value == 41.0 and "MEDIUM" in how
    # only crits reach the floor: the floor, with the crit's magnitude named
    crits = dict(strong, ChillHitDamage=200, ChillCritDamage=400)
    assert c.chill_magnitude(crits)[0] == 30.0 and "critical" in c.chill_magnitude(crits)[1]
    assert "MaximumChill" in c.CHILL_FIELDS
    text = BRIDGE.read_text(encoding="utf-8")
    assert 'build.configTab.input["mechChillMagnitude"]' in text and c.CHILL_MAGNITUDE_INPUT == "mechChillMagnitude"
    assert 'mod.source == "Base" and mod.type == "BASE"' in text and 'NewMod("ChillOverride", "BASE", chillInput' in text


def test_liminal_coil_zeroes_curses_not_marks():
    """POBA3E (#1189): PoB's untagged CurseEffect MORE -100 for "Magnitudes of Curses you inflict are zero" also zeroed
    Marks (POE2T18227: Sniper's Mark 2.77 -> 2.00). The ledger gives PoB "Curse Skills have 100% less Curse Effect"
    (KeywordFlag.Curse, AppliesCurse skills only): POE2T18229, the Mark kept at 2.77, Elemental Weakness still zeroed."""
    from builder.ledger import wrong
    fixed = wrong("Magnitudes of Curses you inflict are zero", "Liminal Coil")
    assert fixed is not None and fixed[0].id == "pob-audit-3-liminal-coil-curse-magnitudes-zero"
    assert fixed[1] == "Curse Skills have 100% less Curse Effect"
    assert "Hex" not in fixed[1]  # (no PoB skill is SkillType.Hex: that wording would zero nothing)


def test_weapon_local_cull_lines_tagged_to_the_weapon():
    """POBA3E (#1105 Frostbreath, #1166): two weapon-local Culling Strike lines (game stats local_cull_frozen_enemies_on_hit,
    local_culling_strike_vs_bleeding_enemies: IsWeaponLocal) were an untagged CanCull in PoB's cache, so a spell cast with
    the mace Culled (POE2T18231: Spark x1.053). The bridge adds ModParser 1292's {Hand}Attack + Attack tags."""
    text = BRIDGE.read_text(encoding="utf-8")
    body = text[text.index("-- (POBA3E, probe POE2T18231"):]
    body = body[:body.index("\nend\n")]
    assert 'lower == "culling strike against frozen enemies"' in body
    assert 'lower == "hits with this weapon have culling strike against bleeding enemies"' in body
    assert 'var = "{Hand}Attack"' in body and "skillType = SkillType.Attack" in body and "not tagged" in body
