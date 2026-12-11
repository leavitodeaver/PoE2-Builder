r"""ENGINE2 (10 Dec 2026): record PoB's parse of every item-mod source's lines ONCE, through the probe server:

    python tools/probe.py POE2T19551 10 "ENGINE: ENGINE2 mod parse" -- uv run python -X utf8 tools/engine2/probe_mods.py

(UV_NO_SYNC=1, UV_PROJECT_ENVIRONMENT=C:\PROJECTS\PoE2 Builder\.venv, PYTHONPATH=<this worktree>.) For each source of
tools/engine2/derive_mods.py: tests/fixtures/engine2/<src>/lines.json -> <src>/pob_parse.json with `full` (the
bridge's parseMod, every modifier and tag field: what ENGINE1 recorded), `raw` (PoB's own parseMod, kept only where it
differs) and `changed_by` (the bridge.lua wrappers that change a text). Same Lua as probe_tree.py.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import builder  # noqa: E402
from probe_tree import LUA  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "engine2"
SOURCES = ("exclusive", "jewel", "corrupted", "runes")


def main() -> None:
    print("builder from", builder.__file__, flush=True)
    from builder.pob.engine import PobEngine
    started = time.time()
    eng = PobEngine()
    eng.lua.run(LUA, "engine2_parse")
    chain = eng.call("engine2Wrappers")["chain"]
    pin = json.loads((ROOT / "engine" / "pob-pin.json").read_text(encoding="utf-8"))
    for src in sys.argv[1:] or SOURCES:
        lines = json.loads((FIX / src / "lines.json").read_text(encoding="utf-8"))
        full, raw, changed = {}, {}, {}
        for i in range(0, len(lines), 200):
            for res in eng.call("engine2Parse", lines=lines[i:i + 200])["results"]:
                full[res["line"]] = res["full"]
                if res["changed_by"]:
                    changed[res["line"]], raw[res["line"]] = res["changed_by"], res["raw"]
        out = {"pob_pin": pin, "builder_file": builder.__file__, "recorded": time.strftime("%Y-%m-%d %H:%M:%S"),
               "how": "modLib.parseMod (bridge-wrapped: full; PoB's own where it differs: raw)", "wrappers": chain,
               "lines": len(lines), "missing": [t for t in lines if t not in full], "full": full, "raw": raw,
               "changed_by": changed}
        (FIX / src / "pob_parse.json").write_text(json.dumps(out, indent=0, sort_keys=True), encoding="utf-8")
        print(f"{src}: {len(full)} texts, unsupported {sum(1 for v in full.values() if not v['supported'])}, "
              f"bridge changes {len(changed)}; {time.time() - started:.1f}s", flush=True)
    eng.close()


if __name__ == "__main__":
    main()
