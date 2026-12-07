"""
core/module_factory.py — Scaffolds a new custom module from the template.
Called by CLI wizard and Web UI form.
"""
import shutil
from pathlib import Path
from core.config import config
from core.module_paths import module_child
from core.paths import (
    MODULE_CODE_DIRS,
    MODULE_DATA_DIR,
    MODULES_DIR,
    USER_MODULES_DIR,
)

_DEFAULT_MODULES_DIR = MODULES_DIR
_DEFAULT_MODULE_DATA_DIR = MODULE_DATA_DIR


def _module_data_dir(name: str) -> Path:
    """Resolve writable module state, honoring isolated source-root test overrides."""
    if MODULES_DIR != _DEFAULT_MODULES_DIR and MODULE_DATA_DIR == _DEFAULT_MODULE_DATA_DIR:
        return module_child(MODULES_DIR, name)
    return module_child(MODULE_DATA_DIR, name)
TEMPLATE_DIR = MODULES_DIR / "_template"


def create(
    name: str,
    desc: str,
    model: str,
    keywords: list[str],
    sources: list[str],
) -> Path:
    """
    Scaffold a new module. Returns the path to the new module folder.
    Raises ValueError on invalid name or duplicate.

    SECURITY (RCE-001, see KNOWN_ISSUES.md DEBT-021): disabled by default as
    an emergency containment measure. Set global.module_factory_enabled =
    true in settings.toml to re-enable. This gate sits here, in the one
    function every entry point (the /modules/new route, both bundle-import
    routers, and the local CLI wizard) converges on, rather than in any
    individual caller, so no entry point can bypass it by omission.
    """
    if not config.get("global.module_factory_enabled", False):
        raise RuntimeError(
            "Module creation is temporarily disabled (RCE-001 containment, "
            "see KNOWN_ISSUES.md DEBT-021). Set "
            "global.module_factory_enabled = true in settings.toml to "
            "re-enable once the fix in this file's placeholder-substitution "
            "step is confirmed deployed."
        )

    name = name.strip().lower().replace(" ", "_")
    if not name.isidentifier():
        raise ValueError(f"Invalid module name: '{name}'. Use only letters, digits, underscores.")

    # Reject collisions with either bundled modules or user-created modules.
    module_roots = tuple(dict.fromkeys((MODULES_DIR, *MODULE_CODE_DIRS, USER_MODULES_DIR)))
    for root in module_roots:
        existing = module_child(root, name)
        if existing.exists():
            raise ValueError(f"Module '{name}' already exists.")

    # The source checkout writes beside bundled modules; an installed package
    # writes user-created module code to the persistent user data directory.
    # Honor a caller-supplied module root (also used by isolated deployments
    # and tests); otherwise use the persistent custom-module directory.
    destination_root = (
        MODULES_DIR if USER_MODULES_DIR == _DEFAULT_MODULES_DIR else USER_MODULES_DIR
    )
    dest = module_child(destination_root, name)  # .isidentifier() above is the naming rule
    if dest.exists():
        # This message is returned verbatim in the 400 body of POST
        # /modules/new (HTTPException(400, str(e))), so it must not carry the
        # absolute install path. The module name is enough for the caller.
        raise ValueError(f"Module '{name}' already exists.")

    # 1. Copy template folder
    shutil.copytree(TEMPLATE_DIR, dest)

    # 2. Substitute placeholders in module.py
    #
    # SECURITY (RCE-001, KNOWN_ISSUES.md DEBT-021): name/desc are embedded
    # as CODE here, not merely as data -- the substituted text becomes part
    # of a Python source file that gets imported. repr() is the only
    # substitution that is safe for this by construction: it always
    # produces a syntactically valid Python string literal that evaluates
    # back to the exact original string, for any input whatsoever,
    # regardless of quotes/newlines/backslashes/unicode it contains. This
    # does not depend on name's .isidentifier() check above, or on desc
    # being validated at all -- that's deliberate. Validation is
    # defense-in-depth here, not the security mechanism; do not replace
    # this with a character blacklist.
    mod_file = dest / "module.py"
    text = mod_file.read_text()
    text = text.replace("{{NAME}}", repr(name)).replace("{{DESC}}", repr(desc))
    mod_file.write_text(text)

    # 3. Create writable weights beside the persistent module data, not
    # beside source code (which is read-only for installed packages).
    module_data_dir = _module_data_dir(name)
    for sub in ["weights/active", "weights/previous", "weights/pending"]:
        (module_data_dir / sub).mkdir(parents=True, exist_ok=True)

    # 4. Register in all three config files
    config.register_module(name, model, keywords, sources)

    print(f"[factory] Created module '{name}' at {dest}")
    return dest
