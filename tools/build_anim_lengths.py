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
   ("attack_01, attack_02") is one picked per use: the mean length (equal odds, LOW-MEDIUM: no weights in the data). One with
   weights ("attack_01:weight=30, attack_02:weight=70", U326) is the mean by them. The block is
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

MONSTERS WITHOUT AN ATTACK TIME (U308): MonsterVarieties.AttackSpeed is 0 for five of PoB's spectres (27643583: Blackbark
Demolisher, Firebreather, Krell Throatgnasher, Riptide, Spearfisher; poe2db prints 0 for them too, 27 Dec 2026). PoB divides
by it, and the server's tick rate alone held them, at 30 attacks a second. "attack_times" gives each the length of its basic
attack's animation ("ms", with its "skill" and "anim"), which is what the game goes by for every monster (above); one whose
files give no length gets the middle attack time of all the others (stand_in_ms, "stand_in": true: LOW). engine/bridge.lua
installAttackTimes hands them to PoB, and "table_ms" of their attacks is that time.
builder/data/attack_times.json holds these times alone, for the bridge.
"too_fast": the attacks we couldn't time (a miss, no triggered sub-skill) whose table time is shorter than every attack
animation of the same monster that we could: {"table_ms", "ms": the shortest one}. No attack of a monster's goes faster than
its shortest animation: models.spectre_animation_mods holds them at that (the guard of U308, LOW).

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


def anim_list(anim: str) -> list[tuple[str, float]]:
    """[(animation, weight)] of an .act's list: "attack_01, attack_02" (one each), "attack_01:weight=30, attack_02:weight=70"."""
    out = []
    for one in anim.split(","):
        name, *options = [part.strip() for part in one.split(":")]
        weights = [float(m.group(1)) for o in options if (m := re.fullmatch(r"weight\s*=\s*([\d.]+)", o))]
        if name:
            out.append((name, weights[0] if weights else 1.0))
    return out


def anim_ms(anim: str, lengths: dict[str, tuple[str, int]]) -> tuple[int, bool, int] | None:
    """(the mean length by the weights, whether one of them loops, the shortest) of an .act's list; None: one has no length."""
    listed = [(name, weight) for name, weight in anim_list(anim) if weight > 0]
    if not listed or any(name not in lengths for name, _ in listed):
        return None
    found = [(*lengths[name], weight) for name, weight in listed]
    return (round(sum(ms * weight for _, ms, weight in found) / sum(weight for _, _, weight in found)),
            any(kind == "loop" for kind, _, _ in found), min(ms for _, ms, _ in found))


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


# (MON1, 31 Dec 2026: an OVERCOUNT) A monster's triggered sub-skill (a projectile's Impact, a geometry spell an empty action
# sets off) names no Animation, so it had no length here and PoB's stand-in stood: one use a second (CastTime 1000). It goes
# off when another skill of the SAME monster does. Which one, by the ids' stems (EASTwilightOverseerHolyFireRain ->
# GSTwilightOverseerHolyFireRain, MPSRootedHeadProjectile -> GSRootedHeadProjectileImpact): "by"; its time is that skill's
# animation or its cooldown (GrantedEffectsPerLevel), the longer (MEDIUM-LOW: the names, no table holds the link; a parent
# with several projectiles sets off several, an UNDERCOUNT). No stem fits: the quickest special move of the monster is the
# most it can do ("at_most", LOW), never more than PoB's rate. A move without an animation in the files counts at its cooldown, a
# charge at its start's and end's animations (the run between them comes on top); for the "at_most", one whose animation
# has no length in the files goes by the table's use time. A skill that goes off on the monster's own
# death ("death": the id says OnDeath / DeathMortar / DeathExplode, and PoB's authors name them "Death Explosion", "Death
# Mortar") has no time. Left alone, the monster having no timed move: the time PoB gives.
KIND = re.compile(r"^(?:MPS|MPW|MPA|GPS|GPA|EAS|EAA|EDS|EGS|GS|GT|GA|TB|TC|CGE|EG|SO|SSM|DTT|MAAS|MAS|MD)(?=[A-Z])")
PART = re.compile(r"(?:Impact|Explosion|Explode|Damage|Nova|Burst|Blast|Trigger|Projectile|Proj|Ground|Hit|_+|\d+)$")
TURN = re.compile(r"Turn(?:\d|Around|$)|Patrol")
STAND_IN = 1000  # ms: PoB's use time for a skill without one (CastTime 1000)
ON_DEATH = re.compile(r"OnDeath|Death(?:Mortar|Expl)")


def stem(sid: str) -> str:
    """A monster skill id without its kind (GS, EAS, ...) and the name of its part (Impact, Explosion, ...)."""
    sid = KIND.sub("", sid)
    while len(cut := PART.sub("", sid)) >= 6 and cut != sid:
        sid = cut
    return sid


def parent_of(sid: str, others: list[str]) -> list[str]:
    """The skills among `others` whose id shares `sid`'s stem, else those whose stem begins its stem or the other way round."""
    me = stem(sid)
    return [s for s in others if stem(s) == me] or [
        s for s in others if min(len(stem(s)), len(me)) > 7 and (me.startswith(stem(s)) or stem(s).startswith(me))]


def build(snapshot: Path, pob_src: Path) -> dict:
    spectres = pob_blocks((pob_src / "Data" / "Spectres.lua").read_text(encoding="utf-8"), "minions")
    skills: dict[str, str] = {}
    for f in sorted((pob_src / "Data" / "Skills").glob("*.lua")):  # (a spectre's list names minion.lua skills too)
        for k, v in pob_blocks(f.read_text(encoding="utf-8"), "skills").items():
            skills.setdefault(k, v)
    varieties = {str(r.get("Id") or "").lower(): r for r in table(snapshot, "MonsterVarieties")}
    animations = table(snapshot, "Animation")
    effect_rows, actives = table(snapshot, "GrantedEffects"), table(snapshot, "ActiveSkills")
    effects = {str(r.get("Id") or ""): r for r in effect_rows}
    cooldowns: dict[int, int] = {}
    for r in table(snapshot, "GrantedEffectsPerLevel"):
        cooldowns[r.get("GrantedEffect")] = max(cooldowns.get(r.get("GrantedEffect"), 0), int(r.get("Cooldown") or 0))
    triggered: dict[str, dict[str, dict]] = {}  # (MON1: the triggered sub-skills' times)
    rows: dict[str, dict[str, dict]] = {}
    missing: dict[str, dict[str, str]] = {}
    amd_cache: dict[str, dict] = {}
    own_times: dict[str, dict] = {}  # (U308: the monsters without an attack time)
    too_fast: dict[str, dict[str, dict]] = {}
    known = sorted(float(x) for b in spectres.values() for x in re.findall(r"\battackTime = ([\d.]+)", b) if float(x) > 0)
    stand_in = round(known[len(known) // 2] * 1000) if known else 1000
    for mid, mbody in sorted(spectres.items()):
        at = re.search(r"\battackTime = ([\d.]+)", mbody)
        attack_ms = round(float(at.group(1)) * 1000) if at else None
        block = re.search(r"\bskillList = \{(.*?)\}", mbody, re.S)
        carried = []  # (every skill: the monster default is 1, Monster.ot; see EVERY SKILL above)
        for sid in re.findall(r'"([^"]+)"', block.group(1)) if block else []:
            body = skills.get(sid) or ""
            if body and BASE_TIME_STAT not in body and sid not in carried:
                carried.append(sid)
        if at and not attack_ms:  # (U308: the stand-in, until an animation says better below)
            own_times[mid] = {"ms": stand_in, "stand_in": True}
            attack_ms = stand_in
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

        def played(idx: int | None) -> tuple[str, str | None, bool, str]:
            """(the action, its animations, whether the stance's own block names them, the action the .act names) of an
            Animation row, along its Mainhand_AnimationKey fallbacks."""
            first, name, seen = "", "", []
            while idx is not None and idx not in seen:
                seen.append(idx)
                name = str(animations[idx].get("Id") or "")
                first = first or name
                own = (stance_block or {}).get(name)
                if anim := own or acts[""].get(name):
                    return name if name == first else f"{first} -> {name}", anim, bool(own), name
                idx = animations[idx].get("Mainhand_AnimationKey")
            return first, None, False, name

        if mid in own_times:  # (its basic attack: the first of PoB's list that is one, by its own action, else the default Melee)
            for sid in re.findall(r'"([^"]+)"', block.group(1)):
                if sid.startswith("MeleeAtAnimationSpeed") and sid in effects:
                    own = effects[sid].get("Animation")
                    _, anim, _, _ = played(MELEE_ROW if own is None else own)
                    if anim and (got := anim_ms(anim, lengths)):
                        own_times[mid], attack_ms = {"ms": got[0], "skill": sid, "anim": anim}, got[0]
                        break
        quickest, untimed = [], {}  # (its attacks' shortest animations; the table times of those with none)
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
            if is_attack and attack_ms and "castTimeOverridesAttackTime" not in body:
                untimed[sid] = attack_ms
            action, anim, from_stance, name = played(idx)
            if not anim:
                miss[sid] = f"its action {action} (and its fallbacks) is in no block of the .act"
                continue
            if not rig:
                miss[sid] = f"{action} -> {anim}: the .ao names no rig.amd"
                continue
            got = anim_ms(anim, lengths)
            if got is None:
                miss[sid] = f"{action} -> {anim}: no length in {rig}"
                continue
            if is_attack:
                quickest.append(got[2])
                untimed.pop(sid, None)
            default_ms = None  # (R105-16: the stance is the spectre's STARTING stance, LOW-MEDIUM; the default block a row)
            if from_stance and acts[""].get(name):
                if plain := anim_ms(acts[""][name], lengths):
                    default_ms = plain[0]
            ct = re.search(r"\bcastTime = ([\d.]+)", body)
            cast_ms = round(float(ct.group(1)) * 1000) if ct else None
            if is_attack and "castTimeOverridesAttackTime" not in body:
                table_ms, kind = attack_ms, "attack"
            else:
                table_ms, kind = cast_ms, "attack (castTime)" if is_attack else "spell"
            if not table_ms:
                miss[sid] = f"{action} -> {anim}: PoB gives it no use time (castTime 0)"
                continue
            rows.setdefault(mid, {})[sid] = {"action": action, "anim": anim, "ms": got[0], "loop": got[1],
                                             "stance": stance if from_stance else "", "table_ms": table_ms,
                                             "kind": kind, "carries_stat": STAT in body,
                                             "default_action": default,
                                             "basic": default or bool(re.search(r'^\tname = "Basic Attack', body, re.M)),
                                             **({"default_ms": default_ms} if default_ms else {})}
        moves, strikes, unknown = {}, set(), {}  # (strikes: no special move: a plain blow, a turn on the spot, blowing itself up) (MON1: every skill of the monster, those PoB lacks too: its animation, or its cooldown if longer)
        for at_row in var.get("GrantedEffects") or []:
            effect = effect_rows[at_row]
            kind = str(actives[effect["ActiveSkill"]].get("Id") or "") if effect.get("ActiveSkill") is not None else ""
            anim = played(effect["Animation"])[1] if effect.get("Animation") is not None else None
            got = anim_ms(anim, lengths) if anim else None
            sid, pause = str(effect["Id"]), cooldowns.get(at_row, 0)
            ms = got[0] if got else 0
            if not ms and sid.startswith(("MPW", "MPA")):  # (a shot by the default Melee action; a GA is set off itself)
                ms = (rows.get(mid) or {}).get(sid, {}).get("ms", 0)
            if not ms and kind == "table_charge":
                ends = [anim_ms(a, lengths) for a in (acts[""].get("ChargeStart"), acts[""].get("ChargeEnd")) if a]
                ms = sum(e[0] for e in ends if e)
            if not ms and (sid in miss or pause < STAND_IN):  # (set off itself; or a pause too short to say how often)
                if effect.get("Animation") is not None and kind != "melee" and "suicide" not in kind and not TURN.search(sid):
                    unknown[sid] = max(int(effect.get("CastTime") or 0), pause) or STAND_IN  # (a move of its own, its length not found)
                continue
            if ms := max(ms, pause):
                moves[sid] = ms
                if kind == "melee" or "suicide" in kind or TURN.search(sid):
                    strikes.add(sid)
        special = {**{s: ms for s, ms in moves.items() if s not in strikes}, **unknown} or moves
        for sid, why in miss.items():
            if "a triggered sub-skill" not in why and not ON_DEATH.search(sid):
                continue
            ct = re.search(r"\bcastTime = ([\d.]+)", skills[sid])
            table_ms = attack_ms if re.search(r"SkillType\.Attack\]\s*=\s*true", skills[sid]) else round(float(ct.group(1)) * 1000) if ct else 0
            if ON_DEATH.search(sid):
                triggered.setdefault(mid, {})[sid] = {"how": "death", "table_ms": table_ms}
            elif table_ms and (by := parent_of(sid, list(moves))):
                quick = min(by, key=lambda s: moves[s])
                triggered.setdefault(mid, {})[sid] = {"how": "by", "by": quick, "ms": moves[quick], "table_ms": table_ms}
            elif table_ms and special and min(special.values()) > table_ms:
                quick = min(special, key=lambda s: special[s])
                triggered.setdefault(mid, {})[sid] = {"how": "at_most", "by": quick, "ms": special[quick], "table_ms": table_ms}
        if not miss:
            del missing[mid]
        if slow := {sid: {"table_ms": ms, "ms": min(quickest)} for sid, ms in untimed.items() if quickest and ms < min(quickest)}:
            too_fast[mid] = slow
    listed = {sid for had in (rows, missing) for v in had.values() for sid in v}
    corpse = {sid: cooldowns.get(i, 0) for i, r in enumerate(effect_rows) if (sid := str(r.get("Id") or "")) in listed
              and r.get("ActiveSkill") is not None and "detonate_dead" in str(actives[r["ActiveSkill"]].get("Id"))}
    return {"snapshot": snapshot.name, "pob": pob_src.parent.name, "stat": STAT, "monsters": rows,
            "missing": missing, "triggered": triggered, "corpse_skills": corpse, "attack_times": own_times, "stand_in_ms": stand_in, "too_fast": too_fast}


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
    times = {"snapshot": data["snapshot"], "stand_in_ms": data["stand_in_ms"],
             "ms": {mid: row["ms"] for mid, row in data["attack_times"].items() if not row.get("stand_in")}}
    out.with_name("attack_times.json").write_text(json.dumps(times, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    n = sum(len(v) for v in data["monsters"].values())
    m = sum(len(v) for v in data["missing"].values())
    print(f"{out}: {n} monster skills timed, {m} missing ({snap.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
