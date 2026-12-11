r"""ENGINE3 (PLAN area H): record golden recordings of what the search asks PoB, for a set of builds, and the PoB-vs-PoB
checks. Boots PoB: run it through the probe server, one slot, small batches:

    python tools/probe.py POE2T196xx 10 "ENGINE: ENGINE3 golden" -- uv run python -X utf8 tools/engine2/record_golden.py \
        --builds spark_stormweaver --twice --budget-min 8

with UV_NO_SYNC=1, UV_PROJECT_ENVIRONMENT=C:\PROJECTS\PoE2 Builder\.venv and PYTHONPATH=<this worktree>.

This process is only a DRIVER (no builder import, no PoB): each recording runs in its own child process (`--child`),
one after another, each holding ONE PoB engine at a time (POE2T19600: one process holding two engines and every
answer passed the probe server's 2 GB). Before each child the driver checks --budget-min (default 8): what doesn't
fit is skipped and named, so the probe ends inside the server's minutes.

What a child records per build (builder/engine2/tables/golden_builds.tsv names the builds), each session on a freshly
booted engine:
  * a gate / benchmark build: "request" (gate4.main's derivation of the request from the build: loadXml, the boss
    preset, facts, keystones, reference_request; own_config_dps; damage_main_group where the saved main deals nothing)
    and "fair" (gate4.fair_reference: the build scored as the search scores its own builds);
  * a saved search result (source result:...): "fresh" (inner.fresh_score with the result's own request and skeleton,
    what finalize_task runs on an exported code).
Writes <out>/<name>.golden.json.zst; <out>/run-<n>.json says what ran, how long, the memory.

--twice: each build is then recorded AGAIN by a new child (its own Lua and Python hash seeds) into <out>/second/, and
  that child's engine is a LIVE SHADOW: builder/engine2/shadow.ShadowEngine with the real PoB as the primary and a
  golden.Player of the first recording as the second engine, so every call is compared as it happens (PoB vs PoB:
  <out>/second/<name>.shadow.jsonl), and golden_check.py determinism lists every output the two runs differ on.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "scratch" / "engine3" / "golden"
MODDUMP = Path(__file__).resolve().with_name("moddump.lua")


# -- the child: one build, one engine at a time ------------------------------------------------------------------------

def _memory_mb() -> float:
    try:
        from builder.pob.pool import process_memory
        return round(process_memory(os.getpid()) / 1e6)
    except Exception:
        return 0.0


class Run:
    """One recording: its sessions (one shared text table), each on its own engine, optionally shadowed against a
    first recording's session of the same name."""

    def __init__(self, entry, against: Path | None, shadow_log: Path | None, mods: bool = True) -> None:
        from builder.engine2 import golden

        self.golden = golden
        self.entry = entry
        self.texts = golden.Texts()
        self.raw: list = []
        self.first = golden.load(against) if against else None
        self.shadow_log = shadow_log
        self.shadow: dict = {}
        self.dump_mods = mods
        self.mods: list = []  # golden.ModDump: PoB's modifier store after each loadXml and at each session's end

    def engine(self, session: str):
        """A fresh PoB, recorded; shadowed by the first recording's session when there is one."""
        from builder.pob.engine import PobEngine

        pob = PobEngine()
        recorder = self.golden.Recorder(pob, session, texts=self.texts)
        if self.dump_mods:
            # (bridge.engine3ModDump, added at run time; run and called on the PoB itself, never through the Recorder:
            # it is not a call the search makes, so the call script and the shadow's pairing stay as they were)
            pob.lua.run(MODDUMP.read_text(encoding="utf-8"), "engine3_moddump")
            recorder.after = lambda rec, index, method: (
                self.dump(pob, session, index, f"after {method}") if method == "loadXml" else None)
        self.raw.extend(recorder.raw)
        if self.first is None:
            return pob, recorder
        from builder.engine2.shadow import ShadowEngine

        player = self.golden.Player(self.first.session(session))
        shadow = ShadowEngine(recorder, player, log=self.shadow_log, build=self.entry.name)
        self.shadow[session] = shadow
        return pob, shadow

    def dump(self, pob, session: str, index: int, label: str) -> None:
        self.mods.append(self.golden.ModDump(session, index, label, pob.call("engine3ModDump")))

    def done(self, pob, session: str) -> None:
        if self.dump_mods:
            last = next((len(r) - 1 for r in self.raw if r.name == session), -1)
            self.dump(pob, session, last, "end")
        pob.close()
        shadow = self.shadow.get(session)
        if shadow is not None:
            shadow.flush()
            self.shadow[session] = {"calls": shadow.index, "diffs": len(shadow.result.diffs),
                                    "unexplained": len(shadow.result.unexplained()),
                                    "player_errors": shadow.native_errors,
                                    "compared": {k: v for k, v in shadow.result.compared.items() if v}}


def record_result(run: Run, build: dict) -> None:
    from builder.request.schema import BuildRequest
    from builder.search.context import make_payload
    from builder.search.inner import fresh_score

    doc = run.entry.result()
    xml = run.entry.xml()
    build.update({"request": doc["request"], "skeleton": doc["skeleton"], "main_skill": doc["skeleton"].get("main_skill"),
                  "saved_dps": doc.get("dps")})
    pob, engine = run.engine("fresh")
    try:
        build["fresh_dps"] = fresh_score(engine, make_payload(BuildRequest(**doc["request"])), doc["skeleton"], xml)
    finally:
        run.done(pob, "fresh")


def record_reference(run: Run, build: dict) -> None:
    sys.path.insert(1, str(ROOT / "benchmarks"))
    import gate4
    from builder.data import GameData
    from builder.request.constraints import FACT_FIELDS, main_skill

    xml = run.entry.xml()
    started = time.perf_counter()
    pob, engine = run.engine("request")
    try:
        engine.call("loadXml", xml=xml)
        if gate4.bosses is not None:
            engine.call("setConfig", vars=gate4.boss_vars())
        facts = engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
        tree_keystones = set(GameData().keystones)
        keystones = sorted(p["name"] for p in facts["passives"] if p["type"] == "Keystone" and p["name"] in tree_keystones)
        request = gate4.reference_request(run.entry.name, facts, keystones)
        own = gate4.own_config_dps(engine, request)
        main_group = None
        if own <= 0:
            main_group, _tried = gate4.damage_main_group(engine, run.entry.name, keystones)
            facts = engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
            request = gate4.reference_request(run.entry.name, facts, keystones)
            own = gate4.own_config_dps(engine, request)
    finally:
        run.done(pob, "request")
    build.update({"request": request.model_dump(mode="json", exclude_none=True), "main_skill": main_skill(facts),
                  "main_group": main_group, "own_config_dps": own,
                  "request_seconds": round(time.perf_counter() - started, 1)})
    pob, engine = run.engine("fair")
    try:
        fair = gate4.fair_reference(engine, xml, request, main_group=main_group)
    finally:
        run.done(pob, "fair")
    build.update({"fair_dps": fair["dps"], "fair_short": fair["short"]})


def child(name: str, out: Path, against: Path | None, mods: bool = True) -> int:
    sys.path.insert(0, str(ROOT))
    import builder

    print("builder from", builder.__file__, flush=True)
    from builder.engine2 import golden
    from builder.engine2.builds import load_builds

    entry = {e.name: e for e in load_builds()}[name]
    started = time.perf_counter()
    shadow_log = out / f"{name}.shadow.jsonl" if against else None
    if shadow_log is not None and shadow_log.exists():
        shadow_log.unlink()
    run = Run(entry, against, shadow_log, mods)
    xml = entry.xml()
    build = {"name": entry.name, "source": entry.source, "family": entry.family, "xml_sha256_16": golden.xml_digest(xml),
             "pid": os.getpid(), "pythonhashseed": os.environ.get("PYTHONHASHSEED")}
    (record_result if entry.source.startswith("result:") else record_reference)(run, build)
    build["seconds"] = round(time.perf_counter() - started, 1)
    if run.shadow:
        build["shadow"] = run.shadow
    path = golden.write(golden.dumps_raw(build, golden.code_identity(), run.raw, run.mods), out / f"{name}.golden.json.zst")
    row = {"name": name, "file": str(path), "bytes": path.stat().st_size, "texts": len(run.texts.texts),
           "sessions": {r.name: len(r) for r in run.raw}, "mod_dumps": [[m.session, m.at, m.label, mod_count(m.dump)] for m in run.mods], "memory_mb_end": _memory_mb(),
           **{k: build.get(k) for k in ("fair_dps", "own_config_dps", "fresh_dps", "seconds", "shadow")}}
    print("ROW " + json.dumps(row, default=str), flush=True)
    return 0


def mod_count(dump) -> int:
    from builder.engine2.compare import mod_rows

    return sum(len(rows) for rows in mod_rows(dump).values())


# -- the driver ------------------------------------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--builds", required=True, help="comma-separated names from golden_builds.tsv")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--twice", action="store_true")
    parser.add_argument("--second-only", action="store_true",
                        help="only the second (shadowed) run of each build, against its first recording already in --out")
    parser.add_argument("--budget-min", type=float, default=8.0)
    parser.add_argument("--no-mods", action="store_true", help="no modifier-store dumps (PLAN §3.3's first level)")
    parser.add_argument("--child", help=argparse.SUPPRESS)
    parser.add_argument("--against", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = Path(args.out).resolve()  # (absolute: a child chdirs into PoB's src/ when its engine boots; POE2T19610 wrote a relative --out there)
    out.mkdir(parents=True, exist_ok=True)
    if args.child:
        return child(args.child, out, Path(args.against) if args.against else None, mods=not args.no_mods)
    started = time.time()
    wanted = [n.strip() for n in args.builds.split(",") if n.strip()]
    plan = []
    for n in wanted:  # (each build's two runs back to back: a cut-off budget still leaves whole pairs)
        if not args.second_only:
            plan.append((n, out, None))
        if args.twice or args.second_only:
            plan.append((n, out / "second", out / f"{n}.golden.json.zst"))
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    env.pop("PYTHONHASHSEED", None)  # (each child its own Python hash seed, as two separate search runs have)
    rows, skipped, code = [], [], 0
    for name, folder, against in plan:
        spent = (time.time() - started) / 60
        if spent > args.budget_min:
            skipped.append({"name": name, "folder": str(folder), "why": f"{spent:.1f} min spent of --budget-min {args.budget_min}"})
            continue
        if against is not None and not against.exists():
            skipped.append({"name": name, "folder": str(folder), "why": "its first recording is missing"})
            continue
        folder.mkdir(parents=True, exist_ok=True)
        command = [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "--builds", name, "--out", str(folder),
                   "--child", name] + (["--against", str(against)] if against else []) + (["--no-mods"] if args.no_mods else [])
        t0 = time.time()
        done = subprocess.run(command, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        sys.stdout.write(done.stdout[-4000:])
        if done.returncode:
            sys.stdout.write(done.stderr[-4000:])
            code = done.returncode
        row = next((json.loads(line[4:]) for line in done.stdout.splitlines() if line.startswith("ROW ")), None)
        rows.append({"name": name, "folder": str(folder), "exit": done.returncode, "wall": round(time.time() - t0, 1),
                     "row": row})
        print(f"driver: {name} -> {folder.name}: exit {done.returncode}, {time.time() - t0:.0f} s", flush=True)
    report = {"rows": rows, "skipped": skipped, "minutes": round((time.time() - started) / 60, 2)}
    (out / f"run-{int(started)}.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    print("driver: " + json.dumps({"skipped": skipped, "minutes": report["minutes"]}), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
