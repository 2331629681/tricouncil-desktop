"""FastAPI server powering the TriCouncil Desktop App."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.config import AgentConfig, AppConfig, load_config, save_config
from app.council import CouncilManager
from app.detector import detect_all_agents

STATIC_DIR = Path(__file__).resolve().parent / "static"


class StartCouncilRequest(BaseModel):
    task_title: str = Field(default="", max_length=120)
    prompt: str = Field(..., min_length=1, max_length=20000)
    strategy: str = Field(default="optimal_council")  # optimal_council | multi_proposals
    workdir: str = Field(default="")
    use_worktree: bool = Field(default=False)
    verify_command: str = Field(default="")
    judge_id: str | None = None
    sync: bool = False


class UpdateConfigRequest(BaseModel):
    agents: dict[str, dict[str, Any]]
    default_judge: str = "antigravity"
    default_workdir: str = ""


def create_desktop_app(
    config_path: Path | None = None,
    runs_dir: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="TriCouncil Desktop", version="1.0.0")
    cfg_state = {"config": load_config(config_path) if config_path else load_config()}
    manager = CouncilManager(runs_dir) if runs_dir else CouncilManager()

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {"status": "ok", "app": "TriCouncil Desktop"}

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/env")
    async def get_env() -> dict[str, Any]:
        cfg: AppConfig = cfg_state["config"]
        return {
            "detected": detect_all_agents(),
            "config": cfg.to_dict(),
        }

    @app.put("/api/config")
    async def update_config(body: UpdateConfigRequest) -> dict[str, Any]:
        agents = {k: AgentConfig(**v) for k, v in body.agents.items()}
        new_cfg = AppConfig(
            agents=agents,
            default_judge=body.default_judge,
            default_workdir=body.default_workdir,
        )
        cfg_state["config"] = new_cfg
        if config_path:
            save_config(new_cfg, config_path)
        else:
            save_config(new_cfg)
        return {"ok": True, "config": new_cfg.to_dict()}

    @app.get("/api/runs")
    async def list_runs() -> dict[str, Any]:
        return {"runs": manager.list_runs()}

    @app.post("/api/runs")
    async def start_run(body: StartCouncilRequest) -> dict[str, Any]:
        run = await manager.start_council(
            cfg=cfg_state["config"],
            task_title=body.task_title,
            prompt=body.prompt,
            strategy=body.strategy,
            workdir=body.workdir,
            use_worktree=body.use_worktree,
            verify_command=body.verify_command,
            judge_id=body.judge_id,
            sync=body.sync,
        )
        return {"run": asdict(run)}

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: str) -> dict[str, Any]:
        run = manager.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        return {"run": asdict(run)}

    @app.get("/api/runs/{run_id}/export")
    async def export_run(run_id: str) -> PlainTextResponse:
        try:
            md = manager.export_markdown(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return PlainTextResponse(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{run_id}.md"'},
        )

    @app.get("/api/runs/{run_id}/stream")
    async def stream_run(run_id: str, after_seq: int = Query(default=0, ge=0)) -> StreamingResponse:
        if not manager.get_run(run_id):
            raise HTTPException(status_code=404, detail="Run not found")

        async def gen() -> AsyncIterator[str]:
            async for ev in manager.subscribe(run_id, after_seq=after_seq):
                yield f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app

