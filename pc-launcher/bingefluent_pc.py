"""
刷剧英语 BingeFluent · Windows 独立客户端启动器
双击即可在独立无边框桌面窗口中打开刷剧英语，无需安装 Python，自动连接永久云端服务器并实时同步手机端数据。
"""
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

APP_URL = "https://bingefluent.onrender.com"


def find_chromium_browser() -> str | None:
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("LocalAppData", ""))
        / "Google" / "Chrome" / "Application" / "chrome.exe",
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    return shutil.which("msedge") or shutil.which("chrome")


def main() -> None:
    browser = find_chromium_browser()
    if browser:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.Popen(
                [
                    browser,
                    f"--app={APP_URL}",
                    "--new-window",
                    "--window-size=1280,820",
                ],
                creationflags=flags,
            )
            return
        except Exception:
            pass
    webbrowser.open(APP_URL)


if __name__ == "__main__":
    main()
