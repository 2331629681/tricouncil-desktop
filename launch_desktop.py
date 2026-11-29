"""Native Windows desktop launcher for TriCouncil Desktop.

Handles pythonw.exe (where sys.stdout/sys.stderr are None), prevents uvicorn
isatty crashes, reuses an existing local instance if already running, and avoids
premature shutdown when Edge/Chrome hands off the app window to an existing process.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("TRICOUNCIL_DATA_DIR", str(ROOT / ".data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Under pythonw.exe, sys.stdout and sys.stderr are None, which crashes uvicorn's
# default logging formatter (`sys.stderr.isatty()`). Always attach a real UTF-8 log file.
LOG_FILE = DATA_DIR / "desktop.log"
_log_fh = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
if sys.stdout is None:
    sys.stdout = _log_fh
if sys.stderr is None:
    sys.stderr = _log_fh

sys.path.insert(0, str(ROOT))

import uvicorn
from app.server import create_desktop_app


PREFERRED_PORT = 18765


def show_error_dialog(title: str, message: str) -> None:
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
        except Exception:
            pass


def is_server_alive(base_url: str, timeout: float = 0.8) -> bool:
    try:
        with urllib.request.urlopen(f"{base_url}/healthz", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def find_free_port(preferred: int = PREFERRED_PORT) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return preferred


def find_app_browser() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def wait_for_server(base_url: str, timeout_sec: float = 12.0) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if is_server_alive(base_url, timeout=0.8):
            return True
        time.sleep(0.15)
    return False


def open_desktop_window(base_url: str) -> subprocess.Popen | None:
    browser = find_app_browser()
    if not browser:
        webbrowser.open(base_url)
        return None
    profile_dir = DATA_DIR / "browser-profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        [
            browser,
            f"--app={base_url}",
            "--new-window",
            "--window-size=1440,920",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main() -> None:
    # 1. Reuse already-running instance on preferred port if alive
    preferred_url = f"http://127.0.0.1:{PREFERRED_PORT}"
    if is_server_alive(preferred_url):
        open_desktop_window(preferred_url)
        return

    port = find_free_port(PREFERRED_PORT)
    base_url = f"http://127.0.0.1:{port}"

    app = create_desktop_app()
    # log_config=None avoids uvicorn calling isatty() under pythonw.exe
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    if not wait_for_server(base_url):
        show_error_dialog(
            "TriCouncil Desktop 启动失败",
            f"本地服务未能在 {base_url} 就绪，请查看日志：\n{LOG_FILE}",
        )
        sys.exit(1)

    t0 = time.monotonic()
    proc = open_desktop_window(base_url)
    if proc is not None:
        try:
            proc.wait()
        except KeyboardInterrupt:
            pass
        # If Edge/Chrome handed off the window to an existing browser process (<3s),
        # keep the local backend alive so the opened desktop window stays responsive.
        if (time.monotonic() - t0) < 3.0:
            try:
                while thread.is_alive():
                    time.sleep(1.0)
            except KeyboardInterrupt:
                pass
    else:
        try:
            while thread.is_alive():
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass

    server.should_exit = True
    thread.join(timeout=3.0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        err = traceback.format_exc()
        _log_fh.write(err + "\n")
        _log_fh.flush()
        show_error_dialog("TriCouncil Desktop 运行异常", f"{err}\n\n日志文件：{LOG_FILE}")
        sys.exit(1)
