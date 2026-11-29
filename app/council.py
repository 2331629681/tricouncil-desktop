"""Three-round TriCouncil orchestration engine with live SSE event streaming & disk archive."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator

from app.config import RUNS_DIR, AppConfig
from app.git_worktree import collect_worktree_diff, prepare_worktrees
from app.runner import AgentOutput, run_agent, run_verify_command


@dataclass
class CouncilRun:
    run_id: str
    task_title: str
    prompt: str
    strategy: str  # "optimal_council" (3 rounds) | "multi_proposals" (1 round)
    workdir: str
    use_worktree: bool
    verify_command: str
    judge_id: str
    status: str = "RUNNING"  # RUNNING | COMPLETED | FAILED
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    proposals: dict[str, dict[str, Any]] = field(default_factory=dict)
    critiques: dict[str, dict[str, Any]] = field(default_factory=dict)
    verify_output: str = ""
    final_decision: dict[str, Any] | None = None
    archive_dir: str = ""
    events: list[dict[str, Any]] = field(default_factory=list)


class CouncilManager:
    def __init__(self, runs_dir: Path = RUNS_DIR) -> None:
        self.runs_dir = runs_dir
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._runs: dict[str, CouncilRun] = {}
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}
        self._load_existing_runs()

    def _load_existing_runs(self) -> None:
        for meta_file in sorted(self.runs_dir.glob("*/run.json"), reverse=True)[:30]:
            try:
                raw = json.loads(meta_file.read_text(encoding="utf-8"))
                run = CouncilRun(**raw)
                self._runs[run.run_id] = run
            except Exception:
                continue

    def list_runs(self) -> list[dict[str, Any]]:
        runs = sorted(self._runs.values(), key=lambda r: r.created_at, reverse=True)
        return [
            {
                "run_id": r.run_id,
                "task_title": r.task_title,
                "strategy": r.strategy,
                "status": r.status,
                "created_at": r.created_at,
                "finished_at": r.finished_at,
                "archive_dir": r.archive_dir,
            }
            for r in runs
        ]

    def get_run(self, run_id: str) -> CouncilRun | None:
        return self._runs.get(run_id)

    async def _emit(self, run: CouncilRun, event_type: str, payload: dict[str, Any]) -> None:
        ev = {
            "seq": len(run.events) + 1,
            "type": event_type,
            "ts": time.time(),
            "payload": payload,
        }
        run.events.append(ev)
        for q in list(self._subscribers.get(run.run_id, [])):
            await q.put(ev)

    async def subscribe(self, run_id: str, after_seq: int = 0) -> AsyncIterator[dict[str, Any]]:
        run = self._runs.get(run_id)
        if not run:
            return
        cursor = after_seq
        for ev in list(run.events):
            if ev["seq"] > cursor:
                cursor = ev["seq"]
                yield ev
        if run.status in {"COMPLETED", "FAILED"}:
            return
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        self._subscribers.setdefault(run_id, []).append(q)
        try:
            while True:
                ev = await q.get()
                if ev["seq"] <= cursor:
                    continue
                cursor = ev["seq"]
                yield ev
                if ev["type"] in {"council_completed", "council_failed"}:
                    return
        finally:
            if q in self._subscribers.get(run_id, []):
                self._subscribers[run_id].remove(q)

    def _save_archive(self, run: CouncilRun) -> None:
        adir = Path(run.archive_dir)
        (adir / "proposals").mkdir(parents=True, exist_ok=True)
        (adir / "reviews").mkdir(parents=True, exist_ok=True)
        (adir / "SPEC.md").write_text(f"# {run.task_title}\n\n{run.prompt}\n", encoding="utf-8")
        for aid, data in run.proposals.items():
            (adir / "proposals" / f"{aid}.md").write_text(data.get("content", ""), encoding="utf-8")
        for aid, data in run.critiques.items():
            (adir / "reviews" / f"{aid}_critique.md").write_text(data.get("content", ""), encoding="utf-8")
        if run.final_decision:
            (adir / "FINAL_DECISION.md").write_text(
                run.final_decision.get("content", ""), encoding="utf-8"
            )
        (adir / "run.json").write_text(
            json.dumps(asdict(run), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def export_markdown(self, run_id: str) -> str:
        run = self._runs.get(run_id)
        if not run:
            raise KeyError(f"Run {run_id} not found")
        parts = [
            f"# TriCouncil 协作报告：{run.task_title}",
            f"- Run ID: `{run.run_id}`",
            f"- 模式: `{run.strategy}` | 状态: `{run.status}`",
            f"\n## 任务需求（SPEC）\n\n{run.prompt}\n",
            "## Round 1：三方独立方案（Blind Proposals）\n",
        ]
        for aid, p in run.proposals.items():
            parts.append(f"### {p.get('agent_name', aid)} ({p.get('mode')}, {p.get('duration_ms')}ms)\n\n{p.get('content') or p.get('error')}\n")
        if run.critiques:
            parts.append("## Round 2：交叉红队互审（Cross-Critique）\n")
            for aid, c in run.critiques.items():
                parts.append(f"### {c.get('agent_name', aid)} 评审意见\n\n{c.get('content') or c.get('error')}\n")
        if run.verify_output:
            parts.append(f"## 确定性验证输出\n\n```text\n{run.verify_output}\n```\n")
        if run.final_decision:
            parts.append(f"## Round 3：最终裁决与最优方案\n\n{run.final_decision.get('content', '')}\n")
        return "\n".join(parts)

    async def start_council(
        self,
        cfg: AppConfig,
        task_title: str,
        prompt: str,
        strategy: str = "optimal_council",
        workdir: str = "",
        use_worktree: bool = False,
        verify_command: str = "",
        judge_id: str | None = None,
        sync: bool = False,
    ) -> CouncilRun:
        run_id = f"cnl_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        archive_dir = self.runs_dir / run_id
        archive_dir.mkdir(parents=True, exist_ok=True)
        resolved_workdir = workdir.strip() or cfg.default_workdir or str(archive_dir)
        run = CouncilRun(
            run_id=run_id,
            task_title=task_title.strip() or prompt.splitlines()[0][:50],
            prompt=prompt,
            strategy=strategy,
            workdir=resolved_workdir,
            use_worktree=use_worktree,
            verify_command=verify_command.strip(),
            judge_id=judge_id or cfg.default_judge,
            archive_dir=str(archive_dir),
        )
        self._runs[run_id] = run
        self._save_archive(run)

        if sync:
            await self._execute(run, cfg)
        else:
            asyncio.create_task(self._execute(run, cfg))
        return run

    async def _execute(self, run: CouncilRun, cfg: AppConfig) -> None:
        try:
            active_agents = [a for a in cfg.agents.values() if a.enabled]
            if not active_agents:
                raise RuntimeError("请至少启用一个 Agent。")

            base_dir = Path(run.workdir)
            base_dir.mkdir(parents=True, exist_ok=True)

            await self._emit(
                run,
                "council_started",
                {
                    "agents": [a.id for a in active_agents],
                    "strategy": run.strategy,
                    "use_worktree": run.use_worktree,
                },
            )

            # Optional Git Worktree isolation
            if run.use_worktree:
                workdirs = await prepare_worktrees(base_dir, run.run_id, [a.id for a in active_agents])
            else:
                workdirs = {a.id: base_dir for a in active_agents}

            # === ROUND 1: Parallel Blind Proposals ===
            await self._emit(run, "round_started", {"round": 1, "title": "Round 1：独立盲写方案（防锚定效应）"})

            async def _r1(agent):
                r1_prompt = (
                    f"你正在参与三方架构圆桌 Round 1（独立盲写阶段）。\n"
                    f"请严格独立作答，按以下 4 节输出：\n"
                    f"1. 核心思路与架构设计\n2. 关键技术取舍（Tradeoffs）\n3. 潜在风险与边界条件\n4. 可落地实现步骤或核心代码\n\n"
                    f"【任务需求】\n{run.prompt}"
                )
                out = await run_agent(agent, r1_prompt, workdirs[agent.id], "round1")
                if run.use_worktree:
                    diff_summary = await collect_worktree_diff(workdirs[agent.id])
                    if diff_summary:
                        out.content += f"\n\n---\n**Git Worktree Diff**\n```text\n{diff_summary}\n```"
                run.proposals[agent.id] = asdict(out)
                await self._emit(run, "proposal_ready", asdict(out))
                return out

            r1_results: list[AgentOutput] = await asyncio.gather(*(_r1(a) for a in active_agents))
            self._save_archive(run)

            if run.strategy == "multi_proposals":
                run.status = "COMPLETED"
                run.finished_at = time.time()
                self._save_archive(run)
                await self._emit(run, "council_completed", {"run_id": run.run_id, "strategy": run.strategy})
                return

            # === ROUND 2: Parallel Cross-Critique ===
            await self._emit(run, "round_started", {"round": 2, "title": "Round 2：交叉红队互审（互相挑刺找漏洞）"})

            async def _r2(agent):
                peer_blocks = "\n\n".join(
                    f"--- 方案来源：{p.agent_name} ---\n{p.content or p.error}"
                    for p in r1_results
                    if p.agent_id != agent.id
                )
                r2_prompt = (
                    f"你正在参与三方架构圆桌 Round 2（交叉红队评审阶段）。\n"
                    f"请阅读其他 Agent 针对同一需求的方案，专门指出它们的：\n"
                    f"1. 隐藏的并发/安全/一致性漏洞\n2. 过度设计或成本隐患\n3. 你认为应该保留并融合的最佳设计\n\n"
                    f"【原始需求】\n{run.prompt}\n\n"
                    f"【其他 Agent 的方案】\n{peer_blocks}"
                )
                out = await run_agent(agent, r2_prompt, workdirs[agent.id], "round2")
                run.critiques[agent.id] = asdict(out)
                await self._emit(run, "critique_ready", asdict(out))
                return out

            r2_results: list[AgentOutput] = await asyncio.gather(*(_r2(a) for a in active_agents))
            self._save_archive(run)

            # Optional deterministic verification command
            if run.verify_command:
                await self._emit(run, "verify_started", {"command": run.verify_command})
                run.verify_output = await run_verify_command(run.verify_command, base_dir)
                await self._emit(run, "verify_finished", {"output": run.verify_output})

            # === ROUND 3: Judge Synthesis -> Optimal Solution ===
            await self._emit(run, "round_started", {"round": 3, "title": "Round 3：裁判裁决与最优融合方案"})
            judge_agent = cfg.agents.get(run.judge_id) or active_agents[0]
            all_props = "\n\n".join(
                f"=== {p.agent_name} 方案 ===\n{p.content or p.error}" for p in r1_results
            )
            all_crits = "\n\n".join(
                f"=== {c.agent_name} 红队评审 ===\n{c.content or c.error}" for c in r2_results
            )
            verify_sec = f"\n\n【确定性验证输出】\n{run.verify_output}" if run.verify_output else ""
            judge_prompt = (
                f"你是三方架构圆桌的最终裁判（Judge）。\n"
                f"请基于原始需求、各方独立方案、红队互审意见以及确定性测试结果，输出唯一的**最优融合执行方案**：\n"
                f"1. 明确给出最终选型结论（吸收各家最强部分，淘汰存在漏洞的设计）\n"
                f"2. 列出关键架构决策（ADR）与理由\n"
                f"3. 给出按优先级排列的可执行落地步骤\n\n"
                f"【原始需求】\n{run.prompt}\n\n{all_props}\n\n{all_crits}{verify_sec}"
            )
            judge_out = await run_agent(judge_agent, judge_prompt, base_dir, "round3")
            run.final_decision = asdict(judge_out)
            run.status = "COMPLETED"
            run.finished_at = time.time()
            self._save_archive(run)

            await self._emit(run, "final_decision_ready", asdict(judge_out))
            await self._emit(run, "council_completed", {"run_id": run.run_id, "archive_dir": run.archive_dir})
        except Exception as exc:
            run.status = "FAILED"
            run.finished_at = time.time()
            self._save_archive(run)
            await self._emit(run, "council_failed", {"error": str(exc)})
