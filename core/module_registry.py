"""
core/module_registry.py — Auto-discovers all modules at startup.
Scans modules/ for any folder containing a valid module.py with a Module class.
No manual import needed anywhere — just drop in a folder.
"""
import importlib
import sys
from pathlib import Path
from typing import Optional

from core.module_paths import module_child
from modules.base import BaseModule
from core.paths import MODULE_CODE_DIRS, MODULES_DIR, module_code_dir
_SKIP = {"__pycache__", "_template", "base"}


def load_all() -> dict[str, BaseModule]:
    """
    Returns dict of {module_name: Module instance}.
    Called once at startup by main.py.
    """
    modules: dict[str, BaseModule] = {}

    # Extend the regular 'modules' package search path to include durable
    # user-created modules without writing them into the installed package.
    module_package = importlib.import_module("modules")
    for code_root in MODULE_CODE_DIRS:
        if not code_root.is_dir():
            continue
        package_path = str(code_root)
        if package_path not in module_package.__path__:
            module_package.__path__.append(package_path)

    paths = []
    seen = set()
    for code_root in MODULE_CODE_DIRS:
        if not code_root.is_dir():
            continue
        for candidate in sorted(code_root.iterdir()):
            if candidate.name in seen:
                continue
            seen.add(candidate.name)
            paths.append(candidate)

    for path in paths:
        if not path.is_dir():
            continue
        if path.name in _SKIP or path.name.startswith("."):
            continue
        mod_file = path / "module.py"
        if not mod_file.is_file():
            continue

        try:
            mod_path = f"modules.{path.name}.module"
            module   = importlib.import_module(mod_path)
            instance = module.Module()

            # Validate it's a proper BaseModule subclass
            if not isinstance(instance, BaseModule):
                print(f"[registry] Skipping {path.name}: Module is not a BaseModule subclass")
                continue

            modules[path.name] = instance
            print(f"[registry] Loaded module: {path.name} (stage={instance.health()['stage']})")

        except Exception as e:
            print(f"[registry] Failed to load {path.name}: {e}")

    return modules


def reload_module(module_name: str, existing: dict) -> Optional[BaseModule]:
    """Hot-reload a single module after weight update."""
    # Preserve the explicit bundled root as the first lookup boundary; this
    # also keeps callers that supply an isolated module root working.
    # Validate the caller-supplied component before catching a missing module.
    path = module_child(MODULES_DIR, module_name) / "module.py"
    if not path.is_file():
        try:
            path = module_code_dir(module_name) / "module.py"
        except FileNotFoundError:
            return None
    if not path.exists():
        return None
    try:
        mod_path = f"modules.{module_name}.module"
        if mod_path in sys.modules:
            importlib.reload(sys.modules[mod_path])
        module   = importlib.import_module(mod_path)
        instance = module.Module()
        existing[module_name] = instance
        return instance
    except Exception as e:
        print(f"[registry] Failed to reload {module_name}: {e}")
        return None
