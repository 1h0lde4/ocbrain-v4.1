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

import getpass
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
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable, Mapping, MutableMapping, Optional

from interface.headers import SECURITY_HEADERS

log = logging.getLogger(__name__)

MODE_REQUIRED = "required"
MODE_DISABLED = "disabled"

ENV_MODE = "OCBRAIN_API_AUTH"
ENV_TOKEN = "OCBRAIN_API_TOKEN"
ENV_TOKEN_FILE = "OCBRAIN_API_TOKEN_FILE"
ENV_ALLOWED_HOSTS = "OCBRAIN_API_ALLOWED_HOSTS"

MIN_TOKEN_LENGTH = 32
# Token location for a source checkout.  Frozen (PyInstaller) builds use a per-user
# directory instead: see default_token_path().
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
    change on every start and a separate CLI process could never find it.  Frozen
    builds use a persistent per-user directory instead.
    """
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if not frozen:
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
        raise AuthConfigError(
            f"API token file {path} can be reached by other principals with access: {named}. "
            "Treat that token as exposed. It is refused while the file stays like this: replace it with "
            "`ocbrain token --rotate` (tightening the permissions by hand does not undo a copy that "
            "may already exist)."
        )
    if not set(trustees) & mine:
        raise AuthConfigError(
            f"API token file {path} has no access entry for the current user (current user present: False). "
            "Replace it with `ocbrain token --rotate`."
        )


def _require_private_windows(path: Path) -> None:
    """Refuse a token file that anyone but this user (and SYSTEM, Administrators, OWNER RIGHTS) can reach.

    The test is confidentiality, not one canonical set of entries.  A file that fails it is NOT
    repaired: it may already have been copied, and securing the file would erase the only record of
    that, so the next start would accept the same token.  While the exposing entry remains it stays
    refused, with its permissions untouched.  ``ocbrain token --rotate`` is the supported recovery;
    tightening the ACL by hand also ends the refusal but does not invalidate a copy that may exist.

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
    """The token file must be private: POSIX 0600, Windows owner-only ACL."""
    if _IS_WINDOWS:
        _require_private_windows(path)  # refuses a token others can reach; never repairs it
        return
    mode = stat.S_IMODE(path.stat().st_mode)  # follows symlinks: the mode of the real file
    if not mode & 0o077:
        return
    if path.is_symlink():
        # Never chmod through a symlink: that would change a file this module does not own.
        raise AuthConfigError(
            f"API token file {path} is a symlink to a file accessible to other users (mode {oct(mode)}); "
            "tighten the target's permissions."
        )
    try:
        os.chmod(path, 0o600)
    except OSError as exc:
        raise AuthConfigError(
            f"API token file {path} is accessible to other users (mode {oct(mode)}) "
            f"and could not be tightened: {type(exc).__name__}"
        ) from exc
    log.warning("API token file %s was mode %s; tightened to 0600.", path, oct(mode))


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


def _token_from_file(path: Path) -> str:
    if path.is_symlink() and not path.exists():
        raise AuthConfigError(f"API token file {path} is a dangling symlink.")
    if path.exists():
        if not path.is_file():
            raise AuthConfigError(f"API token path {path} exists but is not a regular file.")
        _enforce_private_mode(path)
        return _validate_token(path.read_text(encoding="utf-8"), f"the token file {path}")

    _ensure_token_dir(path)
    token = secrets.token_urlsafe(32)
    try:
        fd = _create_private_file(path)
    except FileExistsError:  # lost a creation race: use the winner's token
        _enforce_private_mode(path)
        return _validate_token(path.read_text(encoding="utf-8"), f"the token file {path}")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
    _enforce_private_mode(path)  # verify what was created; fail closed otherwise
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
    return token, path


# ── Settings cache and opt-out transitions ───────────────────────────────────

_cached: Optional[AuthSettings] = None
_last_mode: Optional[str] = None


def _note_mode(mode: str) -> None:
    """Log and emit every change of the resolved mode, in both directions."""
    global _last_mode
    if mode == _last_mode:
        return
    previous, _last_mode = _last_mode, mode
    if mode == MODE_DISABLED:
        log.warning(
            "API AUTHENTICATION IS DISABLED (%s / global.api_auth). Every endpoint, including "
            "config writes, updates, import/export and /query, is open to anything that can "
            "reach the port.", ENV_MODE,
        )
        _emit(EVENT_DISABLED, {"mode": mode, "previous": previous})
    elif previous == MODE_DISABLED:
        log.warning("API authentication is REQUIRED again (was disabled).")
        _emit(EVENT_ENABLED, {"mode": mode, "previous": previous})


def get_settings(configured_mode: Optional[Any] = None) -> AuthSettings:
    """Resolve (and cache) the settings.  Raises AuthConfigError when unusable."""
    global _cached
    mode = resolve_mode(configured_mode)
    _note_mode(mode)
    cached = _cached
    if mode == MODE_DISABLED:
        if cached is None or cached.mode != mode:
            cached = _cached = AuthSettings(mode=mode, token=None)
        return cached
    if cached is not None and cached.mode == mode:
        if cached.source != "file" or _file_signature(token_path()) == cached.signature:
            return cached
        # the token file changed (rotation, deletion, tampering): re-resolve
    token, source, signature = _resolve_token()
    _cached = AuthSettings(mode=mode, token=token.encode("utf-8"), source=source, signature=signature)
    return _cached


def reset_cache_for_tests() -> None:
    global _cached, _last_mode
    _cached = None
    _last_mode = None
    _throttle.update(start=0.0, count=0, suppressed=0, warned=False)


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
_throttle: dict[str, Any] = {"start": 0.0, "count": 0, "suppressed": 0, "warned": False}


def _admit_denial() -> bool:
    """True if this denial may be logged and emitted (bounded rate)."""
    now = _clock()
    st = _throttle
    if now - st["start"] >= THROTTLE_WINDOW_S:
        if st["suppressed"]:
            log.warning("api.auth_denied: %d further denials were suppressed in the previous %.0f s window.",
                        st["suppressed"], THROTTLE_WINDOW_S)
            _emit(EVENT_DENIED, {"reason": REASON_THROTTLED, "count": st["suppressed"]})
        st.update(start=now, count=0, suppressed=0, warned=False)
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
    if not _admit_denial():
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
            settings = self._settings_provider()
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
