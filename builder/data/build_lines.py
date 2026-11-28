"""The lines a PoB build code carries, for counting which lines real builds use that our numbers don't read (NINJA1).

Decodes a PoB export (base64url + zlib, no PoB engine) and lists, for the active item set, tree spec and skill groups:
- item lines (each with its slot, item name and rarity; header lines such as "Item Level:" and "Implicits: N" dropped,
  PoB's "{crafted}" / "{rune}" style prefixes stripped);
- allocated passive node ids (and the nodes a Timeless jewel conquers are left to the coverage audit's own records);
- gems (name, skill id, support or active, enabled).

`classify(build, report)` looks each line up in the coverage audit's report (data/pob-<commit>/coverage-report.json):
- items: records of the same template, from the item's own name first (a unique), else any item-side record;
- passives: records of the node (node_id) or its name;
- gems: the audit's gem-stat records listing the gem.
A line with no record is "pob" for passives and uniques (the audit's passive / unique records are PoB's gap lists and
the lines it found unread: a line absent from them is one PoB's parser reads; checked: coverage.audit builds passive
records from gaps.json, never-on and no-op sources only) and "unlisted" for other item lines (the audit doesn't hold it:
worth a look, never counted as read).

Source of build codes: codes THE USER pasted (scratch/manager/research/from_user). poe.ninja's builds / character / PoB
endpoints are NOT fetched: poe.ninja's API page (https://poe.ninja/docs/api, read 27 Nov 2026) says they are "not
available for third-party use".
"""

from __future__ import annotations

import html
import re
from collections import defaultdict
from dataclasses import dataclass, field

from builder.pob.codes import decode

HEADER = re.compile(r"^(?:Rarity|Unique ID|Item Level|LevelReq|Implicits|Prefix|Suffix|Quality|Sockets|Radius|"
                    r"Limited to|Selected Variant|Has Alt Variant|League|Catalyst|Talisman Tier|Item Class|Armour|"
                    r"Evasion|Energy Shield|Ward|Spirit|Rune|Variant|Source|Upgrade|Requires|Crafted|Cluster Jewel Skill|"
                    r"Cluster Jewel Node Count|Charm Slots|CatalystQuality|Catalyst Quality|Runic Ward|Quality \([^)]*\)|Requirements):"  # "Key: value" header lines only
                    r"|^Requires Level\b|^(?:Corrupted|Twice Corrupted|Mirrored|Fractured Item|Synthesised Item|"
                    r"Unidentified|Sanctified|Split|Unmodifiable)$")
PREFIX = re.compile(r"^(?:\{[^}]*\})+")
ANOINT = re.compile(r"^Allocates (.+)$")
GRANTS = re.compile(r"^Grants Skill: (?:Level \d+ )?(.+)$")
CODE = re.compile(r"\beN[0-9A-Za-z_\-=]{40,}")


@dataclass
class Build:
    key: str  # a short hash or index, never a character / account name
    class_name: str = ""
    ascendancy: str = ""
    level: int = 0
    main_skill: str = ""
    items: list[dict] = field(default_factory=list)  # {slot, name, rarity, line, implicit}
    nodes: list[int] = field(default_factory=list)
    gems: list[dict] = field(default_factory=list)  # {name, skill_id, support, enabled, group}
    stats: dict[str, float] = field(default_factory=dict)  # PoB's PlayerStat lines as the code carries them


def codes_in(text: str) -> list[str]:
    return CODE.findall(text)


def _attrs(tag: str) -> dict[str, str]:
    return dict(re.findall(r"(\w+)=\"([^\"]*)\"", tag))


def _item_lines(text: str) -> tuple[str, str, list[tuple[str, bool]]]:
    """(rarity, name, [(line, implicit)]) of one <Item> text."""
    raw = [html.unescape(l.strip()) for l in re.sub(r"<ModRange[^>]*/>", "", text).splitlines() if l.strip()]
    rarity = next((l.split(":", 1)[1].strip() for l in raw if l.startswith("Rarity:")), "")
    start = 1 if raw and raw[0].startswith("Rarity:") else 0
    names = raw[start:start + (2 if rarity in ("UNIQUE", "RELIC", "RARE") else 1)]  # RELIC: a foil unique
    name = names[0] if names else ""
    implicits = 0
    lines: list[tuple[str, bool]] = []
    body = raw[start + len(names):]
    seen_implicits = False
    for line in body:
        if m := re.match(r"^Implicits:\s*(\d+)", line):
            implicits, seen_implicits = int(m.group(1)), True
            continue
        if HEADER.match(line):
            continue
        clean = PREFIX.sub("", line).strip()
        if not clean:
            continue
        implicit = seen_implicits and implicits > 0
        if implicit:
            implicits -= 1
        lines.append((clean, implicit or "{implicit}" in line))
    return rarity, name, lines


def parse(code_or_xml: str, key: str) -> Build:
    xml = code_or_xml if code_or_xml.lstrip().startswith("<") else decode(code_or_xml)
    b = Build(key=key)
    if m := re.search(r"<Build\b([^>]*)>", xml):
        a = _attrs(m.group(1))
        b.class_name, b.ascendancy = a.get("className", ""), a.get("ascendClassName", "")
        b.level = int(a.get("level", "0") or 0)
        main_group = int(a.get("mainSocketGroup", "1") or 1)
    else:
        main_group = 1
    for m in re.finditer(r"<PlayerStat stat=\"([^\"]+)\" value=\"([^\"]+)\"", xml):
        try:
            b.stats[m.group(1)] = float(m.group(2))
        except ValueError:
            pass
    texts = {m.group(1): m.group(2) for m in re.finditer(r"<Item id=\"(\d+)\"[^>]*>(.*?)</Item>", xml, re.S)}
    active = re.search(r"<Items\b[^>]*\bactiveItemSet=\"(\d+)\"", xml)
    sets = {m.group(1): m.group(2) for m in re.finditer(r"<ItemSet id=\"(\d+)\"[^>]*>(.*?)</ItemSet>", xml, re.S)}
    body = sets.get(active.group(1)) if active else next(iter(sets.values()), "")
    equipped = {}
    for m in re.finditer(r"<Slot\b([^>]*)/>", body or ""):
        a = _attrs(m.group(1))
        if a.get("itemId", "0") != "0" and a.get("itemId") in texts:
            equipped[a["itemId"]] = a.get("name", "")
    # Jewels sit in tree sockets (<Socket nodeId itemId>), not item-set slots.
    spec = re.search(r"<Spec\b([^>]*)>(.*?)</Spec>", xml, re.S)
    if spec:
        sa = _attrs(spec.group(1))
        b.nodes = [int(n) for n in sa.get("nodes", "").split(",") if n.strip().isdigit()]
        for m in re.finditer(r"<Socket\b([^>]*)/>", spec.group(2)):
            a = _attrs(m.group(1))
            if a.get("itemId", "0") != "0" and a.get("itemId") in texts and int(a.get("nodeId", "0")) in b.nodes:
                equipped.setdefault(a["itemId"], f"Jewel {a.get('nodeId')}")
    for item_id, slot in equipped.items():
        rarity, name, lines = _item_lines(texts[item_id])
        for line, implicit in lines:
            b.items.append({"slot": slot, "name": name, "rarity": rarity, "line": line, "implicit": implicit})
    groups = re.findall(r"<Skill\b([^>]*)>(.*?)</Skill>", xml, re.S)
    for index, (tag, inner) in enumerate(groups, 1):
        ga = _attrs(tag)
        for gm in re.finditer(r"<Gem\b([^>]*)/>", inner):
            a = _attrs(gm.group(1))
            name = html.unescape(a.get("nameSpec", ""))
            support = "Support" in a.get("gemId", "") or a.get("skillId", "").startswith("Support")
            b.gems.append({"name": name, "skill_id": a.get("skillId", ""), "support": support,
                           "enabled": a.get("enabled") == "true" and ga.get("enabled") == "true", "group": index})
            if index == main_group and not support and not b.main_skill:
                b.main_skill = name
    return b


ITEM_CATEGORIES = ("affix", "unique", "base-implicit", "misparse", "never-on", "affix-noop", "unique-noop",
                   "base-implicit-noop")
PASSIVE_CATEGORIES = ("passive", "never-on", "passive-noop", "timeless")


class Index:
    """The coverage report's records, keyed for a build's lines."""

    def __init__(self, report: dict, tree: dict) -> None:
        from builder.ledger.coverage import template

        self.template = template
        self.item_by_template: dict[str, list[dict]] = defaultdict(list)
        self.item_by_source: dict[tuple[str, str], list[dict]] = defaultdict(list)
        self.passive_by_node: dict[str, list[dict]] = defaultdict(list)
        self.passive_by_name: dict[str, list[dict]] = defaultdict(list)
        self.gem_stats: dict[str, list[dict]] = defaultdict(list)
        for r in report["records"]:
            cat = r["category"]
            if cat in ITEM_CATEGORIES and r.get("of", "item") != "passive" and r["source_kind"] not in (
                    "small", "notable", "keystone", "ascendancy", "hidden", "jewel socket"):
                self.item_by_template[r["template"]].append(r)
                self.item_by_source[(r["source"], r["template"])].append(r)
            if cat in PASSIVE_CATEGORIES and (r.get("node_id") is not None or r["source_kind"] in (
                    "small", "notable", "keystone", "ascendancy", "hidden")):
                if r.get("node_id") is not None:
                    self.passive_by_node[str(r["node_id"])].append(r)
                self.passive_by_name[r["group"]].append(r)
            if cat == "gem-stat":
                for gem in r.get("gems") or []:
                    self.gem_stats[gem].append(r)
        self.nodes = {str(n["id"]): n for n in tree["nodes"]} if isinstance(tree["nodes"], list) else \
            {str(k): v for k, v in tree["nodes"].items()}
        self.by_name = {}
        for n in self.nodes.values():  # notables first: "Allocates X" names a notable
            if n.get("name") and (n.get("type") == "Notable" or n.get("name") not in self.by_name):
                self.by_name[n["name"]] = n


def status_of(records: list[dict]) -> str:
    """One status for a line from its records: read when any record reads it (pob / ledger / model), 'none' when
    every record is 'none', 'unreachable' when all are."""
    statuses = {r["status"] for r in records}
    for s in ("pob", "model", "ledger"):
        if s in statuses:
            return s
    return "none" if "none" in statuses else "unreachable"


def item_records(index: Index, name: str, t: str) -> list[dict]:
    """The audit's records of an item line's template: the item's own first, then any; then the same template with its
    last word singular / plural toggled, then any of those ignoring case (a build's "Has (1-3) Charm Slots" against the game's "Has (1-3) Charm Slot":
    NINJA1, the manager 27 Nov 19:55 from COV64)."""
    for form in (t, t[:-1] if t.endswith("s") else t + "s"):
        if recs := index.item_by_source.get((name, form)) or index.item_by_template.get(form):
            return recs
    if not hasattr(index, "item_by_lower"):  # a case-only difference (Voices' "Sockets" against the game's "sockets")
        index.item_by_lower = {}
        for key, recs in index.item_by_template.items():
            index.item_by_lower.setdefault(key.lower(), recs)
    for form in (t, t[:-1] if t.endswith("s") else t + "s"):
        if recs := index.item_by_lower.get(form.lower()):
            return recs
    return []


def classify(build: Build, index: Index) -> list[dict]:
    """Every line of the build with its coverage status and the records behind it."""
    out = []
    for item in build.items:
        line, bonded = item["line"], False
        if line.startswith("Bonded: "):  # active only with an unlock (builder/report/bonded.py decides); its own line
            line, bonded = line[len("Bonded: "):], True
        base = {"kind": "item", "where": item["slot"], "source": item["name"], "rarity": item["rarity"],
                "bonded": bonded}
        t = index.template(line)
        recs = item_records(index, item["name"], t)
        node = index.by_name.get(m.group(1)) if (m := ANOINT.match(line)) else None
        if m and node and not recs:  # an anointed / item-allocated notable ("Allocates X"): its own passive lines.
            # An "Allocates" line the audit holds as an item line (Voices' "Allocates N Sinister Jewel sockets", PoB
            # counts it) or that names no tree node stays an item line (NINJA1, the manager 27 Nov 16:31 from COV63)
            for stat in node.get("stats") or [line]:
                ts = index.template(stat)
                mine = [r for r in index.passive_by_name.get(m.group(1), []) if r["template"] == ts]
                out.append({**base, "kind": "anoint", "source": f"{item['name']} -> {m.group(1)}", "line": stat,
                            "template": ts, "status": status_of(mine) if mine else "pob", "records": mine})
            continue
        if m := GRANTS.match(line):  # a skill the item grants: its stats as a gem's
            for r in index.gem_stats.get(m.group(1), []):
                out.append({**base, "kind": "gem", "where": "granted", "source": m.group(1), "line": r["line"],
                            "template": r["template"], "status": r["status"], "records": [r]})
            continue
        # (an "Allocates X" naming no tree node of our data and no audit record is unlisted even on a unique: it is
        # a notable our tree lacks, never "read" by default)
        status = status_of(recs) if recs else (
            "pob" if item["rarity"] in ("UNIQUE", "RELIC") and not ANOINT.match(line) else "unlisted")
        out.append({**base, "line": line, "template": t, "status": status, "records": recs})
    for node_id in build.nodes:
        node = index.nodes.get(str(node_id))
        if not node:
            continue
        recs = (index.passive_by_node.get(str(node_id)) or []) + [  # never-on records carry the name, not the id
            r for r in index.passive_by_name.get(node.get("name", ""), []) if r.get("node_id") is None]
        for line in node.get("stats") or []:
            t = index.template(line)
            mine = [r for r in recs if r["template"] == t]
            out.append({"kind": "passive", "where": node.get("type", ""), "source": node.get("name", ""),
                        "ascendancy": node.get("ascendancy"), "line": line, "template": t,
                        "status": status_of(mine) if mine else "pob", "records": mine})
    for gem in build.gems:
        if not gem["enabled"]:
            continue
        for r in index.gem_stats.get(gem["name"], []):
            out.append({"kind": "gem", "where": "support" if gem["support"] else "active", "source": gem["name"],
                        "line": r["line"], "template": r["template"], "status": r["status"], "records": [r]})
    return out
