r"""ENGINE3 (PLAN area H): record golden recordings of what the search asks PoB, for a set of builds, and (optionally) the
PoB-vs-PoB checks: a live shadow (a second PoB answering the same calls beside the first) and a second recording made in
a fresh process (the determinism check). Boots PoB: run it through the probe server, one slot, small batches:

    python tools/probe.py POE2T196xx 10 "ENGINE: ENGINE3 golden" -- uv run python -X utf8 tools/engine2/record_golden.py \
        --builds 2b75b,2b75d --shadow --twice

with UV_NO_SYNC=1, UV_PROJECT_ENVIRONMENT=C:\PROJECTS\PoE2 Builder\.venv and PYTHONPATH=<this worktree>.

What is recorded per build (builder/engine2/tables/golden_builds.tsv names the builds and their sources), each session on
its own freshly booted engine, as benchmarks/gate4.py scores a reference:
  * "request": gate4's derivation of the request from the build (loadXml, the boss preset, facts, the keystones,
    reference_request), its own-config score (own_config_dps), and damage_main_group where the saved main deals nothing;
  * "fair": gate4.fair_reference: the build scored as the search scores its own builds (Search.settle, the conditions
    round, play choices, press rates, uptimes: the calls the search makes).
A saved search result (source result:...) is recorded as ONE session, "fresh": inner.fresh_score with the result's own
request and skeleton (what finalize_task runs on an exported code).
Writes <out>/<name>.golden.json.zst and <out>/run.json (what ran, how long, peak memory).
--shadow: the "fair" session goes through a ShadowEngine whose second engine is another PoB (PoB vs PoB): its differences
  go to <out>/<name>.shadow.jsonl (none are expected but PoB's proven run-to-run orders, pob_nondeterminism.tsv).
--twice: after recording, the same builds are recorded again by a NEW process (its own Lua hash seeds, its own
  Python hash seed) into <out>/second/, for tools/engine2/golden_check.py determinism.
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
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "benchmarks"))

import builder  # noqa: E402

print("builder from", builder.__file__, flush=True)

from builder.engine2 import golden  # noqa: E402
from builder.engine2.builds import load_builds  # noqa: E402

DEFAULT_OUT = ROOT / "scratch" / "engine3" / "golden"


def peak_mb() -> float:
    try:
        from builder.pob.pool import process_memory
        return process_memory(os.getpid()) / 1e6
    except Exception:
        return 0.0


def record_result(entry, shadow_log: Path | None) -> golden.Recording:
    """A saved search result: one session "fresh" on a fresh engine, inner.fresh_score with the result's OWN request and
    skeleton (finalize_task's rescore of an exported code: the search's way), not gate4's derived request."""
    from builder.request.schema import BuildRequest
    from builder.search.context import make_payload
    from builder.search.inner import fresh_score
    from builder.pob.engine import PobEngine

    doc = entry.result()
    xml = entry.xml()
    started = time.perf_counter()
    request = BuildRequest(**doc["request"])
    rec = golden.Recording({"name": entry.name, "source": entry.source, "family": entry.family,
                            "xml_sha256_16": golden.xml_digest(xml), "request": doc["request"],
                            "skeleton": doc["skeleton"], "main_skill": doc["skeleton"].get("main_skill"),
                            "saved_dps": doc.get("dps")}, golden.code_identity())
    engine = PobEngine()
    recorder = golden.Recorder(engine, "fresh")
    target, second = _shadowed(recorder, entry, shadow_log)
    try:
        rec.build["fresh_dps"] = fresh_score(target, make_payload(request), doc["skeleton"], xml)
    finally:
        _unshadow(rec, target, second)
        engine.close()
    rec.sessions.extend(recorder.sessions)
    rec.build["seconds"] = {"all": round(time.perf_counter() - started, 1)}
    return rec


def _shadowed(recorder, entry, shadow_log):
    if shadow_log is None:
        return recorder, None
    from builder.engine2.shadow import ShadowEngine
    from builder.pob.engine import PobEngine

    second = PobEngine()
    return ShadowEngine(recorder, second, log=shadow_log, build=entry.name), second


def _unshadow(rec, target, second) -> None:
    if second is None:
        return
    target.flush()
    rec.build["shadow"] = {"calls": target.index, "diffs": len(target.result.diffs),
                           "unexplained": len(target.result.unexplained()), "native_errors": target.native_errors,
                           "compared": {k: v for k, v in target.result.compared.items() if v}}
    second.close()


def record_build(entry, shadow_log: Path | None) -> golden.Recording:
    if entry.source.startswith("result:"):
        return record_result(entry, shadow_log)
    import gate4
    from builder.pob import codes
    from builder.pob.engine import PobEngine
    from builder.request.constraints import FACT_FIELDS, main_skill
    from builder.data import GameData

    xml = entry.xml()
    started = time.perf_counter()
    rec = golden.Recording({"name": entry.name, "source": entry.source, "family": entry.family,
                            "xml_sha256_16": golden.xml_digest(xml)}, golden.code_identity())
    # -- the request, as gate4.main derives it (its own engine) --
    engine = PobEngine()
    recorder = golden.Recorder(engine, "request")
    try:
        recorder.call("loadXml", xml=xml)
        if gate4.bosses is not None:
            recorder.call("setConfig", vars=gate4.boss_vars())
        facts = recorder.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
        tree_keystones = set(GameData().keystones)
        keystones = sorted(p["name"] for p in facts["passives"] if p["type"] == "Keystone" and p["name"] in tree_keystones)
        request = gate4.reference_request(entry.name, facts, keystones)
        own = gate4.own_config_dps(recorder, request)
        main_group = None
        if own <= 0:
            main_group, _tried = gate4.damage_main_group(recorder, entry.name, keystones)
            facts = recorder.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
            request = gate4.reference_request(entry.name, facts, keystones)
            own = gate4.own_config_dps(recorder, request)
    finally:
        engine.close()
    rec.sessions.extend(recorder.sessions)
    rec.build["request"] = request.model_dump(mode="json", exclude_none=True)
    rec.build["main_skill"] = main_skill(facts)
    rec.build["main_group"] = main_group
    rec.build["own_config_dps"] = own
    request_seconds = time.perf_counter() - started
    # -- the fair score, as the search scores its own builds (a fresh engine) --
    engine = PobEngine()
    recorder = golden.Recorder(engine, "fair")
    target, second = _shadowed(recorder, entry, shadow_log)
    try:
        fair = gate4.fair_reference(target, xml, request, main_group=main_group)
    finally:
        _unshadow(rec, target, second)
        engine.close()
    rec.sessions.extend(recorder.sessions)
    rec.build["fair_dps"] = fair["dps"]
    rec.build["fair_short"] = fair["short"]
    rec.build["seconds"] = {"request": round(request_seconds, 1), "all": round(time.perf_counter() - started, 1)}
    return rec


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--builds", required=True, help="comma-separated names from golden_builds.tsv")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--shadow", action="store_true")
    parser.add_argument("--twice", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    wanted = [n.strip() for n in args.builds.split(",") if n.strip()]
    entries = {e.name: e for e in load_builds()}
    missing = [n for n in wanted if n not in entries]
    if missing:
        print(f"not in golden_builds.tsv: {missing}")
        return 2
    rows = []
    for name in wanted:
        started = time.perf_counter()
        log = out / f"{name}.shadow.jsonl" if args.shadow else None
        if log is not None and log.exists():
            log.unlink()
        try:
            rec = record_build(entries[name], log)
        except Exception as error:
            import traceback
            traceback.print_exc()
            rows.append({"name": name, "error": f"{type(error).__name__}: {error}"})
            continue
        path = golden.save(rec, out / f"{name}.golden.json.zst")
        row = {"name": name, "file": str(path), "bytes": path.stat().st_size, "calls": rec.call_count(),
               "sessions": {s.name: len(s.calls) for s in rec.sessions}, "fair_dps": rec.build.get("fair_dps"),
               "own_config_dps": rec.build.get("own_config_dps"), "fresh_dps": rec.build.get("fresh_dps"), "seconds": round(time.perf_counter() - started, 1),
               "shadow": rec.build.get("shadow"), "peak_mb": round(peak_mb())}
        rows.append(row)
        print(json.dumps(row), flush=True)
    (out / "run.json").write_text(json.dumps({"rows": rows, "pid": os.getpid(),
                                              "pythonhashseed": os.environ.get("PYTHONHASHSEED")}, indent=1),
                                  encoding="utf-8")
    code = 0 if all("error" not in r for r in rows) else 1
    if args.twice:
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        env.pop("PYTHONHASHSEED", None)
        second = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "--builds", args.builds,
                                 "--out", str(out / "second")], env=env)
        code = code or second.returncode
    return code


if __name__ == "__main__":
    sys.exit(main())
