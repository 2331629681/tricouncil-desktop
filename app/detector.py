"""Auto-detection for Claude Code, Codex CLI, and Antigravity CLI on Windows/POSIX."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


def _candidate_paths(name: str) -> list[Path]:
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    localappdata = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))

    # Prefer .exe and .cmd over .ps1 because create_subprocess_shell invokes cmd.exe on Windows
    suffixes = (".exe", ".cmd", ".bat", "") if os.name == "nt" else ("",)
    dirs = [
        home / ".local" / "bin",
        Path(r"D:\nodejs\node_global"),
        appdata / "npm",
        localappdata / "Microsoft" / "WinGet" / "Links",
        localappdata / "Programs" / name,
        home / ".cargo" / "bin",
        home / ".gemini" / "antigravity" / "bin",
    ]
    out: list[Path] = []
    for d in dirs:
        for suf in suffixes:
            out.append(d / f"{name}{suf}")

    # Also inspect WinGet package folders (e.g. Google.AntigravityCLI_*)
    winget_pkgs = localappdata / "Microsoft" / "WinGet" / "Packages"
    if winget_pkgs.exists():
        for pkg_dir in winget_pkgs.iterdir():
            if pkg_dir.is_dir():
                for suf in (".exe", ".cmd"):
                    cand = pkg_dir / f"{name}{suf}"
                    if cand.exists():
                        out.append(cand)
    return out


def find_binary(name: str, custom_path: str | None = None) -> str | None:
    if custom_path:
        p = Path(custom_path)
        if p.exists():
            return str(p)
        resolved = shutil.which(custom_path)
        if resolved:
            return resolved
    for cand in _candidate_paths(name):
        if cand.exists():
            return str(cand)
    found = shutil.which(name)
    if found:
        return found
    return None


def detect_all_agents(custom_bins: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    custom = custom_bins or {}
    mapping = {
        "claude": ("Claude Code", "claude"),
        "codex": ("OpenAI Codex", "codex"),
        "antigravity": ("Antigravity (agy)", "agy"),
    }
    status: dict[str, dict[str, Any]] = {}
    for agent_id, (label, binary) in mapping.items():
        path = find_binary(binary, custom.get(agent_id))
        status[agent_id] = {
            "id": agent_id,
            "label": label,
            "binary": binary,
            "installed": path is not None,
            "path": path,
        }
    return status
