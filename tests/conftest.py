import pytest
import atexit
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

# Ensure the root directory is in the python path for absolute imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Keep test-created SQLite/event/memory stores outside the checkout. Set this
# before importing modules that capture STATE_DIR or MEMORY_DIR.
_TEST_STATE_ROOT = Path(tempfile.mkdtemp(prefix="ocbrain-test-state-")).resolve()
os.environ["OCBRAIN_STATE_DIR"] = str(_TEST_STATE_ROOT)
atexit.register(shutil.rmtree, _TEST_STATE_ROOT, ignore_errors=True)


def _isolate_context_database() -> None:
    """``core.context`` opens ``data/context.sqlite`` when imported. Point that one import at a temporary
    database so no test opens or writes the checkout's copy (DEBT-012)."""
    tmp = tempfile.mkdtemp(prefix="ocbrain-test-context-")
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    checkout_db = os.path.realpath(Path(__file__).resolve().parent.parent / "data" / "context.sqlite")
    test_db = os.path.join(tmp, "context.sqlite")
    real_connect = sqlite3.connect

    def redirect(database, *args, **kwargs):
        return real_connect(test_db if os.path.realpath(str(database)) == checkout_db else database, *args, **kwargs)

    sqlite3.connect = redirect
    try:
        import core.context
    finally:
        sqlite3.connect = real_connect
    core.context.DB_PATH = Path(test_db)


_isolate_context_database()


def _run_from_a_throwaway_directory() -> None:
    """Event, memory, runtime-state and learning stores default to paths relative to the working directory
    (``.data/...``), and some are opened at import. Move away from the checkout before any test module is
    imported, so no test writes into its real state (DEBT-012). Subprocesses still import the checkout."""
    tmp = tempfile.mkdtemp(prefix="ocbrain-test-cwd-")
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    repo = str(Path(__file__).resolve().parent.parent)
    os.environ["PYTHONPATH"] = os.pathsep.join(p for p in (repo, os.environ.get("PYTHONPATH")) if p)
    os.chdir(tmp)


_run_from_a_throwaway_directory()


@pytest.fixture(autouse=True)
def _api_auth_opt_out(monkeypatch, tmp_path):
    """DEBT-025: the HTTP API is authenticated by default (interface/auth.py).

    The route-behaviour tests exercise handlers, not the boundary, so they opt out
    explicitly here.  tests/test_api_auth_boundary.py removes this override and
    tests the boundary itself.
    """
    from interface import auth, auth_audit

    class _NullAuditSink:
        """The opt-out waits for its audit record (interface/auth.py): give these tests a sink that
        stores nothing and always succeeds, so they see the opt-out take effect immediately.
        tests/test_api_auth_audit.py tests the real behaviour."""

        async def append(self, event_type, payload):
            return None

    auth_audit.set_sink(_NullAuditSink())
    # Resolving settings creates a token file even when auth is disabled: keep it out of data/ (DEBT-012).
    monkeypatch.setenv(auth.ENV_TOKEN_FILE, str(tmp_path / "isolated_api_token"))
    monkeypatch.setenv(auth.ENV_MODE, auth.MODE_DISABLED)
    auth.reset_cache_for_tests()
    yield
    auth.reset_cache_for_tests()
    auth_audit.set_sink(None)


@pytest.fixture
def temp_data_dir(tmp_path):
    """
    Provides a temporary directory for tests that need to write to disk.
    """
    return str(tmp_path)
