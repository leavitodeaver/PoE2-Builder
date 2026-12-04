"""(SEARCH59; AUDIT56 A56-1 / A56-6 (a)) benchmarks\\ scripts import THEIR OWN copy's builder: run from a frozen copy as
`python benchmarks/<script>.py`, `import builder` otherwise came from the folder the .venv's editable install names.
Pure: no PoB engine starts."""
import ast
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BENCH = REPO / "benchmarks"


def _top_builder_import_line(tree: ast.Module) -> int | None:
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "builder":
            return node.lineno
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "builder" for a in node.names):
            return node.lineno
    return None


def _root_insert_line(tree: ast.Module) -> int | None:
    for node in tree.body:
        if isinstance(node, ast.Expr) and "sys.path.insert(0" in ast.unparse(node) and "__file__" in ast.unparse(node):
            return node.lineno
    return None


def test_every_benchmark_script_inserts_its_root_before_builder():
    missing = []
    for path in sorted(BENCH.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        first = _top_builder_import_line(tree)
        if first is None:
            continue
        insert = _root_insert_line(tree)
        if insert is None or insert > first:
            missing.append(path.name)
    assert missing == []


def test_gate4_imports_its_own_builder_ahead_of_another_on_the_path(tmp_path):
    # a decoy builder package first on the path stands for the folder the .venv's editable install names
    decoy = tmp_path / "decoy" / "builder"
    decoy.mkdir(parents=True)
    (decoy / "__init__.py").write_text("raise ImportError('the decoy builder was imported')\n", encoding="utf-8")
    code = (f"import sys; sys.path.insert(0, {str(tmp_path / 'decoy')!r}); sys.path.insert(0, {str(BENCH)!r}); "
            "import gate4; print(gate4.code_root())")
    out = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr[-2000:]
    assert Path(out.stdout.strip().splitlines()[-1]).resolve() == (REPO / "builder").resolve()
