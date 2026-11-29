<div align="center">

# TriCouncil Desktop

**An anti-anchoring 3-round engineering council desktop app that orchestrates Claude Code, OpenAI Codex, and Antigravity side-by-side.**

<p>
  <a href="README_ZH.md">简体中文</a> ·
  <a href="#anti-anchoring-protocol">3-Round Protocol</a> ·
  <a href="#execution-modes">Execution Modes</a> ·
  <a href="#quick-start">Quick Start</a>
</p>

<p>
  <a href="https://github.com/Daemon0228/tricouncil-desktop/actions/workflows/ci.yml"><img src="https://github.com/Daemon0228/tricouncil-desktop/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Server-FastAPI_%2B_SSE-0f766e?style=flat-square" alt="FastAPI + SSE" />
  <img src="https://img.shields.io/badge/Isolation-Git_Worktree-2563eb?style=flat-square" alt="Git Worktree" />
  <img src="https://img.shields.io/badge/License-MIT-475569?style=flat-square" alt="MIT License" />
</p>

</div>

---

## Why TriCouncil Desktop?

Asking multiple AI coding agents sequentially causes **anchoring bias** (later models agree with the first draft's flaws). Running them manually in separate terminals causes copy-paste fatigue and conflicting edits.

**TriCouncil Desktop** runs **Claude Code**, **OpenAI Codex**, and **Antigravity** through a structured **3-round anti-anchoring council** (or a 1-round parallel proposal race) inside a clean local desktop UI with live SSE streaming, optional **Git Worktree isolation**, deterministic verification commands (`pytest`, linters, etc.), and automatic Markdown report archiving.

---

## Anti-Anchoring Protocol

```mermaid
flowchart TB
    Spec["Unified Task Prompt / SPEC.md"] --> R1

    subgraph R1["Round 1 · Blind Independent Proposals (Parallel)"]
        direction LR
        A1["Claude Code"]
        A2["OpenAI Codex"]
        A3["Antigravity"]
    end

    R1 --> R2

    subgraph R2["Round 2 · Cross-Agent Red-Team Review (Parallel)"]
        direction LR
        C1["Claude critiques Codex & Antigravity"]
        C2["Codex critiques Claude & Antigravity"]
        C3["Antigravity critiques Claude & Codex"]
    end

    R2 --> Ver["Optional Deterministic Verify Command<br/>(e.g. pytest / cargo test / npm test)"]
    Ver --> R3["Round 3 · Judge Synthesis -> FINAL_DECISION.md"]
```

---

## Execution Modes

Each of the three seats can independently run in any mode (persisted in `.data/config.json`):

| Mode | How It Works | Best For |
| :--- | :--- | :--- |
| **`CLI`** | Auto-detects local `claude` / `codex` / `agy` binaries and pipes long prompts safely via `stdin` (bypassing Windows command-line length limits) | Full local repo editing with native agent CLIs |
| **`API`** | Connects to any OpenAI-compatible endpoint (OpenAI, Gemini, DeepSeek, or proxy) | Running real multi-model councils without installing all 3 CLIs |
| **`Mock`** | Built-in zero-cost simulator streaming the complete 3-round council lifecycle | Instant demo, UI walkthroughs, and automated CI testing |

### Additional Highlights
- **Git Worktree Isolation**: Optionally spawns isolated per-agent worktrees so parallel coding agents never overwrite each other's changes.
- **Full Audit Archive**: Every council run archives `SPEC.md`, `proposals/*.md`, `reviews/*.md`, and `FINAL_DECISION.md`, with one-click full Markdown export.
- **Zero-Console Windows Desktop Launch**: Native Chrome/Edge app-mode window via VBS/PowerShell desktop shortcut scripts.

---

## Quick Start

```bash
git clone https://github.com/Daemon0228/tricouncil-desktop.git
cd tricouncil-desktop
python -m pip install -r requirements.txt

# Launch desktop window (or open local web UI)
python launch_desktop.py
```

On Windows, you can also:
- Double-click `启动_TriCouncil无黑框.vbs` for a clean windowless desktop launch
- Double-click `启动_TriCouncil桌面版.bat` for console debug output
- Run `创建桌面快捷方式.ps1` in PowerShell to pin a desktop icon

### Run Automated Tests

```bash
python -m pytest -v
```

## License

Released under the [MIT License](LICENSE).
