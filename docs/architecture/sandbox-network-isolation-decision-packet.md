# Owner decision packet: sandbox network isolation

**For the owner to decide. This document decides nothing, changes no code and edits no specification.** Written 2026-12-14. Evidence: [B03 evidence and Q34 register](sandbox-b03-evidence-and-q34-register.md); B04 in reconciliation §23 (PR #140); B05 study and its §11 review addendum (PR #141). It does not modify the earlier decision pack (rev 2), which is not in the repository.

## 1. Decisions needed

| # | Decision | Recommendation |
|---|---|---|
| D1 | **DG-1:** confirm T-FW, or reopen | Confirm |
| D2 | **DG-2:** `NamespaceBackend`: remediate, or withdraw the capability | Remediate, per your 2026-12-11 ruling. Note that nothing calls this class today, so withdrawing is cheap |
| D3 | **Q34-3:** amend §9, and add `ip6tables` `DROP` rules to the provisioning script (B10) | Accept |
| D4 | **Q34-1, Q34-2, Q34-4:** accept the proposed resolutions | Accept |
| D5 | PR #140's red check: add 8 `env-skip` entries to the CI manifest and update its pin tests (two files outside spec §15), or accept the red | Authorize |
| D6 | Does the session host used for B04 count as OD-15's "disposable Linux VM"? | Your call; facts in reconciliation §23.4 |
| D7 | Merge PR #141, PR #140 and this packet's PR | Each needs your explicit word |
| D8 | Start B10 (needs a disposable host with root, Docker 29.8.0 or later and iptables, and permission to install firewall rules on it) | After D1 and D3 |

## 2. D1 / DG-1: mechanism

**This was already answered.** You selected **T-FW, DG-1(a)**, on 2026-12-05 (recorded in the integration report on branch `handoff/pr86-stack-integration-20261208`, §12.14). It was never written into the specification, which still lists DG-1 as open. So the choice here is to confirm it (and authorize the spec edit) or reopen it.

| | T-FW | H2 (address-less bridge, proxy in a sidecar) | Hybrid: H2 plus a host `DROP` rule |
|---|---|---|---|
| Host privilege | One-time provisioning with `CAP_NET_ADMIN`; the controller holds none | None for the topology; `NET_RAW` needs a second control | Same as T-FW |
| Complexity | Proxy on the host, static rules, canary | Second container and image, egress network, ICC on, bind-address selection | Both sets |
| Lifecycle and failure | Rules are host state and can be flushed or bypassed by renaming; the planned canary (B12, not built) is meant to catch this at the next create | Fail-closed in every window tried; about 2.2x per cycle; D10/D11 through the backend untested | Both |
| IPv4 | Closed by the `INPUT` rules with destination match (B3 study; not re-run in B05) | Removed for ordinary sockets | Both layers |
| IPv6 | Refused when detected; needs D3 | Unverified | Needs D3 |
| Proxy reach to host services | The host-side proxy can dial any host-local address, loopback included, if an allowlisted name resolves there | The sidecar's egress is a second F6 (verified), but it cannot reach host loopback; no native fix found | As H2 unless the host rule covers it |
| `NET_RAW` attacker | Closed with `NET_RAW` present (B3 study) | **Not closed by addressing alone** at `rp_filter=0` | Expected closed; untested |
| Capacity | 29 per-sandbox networks | Not measured for the evaluated shape | Not measured |
| Engine | CI already needs 29.8.0 or later | Needs 28.0.0 or later | As H2 |
| Evidence | Several experiments, one host family; no provisioned-host tests yet | One host, one engine, CLI level, each once | None; no hybrid is specified anywhere |

**What has changed since 2026-12-05.** Your answer was given against three measured H2 gaps (`NET_RAW` reach, sidecar egress, no established second control) and a T-FW result that B05 did not re-run.

- The sidecar egress gap no longer separates the two: the host-side proxy that T-FW keeps has the same property and reaches further (B05 review C-3). The other two gaps stand.
- On an IPv6 kernel the B03 guard can report OFF while IPv6 works, and IPv4-only rules leave that path open. This affects T-FW's rules; D3 addresses it.

My reading is that neither reverses the choice, because the `NET_RAW` result is the one that matters most.

**Recommendation: keep T-FW.** Residual risks: it depends on privileged provisioning; rules can be removed between canaries; `legacy` iptables and Docker's `nftables` backend are untested; nothing has run on a provisioned host (B10 to B13 are that evidence); and the proxy can be led to host-local services if an allowlisted name resolves to one. That last point needs its own decision whichever mechanism you pick, because `_net_proxy.py` is outside this workstream's files.

## 3. D2 / DG-2: `NamespaceBackend`

**Which code this governs.** B04 tested the implementation at the B01 base (pinned by your OD-14), not `main`'s. `main`'s `NamespaceBackend` denies all network and does not advertise `NETWORK_ALLOWLIST`, so the decision acts on the stack lineage and on what later reaches `main`. A search finds nothing on either tree that instantiates the class outside tests.

**What B04 found.** A sandbox created with `allowed_hosts` reaches TCP and UDP services the host binds to `0.0.0.0` (F6 reproduces). It does not reach a sibling's proxy within one process. Two processes allocate the same subnet, and the second sandbox's network then fails (B04-F1). The sandbox environment starts as a copy of the host process's environment (B04-F2).

**B04-F2 also applies to `main`, whatever you decide here.** `main` passes `env=request.env or None`, so a request that sets no environment (the default) inherits the host's. Checked 2026-12-14 on `main` at `c94a4f5` with a sentinel variable: visible with an empty `env`, absent when `env` was given. Any secret in the host environment would be readable by sandboxed code. No current caller exists, so nothing is exposed today; it should be fixed before there is one.

| Option | What it takes | Consequence |
|---|---|---|
| (a) Remediate (B30) | A host-side rule or equivalent on the sandbox veths, plus a decision on whether B04-F1 and B04-F2 are in scope | Keeps the feature. The fix is untested. Network isolation is all it would establish: the filesystem jail, process capabilities and seccomp completeness have not been reviewed |
| (b) Withdraw `NETWORK_ALLOWLIST`, reopen DEBT-023 | Small change to capability and admission | Removes a feature with no current caller |
| (c) Time-limited exception | Nothing | Excluded by your 2026-12-11 ruling unless you reopen it |

Your ruling was: no time-limited advertised-but-unproven exception; if F6 reproduces prefer remediation, else withdraw. F6 reproduced. Please confirm (a), or choose (b) knowing nothing calls this class today.

**Documentation that is wrong on `main`, whatever you choose** (needs a `KNOWN_ISSUES.md` change from `main`, outside this workstream's files): it records DEBT-023 as resolved and the CVE-2026-31431 mitigation as applied, but neither commit is on `main`. §12 of the specification also says `main` advertises the capability.

## 4. D3 and D4: Q34

Full analysis (existing behavior, security consequence, code and spec changes): register §4 and §5.

| | Finding | Proposed | B10 | B11 | B14 |
|---|---|---|---|---|---|
| Q34-1 | Guard errors are not `DockerBackendError`. Interpretation, not a defect | Translate at the wiring boundary, keeping the cause | | needed | |
| Q34-2 | Absent `/proc/sys/net` already refuses | Accept; one sentence in §9 | | needed | |
| Q34-3 | **§9's rule is not proof IPv6 is off.** Documented by the kernel and observed with the merged guard | Keep the reading as a precheck; add `ip6tables` `DROP` on the bridge prefix; verify the created bridge and the sandbox; set a minimum Engine. **§9 amendment needed** | needed | needed | B14 remains the way to support IPv6 hosts |
| Q34-4 | The limiter counts reservations in one process. A per-process start-up reaper could remove another process's live sandboxes (inferred from §10) | One owner process or a host-wide lock with owner labels; count from the daemon; TC-13 on a real daemon | | needed | |

Before INV-7 can be claimed, register §5's obligations (cancellation, release-after-confirmed-removal, threading, event emission) must be fixed or accepted by you.

## 5. State

| Item | State |
|---|---|
| PR #86 (B03) | Merged into `b01-base`. Guards are inert: **INV-7 and INV-8 are not enforced**. Ownership check NOT VERIFIED |
| PR #140 (B04) | Open. `tests` red only at the manifest step (D5) |
| PR #141 (B05) | Open. All checks green after the base was merged into its branch |
| DEBT-039, DEBT-040 | Open. C2 not earned. No capability claim is restored |
| B10 to B14, B21, B22, B30 | Not started |
