# Owner decision packet: sandbox network isolation

**For the owner to decide. This document decides nothing, changes no code and edits no specification.** Written 2026-12-14. Evidence: [B03 evidence and Q34 register](sandbox-b03-evidence-and-q34-register.md); B04 in reconciliation §23 and §23.9 (they exist on PR #140's branch until it merges); B05 study and its §11 review addendum (PR #141). It does not modify the earlier decision pack (rev 2), which is not in the repository.

## 1. Decisions needed

| # | Decision | Recommendation |
|---|---|---|
| D1 | **DG-1:** confirm T-FW, or reopen | Confirm |
| D2 | **DG-2:** `NamespaceBackend`: remediate, or withdraw the capability | Remediate, per your 2026-12-11 ruling. Nothing calls this class today, but withdrawing the capability alone does not close the path (§3) |
| D3 | **Q34-3:** accept that §9's IPv6 rule is a precheck and not proof, and that a §9 amendment follows; the layers in register §4 are proposals to settle in B10's design, not yet tested against Docker | Accept the direction, not yet the layers |
| D4 | **Q34-1, Q34-2, Q34-4:** accept the proposed resolutions | Accept |
| D5 | PR #140's red check: add 8 `env-skip` entries to the CI manifest and update its pin tests (two files outside spec §15), or accept the red. Accepting the red is not a one-PR choice: the manifest rule treats any unlisted skip as red, so every later run on the base stays red at that step, which can hide a real failure | Authorize the enrolment |
| D6 | Does the session host used for B04 count as OD-15's "disposable Linux VM"? | Your call; facts in reconciliation §23.4 |
| D7 | Merge PR #141, PR #140 and this packet's PR | Each needs your explicit word |
| D8 | Start B10 (needs a disposable host with root, a Docker Engine at the version CI pins (29.8.0 or later) and iptables, and permission to install firewall rules on it) | After D1 and D3 |

## 2. D1 / DG-1: mechanism

**This was already answered.** You selected **T-FW, DG-1(a)**, on 2026-12-05 (recorded in the integration report on branch `handoff/pr86-stack-integration-20261208`, §12.14). It was never written into the specification, which still lists DG-1 as open. So the choice here is to confirm it (and authorize the spec edit) or reopen it.

| | T-FW | H2 (address-less bridge, proxy in a sidecar) | Hybrid: H2 plus a host `DROP` rule |
|---|---|---|---|
| Host privilege and daemon type | One-time provisioning with `CAP_NET_ADMIN`; the controller holds none. The host rules assume a local rootful daemon in the host's network namespace (INFERRED); rootless and remote daemons are not covered by any evidence | None for the topology; `NET_RAW` needs a second control | Same as T-FW |
| Complexity | Proxy on the host, static rules, canary | Second container and image, egress network, ICC on, bind-address selection | Both sets |
| Lifecycle and failure | Rules are host state and can be flushed or bypassed by renaming; the planned canary (B12, not built) is meant to catch this at the next create | Fail-closed in every window tried; about 2.2x per cycle; D10/D11 through the backend untested | Both |
| IPv4 | Closed by the `INPUT` rules with destination match (B3 study; not re-run in B05) | Removed for ordinary sockets | Both layers |
| IPv6 | Refused when detected; needs D3 | Unverified | Needs D3 |
| Proxy reach beyond the allowlist's intent | The host-side proxy dials whatever an allowlisted name resolves to, on any port (`_net_proxy.py` lines 145 and 157): host loopback, link-local such as the cloud metadata address, private ranges | The sidecar's egress is a second F6 (verified); no native fix found | As H2 unless the host rule covers it |
| `NET_RAW` attacker | Closed with `NET_RAW` present (B3 study F28; not re-run in B05) | **Not closed by addressing alone** at `rp_filter=0`. Dropping `NET_RAW` per container removed the raw-socket path once (EPERM, B05-F9); completeness and portability are UNVERIFIED (P3); DEBT-041 is the same hardening item | Expected closed; untested |
| Capacity | 29 per-sandbox networks | Not measured for the evaluated shape | Not measured |
| Engine | Minimum for T-FW not established (CI pins 29.8.0 for the A9 check, which is a different requirement) | Needs 28.0.0 or later (`isolated` mode) | As H2 |
| Evidence | Several experiments, one host family; no provisioned-host tests yet | One host, one engine, CLI level, each once | None; no hybrid is specified anywhere |

**What has changed since 2026-12-05.** Your answer was given against three measured H2 gaps (`NET_RAW` reach, sidecar egress, no established second control) and a T-FW result that B05 did not re-run.

- The sidecar egress gap no longer separates the two: the host-side proxy that T-FW keeps has the same property and reaches further (B05 review C-3). The other two gaps stand.
- On an IPv6 kernel the B03 guard can report OFF while IPv6 works, and IPv4-only rules leave that path open. This affects T-FW's rules; D3 addresses it.

My reading is that neither reverses the choice. T-FW's destination-keyed rules close the `NET_RAW` path with `NET_RAW` present, while H2 needs a second control (`--cap-drop NET_RAW`, which also closes DEBT-041) whose completeness is unverified. H2 plus that drop is the strongest alternative and is untested.

**A mechanism that was never evaluated.** The redesign study (§5, option O3) and the B3 study (line 115) record a relay over a mounted Unix socket with `--network none`: no IP network, so (by the studies' reasoning, DOCUMENTED not tested) no F6, no IPv6, no `NET_RAW` reach, no 29-network ceiling and no host firewall. It needs a relay inside the sandbox image and a change to the TCP-only `_net_proxy.py`, which is outside this workstream's files. It was not among the options of your 2026-12-05 answer. I have not prototyped it. If you want to reopen DG-1, this is the candidate to evaluate before B10.

**Recommendation: keep T-FW.** Residual risks: it depends on privileged provisioning; rules can be removed between canaries; `legacy` iptables and Docker's `nftables` backend are untested; nothing has run on a provisioned host (B10 to B13 are that evidence); and the proxy can be led to addresses beyond the allowlist's intent. That last point needs its own decision whichever mechanism you pick, because `_net_proxy.py` is outside this workstream's files.

## 3. D2 / DG-2: `NamespaceBackend`

**Which code this governs.** B04 tested the implementation at the B01 base (pinned by your OD-14), not `main`'s. `main`'s `NamespaceBackend` denies all network and does not advertise `NETWORK_ALLOWLIST`, so the decision acts on the stack lineage and on what later reaches `main`. A search finds nothing on either tree that instantiates the class outside tests.

**What B04 found.** A sandbox created with `allowed_hosts` reaches TCP and UDP services the host binds to `0.0.0.0` (F6 reproduces). It does not reach a sibling's proxy within one process. Two processes allocate the same subnet; through the backend, the second sandbox's own network then fails (B04-F1). The direction that the duplicate route does not break was not tested through the backend, and a plumbing replica suggests the first sandbox can reach a listener meant for the second one's proxy (reconciliation §23.9), so B04-F1 is a candidate cross-sandbox reach, not only an availability failure. B04's verdict covers IPv4 only. The sandbox environment starts as a copy of the host process's environment (B04-F2).

**B04-F2 also applies to `main`, whatever you decide here.** `main` passes `env=request.env or None`, so a request that sets no environment (the default) inherits the host's. Checked 2026-12-14 on `main` at `c94a4f5` (the sandbox files are unchanged on `main` at `18db156`, 2026-12-15) with a sentinel variable: visible with an empty `env`, absent when `env` was given. Any secret in the host environment would be readable by sandboxed code. No current caller exists, so nothing is exposed today; it should be fixed before there is one.

| Option | What it takes | Consequence |
|---|---|---|
| (a) Remediate (B30) | A host-side rule or equivalent on the sandbox veths, unique addressing across processes (a veth rule alone would not stop B04-F1, since the shared gateway address is local on both veths), the environment fix, and IPv6 in scope | Keeps the feature. The fix is untested. Network isolation is all it would establish: the filesystem jail, process capabilities and seccomp completeness have not been reviewed |
| (b) Withdraw `NETWORK_ALLOWLIST`, reopen DEBT-023 | Remove the capability, and also make `create()` refuse a non-empty `allowed_hosts`: admission already rejects a request without the capability, but `check_admission` has no non-test caller, and `create()` builds the proxied network whatever `_CAPS` says. Re-examine the xfail markers: after a withdrawal the case that asserts the capability fails hard while the others stay marked | Removes a feature with no current caller. Withdrawing the claim alone leaves the path open to any direct caller |
| (c) Time-limited exception | Nothing | Excluded by your 2026-12-11 ruling unless you reopen it |

Your ruling was: no time-limited advertised-but-unproven exception; if F6 reproduces prefer remediation, else withdraw. F6 reproduced. Please confirm (a), or choose (b) knowing nothing calls this class today and that (b) has to change `create()`, not only the capability set.

**Documentation that is wrong on `main`, whatever you choose** (needs a `KNOWN_ISSUES.md` change from `main`, outside this workstream's files): it records DEBT-023 as resolved and the CVE-2026-31431 mitigation as applied, but neither commit is on `main`. §12 of the specification also says `main` advertises the capability.

## 4. D3 and D4: Q34

Full analysis (existing behavior, security consequence, code and spec changes): register §4 and §5.

| | Finding | Proposed | B10 | B11 | B14 |
|---|---|---|---|---|---|
| Q34-1 | Guard errors are not `DockerBackendError`. Interpretation, not a defect | Translate at the wiring boundary, keeping the cause | | needed | |
| Q34-2 | Absent `/proc/sys/net` already refuses | Accept; one sentence in §9 | | needed | |
| Q34-3 | **§9's rule is not proof IPv6 is off.** The guard's weakness is documented by the kernel and observed with the merged guard; the sandbox-bridge reach is observed only where IPv6 is enabled on a hand-made bridge, and their combination is inferred | Keep the reading as a precheck; where the host has IPv6, add `ip6tables` `DROP` on the bridge prefix; check the created bridge's own `disable_ipv6` and the network's `EnableIPv6`; set a minimum Engine. Untested against Docker. **§9 amendment needed** | needed | needed | B14 remains the way to support IPv6 hosts |
| Q34-4 | The limiter counts reservations in one process. A per-process start-up reaper could remove another process's live sandboxes (inferred from §10) | One owner process, or owner labels with one lock keyed on the daemon that covers count, reserve and create, and a lease the reaper can test; count from the daemon; TC-13 on a real daemon | | needed | |

Before INV-7 can be claimed, register §5's obligations (cancellation, release-after-confirmed-removal, threading, event emission) must be fixed or accepted by you.

## 5. State

| Item | State |
|---|---|
| PR #86 (B03) | Merged into `b01-base`. Guards are inert: **INV-7 and INV-8 are not enforced**. Ownership check NOT VERIFIED |
| PR #140 (B04) | Open. `tests` red only at the manifest step (D5) |
| PR #141 (B05) | Open. All checks green after the base was merged into its branch |
| DEBT-039, DEBT-040 | Open. C2 not earned. No capability claim is restored |
| B10 to B14, B21, B22, B30 | Not started |
