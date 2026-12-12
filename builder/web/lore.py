"""The game's own words for the page's hover cards (UI1 slice 4): GET /api/lore/{kind}/{name}.

Sources (all local, read-only):
- the newest game export, data/game-<build>/tables (builder.data.gamefiles): SkillGems -> GemEffects (a support's
  SupportText) or GrantedEffects -> ActiveSkills (a skill's Description), GemTags, BaseItemTypes, KeywordPopups;
- PoB's dump (GameData): the passive tree's node text, uniques' lines and bases, and gem facts the game tables don't
  name plainly (attribute requirements, the description when a gem isn't in the export).

The game writes keywords as `[Id]` or `[Id|shown text]` (KeywordPopups' Id); the text is passed on as the game wrote
it and the page turns each into a hoverable keyword.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from builder.data import DATA_ROOT, GameData

KINDS = ("gem", "keyword", "passive", "unique", "base")
_VARIANT = re.compile(r"^\{variant:([\d,]+)\}")
_BRACES = re.compile(r"\{[^}]*\}")


def tables_dir(root: Path = DATA_ROOT) -> Path | None:
    """The newest exported game build's tables (data/game-<build id>/tables), or None."""
    found = [p for p in root.glob("game-*") if p.name[5:].isdigit() and (p / "tables" / "KeywordPopups.json").exists()]
    return max(found, key=lambda p: int(p.name[5:])) / "tables" if found else None


def plain(text: str) -> str:
    """The text without keyword markup: "[Fire|Fire] damage" -> "Fire damage"."""
    return re.sub(r"\[([^\]|]+)\|([^\]]+)\]|\[([^\]]+)\]", lambda m: m.group(2) or m.group(3) or m.group(1), text or "")


def unique_lines(raw: str) -> tuple[list[str], list[str]]:
    """(implicit lines, explicit lines) of a PoB unique's text, its selected (current) variant only."""
    lines = raw.splitlines()
    selected = next((ln.split(":", 1)[1].strip() for ln in lines if ln.startswith("Selected Variant:")), None)
    try:
        start = next(i for i, ln in enumerate(lines) if ln.startswith("Implicits:"))
    except StopIteration:
        return [], []
    implicits = int(lines[start].split(":", 1)[1] or 0)
    kept = []
    for line in lines[start + 1:]:
        match = _VARIANT.match(line)
        if match and selected and selected not in match.group(1).split(","):
            continue
        text = _BRACES.sub("", line).strip()
        if text:
            kept.append(text)
    return kept[:implicits], kept[implicits:]


class Lore:
    def __init__(self, data: GameData, root: Path = DATA_ROOT) -> None:
        self.data = data
        self.root = root
        self._lock = threading.Lock()
        self._index: dict[str, dict[str, dict]] | None = None

    # Loading -------------------------------------------------------------------------------------------

    def index(self) -> dict[str, dict[str, dict]]:
        with self._lock:
            if self._index is None:
                self._index = self._build()
            return self._index

    def _build(self) -> dict[str, dict[str, dict]]:
        index: dict[str, dict[str, dict]] = {kind: {} for kind in KINDS}
        folder = tables_dir(self.root)
        tables: dict[str, list] = {}
        if folder is not None:
            for name in ("KeywordPopups", "SkillGems", "GemEffects", "GrantedEffects", "ActiveSkills", "GemTags", "BaseItemTypes"):
                path = folder / f"{name}.json"
                tables[name] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        source = f"game files, build {folder.parent.name[5:]}" if folder is not None else None

        for row in tables.get("KeywordPopups", []):
            if row.get("Id") and row.get("Definition") and row["Id"] != "Test":
                entry = {"kind": "keyword", "name": row.get("Term") or row["Id"], "id": row["Id"],
                         "text": row["Definition"], "source": source}
                index["keyword"].setdefault(row["Id"].lower(), entry)
                index["keyword"].setdefault((row.get("Term") or "").lower(), entry)

        pob_gems = {g["name"].lower(): g for g in self.data.gems if g.get("name")}
        bases = tables.get("BaseItemTypes", [])
        effects, granted, active, tags = (tables.get(n, []) for n in ("GemEffects", "GrantedEffects", "ActiveSkills", "GemTags"))
        for gem in tables.get("SkillGems", []):
            base = bases[gem["BaseItemType"]] if isinstance(gem.get("BaseItemType"), int) and gem["BaseItemType"] < len(bases) else None
            name = (base or {}).get("Name")
            if not name or name.lower() in index["gem"]:
                continue
            entry = {"kind": "gem", "name": name, "source": source, "tags": [], "text": "", "short": ""}
            for effect_id in gem.get("GemEffects") or []:
                effect = effects[effect_id] if effect_id < len(effects) else None
                if not effect:
                    continue
                entry["tags"] = [tags[t]["Name"] for t in effect.get("GemTags") or [] if t < len(tags) and tags[t].get("Name")]
                if effect.get("SupportText"):
                    entry.update(support=True, text=effect["SupportText"])
                else:
                    ge = granted[effect["GrantedEffect"]] if isinstance(effect.get("GrantedEffect"), int) and effect["GrantedEffect"] < len(granted) else None
                    skill = active[ge["ActiveSkill"]] if ge and isinstance(ge.get("ActiveSkill"), int) and ge["ActiveSkill"] < len(active) else None
                    if skill:
                        entry.update(support=False, text=skill.get("Description") or "", short=skill.get("ShortDescription") or "",
                                     icon_dds=skill.get("Icon_DDSFile") or None)
                break
            entry["hover_dds"] = gem.get("UI_Image") or None
            self._gem_facts(entry, pob_gems.get(name.lower()))
            index["gem"][name.lower()] = entry
        for name, gem in pob_gems.items():  # gems PoB knows and this export doesn't
            if name not in index["gem"]:
                entry = {"kind": "gem", "name": gem["name"], "source": "Path of Building", "support": bool(gem.get("support")),
                         "tags": [t.title() for t in gem.get("tags") or [] if t != "support"], "text": gem.get("description") or "", "short": ""}
                self._gem_facts(entry, gem)
                index["gem"][name] = entry

        for node in self.data.tree.get("nodes", []):
            name = node.get("name")
            if not name or not node.get("stats"):
                continue
            kind = node.get("type") or "Normal"
            rank = {"Keystone": 3, "Notable": 2}.get(kind, 1)
            known = index["passive"].get(name.lower())
            if known and known["rank"] >= rank:
                continue
            index["passive"][name.lower()] = {
                "kind": "passive", "name": name, "type": kind if kind != "Normal" else "Passive", "rank": rank,
                "ascendancy": node.get("ascendancy") or None, "lines": node["stats"], "icon_tree": node.get("icon"),
                "source": "the passive tree (Path of Building's export of the game's tree)"}

        for unique in self.data.uniques:
            name = unique.get("name")
            if not name or name.lower() in index["unique"]:
                continue
            implicits, explicits = unique_lines(unique.get("raw") or "")
            index["unique"][name.lower()] = {"kind": "unique", "name": name, "base": unique.get("base"),
                                             "implicits": implicits, "lines": explicits, "source": "Path of Building's unique data"}
        for base in self.data.bases:
            name = base.get("name")
            if name and name.lower() not in index["base"]:
                index["base"][name.lower()] = {
                    "kind": "base", "name": name, "type": base.get("type"),
                    "implicits": [_BRACES.sub("", ln).strip() for ln in (base.get("implicit") or "").splitlines() if ln.strip()],
                    "req": base.get("req") or {}, "source": "Path of Building's base item data"}
        return index

    @staticmethod
    def _gem_facts(entry: dict, pob: dict | None) -> None:
        if not pob:
            return
        entry["req"] = {"str": pob.get("reqStr") or 0, "dex": pob.get("reqDex") or 0, "int": pob.get("reqInt") or 0}
        entry["support"] = bool(pob.get("support")) if "support" not in entry else entry["support"]
        if not entry.get("text") and pob.get("description"):
            entry["text"] = pob["description"]

    # Lookups -------------------------------------------------------------------------------------------

    def get(self, kind: str, name: str) -> dict | None:
        if kind not in KINDS:
            return None
        entry = self.index()[kind].get(name.strip().lower())
        if entry is None and kind == "gem":  # "Fireball Support" / "Support: X" spellings
            entry = self.index()["gem"].get(re.sub(r"^support:\s*|\s+support$", "", name.strip().lower()))
        return {k: v for k, v in entry.items() if k != "rank"} if entry else None

    def keywords(self) -> dict[str, str]:
        """Every keyword's id -> term, for the page to mark keywords in text it already has."""
        return {e["id"]: e["name"] for e in self.index()["keyword"].values()}
