"""Normal, versioned migrations for persistent user data during app upgrades.

This runner is distinct from core.runtime.legacy_migration, which imports
mutable state from the deprecated old wheel-install layout exactly once.
Schema migrations are selected by persisted-data schema version, not by the
application version. Each step must be idempotent, additive, and non-destructive
so it can be retried if a process stops before its schema marker is advanced.
"""
import logging
import sqlite3
from contextlib import closing

from core.brain_version import CURRENT_SCHEMA_VERSION, brain_version_manager
from core.runtime.paths import (
    DATA_DIR,
    IS_SOURCE_CHECKOUT,
    MODULES_DIR,
    PROJECT_ROOT,
)

log = logging.getLogger(__name__)

ROOT = PROJECT_ROOT
DATA = DATA_DIR
MODULES = MODULES_DIR


def _validated_migrations():
    """Return a complete, ordered registry for every supported schema step."""
    migrations = sorted(_MIGRATIONS, key=lambda item: item["version"])
    versions = [item["version"] for item in migrations]
    expected = list(range(2, CURRENT_SCHEMA_VERSION + 1))
    if versions != expected:
        raise RuntimeError(
            "Schema migration registry must contain each version exactly once "
            f"from 2 through {CURRENT_SCHEMA_VERSION}; found {versions!r}"
        )
    return migrations


def run_migrations():
    """Run pending persistent-data migrations before runtime stores initialize."""
    current = brain_version_manager.schema_version
    if current < 1:
        raise RuntimeError(f"Unsupported persisted data schema version: {current}")
    if current > CURRENT_SCHEMA_VERSION:
        raise RuntimeError(
            f"Persisted data schema v{current} is newer than this OCBrain build "
            f"supports (v{CURRENT_SCHEMA_VERSION}); refusing downgrade access."
        )

    migrations = _validated_migrations()
    pending = [item for item in migrations if item["version"] > current]
    if not pending:
        log.info(f"[migrator] Data schema v{current} — no migrations needed.")
        return

    log.info(
        "[migrator] Applying %d persistent-data schema migration(s) from v%d to v%d",
        len(pending), current, CURRENT_SCHEMA_VERSION,
    )
    for migration in pending:
        version = migration["version"]
        name = migration["name"]
        log.info("[migrator] → v%d: %s", version, name)
        try:
            migration["fn"]()
            # Advance the durable marker only after the full migration succeeds.
            brain_version_manager.bump_schema(version)
        except Exception:
            log.exception(
                "[migrator] Schema v%d (%s) failed; marker remains at v%d. "
                "Startup is stopping; make the step safe to retry before retrying.",
                version, name, brain_version_manager.schema_version,
            )
            raise
        log.info("[migrator] ✓ data schema v%d complete", version)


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
    if MODULES.exists():
        for mod_dir in MODULES.iterdir():
            if not mod_dir.is_dir() or mod_dir.name.startswith("_"):
                continue
            if mod_dir.name in {"__pycache__"}:
                continue
            for sub in ["weights/active", "weights/previous", "weights/pending"]:
                (mod_dir / sub).mkdir(parents=True, exist_ok=True)

    # 3. Add schema_version to context.sqlite if missing
    ctx_db = DATA / "context.sqlite"
    if ctx_db.exists():
        # A failed persisted-data migration is a startup failure, not a warning.
        # BEGIN IMMEDIATE prevents concurrent app instances from racing this DDL.
        with closing(sqlite3.connect(str(ctx_db), timeout=30.0)) as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS schema_meta "
                    "(key TEXT PRIMARY KEY, value TEXT)"
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_meta VALUES ('schema_version', '2')"
                )
                conn.commit()
            except sqlite3.Error:
                conn.rollback()
                raise

    # 4. Ensure all __init__.py exist (source checkout only; packaged
    #    resource trees are immutable and already complete).
    if IS_SOURCE_CHECKOUT:
        for pkg in [ROOT/"core", ROOT/"modules", ROOT/"learning", ROOT/"interface"]:
            init = pkg / "__init__.py"
            if not init.exists():
                init.touch()


_MIGRATIONS = [
    {"version": 2, "name": "V2 brain state + dirs + schema", "fn": _migrate_v2},
    # Future: {"version": 3, "name": "...", "fn": _migrate_v3},
]
