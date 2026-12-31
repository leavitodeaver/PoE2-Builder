"""(PBEXPORT1) PoB's game data (src/Data) regenerated from the 1.0 game files with PoB's own export scripts, so 1.0
numbers count before PoB ships its 1.0 update (THE USER's 1.0 rule: "never waiting on PoB").

The regenerated files never go into the shared vendor checkout. They sit in an overlay folder,
data/pob-data-1_0/<label>/Data/... (data/ is not committed), holding only the files that differ from PoB's own src/Data,
with a manifest.json (game build, PoB commit, spec used, file list). engine/data10.lua serves PoB's reads of those
files from the overlay (everything else from src/Data as always) in engines started while active():
- the 1.0 rules on (builder.rules10), AND
  - POE2_POB_DATA=1.0 (forced on), or
  - POE2_POB_DATA unset and the overlay's checks passed (THE DEFAULT, the manager's ruling 11 Dec 00:22): its export ran
    clean (every script ok, 0 files missing: written by tools/pbexport/regen_pob_data.py) AND the readiness sweep was
    run on it (recorded with `python -X utf8 -m builder.pob.data10 sweep <label> <report path>`), AND the manager
    approved this very overlay (the manager's ruling 11 Dec 12:13, after it went live by itself 11:44-11:56):
    data/pob-data-1_0/APPROVED, written only by the manager, holds "<label> <stamp>" (`python -X utf8 -m
    builder.pob.data10 approval-line <label>` prints it; it doesn't write it), so no data run or sweep switches the
    overlay on by itself, and a regenerated overlay (new stamp) needs a new approval;
  POE2_POB_DATA=off turns it off whatever the checks say (the fallback);
- an overlay there: POE2_POB_DATA_DIR=<folder holding Data/ and manifest.json>, else the label named in
  data/pob-data-1_0/current.txt. No overlay (today, before release day): off, so nothing changes.
The choice is made when an engine boots (PoB loads its data once, at boot); recorded answers are kept apart by
builder/pob/replay.rules_tag ("-d10-<stamp>").

Making an overlay: tools/pbexport/regen_pob_data.py (PoB's exporter, headless), which calls publish() below.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path

from builder import POB_DIR, ROOT

OUT_DIR = ROOT / "data" / "pob-data-1_0"
APPROVAL_FILE = "APPROVED"  # in OUT_DIR: "<label> <stamp>", written by the manager only (approved())
VARIABLE = "POE2_POB_DATA"  # "1.0": forced on (1.0 rules); "off": off; unset: on once the overlay's checks passed
DIR_VARIABLE = "POE2_POB_DATA_DIR"  # a folder holding Data/ and manifest.json; "off" = none
STUBS_FILE = "stubs.tsv"  # the skills the overlay ADDS (stub_new_skills.lua): template, effect id, gem name, kind
MONSTERS_FILE = "monsters.tsv"  # (MON1) every monster looked at, whether a player can have it and why not (stub_new_monsters.lua)


_MANIFESTS: dict = {}  # (PBEXPORT8) path -> ((mtime_ns, size), manifest dict, stamp or None)


def _manifest_entry(folder: Path) -> list | None:
    """(PBEXPORT8, 17 Dec) manifest.json read once per file version, not per call. replay.rules_tag() runs on EVERY PoB
    bridge call and read + parsed the 87 KB manifest (and re-hashed it for stamp_of) four times a call: 8 ms a call, a
    test's minutes on a busy PC (POE2T29505's runaway, test_a_rare_dueling_wand_is_tried_for_its_spellslinger 2555 s).
    Keyed on the file's mtime and size, so a re-written manifest (the sweep's checks, a re-made overlay) is read anew."""
    path = folder / "manifest.json"
    try:
        info = path.stat()
    except OSError:
        return None
    key = (info.st_mtime_ns, info.st_size)
    entry = _MANIFESTS.get(str(path))
    if entry is None or entry[0] != key:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        entry = [key, data, None]
        _MANIFESTS[str(path)] = entry
    return entry


def manifest(folder: Path | None = None) -> dict:
    folder = folder if folder is not None else overlay_dir()
    if folder is None:
        return {}
    entry = _manifest_entry(folder)
    return dict(entry[1]) if entry is not None else {}


def checks_passed(folder: Path | None = None) -> bool:
    """The overlay's export ran clean (checks.export == "ok": every script ok, 0 files missing) and the readiness
    sweep was recorded on it (checks.sweep). (PBEXPORT2, AUDIT78) An overlay with stubs also needs its stub
    classification to have run ("stub_mappings" "ok", A67-136: else the borrowed statMaps are missing) and liveness data
    for its game build (live_json_path, A67-137: else every stub-added gem stays out of the search), both read here too,
    so a manifest written before those checks existed can't pass on its "export" alone."""
    info = manifest(folder)
    checks = info.get("checks") or {}
    if checks.get("export") != "ok" or not checks.get("sweep"):
        return False
    if info.get("stubs"):
        if info.get("stub_mappings") != "ok":
            return False
        if not live_json_path(info.get("game_build") or "?").is_file():
            return False
    return True


def live_json_path(build: str) -> Path:
    """data/game-<build>/live.json (builder.data.gamefiles / liveness): the liveness verdicts the overlay's stub gems need."""
    return ROOT / "data" / f"game-{build}" / "live.json"


def wanted() -> bool:
    from builder import rules10

    if not rules10.on():
        return False
    setting = os.environ.get(VARIABLE, "").strip().lower()
    if setting == "1.0":
        return True
    if setting:  # "off" (or anything else): off
        return False
    return checks_passed() and approved()


def approved(folder: Path | None = None) -> bool:
    """The manager's approval marker (OUT_DIR/APPROVED) names this overlay: its first line is "<label> <stamp>" with the
    overlay folder's name and its current stamp_of(), so an approval doesn't carry over to a re-made overlay."""
    folder = folder if folder is not None else overlay_dir()
    if folder is None:
        return False
    try:
        raw = (OUT_DIR / APPROVAL_FILE).read_bytes()
    except OSError:
        return False
    # (AUDIT83 A80-28) the marker may be saved by any editor or shell: PowerShell 5.1's Out-File / ">" write UTF-16 with a
    # BOM, Set-Content the ANSI codepage, others UTF-8 with or without a BOM. Read each; anything unreadable is "not
    # approved" (fail closed), never an exception out of wanted() / active() (that broke every 1.0 engine start).
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ("utf-16",)
    else:
        encodings = ("utf-8-sig", "cp1252")
    for encoding in encodings:
        try:
            words = raw.decode(encoding).replace("\x00", "").strip().splitlines()[0].split()
        except (ValueError, IndexError):
            continue
        return words == [folder.name, stamp_of(folder)]
    return False


def approved_dir() -> Path | None:
    """(REL11, A67-577) The overlay folder the APPROVED marker names, whatever current.txt or the switches say (None: no
    marker, or its folder is gone): the last build the manager switched to, for builder/live_build.py."""
    try:
        raw = (OUT_DIR / APPROVAL_FILE).read_bytes()
    except OSError:
        return None
    text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig", errors="replace")
    words = text.replace("\x00", "").split()
    path = OUT_DIR / words[0] if words else None
    return path if path is not None and (path / "manifest.json").is_file() else None


def overlay_dir() -> Path | None:
    """The overlay folder in use (holding Data/ and manifest.json), or None."""
    override = os.environ.get(DIR_VARIABLE, "").strip()
    if override.lower() == "off":
        return None
    if override:
        path = Path(override)
    else:
        current = OUT_DIR / "current.txt"
        if not current.is_file():
            return None
        path = OUT_DIR / current.read_text(encoding="utf-8").strip()
    return path if (path / "manifest.json").is_file() and (path / "Data").is_dir() else None


_HOLD_LOCK = threading.Lock()
_HOLD: dict = {"searches": 0, "set": False}


@contextlib.contextmanager
def held():
    """(REL11, A67-577) One overlay for a whole search: a search starts several engine pools, so an approval written while it
    ran would have scored its last steps on the new patch and its first on the old. While any search of this process
    runs, the overlay in use when the first one started stands: named in the two switches (POE2_POB_DATA,
    POE2_POB_DATA_DIR), which every engine worker started meanwhile takes over, and builder/live_build.py's folder follows.
    Nothing is set when a switch is already set by hand or no overlay is in use."""
    with _HOLD_LOCK:
        by_hand = os.environ.get(VARIABLE) or os.environ.get(DIR_VARIABLE)
        folder = overlay_dir() if not _HOLD["searches"] and not by_hand and active() else None
        if folder is not None:
            os.environ[VARIABLE], os.environ[DIR_VARIABLE] = "1.0", str(folder)
            _HOLD["set"] = True
        _HOLD["searches"] += 1
    try:
        yield
    finally:
        with _HOLD_LOCK:
            _HOLD["searches"] -= 1
            if not _HOLD["searches"] and _HOLD["set"]:
                _HOLD["set"] = False
                os.environ.pop(VARIABLE, None)
                os.environ.pop(DIR_VARIABLE, None)


def active() -> bool:
    """wanted() and an overlay folder in use. (GEMR37, the manager 19 Dec 17:32) memoised by what it reads (_memo):
    ~4 ms a call live, paid by every model-call reader (stealth.channel_keeps_stealth)."""
    return _memo("active", lambda: wanted() and overlay_dir() is not None)


# (GEMR37, the manager 19 Dec 17:32; PBEXPORT8's inbox told first) active() and pob_data_file() read the live overlay
# files (current.txt, manifest.json, the APPROVED marker) on every call, ~4 ms. A memo holds each answer keyed by what
# they read: the environment settings (POE2_POB_DATA, POE2_POB_DATA_DIR, POE2_RULES, POE2_TREE), OUT_DIR, and the
# modification stamps of current.txt, the APPROVED marker and the overlay's manifest.json (_file_stamps: three stats,
# current.txt's text re-read only when its stamp moves), so a changed setting, a re-made overlay or a new approval is
# seen at once (PBEXPORT1's tests). Bypassed whenever any function they call is not the module's own (PBEXPORT9
# 026448640's rule for tag(): the 16 test sites that replace data10.active / overlay_dir / wanted still follow). tag() is
# unchanged.
_MEMO: dict = {}
_CURRENT: dict = {}


def _mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return -1


# (PERF193) Over the real data folder the three files' stamps are read at most this often, as replay.rules_tag's are (PBEXPORT11's
# window, by the same setting): thousands of active() / pob_data_file() calls in an engine's set-up cost 4.9 of 63 processor seconds
# in file checks (POE2T37731). A stand-in folder (a test's) is checked on every call, and a changed setting is seen at once.
_REAL_OUT_DIR = OUT_DIR
_STAMPS: dict = {}  # {"key": (OUT_DIR, POE2_POB_DATA_DIR), "at": when read, "stamps": them}


def _file_stamps() -> tuple:
    from builder.pob import replay  # (replay imports this module)

    key, now = (str(OUT_DIR), os.environ.get(DIR_VARIABLE, "")), time.monotonic()
    if OUT_DIR == _REAL_OUT_DIR and _STAMPS.get("key") == key and now - _STAMPS["at"] < replay.TAG_RECHECK_SECONDS:
        return _STAMPS["stamps"]
    stamps = _read_stamps()
    _STAMPS.update(key=key, at=now, stamps=stamps)
    return stamps


def _read_stamps() -> tuple:
    current = OUT_DIR / "current.txt"
    cur = _mtime(current)
    override = os.environ.get(DIR_VARIABLE, "").strip()
    if override and override.lower() != "off":
        folder: Path | None = Path(override)
    elif override.lower() == "off" or cur < 0:
        folder = None
    else:
        key = (str(OUT_DIR), cur)
        if key not in _CURRENT:
            try:
                _CURRENT[key] = OUT_DIR / current.read_text(encoding="utf-8").strip()
            except OSError:
                _CURRENT[key] = None
        folder = _CURRENT[key]
    return (cur, _mtime(OUT_DIR / APPROVAL_FILE), _mtime(folder / "manifest.json") if folder is not None else -1,
            str(folder))


def _memo(name, compute):
    if not (active is _ACTIVE and stamp is _STAMP and wanted is _WANTED and overlay_dir is _OVERLAY_DIR
            and checks_passed is _CHECKS and approved is _APPROVED):
        return compute()
    key = (name, os.environ.get(VARIABLE, ""), os.environ.get(DIR_VARIABLE, ""), os.environ.get("POE2_RULES", ""),
           os.environ.get("POE2_TREE", ""), str(OUT_DIR), _file_stamps())
    if key not in _MEMO:
        if len(_MEMO) > 4096:
            _MEMO.clear()
        _MEMO[key] = compute()
    return _MEMO[key]


def tag() -> str:
    """(PBEXPORT8, 17 Dec) "-d10-" + stamp() when active(), else "": replay.rules_tag()'s part, run on every PoB bridge
    call. The same answer as `("-d10-" + stamp()) if active() else ""`, with the overlay folder resolved once, not four
    times (21 file-system calls a bridge call before; a test test_pbexport8_data10_tag.py holds them equal)."""
    from builder import rules10

    # (PBEXPORT9, found by PERF185's memo test) the inlined path reads neither active() nor stamp(): where a test (or
    # anything) has replaced either (16 test sites patch data10.active), the plain expression, so the tag follows it
    if active is not _ACTIVE or stamp is not _STAMP:
        return ("-d10-" + stamp()) if active() else ""
    if not rules10.on():
        return ""
    setting = os.environ.get(VARIABLE, "").strip().lower()
    if setting and setting != "1.0":
        return ""
    folder = overlay_dir()
    if folder is None:
        return ""
    if setting != "1.0" and not (checks_passed(folder) and approved(folder)):
        return ""
    return "-d10-" + stamp_of(folder)


def pob_data_file(relative: str) -> Path:
    """(GAP4, 11 Dec) The file under PoB's Data/ that PoB itself reads for `relative` (e.g. "Misc.lua",
    "Skills/spectre.lua"): the active overlay's copy where it holds one (engine/data10.lua's rule: the overlay's files,
    everything else from src/Data), else vendor PoB's. Python readers of PoB's data files go through this, so over the
    1.0 overlay they read the numbers PoB uses (a reader of the vendor copy read 0.5's: e.g. mechd10's Bleed base 900
    against the overlay's 1800 would have doubled Bleed a second time). (GEMR37) memoised (_memo's note)."""
    return _memo(("file", relative), lambda: _pob_data_file(relative))


def _pob_data_file(relative: str) -> Path:
    if active():
        folder = overlay_dir()
        candidate = folder / "Data" / relative if folder is not None else None
        if candidate is not None and candidate.is_file():
            return candidate
    return Path(POB_DIR) / "src" / "Data" / relative


def stamp() -> str:
    """A short stamp of the overlay in use: its manifest without "checks" (so recording the sweep doesn't move the
    dump folder or the recorded answers' tag; the data's own files and labels do). "" without one."""
    folder = overlay_dir()
    return stamp_of(folder) if folder is not None else ""


def stamp_of(folder: Path) -> str:
    """stamp() of the overlay in <folder>."""
    entry = _manifest_entry(folder)
    if entry is not None and entry[2] is not None:
        return entry[2]
    data = {k: v for k, v in (entry[1] if entry is not None else {}).items() if k != "checks"}
    value = hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()[:8]
    if entry is not None:
        entry[2] = value
    return value


_ACTIVE, _STAMP = active, stamp  # (PBEXPORT9) the module's own two, for tag()'s "replaced?" check
_WANTED, _OVERLAY_DIR, _CHECKS, _APPROVED = wanted, overlay_dir, checks_passed, approved  # (GEMR37: _memo's guard)


def publish(regenerated_src: Path, label: str, info: dict, pob_dir: Path = POB_DIR, make_current: bool = True) -> Path:
    """Copy every file under <regenerated_src>/Data that differs from PoB's own src/Data (or is new) into
    data/pob-data-1_0/<label>/Data, write manifest.json (info + the file list), and name it in current.txt."""
    base = Path(pob_dir) / "src" / "Data"
    src = Path(regenerated_src) / "Data"
    out = OUT_DIR / label
    if out.exists():
        shutil.rmtree(out)
    files = []
    for path in sorted(src.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(src)
        ref = base / rel
        if ref.is_file() and ref.stat().st_size == path.stat().st_size and ref.read_bytes() == path.read_bytes():
            continue
        target = out / "Data" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        files.append({"path": "Data/" + rel.as_posix(), "bytes": path.stat().st_size, "new": not ref.is_file(),
                      "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:16]})
    (out / "Data").mkdir(parents=True, exist_ok=True)
    stubs = Path(regenerated_src).parent / "pbexport1_stubs.tsv"  # tools/pbexport/stub_new_skills.lua's list
    if stubs.is_file():
        shutil.copy2(stubs, out / STUBS_FILE)
    monsters = Path(regenerated_src).parent / MONSTERS_FILE  # (MON1) stub_new_monsters.lua's list: who can be had, why not
    if monsters.is_file():
        shutil.copy2(monsters, out / MONSTERS_FILE)
    manifest = dict(info, label=label, files=files)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    if make_current:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "current.txt").write_text(label + "\n", encoding="utf-8")
    return out


def dump_suffix() -> str:
    """The PoB data dump's folder suffix (builder.data.data_dir): "-d10-<stamp>" while an overlay is active, so a dump
    of the regenerated data never overwrites, or is read as, the dump of PoB's own."""
    return ("-d10-" + stamp()) if active() else ""


def _vendor_gem_names(pob_dir: Path = POB_DIR) -> set[str]:
    import re

    text = (Path(pob_dir) / "src" / "Data" / "Gems.lua").read_text(encoding="utf-8")
    return set(re.findall(r'^\t\tname = "([^"]*)",', text, re.M))


_LIVE_TABLE: dict = {}  # {"key": what the last table was read under, "at": when, "table": it}


def _live_table(folder: Path | None = None) -> tuple[str, dict | None]:
    """(the overlay's game build, that build's live.json "gems" or None without one): what live_status and live_entry read, found once
    for the gems asked next (PERF193: stub_gems_not_live asks ~470 in a row, five file checks each, 1 s of an engine's set-up), over
    the real data folder for as long as _file_stamps' window."""
    from builder.pob import replay

    key, now = (str(folder), str(OUT_DIR), os.environ.get(DIR_VARIABLE, ""), live_json_path, manifest), time.monotonic()
    if OUT_DIR == _REAL_OUT_DIR and _LIVE_TABLE.get("key") == key and now - _LIVE_TABLE["at"] < replay.TAG_RECHECK_SECONDS:
        return _LIVE_TABLE["table"]
    build = manifest(folder).get("game_build") or "?"
    path = live_json_path(build)
    table = build, _live_gems(str(path), path.stat().st_mtime_ns) if path.is_file() else None
    _LIVE_TABLE.update(key=key, at=now, table=table)
    return table


def live_status(name: str, folder: Path | None = None) -> str:
    """Our game data's verdict on gem <name> for the overlay's game build: data/game-<build>/live.json (builder.data
    .liveness) "gems"[name]["status"] ("live", "live (inferred)", "deprecated", "dead in files", "unresolved"), or a
    note when there is no verdict (no live.json for that build, or the gem isn't in it)."""
    build, gems = _live_table(folder)
    if gems is None:
        return f"no live.json for game build {build}"
    entry = gems.get(name)  # (asked for each of ~470 stubs a Context: MECHR64)
    return entry.get("status", "?") if entry else f"not in game-{build}/live.json"


# (FIXUP5, the manager's decision 16 Dec 16:34; an OVERCOUNT) A stub skill live only through an ascendancy node
# ("passive: ...") or a unique ("unique: ...") is a real skill but no cut gem: it is offered as a main / secondary skill
# through its source (Context.granted_by covers both), never as a gem. Before, every "live" stub was offered as a gem
# (Kelari's Judgement socketed without its ascendancy), and a regeneration with the 1.0 tree would add 17 more
# (Blades of the Blackguard, the Standards, the Covenants, Sand Blink: scratch/fixup5/live_diff_summary.md).
# The gem sources (liveness.py 226-238): an uncut-gem tier, a lineage support, the support weight, a Runeshape recipe.
# (MISSING13, U270; AUDIT113's A67-683, an OVERCOUNT) The same for every other source that is no gem: a base item, a weapon's
# own attack, a rare's or an essence's mod, another skill. FIXUP5 left those offered as gems, because the search knew no way
# to their items: the Ice Shot request was delivered as a Crushing Earth build with a bow, and that skill is the Druidic
# Staff's own. builder/search/granted_sources.py holds the missing sources now, so each stays choosable through its item
# (checked: tests/test_u270_granted_sources.py, every such skill of game 27643583's live.json).
GEM_SOURCES = ("drops (uncut gem tier", "lineage support", "support the game offers", "crafted from Expedition Remnants")


def live_entry(name: str, folder: Path | None = None) -> dict | None:
    """Our game data's live.json entry for gem <name> (status, sources, ...) for the overlay's game build, or None."""
    return (_live_table(folder)[1] or {}).get(name)


_LIVE_CACHE: dict[tuple[str, int], dict] = {}


def _live_gems(path: str, stamp: int) -> dict:
    """live.json's "gems", read once per file version (the stub sweep asks once per stub)."""
    key = (path, stamp)
    if key not in _LIVE_CACHE:
        _LIVE_CACHE.clear()
        _LIVE_CACHE[key] = json.loads(Path(path).read_text(encoding="utf-8")).get("gems") or {}
    return _LIVE_CACHE[key]


def is_cut_gem(entry: dict | None) -> bool:
    """False when the entry has live.json sources and none is a gem source (GEM_SOURCES): then the skill comes through its
    source (a passive, a unique, a base item, a weapon, a mod, another skill), not as a gem. True when the entry or its
    sources are unknown or empty (the status rule decides alone, as before)."""
    sources = [str(s) for s in (entry or {}).get("sources") or [] if s]
    return not sources or any(s.startswith(GEM_SOURCES) for s in sources)


def no_gem(name: str, folder: Path | None = None) -> str | None:
    """(U270) What gives the skill <name> when no gem does ("base item: Druidic Staff"), else None: a gem, a skill our game data
    doesn't know, or no overlay."""
    if folder is None and not active():
        return None
    entry = live_entry(name, folder)
    return None if is_cut_gem(entry) else "; ".join(str(s) for s in entry["sources"])[:160]


def stub_gems_not_live(folder: Path | None = None) -> dict[str, str]:
    """{gem name: reason} of the gems the active overlay's stubs ADD (stubs.tsv kind "gem") that our game data does not
    mark live (status not "live..."): the search must never offer them (THE USER's rule: Standard-only / drop-disabled
    gems stay out). Read by builder.search.context.gone_gems() under the 1.0 rules. A name PoB itself already has is
    never listed (it isn't the stub's gem). {} when no overlay is active."""
    if folder is None:
        if not active():
            return {}
        folder = overlay_dir()
    path = folder / STUBS_FILE if folder is not None else None
    if path is None or not path.is_file():
        return {}
    own = _vendor_gem_names()
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        cols = line.split("\t")
        if len(cols) < 4 or cols[3] != "gem":
            continue
        name = cols[2].removesuffix(" Support")
        if not name or name in own:
            continue
        status = live_status(name, folder)
        if not status.startswith("live"):
            out[name] = f"added by PBEXPORT1's stub ({cols[1]}); our game data: {status}"
        elif not is_cut_gem(entry := live_entry(name, folder)):
            out[name] = (f"added by PBEXPORT1's stub ({cols[1]}); our game data: {status}, but only granted "
                         f"({'; '.join(entry['sources'])[:160]}), no cut gem: offered through its source, not as a gem")
    return out


def record_sweep(label: str, report: str) -> Path:
    """Record that the readiness sweep was run on overlay <label> (its report's path). With a clean export that
    passes the checks; the overlay becomes the default under the 1.0 rules only once the manager also approves it
    (approved())."""
    import time

    folder = OUT_DIR / label
    data = json.loads(json.dumps(manifest(folder)))  # (PBEXPORT8) a deep copy: manifest()'s cache must not move
    if not data:
        raise SystemExit(f"no overlay manifest in {folder}")
    checks = data.setdefault("checks", {})
    checks["sweep"] = {"report": report, "recorded": time.strftime("%Y-%m-%d %H:%M")}
    (folder / "manifest.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    return folder


def main(argv: list[str] | None = None) -> int:
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 3 and args[0] == "sweep":
        folder = record_sweep(args[1], args[2])
        print(f"sweep recorded on {folder}; checks passed: {checks_passed(folder)} "
              f"(export: {(manifest(folder).get('checks') or {}).get('export')})")
        return 0
    if len(args) == 2 and args[0] == "approval-line":
        folder = OUT_DIR / args[1]
        if not manifest(folder):
            raise SystemExit(f"no overlay manifest in {folder}")
        print(f"{args[1]} {stamp_of(folder)}")
        print(f"(the manager writes this line to {OUT_DIR / APPROVAL_FILE}; checks passed now: {checks_passed(folder)})")
        return 0
    if args == ["status"] or not args:
        folder = overlay_dir()
        print(f"overlay: {folder}; checks: {manifest(folder).get('checks')}; approved: {approved()}; "
              f"active now: {active()}")
        return 0
    print("usage: python -X utf8 -m builder.pob.data10 [status | sweep <label> <readiness report path> | "
          "approval-line <label>]")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
