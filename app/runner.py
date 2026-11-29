"""Unified agent execution runner supporting Local CLI, OpenAI-compatible API, and Mock demo."""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.config import AgentConfig


@dataclass
class AgentOutput:
    agent_id: str
    agent_name: str
    mode: str
    content: str
    duration_ms: float
    success: bool
    error: str | None = None


async def _kill_tree(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is not None:
        return
    if os.name == "nt":
        killer = await asyncio.create_subprocess_exec(
            "taskkill",
            "/F",
            "/T",
            "/PID",
            str(proc.pid),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await killer.wait()
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass


async def run_agent(
    agent: AgentConfig,
    prompt: str,
    workdir: Path,
    round_label: str,
) -> AgentOutput:
    t0 = time.perf_counter()
    try:
        if agent.mode == "cli":
            text = await _run_cli(agent, prompt, workdir)
        elif agent.mode == "api":
            text = await _run_api(agent, prompt)
        else:
            text = await _run_mock(agent, prompt, round_label)
        return AgentOutput(
            agent_id=agent.id,
            agent_name=agent.name,
            mode=agent.mode,
            content=text.strip(),
            duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            success=True,
        )
    except Exception as exc:
        return AgentOutput(
            agent_id=agent.id,
            agent_name=agent.name,
            mode=agent.mode,
            content="",
            duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            success=False,
            error=str(exc),
        )


async def _run_cli(agent: AgentConfig, prompt: str, workdir: Path) -> str:
    cmd = agent.cli_command.strip()
    if not cmd:
        raise ValueError(f"{agent.name} CLI command is empty")

    workdir.mkdir(parents=True, exist_ok=True)
    stdin_bytes: bytes | None = None
    if "{prompt}" in cmd:
        escaped = prompt.replace('"', '\\"')
        cmd = cmd.replace("{prompt}", escaped)
    elif agent.pass_prompt_via_stdin:
        stdin_bytes = prompt.encode("utf-8")

    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    proc = await asyncio.create_subprocess_shell(
        cmd,
        cwd=str(workdir),
        stdin=asyncio.subprocess.PIPE if stdin_bytes is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        creationflags=creationflags,
        start_new_session=(os.name != "nt"),
    )
    try:
        out_b, err_b = await asyncio.wait_for(
            proc.communicate(input=stdin_bytes),
            timeout=agent.timeout_sec,
        )
    except asyncio.TimeoutError as exc:
        await _kill_tree(proc)
        raise TimeoutError(f"{agent.name} CLI timed out after {agent.timeout_sec}s") from exc

    stdout = out_b.decode("utf-8", errors="replace").strip()
    stderr = err_b.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        raise RuntimeError(f"CLI exit={proc.returncode}: {stderr or stdout}")
    return stdout or stderr


async def _run_api(agent: AgentConfig, prompt: str) -> str:
    if not agent.api_base_url or not agent.api_key or not agent.api_model:
        raise ValueError(f"{agent.name} API mode requires api_base_url, api_key, and api_model")
    url = agent.api_base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {agent.api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": agent.api_model,
        "messages": [
            {"role": "system", "content": f"You are {agent.name}. Strength: {agent.role_focus}."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    async with httpx.AsyncClient(timeout=float(agent.timeout_sec)) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return str(data["choices"][0]["message"]["content"])


async def _run_mock(agent: AgentConfig, prompt: str, round_label: str) -> str:
    """Fast realistic simulator so the desktop UI works out of the box before wiring API keys."""
    await asyncio.sleep(0.35)
    snippet = prompt.splitlines()[0][:90]
    if round_label == "round1":
        proposals = {
            "claude": (
                f"### Claude Code 独立方案\n"
                f"**核心思路（模块化与接口抽象优先）**：围绕「{snippet}」，建议采用分层清洁架构。\n"
                f"- **架构决策**：将状态机、工具执行器与存储层彻底解耦，通过显式 Hook 生命周期（Pre/PostToolUse）强制落盘大输出并做权限门控。\n"
                f"- **关键权衡**：优先保护 Prompt Cache 前缀稳定性，拒绝高频改写历史摘要。\n"
                f"- **潜在风险**：高并发下多实例写同一会话状态需引入乐观锁或分布式锁。"
            ),
            "codex": (
                f"### OpenAI Codex 独立方案\n"
                f"**核心思路（安全边界与确定性验证优先）**：针对「{snippet}」，应优先建立零信任执行边界与回归测试闭环。\n"
                f"- **架构决策**：命令与文件写入必须经过路径规范化校验 + 容器/OS 级只读隔离沙箱，输出统一走密钥脱敏过滤器。\n"
                f"- **关键权衡**：写操作串行屏障会略增尾延迟，但彻底消除文件竞态与脏写。\n"
                f"- **验证策略**：构造并发冲突、路径逃逸、断线重连三类边界测试作为合入门槛。"
            ),
            "antigravity": (
                f"### Antigravity 独立方案\n"
                f"**核心思路（事件溯源与全链路可观测优先）**：针对「{snippet}」，采用 Append-only Event Sourcing + 双模型/多池编排思路。\n"
                f"- **架构决策**：所有执行轨迹写入单调递增 `seq` 事件表，SSE 原生支持 `Last-Event-ID` 断点续传，配合 Redis 滑动窗口限流与 `Idempotency-Key` 幂等保护。\n"
                f"- **关键权衡**：多写一层事件表增加约 5% 存储开销，但换来任意回放、断点恢复与离线评测复用。\n"
                f"- **成本优化**：通过 SQL 账本监控 Cache 命中率与单租户 P99 耗时。"
            ),
        }
        return proposals.get(agent.id, f"### {agent.name} Proposal\nAnalyzed: {snippet}")

    if round_label == "round2":
        critiques = {
            "claude": (
                "### Claude Code 交叉评审（红队挑刺）\n"
                "- **评 Codex 方案**：安全隔离非常扎实，但缺少客户端流式断线重连和长任务审批恢复机制；\n"
                "- **评 Antigravity 方案**：Event Sourcing 极佳，但要注意当 `approval_required` 已完成审批后，历史回放不应将其误判为终态而提前断流；\n"
                "- **融合建议**：保留 Antigravity 的事件流底座 + Codex 的沙箱边界测试 + 我的确定性 Hook 拦截。"
            ),
            "codex": (
                "### OpenAI Codex 交叉评审（红队挑刺）\n"
                "- **评 Claude 方案**：抽象优雅，但必须补齐超时强杀进程树和路径符号链接防逃逸单测；\n"
                "- **评 Antigravity 方案**：乐观锁与幂等设计到位，建议在 Nginx 代理层显式关闭 `proxy_buffering` 防止 SSE 缓冲卡顿；\n"
                "- **融合建议**：必须以 `pytest` 自动化测试 + 压测 0% 错误率作为最终上线门禁。"
            ),
            "antigravity": (
                "### Antigravity 交叉评审（红队挑刺）\n"
                "- **评 Claude 方案**：Hook 机制与前缀缓存保护很精准，建议进一步把压缩防抖阈值参数化；\n"
                "- **评 Codex 方案**：隔离策略堪称标杆，但本地 Windows 开发环境未必装有 Docker，应抽象双后端（Docker 生产 + Process 本地降级）；\n"
                "- **融合建议**：三家互补性极强——Event Sourcing 底座 + 确定性 Hooks + 双沙箱与边界单测是当前全局最优组合。"
            ),
        }
        return critiques.get(agent.id, f"### {agent.name} Critique\nReviewed peer proposals.")

    # Round 3 judge synthesis
    return (
        "## 最终裁决与最优融合方案（TriCouncil Synthesis）\n\n"
        "综合 **Claude Code**、**OpenAI Codex** 与 **Antigravity** 三轮盲写与红队互审，形成如下最优落地路线：\n\n"
        "1. **底座采用 Antigravity 的 Event Sourcing + 并发治理**：单调 `seq` 事件表支撑 SSE `Last-Event-ID` 断点续传，配合 `version` 乐观锁、`Idempotency-Key` 幂等与滑动窗口限流。\n"
        "2. **运行时采用 Claude Code 的确定性 Hooks + 前缀缓存保护**：只读并发 + 写串行屏障 + 高危操作 `WAITING_APPROVAL` 人工审批挂起，大输出落盘预览避免击穿 Prompt Cache。\n"
        "3. **安全与验收采用 Codex 的双沙箱 + 边界测试门禁**：生产容器隔离（禁网/只读/限额）+ 本地进程降级（路径锁死/超时杀进程树/密钥脱敏），强制通过越权、竞态、断线补帧与压测验证。\n\n"
        "> **当前为 Mock 演示输出**：在右上角「设置」中将任意 Agent 切换为 **CLI**（本机已检测到 `claude.exe`）或 **API** 模式，即可调用真实大模型展开三方圆桌！"
    )


async def run_verify_command(command: str, workdir: Path, timeout_sec: int = 60) -> str:
    if not command.strip():
        return ""
    proc = await asyncio.create_subprocess_shell(
        command,
        cwd=str(workdir),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
    except asyncio.TimeoutError:
        await _kill_tree(proc)
        return f"Verify command timed out after {timeout_sec}s: {command}"
    out = out_b.decode("utf-8", errors="replace")
    err = err_b.decode("utf-8", errors="replace")
    return f"Command: {command}\nExit Code: {proc.returncode}\nSTDOUT:\n{out[-2000:]}\nSTDERR:\n{err[-1000:]}"
