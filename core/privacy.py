"""
core/privacy.py — Enforces privacy settings across all layers.
Every write to disk or network call checks through this guard.
"""
from pathlib import Path
from .config import config
from .module_paths import module_child
from core.paths import DATA_DIR


class PrivacyGuard:
    def can_save_history(self) -> bool:
        return bool(config.get("privacy.save_history", True))

    def can_save_training(self) -> bool:
        return bool(config.get("privacy.save_training_pairs", True))

    def can_crawl(self, module_name: str) -> bool:
        if not config.get("learning.training_enabled", True):
            return False
        module_cfg = config.get(f"modules.{module_name}", {}) or {}
        return bool(module_cfg.get("enabled", True))

    def wipe_module_data(self, module_name: str):
        """Delete all raw pairs and chunks for a module."""
        import shutil
        for folder in ["raw", "chunks"]:
            # module_name is an identifier, never a path: route it through the shared
            # containment helper so '../x' or an absolute path cannot aim
            # shutil.rmtree outside data/raw and data/chunks (CTX-EXPORT-001 class).
            # Raises InvalidModuleName before anything is deleted.
            p = module_child(DATA_DIR / folder, module_name)
            if p.exists():
                shutil.rmtree(p)
        # Also wipe ChromaDB — handled by calling module.db.reset()

    def wipe_all(self):
        """Nuclear option — wipe all user data."""
        import shutil
        for folder in ["raw", "chunks"]:
            p = DATA_DIR / folder
            if p.exists():
                shutil.rmtree(p)
                p.mkdir(parents=True)
        # Wipe SQLite context
        ctx = DATA_DIR / "context.sqlite"
        if ctx.exists():
            ctx.unlink()


privacy = PrivacyGuard()
