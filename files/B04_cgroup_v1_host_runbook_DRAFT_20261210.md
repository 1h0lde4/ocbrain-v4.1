# B04 host runbook: a disposable cgroup v1 host (DRAFT, belongs to OD-15)

**Status:** PROPOSED draft, 2026-12-10 (re-checked 2026-12-11). It describes how a host for B04's gated run could be obtained and qualified. It is **not** an authorization: no host exists, no VM was created, B04 has not started, and the command that will run B04's acceptance does not exist yet (TC-17 is B04's own work).
**Evidence tags:** `[VERIFIED]` read in this session; `[INFER]` my reasoning; `[UNVERIFIED]` from my general knowledge, not checked in this session.

## 1. What the host must provide

| Need | Source | Tag |
|---|---|---|
| `unshare --user --map-root-user --net --fork -- true` exits 0 | the preflight `_namespaces_available()` in `tests/core/sandbox/test_namespace_backend.py` (`main`) and `test_allowed_hosts.py` (stack) | `[VERIFIED]` |
| `/sys/fs/cgroup/memory` exists **and is writable by the user running the tests** (`os.access(..., W_OK)`); in practice this means running as root | same | `[VERIFIED]`; the root inference is `[INFER]` (the directory is root-owned on normal hosts) |
| `ip netns list` exits 0 (iproute2 installed) | `test_allowed_hosts.py` preflight on the stack | `[VERIFIED]` |
| root, for `ip netns add`, `ip link add ... type veth`, `ip addr`, `ip netns exec` | `core/sandbox/backends/namespace_backend.py` on `b01-base` | `[VERIFIED]` that these commands are run; that they need root is `[INFER]` |
| a pids controller at `/sys/fs/cgroup/pids` (the backend writes `pids.max` there); neither preflight checks it | `namespace_backend.py` (`main` and `b01-base`) | `[VERIFIED]` for the code, the gap in the preflight is recorded in report §10.2 |
| `libseccomp.so.2` (bound through `ctypes`) | `core/sandbox/backends/_seccomp.py` | `[VERIFIED]` |
| IPv6 and iptables: **not needed** for B04. The stack's `NamespaceBackend` makes no `iptables` call (no such literal in the file) | grep of `namespace_backend.py` at `b01-base` | `[VERIFIED]` for that file |
| Docker: not needed | B04 audits `NamespaceBackend` only | `[VERIFIED]` by the packet's scope |

## 2. Getting a cgroup v1 host

- systemd warned about cgroup v1 from v253 (February 2023), disabled it in v257 unless re-enabled with `SYSTEMD_CGROUP_ENABLE_LEGACY_FORCE=1` on the kernel command line, and removed it in v258: "Now v1 support is gone for good, and systemd only supports control groups v2" (LWN, "Highlights from systemd v258: part one", 2025-08-29, read 2026-12-11). `[VERIFIED]` as reported by LWN, a secondary source; systemd's own NEWS file could not be fetched (blocked for the fetch tool).
- So the host needs a distribution release whose systemd is v256 or older (or v257 with the forced option), booted with the legacy or hybrid hierarchy. `[INFER]`
- **`[UNVERIFIED]`:** Ubuntu 22.04 LTS ships systemd 249, Debian 12 ships 252 and the RHEL 9 family ships 252, and on those the hierarchy is selected with the kernel parameter `systemd.unified_cgroup_hierarchy=0`. I tried to confirm the parameters from Red Hat's and Flatcar's documentation and got no usable text, so treat this table row as a lead, not a fact. The probe in section 3 decides whether the host qualifies.
- The host must let you edit the kernel command line (a VM you control, with boot-loader access). A GitHub Codespace and a GitHub-hosted runner do not. `[INFER]`
- The host is disposable: created for the run, destroyed after it. Nothing from it is kept except the evidence record (section 5).

## 3. Qualifying the host before any B04 work

**Read-only** (safe to run first; as root):

```
sudo bash host_capability_probe.sh.txt     # the existing probe, from the handoff branch
cat /proc/cmdline
systemctl --version | head -1
grep cgroup /proc/self/mountinfo
ls /sys/fs/cgroup/memory | head -3
ls /sys/fs/cgroup/pids   | head -3
```

Expected from the probe: effective capabilities present (root), `unshare` ok, `ip netns` ok, the cgroup line **not** `cgroup2fs` only, and the v1 `memory` and `pids` directories present. The file system type that `/sys/fs/cgroup` shows on a v1 or hybrid host is expected to be `tmpfs` `[INFER]`. If the probe still says the v1 directories are absent, the host does not qualify.

**Transient** (each creates one object and removes it; run only on the disposable host):

```
sudo mkdir /sys/fs/cgroup/memory/ocb_probe && sudo rmdir /sys/fs/cgroup/memory/ocb_probe
sudo mkdir /sys/fs/cgroup/pids/ocb_probe   && sudo rmdir /sys/fs/cgroup/pids/ocb_probe
sudo ip netns add ocb_probe && sudo ip netns delete ocb_probe
```

These check that the controllers are writable and that a named namespace can be created, which is what the stack's backend does. Success is a necessary condition, not proof that B04 will pass.

## 4. The run (placeholder until TC-17 exists)

1. Snapshot the host state: `ip netns list`, `ip -br link`, `ls -1 /sys/fs/cgroup/memory /sys/fs/cgroup/pids`, saved to files `before-*.txt`.
2. Check out the B04 branch (cut from `b01-base` `e2266603cf215c301af4a6b47124b44730d41f0f`, OD-14), confirm the three blob ids of OD-14 with `git rev-parse HEAD:<path>`, and record any difference.
3. Run the B04 acceptance command, once, as root. The exact command is fixed when TC-17 exists and is recorded verbatim. Optionally, as a host smoke test before B04's own cases, run the two existing files `tests/core/sandbox/test_namespace_backend.py` and `tests/core/sandbox/test_allowed_hosts.py` unmodified: a pass shows the host works, and a failure is recorded as a finding, not repaired. I have not run either file on any host.
4. A skip is not a result (OD-15). If any case skips, the host or the preflight is the problem; record why and stop.
5. Take the same snapshot again as `after-*.txt` and compare. Leftover namespaces, veth links or cgroup directories are a finding about the backend's cleanup, recorded as such.

## 5. Evidence record (OD-6 fields, plus the ones this route needs)

Commit SHA and branch; base SHA; the three blob ids actually under test; host provider and size; distribution and release; kernel (`uname -r`); `cat /proc/cmdline`; systemd version; `/sys/fs/cgroup` file system type and the cgroup lines of `/proc/self/mountinfo`; `iptables --version` (recorded for completeness; B04 does not use it); the exact command; start and end times (UTC); full output; the before and after snapshots; pass, fail and skip counts; and the statement of limits below.

## 6. What this evidence can and cannot show

- It shows how the stack's `NamespaceBackend` behaves on one cgroup v1 host. It says nothing about cgroup v2 hosts, hosted CI, `DockerBackend` or `main`'s deny-all backend.
- One disposable host cannot be re-inspected later. The recipe in sections 2 and 3, together with the evidence record, is what lets someone else repeat the run.
- Hosted CI keeps skipping these cases. That is a recorded limit (OD-15), not coverage.

## 7. Not decided, not authorized

Creating any VM or paying for one; choosing the provider or distribution; starting B04; running either existing test file; keeping evidence in the repository. Each needs its own instruction.
