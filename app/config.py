"""Persistent desktop configuration stored in ~/.tricouncil/config.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.detector import detect_all_agents


DATA_DIR = Path(
    os.getenv("TRICOUNCIL_DATA_DIR", str(Path(__file__).resolve().parents[1] / ".data"))
)
CONFIG_FILE = DATA_DIR / "config.json"
RUNS_DIR = DATA_DIR / "runs"


@dataclass
class AgentConfig:
    id: str
    name: str
    enabled: bool = True
    mode: str = "mock"  # "cli" | "api" | "mock"
    cli_command: str = ""
    pass_prompt_via_stdin: bool = True
    timeout_sec: int = 180
    api_base_url: str = ""
    api_key: str = ""
    api_model: str = ""
    role_focus: str = ""


@dataclass
class AppConfig:
    agents: dict[str, AgentConfig] = field(default_factory=dict)
    default_judge: str = "antigravity"  # "claude" | "codex" | "antigravity" | "synthesizer"
    default_workdir: str = str(Path.home() / ".gemini" / "antigravity" / "scratch" / "agent-forge-platform")

    def to_dict(self) -> dict[str, Any]:
        return {
            "agents": {k: asdict(v) for k, v in self.agents.items()},
            "default_judge": self.default_judge,
            "default_workdir": self.default_workdir,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "AppConfig":
        agents = {k: AgentConfig(**v) for k, v in raw.get("agents", {}).items()}
        return cls(
            agents=agents,
            default_judge=raw.get("default_judge", "antigravity"),
            default_workdir=raw.get("default_workdir", ""),
        )


def build_default_config() -> AppConfig:
    detected = detect_all_agents()
    return AppConfig(
        agents={
            "claude": AgentConfig(
                id="claude",
                name="Claude Code",
                enabled=True,
                mode="cli" if detected["claude"]["installed"] else "mock",
                cli_command=f'"{detected["claude"]["path"]}" -p'
                if detected["claude"]["path"]
                else "claude -p",
                pass_prompt_via_stdin=True,
                timeout_sec=180,
                api_base_url="https://api.anthropic.com/v1",
                api_model="claude-sonnet-4-5",
                role_focus="精细架构设计、高质量代码重构与清晰边界抽象",
            ),
            "codex": AgentConfig(
                id="codex",
                name="OpenAI Codex",
                enabled=True,
                mode="cli" if detected["codex"]["installed"] else "mock",
                cli_command=f'"{detected["codex"]["path"]}" exec --skip-git-repo-check -'
                if detected["codex"]["path"]
                else "codex exec --skip-git-repo-check -",
                pass_prompt_via_stdin=True,
                timeout_sec=180,
                api_base_url="https://api.openai.com/v1",
                api_model="gpt-5-codex",
                role_focus="严苛逻辑推理、并发/安全边界审查与自动化测试验证",
            ),
            "antigravity": AgentConfig(
                id="antigravity",
                name="Antigravity",
                enabled=True,
                mode="cli" if detected["antigravity"]["installed"] else "mock",
                cli_command=f'"{detected["antigravity"]["path"]}" -p --disable-slash-commands'
                if detected["antigravity"]["path"]
                else "agy -p --disable-slash-commands",
                pass_prompt_via_stdin=True,
                timeout_sec=180,
                api_base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                api_model="gemini-4-neon",
                role_focus="长上下文全局架构权衡、系统工程底座与成本/缓存优化",
            ),
        },
        default_judge="antigravity",
    )


def load_config(config_path: Path = CONFIG_FILE) -> AppConfig:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    if not config_path.exists():
        cfg = build_default_config()
        save_config(cfg, config_path)
        return cfg
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        cfg = AppConfig.from_dict(raw)
        # Ensure all 3 core agents exist
        defaults = build_default_config()
        for k, v in defaults.agents.items():
            cfg.agents.setdefault(k, v)
        return cfg
    except Exception:
        cfg = build_default_config()
        save_config(cfg, config_path)
        return cfg


def save_config(cfg: AppConfig, config_path: Path = CONFIG_FILE) -> None:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
