"""Issue #10: checkpoints must be loaded with torch.load(weights_only=True)."""

import ast
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CODE_DIRS = ("backend", "src", "scripts", "data_scripts")
TOP_LEVEL_SCRIPTS = ("test_model.py",)


def _python_files():
    for folder in CODE_DIRS:
        yield from (PROJECT_ROOT / folder).rglob("*.py")
    for name in TOP_LEVEL_SCRIPTS:
        if (PROJECT_ROOT / name).exists():
            yield PROJECT_ROOT / name


def _unsafe_torch_loads(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    unsafe = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "load" and getattr(node.func.value, "id", "") == "torch"):
            safe = any(kw.arg == "weights_only" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                       for kw in node.keywords)
            if not safe:
                unsafe.append(node.lineno)
    return unsafe


def test_every_torch_load_is_weights_only():
    offenders = {str(p.relative_to(PROJECT_ROOT)): lines
                 for p in _python_files() if (lines := _unsafe_torch_loads(p))}
    assert not offenders, f"torch.load without weights_only=True: {offenders}"


class _Payload:
    """Pickles to a call that would create a marker file when unpickled."""

    def __init__(self, marker):
        self.marker = str(marker)

    def __reduce__(self):
        return (Path.touch, (Path(self.marker),))


def test_booby_trapped_checkpoint_is_refused_without_running_code(tmp_path, monkeypatch):
    from backend.ai_engine import loader as ai_loader

    marker = tmp_path / "code_ran"
    evil = tmp_path / "evil.pth"
    torch.save({"weight": torch.zeros(1), "payload": _Payload(marker)}, evil)

    # Skip building the real network; the load itself is what is tested.
    monkeypatch.setattr(ai_loader, "CanopySegFormer", lambda num_classes: torch.nn.Linear(1, 1))
    model_loader = ai_loader.ModelLoader()
    model_loader.checkpoint = evil

    with pytest.raises(Exception, match="(?i)weights.only|unpickl|unsupported global"):
        model_loader.load()
    assert not marker.exists(), "unpickling ran code from the checkpoint"


def test_real_checkpoint_still_loads():
    from backend.ai_engine.loader import ModelLoader

    model_loader = ModelLoader()
    if not model_loader.checkpoint.exists():
        pytest.skip("checkpoint not present")
    try:
        model = model_loader.load()
    except OSError as error:  # first run without the cached nvidia/mit-b0 config
        pytest.skip(f"backbone config not available offline: {error}")
    assert sum(p.numel() for p in model.parameters()) > 1_000_000
