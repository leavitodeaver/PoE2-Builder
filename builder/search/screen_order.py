"""(SEARCHD8; THE USER, 26 Nov, the adaptive-search rule: "blindly brute-forcing random elements in a build is a stupid
approach ... you have all the mined data from the game ... starting from the prerequisites ... I'm not saying ignore
anything, but weighting the next pick seems like a solid strategy, so long as it's not just picking the same things over
and over"; research/adaptive-search-phase1-draft.md 1.2-1.4) The order of the open main-skill screen (Run.skeletons).

A short run screens only the first share of its setups (SCREEN_SHARE of its time: ~40% of 525 setups in 10 minutes,
under 2% in 1). Before: a seeded shuffle, so every setup had the same chance. Here: a RELEVANCE-WEIGHTED order drawn
from the game's data, never a filter:
- the request's PROFILE: the words of what the request fixes (its ascendancy's passives, its required passives,
  uniques, owned items and augments), matched against the game's own vocabulary (every active skill's skill types and
  gem tags), each match carrying the KeywordPopups definition of the game keywords in those lines one level on (an
  Ignite line brings Ignite's own words: "Fire"); plus its required mechanics and the skill types its required supports
  can support (GrantedEffects.AllowedActiveSkillTypes), as terms directly. Never popularity.
- a candidate's RELEVANCE: the profile's weight on each of its skill types and tags, times how rare the term is among
  the candidates (a term every skill has says nothing), scaled to 0..1.
- the ORDER: weighted draws without replacement (Efraimidis-Spirakis: key u^(1/w)), weight 1 + BOOST x relevance, so a
  setup with no relevance keeps a FLOOR SHARE (it is drawn later on average, never dropped) and no setup is drawn twice.
- (SEARCHD9) the PRIOR: how much damage the game's own tables give each setup's skill (screen_prior), as its place among
  the setups (0..1): weight + PRIOR x place squared. The text relevance says what fits the request, the prior what hits hard.
Behind POE2_SCREEN_RELEVANCE (OFF by default: the plan's rule, each piece tested before it goes on; ON only on THE
USER's call). With it off, or an empty profile, the order is the old seeded shuffle exactly.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from builder.search import screen_prior

SWITCH = "POE2_SCREEN_RELEVANCE"
BOOST = 3.0  # (LOW, a choice: the most relevant setup is drawn ~4x as readily as one with no relevance)
PRIOR = 10.0  # (LOW, a choice: the skill with the most damage in the game's tables is drawn ~11x as readily as one with none;
# squared, so the middle of the list gains a quarter of that)
DIRECT = 3.0  # (LOW: a required mechanic / a required support's skill type outweighs one word in a line)
DEFINITION = 0.5  # (LOW: a keyword's definition, one level on, counts half a word in the request's own lines)
REGION = 20  # (LOW: the class's region of the tree, in passive steps from its start: what a character reaches first)
MARKUP = re.compile(r"\[([^\]|]*\|)?([^\]]*)\]")
BRACES = re.compile(r"^(\{[^}]*\})+")  # (PoB item lines' {range:..} {tags:..} prefixes)


def enabled() -> bool:
    """The switch, read at call time (a gate arm sets it per run)."""
    return os.environ.get(SWITCH, "0") == "1"


@lru_cache(maxsize=1)
def _tables() -> dict[str, list[dict]]:
    """KeywordPopups, GrantedEffects and ActiveSkillType from the live game build's tables (live_build; {} when none)."""
    from builder import live_build

    folder = live_build.game_dir(Path(__file__).resolve().parents[2] / "data", "KeywordPopups")
    if folder is None:
        return {}
    return {name: json.loads((folder / "tables" / f"{name}.json").read_text(encoding="utf-8"))
            for name in ("KeywordPopups", "GrantedEffects", "ActiveSkillType")}


def plain(text: str) -> str:
    """A game text without its [Keyword|shown words] markup."""
    return MARKUP.sub(lambda m: m.group(2), text or "")


COLOURS = frozenset({"strength", "dexterity", "intelligence"})  # (gem tags for a gem's colour, not a mechanic: they'd
# match every "+N to Strength" line)


def canonical(term: str) -> str:
    """A skill type id or gem tag as words: CamelCase split, underscores as spaces, lower case ("RequiresShield" ->
    "requires shield", "grants_active_skill" -> "grants active skill"), so a type and a tag for the same thing meet."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", term or "").replace("_", " ").lower().strip()


def words(term: str) -> list[str]:
    """The ways a canonical term reads in a line: itself, plural, and its last word where the term is a requirement or
    a creation ("requires shield" -> "shield"; "creates minion" -> "minion")."""
    out = [term, term + "s"] if term else []
    parts = term.split()
    if len(parts) > 1 and parts[0] in ("requires", "creates", "summons", "uses"):
        out += [" ".join(parts[1:]), " ".join(parts[1:]) + "s"]
    return out


def keyword_definitions() -> dict[str, str]:
    """{a KeywordPopups term, lower case: its definition, markup stripped}."""
    out: dict[str, str] = {}
    for row in _tables().get("KeywordPopups") or []:
        term, definition = (row.get("Term") or "").strip(), plain(row.get("Definition") or "")
        if term and definition:
            out[term.lower()] = definition
    return out


def support_types(effect_id: str) -> list[str]:
    """The skill types a support can support (GrantedEffects.AllowedActiveSkillTypes, by id)."""
    tables = _tables()
    types = tables.get("ActiveSkillType") or []
    row = next((r for r in tables.get("GrantedEffects") or [] if r.get("Id") == effect_id), None)
    allowed = (row or {}).get("AllowedActiveSkillTypes") or []
    return [types[i]["Id"] for i in allowed if isinstance(i, int) and 0 <= i < len(types)]


def skill_terms(ctx: Any, name: str) -> set[str]:
    """A candidate's vocabulary: its skill types and gem tags (canonical words; not the colour tags)."""
    gem = (getattr(ctx, "gems", None) or {}).get(name) or {}
    types = list(ctx.skill_types(name) or []) if hasattr(ctx, "skill_types") else list(gem.get("skillTypes") or [])
    tags = [canonical(t) for t in gem.get("tags") or [] if t != "support"]
    return {canonical(t) for t in types} | {t for t in tags if t not in COLOURS}


def class_region(tree: dict, class_name: str | None) -> list[tuple[dict, int]]:
    """(notable / keystone, steps from the class's start) within REGION steps of the class's start node, ascendancy nodes
    left out (the tree's links taken both ways)."""
    nodes = {n["id"]: n for n in (tree or {}).get("nodes") or [] if isinstance(n, dict) and "id" in n}
    start = next((c.get("startNode") for c in (tree or {}).get("classes") or [] if c.get("name") == class_name), None)
    if start not in nodes:
        return []
    links: dict[int, set[int]] = {}
    for n in nodes.values():
        for m in n.get("linked") or []:
            if m in nodes and not nodes[m].get("ascendancy") and not n.get("ascendancy"):
                links.setdefault(n["id"], set()).add(m)
                links.setdefault(m, set()).add(n["id"])
    seen, frontier, out = {start: 0}, [start], []
    while frontier:
        nxt = []
        for i in frontier:
            for m in links.get(i, ()):
                if m not in seen and seen[i] + 1 <= REGION:
                    seen[m] = seen[i] + 1
                    nxt.append(m)
                    if nodes[m].get("type") in ("Notable", "Keystone"):
                        out.append((nodes[m], seen[m]))
        frontier = nxt
    return out


def seed_texts(data: Any, code: str | None) -> list[tuple[str, float]]:
    """(line, 1) for a pasted build (an import with no named main runs this screen too: THE USER 28 Nov, "using the
    import as a seed, not a cage"): its allocated passives' lines and its items' lines. [] for no code or one that
    doesn't decode (a share link is resolved later, in Run.resolve_seed: then the profile goes without it)."""
    if not code:
        return []
    try:
        import xml.etree.ElementTree as ET

        from builder.pob import codes

        root = ET.fromstring(codes.decode(code.strip()))
    except Exception:
        return []
    nodes = {n["id"]: n for n in (data.tree or {}).get("nodes") or [] if isinstance(n, dict) and "id" in n}
    out: list[tuple[str, float]] = []
    for spec in root.iter("Spec"):
        for i in (spec.get("nodes") or "").split(","):
            if i.strip().isdigit() and int(i) in nodes:
                out += [(t, 1.0) for t in nodes[int(i)].get("stats") or []]
        break  # (the active spec only)
    for item in root.iter("Item"):
        for line in (item.text or "").splitlines():
            line = BRACES.sub("", line.strip())
            if line and ":" not in line[:24]:
                out.append((line, 1.0))
    return out


def request_texts(ctx: Any, ascendancy: str | None, seed: str | None = None) -> list[tuple[str, float]]:
    """(line, weight) for what the request fixes: its ascendancy's passives, required passives, required / owned uniques
    and the weapon unique, owned items, required augments (each 1); and its class's region of the tree (1 at the start,
    falling to 0 at REGION steps)."""
    data, request = ctx.data, ctx.request
    texts: list[tuple[str, float]] = []
    passives = set(request.require.passives)
    for node in (data.tree or {}).get("nodes") or []:
        if not isinstance(node, dict):
            continue
        if (ascendancy and node.get("ascendancy") == ascendancy) or node.get("name") in passives:
            texts += [(t, 1.0) for t in node.get("stats") or []]
    class_name = getattr(ctx, "class_of", {}).get(ascendancy) if ascendancy else request.class_name
    for node, steps in class_region(data.tree, class_name or request.class_name):
        texts += [(t, 1.0 - steps / (REGION + 1)) for t in node.get("stats") or []]
    uniques = set(request.require.uniques) | set(request.owned_uniques) | (
        {request.weapon_unique} if request.weapon_unique else set())
    for unique in data.uniques or []:
        if unique.get("name") in uniques:
            texts += [(line, 1.0) for line in (unique.get("raw") or "").splitlines() if line and ":" not in line[:24]]
    for item in request.owned_items or []:
        if getattr(item, "wearer", "me") == "squire":  # (SQUIRE2: his item's lines are no help to your skills)
            continue
        texts += [(line, 1.0) for line in str(getattr(item, "text", "") or "").splitlines() if line]
    texts += seed_texts(data, seed if seed is not None else getattr(request, "seed_code", None))
    augments = set(request.require.augments)
    for augment in list(getattr(data, "augments", None) or []) + list(getattr(data, "runes", None) or []):
        if isinstance(augment, dict) and augment.get("name") in augments:
            texts += [(str(v), 1.0) for k, v in augment.items() if k in ("text", "stats", "mods") and v]
    return [(plain(t), w) for t, w in texts]


# (SEARCHD12, from the 2b75e relevance gates POE2T10521 / 10525 / 10529) a word of the skills' vocabulary that, inside a
# longer phrase of the game's, names a different thing, so a line holding the phrase says nothing of the skill:
# "shield" (RequiresShield: the off-hand item) inside "Energy Shield" (its own KeywordPopups keyword: "Energy Shield
# protects your Life by taking damage instead"), and "movement" (the Movement skill type: travel skills) inside
# "Movement Speed" (a stat). Before this, a Witch's region of the tree (Energy Shield notables) gave "requires shield"
# 29.5, the profile's second term, and Shield Wall a relevance of 0.73 on a request with no off-hand.
OTHER_THING = {"shield": re.compile(r"\benergy shield\b", re.I), "movement": re.compile(r"\bmovement speed\b", re.I)}


def other_thing(term: str, line: str) -> str:
    """The line with the OTHER_THING phrases of the term's words taken out (the line itself when it has none)."""
    for word in term.split():
        if word in OTHER_THING:
            line = OTHER_THING[word].sub(" ", line)
    return line


def profile(ctx: Any, ascendancy: str | None, vocabulary: Iterable[str], seed: str | None = None) -> Counter:
    """{term: weight} for the request (see the module's text)."""
    vocab = set(vocabulary)
    patterns = {t: re.compile(r"\b(" + "|".join(re.escape(w) for w in words(t)) + r")\b", re.I)
                for t in vocab if words(t)}
    texts = request_texts(ctx, ascendancy, seed)
    definitions = keyword_definitions()
    counts: Counter = Counter()

    def read(lines: list[tuple[str, float]]) -> None:
        for line, weight in lines:
            for term, pattern in patterns.items():
                if pattern.search(other_thing(term, line)):
                    counts[term] += weight

    read(texts)
    joined = "\n".join(t for t, _ in texts).lower()
    read([(d, DEFINITION) for term, d in definitions.items() if re.search(r"\b" + re.escape(term) + r"\b", joined)])
    request = ctx.request
    for mechanic in request.require.mechanics:
        counts[canonical(mechanic)] += DIRECT
    for name in request.require.supports:
        effect = ((getattr(ctx, "gems", None) or {}).get(name) or {}).get("grantedEffectId") or ""
        for t in support_types(effect):
            counts[canonical(t)] += DIRECT
    return counts


def relevance(ctx: Any, skills: list[str], ascendancy: str | None, seed: str | None = None) -> dict[str, float]:
    """{skill: 0..1} (see the module's text). All 0 when the profile is empty. `seed`: the pasted code once resolved
    (Run.resolve_seed turns a share link into one; the request may still hold the link)."""
    terms = {s: skill_terms(ctx, s) for s in skills}
    df = Counter(t for ts in terms.values() for t in ts)
    n = max(len(skills), 1)
    prof = profile(ctx, ascendancy, df, seed)
    # (a term's weight grows with the log of its count: 145 "damage" lines mustn't drown 3 "shield" ones)
    raw = {s: sum(math.log1p(prof[t]) * math.log(n / df[t]) for t in ts if t in prof and df[t]) for s, ts in terms.items()}
    top = max(raw.values(), default=0.0)
    return {s: (v / top if top > 0 else 0.0) for s, v in raw.items()}


def order(setups: list, skill_of, ctx: Any, ascendancy: str | None, seed: int = 0,
          rel: dict[str, float] | None = None, code: str | None = None, weapon_of=None,
          mixed: bool = False) -> tuple[list, dict[str, float]]:
    """The screen's setups in their order, and each skill's relevance (`rel`: already worked out). `weapon_of`: a setup's
    main-hand item type, for the damage prior (without it, the order is by relevance alone). Off (or no profile and no
    prior): the old seeded shuffle.
    `mixed` (SEARCHB47 row 3; a run on the real clock, the switch not set): the two orders in turn, one setup from the
    game's data, one from the shuffle, none twice. A 10-minute run reads about a tenth of its setups (the Ice Shot request:
    21 of 259 on 3 engines), so by the shuffle alone a tenth of the skills that hit hard or fit the request got a reading.
    Whole, the data's order won on one build and lost on another (SEARCHD12: +76%, -60%, one draw each), so half stays."""
    setups = list(setups)
    if mixed and SWITCH not in os.environ:
        led, rel = _by_data(setups, skill_of, ctx, ascendancy, seed, rel, code, weapon_of)
        drawn = list(range(len(setups)))
        random.Random(seed).shuffle(drawn)
        if led is None:
            return [setups[i] for i in drawn], {}
        turns = [i for pair in zip(led, drawn) for i in pair]
        return [setups[i] for i in dict.fromkeys(turns)], rel
    if not enabled():
        random.Random(seed).shuffle(setups)
        return setups, {}
    led, rel = _by_data(setups, skill_of, ctx, ascendancy, seed, rel, code, weapon_of)
    if led is None:
        random.Random(seed).shuffle(setups)
        return setups, rel
    return [setups[i] for i in led], rel


# (SEARCHB49; POE2T37298, THE USER's Ice Shot request) 2 of the 7 setups that run had time to screen were built around a buff with no
# damage of its own (Mana Remnants, Powered by Verisium). Such setups are drawn after all the others, never dropped. Over all 211
# setups of that request (POE2T37375) the rule puts 54 last (1,128 of 5,380 s); the best of them ranked 226, the 14th best of all 625.
# POE2_SEARCH_SCREEN_DAMAGE_FIRST=0: mixed in, as before
DAMAGE_FIRST = os.environ.get("POE2_SEARCH_SCREEN_DAMAGE_FIRST", "1") != "0"


def damage_first(setups: list, skill_of, gems: dict[str, dict]) -> list:
    """(DAMAGE_FIRST's note) The setups whose main skill may deal damage (required_use.may_deal_damage), then the others, each in the
    order they came."""
    from builder.search.required_use import may_deal_damage

    if not DAMAGE_FIRST:
        return list(setups)
    last = [s for s in setups if not may_deal_damage(gems.get(skill_of(s)))]
    held = {id(s) for s in last}
    return [s for s in setups if id(s) not in held] + last


def _by_data(setups: list, skill_of, ctx: Any, ascendancy: str | None, seed: int, rel: dict[str, float] | None,
             code: str | None, weapon_of) -> tuple[list[int] | None, dict[str, float]]:
    """The setups' places in the data's order (None: the data says nothing of any of them), and each skill's relevance."""
    if rel is None:
        rel = relevance(ctx, sorted({skill_of(s) for s in setups}), ascendancy, code)
    place = screen_prior.ranks(ctx, setups, skill_of, weapon_of) if weapon_of else [0.0] * len(setups)
    if not any(rel.values()) and not any(place):
        return None, rel
    rng = random.Random(seed)
    weights = [1.0 + BOOST * rel.get(skill_of(s), 0.0) + PRIOR * p * p for s, p in zip(setups, place)]
    keyed = [(rng.random() ** (1.0 / w), i) for i, w in enumerate(weights)]
    return [i for _, i in sorted(keyed, key=lambda k: -k[0])], rel
