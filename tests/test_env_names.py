"""Issue #22: the Gemini model variable in .env.example is the one the code reads."""

import ast
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPORT_LLM = ROOT / "backend" / "report_engine" / "report_llm.py"


def _resolver():
    """Load resolve_model_name without importing report_llm (it needs
    google-genai and runs as a script)."""
    tree = ast.parse(REPORT_LLM.read_text(encoding="utf-8"))
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "resolve_model_name")
            or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "DEFAULT_MODEL" for t in n.targets))]
    namespace = {"os": os}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(REPORT_LLM), "exec"), namespace)
    return namespace["resolve_model_name"], namespace["DEFAULT_MODEL"]


@pytest.mark.parametrize("env, expected", [
    ({}, "DEFAULT"),
    ({"GEMINI_REPORT_MODEL": ""}, "DEFAULT"),              # copied empty line
    ({"GEMINI_REPORT_MODEL": "  "}, "DEFAULT"),
    ({"GEMINI_MODEL": "gemini-old-name"}, "gemini-old-name"),   # old documented name still works
    ({"GEMINI_REPORT_MODEL": "gemini-x", "GEMINI_MODEL": "gemini-old-name"}, "gemini-x"),
])
def test_model_name_resolution(env, expected):
    resolve, default = _resolver()
    assert resolve(env) == (default if expected == "DEFAULT" else expected)


def test_env_example_names_are_read_by_the_code():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    names = set(re.findall(r"^([A-Z][A-Z0-9_]+)=", example, re.M))
    code = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (ROOT / "backend").rglob("*.py"))
    frontend = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (ROOT / "frontend" / "src").rglob("*.js*"))
    unread = sorted(n for n in names if f'"{n}"' not in code and n not in frontend)
    assert unread == [], f".env.example documents variables nothing reads: {unread}"
