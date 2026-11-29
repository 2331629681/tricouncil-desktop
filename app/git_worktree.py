"""Optional Git Worktree isolation so multiple coding agents never overwrite each other."""

from __future__ import annotations

import asyncio
from pathlib import Path


async def _run_git(repo_dir: Path, *args: str) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        "git",
        *args,
        cwd=str(repo_dir),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    return (
        proc.returncode or 0,
        out.decode("utf-8", errors="replace").strip(),
        err.decode("utf-8", errors="replace").strip(),
    )


async def is_git_repo(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    code, out, _ = await _run_git(path, "rev-parse", "--is-inside-work-tree")
    return code == 0 and out.lower() == "true"


async def prepare_worktrees(repo_dir: Path, run_id: str, agent_ids: list[str]) -> dict[str, Path]:
    """Create isolated git worktrees under `<repo>/.tricouncil-worktrees/<run_id>/<agent>`."""
    if not await is_git_repo(repo_dir):
        return {aid: repo_dir for aid in agent_ids}

    base = repo_dir.parent / f".tricouncil-worktrees-{repo_dir.name}" / run_id
    base.mkdir(parents=True, exist_ok=True)
    created: dict[str, Path] = {}

    for aid in agent_ids:
        wt_path = base / aid
        branch = f"council/{run_id}/{aid}"
        code, _, _ = await _run_git(repo_dir, "worktree", "add", "-b", branch, str(wt_path))
        if code == 0:
            created[aid] = wt_path
        else:
            created[aid] = repo_dir
    return created


async def collect_worktree_diff(wt_dir: Path) -> str:
    if not await is_git_repo(wt_dir):
        return ""
    code, diff_out, _ = await _run_git(wt_dir, "status", "--short")
    if code != 0 or not diff_out:
        return ""
    _, patch, _ = await _run_git(wt_dir, "diff", "--stat")
    return f"Changed files:\n{diff_out}\n\nDiff stat:\n{patch}"
