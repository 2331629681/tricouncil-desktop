"""Automated pytest suite for TriCouncil Desktop."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import AgentConfig, AppConfig, save_config
from app.server import create_desktop_app


def _make_mock_config(tmp_path: Path) -> Path:
    cfg_path = tmp_path / "config.json"
    cfg = AppConfig(
        agents={
            "claude": AgentConfig(id="claude", name="Claude Code", enabled=True, mode="mock"),
            "codex": AgentConfig(id="codex", name="OpenAI Codex", enabled=True, mode="mock"),
            "antigravity": AgentConfig(id="antigravity", name="Antigravity", enabled=True, mode="mock"),
        },
        default_judge="antigravity",
        default_workdir=str(tmp_path / "work"),
    )
    save_config(cfg, cfg_path)
    return cfg_path


def test_desktop_ui_and_env_detection(tmp_path: Path) -> None:
    app = create_desktop_app(config_path=_make_mock_config(tmp_path), runs_dir=tmp_path / "runs")
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        html = client.get("/")
        assert html.status_code == 200
        assert "TriCouncil Desktop" in html.text

        env = client.get("/api/env").json()
        assert set(env["detected"].keys()) == {"claude", "codex", "antigravity"}
        assert set(env["config"]["agents"].keys()) == {"claude", "codex", "antigravity"}


def test_three_round_optimal_council_sse_and_export(tmp_path: Path) -> None:
    app = create_desktop_app(config_path=_make_mock_config(tmp_path), runs_dir=tmp_path / "runs")
    with TestClient(app) as client:
        resp = client.post(
            "/api/runs",
            json={
                "task_title": "Sandbox Architecture Council",
                "prompt": "Design a multi-tenant coding agent sandbox with SSE resume.",
                "strategy": "optimal_council",
                "verify_command": 'python -c "print(\'verify_passed\')"',
                "sync": True,
            },
        )
        assert resp.status_code == 200
        run = resp.json()["run"]
        assert run["status"] == "COMPLETED"
        assert set(run["proposals"].keys()) == {"claude", "codex", "antigravity"}
        assert set(run["critiques"].keys()) == {"claude", "codex", "antigravity"}
        assert "verify_passed" in run["verify_output"]
        assert run["final_decision"] is not None
        assert "最优融合方案" in run["final_decision"]["content"]

        # Verify archive files persisted on disk
        adir = Path(run["archive_dir"])
        assert (adir / "SPEC.md").exists()
        assert (adir / "proposals" / "claude.md").exists()
        assert (adir / "reviews" / "codex_critique.md").exists()
        assert (adir / "FINAL_DECISION.md").exists()

        # Verify SSE stream replay & Markdown export
        sse = client.get(f"/api/runs/{run['run_id']}/stream")
        assert sse.status_code == 200
        assert "event: final_decision_ready" in sse.text
        assert "event: council_completed" in sse.text

        md = client.get(f"/api/runs/{run['run_id']}/export")
        assert md.status_code == 200
        assert "# TriCouncil 协作报告" in md.text


def test_multi_proposals_mode_and_config_update(tmp_path: Path) -> None:
    cfg_path = _make_mock_config(tmp_path)
    app = create_desktop_app(config_path=cfg_path, runs_dir=tmp_path / "runs")
    with TestClient(app) as client:
        resp = client.post(
            "/api/runs",
            json={
                "task_title": "Parallel Proposals",
                "prompt": "Compare PostgreSQL vs SQLite for local agent checkpoints.",
                "strategy": "multi_proposals",
                "sync": True,
            },
        )
        run = resp.json()["run"]
        assert run["status"] == "COMPLETED"
        assert len(run["proposals"]) == 3
        assert len(run["critiques"]) == 0
        assert run["final_decision"] is None

        # Update config and confirm persistence
        env = client.get("/api/env").json()
        cfg = env["config"]
        cfg["default_judge"] = "claude"
        upd = client.put("/api/config", json=cfg)
        assert upd.status_code == 200
        assert upd.json()["config"]["default_judge"] == "claude"
