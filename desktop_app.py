import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
VENV_SCRIPTS = BASE_DIR / ".venv" / "Scripts"
VENV_PYTHON = VENV_SCRIPTS / "python.exe"
VENV_PYTHONW = VENV_SCRIPTS / "pythonw.exe"

# When launched via pythonw.exe (no console), sys.stdout / sys.stderr are None.
if sys.stdout is None or sys.stderr is None:
    _log_file = open(DATA_DIR / "app.log", "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = _log_file
    if sys.stderr is None:
        sys.stderr = _log_file

# Auto-relaunch with the project's .venv if opened in Thonny / system Python
if VENV_PYTHON.exists() and Path(sys.executable).resolve().parent != VENV_SCRIPTS.resolve():
    print("检测到当前未使用项目虚拟环境，正在自动切换至 .venv 启动「刷剧英语 BingeFluent」...")
    launcher = VENV_PYTHONW if VENV_PYTHONW.exists() else VENV_PYTHON
    subprocess.Popen(
        [str(launcher), str(Path(__file__).resolve())],
        cwd=str(BASE_DIR),
    )
    sys.exit(0)

sys.path.insert(0, str(BASE_DIR))

import uvicorn  # noqa: E402
from backend.main import app  # noqa: E402

PREFERRED_PORT = 18765


def is_server_alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.8) as resp:
            return resp.status == 200
    except Exception:
        return False


def find_free_port(preferred: int = PREFERRED_PORT) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", port))
                return s.getsockname()[1]
            except OSError:
                continue
    return preferred


def wait_for_server(port: int, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_server_alive(port):
            return True
        time.sleep(0.15)
    return False


def find_edge_exe() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def launch_edge_app_window(url: str) -> subprocess.Popen | None:
    edge = find_edge_exe()
    if not edge:
        return None
    local_app_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    profile_dir = Path(local_app_data) / "BingeFluent" / "EdgeAppProfile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        [
            edge,
            f"--app={url}",
            f"--user-data-dir={profile_dir}",
            "--window-size=1280,820",
            "--no-first-run",
            "--no-default-browser-check",
        ]
    )


def main() -> None:
    if is_server_alive(PREFERRED_PORT):
        url = f"http://127.0.0.1:{PREFERRED_PORT}"
        print(f"检测到刷剧英语服务已在运行，正在打开窗口：{url}")
        proc = launch_edge_app_window(url)
        if not proc:
            webbrowser.open(url)
        return

    port = find_free_port(PREFERRED_PORT)
    url = f"http://127.0.0.1:{port}"

    # Bind to 0.0.0.0 so Android & iPhone devices on the same Wi-Fi can connect!
    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=port,
        log_config=None,
    )
    server = uvicorn.Server(config)

    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    if not wait_for_server(port):
        print("后端服务启动超时，请检查端口或依赖。")
        sys.exit(1)

    print(f"刷剧英语 BingeFluent 已启动：{url}（已开放局域网手机连接）")

    proc = launch_edge_app_window(url)
    if proc is not None:
        started_at = time.time()
        try:
            proc.wait()
            if time.time() - started_at < 5.0:
                while server_thread.is_alive():
                    time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            server.should_exit = True
        return

    try:
        import webview

        webview.create_window(
            title="刷剧英语 BingeFluent · 刷着剧就流利了",
            url=url,
            width=1280,
            height=820,
            min_size=(960, 640),
            background_color="#0f1117",
        )
        webview.start()
    except Exception:
        webbrowser.open(url)
        try:
            while server_thread.is_alive():
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    finally:
        server.should_exit = True


if __name__ == "__main__":
    main()
