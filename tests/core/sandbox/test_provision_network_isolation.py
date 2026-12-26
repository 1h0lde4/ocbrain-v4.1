"""tests/core/sandbox/test_provision_network_isolation.py -- B10: the provisioning
artifact for the T-FW host rules (workstream ``sandbox-network-isolation``).

Architecture sources:
    docs/architecture/sandbox-network-isolation-master-specification.md
    sections 4.1, 6 (S1 to S4), 7.6, 14 (TC-05, TC-20), batch B10, rulings OD-4
    and OD-9; decision record DR-1 and DR-5.
    scripts/sandbox/provision_network_isolation.sh

What is tested, and what is not
    TC-05 (rule ownership) needs no privilege and always runs.
    TC-20 (provisioning) runs in two layers:
      * logic cases, which run everywhere: the shipped script against a stand-in
        ``iptables`` and ``ip6tables`` on PATH. They cover the refusal paths
        (variant, privilege, missing tool), drift, the interrupted-install resume
        and the IPv6 branch, none of which can be provoked on every host. They show
        what the script does, not what iptables does.
      * real cases (``needs_firewall_namespace``), which need root: the same script
        against the real nf_tables ``iptables`` inside a THROWAWAY NETWORK NAMESPACE
        created with ``unshare --net``. The host's own firewall is never touched
        (each case compares the host's ``iptables-save`` before and after).
    One real case runs the IPv6 branch against the real ``ip6tables`` the same way; the host has
    no IPv6 stack, so the branch is selected through a copy of the script (mechanics only).
    Neither layer shows that the rules BLOCK anything. That is TC-01 to TC-04 and the
    canary, which need a Docker host. A rule listing is not enforcement.
    The real cases are skipped on a host without root, and the IPv6 rule is only
    exercised for mechanics only (the session host has no IPv6 stack): the IPv6 layer
    is PROPOSED (register Q34-3) and NOT VERIFIED against a real IPv6 kernel here.

Shared constants (S4, TC-05 equality)
    The script's interface prefix equals the backend's: B11 defined it once, as
    ``SANDBOX_BRIDGE_PREFIX`` in ``core/sandbox/backends/_sandbox_network.py``, and
    ``test_s4_the_backends_bridge_prefix_equals_the_scripts`` compares the two.
    The PORT is still defined nowhere in ``core/`` (batch B12 adds the fixed proxy
    port): ``test_the_backend_does_not_define_the_proxy_port_yet`` is the deliberate pin
    that fails when it does, and B12 must replace it with the same kind of equality
    assertion, not delete it.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "sandbox" / "provision_network_isolation.sh"
SPEC = ROOT / "docs" / "architecture" / "sandbox-network-isolation-master-specification.md"

PORT = "3128"
PREFIX = "ocbsbx"

# The two commands of specification section 4.1, with <PORT> filled in, read from the spec
# itself in test_the_rule_text_equals_the_specification. These literals are the pin on the
# script's side; the spec comparison is the pin on the document's side.
DROP_CMD = f"iptables -w -I INPUT -i {PREFIX}+ -j DROP"
ACCEPT_CMD = (
    f"iptables -w -I INPUT 1 -i {PREFIX}+ -p tcp --dport {PORT} "
    "-m addrtype --dst-type LOCAL --limit-iface-in -j ACCEPT"
)
V6_DROP_CMD = f"ip6tables -w -I INPUT -i {PREFIX}+ -j DROP"

# What the nf_tables variant (iptables 1.8.10) prints with -S for those rules.
ACCEPT_LINE = (
    f"-A INPUT -i {PREFIX}+ -p tcp -m tcp --dport {PORT} "
    "-m addrtype --dst-type LOCAL --limit-iface-in -j ACCEPT"
)
DROP_LINE = f"-A INPUT -i {PREFIX}+ -j DROP"

_ALLOWED_RULE_TOKENS = {
    "iptables", "ip6tables", "-w", "-I", "INPUT", "1", "-i", f"{PREFIX}+", "-j", "DROP", "ACCEPT",
    "-p", "tcp", "--dport", PORT, "-m", "addrtype", "--dst-type", "LOCAL", "--limit-iface-in",
}


# ======================================================================
# Helpers
# ======================================================================


def _sh(*args: str, env: dict[str, str] | None = None, script: Path = SCRIPT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["/bin/sh", str(script), *args],
        capture_output=True,
        text=True,
        timeout=60,
        env={"PATH": "/usr/bin:/bin"} if env is None else env,
        check=False,
    )


def _script_with_constants(tmp_path: Path, *, ipv6_dir: Path | None = None, net_dir: Path | None = None) -> Path:
    """A copy of the SHIPPED script with only the two procfs path constants replaced, so
    the IPv6 branch can be chosen without a kernel that has (or lacks) an IPv6 stack. The
    shipped script has no knob for this. Each constant must occur exactly once."""
    lines = SCRIPT.read_text(encoding="utf-8").split("\n")
    for name, value in (("IPV6_SYSCTL_DIR", ipv6_dir), ("SYSCTL_NET_DIR", net_dir)):
        if value is None:
            continue
        hits = [i for i, line in enumerate(lines) if line.startswith(f"{name}=")]
        assert len(hits) == 1, f"{name} is not defined exactly once"
        lines[hits[0]] = f"{name}={value}"
    out = tmp_path / "provision_copy.sh"
    out.write_text("\n".join(lines), encoding="utf-8")
    out.chmod(out.stat().st_mode | stat.S_IXUSR)
    return out


# ----------------------------------------------------------------------
# A stand-in iptables / ip6tables (the logic layer only)
# ----------------------------------------------------------------------

_STUB = '''#!{python}
import json, sys

TOOL = {tool!r}
STATE = {state!r}
LOG = {log!r}

argv = sys.argv[1:]
with open(LOG, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({{"tool": TOOL, "argv": argv}}) + "\\n")
with open(STATE, encoding="utf-8") as fh:
    state = json.load(fh)


def save():
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(state, fh)


def norm(spec):
    toks = list(spec)
    if "-p" in toks and "--dport" in toks and toks[toks.index("-p") + 1] == "tcp":
        i = toks.index("-p")
        toks[i + 2:i + 2] = ["-m", "tcp"]
    return "-A INPUT " + " ".join(toks)


if argv == ["--version"]:
    print(state["version"])
    sys.exit(0)
if argv and argv[0] == "-w":
    argv = argv[1:]
if state.get("deny"):
    sys.stderr.write(TOOL + ": Permission denied (you must be root).\\n")
    sys.exit(4)
if len(argv) < 2 or argv[1] != "INPUT":
    sys.stderr.write("stub: only the INPUT chain\\n")
    sys.exit(2)
op, rules = argv[0], state["input"]
if op == "-S":
    print("-P INPUT ACCEPT")
    for line in rules:
        print(line)
    sys.exit(0)
if op == "-I":
    rest = argv[2:]
    n, spec = (int(rest[0]), rest[1:]) if rest and rest[0].isdigit() else (1, rest)
    left = state.get("inserts_allowed")
    if left is not None:
        if left <= 0:
            sys.stderr.write("stub: insert refused\\n")
            sys.exit(1)
        state["inserts_allowed"] = left - 1
    rules.insert(n - 1, norm(spec))
    save()
    sys.exit(0)
if op in ("-C", "-D"):
    line = norm(argv[2:])
    if line not in rules:
        sys.stderr.write(TOOL + ": Bad rule (does a matching rule exist in that chain?).\\n")
        sys.exit(1)
    if op == "-D":
        rules.remove(line)
        save()
    sys.exit(0)
sys.stderr.write("stub: unsupported " + op + "\\n")
sys.exit(2)
'''


@dataclass
class _Stubs:
    bin_dir: Path
    log: Path

    def _state_path(self, tool: str) -> Path:
        return self.bin_dir.parent / f"{tool}.state.json"

    def state(self, tool: str = "iptables") -> dict[str, object]:
        loaded: dict[str, object] = json.loads(self._state_path(tool).read_text(encoding="utf-8"))
        return loaded

    def set_state(self, tool: str = "iptables", **changes: object) -> None:
        current = self.state(tool)
        current.update(changes)
        self._state_path(tool).write_text(json.dumps(current), encoding="utf-8")

    def rules(self, tool: str = "iptables") -> list[str]:
        value = self.state(tool)["input"]
        assert isinstance(value, list)
        return [str(v) for v in value]

    def calls(self, tool: str | None = None) -> list[list[str]]:
        if not self.log.exists():
            return []
        entries = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        return [e["argv"] for e in entries if tool is None or e["tool"] == tool]

    def mutations(self, tool: str | None = None) -> list[list[str]]:
        return [c for c in self.calls(tool) if any(op in c for op in ("-I", "-D"))]

    def env(self) -> dict[str, str]:
        return {"PATH": f"{self.bin_dir}:/usr/bin:/bin"}


@pytest.fixture
def stubs(tmp_path: Path) -> _Stubs:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.jsonl"
    for tool in ("iptables", "ip6tables"):
        state = tmp_path / f"{tool}.state.json"
        state.write_text(
            json.dumps({"input": [], "version": f"{tool} v1.8.10 (nf_tables)", "deny": False, "inserts_allowed": None}),
            encoding="utf-8",
        )
        exe = bin_dir / tool
        exe.write_text(_STUB.format(python=sys.executable, tool=tool, state=str(state), log=str(log)), encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return _Stubs(bin_dir, log)


@pytest.fixture
def no_ipv6(tmp_path: Path) -> Path:
    """A script whose kernel has no IPv6 stack: the net sysctl dir exists, ``ipv6`` does not."""
    net = tmp_path / "sysctl_net"
    net.mkdir()
    return _script_with_constants(tmp_path, ipv6_dir=net / "ipv6", net_dir=net)


@pytest.fixture
def with_ipv6(tmp_path: Path) -> Path:
    """A script whose kernel has an IPv6 stack."""
    net = tmp_path / "sysctl_net"
    (net / "ipv6").mkdir(parents=True)
    return _script_with_constants(tmp_path, ipv6_dir=net / "ipv6", net_dir=net)


# ======================================================================
# TC-05: rule ownership (always runs)
# ======================================================================


def test_tc05_the_rule_text_equals_the_specification() -> None:
    """S1, S3, INV-2: the two commands the script installs are the two commands of spec 4.1."""
    spec = SPEC.read_text(encoding="utf-8")
    block = next(b for b in re.findall(r"```\n(.*?)```", spec, flags=re.DOTALL) if "iptables -w -I INPUT" in b)
    spec_cmds = [line.replace("<PORT>", PORT) for line in block.strip().splitlines()]
    assert spec_cmds == [DROP_CMD, ACCEPT_CMD], "the specification's section 4.1 block changed; re-verify the rules"
    shown = [line for line in _sh("show").stdout.splitlines() if line and not line.startswith("#")]
    assert shown[:2] == [DROP_CMD, ACCEPT_CMD]
    assert shown[2:] == [V6_DROP_CMD], "show prints the two IPv4 commands and the one proposed IPv6 command"


def test_tc05_the_rules_carry_no_destination_host_or_allowlist_input() -> None:
    shown = [line for line in _sh("show").stdout.splitlines() if line and not line.startswith("#")]
    tokens = {tok for line in shown for tok in line.split()}
    assert tokens <= _ALLOWED_RULE_TOKENS, f"unexpected tokens in the rule text: {sorted(tokens - _ALLOWED_RULE_TOKENS)}"
    for forbidden in ("-d", "-s", "--destination", "--source", "--sport", "-o", "--to-destination"):
        assert forbidden not in tokens
    # The one address-like match is the mandatory destination match of F28, and it names no address.
    assert {"-m", "addrtype", "--dst-type", "LOCAL", "--limit-iface-in"} <= tokens
    assert not re.search(r"\d+\.\d+\.\d+\.\d+|[A-Za-z0-9-]+\.[a-z]{2,}", " ".join(shown).replace("1.8.10", ""))


@pytest.mark.parametrize(
    "argv",
    [(), ("show", "example.com"), ("install", "example.com"), ("example.com",), ("install", "--host", "example.com"), ("bogus",), ("",)],
)
def test_tc05_the_script_takes_a_mode_and_nothing_else(stubs: _Stubs, argv: tuple[str, ...]) -> None:
    """S1: no host or allowlist argument, and a rejected call changes nothing."""
    done = _sh(*argv, env=stubs.env())
    assert done.returncode == 1, (argv, done.stdout, done.stderr)
    assert "usage:" in done.stderr
    assert stubs.calls() == [], "a rejected call must not reach iptables"


def test_tc05_the_constants_are_defined_once_and_are_the_ruled_values() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    port = re.findall(r"^OCB_SANDBOX_PROXY_PORT=(\S+)$", text, flags=re.MULTILINE)
    prefix = re.findall(r"^OCB_SANDBOX_BRIDGE_PREFIX=(\S+)$", text, flags=re.MULTILINE)
    assert port == [PORT], "ruling OD-4: PORT is 3128"
    assert prefix == [PREFIX]
    assert len(prefix[0]) + 8 <= 15, "the backend appends 8 hex characters to the prefix; an interface name is at most 15"


def test_tc05_the_environment_cannot_change_the_rules(tmp_path: Path) -> None:
    """The script reads PATH and nothing else: hostile variables change neither the rules nor the IPv6 decision."""
    hostile = {
        "PATH": "/usr/bin:/bin",
        "OCB_SANDBOX_PROXY_PORT": "9999",
        "OCB_SANDBOX_BRIDGE_PREFIX": "evil",
        "IPV6_SYSCTL_DIR": str(tmp_path),
        "SYSCTL_NET_DIR": str(tmp_path),
        "IFS": "x",
    }
    assert _sh("show", env=hostile).stdout == _sh("show").stdout


def test_tc05_a_corrupted_constant_is_refused(tmp_path: Path) -> None:
    """A bad port or prefix is a usage-class error (exit 1) before any firewall tool runs."""
    text = SCRIPT.read_text(encoding="utf-8")
    for old, new in (
        ("OCB_SANDBOX_PROXY_PORT=3128", "OCB_SANDBOX_PROXY_PORT=0"),
        ("OCB_SANDBOX_PROXY_PORT=3128", "OCB_SANDBOX_PROXY_PORT=65536"),
        ("OCB_SANDBOX_PROXY_PORT=3128", "OCB_SANDBOX_PROXY_PORT=31x8"),
        ("OCB_SANDBOX_BRIDGE_PREFIX=ocbsbx", "OCB_SANDBOX_BRIDGE_PREFIX=ocbsbxxx"),
        ("OCB_SANDBOX_BRIDGE_PREFIX=ocbsbx", "OCB_SANDBOX_BRIDGE_PREFIX=Ocb-sbx"),
    ):
        broken = tmp_path / "broken.sh"
        broken.write_text(text.replace(old, new, 1), encoding="utf-8")
        done = _sh("show", script=broken)
        assert done.returncode == 1, (new, done.stdout, done.stderr)


def _script_constant(name: str) -> str:
    match = re.search(rf"^{name}=(\S+)$", SCRIPT.read_text(encoding="utf-8"), re.MULTILINE)
    assert match is not None, f"{name} is not assigned in the script"
    return match.group(1)


def test_s4_the_backends_bridge_prefix_equals_the_scripts() -> None:
    """Spec S4 and TC-05 equality, now that B11 defines the prefix: one value, written
    once in the backend's guard module, and the script's must be the same. Also pins
    that no other file in ``core/`` carries the literal (one source of truth)."""
    from core.sandbox.backends._sandbox_network import SANDBOX_BRIDGE_PREFIX

    assert SANDBOX_BRIDGE_PREFIX == _script_constant("OCB_SANDBOX_BRIDGE_PREFIX") == PREFIX
    holders = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "core").rglob("*.py") if PREFIX in p.read_text(encoding="utf-8"))
    assert holders == ["core/sandbox/backends/_sandbox_network.py"], holders


def test_the_backend_does_not_define_the_proxy_port_yet() -> None:
    """DELIBERATE PIN (spec S4, TC-05 equality). The script's PORT must equal the
    backend's, and no backend module defines it yet: the fixed port is batch B12's.
    When B12 adds it this test fails: replace it with an assertion that the backend's
    value equals the script's (as ``test_s4_the_backends_bridge_prefix_equals_the_scripts``
    now does for the prefix)."""
    offenders = [
        str(path.relative_to(ROOT))
        for path in (ROOT / "core").rglob("*.py")
        if re.search(rf"\b{PORT}\b", path.read_text(encoding="utf-8"))
    ]
    assert not offenders, f"{offenders} now define the port; replace this pin with the equality test (S4)"


# ======================================================================
# TC-20, logic layer: the shipped script against a stand-in iptables (always runs)
# ======================================================================


def _install(stubs: _Stubs, script: Path) -> subprocess.CompletedProcess[str]:
    return _sh("install", env=stubs.env(), script=script)


def test_tc20_logic_install_inserts_drop_first_then_accept_in_the_specified_form(stubs: _Stubs, no_ipv6: Path) -> None:
    done = _install(stubs, no_ipv6)
    assert done.returncode == 0, done.stderr
    assert stubs.mutations() == [DROP_CMD.split()[1:], ACCEPT_CMD.split()[1:]], "DROP first (closed between the two commands), then ACCEPT"
    assert stubs.rules() == [ACCEPT_LINE, DROP_LINE]
    assert stubs.calls("ip6tables") == [], "no IPv6 stack: ip6tables is never called"


def test_tc20_logic_installing_twice_yields_exactly_one_pair_and_the_second_changes_nothing(stubs: _Stubs, no_ipv6: Path) -> None:
    assert _install(stubs, no_ipv6).returncode == 0
    first = len(stubs.mutations())
    second = _install(stubs, no_ipv6)
    assert second.returncode == 0 and "already installed" in second.stdout
    assert len(stubs.mutations()) == first, "the second install must not touch the firewall"
    assert stubs.rules() == [ACCEPT_LINE, DROP_LINE]


def test_tc20_logic_verify_is_non_zero_when_the_rules_are_absent_and_zero_when_they_are_in_place(stubs: _Stubs, no_ipv6: Path) -> None:
    absent = _sh("verify", env=stubs.env(), script=no_ipv6)
    assert absent.returncode == 2 and "FAIL" in absent.stdout
    assert _install(stubs, no_ipv6).returncode == 0
    present = _sh("verify", env=stubs.env(), script=no_ipv6)
    assert present.returncode == 0, present.stdout
    assert "not proof of enforcement" in present.stdout


@pytest.mark.parametrize(
    "layout",
    [
        pytest.param([DROP_LINE, ACCEPT_LINE], id="wrong-order"),
        pytest.param([ACCEPT_LINE, DROP_LINE, DROP_LINE], id="duplicate-drop"),
        pytest.param(["-A INPUT -i lo -j ACCEPT", ACCEPT_LINE, DROP_LINE], id="foreign-rule-first"),
        pytest.param([ACCEPT_LINE], id="accept-only"),
        pytest.param([ACCEPT_LINE.replace(PORT, "3129"), DROP_LINE], id="wrong-port"),
        pytest.param([ACCEPT_LINE.replace(" -m addrtype --dst-type LOCAL --limit-iface-in", ""), DROP_LINE], id="no-destination-match"),
    ],
)
def test_tc20_logic_verify_fails_on_every_drifted_layout(stubs: _Stubs, no_ipv6: Path, layout: list[str]) -> None:
    stubs.set_state(input=layout)
    done = _sh("verify", env=stubs.env(), script=no_ipv6)
    assert done.returncode == 2, (layout, done.stdout)


@pytest.mark.parametrize(
    "layout",
    [
        pytest.param([DROP_LINE, ACCEPT_LINE], id="wrong-order"),
        pytest.param([ACCEPT_LINE, DROP_LINE, DROP_LINE], id="duplicate-drop"),
        pytest.param(["-A INPUT -i lo -j ACCEPT", ACCEPT_LINE, DROP_LINE], id="foreign-rule-first"),
        pytest.param([ACCEPT_LINE], id="accept-only"),
    ],
)
def test_tc20_logic_install_refuses_a_layout_it_does_not_recognise_and_changes_nothing(stubs: _Stubs, no_ipv6: Path, layout: list[str]) -> None:
    stubs.set_state(input=layout)
    done = _install(stubs, no_ipv6)
    assert done.returncode == 4, (layout, done.stdout, done.stderr)
    assert "Run remove, then install" in done.stderr
    assert stubs.mutations() == [], "install never deletes or inserts into a layout it does not recognise"
    assert stubs.rules() == layout


def test_tc20_logic_an_interrupted_install_is_resumed_not_duplicated(stubs: _Stubs, no_ipv6: Path) -> None:
    stubs.set_state(inserts_allowed=1)  # the DROP goes in, the ACCEPT insert fails
    broken = _install(stubs, no_ipv6)
    assert broken.returncode == 4
    assert stubs.rules() == [DROP_LINE], "the state between the two commands is closed (DROP only)"
    stubs.set_state(inserts_allowed=None)
    resumed = _install(stubs, no_ipv6)
    assert resumed.returncode == 0 and "interrupted" in resumed.stdout
    assert stubs.rules() == [ACCEPT_LINE, DROP_LINE]


def test_tc20_logic_remove_deletes_every_copy_and_leaves_foreign_rules_alone(stubs: _Stubs, no_ipv6: Path) -> None:
    foreign_a, foreign_b = "-A INPUT -i lo -j ACCEPT", "-A INPUT -p icmp -j ACCEPT"
    stubs.set_state(input=[foreign_a, DROP_LINE, ACCEPT_LINE, DROP_LINE, foreign_b])
    done = _sh("remove", env=stubs.env(), script=no_ipv6)
    assert done.returncode == 0, done.stderr
    assert stubs.rules() == [foreign_a, foreign_b]
    again = _sh("remove", env=stubs.env(), script=no_ipv6)
    assert again.returncode == 0, "remove is idempotent"
    assert stubs.rules() == [foreign_a, foreign_b]


@pytest.mark.parametrize("mode", ["install", "verify", "remove"])
def test_tc20_logic_the_legacy_variant_is_refused_before_any_change(stubs: _Stubs, no_ipv6: Path, mode: str) -> None:
    stubs.set_state(version="iptables v1.8.10 (legacy)")
    done = _sh(mode, env=stubs.env(), script=no_ipv6)
    assert done.returncode == 3 and "nf_tables" in done.stderr
    assert stubs.mutations() == []


@pytest.mark.parametrize("mode", ["install", "verify", "remove"])
def test_tc20_logic_a_missing_privilege_is_refused_before_any_change(stubs: _Stubs, no_ipv6: Path, mode: str) -> None:
    stubs.set_state(deny=True)
    done = _sh(mode, env=stubs.env(), script=no_ipv6)
    assert done.returncode == 3 and "CAP_NET_ADMIN" in done.stderr
    assert stubs.mutations() == []


def test_tc20_logic_a_missing_iptables_is_refused(tmp_path: Path, no_ipv6: Path) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    for tool in ("grep", "sed", "uname"):
        found = shutil.which(tool)
        assert found, f"{tool} is needed by the script"
        (bare / tool).symlink_to(found)
    done = _sh("install", env={"PATH": str(bare)}, script=no_ipv6)
    assert done.returncode == 3 and "not found" in done.stderr


# ----- the IPv6 branch (PROPOSED layer; logic only) -----


def test_tc20_logic_ipv6_rule_is_installed_verified_and_removed_where_the_kernel_has_ipv6(stubs: _Stubs, with_ipv6: Path) -> None:
    done = _install(stubs, with_ipv6)
    assert done.returncode == 0, done.stderr
    assert stubs.rules("ip6tables") == [DROP_LINE]
    assert stubs.mutations("ip6tables") == [V6_DROP_CMD.split()[1:]]
    assert _sh("verify", env=stubs.env(), script=with_ipv6).returncode == 0
    assert _install(stubs, with_ipv6).returncode == 0 and len(stubs.mutations("ip6tables")) == 1
    stubs.set_state("ip6tables", input=[])
    failed = _sh("verify", env=stubs.env(), script=with_ipv6)
    assert failed.returncode == 2 and "ipv6 rule is absent" in failed.stdout
    stubs.set_state("ip6tables", input=[DROP_LINE])
    assert _sh("remove", env=stubs.env(), script=with_ipv6).returncode == 0
    assert stubs.rules("ip6tables") == [] and stubs.rules() == []


def test_tc20_logic_a_missing_ip6tables_on_an_ipv6_kernel_refuses_before_changing_ipv4(tmp_path: Path, stubs: _Stubs, with_ipv6: Path) -> None:
    (stubs.bin_dir / "ip6tables").unlink()
    done = _install(stubs, with_ipv6)
    assert done.returncode == 3 and "ip6tables not found" in done.stderr
    assert stubs.mutations() == [], "both families are checked before either is changed"


def test_tc20_logic_an_unreadable_net_sysctl_dir_is_treated_as_ipv6_present(tmp_path: Path, stubs: _Stubs) -> None:
    """Unknown is not off (the same rule as the controller's guard, spec section 9)."""
    script = _script_with_constants(tmp_path, ipv6_dir=tmp_path / "gone" / "ipv6", net_dir=tmp_path / "gone")
    done = _install(stubs, script)
    assert done.returncode == 0, done.stderr
    assert stubs.rules("ip6tables") == [DROP_LINE]


# ======================================================================
# TC-20, real layer: the script against the real nf_tables iptables, in a throwaway namespace
# ======================================================================

_REAL_SKIP_REASON = (
    "requires root, unshare and the nf_tables variant of iptables and ip6tables "
    "(rules are installed only inside a throwaway network namespace)"
)


def _firewall_namespace_ready() -> bool:
    tools = ("unshare", "iptables", "ip6tables", "iptables-save")
    if os.geteuid() != 0 or not all(shutil.which(tool) for tool in tools):
        return False
    try:
        for tool in ("iptables", "ip6tables"):
            version = subprocess.run([tool, "--version"], capture_output=True, text=True, timeout=10, check=False)
            if "(nf_tables)" not in version.stdout:
                return False
            probe = subprocess.run(
                ["unshare", "--net", "--", tool, "-w", "-S", "INPUT"], capture_output=True, text=True, timeout=20, check=False
            )
            if probe.returncode != 0:
                return False
        return True
    except (OSError, subprocess.TimeoutExpired):
        return False


needs_firewall_namespace = pytest.mark.skipif(not _firewall_namespace_ready(), reason=_REAL_SKIP_REASON)


def _host_firewall() -> str:
    """The host's own firewall, comments and chain counters removed. IPv6 included where present."""
    parts: list[str] = []
    for tool in ("iptables-save", "ip6tables-save"):
        if shutil.which(tool):
            done = subprocess.run([tool], capture_output=True, text=True, timeout=20, check=False)
            parts.append("\n".join(ln for ln in done.stdout.splitlines() if not ln.startswith(("#", ":"))))
    return "\n--\n".join(parts)


@pytest.fixture
def host_firewall_unchanged() -> Iterator[None]:
    before = _host_firewall()
    yield
    assert _host_firewall() == before, "the host firewall changed during the case"


def _in_namespace(*steps: tuple[str, str], script: Path = SCRIPT) -> dict[str, tuple[int, str]]:
    """Run shell steps in ONE throwaway network namespace; return {label: (rc, output)}."""
    driver = ["P=" + str(script)]
    for label, cmd in steps:
        driver.append(f"out=$( {{ {cmd} ; }} 2>&1 ); rc=$?; printf '@@%s rc=%s\\n%s\\n' '{label}' \"$rc\" \"$out\"")
    done = subprocess.run(
        ["unshare", "--net", "--", "/bin/sh", "-c", "\n".join(driver)],
        capture_output=True,
        text=True,
        timeout=120,
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin"},
        check=False,
    )
    assert done.returncode == 0, done.stderr
    results: dict[str, tuple[int, str]] = {}
    for chunk in done.stdout.split("@@")[1:]:
        head, _, body = chunk.partition("\n")
        label, _, rc = head.partition(" rc=")
        results[label] = (int(rc), body.rstrip("\n"))
    return results


def _chain(output: str) -> list[str]:
    return [ln for ln in output.splitlines() if ln.startswith("-A INPUT ")]


@needs_firewall_namespace
def test_tc20_real_installing_twice_yields_exactly_one_rule_pair(host_firewall_unchanged: None) -> None:
    out = _in_namespace(
        ("first", '"$P" install'),
        ("second", '"$P" install'),
        ("chain", "iptables -w -S INPUT"),
    )
    assert out["first"][0] == 0, out["first"]
    assert out["second"][0] == 0 and "already installed" in out["second"][1], out["second"]
    # The literal normalised form the nf_tables variant prints (iptables 1.8.10); the script's
    # own expectations must agree with the real tool, not only with the stand-in.
    assert _chain(out["chain"][1])[:2] == [ACCEPT_LINE, DROP_LINE]
    assert _chain(out["chain"][1]).count(ACCEPT_LINE) == 1 and _chain(out["chain"][1]).count(DROP_LINE) == 1


@needs_firewall_namespace
def test_tc20_real_removal_restores_the_baseline_snapshot(host_firewall_unchanged: None) -> None:
    baseline = "iptables-save | grep -v '^[#:]'"
    out = _in_namespace(
        ("seed_a", "iptables -w -A INPUT -i lo -j ACCEPT"),
        ("seed_b", "iptables -w -A INPUT -p icmp -j ACCEPT"),
        ("before", baseline),
        ("install", '"$P" install'),
        ("during", baseline),
        ("remove", '"$P" remove'),
        ("after", baseline),
    )
    for label in ("seed_a", "seed_b", "install", "remove"):
        assert out[label][0] == 0, (label, out[label])
    assert out["during"][1] != out["before"][1], "the snapshot must show the rules while installed"
    assert ACCEPT_LINE in out["during"][1] and DROP_LINE in out["during"][1]
    assert out["after"][1] == out["before"][1], "removal restores the baseline snapshot"
    assert "-i lo -j ACCEPT" in out["after"][1] and "-p icmp -j ACCEPT" in out["after"][1], "foreign rules survive"


@needs_firewall_namespace
def test_tc20_real_verify_is_non_zero_when_the_rules_are_absent_or_drifted(host_firewall_unchanged: None) -> None:
    out = _in_namespace(
        ("absent", '"$P" verify'),
        ("install", '"$P" install'),
        ("present", '"$P" verify'),
        ("drop_accept", "iptables -w -D INPUT 1"),
        ("no_accept", '"$P" verify'),
        ("reinstate", '"$P" remove && "$P" install'),
        ("foreign_first", "iptables -w -I INPUT -i lo -j ACCEPT"),
        ("drifted", '"$P" verify'),
        ("refused", '"$P" install'),
        ("cleanup", "iptables -w -D INPUT 1 && \"$P\" remove"),
        ("gone", '"$P" verify'),
    )
    assert out["absent"][0] == 2
    assert out["install"][0] == 0
    assert out["present"][0] == 0, out["present"]
    assert out["drop_accept"][0] == 0
    assert out["no_accept"][0] == 2
    assert out["reinstate"][0] == 0, out["reinstate"]
    assert out["foreign_first"][0] == 0
    assert out["drifted"][0] == 2, "a foreign rule in front of the pair is drift"
    assert out["refused"][0] == 4 and "Run remove, then install" in out["refused"][1]
    assert out["cleanup"][0] == 0, out["cleanup"]
    assert out["gone"][0] == 2


@needs_firewall_namespace
def test_tc20_real_preflight_reports_the_variant_and_kernel_for_the_evidence_record(host_firewall_unchanged: None) -> None:
    out = _in_namespace(("verify", '"$P" verify'))
    text = out["verify"][1]
    assert re.search(r"^kernel: \S+", text, flags=re.MULTILINE)
    assert re.search(r"^tool: \S+/iptables: iptables v\d+\.\d+\.\d+ \(nf_tables\)$", text, flags=re.MULTILINE)


@needs_firewall_namespace
def test_tc20_real_ipv6_rule_mechanics_with_the_real_ip6tables(tmp_path: Path, host_firewall_unchanged: None) -> None:
    """The IPv6 branch against the real ip6tables (nf_tables). The session host has no IPv6 sysctl
    directory, so the branch is selected through a copy of the script whose IPV6_SYSCTL_DIR names a
    directory that exists. This shows that the rule is accepted, listed in the form the script
    expects, found by verify and removed. It does NOT show that the rule blocks IPv6 traffic: that
    needs a kernel with an IPv6 stack and a bridge, and is NOT TESTED (register Q34-3)."""
    script = _script_with_constants(tmp_path, ipv6_dir=Path("/proc/sys/net/core"))
    out = _in_namespace(
        ("install", '"$P" install'),
        ("again", '"$P" install'),
        ("v6", "ip6tables -w -S INPUT"),
        ("verify", '"$P" verify'),
        ("v6_gone", "ip6tables -w -D INPUT 1"),
        ("drifted", '"$P" verify'),
        ("remove", '"$P" remove'),
        ("v6_after", "ip6tables -w -S INPUT"),
        script=script,
    )
    assert out["install"][0] == 0 and "ipv6: installed" in out["install"][1], out["install"]
    assert out["again"][0] == 0 and "ipv6: already installed" in out["again"][1], out["again"]
    assert _chain(out["v6"][1]) == [DROP_LINE]
    assert out["verify"][0] == 0, out["verify"]
    assert out["v6_gone"][0] == 0
    assert out["drifted"][0] == 2 and "ipv6" in out["drifted"][1]
    assert out["remove"][0] == 0, out["remove"]
    assert _chain(out["v6_after"][1]) == []


# ======================================================================
# Meta
# ======================================================================


def test_the_script_is_executable_posix_sh_with_the_ruled_name() -> None:
    assert SCRIPT.is_file() and os.access(SCRIPT, os.X_OK)
    assert SCRIPT.read_text(encoding="utf-8").splitlines()[0] == "#!/bin/sh"
    assert SCRIPT.relative_to(ROOT).as_posix() == "scripts/sandbox/provision_network_isolation.sh", "ruling OD-4"
    dash = shutil.which("dash")
    if dash:
        assert subprocess.run([dash, "-n", str(SCRIPT)], capture_output=True, check=False).returncode == 0


def test_one_skip_reason_names_every_real_layer_prerequisite() -> None:
    for needle in ("root", "unshare", "nf_tables", "throwaway network namespace"):
        assert needle in _REAL_SKIP_REASON
