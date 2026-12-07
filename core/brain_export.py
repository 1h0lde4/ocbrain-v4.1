"""
core/brain_export.py — Export/import a module's brain as a .ocbrain bundle.
Portable across machines. Allows sharing domain-specific trained modules.

Bundle format (.ocbrain = zip):
    manifest.json        — metadata, versions, module name
    weights/             — LoRA adapter files
    knowledge/           — ChromaDB snapshot (SQLite files)
    evals/               — eval set JSON
    pairs_sample.jsonl   — 100 training pair samples (for inspection)
"""
import json
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Optional, Union

from core.module_paths import module_child
from core.paths import APP_ROOT, DATA_DIR, IS_INSTALLED, MODULE_DATA_DIR, MODULES_DIR, module_code_dir

ROOT    = APP_ROOT
MODULES = MODULES_DIR
_DEFAULT_MODULES = MODULES
DATA    = DATA_DIR
EXPORTS = DATA / "exports"


def _module_code_path(name: str, *, required: bool = True) -> Path:
    """Resolve module source, while honoring an explicitly redirected module root."""
    if MODULES != _DEFAULT_MODULES:
        candidate = module_child(MODULES, name)
        if required and not candidate.is_dir():
            raise ValueError(f"Module '{name}' not found.")
        return candidate
    return module_code_dir(name, required=required)


def _module_data_path(name: str) -> Path:
    """Use a redirected source/data root in checkout mode and XDG data when installed."""
    if MODULES != _DEFAULT_MODULES and MODULE_DATA_DIR == MODULES_DIR:
        return module_child(MODULES, name)
    return module_child(MODULE_DATA_DIR, name)


# ── /import boundary (CTX-EXPORT-001, issue #54) ──────────────────────────────
# bundle_path is a server-side file path named by the HTTP caller (both /import
# routes). It may only name a ".ocbrain" file strictly inside the configured
# import root, and with no import root configured the import is refused: there
# is deliberately no implicit default directory.
_BUNDLE_SUFFIX = ".ocbrain"
_MSG_NO_ROOT = "Import is disabled: no import root is configured."
_MSG_OUTSIDE = "bundle_path must be a .ocbrain file inside the configured import root."


class BundlePathError(ValueError):
    """bundle_path is outside the import boundary, or no boundary is
    configured. The message is fixed: it echoes neither the input nor the
    root."""


def import_root() -> Optional[str]:
    """Canonical import root from `global.import_root`, or None when unset.

    Source checkouts retain project-root-relative paths (for example
    "data/exports"). Installed builds resolve those paths inside the
    persistent user data directory, never inside PyInstaller's temporary
    extraction directory or read-only site-packages.
    """
    from core.config import config

    configured = config.get("global.import_root")
    if not isinstance(configured, str) or not configured.strip():
        return None
    try:
        if IS_INSTALLED and not os.path.isabs(configured):
            relative = Path(configured)
            if relative.parts and relative.parts[0] == "data":
                relative = Path(*relative.parts[1:])
            return os.path.realpath(os.path.join(os.fspath(DATA_DIR), os.fspath(relative)))
        return os.path.realpath(os.path.join(os.fspath(ROOT), configured))
    except (OSError, ValueError):
        return None


def resolve_bundle_path(bundle_path: Union[str, Path]) -> Path:
    """Return the canonical bundle path, or raise BundlePathError.

    Containment is decided on canonical strings (os.path.realpath, symlinks
    followed) with candidate.startswith(root + os.sep): the separator keeps a
    sibling such as "<root>_evil" out, and the root itself is not a bundle.
    A relative bundle_path is taken relative to the import root, never the
    process working directory. The ".ocbrain" suffix is checked on the
    canonical path as defense in depth; it is NOT what keeps the path inside
    the root. Containment is checked before existence, so a caller cannot
    probe for files outside the root.
    """
    root = import_root()
    if root is None:
        raise BundlePathError(_MSG_NO_ROOT)
    try:
        candidate = os.path.realpath(os.path.join(root, os.fspath(bundle_path)))
    except (OSError, ValueError, TypeError):
        raise BundlePathError(_MSG_OUTSIDE) from None
    if not candidate.startswith(root.rstrip(os.sep) + os.sep):
        raise BundlePathError(_MSG_OUTSIDE)
    if not candidate.endswith(_BUNDLE_SUFFIX):
        raise BundlePathError(_MSG_OUTSIDE)
    return Path(candidate)


def _safe_read(path: Path, default: str) -> str:
    try:
        return path.read_text(encoding="utf-8").strip() or default
    except OSError:
        return default


def export_module(module_name: str, output_path: Optional[Path] = None) -> Path:
    """
    Export a module's brain to a .ocbrain bundle.
    Returns path to the created bundle.
    """
    from core.config import config
    from core.brain_version import brain_version_manager

    # SECURITY (CTX-EXPORT-001, KNOWN_ISSUES.md DEBT-019): module_name
    # reaches this function directly from an HTTP request body
    # (ExportRequest.module_name -- both interface/api.py's and
    # core/brain_api.py's /export routers call this same function) with
    # zero validation before this fix. It is used below to build mod_dir,
    # weights_src, kb_src, eval_src, raw_dir and output_path -- a
    # module_name like "../../../somewhere" lets export read *.json files
    # (eval_src, raw_dir.glob) and the fixed-name weights/active and
    # knowledge.db subpaths from outside modules/ and data/ and hand them
    # back inside the returned bundle, and a module_name containing "/" or
    # ".." lets output_path escape EXPORTS entirely. import_module() below already
    # applies this exact check to this exact field for the same reason
    # (as does module_factory.create()) -- kept consistent rather than
    # inventing a second convention. Regression coverage:
    # tests/test_brain_export_security.py.
    if not module_name.isidentifier():
        raise ValueError(
            f"Invalid module_name: {module_name!r}. "
            f"Use only letters, digits, underscores."
        )

    # .isidentifier() above is the naming rule; module_child() is the
    # filesystem boundary (single component, resolved path inside the root).
    mod_dir = _module_code_path(module_name)
    if not mod_dir.exists():
        raise ValueError(f"Module '{module_name}' not found.")

    EXPORTS.mkdir(parents=True, exist_ok=True)
    if output_path is None:
        ts = time.strftime("%Y%m%d_%H%M%S")
        output_path = module_child(EXPORTS, module_name, f"_{ts}.ocbrain")

    state      = config.get_module_state(module_name)
    brain_info = brain_version_manager.get_state().modules.get(module_name, {})

    manifest = {
        "format":          "ocbrain/1.0",
        "module_name":     module_name,
        "stage":           state.get("stage", "bootstrap"),
        "base_model":      state.get("base_model", ""),
        "lora_version":    brain_info.get("lora_version", 0),
        "training_pairs":  brain_info.get("total_training_pairs", 0),
        "kb_chunks":       brain_info.get("total_kb_chunks", 0),
        "exported_at":     time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "app_version":     _safe_read(ROOT / "version.txt", "0.0.0"),
    }

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)

        # 1. Manifest
        (tmp_path / "manifest.json").write_text(
            json.dumps(manifest, indent=2)
        )

        # 2. LoRA weights (active only)
        module_data_dir = _module_data_path(module_name)
        weights_src = module_data_dir / "weights" / "active"
        if weights_src.exists() and any(weights_src.iterdir()):
            shutil.copytree(weights_src, tmp_path / "weights")

        # 3. ChromaDB knowledge snapshot
        kb_src = module_data_dir / "knowledge.db"
        if kb_src.exists():
            kb_dest = tmp_path / "knowledge"
            kb_dest.mkdir()
            # ChromaDB stores as a directory — copy the whole thing
            if kb_src.is_dir():
                shutil.copytree(kb_src, kb_dest / "knowledge.db")
            else:
                shutil.copy2(kb_src, kb_dest / "knowledge.db")

        # 4. Eval set
        eval_src = module_child(DATA / "evals", module_name, ".json")
        if eval_src.exists():
            shutil.copy2(eval_src, tmp_path / "evals.json")

        # 5. Training pair sample (100 pairs max)
        raw_dir = module_child(DATA / "raw", module_name)
        if raw_dir.exists():
            pairs = []
            for f in sorted(raw_dir.glob("*.json"))[:100]:
                try:
                    pairs.append(json.loads(f.read_text()))
                except Exception:
                    continue
            if pairs:
                with open(tmp_path / "pairs_sample.jsonl", "w") as f:
                    for p in pairs:
                        f.write(json.dumps(p) + "\n")

        # 6. Zip everything
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for item in tmp_path.rglob("*"):
                if item.is_file():
                    zf.write(item, item.relative_to(tmp_path))

    print(f"[brain_export] Exported '{module_name}' → {output_path}")
    return output_path


def _safe_extractall(zf: zipfile.ZipFile, dest: Path) -> None:
    """Extract zf into dest, refusing any member whose path would resolve
    outside dest.

    This is defense-in-depth, not the fix for an exploitable write.
    CPython's zipfile already drops '..', '.', empty and drive/absolute
    components from member names before extracting (see
    ZipFile._extract_member), so a member named "../../evil" lands inside
    dest under a sanitized name instead of escaping -- checked
    empirically on Python 3.12.3 (plain extractall() left nothing outside
    dest), and the same filter is in the CPython 3.11 and 3.13 sources, i.e.
    across the project's supported range (>=3.11). What this helper adds is
    strictness: it rejects the
    whole bundle when any member name tries to leave dest, rather than
    silently rewriting the name, and it does so before anything is
    extracted. CodeQL (py/path-injection) still flags the extractall()
    call below; treat that as an open scanner finding, not proof of an
    exploitable write. Symlink members are not created by extractall(),
    so their targets are not a concern here.
    """
    dest = dest.resolve()
    for member in zf.infolist():
        target = (dest / member.filename).resolve()
        if not target.is_relative_to(dest):
            raise ValueError(
                f"Refusing to extract {member.filename!r} from bundle: "
                f"resolves outside the extraction directory."
            )
    zf.extractall(dest)


def import_module(bundle_path: Path, overwrite: bool = False) -> str:
    """
    Import a .ocbrain bundle.
    Returns the module name that was imported.

    bundle_path must resolve to a .ocbrain file inside `global.import_root`
    (see resolve_bundle_path); otherwise BundlePathError, and with no import
    root configured every import is refused.
    """
    from core.config import config

    # Containment first, existence second: checking existence first would let
    # a caller probe for files outside the import root.
    bundle_path = resolve_bundle_path(bundle_path)
    if not bundle_path.exists():
        raise FileNotFoundError(f"Bundle not found: {bundle_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)

        # Extract bundle
        with zipfile.ZipFile(bundle_path, "r") as zf:
            _safe_extractall(zf, tmp_path)

        # Read manifest
        manifest_path = tmp_path / "manifest.json"
        if not manifest_path.exists():
            raise ValueError("Invalid .ocbrain bundle — manifest.json missing.")
        manifest = json.loads(manifest_path.read_text())

        name    = manifest["module_name"]

        # SECURITY (CTX-EXPORT-001, KNOWN_ISSUES.md DEBT-019): name comes
        # directly from an attacker-controlled manifest.json and is used
        # below to build a filesystem path that gets shutil.rmtree()'d.
        # Without this check, a module_name like "../../etc" points that
        # deletion at an arbitrary directory outside modules/ entirely --
        # proven empirically against a sandboxed decoy before this fix
        # existed. Same validation module_factory.create() already applies
        # to this exact field for the same reason, kept consistent rather
        # than inventing a second convention.
        if not name.isidentifier():
            raise ValueError(
                f"Invalid module_name in manifest.json: {name!r}. "
                f"Use only letters, digits, underscores."
            )

        mod_dir = _module_code_path(name, required=False)

        if mod_dir.exists() and not overwrite:
            raise ValueError(
                f"Module '{name}' already exists. "
                f"Use overwrite=True to replace it."
            )

        # Create/replace module directory
        module_data_dir = _module_data_path(name)
        # Source checkouts store code and data side by side; never remove the
        # module's Python package when replacing its persisted knowledge.
        for item in ("weights", "knowledge.db"):
            target = module_data_dir / item
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()

        # Scaffold minimal module if no module.py in bundle
        from core.module_factory import create as factory_create
        try:
            factory_create(
                name=name,
                desc=manifest.get("desc", f"Imported module: {name}"),
                model=manifest.get("base_model", "mistral"),
                keywords=[],
                sources=[],
            )
        except ValueError:
            pass  # already registered during overwrite

        # Restore weights
        weights_src = tmp_path / "weights"
        if weights_src.exists():
            dest = module_data_dir / "weights" / "active"
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(weights_src, dest)

        # Restore ChromaDB
        kb_src = tmp_path / "knowledge" / "knowledge.db"
        if kb_src.exists():
            kb_dest = module_data_dir / "knowledge.db"
            if kb_dest.exists():
                shutil.rmtree(kb_dest) if kb_dest.is_dir() else kb_dest.unlink()
            if kb_src.is_dir():
                shutil.copytree(kb_src, kb_dest)
            else:
                shutil.copy2(kb_src, kb_dest)

        # Restore eval set
        eval_src = tmp_path / "evals.json"
        if eval_src.exists():
            eval_dest = module_child(DATA / "evals", name, ".json")
            eval_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(eval_src, eval_dest)

        # Update config stage
        config.set_module_state(name, "stage", manifest.get("stage", "bootstrap"))

    print(f"[brain_export] Imported '{name}' from {bundle_path}")
    return name
