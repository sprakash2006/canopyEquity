"""Issue #9: backend file paths must not depend on the working directory.

Scans backend/ for project folders written as relative paths in code that
touches files: Path("outputs"), open("data/..."), defaults such as
output_dir="outputs", and assignments such as raster = "uploads/latest.tif".
Plain strings in result dictionaries (labels for the API response) are fine.
Use backend.settings (PROJECT_ROOT, DATA_DIR, OUTPUT_DIR, UPLOAD_DIR,
CHECKPOINT_PATH) instead.
"""

import ast
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_FOLDERS = ("outputs", "data", "uploads", "checkpoints", "models", "processed", "weights")


def _is_relative_project_path(node):
    if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        return False
    value = node.value.replace("\\", "/").removeprefix("./")
    return any(value == folder or value.startswith(folder + "/") for folder in PROJECT_FOLDERS)


def _violations(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if name in {"Path", "open"} and node.args and _is_relative_project_path(node.args[0]):
                found.append(node.lineno)
            # name= is a route/mount name (e.g. app.mount(..., name="outputs")), not a path.
            found += [kw.value.lineno for kw in node.keywords
                      if kw.arg != "name" and _is_relative_project_path(kw.value)]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defaults = node.args.defaults + [d for d in node.args.kw_defaults if d is not None]
            found += [d.lineno for d in defaults if _is_relative_project_path(d)]
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and _is_relative_project_path(node.value):
            found.append(node.lineno)
    return sorted(found)


BACKEND_FILES = sorted((PROJECT_ROOT / "backend").rglob("*.py"))


@pytest.mark.parametrize("path", BACKEND_FILES, ids=lambda p: str(p.relative_to(PROJECT_ROOT)))
def test_no_working_directory_relative_paths(path):
    lines = _violations(path)
    assert not lines, (
        f"{path.relative_to(PROJECT_ROOT)} uses a working-directory-relative project path "
        f"on line(s) {lines}; use backend.settings paths instead."
    )


def test_detector_catches_the_old_patterns():
    sample = PROJECT_ROOT / "tests" / "_relative_path_sample.py"
    sample.write_text(
        'from pathlib import Path\n'
        'a = Path("outputs")\n'
        'def f(output_dir="outputs"): pass\n'
        'b = "uploads/latest.tif"\n'
        'Exporter(output_path="outputs/x.tif")\n'
        'ok = {"impact_score": "outputs/impact_score.tif"}\n',  # response label: allowed
        encoding="utf-8",
    )
    try:
        assert _violations(sample) == [2, 3, 4, 5]
    finally:
        sample.unlink()
