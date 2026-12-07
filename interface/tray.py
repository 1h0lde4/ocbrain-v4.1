"""
interface/tray.py — System tray icon using pystray.
Works on Linux (AppIndicator), Windows, macOS.
"""
import threading
import webbrowser
from pathlib import Path
from typing import Optional

# Pillow can be imported without a desktop session. pystray cannot: on Linux
# its import selects the Xorg backend and opens DISPLAY immediately. Keep
# module import safe for headless servers and load pystray only in start().
try:
    from PIL import Image, ImageDraw
    TRAY_AVAILABLE = True
except ImportError:
    Image = ImageDraw = None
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
    from interface.updater import check
    result = check()
    if result.available:
        print(f"[tray] Update available: v{result.version}")
    else:
        print("[tray] OCBrain is up to date.")


def _quit_app(icon, item):
    icon.stop()
    import os
    import signal

    # On Windows os.kill(pid, SIGTERM) maps to TerminateProcess, which skips
    # Python's SIGTERM handler and the service's async cleanup. Raising the
    # signal inside this process invokes the installed Python handler instead.
    if hasattr(signal, "raise_signal"):
        signal.raise_signal(signal.SIGTERM)
    else:
        os.kill(os.getpid(), signal.SIGTERM)


def start(orchestrator=None):
    if not TRAY_AVAILABLE:
        print("[tray] Pillow is not installed — tray icon disabled.")
        return

    try:
        import pystray
    except Exception as exc:
        # Importing pystray may initialize a platform display backend. A
        # headless Linux service must continue running without a tray icon.
        print(f"[tray] System tray unavailable: {exc}")
        return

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
    try:
        _icon = pystray.Icon(
            "OCBrain",
            _make_icon_image(),
            "OCBrain",
            menu=_build_menu(),
        )
        t = threading.Thread(target=_icon.run, daemon=True)
        t.start()
    except Exception as exc:
        _icon = None
        print(f"[tray] Could not start system tray icon: {exc}")
        return
    print("[tray] System tray icon started.")
