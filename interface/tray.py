"""
interface/tray.py — System tray icon using pystray.
Works on Linux (AppIndicator), Windows, macOS.
"""
import threading
import webbrowser
from pathlib import Path
from typing import Optional

# Load the GUI backend only when the tray is actually started. Importing
# pystray selects a platform backend and may require an active display server.
pystray = None
Image = None
ImageDraw = None
TRAY_AVAILABLE = False

from core.config import config

_icon: Optional[object] = None
PORT = 7437


def _make_icon_image() -> "Image.Image":
    """Generate a simple icon if no icon file exists."""
    icon_path = Path(__file__).parent / "web" / "icon.png"
    if icon_path.exists():
        return Image.open(icon_path)
    img  = Image.new("RGB", (64, 64), color=(30, 158, 117))
    draw = ImageDraw.Draw(img)
    draw.text((10, 20), "OC", fill="white")
    return img


def _port() -> int:
    """The port the server binds (main.py: global.web_ui_port), not a hard-coded 7437."""
    try:
        return int(config.get("global.web_ui_port") or PORT)
    except (TypeError, ValueError):
        return PORT


def _ui_url(path: str = "") -> str:
    """UI URL.  It never carries the API token.

    Handing the token to the browser through its command line would expose it to
    every local user for as long as the launcher process lives (``ps`` and
    ``/proc/<pid>/cmdline`` are world-readable on most systems), defeating the
    owner-only token file.  The page asks for the token once per tab instead;
    ``ocbrain token --show`` prints it.
    """
    return f"http://localhost:{_port()}{path}"


def _open_ui(icon, item):
    webbrowser.open(_ui_url())


def _open_settings(icon, item):
    webbrowser.open(_ui_url("/static/settings.html"))


def _toggle_learning(icon, item):
    current = config.get("learning.training_enabled", True)
    config.set("learning.training_enabled", not current)
    print(f"[tray] Learning {'paused' if current else 'resumed'}")


def _check_updates(icon, item):
    from interface.updater import (
        FROZEN_UPDATE_MESSAGE, IS_FROZEN, NON_GIT_UPDATE_MESSAGE,
        check, self_update_supported,
    )
    result = check()
    if result.available:
        print(f"[tray] Update available: v{result.version}")
        if not self_update_supported():
            print(f"[tray] {FROZEN_UPDATE_MESSAGE if IS_FROZEN else NON_GIT_UPDATE_MESSAGE}")
    else:
        print("[tray] OCBrain is up to date.")


def _quit_app(icon, item):
    icon.stop()
    import os
    import signal
    os.kill(os.getpid(), signal.SIGTERM)


def start(orchestrator=None):
    global _icon, pystray, Image, ImageDraw, TRAY_AVAILABLE

    if not TRAY_AVAILABLE:
        try:
            import pystray as _pystray
            from PIL import Image as _Image, ImageDraw as _ImageDraw
        except Exception as exc:
            # pystray can fail with a display-backend exception (not only ImportError)
            # on headless Linux systems. Disable the optional tray without breaking
            # the rest of OCBrain's interfaces or importable helper functions.
            print(f"[tray] System tray unavailable: {exc}")
            return
        pystray = _pystray
        Image = _Image
        ImageDraw = _ImageDraw
        TRAY_AVAILABLE = True

    def _build_menu():
        learning_on = config.get("learning.training_enabled", True)
        return pystray.Menu(
            pystray.MenuItem("Open OCBrain",    _open_ui, default=True),
            pystray.MenuItem("Settings",         _open_settings),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Pause learning" if learning_on else "Resume learning",
                _toggle_learning,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Check for updates", _check_updates),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit",             _quit_app),
        )

    global _icon
    _icon = pystray.Icon(
        "OCBrain",
        _make_icon_image(),
        "OCBrain",
        menu=_build_menu(),
    )

    t = threading.Thread(target=_icon.run, daemon=True)
    t.start()
    print("[tray] System tray icon started.")
