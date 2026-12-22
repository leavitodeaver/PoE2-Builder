"""The boss presets' own game tables (boss_skill_hits / boss_skill_areas / boss_area_centres / boss_minion_penalty.json)
under the rules in force (MECHR60, FRESH_AUDIT C6 and the class behind C7: a table made from 0.5's files and never made
again for 1.0).

Each file holds "presets", made from 0.5's files, and "presets_10": what the 1.0 files (game 27491293) say differently,
{preset: {skill id: the 1.0 row, or null where 1.0 has none}}, merged over it unless POE2_RULES=0.5.

(checked, MECHR60, 21 Dec 2026: each table made again by its own script's method. The control on 0.5.5's files, 26744644,
gives every stored row back: 348 hits, 349 areas, 182 centres, every penalty. On 27491293 the rows in "presets_10" are the
ones that differ. The level-82 monster damage, the spell base, all 14 preset bosses' attack crit and reach, each skill's
crit and projectile flag are unchanged. boss_skill_hits' red flags too, read by 1.0's base_cannot_be_blocked. The adds'
row, the Royal Acolytes' explosion, was entered by hand and isn't remade; its skill and monster are still in 1.0.)
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path


def presets(name: str) -> dict:
    """{preset: its rows} of builder/data/<name>.json under the rules in force: a list of rows with an "id"
    (boss_skill_hits) or {skill id: row} (the others)."""
    from builder import rules10

    return _presets(name, rules10.on())


@lru_cache(maxsize=None)
def _presets(name: str, rules_10: bool) -> dict:
    data = json.loads((Path(__file__).resolve().parent / f"{name}.json").read_text(encoding="utf-8"))
    out = dict(data["presets"])
    for preset, changed in (data.get("presets_10") or {}).items() if rules_10 else ():
        old = out.get(preset)
        if isinstance(old, list):
            rows = [changed.get(r["id"], r) for r in old]
            held = {r["id"] for r in old}
            out[preset] = [r for r in rows if r] + [r for i, r in changed.items() if r and i not in held]
        else:
            out[preset] = {k: v for k, v in {**(old or {}), **changed}.items() if v is not None}
    return out
