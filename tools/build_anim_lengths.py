"""Build builder/data/anim_lengths.json: how long each spectre / Tamed Companion skill that carries
action_attack_or_cast_time_uses_animation_length takes in the game (COV84; the open mechanic of 10 Dec, score 20.7).
Generated from the game files, never hand-typed.

EVERY SKILL, not only the stat's carriers: Monster.ot sets action_attack_or_cast_time_uses_animation_length = 1 for every
monster (PoB Data/Misc.lua 273, data.monsterConstants "From Metadata/Monsters/Monster.ot"), and only
playersummonedminionbase.ot (player minions), rogueexilebase.ot, totem.ot and a few bosses' .ot set it to 0. Every PoB
spectre's .ot chain (MonsterVarieties.BaseMonsterTypeIndex + InheritsFrom, followed through `extends`) reaches
Monster.ot's 1 with no 0 on the way (checked: all 619 Spectres.lua ids, 618 resolved, BloodClanVillager has no
MonsterVarieties .ot found; 26744644 snapshot's .ot files; second source RESEARCH104 R104-18). So a skill's own copy of
the stat changes nothing for a spectre; "carries_stat" records it.

Why: a monster skill takes its ANIMATION's length, not the table time PoB uses (PoB's minion attack:
Spectres.lua attackTime, MonsterVarieties.AttackSpeed; its spell: the skill's CastTime). RESEARCH104 R104-18: spectres
and companions follow the animation (the monster default is 1: PoB Data/Misc.lua 273, and Spectres.lua carries no
override); basic attacks match the table, special skills run x1.1-1.9 longer.

The chain (RESEARCH105 R105-12 / R105-13, proven on the Arbiter of Ash):
1. GrantedEffects.Animation -> Animation.Id: the skill's ACTION name (e.g. "Melee", "SpellAreaOfEffectCold").
   An action the .act doesn't name falls back along Animation.Mainhand_AnimationKey (MeleeCombo / MeleeFire /
   MeleeLightning -> Melee; SpellProjectileLightning -> SpellProjectile -> SpellAreaOfEffect: the data's own link,
   MEDIUM as a fallback).
2. MonsterVarieties.ACTFiles -> the monster's .act (text): action -> animation name, per STANCE block (the first quoted
   name after `=`; a `timeline` / `effect_detached` / `tag` part may follow it: AUDIT74 A67-111). A list
   ("attack_01, attack_02") is one picked per use: the mean length (equal odds, LOW-MEDIUM: no weights in the data). The block is
   the variety's own MonsterVarieties.Stance when its .act has that block, else the default (top-level) block; an action
   missing from the stance block falls back to the default block (as the game's stance blocks override, MEDIUM).
3. MonsterVarieties.AOFiles -> the .ao, whose AnimationController `metadata` names the model's rig.amd (an .ao without
   one: the .ao it `extends`).
   A monster's basic attack (an Attack, not Triggered, whose GrantedEffects row names no Animation: MeleeAtAnimationSpeed
   on 400 spectres) plays the default "Melee" action ("default_action": MEDIUM-LOW; its length matches the table
   AttackSpeed where R104-18 sampled it: Quadrilla 2000 / 1995 ms, Rotting Hulk 1500 / 1500).
4. rig.amd (UTF-16 text): each animation's name, once / loop, length in ms.

Sources: a data/snapshot-<build> folder holding tables/{MonsterVarieties,GrantedEffects,Animation}.json and the files
(files/<lowercase path>: the .act, .ao and rig.amd; DIFF1 added the monster rig.amd and .ao on 10 Dec 2026), and PoB's
Data/Spectres.lua (the monsters PoB can summon) and Data/Skills/spectre.lua (each skill's stats, castTime, attack flag).

Each row: {"action", "anim", "ms", "loop", "stance", "table_ms", "kind", "carries_stat", "default_action", "basic"}
("basic": a monster's basic attack, the default Melee action or a PoB skill named "Basic Attack ...": it takes its
animation's length too, RESEARCH105 R105-14 MEDIUM-HIGH; "default_ms": a stance row's default-block length, R105-16's row); "table_ms" is the time PoB uses (an attack:
the monster's attackTime, or the skill's castTime with castTimeOverridesAttackTime; a spell: castTime), so the model's
ratio is table_ms / ms. Skills with skill_allow_base_use_time_when_using_anim_length keep their base time (MECH141's
reading) and are left out; so are triggered sub-skills with no Animation of their own (nothing to time). The misses (no
.act action, no rig length) are listed under "missing" with the reason.

Run: python tools/build_anim_lengths.py [--snapshot data/snapshot-<build>] [--pob vendor/PathOfBuilding-PoE2/src]
(the newest data/snapshot-* by default). For the 1.0 data: run it again on the 1.0 snapshot once that holds the
monster rig.amd / .ao (DIFF1's set), and commit the new JSON.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "builder" / "data" / "anim_lengths.json"
STAT = "action_attack_or_cast_time_uses_animation_length"
BASE_TIME_STAT = "skill_allow_base_use_time_when_using_anim_length"
MELEE_ROW = 1  # Animation.json row 1, "Melee": the action a basic attack with no Animation of its own plays (MEDIUM-LOW)


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or raw[1:2] == b"\x00":
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def game_file(snapshot: Path, path: str) -> Path | None:
    p = snapshot / "files" / path.lower()
    return p if p.is_file() else None


def parse_act(text: str) -> dict[str, dict[str, str]]:
    """{stance name ("" = the default block): {action: animation}} from an .act's text."""
    blocks: dict[str, dict[str, str]] = {"": {}}
    stack: list[str] = []
    pending = None
    for line in text.splitlines():
        s = line.strip()
        if m := re.match(r"stance\s+(\S+)", s):
            pending = m.group(1)
            if s.endswith("{"):
                stack.append(pending)
                blocks.setdefault(pending, {})
                pending = None
            continue
        if s == "{":
            stack.append(pending if pending is not None else stack[-1] if stack else "")
            if pending is not None:
                blocks.setdefault(pending, {})
            pending = None
            continue
        if s == "}":
            if stack:
                stack.pop()
            continue
        if m := re.match(r'(\w+)\s*=\s*"([^"]*)"', s):  # (A67-111: a timeline / effect / tag may follow the name)
            where = stack[-1] if stack else ""
            blocks.setdefault(where, {}).setdefault(m.group(1), m.group(2).strip())
    return blocks


def parse_amd(text: str) -> dict[str, tuple[str, int]]:
    """{animation: (once / loop, length ms)} from a rig.amd's text."""
    return {m.group(1): (m.group(2), int(m.group(3)))
            for m in re.finditer(r'"([^"]+)"\s*\n\s*(once|loop)\s*\n\s*(\d+)', text)}


def ao_rig(snapshot: Path, ao_path: str, depth: int = 0) -> str | None:
    """The rig.amd path an .ao names (following `extends`)."""
    p = game_file(snapshot, ao_path)
    if p is None or depth > 6:
        return None
    text = read_text(p)
    if m := re.search(r'metadata\s*=\s*"([^"]+\.amd)"', text, re.I):
        return m.group(1)
    for parent in re.findall(r'^\s*extends\s+"([^"]+)"', text, re.M):
        if parent.lower().startswith("metadata/parent"):
            continue
        got = ao_rig(snapshot, parent if parent.lower().endswith(".ao") else parent + ".ao", depth + 1)
        if got:
            return got
    return None


def pob_blocks(text: str, pattern: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, body in re.findall(r'^' + pattern + r'\["([^"]+)"\] = \{\n(.*?)^\}', text, re.S | re.M):
        out.setdefault(key, body)
    return out


def table(snapshot: Path, name: str) -> list[dict]:
    return json.loads((snapshot / "tables" / f"{name}.json").read_text(encoding="utf-8"))


def build(snapshot: Path, pob_src: Path) -> dict:
    spectres = pob_blocks((pob_src / "Data" / "Spectres.lua").read_text(encoding="utf-8"), "minions")
    skills: dict[str, str] = {}
    for f in sorted((pob_src / "Data" / "Skills").glob("*.lua")):  # (a spectre's list names minion.lua skills too)
        for k, v in pob_blocks(f.read_text(encoding="utf-8"), "skills").items():
            skills.setdefault(k, v)
    varieties = {str(r.get("Id") or "").lower(): r for r in table(snapshot, "MonsterVarieties")}
    animations = table(snapshot, "Animation")
    effects = {str(r.get("Id") or ""): r for r in table(snapshot, "GrantedEffects")}
    rows: dict[str, dict[str, dict]] = {}
    missing: dict[str, dict[str, str]] = {}
    amd_cache: dict[str, dict] = {}
    for mid, mbody in sorted(spectres.items()):
        at = re.search(r"\battackTime = ([\d.]+)", mbody)
        attack_ms = round(float(at.group(1)) * 1000) if at else None
        block = re.search(r"\bskillList = \{(.*?)\}", mbody, re.S)
        carried = []  # (every skill: the monster default is 1, Monster.ot; see EVERY SKILL above)
        for sid in re.findall(r'"([^"]+)"', block.group(1)) if block else []:
            body = skills.get(sid) or ""
            if body and BASE_TIME_STAT not in body and sid not in carried:
                carried.append(sid)
        if not carried:
            continue
        miss = missing.setdefault(mid, {})
        var = varieties.get(mid.lower())
        if var is None:
            for sid in carried:
                miss[sid] = "no MonsterVarieties row"
            continue
        acts: dict[str, dict[str, str]] = {"": {}}
        for act_path in var.get("ACTFiles") or []:
            p = game_file(snapshot, act_path)
            if p:
                for k, v in parse_act(read_text(p)).items():
                    for a, n in v.items():
                        acts.setdefault(k, {}).setdefault(a, n)
        rig = None
        for ao_path in var.get("AOFiles") or []:
            rig = rig or ao_rig(snapshot, ao_path)
        if rig and rig.lower() not in amd_cache:
            p = game_file(snapshot, rig)
            amd_cache[rig.lower()] = parse_amd(read_text(p)) if p else {}
        lengths = amd_cache.get(rig.lower(), {}) if rig else {}
        stance = str(var.get("Stance") or "")
        stance_block = acts.get(stance) if stance and stance in acts else None
        for sid in carried:
            body = skills[sid]
            effect = effects.get(sid)
            idx = effect.get("Animation") if effect else None
            is_attack = bool(re.search(r"SkillType\.Attack\]\s*=\s*true", body))
            default = False
            if idx is None and effect and is_attack and not re.search(r"SkillType\.Triggered\]\s*=\s*true", body):
                idx, default = MELEE_ROW, True  # (a monster's basic attack names no Animation: the default Melee action)
            if idx is None:
                miss[sid] = "no Animation of its own (a triggered sub-skill)" if effect else "no GrantedEffects row"
                continue
            action, anim, seen, from_stance = str(animations[idx].get("Id") or ""), None, [], False
            while idx is not None and idx not in seen:  # (the action, then its Mainhand_AnimationKey fallbacks)
                seen.append(idx)
                name = str(animations[idx].get("Id") or "")
                from_stance = bool((stance_block or {}).get(name))
                anim = (stance_block or {}).get(name) or acts[""].get(name)
                if anim:
                    action = name if name == action else f"{action} -> {name}"
                    break
                idx = animations[idx].get("Mainhand_AnimationKey")
            if not anim:
                miss[sid] = f"its action {action} (and its fallbacks) is in no block of the .act"
                continue
            if not rig:
                miss[sid] = f"{action} -> {anim}: the .ao names no rig.amd"
                continue
            names = [n.strip() for n in anim.split(",") if n.strip()]
            found = [lengths[n] for n in names if n in lengths]
            if not found or len(found) < len(names):
                miss[sid] = f"{action} -> {anim}: no length in {rig}"
                continue
            got = ("loop" if any(f[0] == "loop" for f in found) else "once",
                   round(sum(f[1] for f in found) / len(found)))
            default_ms = None  # (R105-16: the stance is the spectre's STARTING stance, LOW-MEDIUM; the default block a row)
            if from_stance and acts[""].get(name):
                dn = [n.strip() for n in acts[""][name].split(",") if n.strip()]
                if dn and all(n in lengths for n in dn):
                    default_ms = round(sum(lengths[n][1] for n in dn) / len(dn))
            ct = re.search(r"\bcastTime = ([\d.]+)", body)
            cast_ms = round(float(ct.group(1)) * 1000) if ct else None
            if is_attack and "castTimeOverridesAttackTime" not in body:
                table_ms, kind = attack_ms, "attack"
            else:
                table_ms, kind = cast_ms, "attack (castTime)" if is_attack else "spell"
            if not table_ms:
                miss[sid] = f"{action} -> {anim}: PoB gives it no use time (castTime 0)"
                continue
            rows.setdefault(mid, {})[sid] = {"action": action, "anim": anim, "ms": got[1], "loop": got[0] == "loop",
                                             "stance": stance if from_stance else "", "table_ms": table_ms,
                                             "kind": kind, "carries_stat": STAT in body,
                                             "default_action": default,
                                             "basic": default or bool(re.search(r'^\tname = "Basic Attack', body, re.M)),
                                             **({"default_ms": default_ms} if default_ms else {})}
        if not miss:
            del missing[mid]
    return {"snapshot": snapshot.name, "pob": pob_src.parent.name, "stat": STAT, "monsters": rows,
            "missing": missing}


def main(argv: list[str]) -> int:
    snap = None
    pob = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src"
    out = OUT
    it = iter(argv)
    for a in it:
        if a == "--snapshot":
            snap = Path(next(it))
        elif a == "--pob":
            pob = Path(next(it))
        elif a == "--out":
            out = Path(next(it))
    if snap is None:
        snap = sorted((ROOT / "data").glob("snapshot-*"))[-1]
    data = build(snap, pob)
    if not data["monsters"]:  # (a snapshot without the monster .ao / rig.amd: keep the committed table)
        print(f"{snap.name}: no spectre skill timed (no .act / .ao / rig.amd files?): {out} left as it was")
        return 1
    out.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    n = sum(len(v) for v in data["monsters"].values())
    m = sum(len(v) for v in data["missing"].values())
    print(f"{out}: {n} monster skills timed, {m} missing ({snap.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
