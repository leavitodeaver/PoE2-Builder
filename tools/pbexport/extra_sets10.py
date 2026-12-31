"""(R10 MODEL20) Stat sets the 1.0 game gives a skill that PoB's export templates don't name, written as a Lua table
for engine/data10_patch.lua to add to PoB's 1.0 data when it loads (no PoB file and no overlay file is changed).

    python -X utf8 tools/pbexport/extra_sets10.py --game data/game-27335028 [--out engine/data10_sets.lua]

Why: PoB's skill templates (vendor .../Export/Skills/*.txt) name each skill's stat sets by hand ("#set <id>"), and its
exporter writes only those. A skill whose sets were replaced in 1.0 loses the new ones: Acidic Concoction's template
names AcidicConcoctionPoisonBurstPlayer (0.5's Acidic Burst, gone in 1.0), so the 1.0 overlay (data/pob-data-1_0/
game-27335028/Data/Skills/other.lua) carries the Flask set alone, while the game's GrantedEffects row gives
AdditionalStatSets AcidicConcoctionCloudPlayer and AcidicConcoctionCloudExplosionPlayer (checked: games 27312575,
27331740 and 27335028, the same rows). The survey of every template skill against the game (scratch/model20/
setsurvey.py) is in the MODEL20 report.

What is written per set: the game's label (the GrantedEffectStatSets Label row, read as the label PoB's 1.0 export
gives another set with the same row), its implicit and constant stats, its effectiveness, and per gem level its
BaseMultiplier as PoB's exporter writes it for a set after the first with UseSetAttackMulti (Export/Scripts/skills.lua
549-551: BaseMultiplier / 10000 + 1). Like the exporter (skills.lua 557-566), the Lua side builds each set on a copy
of the skill's first set (its stats, constants and per-level values), then adds these. `ignored` (U399): the constants of the first
set that the game's row leaves out of this one (GrantedEffectStatSets IgnoredStats): Acidic Concoction's cloud and its Explosion
haven't the flask's 1.8 m.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# skill id -> (the PoB Data/Skills file it is in, the sets PoB's 1.0 data already has, the game sets to add, the flags
# of each added set). Flags: as PoB's own template gives the matching sets of Gas Arrow (Gas Cloud: attack area
# duration; Explosion: attack area), its 0.5 Acidic Burst set "attack area" (no projectile: the 0.5 template's choice).
EXTRA = {
    "AcidicConcoctionPlayer": ("other", 1, {
        "AcidicConcoctionCloudPlayer": ("attack", "area", "duration"),
        "AcidicConcoctionCloudExplosionPlayer": ("attack", "area"),
    }),
}
# A label row -> a set PoB's 1.0 data labels from the same row (the label written for an added set).
LABEL_FROM = {"GasArrowGasDegenPlayer": "Gas Cloud", "GasArrowGasExplosionPlayer": "Explosion"}


def table(game: Path, name: str):
    return json.loads((game / "tables" / f"{name}.json").read_text(encoding="utf-8"))


def lua_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "engine" / "data10_sets.lua")
    a = ap.parse_args()
    sets = table(a.game, "GrantedEffectStatSets")
    per = table(a.game, "GrantedEffectStatSetsPerLevel")
    stats = table(a.game, "Stats")
    effects = {r["Id"]: r for r in table(a.game, "GrantedEffects")}
    by_id = {s["Id"]: s for s in sets}
    label_of = {by_id[k]["Label"]: v for k, v in LABEL_FROM.items() if k in by_id}
    build = re.sub(r"\D", "", a.game.name) or "?"
    out = [f"-- (R10 MODEL20) WRITTEN by tools/pbexport/extra_sets10.py from {a.game.name} (game build {build}): stat sets",
           "-- the 1.0 game gives these skills that PoB's export templates don't name. Read by engine/data10_patch.lua.",
           "return {", f"\tbuild = {lua_str(build)},", "\tskills = {"]
    for skill, (file, have, add) in EXTRA.items():
        ge = effects[skill]
        game_sets = [sets[i]["Id"] for i in [ge["StatSet"], *ge["AdditionalStatSets"]]]
        for want in add:
            if want not in game_sets:
                raise SystemExit(f"{skill}: the game gives no {want} (its sets: {game_sets})")
        out.append(f"\t\t[{lua_str(skill)}] = {{ file = {lua_str(file)}, have = {have}, add = {{")
        for set_id, flags in add.items():
            s = by_id[set_id]
            if s["Label"] not in label_of:
                raise SystemExit(f"{set_id}: label row {s['Label']} isn't one LABEL_FROM knows")
            if not s["UseSetAttackMulti"]:
                raise SystemExit(f"{set_id}: UseSetAttackMulti is off (the exporter adds to the base multiplier then)")
            rows = sorted((p for p in per if p["StatSet"] == s["_index"]), key=lambda p: p["GemLevel"])
            if any(p["AdditionalStats"] or p["FloatStats"] or p["AttackCritChance"] for p in rows):
                raise SystemExit(f"{set_id}: per-level stats or crit: not written by this tool")
            mult = ", ".join(f"[{p['GemLevel']}] = {round(p['BaseMultiplier'] / 10000 + 1, 4):g}"
                             for p in rows if p["BaseMultiplier"])
            const = ", ".join(f"{{ {lua_str(stats[i]['Id'])}, {v} }}"
                              for i, v in zip(s["ConstantStats"], s["ConstantStatsValues"]))
            ignored = ", ".join(lua_str(stats[i]["Id"]) for i in s.get("IgnoredStats") or [])
            implicit = ", ".join(lua_str(stats[i]["Id"]) for i in s["ImplicitStats"])
            out += [f"\t\t\t{{ id = {lua_str(set_id)}, label = {lua_str(label_of[s['Label']])},",
                    f"\t\t\t\tbaseEffectiveness = {s['BaseEffectiveness']:g}, "
                    f"incrementalEffectiveness = {s['IncrementalEffectiveness']:.15g},",
                    "\t\t\t\tbaseFlags = { " + ", ".join(f"{f} = true" for f in flags) + " },",
                    f"\t\t\t\tconstantStats = {{ {const} }},", f"\t\t\t\tstats = {{ {implicit} }},",
                    f"\t\t\t\tignored = {{ {ignored} }},",
                    f"\t\t\t\tbaseMultiplier = {{ {mult} }} }},"]
        out.append("\t\t} },")
    out += ["\t},", "}", ""]
    a.out.write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
