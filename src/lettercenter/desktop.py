"""Open Letter Center in its own desktop window (pywebview), like a normal app.

Run with `lc app`, or from the desktop shortcut (pythonw -m lettercenter.desktop).
`lc app --browser` opens the same app in the default browser instead.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import webbrowser
from importlib import resources
from pathlib import Path

from . import app
from .config import load_env

APP_ID = "Lee.LetterCenter"
TITLE = "Letter Center"


def _project_root() -> Path:
    """The folder holding publications/ — the shortcut sets it, but find it if run elsewhere."""
    here = Path.cwd()
    if (here / "publications").exists():
        return here
    guess = Path(__file__).resolve().parents[2]
    return guess if (guess / "publications").exists() else here


def _set_window_icon() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, TITLE)
    ico = resources.files("lettercenter").joinpath("app_ui", "icon.ico")
    if not hwnd or not ico.is_file():
        return
    for size, which in ((16, 0), (32, 1)):  # ICON_SMALL, ICON_BIG
        handle = user32.LoadImageW(None, str(ico), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if handle:
            user32.SendMessageW(hwnd, 0x80, which, handle)  # WM_SETICON


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    os.chdir(_project_root())
    load_env()
    logging.basicConfig(level=logging.WARNING)
    from . import autopilot

    autopilot.log_to_file()
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    server, url, _token = app.serve()
    if "--browser" in argv:
        webbrowser.open(url)
        print("Letter Center is open in your browser. Leave this window open; press Ctrl+C to stop.")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            server.shutdown()
        return
    import webview

    webview.create_window(TITLE, url, width=1440, height=900, min_size=(1100, 700), background_color="#383E42")
    webview.start(_set_window_icon)
    server.shutdown()


if __name__ == "__main__":
    main()
