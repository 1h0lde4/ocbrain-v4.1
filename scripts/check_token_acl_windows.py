#!/usr/bin/env python3
"""
scripts/check_token_acl_windows.py -- validate the REAL owner-only ACL on the API token file.

Run by the `token-acl-windows` CI job on a Windows runner (DEBT-025).  It is the only
place Windows evidence for interface/auth.py comes from: the unit tests stub icacls and
prove logic only, and everything POSIX proves nothing about NTFS.

It uses stdlib + interface.auth only (no third-party install) and drives the real
`icacls` and `whoami`.  What it establishes, and what it does not:

  establishes  that a token file created by load_or_create_token(), rotate_token() and the
               frozen-build default path grants access to no principal other than the
               current user plus SYSTEM, Administrators and OWNER RIGHTS (which a file
               cannot be kept from; a first CI run showed a new file already carries
               them as explicit entries), seen two ways (icacls display names and SDDL
               SIDs); and that a deliberately loosened ACL (Everyone and Users: read) is
               repaired on the next load.
  establishes  (second-account probe) that a throwaway standard local user cannot open the
               token file in a directory that WOULD otherwise let it read: after creation
               and rotation, and at any moment while those, a load, or a load of an
               owner-only read ACL or of a private file that still inherits, happen;
               and that a token whose file others could reach is refused, not repaired.
  does NOT     cover a domain account, another display language, a non-NTFS volume or an
               administrator (who can take ownership); the race checks sample the timing
               (many rounds), they are not a proof over all schedules.

The probe creates a local user and deletes it again, so it runs only on a GitHub-hosted
runner or with OCBRAIN_ACL_SECOND_ACCOUNT=1 (needs an elevated prompt).

On failure it prints GitHub `::error::` annotations (readable through the checks API)
and exits 1.  Outside Windows it prints a notice and exits 0.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FAILURES: list[str] = []
LOG: list[str] = []


def say(text: str = "") -> None:
    """Print, and keep for the annotation: the runner's log is not readable through the API."""
    print(text, flush=True)
    LOG.append(text)


def annotate(level: str, title: str, text: str) -> None:
    """GitHub workflow command; visible through the checks API (annotations), unlike the raw log."""
    esc = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{level} title={title}::{esc}", flush=True)


def check(name: str, ok: bool, detail: str = "") -> None:
    say(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))
    if not ok:
        FAILURES.append(f"{name}: {detail}" if detail else name)


def run(*args: str) -> str:
    res = subprocess.run(list(args), capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        say(f"  (command {args[0]} exited {res.returncode}: {(res.stderr or res.stdout).strip()[:200]})")
    return res.stdout


BROAD_NAMES = {"everyone", "builtin\\users", "nt authority\\authenticated users",
               "nt authority\\interactive", "nt authority\\network", "builtin\\guests"}


def principals(path: Path) -> list[str]:
    """Principals named in `icacls <file>` (display names: an English runner is assumed here)."""
    out = []
    for ln in run("icacls", str(path)).splitlines():
        if ":(" in ln:
            head = ln.split(":(")[0]
            out.append(head[len(str(path)):].strip() if head.startswith(str(path)) else head.strip())
    return out


def private(path: Path, sid: str, label: str) -> None:
    """Two independent views of the same file: names from the listing, SIDs from SDDL."""
    names = [p.lower() for p in principals(path)]
    broad = [n for n in names if n in BROAD_NAMES]
    check(f"{label}: no broad principal in the icacls listing", not broad, f"listing={names} broad={broad}")
    check(f"{label}: the current user is in the listing", any(os.environ.get("USERNAME", "").lower() in n for n in names), f"listing={names}")
    from interface import auth
    trustees = auth._sddl_trustees(auth._windows_acl_sddl(path))
    allowed = {"SY", "BA", "OW", sid} | ({"LA"} if sid.endswith("-500") else set())
    check(f"{label}: SDDL trustees are only SYSTEM/Administrators/OWNER RIGHTS/the user", set(trustees) <= allowed, f"trustees={trustees}")
    check(f"{label}: SDDL contains the current user", bool(set(trustees) & {sid, "LA"}), f"trustees={trustees}")


def dacl_protected(sddl: str) -> bool:
    """True when the DACL blocks inheritance from the directory."""
    found = re.search(r"D:([A-Z]*)", sddl)
    return bool(found and "P" in found.group(1))


def load_refusal() -> str:
    """The refusal message when the token is refused, "" when it is accepted."""
    from interface import auth

    try:
        auth.load_or_create_token()
        return ""
    except auth.AuthConfigError as exc:
        return str(exc)


def api_status(token: str) -> int:
    """The status the real authentication middleware gives a request that carries ``token``."""
    from interface import auth

    sent: list = []

    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
             "path": "/health", "raw_path": b"/health", "query_string": b"", "root_path": "",
             "scheme": "http", "server": ("127.0.0.1", 7437), "client": ("127.0.0.1", 50000),
             "headers": [(b"host", b"localhost:7437"), (b"authorization", f"Bearer {token}".encode())]}
    asyncio.run(auth.ApiAuthMiddleware(inner)(scope, receive, send))
    return sent[0]["status"]


# -- Second-account probe -------------------------------------------------------
USERS_SID = "*S-1-5-32-545"
RACE_ROUNDS = 25


def second_account_requested(env: Mapping[str, str]) -> tuple[bool, str]:
    """The probe creates a user account: never by surprise, never skippable on the CI runner."""
    if env.get("OCBRAIN_ACL_SECOND_ACCOUNT") == "1":
        return True, "requested by OCBRAIN_ACL_SECOND_ACCOUNT=1"
    if env.get("GITHUB_ACTIONS") == "true" and env.get("RUNNER_ENVIRONMENT") != "self-hosted":
        return True, "GitHub-hosted runner"
    return False, "it creates a local user; set OCBRAIN_ACL_SECOND_ACCOUNT=1 to run it here"


@dataclass
class Race:
    """What the second account saw while the product worked."""

    opens: int = 0
    token_reads: int = 0
    denied: int = 0
    absent: int = 0
    errors: list = field(default_factory=list)
    operation_errors: list = field(default_factory=list)


def open_outcome(exc: BaseException) -> str:
    """Only an access refusal counts as "denied"."""
    if isinstance(exc, PermissionError):
        return "denied"
    if isinstance(exc, FileNotFoundError):
        return "absent"
    return "error"


def race_verdict(race: Race) -> tuple[bool, str]:
    detail = f"opened {race.opens}, token read {race.token_reads}, refused {race.denied}"
    if race.operation_errors:
        return False, f"{detail}; product operation failed: {race.operation_errors[:2]}"
    if race.errors:
        return False, f"{detail}; unexpected errors: {race.errors[:2]}"
    if race.opens:  # even an empty file: the handle outlives a later ACL change
        return False, detail
    if not race.denied:
        return False, f"{detail}; vacuous: the second account never found the file"
    return True, detail


class SecondAccount:
    """A throwaway standard local user.  Reads happen by impersonating it on the calling thread."""

    def __init__(self) -> None:
        self.name = "ocbp" + secrets.token_hex(4)  # at most 20 characters
        self._password = "Ob1!" + secrets.token_hex(5)  # 14 characters: `net user` does not prompt
        self._token = None
        self._created = False

    def __enter__(self) -> "SecondAccount":
        import ctypes
        from ctypes import wintypes

        self._ct = ctypes
        self._adv = ctypes.WinDLL("advapi32", use_last_error=True)
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._adv.LogonUserW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                         wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        self._adv.ImpersonateLoggedOnUser.argtypes = [wintypes.HANDLE]
        self._adv.GetUserNameW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self._adv.CreateWellKnownSid.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                                 ctypes.POINTER(wintypes.DWORD)]
        self._adv.CheckTokenMembership.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                                   ctypes.POINTER(wintypes.BOOL)]
        self._adv.DuplicateToken.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.POINTER(wintypes.HANDLE)]
        self._k32.CloseHandle.argtypes = [wintypes.HANDLE]

        res = subprocess.run(["net", "user", self.name, self._password, "/add"],
                             capture_output=True, text=True, timeout=60)
        if res.returncode != 0:
            raise RuntimeError(f"net user /add exit {res.returncode}: {(res.stderr or res.stdout).strip()[:200]}")
        self._created = True
        try:
            token = wintypes.HANDLE()
            # LOGON32_LOGON_INTERACTIVE (2): the groups a user logged on at this machine has.
            if not self._adv.LogonUserW(self.name, ".", self._password, 2, 0, ctypes.byref(token)):
                raise ctypes.WinError(ctypes.get_last_error())
            self._token = token
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *_exc) -> None:
        if self._token is not None:
            self._k32.CloseHandle(self._token)
            self._token = None
        if self._created:
            res = subprocess.run(["net", "user", self.name, "/delete"], capture_output=True, text=True, timeout=60)
            self._created = False
            check("second account: removed afterwards", res.returncode == 0, f"net user /delete exit {res.returncode}")

    @contextlib.contextmanager
    def impersonated(self):
        if not self._adv.ImpersonateLoggedOnUser(self._token):
            raise self._ct.WinError(self._ct.get_last_error())
        try:
            yield
        finally:
            if not self._adv.RevertToSelf():  # every later check would run as the wrong user
                annotate("error", "Windows token ACL", "RevertToSelf failed")
                os._exit(3)

    def identity(self) -> tuple[str, bool]:
        """(user name, is a member of Administrators), as seen while impersonating."""
        from ctypes import wintypes

        ct = self._ct
        admins, size = ct.create_string_buffer(68), wintypes.DWORD(68)
        if not self._adv.CreateWellKnownSid(26, None, admins, ct.byref(size)):  # BuiltinAdministratorsSid
            raise ct.WinError(ct.get_last_error())
        # Membership is asked of an impersonation copy of the token, as ourselves: asking
        # "my own thread token" while impersonating is refused to the restricted user.
        copy, member = wintypes.HANDLE(), wintypes.BOOL()
        if not self._adv.DuplicateToken(self._token, 2, ct.byref(copy)):  # SecurityImpersonation
            raise ct.WinError(ct.get_last_error())
        try:
            if not self._adv.CheckTokenMembership(copy, admins, ct.byref(member)):
                raise ct.WinError(ct.get_last_error())
        finally:
            self._k32.CloseHandle(copy)
        with self.impersonated():
            name, length = ct.create_unicode_buffer(257), wintypes.DWORD(257)
            if not self._adv.GetUserNameW(name, ct.byref(length)):
                raise ct.WinError(ct.get_last_error())
        return name.value, bool(member.value)

    def read(self, path: Path) -> str:
        """"read", "denied", "absent" or "error"."""
        with self.impersonated():
            try:
                with open(path, "rb") as handle:
                    handle.read()
                return "read"
            except Exception as exc:
                return open_outcome(exc)


def race(other: SecondAccount, paths: list[Path], operation: Callable[[], object], rounds: int) -> Race:
    """Run ``operation`` ``rounds`` times while the second account keeps trying to open ``paths``."""
    seen, stop, ready = Race(), threading.Event(), threading.Event()

    def poll() -> None:
        try:
            with other.impersonated():
                ready.set()
                while not stop.is_set():
                    for path in paths:
                        try:
                            with open(path, "rb") as handle:
                                data = handle.read()
                        except Exception as exc:
                            kind = open_outcome(exc)
                            if kind == "denied":
                                seen.denied += 1
                            elif kind == "absent":
                                seen.absent += 1
                            elif len(seen.errors) < 3:
                                seen.errors.append(f"{type(exc).__name__}: {exc}"[:200])
                        else:
                            seen.opens += 1
                            if len(data.strip()) >= 32:
                                seen.token_reads += 1
                    time.sleep(0)
        except BaseException as exc:
            seen.errors.append(f"poller: {type(exc).__name__}: {exc}"[:200])
        finally:
            ready.set()

    thread = threading.Thread(target=poll, daemon=True)
    thread.start()
    ready.wait(10)
    try:
        for _ in range(rounds):
            try:
                operation()
            except Exception as exc:
                if len(seen.operation_errors) < 3:
                    seen.operation_errors.append(f"{type(exc).__name__}: {exc}"[:200])
            time.sleep(0.005)
    finally:
        stop.set()
        thread.join(10)
    return seen


def second_account_checks(work: Path) -> None:
    from interface import auth

    requested, reason = second_account_requested(os.environ)
    if not requested:
        say(f"second-account probe SKIPPED: {reason}")
        return
    say(f"second-account probe: {reason}")
    # A directory whose files every local user could read, unless the product prevents it.
    shared = work / "shared"
    shared.mkdir()
    res = subprocess.run(["icacls", str(shared), "/grant", f"{USERS_SID}:(OI)(CI)(RX)"],
                         capture_output=True, text=True, timeout=30)
    check("setup: Users may read what is created in the shared directory", res.returncode == 0,
          f"icacls exit {res.returncode}")
    token_file = shared / "api_token"
    tmp_file = token_file.with_name(f"{token_file.name}.{os.getpid()}.tmp")  # rotate_token()'s name
    previous = os.environ.get(auth.ENV_TOKEN_FILE)
    os.environ[auth.ENV_TOKEN_FILE] = str(token_file)
    try:
        with SecondAccount() as other:
            name, is_admin = other.identity()
            check("second account: impersonation in effect, not an administrator",
                  name.lower() == other.name.lower() and not is_admin, f"running as {name}, admin={is_admin}")
            plain = shared / "plain.txt"
            plain.write_text("p" * 43)
            outcome = other.read(plain)
            check("control: the second account reads an unprotected file there", outcome == "read", outcome)
            seen = race(other, [plain], lambda: plain.write_text("p" * 43), 5)
            check("control: the race detector sees a readable file", seen.opens > 0 and seen.token_reads > 0,
                  race_verdict(seen)[1])

            def refused(label: str) -> None:
                result = other.read(token_file)
                check(f"second account cannot read the token {label}", result == "denied", result)

            auth.load_or_create_token()
            refused("after creation")
            run("icacls", str(token_file), "/grant", f"{USERS_SID}:(R)")
            outcome = other.read(token_file)
            check("control: a loosened token file IS readable by the second account", outcome == "read", outcome)
            before = auth._windows_acl_sddl(token_file)
            message = load_refusal()
            check("loosened token file: refused, naming the rotation", "rotate" in message, message[:200])
            check("loosened token file: left as it was", auth._windows_acl_sddl(token_file) == before)
            auth.rotate_token()
            refused("after rotation")
            check("rotation ended the refusal", load_refusal() == "")

            # A confidential ACL that is not the canonical one must not be rewritten while it is
            # loaded: /reset would hand the file the directory's inherited entries (Users: read).
            sid = auth._windows_current_sid()

            def owner_read_only() -> None:
                run("icacls", str(token_file), "/grant:r", f"*{sid}:(R)")

            owner_read_only()
            read_only = auth._windows_acl_sddl(token_file)
            rights = re.findall(r"\(A;[^;]*;([^;]*);;;", read_only)
            check("setup: protected, owner-only read ACL (no full control)",
                  dacl_protected(read_only) and rights == ["FR"], read_only.strip()[:200])

            def load_read_only() -> None:
                owner_read_only()
                auth.load_or_create_token()

            ok, detail = race_verdict(race(other, [token_file], load_read_only, RACE_ROUNDS))
            check("owner-only read ACL: the second account never opens the token while it is loaded", ok, detail)
            owner_read_only()
            auth.load_or_create_token()
            check("owner-only read ACL: a load leaves it as it was", auth._windows_acl_sddl(token_file) == read_only)
            try:
                auth.rotate_token()
                check("owner-only read ACL: rotation replaces the file", True)
            except OSError as exc:
                check("owner-only read ACL: rotation replaces the file", False, repr(exc)[:200])

            # A private file that still inherits its entries (moved in from a private folder) is
            # confidential until something recomputes inheritance from the shared directory.
            private_dir = work / "private"
            private_dir.mkdir()
            run("icacls", str(private_dir), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F")
            moved = "m" * 43

            def move_in() -> None:
                source = private_dir / "token"
                source.write_text(moved)
                os.replace(source, token_file)

            move_in()
            inherited = auth._windows_acl_sddl(token_file)
            check("setup: a private file that still inherits, moved into the shared directory",
                  not dacl_protected(inherited) and other.read(token_file) == "denied", inherited.strip()[:200])

            def load_moved() -> None:
                move_in()
                auth.load_or_create_token()

            ok, detail = race_verdict(race(other, [token_file], load_moved, RACE_ROUNDS))
            check("private file that still inherits: the second account never opens it while it is loaded", ok, detail)
            move_in()
            kept = auth.load_or_create_token()
            after = auth._windows_acl_sddl(token_file)
            check("private file that still inherits: now protected, token kept, still private",
                  dacl_protected(after) and kept == moved and other.read(token_file) == "denied", after.strip()[:200])

            def create() -> None:
                token_file.unlink(missing_ok=True)
                auth.load_or_create_token()

            for label, paths, operation in (
                ("while it is created", [token_file], create),
                ("while an existing one is loaded", [token_file], auth.load_or_create_token),
                ("while it is rotated", [token_file, tmp_file], auth.rotate_token),
            ):
                ok, detail = race_verdict(race(other, paths, operation, RACE_ROUNDS))
                check(f"second account never opens the token {label} ({RACE_ROUNDS} rounds)", ok, detail)
    finally:
        if previous is None:
            os.environ.pop(auth.ENV_TOKEN_FILE, None)
        else:
            os.environ[auth.ENV_TOKEN_FILE] = previous


def main() -> int:
    if os.name != "nt":
        print("Not Windows: nothing to validate here (this check is Windows-only).")
        return 0

    from interface import auth

    say(f"python {sys.version.split()[0]} on {sys.platform}")
    me = run("whoami").strip()
    sid = auth._windows_current_sid()
    say(f"current user: {me}  sid: {sid}")
    work = Path(tempfile.mkdtemp(prefix="ocb-acl-"))
    try:
        # 1. a freshly created token file
        path = work / "api_token"
        os.environ.pop(auth.ENV_TOKEN, None)
        os.environ.pop(auth.ENV_MODE, None)  # authentication required, as in production
        os.environ[auth.ENV_TOKEN_FILE] = str(path)
        token = auth.load_or_create_token()
        say("icacls listing of the new file:\n" + run("icacls", str(path)).strip())
        private(path, sid, "new file")

        # 2. a loosened ACL (Everyone + Users: read): the token is refused and the file left as it is
        #    until the token is rotated (fixing the ACL would erase the only record of the exposure)
        run("icacls", str(path), "/grant", "*S-1-1-0:(R)", "*S-1-5-32-545:(R)")
        loosened = [p.lower() for p in principals(path)]
        check("precondition: the ACL really was loosened (Everyone and Users present)",
              "everyone" in loosened and "builtin\\users" in loosened, f"listing={loosened}")
        exposed_acl = auth._windows_acl_sddl(path)
        for attempt in ("load", "load after a restart"):
            auth.reset_cache_for_tests()
            message = load_refusal()
            check(f"exposed token: refused on {attempt}, naming the rotation", "rotate" in message, message[:200])
        check("exposed token: its permissions are left as they were", auth._windows_acl_sddl(path) == exposed_acl)
        auth.reset_cache_for_tests()
        status = api_status(token)
        check("exposed token: the API refuses even the leaked token itself (503)", status == 503, f"status {status}")

        # the lost-creation-race path relies on this error from the real CreateFileW call
        label = "creating over an existing token file raises FileExistsError"
        try:
            os.close(auth._create_private_file(path))
            check(label, False, "it succeeded")
        except FileExistsError:
            check(label, True)
        except OSError as exc:
            check(label, False, repr(exc)[:200])

        # 3. rotation keeps it private and leaves nothing behind
        new, _ = auth.rotate_token()
        check("rotation: new token differs", new != token)
        private(path, sid, "after rotation")
        names = sorted(p.name for p in work.iterdir())
        # the record of exposed tokens (written when the loosened token was refused above) is expected; temp files are not
        check("rotation: no temp files left", [n for n in names if n not in ("api_token", "api_token.revoked")] == [] and "api_token" in names, str(names))
        auth.reset_cache_for_tests()
        check("rotation ends the refusal: the new token loads", auth.load_or_create_token() == new)
        old_status, new_status = api_status(token), api_status(new)
        check("rotation: the old token is rejected (401)", old_status == 401, f"status {old_status}")
        check("rotation: the new token is accepted (200)", new_status == 200, f"status {new_status}")

        # a RUNNING server: the cache signature (mtime, size, inode) does not change when only the ACL does,
        # so a cached token must be re-checked, and a refusal must hold until the token is rotated
        auth.reset_cache_for_tests()
        running = auth.get_settings().token.decode()            # cached from here on
        interval = auth.RECHECK_WINDOWS_S
        auth.RECHECK_WINDOWS_S = 0.0                             # do not wait 30 s on the runner
        try:
            run("icacls", str(path), "/grant", "*S-1-5-32-545:(R)")   # loosened while the server runs, no restart
            exposed_live = auth._windows_acl_sddl(path)
            refusal = ""
            try:
                auth.get_settings()
            except auth.AuthConfigError as exc:
                refusal = str(exc)
            check("running server: a token file that becomes reachable is refused without a restart", "rotate" in refusal, refusal[:160])
            check("running server: its permissions are left as they were", auth._windows_acl_sddl(path) == exposed_live)
            status = api_status(running)
            check("running server: the API refuses even the exposed token (503)", status == 503, f"status {status}")
            rotated, _ = auth.rotate_token()
            old_status, new_status = api_status(running), api_status(rotated)
            check("running server: after rotation the old token is 401 and the new one 200, without a restart",
                  (old_status, new_status) == (401, 200), f"old {old_status}, new {new_status}")
        finally:
            auth.RECHECK_WINDOWS_S = interval
            auth.reset_cache_for_tests()

        # Policy B: exposure means compromise.  Refused after the ACL is tightened by hand AND after a restart, until
        # the token is replaced; the record holds a fingerprint only and is private like the token file
        auth.reset_cache_for_tests()
        exposed_token = auth.load_or_create_token()
        record = auth._ledger_path(path)
        run("icacls", str(path), "/grant", "*S-1-5-32-545:(R)")                     # exposed
        refusal = load_refusal()
        check("policy B: an exposed token file is refused", "other principals" in refusal, refusal[:120])
        text = record.read_text(encoding="utf-8") if record.exists() else ""
        check("policy B: the exposure is recorded as a fingerprint, never the token",
              auth._fingerprint(exposed_token) in text and exposed_token not in text, f"record exists={record.exists()}")
        private(record, sid, "policy B record")
        run("icacls", str(path), "/remove", "*S-1-5-32-545")                        # tightened by hand
        auth.reset_cache_for_tests()                                                 # and the server restarts
        refusal = load_refusal()
        check("policy B: tightened by hand and restarted, the token is STILL refused",
              "recorded as exposed" in refusal and "rotate" in refusal, refusal[:160])
        status = api_status(exposed_token)
        check("policy B: the API refuses it too (503)", status == 503, f"status {status}")
        replacement, _ = auth.rotate_token()
        auth.reset_cache_for_tests()
        old_status, new_status = api_status(exposed_token), api_status(replacement)
        check("policy B: rotation ends it (old 401, new 200)", (old_status, new_status) == (401, 200), f"old {old_status}, new {new_status}")
        check("policy B: the record keeps the old fingerprint after the rotation",
              auth._fingerprint(exposed_token) in record.read_text(encoding="utf-8"))

        # the real Windows inspection must not stall the event loop, and a failed inspection must refuse
        auth.reset_cache_for_tests()
        live_token = auth.get_settings().token.decode()          # cached from here on
        interval = auth.RECHECK_WINDOWS_S
        auth.RECHECK_WINDOWS_S = 0.0                             # every request is due
        real_run = auth._run_tool
        try:
            async def beat_during(work):
                gaps, flag = [], {"stop": False}

                async def beat():
                    last = time.perf_counter()
                    while not flag["stop"]:
                        await asyncio.sleep(0.005)
                        now = time.perf_counter()
                        gaps.append(now - last)
                        last = now

                task = asyncio.ensure_future(beat())
                await asyncio.sleep(0.05)
                gaps.clear()
                started = time.perf_counter()
                await work()
                took = time.perf_counter() - started
                flag["stop"] = True
                await task
                return took, (max(gaps) if gaps else 0.0)

            repeats = 20                                          # one inspection is short; repeat it so a stall is unmistakable
            started = time.perf_counter()
            auth._enforce_private_mode(path)
            single = time.perf_counter() - started

            async def off_loop():
                for _ in range(repeats):
                    await auth.verify_token_file_privacy()

            async def on_loop():                                  # what a synchronous check in the middleware would do
                for _ in range(repeats):
                    auth._enforce_private_mode(path)

            took, gap = asyncio.run(beat_during(off_loop))
            check("event loop: the real ACL inspection does not stall it", took > 0.1 and gap < took * 0.25,
                  f"loop gap {gap * 1000:.0f} ms during {repeats} inspections taking {took * 1000:.0f} ms; one inspection {single * 1000:.0f} ms")
            took, gap = asyncio.run(beat_during(on_loop))
            check("event loop: control, the same inspections run ON the loop do stall it", took > 0.1 and gap > took * 0.7,
                  f"loop gap {gap * 1000:.0f} ms during {repeats} inspections taking {took * 1000:.0f} ms")

            def hung(args):
                raise subprocess.TimeoutExpired(args, 20)

            auth._run_tool = hung                                  # an inspection that times out, through the real middleware
            first, second = api_status(live_token), api_status(live_token)
            check("failed inspection (timeout injected): refused, and still refused on the next request",
                  (first, second) == (503, 503), f"statuses {first}, {second}")
            auth._run_tool = real_run
            recovered = api_status(live_token)
            check("failed inspection: a successful inspection restores service", recovered == 200, f"status {recovered}")
        finally:
            auth._run_tool = real_run
            auth.RECHECK_WINDOWS_S = interval
            auth.reset_cache_for_tests()

        # upgrade: a token file the PREVIOUS code restricted (its exact recipe) must still be accepted,
        # untouched, so installed tokens keep working after this change lands
        legacy_dir = work / "legacy"
        legacy_dir.mkdir()
        legacy = legacy_dir / "api_token"
        legacy.write_text("L" * 43)
        for step in (["/reset"], ["/inheritance:r"], ["/grant:r", f"*{sid}:(F)"]):
            run("icacls", str(legacy), *step)
        os.environ[auth.ENV_TOKEN_FILE] = str(legacy)
        try:
            before = auth._windows_acl_sddl(legacy)
            auth.reset_cache_for_tests()
            refusal = load_refusal()
            check("upgrade: a token file restricted by the previous code is accepted", refusal == "", refusal[:200])
            check("upgrade: and read back as the same token", auth.load_or_create_token() == "L" * 43)
            check("upgrade: and its permissions are left untouched", auth._windows_acl_sddl(legacy) == before)
            private(legacy, sid, "upgrade")
        finally:
            os.environ[auth.ENV_TOKEN_FILE] = str(path)
            auth.reset_cache_for_tests()

        # 4. the frozen-build default location (per-user LOCALAPPDATA directory)
        os.environ.pop(auth.ENV_TOKEN_FILE, None)
        frozen = auth.default_token_path(frozen=True)
        local = os.environ.get("LOCALAPPDATA", "")
        check("frozen default is under LOCALAPPDATA\\OCBrain", bool(local) and str(frozen).lower().startswith(os.path.join(local, "OCBrain").lower()), str(frozen))
        if frozen.exists():
            check("frozen default path was free for the test", False, f"{frozen} already exists; not touching it")
        else:
            sys.frozen = True  # type: ignore[attr-defined]
            created_dir = not frozen.parent.exists()
            try:
                auth.reset_cache_for_tests()
                auth.load_or_create_token()
                check("frozen default: file created", frozen.exists(), str(frozen))
                private(frozen, sid, "frozen default")
            finally:
                del sys.frozen  # type: ignore[attr-defined]
                if frozen.exists():
                    frozen.unlink()
                if created_dir:
                    shutil.rmtree(frozen.parent, ignore_errors=True)

        # 5. another user on the same machine, in a directory that would let it read
        second_account_checks(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    say()
    if FAILURES:
        say(f"{len(FAILURES)} check(s) failed")
        return 1
    say("all Windows token ACL checks passed")
    return 0


def entry() -> int:
    try:
        code = main()
    except BaseException as exc:  # report, never just die with a bare exit code
        import traceback
        say("UNCAUGHT " + "".join(traceback.format_exception_only(type(exc), exc)).strip())
        say("".join(traceback.format_exc()[-1500:]))
        code = 1
    if not LOG:  # not Windows: nothing ran
        return code
    annotate("error" if code else "notice", "Windows token ACL " + ("FAILED" if code else "passed"), "\n".join(LOG)[-16000:])
    for item in FAILURES:
        annotate("error", "Windows token ACL check", item)
    # GitHub shows only the first 4096 characters of the long annotation above
    races = [ln for ln in LOG if ln.startswith(("PASS", "FAIL")) and ("[opened " in ln or "[loop gap" in ln)]
    if races:
        annotate("notice", "Windows token ACL race results", "\n".join(ln[:230] for ln in races))
    return code


if __name__ == "__main__":
    sys.exit(entry())
