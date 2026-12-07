"""
core/migrator.py — Schema migration runner.
Runs automatically on startup if brain schema < app expected schema.
Each migration is a numbered function — never destructive, always additive.
Trained data is NEVER deleted during migration.
"""
import logging
import sqlite3
from pathlib import Path

from core.brain_version import brain_version_manager
from core.paths import APP_ROOT, DATA_DIR, IS_INSTALLED, MODULE_CODE_DIRS, MODULE_DATA_DIR

log = logging.getLogger(__name__)

ROOT    = APP_ROOT
DATA    = DATA_DIR


def run_migrations():
    """
    Entry point — called from main.py before anything else starts.
    Runs all pending migrations in order.
    """
    current = brain_version_manager.schema_version
    pending = [m for m in _MIGRATIONS if m["version"] > current]

    if not pending:
        log.info(f"[migrator] Schema v{current} — no migrations needed.")
        return

    log.info(f"[migrator] Running {len(pending)} migration(s) "
             f"from schema v{current}...")

    for migration in sorted(pending, key=lambda m: m["version"]):
        v    = migration["version"]
        name = migration["name"]
        log.info(f"[migrator] → v{v}: {name}")
        try:
            migration["fn"]()
            brain_version_manager.bump_schema(v)
            log.info(f"[migrator] ✓ v{v} complete")
        except Exception as e:
            log.error(f"[migrator] ✗ v{v} FAILED: {e}")
            log.error("[migrator] Stopping — fix migration before retrying.")
            raise


# ── Individual migrations ─────────────────────────────────────

def _migrate_v2():
    """
    V2 migration: add brain_state.json, add evals dir,
    ensure all modules have weights subdirs, ensure __init__.py files.
    Safe to run on V1 installs.
    """
    # 1. Create data/evals if missing
    (DATA / "evals").mkdir(parents=True, exist_ok=True)

    # 2. Ensure all module weight dirs exist
    seen_modules = set()
    for code_root in MODULE_CODE_DIRS:
        if not code_root.is_dir():
            continue
        for mod_code_dir in code_root.iterdir():
            if not mod_code_dir.is_dir() or mod_code_dir.name.startswith("_"):
                continue
            if mod_code_dir.name == "__pycache__" or not (mod_code_dir / "module.py").is_file():
                continue
            if mod_code_dir.name in seen_modules:
                continue
            seen_modules.add(mod_code_dir.name)
            mod_data_dir = MODULE_DATA_DIR / mod_code_dir.name
            # Installed builds migrate the legacy package-local weights in
            # BaseModule.__init__. Creating the target first would prevent that.
            if not IS_INSTALLED:
                for sub in ["weights/active", "weights/previous", "weights/pending"]:
                    (mod_data_dir / sub).mkdir(parents=True, exist_ok=True)

    # 3. Add schema_version to context.sqlite if missing
    ctx_db = DATA / "context.sqlite"
    if ctx_db.exists():
        try:
            conn = sqlite3.connect(str(ctx_db))
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_meta "
                "(key TEXT PRIMARY KEY, value TEXT)"
            )
            conn.execute(
                "INSERT OR IGNORE INTO schema_meta VALUES ('schema_version', '2')"
            )
            conn.commit()
            conn.close()
        except Exception as e:
            log.warning(f"[migrator] context.sqlite schema update skipped: {e}")

    # 4. Ensure all __init__.py exist
    for pkg in ([] if IS_INSTALLED else [ROOT/"core", ROOT/"modules", ROOT/"learning", ROOT/"interface"]):
        init = pkg / "__init__.py"
        if not init.exists():
            init.touch()


_MIGRATIONS = [
    {"version": 2, "name": "V2 brain state + dirs + schema", "fn": _migrate_v2},
    # Future: {"version": 3, "name": "...", "fn": _migrate_v3},
]
