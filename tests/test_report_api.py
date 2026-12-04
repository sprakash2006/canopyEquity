"""Issue #8: /report/generate needs a timeout, a lock and safe error output."""

import subprocess

import pytest
from fastapi.testclient import TestClient

import backend.api.report as report
from backend import settings
from backend.api.main import app
from backend.api.services import AIService

SECRET_TRACEBACK = 'Traceback ... File "C:\\Users\\someone\\CanopyAI\\backend\\x.py"\nKeyError: GEMINI_API_KEY=AIzaFAKE'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", None)
    # Point the endpoint at a temp report folder; the real PDF is never touched.
    monkeypatch.setattr(report, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(report, "REPORT_FILE", tmp_path / "CanopyAI_Final_Report.pdf")
    (tmp_path / "CanopyAI_Final_Report.pdf").write_bytes(b"%PDF previous report")
    yield TestClient(app, client=("127.0.0.1", 50000))
    if AIService._run_lock.locked():
        AIService._run_lock.release()


def _fake_generator(monkeypatch, *, writes=b"%PDF new report", returncode=0, stderr="", raises=None):
    seen = {}

    def fake(output_path):
        seen["output_path"] = output_path
        seen["locked"] = AIService._run_lock.locked()
        if raises:
            raise raises
        if writes is not None:
            output_path.write_bytes(writes)
        return subprocess.CompletedProcess(args=[], returncode=returncode, stdout="", stderr=stderr)

    monkeypatch.setattr(report, "_run_generator", fake)
    return seen


def test_success_replaces_report_and_frees_lock(client, monkeypatch, tmp_path):
    seen = _fake_generator(monkeypatch)
    response = client.post("/report/generate")

    assert response.status_code == 200
    assert (tmp_path / "CanopyAI_Final_Report.pdf").read_bytes() == b"%PDF new report"
    assert seen["output_path"] != report.REPORT_FILE      # wrote to a temp file first
    assert seen["locked"] is True                         # pipeline blocked meanwhile
    assert not AIService._run_lock.locked()
    assert not list(tmp_path.glob("*.partial"))


def test_failure_hides_stderr_and_keeps_previous_report(client, monkeypatch, tmp_path):
    _fake_generator(monkeypatch, writes=b"%PDF half", returncode=1, stderr=SECRET_TRACEBACK)
    response = client.post("/report/generate")

    assert response.status_code == 500
    body = response.text
    assert "Traceback" not in body and "AIza" not in body and "Users" not in body
    assert "error id" in response.json()["detail"]
    assert (tmp_path / "CanopyAI_Final_Report.pdf").read_bytes() == b"%PDF previous report"
    assert not list(tmp_path.glob("*.partial"))
    assert not AIService._run_lock.locked()


def test_timeout_returns_504_and_frees_lock(client, monkeypatch, tmp_path):
    _fake_generator(monkeypatch, raises=subprocess.TimeoutExpired(cmd="gen", timeout=300, stderr=SECRET_TRACEBACK))
    response = client.post("/report/generate")

    assert response.status_code == 504
    assert "timed out" in response.json()["detail"]
    assert "AIza" not in response.text
    assert (tmp_path / "CanopyAI_Final_Report.pdf").read_bytes() == b"%PDF previous report"
    assert not AIService._run_lock.locked()


def test_success_without_pdf_is_an_error(client, monkeypatch, tmp_path):
    _fake_generator(monkeypatch, writes=None)
    response = client.post("/report/generate")
    assert response.status_code == 500
    assert "produced no PDF" in response.json()["detail"]
    # An old PDF on disk must not be reported as freshly generated.
    assert (tmp_path / "CanopyAI_Final_Report.pdf").read_bytes() == b"%PDF previous report"


def test_rejected_while_pipeline_running(client, monkeypatch):
    seen = _fake_generator(monkeypatch)
    AIService._run_lock.acquire()
    response = client.post("/report/generate")
    assert response.status_code == 409
    assert "output_path" not in seen  # generator never started


def test_unexpected_error_is_generic(client, monkeypatch):
    _fake_generator(monkeypatch, raises=OSError("C:\\Users\\someone\\secret path"))
    response = client.post("/report/generate")
    assert response.status_code == 500
    assert "secret path" not in response.text
    assert not AIService._run_lock.locked()


def test_generator_gets_timeout_and_temp_path(monkeypatch, tmp_path):
    captured = {}

    def fake_run(cmd, **kwargs):
        captured.update(kwargs)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(report.subprocess, "run", fake_run)
    monkeypatch.setattr(settings, "REPORT_TIMEOUT_S", 42)
    report._run_generator(tmp_path / "out.pdf")

    assert captured["timeout"] == 42
    assert captured["env"]["CANOPY_REPORT_PDF_PATH"] == str(tmp_path / "out.pdf")
