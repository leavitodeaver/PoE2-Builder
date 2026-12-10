"""The game's own art and font for the web page, from the user's own game install (UI1 slice 5).

`python -m builder.web.gameart` (or the Settings page's button, or the launcher's first start) exports, read-only,
through the project's game exporter (tools/datamine/export.mjs, the same one builder.data.gamefiles runs):
- the tables that name each thing's art: BaseItemTypes -> ItemVisualIdentity (gems, bases), UniqueStashLayout ->
  Words + ItemVisualIdentity (uniques), SkillGems -> GemEffects -> GrantedEffects -> ActiveSkills (skill icons);
- the DDS textures they name, plus the item-tooltip header pieces and the game's font (Fontin);
then converts each texture to WebP with Pillow (it decodes the BC1 / BC3 / BC7 the game uses; no new package) into
data/game-art-<steam build>/: img/<id>.webp, fonts/<name>.ttf and index.json (name -> image).

The art and font belong to Grinding Gear Games (Fontin: exljbris, licensed to the game). They are extracted on this
PC from the user's own game for the user's own page, kept in data/ (ignored by git) and never committed.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from builder.data import DATA_ROOT

VERSION = 2  # bump when what is extracted or how changes (2: UI2's class and ascendancy illustrations)
TABLES = ["BaseItemTypes", "ItemVisualIdentity", "UniqueStashLayout", "Words", "SkillGems", "GemEffects",
          "GrantedEffects", "ActiveSkills", "Characters", "Ascendancy"]
FONTS = ["fontin-regular.ttf", "fontin-smallcaps.ttf", "fontin-bold.ttf", "fontin-italic.ttf"]
FONT_DIR = "Art/2DArt/Fonts/"
UI_DIR = "Art/Textures/Interface/2D/2DArt/UIImages/InGame/"
# The game's item hover: a header in three pieces per rarity, and its separator line (names checked in the game's index,
# build 26744644: art/textures/interface/2d/2dart/uiimages/ingame/itemsheader*.dds)
UI_PIECES = [f"ItemsHeader{kind}{side}" for kind in ("White", "Magic", "Rare", "Unique", "Gem", "Currency")
             for side in ("Left", "Middle", "Right")] + [f"ItemsSeparator{kind}" for kind in ("White", "Magic", "Rare", "Unique", "Gem")]
ICON_MAX = 96  # longest side of a stored icon, in pixels (item art is up to 2x4 cells of 78 px)
# (UI2) a class's or ascendancy's illustration (Characters / Ascendancy.PassiveTreeImage: the art the game shows for it,
# under Art/2DArt/BaseClassIllustrations), stored this big: cards and headers show it at up to ~260 px
PORTRAIT_MAX = 512
PORTRAIT_DIR = "Art/2DArt/BaseClassIllustrations/"

_lock = threading.Lock()
status: dict = {"state": "idle", "message": "", "done": 0, "total": 0}


class ArtUnavailable(RuntimeError):
    """No game install, no exporter, or the export failed."""


def art_dirs(root: Path = DATA_ROOT) -> list[Path]:
    return sorted((p for p in root.glob("game-art-*") if p.name[9:].isdigit()), key=lambda p: int(p.name[9:]), reverse=True)


def current(root: Path = DATA_ROOT) -> Path | None:
    """The newest finished art folder (its index.json written last), or None. An older VERSION's folder still serves
    (its icons show) until the launcher has extracted this one (ensure_background)."""
    for folder in art_dirs(root):
        try:
            index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(index.get("version"), int) and index["version"] <= VERSION:
            return folder
    return None


def load_index(root: Path = DATA_ROOT) -> dict | None:
    folder = current(root)
    return json.loads((folder / "index.json").read_text(encoding="utf-8")) if folder else None


def image_id(dds: str) -> str:
    return hashlib.sha1(dds.lower().encode()).hexdigest()[:16]


# Which art each thing uses -------------------------------------------------------------------------------------------

def _row(table: list, index) -> dict | None:
    return table[index] if isinstance(index, int) and 0 <= index < len(table) else None


def plan(tables: dict[str, list]) -> dict[str, dict[str, str]]:
    """{"gems": {name: dds}, "skills": {gem name: skill icon dds}, "uniques": {name: dds}, "bases": {name: dds}}."""
    bases, visual = tables["BaseItemTypes"], tables["ItemVisualIdentity"]
    words = tables["Words"]
    out: dict[str, dict[str, str]] = {"gems": {}, "skills": {}, "uniques": {}, "bases": {}, "classes": {}, "ascendancies": {}}

    def art_of(base: dict | None) -> str | None:
        vis = _row(visual, (base or {}).get("ItemVisualIdentity"))
        return (vis or {}).get("DDSFile") or None

    for gem in tables["SkillGems"]:
        base = _row(bases, gem.get("BaseItemType"))
        name = (base or {}).get("Name")
        if not name:
            continue
        if art_of(base):
            out["gems"].setdefault(name, art_of(base))
        for effect_id in gem.get("GemEffects") or []:
            effect = _row(tables["GemEffects"], effect_id)
            granted = _row(tables["GrantedEffects"], (effect or {}).get("GrantedEffect"))
            skill = _row(tables["ActiveSkills"], (granted or {}).get("ActiveSkill"))
            if skill and skill.get("Icon_DDSFile"):
                out["skills"].setdefault(name, skill["Icon_DDSFile"])
                break
    for unique in tables["UniqueStashLayout"]:
        word = _row(words, unique.get("WordsKey"))
        vis = _row(visual, unique.get("ItemVisualIdentityKey"))
        if word and word.get("Text") and vis and vis.get("DDSFile"):
            out["uniques"].setdefault(word["Text"], vis["DDSFile"])
    # (UI2) every class and ascendancy the game names, with its illustration; the game's unused rows ("[DNT-UNUSED]",
    # Disabled) left out. A 1.0 class or ascendancy appears here once its art is in the game files
    for group, table in (("classes", "Characters"), ("ascendancies", "Ascendancy")):
        for row in tables.get(table) or []:
            name, path = row.get("Name") or "", row.get("PassiveTreeImage") or ""
            if name and not name.startswith("[") and not row.get("Disabled") and path.startswith(PORTRAIT_DIR):
                out[group].setdefault(name, path)
    for base in bases:
        name = base.get("Name")
        path = art_of(base)
        # equipment, flasks, charms, jewels, runes and soul cores: what the builder shows (not hideout or effects art)
        if name and path and path.startswith("Art/2DItems/") and not path.startswith(("Art/2DItems/Hideout", "Art/2DItems/Effects")):
            out["bases"].setdefault(name, path)
    return out


# Extracting ----------------------------------------------------------------------------------------------------------

def _set(**fields) -> None:
    status.update(fields)


def _export(request_path: Path, body: dict) -> dict:
    from builder.data.gamefiles import EXPORTER, ROOT, node

    request_path.write_text(json.dumps(body), encoding="utf-8")
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    subprocess.run([str(node()), str(EXPORTER), str(request_path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.PIPE, check=True, cwd=ROOT, creationflags=flags)
    return json.loads((Path(body["out"]) / "export-report.json").read_text(encoding="utf-8"))


def _schema(out: Path) -> Path:
    """The dat-schema: the one the newest table export used (no network)."""
    target = out / "schema.min.json"
    if not target.exists():
        found = sorted(DATA_ROOT.glob("game-*/schema.min.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not found:
            raise ArtUnavailable("no dat-schema yet: run `python -m builder.data.gamefiles` once first")
        shutil.copyfile(found[0], target)
    return target


def _convert(source: Path, target: Path, max_side: int | None) -> bool:
    from PIL import Image

    try:
        with Image.open(source) as image:
            image.load()
            image = image.convert("RGBA")
    except Exception:  # a texture Pillow can't decode is left out; the page shows a placeholder
        return False
    if max_side and max(image.size) > max_side:
        scale = max_side / max(image.size)
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
    image.save(target, "WEBP", quality=90, method=4)
    return True


def extract(root: Path = DATA_ROOT) -> dict:
    """Export and convert everything; returns the index. Raises ArtUnavailable when it can't."""
    from builder.data.gamefiles import GAME, steam_build

    if not GAME.exists():
        raise ArtUnavailable(f"no game install at {GAME} (set POE2_PATH)")
    build, flags = steam_build()
    if flags != "4":
        raise ArtUnavailable("Steam is updating the game; try again when it's done")
    folder = root / f"game-art-{build}"
    work = folder / "export"
    work.mkdir(parents=True, exist_ok=True)
    base = {"game": str(GAME), "schema": str(_schema(work)), "out": str(work), "list": []}

    _set(state="running", message="reading the game's art tables", done=0, total=0, started=time.time())
    report = _export(work / "request-tables.json", {**base, "tables": TABLES, "files": []})
    broken = {name: e["error"] for name, e in report["tables"].items() if e.get("error")}
    if broken:
        raise ArtUnavailable(f"the game's tables changed shape ({', '.join(broken)}): update the dat-schema")
    tables = {name: json.loads((work / "tables" / f"{name}.json").read_text(encoding="utf-8")) for name in TABLES}
    wanted = plan(tables)
    textures = sorted({path for group in wanted.values() for path in group.values()}
                      | {f"{UI_DIR}{piece}.dds" for piece in UI_PIECES})
    fonts = [f"{FONT_DIR}{name}" for name in FONTS]

    _set(message=f"exporting {len(textures)} textures and the game's font")
    report = _export(work / "request-files.json", {**base, "tables": [], "files": textures + fonts})

    images = folder / "img"
    images.mkdir(exist_ok=True)
    (folder / "fonts").mkdir(exist_ok=True)
    converted: dict[str, str] = {}
    _set(message="converting textures", total=len(textures))
    for count, path in enumerate(textures, 1):
        source = work / "files" / path
        if source.exists():
            file = f"{image_id(path)}.webp"
            side = None if path.startswith(UI_DIR) else PORTRAIT_MAX if path.startswith(PORTRAIT_DIR) else ICON_MAX
            if (images / file).exists() or _convert(source, images / file, side):
                converted[path] = file
        if count % 50 == 0:
            _set(done=count)
    font_files = {}
    for path in fonts:
        source = work / "files" / path
        if source.exists():
            shutil.copyfile(source, folder / "fonts" / Path(path).name)
            font_files[Path(path).stem] = Path(path).name

    index = {
        "version": VERSION, "build": build, "extracted_at": time.time(),
        "notice": "Art and font © Grinding Gear Games, extracted from your own game install for local use only.",
        **{group: {name: converted[path] for name, path in entries.items() if path in converted} for group, entries in wanted.items()},
        "ui": {piece: converted[f"{UI_DIR}{piece}.dds"] for piece in UI_PIECES if f"{UI_DIR}{piece}.dds" in converted},
        "fonts": font_files,
        "missing": len(textures) - len(converted),
    }
    (folder / "index.json").write_text(json.dumps(index), encoding="utf-8")  # last: it marks the folder finished
    shutil.rmtree(work / "files", ignore_errors=True)  # the raw textures; the tables stay for a look
    _set(state="done", message=f"{len(converted)} images and {len(font_files)} font files from build {build}",
         done=len(textures))
    return index


def start(root: Path = DATA_ROOT) -> dict:
    """Extract in a background thread (one at a time); returns the job's status."""
    with _lock:
        if status["state"] == "running":
            return dict(status)
        _set(state="running", message="starting", done=0, total=0)

    def job() -> None:
        try:
            extract(root)
        except (ArtUnavailable, OSError, subprocess.CalledProcessError, SystemExit, ValueError) as error:
            detail = error.stderr.decode(errors="replace")[-300:] if isinstance(error, subprocess.CalledProcessError) and error.stderr else ""
            _set(state="error", message=f"{error} {detail}".strip())

    threading.Thread(target=job, daemon=True, name="game-art").start()
    return dict(status)


def ensure_background(root: Path = DATA_ROOT) -> None:
    """At the launcher's start: extract once if there's no art yet and the game is installed (quietly otherwise)."""
    from builder.data.gamefiles import GAME

    folder = current(root)
    old = folder is not None and (load_index(root) or {}).get("version") != VERSION  # (UI2: a newer VERSION extracts again)
    if (folder is None or old) and GAME.exists() and (Path(__file__).resolve().parents[2] / "tools" / "datamine" / "node_modules").exists():
        start(root)


if __name__ == "__main__":
    result = extract()
    print(f"{sum(len(result[g]) for g in ('gems', 'skills', 'uniques', 'bases', 'classes', 'ascendancies', 'ui'))} images, "
          f"{len(result['fonts'])} fonts, {result['missing']} textures not converted -> {current()}")
