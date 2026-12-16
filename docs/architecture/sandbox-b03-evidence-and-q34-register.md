# B03 evidence and Q34 register (`sandbox-network-isolation`)

**Status: evidence and proposals. It rules nothing and changes no code.** Written 2026-12-13/14 on `sandbox-network-isolation/dg-decision-packet`, cut from `sandbox-network-isolation/b01-base` = `ee4294b`. The decisions that follow from it are in [`sandbox-network-isolation-decision-packet.md`](sandbox-network-isolation-decision-packet.md).

Labels: **VERIFIED** (a command run while writing this, on the merged tree or the live repository), **RECORDED** (taken from a project record, not re-run), **DOCUMENTED** (primary source, linked), **OBSERVED** (experiment in §3.2), **INFERRED**, **UNKNOWN**. Every recommendation is **PROPOSED**.

## 1. What was merged (PR #86)

| Item | Value | Label |
|---|---|---|
| Merge commit, head, base | `ee4294b`, `cdc1619`, `e226660`; merge tree equals head tree (`221866d4`) | VERIFIED |
| Hosted CI | run `45736208613` (#528), `pull_request` event on head `cdc1619`, 2026-11-26, conclusion success | VERIFIED |
| `drift-and-ownership` | success; DRIFT-01 to DRIFT-15 PASS; the packet-ownership step **skipped** ("skipping cleanly"), so **ownership is NOT VERIFIED**. This agrees with the owner's O1 ruling of 2026-12-05 (ownership infrastructure lands at the final integration) and is not a pass | VERIFIED (skip), RECORDED (ruling) |
| `typecheck-b03` | success | VERIFIED |
| `tests` | success: 2780 passed, 18 skipped, 9 xfailed; manifest green. `NamespaceBackend` tests skip on the hosted runner | VERIFIED |
| Run on the merge commit itself | none (no workflow trigger matches a push to `b01-base`) | VERIFIED |
| Artifacts | six, not expired (until 2027-02-24) | VERIFIED |
| Guard module and tests at `ee4294b` | blobs `ac1543a1` and `fd1e622c`, the same as at `b625392`, the head §22.8 of the reconciliation document measured | VERIFIED |

## 2. Test count and mutation evidence

"112 tests" and "224 tests" are both correct for different heads. The merged source has **224**. The PR #86 description still says 112 and is stale.

| Head | Date | Guard tests | Mutation evidence recorded for that head |
|---|---|---|---|
| `b74bbdd` | 2026-10-18 | 112 | 19 mutations, all caught |
| `5b02185` | 2026-10-26 | 172 | 27 (the 19 and 8 more), all caught |
| `b625392` (merged content) | 2026-10-30 | 224 | 68 (27 and 41), all caught; a reviewer's script killed 99 of 117 (6 survivors judged non-defects, 12 not applicable) and 14 of 14 hand ports |

Source of the table: reconciliation document §22.3, §22.8 and its addenda (RECORDED). The mutation harness scripts are not in the repository, so those mutation figures cannot be reproduced from it.

**Fresh check on 2026-12-13 (VERIFIED):** `tests/core/sandbox/test_sandbox_network_guards.py` on `ee4294b` gives 224 passed. In a throwaway export of the tree, eight mutations applied one at a time were all caught, and the file was restored:

| Mutation of `_sandbox_network.py` | Failed tests |
|---|---|
| effective limit ignores the 29 ceiling | 5 |
| limit check admits one extra (`<` to `<=`) | 14 |
| failing probe returns the ceiling instead of raising | 7 |
| unreadable `/proc/sys/net` reads as OFF | 4 |
| `disable_ipv6 = 0` treated like `1` | 19 |
| an unreadable scope is ignored | 14 |
| the guard never refuses | 43 |
| releasing a slot twice counts twice | 6 |

This spot-check is a sample. It does not replace or re-establish the 68-mutation figure.

## 3. IPv6: what is documented, what was observed, what is not known

The merged guard follows specification §9: IPv6 counts as off if `/proc/sys/net/ipv6` is absent, or if `conf/all/disable_ipv6` and `conf/default/disable_ipv6` both read 1. It reads the **controller's** network namespace, and nothing about the bridge or the sandbox.

### 3.1 Documented

| Statement | Source |
|---|---|
| Writing `conf/all/disable_ipv6` also writes `conf/default` and every interface. "Reading this value does not have any particular meaning." "Returned value can be 1 also in the case when some interface has `disable_ipv6` set to 0 and has configured IPv6 addresses." | [ip-sysctl](https://docs.kernel.org/networking/ip-sysctl.html) |
| `conf/default` settings are used when new interfaces are created | same |
| With `devconf_inherit_init_net = 0` (the default) a new network namespace takes IPv4 settings from the initial namespace and **resets IPv6 settings to defaults** | [sysctl net](https://docs.kernel.org/admin-guide/sysctl/net.html) |
| Gateway mode `isolated` needs an `--internal` network; no address is assigned to the bridge | [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) |
| Gateway mode `isolated` was added in Engine 28.0.0, so H2 as studied needs 28.0.0 or later | [Engine 28 release notes](https://docs.docker.com/engine/release-notes/28/) |
| Engine 26.0.0 and 26.0.1 left IPv6 enabled on interfaces of IPv4-only networks (CVE-2024-32473), fixed in 26.0.2 | [GHSA-x84c-p2g9-rqv9](https://github.com/moby/moby/security/advisories/GHSA-x84c-p2g9-rqv9) |

### 3.2 Observed

Two experiments ran in a throwaway guest: Ubuntu kernel `6.8.0-155-generic` under QEMU 8.2.2 software emulation, `-nic none`, discarded at power-off. The session host itself boots with `ipv6.disable=1` and cannot show any of this. The guard under test is the merged module, unmodified (blob `ac1543a1`). Scripts: appendix A.

**A. What the guard reads against what the kernel does** (network namespaces and veth pairs):

| Step | State of the initial namespace | Result |
|---|---|---|
| E0 fresh boot | all=0 default=0 | guard says ON (correct) |
| E1 write default=1, then all=1 | every interface becomes 1, no IPv6 addresses | guard says OFF (correct at this moment) |
| E2 write `conf/vh/disable_ipv6=0` | all=1, default=1, vh=0; `vh` gets a link-local address and accepts a ULA | **guard says OFF while a peer namespace connects over IPv6 to a `[::]` listener** |
| E3 write all=1 again | vh back to 1, address gone | writing `all` re-applies to every interface |
| E4 new interface after default=1 | new interface = 1 | inherits `default` |
| E5 new network namespace | initial: all=1, default=1. New namespace: all=0, default=0, `lo`=0, `::1` and link-local present | **the controller's reading says nothing about a new namespace** |
| E6 all=0, then default=1 | all=0 | guard says ON (refuses) |
| E7 all=1 while default=0 | default becomes 1 | matches the documentation |

**B. A sandbox-shaped bridge** (a Linux bridge named `ocbsbx…`, a veth into a namespace, a host service on IPv4 `0.0.0.0` and one on `[::]`), made by hand, not by Docker:

| Host firewall | Sandbox to host, IPv4 | Sandbox to host, IPv6 link-local of the bridge |
|---|---|---|
| no rules | reached | **reached** |
| `ip6tables -I INPUT -i ocbsbx+ -j DROP` only | reached (no IPv4 rule installed) | **not reached** (timeout) |

This shows the **mechanism**: where IPv6 is enabled on a sandbox-shaped bridge, a sandbox reaches a host service over IPv6, and one prefix rule closes that path. Experiment B ran on a fresh boot (all=0, default=0), where the merged guard says ON and refuses. It did **not** show the guard saying OFF while the bridge has IPv6: the false OFF was observed in experiment A (E2) on a veth that was re-enabled by hand, and E4 shows new interfaces inherit `default`. The combination (false OFF, then a Docker-made bridge with IPv6 on) was never run, so it is **INFERRED**, not observed. Specification §4.1's IPv4-only rules would leave that path open if it exists.

### 3.3 Not known

- What Docker itself sets on the bridge and in the container for an IPv4-only network on an IPv6-enabled host, on any supported Engine version. Not tested (no Docker daemon used).
- A kernel with IPv6 built as a module that is not loaded (`/proc/sys/net/ipv6` absent but loadable later). Not tested; Ubuntu builds it in.
- The `FORWARD` path: a sandbox with `NET_RAW` crafting IPv6 frames for a routed destination when the host forwards IPv6. Not tested.
- Another kernel, the `legacy` iptables variant, Docker's `nftables` firewall backend.

## 4. Q34

None of the four is ruled in any project record read for this register. The guards are inert: a test pins that nothing in `core/` imports the module, so none of this changes product behavior today.

### Q34-1. Error family

| | |
|---|---|
| Existing behavior | Guard errors derive from `SandboxNetworkGuardError(RuntimeError)`. `DockerBackendError` is defined in `docker_backend.py`; the leaf module does not import it, to avoid a cycle. Specification §8 says "a defined error (`DockerBackendError` family)". No production code catches `DockerBackendError` by name (VERIFIED by search of `core/`) |
| Defect or interpretation | Interpretation |
| Security consequence | None on its own: both refuse. Risk: a future caller that handles only `DockerBackendError` misses a guard refusal |
| Proposed resolution | Translate at the B11 wiring boundary: catch `SandboxNetworkGuardError`, raise `DockerBackendError(...) from exc`, keeping the reason in the message and the cause. Do not describe the guard errors as `DockerBackendError` before that |
| Code / spec change | B11 code and one test. No specification change |
| Needed before | B11 |

### Q34-2. `/proc/sys/net` absent

| | |
|---|---|
| Existing behavior | An absent `/proc/sys/net/ipv6` means OFF only if `/proc/sys/net` exists. Otherwise the result is UNKNOWN and creation is refused |
| Defect or interpretation | A narrowing of §9's wording, in the refusing direction. Already implemented and tested (the mutation "reads as OFF" is caught) |
| Security consequence | None adverse. An unusual environment (masked or missing `/proc`) is refused |
| Proposed resolution | Accept as implemented and write the condition into §9 |
| Code / spec change | No code. One sentence in §9 (owner approval) |
| Needed before | B11 |

### Q34-3. Is the IPv6 detection correct?

| | |
|---|---|
| Existing behavior | §9 as above: `all` = 1 and `default` = 1 read in the controller's namespace |
| Defect or interpretation | **Defect in the specified rule as evidence of "IPv6 is off"** (DOCUMENTED and OBSERVED, E2 and E5). The implementation matches the specification. Reading both values is not sufficient proof |
| Security consequence | The guard's weakness is DOCUMENTED and OBSERVED (E2, E5). The reach through a sandbox bridge is OBSERVED only where IPv6 is enabled on the bridge (experiment B, hand-made bridge, guard not involved). That a false OFF and an IPv6-enabled Docker bridge can occur together is INFERRED; whether Docker leaves IPv6 enabled on the bridge of an IPv4-only network is UNKNOWN. If both hold, IPv4-only host rules leave host services on `[::]` reachable |
| Proposed resolution | **PROPOSED; the layers are not yet tested against Docker.** (1) Keep the current host reading as a **precheck** that refuses obvious IPv6 hosts, and never cite it as proof. (2) Where IPv6 is present on the host (`/proc/sys/net/ipv6` exists), provision `ip6tables` `DROP` rules on the sandbox-bridge prefix for `INPUT` (observed to work on a hand-made bridge) and `FORWARD` (INFERRED, to be tested). On a host where IPv6 is absent the rules are not required; where IPv6 is present and the rules cannot be installed, provisioning fails and the controller refuses. (3) After the network is created, read the facts that belong to that bridge from the host namespace: `EnableIPv6=false` from the daemon, and `conf/<bridge>/disable_ipv6` = 1 (readable without privilege; **INFERRED** to stop the host's IPv6 stack from handling frames that arrive on that bridge). Do not rely on an address check inside the sandbox: a sandbox with `NET_RAW` can send IPv6 frames from an interface that has no IPv6 address, and the canary is a separate container, so its namespace says nothing about the workload's (E5). (4) Option to test in B10: Docker's per-container `--sysctl net.ipv6.conf.all.disable_ipv6=1` (API only), as an extra layer inside the sandbox. (5) State a minimum Engine version for T-FW and check it at start-up (the 29.8.0 in CI is the A9 pin, not an established T-FW minimum) |
| Why not "require every `conf/*` = 1" | It catches E2 but not another namespace (E5) and not an interface changed after the check |
| Residual risk | The controller cannot list host firewall rules (F13) and no canary can exercise an `ip6tables` rule on a host where IPv6 is off, so a flushed `ip6tables` rule would go undetected by the controller; layer 3 is the only continuously checkable layer. Behavior of `ip6tables` on a host that boots with `ipv6.disable=1` (the only host with evidence here) was not tested: it may fail or do nothing |
| Code / spec change | **A §9 amendment is needed** (and §4.1/B10 for layer 2, TC-08 or a new false-negative case for layer 3). The guard code can stay as the precheck. Whether this is the same as the earlier proposal "AMEND-IPV6-1" cannot be checked: its text is not in the repository, only its title |
| Needed before | B10 (if layer 2 is accepted: the provisioning script installs it, and its behavior on a host without IPv6 is defined), B11 (layer 3), B12 (canary). B14 stays the only way to **support** an IPv6-enabled host |

### Q34-4. The limiter counts reservations, not networks

| | |
|---|---|
| Existing behavior | A lock-protected counter in one process, starting at 0. Effective limit `min(29, probe)` |
| Defect or interpretation | Correct for what it claims; it does not implement INV-7 ("concurrent OCBrain sandbox networks") by itself |
| Security consequence | Over-admission breaks the INV-7 ceiling. Docker refuses only when its address pools run out, which may be above 29 if a deployment enlarges them. It is an availability matter, not an isolation one. **One related hazard is serious (INFERRED):** specification §10's start-up reaper removes labeled networks and containers "that no live handle owns". "Live handle" is per process, so with two processes one could delete the other's running sandboxes. B04 showed the same per-process assumption failing for `NamespaceBackend` addresses (finding B04-F1, PR #140) |
| Proposed resolution | (1) Either one process owns sandbox-network creation and reaping, or each network is labeled with an owner instance and one lock coordinates the **whole sequence** of count, reserve and create (a lock around the count alone lets two processes both read 28 and create 30). The lock is keyed on the Docker daemon's ID, because a file lock covers one host filesystem, not one daemon (another container or a remote `DOCKER_HOST` would bypass it). The owner instance holds a lease (a file lock the reaper can try); the reaper removes only networks whose owner's lease is free. A process-id check is not enough (id reuse, separate pid namespaces). (2) Count from the daemon (labeled networks) plus reservations in flight that have no network yet, per daemon, so a network is never counted twice. (3) Run the capacity probe at provisioning time (B10 `verify`) with a start-up recheck, because probing by creating networks uses the shared pool. (4) TC-13 against a real daemon |
| Code / spec change | B11 design; a §9/§10 sentence on ownership across processes (owner approval) |
| Needed before | B11 (design), B13 (evidence) |

## 5. Obligations before INV-7 (or "guards enforced") can be claimed

| Obligation | Proposed disposition |
|---|---|
| An interrupt between taking the lock and entering `try` can leak a slot (refusing direction) | Accept, **if** Q34-4's daemon-derived count is adopted (the next reconciliation heals it). Otherwise fix in B11 |
| A log handler that raises during refusal replaces the guard error with the logging error | Accept; B11's boundary translates any exception into `DockerBackendError` |
| Release only after removal is confirmed | B11 must implement it; prove with TC-09 and TC-10 |
| Synchronous procfs reads and the probe called from async code | B11 wraps the read-only calls in `asyncio.to_thread` |
| Cancelling an `await` does not stop its thread | Call `reserve()` directly, never through `to_thread`: a cancelled caller would leak the slot it never received. Treat a cancelled `docker network create` as an uncertain outcome: confirm or remove before releasing |
| The inertness test (`test_nothing_in_the_repository_imports_the_guard_module_yet`) | B11 replaces it with wiring tests in the same change |
| Logging only, no event record | B11 to say whether refusals are emitted as events (Law 2) |

## 6. Limits of this register

Nothing here was run against a Docker daemon or a provisioned host. The experiments are one kernel under emulation, each step once per boot. No guard is wired into the product, so INV-7 and INV-8 are **not** enforced today.

## Appendix A. Experiment scripts

Run method: `linux-image-6.8.0-155-generic` and `linux-modules-6.8.0-155-generic` extracted with `dpkg -x`; an initramfs built from the host's `python3.12` with its standard library, `ip`, `ip6tables`, their libraries, a static busybox, and the needed `.ko` files; `qemu-system-x86_64 -m 1024 -smp 2 -kernel … -initrd … -append "console=ttyS0 panic=-1" -nic none -no-reboot`. The guest init mounts `proc`, `sysfs` and `devtmpfs`, loads `veth` (experiment A) or runs `depmod` and `modprobe` for `bridge veth nf_tables nft_compat xt_tcpudp` (experiment B), runs the script and powers off.

### A.1 Experiment A (`exp.py`)

The full script is in [`sandbox-b03-evidence-ipv6-probe.py.txt`](sandbox-b03-evidence-ipv6-probe.py.txt).

### A.2 Experiment B (`exp2.py`)

The full script is in [`sandbox-b03-evidence-ip6tables-probe.py.txt`](sandbox-b03-evidence-ip6tables-probe.py.txt).
