"""
interface/auth.py -- authentication boundary for the HTTP API (DEBT-025).

Design (see docs/reports/api-exposure-and-auth-boundary-oct2026.md):

* Default-on, fail-closed.  Every HTTP request must carry
  ``Authorization: Bearer <token>`` unless its method and path are in the
  explicit public allowlist below.  A route added later is protected by default;
  it becomes public only by an edit to this file.
* One per-installation secret, never derived from request content.  Source, in
  order: the ``OCBRAIN_API_TOKEN`` environment variable, else the token file,
  created on first start with mode 0600 (owner-only ACL on Windows).  The token
  is never logged, never placed in an event and never put on a command line.
* Comparison is constant-time (``hmac.compare_digest``).
* Implemented as a pure ASGI middleware, not a per-route dependency: the check
  is explicit, sits in front of routing (so unknown paths do not reveal which
  routes exist), and does not buffer streaming (SSE) responses.
* In required mode the ``Host`` header must name this machine (``localhost``,
  ``127.0.0.1``, ``::1`` or an explicitly configured name).  That closes the DNS
  rebinding route to the public shell and its token prompt.
* The token file is re-checked on every request (one ``stat``): replacing or
  deleting it revokes the old token at once, without a restart
  (``ocbrain token --rotate``).
* Denials are audited, with a bounded rate: a structured WARNING and an
  ``api.auth_denied`` event carrying the reason code, method and a sanitised
  path, never the credential.  Every transition of the opt-out, in both
  directions, is logged and emitted.
* Authentication is not authorisation.  Authenticated control-plane requests are
  still outside GovernanceKernel (DEBT-025's second finding); this module does
  not change that.

Opting out is explicit and loud: ``OCBRAIN_API_AUTH=disabled`` or
``global.api_auth = "disabled"``.  Any other value, including a typo, resolves to
"required".
"""
from __future__ import annotations

import asyncio
import getpass
import hashlib
import hmac
import json
import logging
import ntpath
import os
import posixpath
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable, Mapping, MutableMapping, Optional

from core.runtime.paths import IS_SOURCE_CHECKOUT
from interface import auth_audit
from interface.headers import SECURITY_HEADERS

log = logging.getLogger(__name__)

MODE_REQUIRED = "required"
MODE_DISABLED = "disabled"

ENV_MODE = "OCBRAIN_API_AUTH"
ENV_TOKEN = "OCBRAIN_API_TOKEN"
ENV_TOKEN_FILE = "OCBRAIN_API_TOKEN_FILE"
ENV_ALLOWED_HOSTS = "OCBRAIN_API_ALLOWED_HOSTS"

MIN_TOKEN_LENGTH = 32
# Token location for a source checkout.  Frozen (PyInstaller) and wheel installs use
# a persistent per-user directory instead: see default_token_path().
DEFAULT_TOKEN_PATH = Path(__file__).resolve().parent.parent / "data" / "api_token"

_IS_WINDOWS = os.name == "nt"  # a module constant so tests can exercise both branches

# ── Public allowlist ─────────────────────────────────────────────────────────
# Deny by default.  Everything not listed here needs the bearer token.
# Only GET/HEAD may be public.  What is public, and why:
#   "/"        the static HTML shell (no data; the page then authenticates its calls)
#   "/static/" static assets (settings page, auth.js, icons)
# The interactive API docs (/docs, /redoc) are disabled: they load third-party
# scripts from a CDN into the same origin as the UI (and its sessionStorage) and
# cannot work offline.  The OpenAPI schema (/openapi.json) needs the token.
PUBLIC_METHODS = frozenset({"GET", "HEAD"})
PUBLIC_EXACT_PATHS = frozenset({"/"})
PUBLIC_PATH_PREFIXES = ("/static/",)

# Hostnames accepted in the Host header (required mode).  Names only; the port is
# not compared: DNS rebinding changes the name, not the port.
DEFAULT_ALLOWED_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

# Denial reason codes (what is logged and emitted; the HTTP body is always generic).
REASON_MISSING = "missing"
REASON_MALFORMED = "malformed"
REASON_AMBIGUOUS = "ambiguous"
REASON_INVALID = "invalid"
REASON_HOST = "host"
REASON_THROTTLED = "throttled"

EVENT_DENIED = "api.auth_denied"
EVENT_DISABLED = "api.auth_disabled"
EVENT_ENABLED = "api.auth_enabled"

# Denial logging is bounded: at most THROTTLE_BURST logged/emitted denials per
# THROTTLE_WINDOW_S seconds.  Requests are still rejected; only the noise is capped.
THROTTLE_WINDOW_S = 10.0
THROTTLE_BURST = 20


class AuthConfigError(RuntimeError):
    """The authentication configuration is unusable.  Callers must fail closed."""


class TokenExposedError(AuthConfigError):
    """The token file can be reached by other users.  ``reason`` says how (never a secret)."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


class TokenRevokedError(AuthConfigError):
    """The token was recorded as exposed earlier: exposure means compromise (Policy B)."""


@dataclass(frozen=True)
class AuthSettings:
    mode: str
    token: Optional[bytes]  # None only when mode == MODE_DISABLED
    source: Optional[str] = None       # "env" | "file" | None
    signature: Optional[tuple] = None  # token-file identity when source == "file"


# ── Mode resolution ──────────────────────────────────────────────────────────

def resolve_mode(configured: Optional[Any] = None) -> str:
    """Environment overrides config; only the exact value 'disabled' disables."""
    raw = os.environ.get(ENV_MODE)
    if raw is None:
        raw = configured
    if raw is None:
        return MODE_REQUIRED
    value = str(raw).strip().lower()
    if value == MODE_DISABLED:
        return MODE_DISABLED
    if value != MODE_REQUIRED:
        log.warning("Unrecognised API auth mode %r; failing closed to %r.", value[:32], MODE_REQUIRED)
    return MODE_REQUIRED


# ── Token location ───────────────────────────────────────────────────────────

def default_token_path(frozen: Optional[bool] = None, platform: Optional[str] = None,
                       env: Optional[Mapping[str, str]] = None, home: Optional[str] = None) -> Path:
    """Where the token file lives when OCBRAIN_API_TOKEN_FILE is not set.

    A source checkout keeps it in ``data/``.  A frozen ``--onefile`` build must not:
    there ``__file__`` sits in a per-run temporary directory, so the token would
    change on every start and a separate CLI process could never find it.  A wheel
    install must not either: there ``__file__`` resolves inside site-packages, which
    may be read-only and is replaced on upgrade.  Both use a persistent per-user
    directory instead.
    """
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if not frozen and IS_SOURCE_CHECKOUT:
        return DEFAULT_TOKEN_PATH
    platform = platform or sys.platform
    env = os.environ if env is None else env
    home = home or str(Path.home())
    if platform.startswith("win"):
        base = env.get("LOCALAPPDATA") or ntpath.join(home, "AppData", "Local")
        return Path(ntpath.join(base, "OCBrain", "api_token"))
    if platform == "darwin":
        return Path(posixpath.join(home, "Library", "Application Support", "OCBrain", "api_token"))
    base = env.get("XDG_DATA_HOME") or posixpath.join(home, ".local", "share")
    return Path(posixpath.join(base, "ocbrain", "api_token"))


def token_path() -> Path:
    override = os.environ.get(ENV_TOKEN_FILE)
    return Path(override) if override else default_token_path()


# ── Token file protection ────────────────────────────────────────────────────

def _validate_token(value: str, source: str) -> str:
    value = value.strip()
    if len(value) < MIN_TOKEN_LENGTH:
        raise AuthConfigError(
            f"API token from {source} is shorter than {MIN_TOKEN_LENGTH} characters; "
            "refusing to use it. Delete the file (or unset the variable) to generate a new one."
        )
    return value


def _run_tool(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=20)


def _windows_current_sid() -> str:
    """SID of the current user, via ``whoami``.  Locale-independent, unlike names."""
    out = _run_tool(["whoami", "/user", "/fo", "csv", "/nh"]).stdout.strip()
    fields = [f.strip().strip('"') for f in out.split('","')]
    if len(fields) < 2 or not fields[-1].startswith("S-1-"):
        raise AuthConfigError("could not determine the current user's SID (whoami output unexpected)")
    return fields[-1]


# SDDL trustee codes that may appear in the token file's ACL.  SYSTEM, Administrators and
# OWNER RIGHTS cannot be kept out of a file (administrators can take ownership), so they
# are not "other principals"; the invariant is that nobody else is granted anything.
_WINDOWS_ALWAYS_ALLOWED_TRUSTEES = frozenset({"SY", "BA", "OW"})
_WINDOWS_TRUSTEE_NAMES = {
    "WD": "Everyone", "BU": "BUILTIN\\Users", "AU": "Authenticated Users", "IU": "Interactive",
    "AN": "Anonymous", "BG": "BUILTIN\\Guests", "S-1-5-32-546": "BUILTIN\\Guests", "NU": "Network",
    "CO": "Creator Owner", "PU": "Power Users", "RC": "Restricted Code",
}


def _windows_acl_sddl(path: Path) -> str:
    """The file's DACL as SDDL (SIDs, so independent of the Windows display language)."""
    workdir = tempfile.mkdtemp(prefix="ocb-sddl-")
    out = os.path.join(workdir, "acl.txt")
    try:
        res = _run_tool(["icacls", str(path), "/save", out])
        if res.returncode != 0 or not os.path.exists(out):
            raise AuthConfigError(f"could not read the ACL of {path} (icacls /save exit {res.returncode})")
        raw = open(out, "rb").read()
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    for encoding in ("utf-16", "utf-8"):  # icacls writes UTF-16 with a BOM
        try:
            return raw.decode(encoding)
        except UnicodeError:
            continue
    return raw.decode("latin-1")


def _sddl_trustees(sddl: str) -> list[str]:
    """Trustees of every entry in the DACL that is not a deny entry: ['SY', 'BA', 'S-1-5-21-...', ...].

    An entry this parser cannot read (a conditional entry nests parentheses) is an error: dropping
    it silently would drop every entry after it as well.
    """
    dacl = re.search(r"D:[A-Z]*((?:\([^()]*\))+)", sddl)
    if dacl is None:
        raise AuthConfigError("could not parse the ACL of the token file (no DACL found)")
    if sddl[dacl.end():].startswith("("):
        raise AuthConfigError("could not parse the ACL of the token file (an access entry the parser cannot read)")
    trustees = []
    for ace in re.findall(r"\(([^()]*)\)", dacl.group(1)):
        fields = ace.split(";")
        if len(fields) < 6:
            raise AuthConfigError("could not parse the ACL of the token file (a malformed access entry)")
        if fields[0] not in ("D", "OD"):
            trustees.append(fields[5])
    return trustees


def _dacl_is_protected(sddl: str) -> bool:
    """True when the DACL no longer inherits entries from the directory."""
    found = re.search(r"D:([A-Z]*)", sddl)
    return bool(found and "P" in found.group(1))


def _create_private_file_windows(path: Path, sid: str) -> int:
    """CreateFileW with an owner-only, non-inheriting DACL; returns a writable descriptor.

    The security descriptor is applied by the same call that creates the file, so there is no
    instant at which another account can open it.
    """
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class SecurityAttributes(ctypes.Structure):
        _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", wintypes.LPVOID),
                    ("bInheritHandle", wintypes.BOOL)]

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    convert = advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.LPVOID), wintypes.LPVOID]
    convert.restype = wintypes.BOOL
    create = kernel32.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(SecurityAttributes),
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    kernel32.LocalFree.argtypes = [wintypes.LPVOID]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    descriptor = wintypes.LPVOID()
    # D:P = protected DACL; one entry: allow, file all access, this user.  1 = SDDL_REVISION_1
    if not convert(f"D:P(A;;FA;;;{sid})", 1, ctypes.byref(descriptor), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        attributes = SecurityAttributes(ctypes.sizeof(SecurityAttributes), descriptor, False)
        handle = create(
            str(path),
            0x40000000,                 # GENERIC_WRITE
            0x00000001 | 0x00000002,    # share read and write, as open() does
            ctypes.byref(attributes),
            1,                          # CREATE_NEW: never reuse an existing file
            0x00000080,                 # FILE_ATTRIBUTE_NORMAL
            None,
        )
        error = ctypes.get_last_error()
    finally:
        kernel32.LocalFree(descriptor)
    if handle == wintypes.HANDLE(-1).value:  # INVALID_HANDLE_VALUE
        raise ctypes.WinError(error)  # an existing file raises FileExistsError
    try:
        return msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_NOINHERIT)
    except BaseException:
        kernel32.CloseHandle(handle)
        raise


def _create_private_file(path: Path) -> int:
    """Create ``path``, which must not exist, private from its first instant.

    POSIX gets that from the mode.  Windows ignores the mode, and tightening the ACL afterwards
    is too late: the content is readable in between, and a handle opened then keeps its access.
    """
    if _IS_WINDOWS:
        return _create_private_file_windows(path, _windows_current_sid())
    return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)


def _refuse_if_reachable(path: Path, sid: str, sddl: str) -> None:
    trustees = _sddl_trustees(sddl)
    mine = {sid} | ({"LA"} if sid.endswith("-500") else set())  # SDDL prints the built-in Administrator as "LA"
    extra = sorted(set(trustees) - set(_WINDOWS_ALWAYS_ALLOWED_TRUSTEES) - mine)
    if extra:
        named = ", ".join(_WINDOWS_TRUSTEE_NAMES.get(t, t) for t in extra)
        raise TokenExposedError(
            f"API token file {path} can be reached by other principals with access: {named}. "
            "Treat that token as exposed: it is refused and recorded as compromised, and the file is left as it is. "
            "It stays refused even after the permissions are tightened (exposure means compromise): replace it "
            "with `ocbrain token --rotate`.",
            f"readable by {named}",
        )
    if not set(trustees) & mine:
        raise AuthConfigError(
            f"API token file {path} has no access entry for the current user (current user present: False). "
            "Replace it with `ocbrain token --rotate`."
        )


def _require_private_windows(path: Path) -> None:
    """Refuse a token file that anyone but this user (and SYSTEM, Administrators, OWNER RIGHTS) can reach.

    The test is confidentiality, not one canonical set of entries.  A file that fails it is NOT
    repaired: it may already have been copied.  It is refused with its permissions untouched and the
    exposure is recorded (Policy B), so tightening the ACL by hand, or restarting, does not end the
    refusal; ``ocbrain token --rotate`` is the supported recovery.

    The only change ever made to a file that passes is to stop it inheriting from its directory
    (``icacls /inheritance:d`` keeps the current entries).  Nothing is granted or reset, so no
    other principal has access at any instant; ``/reset`` would hand the file the directory's
    inherited entries until the next command removed them.
    """
    sid = _windows_current_sid()
    sddl = _windows_acl_sddl(path)
    _refuse_if_reachable(path, sid, sddl)
    if not _dacl_is_protected(sddl):
        res = _run_tool(["icacls", str(path), "/inheritance:d"])
        if res.returncode != 0:
            raise AuthConfigError(
                f"could not stop {path} inheriting permissions from its directory "
                f"(icacls /inheritance:d exit {res.returncode})")
        _refuse_if_reachable(path, sid, _windows_acl_sddl(path))


def _enforce_private_mode(path: Path) -> None:
    """The token file must be private: no group or other permission bit on POSIX, and on Windows no
    principal besides the owner (and SYSTEM, Administrators, OWNER RIGHTS).

    A file that others can reach is refused and left exactly as found, on both platforms, and the
    token's fingerprint is recorded durably (Policy B: exposure means compromise): it stays refused
    after the permissions are tightened and after a restart, until it is replaced with
    ``ocbrain token --rotate``.
    """
    if _IS_WINDOWS:
        _require_private_windows(path)  # refuses a token others can reach; never repairs it
        return
    mode = stat.S_IMODE(path.stat().st_mode)  # follows symlinks: the mode of the real file
    if not mode & 0o077:
        return
    if path.is_symlink():
        raise TokenExposedError(
            f"API token file {path} is a symlink to a file other users can reach (mode {oct(mode)}). "
            "Treat that token as exposed: it is refused and recorded as compromised, and stays refused even after "
            "the permissions are tightened. This module never changes a file it does not own, and "
            "`ocbrain token --rotate` cannot follow a symlink, so replace the token where the file really lives.",
            f"symlink target mode {oct(mode)}",
        )
    raise TokenExposedError(
        f"API token file {path} can be reached by other users (mode {oct(mode)}). "
        "Treat that token as exposed: it is refused and recorded as compromised, and the file is left as it is. "
        "It stays refused even after the permissions are tightened (exposure means compromise): replace it "
        "with `ocbrain token --rotate`.",
        f"mode {oct(mode)}",
    )


def _file_signature(path: Path) -> Optional[tuple]:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def read_token() -> Optional[str]:
    """Client-side lookup (CLI): env, else an existing file.  Never creates one."""
    env = os.environ.get(ENV_TOKEN)
    if env is not None and env.strip():
        return env.strip()
    path = token_path()
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _ensure_token_dir(path: Path) -> None:
    """Create the token file's directory.

    The frozen-build per-user default is created 0700, whichever of first start and
    ``ocbrain token --rotate`` runs first.  A directory that already exists is never
    chmod-ed, and a directory the user chose with OCBRAIN_API_TOKEN_FILE keeps the
    default mode: this module only owns the location it picked itself.
    """
    default = default_token_path()
    if default != DEFAULT_TOKEN_PATH and path == default:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)


# ── Policy B: the record of exposed tokens ───────────────────────────────────
# A token observed exposed is compromised for good.  Its SHA-256 fingerprint (never the token) is kept in
# a private sidecar file next to the token file, so the refusal survives a hand fix and a restart.  A
# fingerprint, not a flag: replacing the token by ANY means ends the refusal, and putting the old value
# back is refused again.  Limits: a process that cannot write the record refuses in-process only; the
# read-modify-write is not safe across several server processes (single instance assumed); anyone who can
# delete files in the token's directory can erase the record (the directory-control issue, separate).

REVOKED_MAX = 100
_ledger_lock = threading.Lock()
_revoked: dict = {"path": None, "entries": {}}


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def _ledger_path(path: Path) -> Path:
    return path.with_name(path.name + ".revoked")


def _read_ledger(path: Path) -> list[dict]:
    """[] when there is no record; AuthConfigError when it exists but cannot be trusted (fail closed)."""
    lp = _ledger_path(path)
    try:
        raw = lp.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise AuthConfigError(
            f"the record of exposed tokens {lp} cannot be read ({type(exc).__name__}); refusing until it is "
            "repaired or the token is replaced with `ocbrain token --rotate` (delete it only if it is not a "
            "regular file: deleting it forgets which tokens were exposed)."
        ) from exc
    try:
        data = json.loads(raw)
        entries = data["revoked"]
        if data.get("version") != 1 or not isinstance(entries, list) or not all(
                isinstance(e, dict) and isinstance(e.get("sha256"), str) for e in entries):
            raise ValueError("unexpected structure")
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AuthConfigError(
            f"the record of exposed tokens {lp} is corrupt; refusing until it is repaired or the token is "
            "replaced with `ocbrain token --rotate`."
        ) from exc
    return entries


def _write_ledger(path: Path, entries: list[dict]) -> None:
    """Replace the record atomically, private from its first instant."""
    lp = _ledger_path(path)
    _ensure_token_dir(path)
    tmp = lp.with_name(f"{lp.name}.{os.getpid()}.tmp")
    try:
        os.unlink(tmp)  # a leftover from a crashed run
    except FileNotFoundError:
        pass
    fd = _create_private_file(tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "revoked": entries[-REVOKED_MAX:]}, handle, indent=1)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())  # durable before it replaces the old record
        os.replace(tmp, lp)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _load_revoked(path: Path) -> dict:
    with _ledger_lock:  # the read is under the lock too: on Windows os.replace fails while a reader has the file open
        entries = {e["sha256"]: e for e in _read_ledger(path)}
        if _revoked["path"] == str(path):
            entries = {**entries, **_revoked["entries"]}  # keep what only this process knows (a record it could not write)
        _revoked["path"], _revoked["entries"] = str(path), dict(entries)
    return entries


def _revoked_entry(token: str) -> Optional[dict]:
    return _revoked["entries"].get(_fingerprint(token))


def _revoked_message(path: Path, entry: dict) -> str:
    return (f"API token file {path} holds a token recorded as exposed on {entry.get('at', 'an earlier date')} "
            f"({entry.get('reason', 'reason not recorded')}). Exposure means compromise: it stays refused even "
            "though the file is private now, until it is replaced with `ocbrain token --rotate`.")


def _record_exposure(path: Path, token: str, reason: str) -> None:
    """Remember, durably, that this token was observed exposed.  Never raises."""
    fp = _fingerprint(token)
    entry = {"sha256": fp, "at": _iso(_wall()), "reason": reason[:200]}
    with _ledger_lock:
        if _revoked["path"] != str(path):
            _revoked["path"], _revoked["entries"] = str(path), {}
        _revoked["entries"].setdefault(fp, entry)  # first: refused for the life of this process whatever follows
        try:
            try:
                entries = _read_ledger(path)
            except AuthConfigError:
                entries = []  # an untrustworthy record is replaced; the entry below is what matters now
            if all(e.get("sha256") != fp for e in entries):
                entries.append(entry)
            _write_ledger(path, entries)
        except Exception as exc:  # the refusal itself must never become a crash
            log.error("Could not record the exposed API token in %s (%s: %s); it stays refused in this process only.",
                      _ledger_path(path), type(exc).__name__, exc)


def _note_exposed_file(path: Path, exc: TokenExposedError) -> None:
    try:
        token = path.read_text(encoding="utf-8").strip()
    except OSError:
        return  # cannot tell which token it is: refused anyway, nothing to record
    if token:
        _record_exposure(path, token, exc.reason)


def revoked_entry_for(value: str) -> Optional[dict]:
    """For the CLI: the record about this token value, if the exposure record lists it (best effort)."""
    try:
        return {e["sha256"]: e for e in _read_ledger(token_path())}.get(_fingerprint(value))
    except AuthConfigError:
        return None


def _checked_file_token(path: Path) -> str:
    """An existing token file: it must be private, readable, long enough and not recorded as exposed."""
    try:
        _enforce_private_mode(path)
    except TokenExposedError as exc:
        _note_exposed_file(path, exc)
        raise
    token = _validate_token(path.read_text(encoding="utf-8"), f"the token file {path}")
    entry = _load_revoked(path).get(_fingerprint(token))
    if entry is not None:
        raise TokenRevokedError(_revoked_message(path, entry))
    return token


def _token_from_file(path: Path) -> str:
    if path.is_symlink() and not path.exists():
        raise AuthConfigError(f"API token file {path} is a dangling symlink.")
    if path.exists():
        if not path.is_file():
            raise AuthConfigError(f"API token path {path} exists but is not a regular file.")
        return _checked_file_token(path)

    _ensure_token_dir(path)
    token = secrets.token_urlsafe(32)
    try:
        fd = _create_private_file(path)
    except FileExistsError:  # lost a creation race: use the winner's token
        return _checked_file_token(path)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
    try:
        _enforce_private_mode(path)  # verify what was created; fail closed otherwise
    except TokenExposedError as exc:
        _record_exposure(path, token, exc.reason)  # exposed from its first instant (e.g. a filesystem without modes)
        raise
    log.info("Generated a new API token and stored it at %s.", path)
    return token


def _resolve_token() -> tuple[str, str, Optional[tuple]]:
    """(token, source, signature).  Env var wins over the token file."""
    env = os.environ.get(ENV_TOKEN)
    if env is not None:
        return _validate_token(env, f"the {ENV_TOKEN} environment variable"), "env", None
    path = token_path()
    try:
        token = _token_from_file(path)
    except AuthConfigError:
        raise
    except OSError as exc:  # directory, dangling symlink, unreadable, ...: fail closed, not 500
        raise AuthConfigError(
            f"API token file {path} is unusable ({type(exc).__name__}); refusing to run unauthenticated."
        ) from exc
    return token, "file", _file_signature(path)


def load_or_create_token() -> str:
    """Server-side: env var, else the token file (created private on first use)."""
    return _resolve_token()[0]


def rotate_token() -> tuple[str, Path]:
    """Replace the token file atomically with a fresh private one.

    A running server notices on its next request (the file is re-checked each time)
    and the old token stops working immediately.  Not available when the token comes
    from the environment or when the token path is a symlink.
    """
    if os.environ.get(ENV_TOKEN) is not None:
        raise AuthConfigError(f"The token comes from {ENV_TOKEN}; rotate it where it is set.")
    path = token_path()
    if path.is_symlink():
        raise AuthConfigError(f"{path} is a symlink; rotate the token at its source.")
    _ensure_token_dir(path)
    token = secrets.token_urlsafe(32)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    fd = _create_private_file(tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(token + "\n")
        _enforce_private_mode(tmp)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    if _ledger_path(path).exists():  # keep what is recorded; an unreadable record is replaced by a valid one
        with _ledger_lock:
            try:
                try:
                    entries = _read_ledger(path)
                except AuthConfigError:
                    entries = []
                _write_ledger(path, entries)
            except OSError as exc:
                log.warning("Rotated the token but could not rewrite the record of exposed tokens: %s", exc)
    return token, path


# ── Settings cache and opt-out transitions ───────────────────────────────────

_cached: Optional[AuthSettings] = None
# A RUNNING server re-checks that the token file is still private.  The cache signature (modification
# time, size, inode) does not change when only permissions do, so without this a server keeps
# accepting a token whose file was made readable after it started.
#
# POSIX: one stat, on every request.  Windows: an ACL read costs two subprocesses, so it is request
# driven, not a timer: the first request after RECHECK_WINDOWS_S has passed since the last COMPLETED
# inspection triggers a new one, so no request is served on a verification older than that.  It runs
# in a worker thread (never on the event loop); concurrent requests share that one inspection and
# wait for it at most RECHECK_WAIT_S, then are refused.
#
# State: ``checked_at`` is when the last inspection COMPLETED, ``refusal`` is why the file is not
# trusted (None = verified), ``inflight`` is the running inspection.  A refusal is set BEFORE an
# inspection starts and replaced only by its result, so anything that stops it leaves the file
# refused; a refusal ends only with a successful inspection or a rotation.
RECHECK_WINDOWS_S = 30.0
RECHECK_WAIT_S = 2.0
_recheck: dict = {"checked_at": None, "refusal": None, "inflight": None}
_last_mode: Optional[str] = None


def _note_mode(mode: str) -> None:
    """Log, emit and queue for persistence every change of the resolved mode, in both directions."""
    global _last_mode
    if mode == _last_mode:
        return
    previous, _last_mode = _last_mode, mode
    if mode == MODE_DISABLED:
        log.warning(
            "API AUTHENTICATION IS DISABLED (%s / global.api_auth). Every endpoint, including "
            "config writes, updates, import/export and /query, is open to anything that can "
            "reach the port. (It takes effect only once this transition's audit record is persisted.)",
            ENV_MODE,
        )
        # A live notification of a REQUESTED transition: "effective" is what is enforced right now, and the opt-out
        # takes effect only once its record is durable.  The durable EventStream record is the evidence it did.
        _emit(EVENT_DISABLED, {"mode": mode, "previous": previous, "effective": MODE_REQUIRED})
        _enqueue(EVENT_DISABLED, _transition_payload(mode, previous), kind="transition")
    elif previous == MODE_DISABLED:
        log.warning("API authentication is REQUIRED again (was disabled).")
        _emit(EVENT_ENABLED, {"mode": mode, "previous": previous, "effective": mode})
        _enqueue(EVENT_ENABLED, _transition_payload(mode, previous), kind="transition")


_UNFINISHED = "verification of the API token file privacy did not complete"


def _recheck_due() -> bool:
    last = _recheck["checked_at"]
    return last is None or _clock() - last >= (RECHECK_WINDOWS_S if _IS_WINDOWS else 0.0)


def _inspect_private(path: Path, token: Optional[str] = None) -> Optional[str]:
    """Blocking.  None when the token file is private and the token is not recorded as exposed,
    otherwise why it is not trusted.

    Observed exposure is recorded (Policy B).  Any other ordinary failure (a timeout, undecodable
    output, an unexpected exception) is a refusal but NOT evidence of exposure, so nothing is
    recorded: failing to establish privacy must never leave the cached token usable.
    KeyboardInterrupt, SystemExit and cancellation are not Exceptions and still propagate.
    """
    try:
        _enforce_private_mode(path)
    except TokenExposedError as exc:
        if token:
            _record_exposure(path, token, exc.reason)
        return str(exc)
    except AuthConfigError as exc:
        return str(exc)
    except Exception as exc:
        return f"could not verify the privacy of the API token file {path}: {type(exc).__name__}: {exc}"
    entry = _revoked_entry(token) if token else None
    return _revoked_message(path, entry) if entry is not None else None


def _record_inspection(refusal: Optional[str]) -> None:
    _recheck["refusal"] = refusal
    _recheck["checked_at"] = _clock()  # completion time: the next interval starts now


def _recheck_private(path: Path) -> None:
    """Refuse the cached token if its file is not (or is no longer) verified private.  Never blocks on
    a running Windows inspection: the middleware awaits it first (``verify_token_file_privacy``).
    """
    if _recheck_due():
        if _recheck["inflight"] is not None:
            raise AuthConfigError("the API token file's privacy is being re-verified; refusing until that completes")
        _recheck["refusal"] = _UNFINISHED  # set first: anything that stops the inspection leaves it refused
        _record_inspection(_inspect_private(path, _cached_token()))
    if _recheck["refusal"] is not None:
        raise AuthConfigError(_recheck["refusal"])


def _cached_token() -> Optional[str]:
    return _cached.token.decode("utf-8") if _cached is not None else None


async def _inspect_in_worker(path: Path, token: Optional[str]) -> None:
    try:
        refusal = await asyncio.get_running_loop().run_in_executor(None, _inspect_private, path, token)
        _record_inspection(refusal)
    finally:
        _recheck["inflight"] = None  # a cancelled or failed flight leaves ``refusal`` set


async def verify_token_file_privacy() -> None:
    """Windows: re-verify the cached token file's ACL when due WITHOUT blocking the event loop.

    One inspection is shared by every request that finds one due or running; none of them may rely
    on the previous verification while it runs.  Raises AuthConfigError when the wait exceeds
    RECHECK_WAIT_S (the inspection carries on and the next request sees its result).
    """
    cached = _cached
    if not _IS_WINDOWS or cached is None or cached.source != "file" or not _recheck_due():
        return
    flight = _recheck["inflight"]
    if flight is None:
        _recheck["refusal"] = _UNFINISHED
        flight = _recheck["inflight"] = asyncio.ensure_future(_inspect_in_worker(token_path(), _cached_token()))
    try:
        await asyncio.wait_for(asyncio.shield(flight), timeout=RECHECK_WAIT_S)
    except asyncio.TimeoutError:
        raise AuthConfigError("re-verifying the API token file's privacy is taking too long; refusing the request") from None


def get_settings(configured_mode: Optional[Any] = None) -> AuthSettings:
    """Resolve (and cache) the settings.  Raises AuthConfigError when unusable.

    A cached file token is also re-checked for privacy (see ``_recheck_private``): a permission-only
    change does not alter the file signature, so it would otherwise go unnoticed until a restart.
    """
    global _cached
    mode = resolve_mode(configured_mode)
    _note_mode(mode)
    if mode == MODE_DISABLED and _disable_audit_pending():
        # Fail closed: the opt-out takes effect only once its audit record is durable.
        mode = MODE_REQUIRED
    cached = _cached
    if mode == MODE_DISABLED:
        if cached is None or cached.mode != mode:
            cached = _cached = AuthSettings(mode=mode, token=None)
        return cached
    if cached is not None and cached.mode == mode:
        if cached.source != "file" or _file_signature(token_path()) == cached.signature:
            if cached.source == "file":
                _recheck_private(token_path())
            return cached
        # the token file changed (rotation, deletion, tampering): re-resolve
    token, source, signature = _resolve_token()
    _recheck.update(checked_at=_clock(), refusal=None)  # _resolve_token just verified the file
    _cached = AuthSettings(mode=mode, token=token.encode("utf-8"), source=source, signature=signature)
    return _cached


def reset_cache_for_tests() -> None:
    global _cached, _last_mode
    _cached = None
    _last_mode = None
    _recheck.update(checked_at=None, refusal=None, inflight=None)
    _revoked.update(path=None, entries={})
    _throttle.update(start=0.0, count=0, suppressed=0, warned=False, total=0, reasons={}, start_wall=0.0, window_id=0)
    _pending.clear()
    _audit_state.update(next_attempt=0.0, flushing=False, dropped_aggregates=0, dropped_denials=0, last_error_log=-1e9,
                        inflight=None)


# ── Host allowlist ───────────────────────────────────────────────────────────

def allowed_hosts(configured: Optional[Any] = None) -> frozenset[str]:
    """Accepted Host-header names: the defaults plus ``OCBRAIN_API_ALLOWED_HOSTS``
    and ``global.api_allowed_hosts`` (comma-separated string or list)."""
    names = set(DEFAULT_ALLOWED_HOSTS)
    extra: list[str] = []
    for raw in (os.environ.get(ENV_ALLOWED_HOSTS), configured):
        if raw is None:
            continue
        extra.extend(raw if isinstance(raw, (list, tuple)) else str(raw).split(","))
    for item in extra:
        name = _hostname(str(item).strip())
        if name:
            names.add(name)
    return frozenset(names)


def _hostname(value: str) -> Optional[str]:
    """Hostname part of a Host header value, lower-cased: 'LocalHost:7437' -> 'localhost',
    '[::1]:7437' -> '::1'.  None when it cannot be parsed."""
    value = value.strip().lower()
    if not value:
        return None
    if value.startswith("["):
        end = value.find("]")
        if end == -1:
            return None
        return value[1:end] or None
    if value.count(":") == 1:
        host, _, port = value.partition(":")
        if not port.isdigit():
            return None
        value = host
    return value.rstrip(".") or None


def _host_allowed(scope: Mapping[str, Any], allowed: frozenset[str]) -> bool:
    values = [v for k, v in scope.get("headers", []) if k.lower() == b"host"]
    if len(values) != 1:  # missing, or ambiguous
        return False
    try:
        name = _hostname(values[0].decode("latin-1"))
    except UnicodeError:  # pragma: no cover - latin-1 decodes any byte
        return False
    return name is not None and name in allowed


# ── Auditing ─────────────────────────────────────────────────────────────────

def _emit(event: str, payload: dict) -> None:
    """Fire-and-forget audit event.  Never raises into the request path."""
    try:
        from core.event_bus import bus  # lazy: clients importing this module stay light
        bus.emit_sync(event, dict(payload))
    except Exception:  # pragma: no cover - audit must not break the boundary
        log.exception("Could not emit %s", event)


def _safe_path(path: str) -> str:
    return ascii(path[:200])


_clock: Callable[[], float] = time.monotonic
_wall: Callable[[], float] = time.time
_WINDOW_TIMER = True  # tests with a fake clock turn the real-time timer off
_throttle: dict[str, Any] = {
    "start": 0.0, "count": 0, "suppressed": 0, "warned": False,
    "total": 0, "reasons": {}, "start_wall": 0.0, "window_id": 0,
}

# ── Durable audit records ────────────────────────────────────────────────────
_pending: list[dict[str, Any]] = []  # records not yet persisted, oldest first
_audit_state: dict[str, Any] = {
    "next_attempt": 0.0, "flushing": False, "dropped_aggregates": 0, "dropped_denials": 0, "last_error_log": -1e9,
    "inflight": None,   # the record being handed to the sink right now: never evicted, never mutated
}
_tasks: set = set()  # strong references to background flush tasks


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")


def _transition_payload(mode: str, previous: Optional[str]) -> dict[str, Any]:
    return {
        "schema": auth_audit.SCHEMA_VERSION, "transition_id": uuid.uuid4().hex,
        "mode": mode, "previous": previous,
        "source": "env" if ENV_MODE in os.environ else "config",
        "pid": os.getpid(), "at": _iso(_wall()),
    }


def _remove_record(record: dict[str, Any]) -> None:
    """Remove ``record`` from the queue BY IDENTITY.  Never by position (the queue can change while an append is
    awaited) and never by equality (two records can compare equal)."""
    for index, candidate in enumerate(_pending):
        if candidate is record:
            del _pending[index]
            return


def _enqueue(event_type: str, payload: dict[str, Any], *, kind: str) -> None:
    _pending.append({"event_type": event_type, "payload": payload, "kind": kind})
    if kind != "aggregate":
        return
    limit = max(2, auth_audit.MAX_PENDING_AGGREGATES)
    while True:  # bounded; the loss is counted, not hidden
        aggregates = [r for r in _pending if r["kind"] == "aggregate"]
        if len(aggregates) <= limit:
            return
        # The record being handed to the sink is reserved: evicting it would let the flush that holds it remove a
        # different, never-persisted record afterwards.
        victim = next((r for r in aggregates if r is not _audit_state["inflight"]), None)
        if victim is None:
            return
        _remove_record(victim)
        carried = victim["payload"]
        # Transitive: the evicted aggregate may itself carry earlier losses; they must not disappear with it.
        _audit_state["dropped_aggregates"] += 1 + int(carried.get("dropped_aggregates", 0))
        _audit_state["dropped_denials"] += int(carried.get("total", 0)) + int(carried.get("dropped_denials", 0))


def has_pending_audit() -> bool:
    return bool(_pending)


def _disable_audit_pending() -> bool:
    """True while any api.auth_disabled record is unpersisted: the opt-out must not take effect."""
    return any(r["event_type"] == EVENT_DISABLED for r in _pending)


def _log_audit_failure(record: dict[str, Any], exc: BaseException) -> None:
    now = _clock()
    if now - _audit_state["last_error_log"] < 30.0:
        return
    _audit_state["last_error_log"] = now
    gate = (" Authentication STAYS REQUIRED until the disable record is stored."
            if _disable_audit_pending() else " It will be retried.")
    log.error("Authentication audit record %s could not be persisted (%s).%s",
              record["event_type"], type(exc).__name__, gate)


async def flush_audit(force: bool = False) -> bool:
    """Persist pending records in order.  True if nothing is left pending.

    Never raises (except task cancellation).  Single-flight, time-boxed per append, and after a
    failure it backs off, so a broken store cannot add latency to every request.  ``force`` (shutdown
    only) ignores the backoff; single-flight still applies.
    """
    state = _audit_state
    if not _pending:
        return True
    if state["flushing"] or (not force and _clock() < state["next_attempt"]):
        return False
    state["flushing"] = True
    try:
        sink = auth_audit.get_sink()
        while _pending:
            record = _pending[0]
            state["inflight"] = record   # reserved: _enqueue will not evict it, the fold will not mutate it
            try:
                await asyncio.wait_for(sink.append(record["event_type"], record["payload"]),
                                       timeout=auth_audit.AUDIT_TIMEOUT_S)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # storage error or timeout: never propagate into request handling
                state["next_attempt"] = _clock() + auth_audit.AUDIT_RETRY_BACKOFF_S
                _log_audit_failure(record, exc)
                return False
            _remove_record(record)
        return True
    finally:
        state["inflight"] = None
        state["flushing"] = False


def schedule_flush() -> None:
    """Start a background flush on the running loop (a no-op without one)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    task = loop.create_task(flush_audit())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def _fold_overflow_losses() -> None:
    """Shutdown: overflow losses that no later aggregate will carry get into a durable record now.

    They are added to the newest pending aggregate; with none pending they are queued as a loss-only aggregate
    (total 0).  Nothing is dropped after this, so it cannot start another loss.
    """
    st = _audit_state
    lost_aggregates, lost_denials = st["dropped_aggregates"], st["dropped_denials"]
    if not (lost_aggregates or lost_denials):
        return
    st.update(dropped_aggregates=0, dropped_denials=0)
    # Not the in-flight record: the sink already has a copy of its payload, so a mutation here would be lost with it.
    newest = next((r for r in reversed(_pending) if r["kind"] == "aggregate" and r is not st["inflight"]), None)
    if newest is not None:
        newest["payload"]["dropped_aggregates"] += lost_aggregates
        newest["payload"]["dropped_denials"] += lost_denials
        return
    now = _iso(_wall())
    _enqueue(EVENT_DENIED, {
        "schema": auth_audit.SCHEMA_VERSION, "kind": "aggregate", "aggregate_id": uuid.uuid4().hex,
        "window_start": now, "window_end": now, "window_seconds": THROTTLE_WINDOW_S, "total": 0,
        "by_reason": {}, "logged": 0, "suppressed": 0, "pid": os.getpid(),
        "dropped_aggregates": lost_aggregates, "dropped_denials": lost_denials,
    }, kind="aggregate")


async def drain_audit(timeout_s: Optional[float] = None) -> bool:
    """Shutdown: close the open denial window into its aggregate, then make one bounded, final attempt to
    persist everything still pending (it ignores the retry backoff).  Never raises (except cancellation).

    True if nothing is left pending.  Whatever could not be stored is logged and is lost with the process.
    """
    limit = auth_audit.AUDIT_DRAIN_TIMEOUT_S if timeout_s is None else timeout_s

    async def _drain() -> None:
        while _pending:
            while _audit_state["flushing"]:  # let an in-flight append finish (it is time-boxed)
                await asyncio.sleep(0.02)
            if not await flush_audit(force=True):
                return

    try:
        _close_window()
        _fold_overflow_losses()
        await asyncio.wait_for(_drain(), timeout=limit)
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # includes the drain timeout; shutdown must not fail because of the audit store
        log.error("Authentication audit drain at shutdown stopped early (%s).", type(exc).__name__)
    if _pending:
        carried = sum(r["payload"].get("dropped_aggregates", 0) for r in _pending)
        log.error("%d authentication audit record(s) could not be persisted at shutdown and are lost: %s "
                  "(they carry the count of %d earlier overflow-dropped aggregate(s)).",
                  len(_pending), ", ".join(sorted({r["event_type"] for r in _pending})), carried)
    return not _pending


def _close_window() -> None:
    """Close the finished window: emit the flood-protection summary, turn the counters into one aggregate record, reset.

    Every path that ends a window (a later denial, the window timer, shutdown) comes through here, so the summary
    line and event are identical on all of them.
    """
    st = _throttle
    if st["suppressed"]:
        log.warning("api.auth_denied: %d further denials were suppressed in the previous %.0f s window.",
                    st["suppressed"], THROTTLE_WINDOW_S)
        _emit(EVENT_DENIED, {"reason": REASON_THROTTLED, "count": st["suppressed"]})
    if st["total"]:
        payload = {
            "schema": auth_audit.SCHEMA_VERSION, "kind": "aggregate", "aggregate_id": uuid.uuid4().hex,
            "window_start": _iso(st["start_wall"]), "window_end": _iso(_wall()),
            "window_seconds": THROTTLE_WINDOW_S, "total": st["total"],
            "by_reason": dict(sorted(st["reasons"].items())),
            "logged": st["count"], "suppressed": st["suppressed"], "pid": os.getpid(),
            "dropped_aggregates": _audit_state["dropped_aggregates"],
            "dropped_denials": _audit_state["dropped_denials"],
        }
        _audit_state.update(dropped_aggregates=0, dropped_denials=0)
        _enqueue(EVENT_DENIED, payload, kind="aggregate")
    st.update(count=0, suppressed=0, warned=False, total=0, reasons={})


def _window_timer_fired(window_id: int) -> None:
    st = _throttle
    if st["window_id"] != window_id or not st["total"]:
        return  # a later window is already running (or it was closed by a newer denial)
    _close_window()
    schedule_flush()


def _schedule_window_timer(window_id: int) -> None:
    if not _WINDOW_TIMER:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.call_later(THROTTLE_WINDOW_S + 0.05, _window_timer_fired, window_id)


def _admit_denial(reason: str = REASON_INVALID) -> bool:
    """Count every denial; True if this one may be logged and emitted (bounded rate)."""
    now = _clock()
    st = _throttle
    if now - st["start"] >= THROTTLE_WINDOW_S:
        _close_window()
        st["start"] = now
    if st["total"] == 0:  # first denial of this window
        st["start_wall"] = _wall()
        st["window_id"] += 1
        _schedule_window_timer(st["window_id"])
    st["total"] += 1
    st["reasons"][reason] = st["reasons"].get(reason, 0) + 1
    if st["count"] < THROTTLE_BURST:
        st["count"] += 1
        return True
    st["suppressed"] += 1
    if not st["warned"]:
        st["warned"] = True
        log.warning("api.auth_denied: more than %d denials in %.0f s; suppressing further log lines "
                    "and events for this window (requests are still rejected).",
                    THROTTLE_BURST, THROTTLE_WINDOW_S)
    return False


def _audit_denied(reason: str, scope: MutableMapping[str, Any]) -> None:
    if not _admit_denial(reason):
        return
    method = str(scope.get("method", "WS" if scope.get("type") == "websocket" else "?"))
    path = _safe_path(str(scope.get("path", "")))
    client = scope.get("client")
    host = ascii(str(client[0])) if client else "unknown"
    payload = {"reason": reason, "method": method, "path": path, "client": host}
    extra = ""
    if reason == REASON_HOST:
        hosts = [v for k, v in scope.get("headers", []) if k.lower() == b"host"]
        shown = ascii(hosts[0].decode("latin-1")[:100]) if len(hosts) == 1 else f"<{len(hosts)} Host headers>"
        payload["host"] = shown
        extra = f" host={shown}"
    log.warning("api.auth_denied reason=%s method=%s path=%s client=%s%s", reason, method, path, host, extra)
    _emit(EVENT_DENIED, payload)


# ── Middleware ───────────────────────────────────────────────────────────────

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]


def route_path(scope: Mapping[str, Any]) -> str:
    """The path the router matches on: ``scope["path"]`` without ``root_path``.

    Mirrors Starlette's own rule.  Servers started with ``--root-path`` put the
    prefix in ``scope["path"]``; comparing the raw value would make the public
    shell look protected (and, in principle, let the two views of the path drift).
    """
    path = str(scope.get("path", ""))
    root = str(scope.get("root_path", "") or "")
    if not root or not path.startswith(root):
        return path
    if path == root:
        return ""
    if path[len(root)] == "/":
        return path[len(root):]
    return path


def is_public(method: str, path: str,
              exact: Iterable[str] = PUBLIC_EXACT_PATHS,
              prefixes: Iterable[str] = PUBLIC_PATH_PREFIXES) -> bool:
    if method not in PUBLIC_METHODS:
        return False
    return path in exact or any(path.startswith(p) for p in prefixes)


def _extract_bearer(scope: Scope) -> tuple[Optional[bytes], Optional[str]]:
    """Return (credential, None) or (None, reason)."""
    values = [v for k, v in scope.get("headers", []) if k.lower() == b"authorization"]
    if not values:
        return None, REASON_MISSING
    if len(values) > 1:
        return None, REASON_AMBIGUOUS
    scheme, _, credential = values[0].strip().partition(b" ")
    credential = credential.strip()
    if scheme.lower() != b"bearer" or not credential:
        return None, REASON_MALFORMED
    return credential, None


class ApiAuthMiddleware:
    """Pure-ASGI bearer-token gate.  Add it LAST so it is the outermost middleware."""

    def __init__(self, app: Callable[..., Awaitable[None]],
                 settings_provider: Callable[[], AuthSettings] = get_settings,
                 hosts_provider: Optional[Callable[[], frozenset[str]]] = None) -> None:
        self.app = app
        self._settings_provider = settings_provider
        self._hosts_provider = hosts_provider or allowed_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):  # lifespan etc.
            await self.app(scope, receive, send)
            return

        try:
            await verify_token_file_privacy()        # Windows: off the event loop, shared, bounded
            settings = self._settings_provider()
            if _disable_audit_pending():
                await flush_audit()                  # bounded by AUDIT_TIMEOUT_S and the retry backoff
                settings = self._settings_provider() # required until the record is durable
            elif has_pending_audit():
                schedule_flush()                     # aggregates / enable records never delay a request
        except AuthConfigError:
            log.exception("API authentication is misconfigured; refusing the request.")
            await self._reject(scope, send, 503, "API authentication is misconfigured")
            return

        if settings.mode == MODE_DISABLED:
            await self.app(scope, receive, send)
            return

        if not _host_allowed(scope, self._hosts_provider()):
            _audit_denied(REASON_HOST, scope)
            await self._reject(scope, send, 400, "Invalid host header")
            return

        if scope["type"] == "http" and is_public(scope.get("method", ""), route_path(scope)):
            await self.app(scope, receive, send)
            return

        credential, reason = _extract_bearer(scope)
        if credential is None:
            _audit_denied(reason or REASON_MALFORMED, scope)
            await self._reject(scope, send, 401, "Authentication required")
            return
        if settings.token is None or not hmac.compare_digest(credential, settings.token):
            _audit_denied(REASON_INVALID, scope)
            await self._reject(scope, send, 401, "Authentication required")
            return

        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(scope: Scope, send: Send, status: int, detail: str) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        body = json.dumps({"detail": detail}).encode("utf-8")
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
            (b"cache-control", b"no-store"),
            # This middleware is outermost, so a rejection never reaches SecurityHeadersMiddleware:
            # add the same set here so 400/401/503 responses carry it too.
            *SECURITY_HEADERS,
        ]
        if status == 401:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
