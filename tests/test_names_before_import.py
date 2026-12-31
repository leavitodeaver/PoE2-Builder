"""(OLD1, 31 Dec) A name that a function uses before an import further down in the SAME function makes it its own: "UnboundLocalError:
cannot access local variable". 227abf745 did that to Assumptions.models with `missing6`, so every score on the real Path of Building
stopped, while all quick tests passed: none of them runs that function. Python's own compiler knows which reads may come first."""
import dis
from pathlib import Path

import builder.search

ROOT = Path(builder.search.__file__).resolve().parent


def early_reads(code) -> list[str]:
    """"<function>: <name> at line N" for each name that the function imports itself, but reads further up."""
    out, imported, first, importing, line = [], {}, {}, False, code.co_firstlineno
    for at, step in enumerate(dis.get_instructions(code)):
        line = step.positions.lineno or line if step.positions else line
        if step.opname in ("IMPORT_NAME", "IMPORT_FROM"):
            importing = True
        elif step.opname.startswith("STORE_FAST"):
            for name in step.argval if isinstance(step.argval, tuple) else (step.argval,):
                first.setdefault(name, at)
                if importing and step.opname == "STORE_FAST":
                    imported.setdefault(name, at)
            importing = False
        elif step.opname == "LOAD_FAST_CHECK" and step.argval not in first:
            out.append((step.argval, line))
    said = [f"{code.co_name}: {name} at line {n}" for name, n in dict(reversed(out)).items() if name in imported]
    for part in code.co_consts:
        if hasattr(part, "co_code"):
            said += early_reads(part)
    return said


def test_the_check_sees_the_mistake():
    bad = "from os import path\ndef f(x):\n    a = path.join(x)\n    if x:\n        from os import path\n        a = path.join(a)\n    return a\n"
    good = "from os import path\ndef f(x, path=None):\n    if path is None:\n        from os import path\n    return path.join(x)\n"
    assert early_reads(compile(bad, "bad", "exec")) == ["f: path at line 3"]
    assert early_reads(compile(good, "good", "exec")) == []


def test_no_function_of_the_search_reads_a_name_before_its_own_import():
    said = []
    for path in sorted(ROOT.glob("*.py")):
        said += [f"{path.name}: {row}" for row in early_reads(compile(path.read_text(encoding="utf-8"), path.name, "exec"))]
    assert said == []
