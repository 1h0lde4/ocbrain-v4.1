# Decision record: sandbox network isolation (DG-1, DG-2, Q34)

**Status: owner-delegated confirmation, recorded 2026-12-16.** It records decisions; it changes no code. The packet it answers ([decision packet](sandbox-network-isolation-decision-packet.md), merged in PR #147) stays as the dated snapshot it was. Where the packet's state table is out of date, §4 here corrects it.

Status words follow `PROJECT_INSTRUCTIONS.md` §0.3: **ACCEPTED** is not **IMPLEMENTED** and not **VERIFIED**. Nothing in this record verifies a mechanism.

## 1. Authority

| Source | Content |
|---|---|
| Owner instruction, 2026-12-16 09:19 UTC (verbatim) | "review DG-1/DG-2 and if nothing is wrong confirm it, do the same with Q34 proposals. afterwards, start B10" |
| DG-1 (earlier) | Owner selected T-FW, DG-1(a), on 2026-12-05. Recorded in the integration report (`handoff/pr86-stack-integration-20261208`, rev 15, §12.14, R64 and R65); never written into the specification |
| DG-2 (earlier) | Owner ruling, 2026-12-11: no time-limited advertised-but-unproven exception; if F6 reproduces prefer remediation, else withdraw `NETWORK_ALLOWLIST` and reconcile DEBT-023. B04 reproduced F6 |

The instruction makes the confirmation conditional on a review finding nothing wrong. The two gate choices were already the owner's; what this record executes is the confirmation. The owner can reopen any row below.

## 2. Review: what was checked, on 2026-12-16

All VERIFIED by a command run during this review, on `main` at `41cf1f3` and on the base `sandbox-network-isolation/b01-base` at `b63c718`.

| Packet or register claim | Check | Result |
|---|---|---|
| Sandbox files, master specification and `tests/core/sandbox` unchanged on `main` since the packet's check (`18db156`) | `git diff --stat 18db156 origin/main` on those paths | Empty |
| `main`'s `NamespaceBackend` does not advertise `NETWORK_ALLOWLIST` and passes `env=request.env or None` | Read `namespace_backend.py` on `main` (`_CAPS` at line 100, `env=` at line 245) | Holds. Specification §12 ("advertises the capability on `main`") is wrong for `main` |
| Nothing outside tests instantiates `NamespaceBackend`; `check_admission` has no non-test caller | `git grep` over `core/` on `main` | Holds: only the definition and a docstring mention |
| `main`'s `KNOWN_ISSUES.md` records DEBT-023 resolved by commits that are not on `main` | `git merge-base --is-ancestor` for `1b61b69` and `1cc2afa` against `origin/main` | Holds: neither is an ancestor; line 34 cites `1b61b69` |
| The proxy dials any resolved address on any port | `_net_proxy.py` lines 145 and 157: `socket.create_connection((host, port), ...)`, filtered by host name only | Holds |
| Q34-1: guard errors are not `DockerBackendError`; nothing catches that name | `git grep "except.*DockerBackendError" -- core` | No match. Holds |
| Q34-2: an absent `ipv6` directory means off only if `/proc/sys/net` is readable | `_sandbox_network.py` lines 470 to 484 | Holds |
| The guard module is imported by nothing | `git grep _sandbox_network -- core` | Only its own file; the other hit is `docker_backend.py`'s unrelated `_ensure_sandbox_network` |
| The CI Docker pin quoted in D8 | `.github/workflows/ci.yml` line 111 | "Docker Engine 29.8.0 or later", with a note that the hosted image ships 29.4.2. Holds |
| Q34-3 weakness of the §9 rule | Register §3 (E2, E5) and the kernel documentation it cites | Recorded as DOCUMENTED and OBSERVED. Not re-run here |
| Q34-4 reaper hazard | Specification §10 text ("that no live handle owns") | Holds as an inference from the text |

**Findings against the packet:** none that changes a recommendation. Two stale statements, corrected in §4. One packet recommendation is narrower than "confirm" and is kept so: D3 accepts the direction of Q34-3, not its layers.

## 3. Decisions

| ID | Decision | Status | Evidence | Reopen condition |
|---|---|---|---|---|
| DR-1 | **DG-1(a): T-FW** is the mechanism. B10 to B13, B21 and B22 follow the specification's §4, §7 and §10 | ACCEPTED. Not IMPLEMENTED, not VERIFIED: no run on a provisioned host exists | Owner selection 2026-12-05, confirmed on this review. Packet §2 | A defect found by B10 to B13 in the T-FW rules; the owner asks for the Unix-socket relay (redesign study §5 O3; **not evaluated**, see §5) or H2 |
| DR-2 | **DG-2(a): remediate `NamespaceBackend`** through B30. B30's scope is: a host rule keyed on the veth prefix; addressing unique across processes (B04-F1); the environment fix (B04-F2); IPv6 in scope. (b) withdraw and (c) exception are not chosen | ACCEPTED. B30 not started | Owner ruling 2026-12-11; B04 (PR #140, reconciliation §23, §23.9) | B30's remediation cannot be made to pass; or the owner reverses the 2026-12-11 ruling |
| DR-3 | **Q34-1.** Translate guard errors at the B11 wiring boundary: catch `SandboxNetworkGuardError`, raise `DockerBackendError(...) from exc`, keep the reason. Until then the guard errors are not described as `DockerBackendError` | ACCEPTED. Needed before B11 | Review rows above; register §4 | A caller that must see the guard error type |
| DR-4 | **Q34-2.** Accept the implemented behavior (absent `ipv6` directory is off only if `/proc/sys/net` is readable) and write it into §9 | ACCEPTED. §9 amended (§6 here) | `_sandbox_network.py` 470 to 484; mutation "reads as OFF" caught | None |
| DR-5 | **Q34-3.** §9's host reading is a **precheck, not proof** that IPv6 is off. The layers in register §4 (ip6tables `DROP` where the host has IPv6; the created bridge's own `disable_ipv6` and the network's `EnableIPv6`; an optional per-container sysctl; a minimum Engine version) are **PROPOSED**, to be settled and tested in B10 (layer 2), B11 (layer 3) and B12. B14 stays the only way to support an IPv6 host | ACCEPTED as direction only. The layers are not accepted as built or tested | Register §3 and §4 | Docker shows a different bridge IPv6 default than inferred; a layer fails its test |
| DR-6 | **Q34-4.** The limiter and the reaper must be correct across processes: one owner process, or owner labels with one lock keyed on the Docker daemon's ID that covers count, reserve and create, and a lease the reaper can test; the count comes from the daemon; TC-13 runs on a real daemon | ACCEPTED as a B11 design requirement. Not designed | Register §4, §5 | B11 finds the design cannot be made race-free |

Register §5's obligations stay as the register states them. They are conditions for claiming INV-7, not part of this record's decisions.

## 4. Corrections to the packet's state table

| Packet text | State on 2026-12-16 |
|---|---|
| D7, "Merge PR #141 and this packet's PR" | Both merged into `b01-base` on 2026-12-16 on the owner's instruction "Continue merging" (`3aee776`, `b63c718`) |
| §5, "PR #141 (B05): Open" | Merged |
| D1 to D4 | Decided here (§3) |
| D6 (does the session host count as OD-15's disposable VM) | Still open, and now narrower. The session host changed since B04: kernel `6.18.44-fc-v2641` (B04 ran on `v1607`), no Docker daemon, no IPv6 sysctl directory, iptables 1.8.10 nf_tables, uid 0 |
| D8 (start B10) | The owner's instruction starts it. What a host-level B10 run needs is in the B10 evidence (reconciliation §24) |

## 5. Still open (not decided here)

| Item | State |
|---|---|
| Proxy reach beyond the allowlist's intent | The host-side proxy dials whatever an allowlisted name resolves to (loopback, link-local, private ranges, any port). Both mechanisms share it. `_net_proxy.py` is outside the workstream's files (OD-7); touching it needs a fresh ruling, or the owner accepts and documents the risk |
| Unix-socket relay with `--network none` | Not evaluated. DR-1 confirms T-FW without it. B10 builds on T-FW and would be discarded if the owner later chooses the relay |
| B04-F1 and B04-F2 debt rows; DEBT-023 and CVE-2026-31431 records on `main` | Need a `KNOWN_ISSUES.md` PR from `main` (OD-7). The B04-F2 fix on `main` is a behavior change in product code and has not been made |
| `NamespaceBackend` jail, capabilities and seccomp completeness | NOT TESTED and not in B30's scope as decided in DR-2 |
| D6 | Owner's call (§4) |
| A host for the Docker-level B10 and B11 to B13 runs | Needs root, Docker at least 29.8.0, iptables, and permission to install firewall rules on it |

## 6. Specification amendments made with this record

Additive notes in `sandbox-network-isolation-master-specification.md`, each pointing here: the status line, §9 (Q34-2 and Q34-3), §10 (Q34-4), §12 (the `main` correction), §16 (DG-1 and DG-2 outcomes) and §20. No requirement was removed or weakened.
