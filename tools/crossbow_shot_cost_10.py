"""Writes builder/data/crossbow_shot_cost_1_0.json (GAP6, 11 Dec 2026): each crossbow ammo gem's Mana cost by level, as PoB's
0.5 data charges it (the Ammo effect, once a reload) and as 1.0 charges it (the firing effect, every shot: 1.0.0 line 911
"Crossbow Ammo Skills now pay their costs on skill use (previously on reload)"). Gems are matched across the versions by
their gameId (1.0 swaps two names: Galvanic Shards -> Shockburst Shards, Shockburst Rounds -> Galvanic Rounds).

Usage: python tools/crossbow_shot_cost_10.py [<1.0 PoB data folder>]   (default: data/pob-data-1_0/game-27312575/Data)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = Path("C:/PROJECTS/PoE2 Builder")
OUT = ROOT / "builder" / "data" / "crossbow_shot_cost_1_0.json"
DATA05 = MAIN / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data"


def skills(data: Path) -> dict[str, str]:
    out = {}
    for f in (data / "Skills").glob("*.lua"):
        for m in re.finditer(r'^skills\["(\w+)"\] = \{\n(.*?)^\}', f.read_text(encoding="utf-8"), re.M | re.S):
            out[m.group(1)] = m.group(2)
    return out


def gems(data: Path) -> dict[str, tuple[str, str]]:
    """{grantedEffectId: (gameId, name)}."""
    text = (data / "Gems.lua").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r'\{\s*name = "([^"]+)",.*?gameId = "([^"]+)",.*?grantedEffectId = "(\w+)",', text, re.S):
        out.setdefault(m.group(3), (m.group(2), m.group(1)))
    return out


def costs(body: str) -> dict[str, int]:
    return {m.group(1): int(m.group(2)) for m in
            re.finditer(r"\[(\d+)\] = \{[^\n]*?cost = \{ Mana = (\d+), \}", body)}


def table(data10: Path) -> dict:
    s05, s10, g05, g10 = skills(DATA05), skills(data10), gems(DATA05), gems(data10)
    by_game10 = {game: (eid, name) for eid, (game, name) in g10.items()}
    rows = {}
    for ammo05, body in sorted(s05.items()):
        if "[SkillType.CrossbowAmmoSkill] = true" not in body or ammo05 not in g05:
            continue
        game, name05 = g05[ammo05]
        if game not in by_game10:
            continue
        ammo10, name10 = by_game10[game]
        fire05, fire10 = ammo05.replace("AmmoPlayer", "Player"), ammo10.replace("AmmoPlayer", "Player")
        per_reload, per_shot = costs(body), costs(s10.get(fire10, ""))
        if fire05 not in s05 or not per_reload or not per_shot:
            continue
        rows[fire05] = {"gem": game, "name05": name05, "name10": name10, "skill10": fire10,
                        "perReload05": per_reload, "perShot10": per_shot}
    return rows


if __name__ == "__main__":
    data10 = Path(sys.argv[1]) if len(sys.argv) > 1 else MAIN / "data" / "pob-data-1_0" / "game-27312575" / "Data"
    rows = table(data10)
    OUT.write_text(json.dumps({"source": f"{DATA05} (0.5) / {data10} (1.0)".replace("\\", "/"), "skills": rows},
                              indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(len(rows), "skills ->", OUT)
