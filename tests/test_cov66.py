"""COV66: every unique "Grants Skill" mod the game has is held by a unique in our data (GameData.uniques: PoB's list
with tool_uniques.json's overlay) or by the Stonefist / Cultivated hand-wraps data, or is one the game marks
unreleased. A new unique grant PoB's vendored text lacks (Nightfall's Soaring Midnight before GEM59) fails here.

(checked, COV66 3 Dec 2026: game 26650308 ModGrantedSkills, all 65 rows, -> SkillGems -> BaseItemTypes names; Mods'
GrantedEffectsPerLevel column (28 rows: monster Affliction mods only); poe2db's Unique_item page read whole up to its
served end (Cultivated section truncated): no current unique grants Blasphemy, Curse on Block, Kinetic Bash or a
[DNT] skill.)"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from builder import rules10

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "data" / "game-26650308" / "tables"

# Game rows with no current unique carrying them (poe2db's unique list, 3 Dec 2026; the game names most of them
# [DNT] / [DNT-UNUSED]). UNVERIFIED for the Cultivated section poe2db's page truncates.
NO_CURRENT_CARRIER = {
    "UniqueTriggerGasCloudOnMainHandHit1", "UniqueTriggerDetonationOnOffHandHit1", "UniqueGrantsCastCurseOnBlock1",
    "UniqueLightlessStalker1", "HammerOfNgamahuUnique__1", "TheFlawedEdictUnique__1", "UniqueFungalTerrainSkill1",
    "UniqueBlasphemySkill1", "UniqueHazardousHoldoutSkill1", "UniqueInternecineDraw1",
}
# (TRAIN171) grants 1.0 takes off the unique that held them in our data (the 0.5 tables still list them): Hinekora's
# Sight "No longer grants the Future-Past Skill" (1.0.0 line 257; COV75 cab8f4a74's raw_1_0). Whether another 1.0 item
# grants Future-Past is (UNVERIFIED) until the 11 Dec game files; under 0.5 the check stands as it was.
GONE_GRANTS_10 = {"ForesightUnique__1"}


def _rows(name: str) -> list[dict]:
    data = json.loads((TABLES / f"{name}.json").read_text(encoding="utf-8"))
    return data["rows"] if isinstance(data, dict) else data


@pytest.mark.skipif(not TABLES.exists(), reason="game tables not extracted")
def test_every_unique_skill_grant_has_a_holder():
    from builder.data import GameData

    mods, grants, gems, bases = _rows("Mods"), _rows("ModGrantedSkills"), _rows("SkillGems"), _rows("BaseItemTypes")
    raws = [u["raw"] for u in GameData().uniques]
    handwraps = (ROOT / "builder" / "data" / "stonefist_uniques.json").read_text(encoding="utf-8")
    # (FIXUP9: STALE: GameData's uniques now come from PoB's 1.0 overlay, which names a gem as the newest export's
    # BaseItemTypes does: game-26650308's "Spiraling Conspiracy" is game-27464856's "Spiralling Conspiracy", overlay
    # game-27464856 Data/Uniques/staff.lua 60 (Tangmazu's Perching Staff). A grant counts as held under either name.)
    newest = sorted((p for p in (ROOT / "data").glob("game-*") if p.name[5:].isdigit()
                     and (p / "tables" / "BaseItemTypes.json").is_file()), key=lambda p: int(p.name[5:]))
    renamed = {}
    if newest and newest[-1] != TABLES.parent:
        table = json.loads((newest[-1] / "tables" / "BaseItemTypes.json").read_text(encoding="utf-8"))
        renamed = {r["Id"]: r["Name"] for r in (table["rows"] if isinstance(table, dict) else table)}
    missing = []
    for row in grants:
        mod = mods[row["Mod"]]
        if mod["Id"] in NO_CURRENT_CARRIER or (mod["Id"] in GONE_GRANTS_10 and rules10.on()):
            continue
        base = bases[gems[row["Skill"]]["BaseItemType"]]
        skill = base["Name"]
        names = {skill, renamed.get(base["Id"]) or skill}
        line = re.compile(r"Grants? Skill:.*\b(?:" + "|".join(map(re.escape, sorted(names))) + r")\b")
        if not any(line.search(raw) for raw in raws) and not any(n in handwraps for n in names):
            missing.append((mod["Id"], skill))
    assert not missing, f"unique skill grants no unique in our data holds: {missing}"


@pytest.mark.skipif(not TABLES.exists(), reason="game tables not extracted")
def test_nightfall_grants_soaring_midnight():
    from builder.data import GameData

    nightfall = [u for u in GameData().uniques if u["name"] == "Nightfall"]
    assert nightfall and all("Soaring Midnight" in u["raw"] and "Glacial Fortress" in u["raw"] for u in nightfall)


def test_box_only_vars_are_computed_from_pob():
    """(COV66, A47-13) The gem-stat box list is computed from PoB's ConfigOptions / Modules / Classes and our own code,
    not a hand list: the two hand rules stay, a list box (PoB applies its default) and a variable our code sets drop."""
    from builder.ledger import coverage

    computed = coverage.box_only_vars()
    if not computed:
        pytest.skip("no PoB source")
    assert ("Condition", "Moved2m") in computed and ("Condition", "HitProjectileRecently") in computed
    assert ("Multiplier", "MistRavenCount") not in computed  # models.py's Spiraling Conspiracy flock sets it
    assert ("Multiplier", "ElementalConfluxColdEffect") not in computed  # a list box: PoB's default applies
    assert ("Multiplier", "ScavengedPlatingStacks") not in computed  # conditions.py's box
    assert ("Condition", "WhirlwindBuffCold") not in computed  # the bridge's bridgeConditionWhirlwindBuff
    boxed = coverage.gem_stat_box_conditions()
    assert "support_innervate_buff_grant_%_added_lightning_attack_damage" in boxed
    # (COV68) PoB sets Condition:Surrounded itself (CalcPerform 527: condList["Surrounded"], SurroundedMinimum 1 and the
    # enemy in the radius; test_engine_mech97 proves it moves DPS), so Defy's stat is not box-only
    assert "attack_damage_is_lucky_if_surrounded" not in boxed and ("Condition", "Surrounded") not in computed
    assert "support_momnetum_damage_+%_final_with_momentum" in boxed
    assert "flock_damage_over_time_+%_final_per_tangmazu_raven_in_owners_flock" not in boxed


def test_every_code_ban_id_has_a_ledger_entry():
    """(COV66; the manager 29 Nov 07:40 from MECHC74: Way of the Mountain's id had no entry, as Finality's had none) Every
    `NAME_ENTRY = "id"` a reader checks in a request's forbidden entries names a ledger entry, so the ban can be offered
    and the audit counts the lines the reader reads."""
    from builder.ledger import entries

    ids = {}
    for path in (ROOT / "builder").rglob("*.py"):
        if "ledger" in path.parts:
            continue
        for m in re.finditer(r'^([A-Z][A-Z0-9_]*_ENTRY)\s*=\s*"([a-z0-9][a-z0-9-]+)"', path.read_text(encoding="utf-8"), re.M):
            ids[m.group(2)] = f"{path.relative_to(ROOT)} {m.group(1)}"
    known = {e.id for e in entries()}
    missing = {i: where for i, where in ids.items() if i not in known}
    assert not missing, f"ban ids with no ledger entry: {missing}"
