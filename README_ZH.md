<div align="center">

# TriCouncil Desktop

**Claude Code × OpenAI Codex × Antigravity 三方防锚定圆桌协同桌面应用。**

<p>
  <a href="README.md">English</a> ·
  <a href="#三轮防锚定协作协议">三轮协作协议</a> ·
  <a href="#三模灵活接入">三模接入</a> ·
  <a href="#一键启动与测试">快速开始</a>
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

## 核心功能

让 **Claude Code**、**OpenAI Codex** 和 **Antigravity** 围绕同一份需求展开结构化的三轮圆桌协同（或 1 轮多方案并行赛马），产出**多套并行方案**或**经红队互审与确定性命令验证的融合最优解**。

### 三轮防锚定协作协议

```mermaid
flowchart TB
    Spec["统一需求 / SPEC.md"] --> R1

    subgraph R1["Round 1 · 独立盲写（并发）"]
        direction LR
        A1["Claude Code"]
        A2["OpenAI Codex"]
        A3["Antigravity"]
    end

    R1 --> R2

    subgraph R2["Round 2 · 交叉红队互审（并发）"]
        direction LR
        C1["Claude 审查 Codex 与 Antigravity"]
        C2["Codex 审查 Claude 与 Antigravity"]
        C3["Antigravity 审查 Claude 与 Codex"]
    end

    R2 --> Ver["可选确定性验证命令<br/>(例如 pytest / 构建测试)"]
    Ver --> R3["Round 3 · 裁判综合裁决 -> FINAL_DECISION.md"]
```

---

### 三模灵活接入

三个席位均可独立配置运行模式（自动持久化到 `.data/config.json`）：

| 模式 | 机制说明 | 适用场景 |
| :--- | :--- | :--- |
| **`CLI` 模式** | 自动检测本机 `claude` / `codex` / `agy`，支持自定义命令模板并通过 `stdin` 传长 Prompt（规避 Windows 命令行长度限制） | 直接调用本机已安装的 Coding Agent CLI |
| **`API` 模式** | 支持任意 OpenAI 兼容接口（OpenAI / Gemini / DeepSeek / 中转代理） | 未装齐三家 CLI 也能跑真三方圆桌 |
| **`Mock` 模式** | 开箱零成本模拟完整三轮 SSE 圆桌流 | 演示流程与自动化测试 |

### 工程特性
- **可选 Git Worktree 隔离**：自动为各 Agent 分配独立工作树，并发改代码互不覆盖；
- **全过程自动归档导出**：每次圆桌自动归档 `SPEC.md`、`proposals/*.md`、`reviews/*.md`、`FINAL_DECISION.md`，支持一键导出完整 Markdown 报告；
- **开箱即用 Windows 桌面体验**：无黑框桌面应用窗口 + 实时 SSE 进度面板。

---

## 一键启动与测试

```powershell
git clone https://github.com/Daemon0228/tricouncil-desktop.git
cd tricouncil-desktop
python -m pip install -r requirements.txt

# 启动桌面应用
python launch_desktop.py
```

Windows 快捷入口：
- **无黑框桌面窗口（推荐）**：双击 [`启动_TriCouncil无黑框.vbs`](启动_TriCouncil无黑框.vbs)
- **调试启动**：双击 [`启动_TriCouncil桌面版.bat`](启动_TriCouncil桌面版.bat)
- **固定桌面图标**：使用 PowerShell 运行 [`创建桌面快捷方式.ps1`](创建桌面快捷方式.ps1)

### 运行自动化测试

```powershell
python -m pytest -v
```

## License

[MIT License](LICENSE)
