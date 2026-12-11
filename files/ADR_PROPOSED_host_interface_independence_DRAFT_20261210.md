# ADR-KERNEL-NN — Host-interface independence: depend on verified capabilities, not on one interface version (DRAFT)

**Status:** PROPOSED. Nothing here is ACCEPTED. Drafted locally on 2026-12-10 at the owner's request; no code is authorized, and the number NN is assigned only when the ADR is added to the repository (the highest on `main` today is ADR-KERNEL-10).
**Date:** Dec 2026.
**Origin:** the owner's statement of 2026-12-10, verbatim: "i prefer if ocbrain be independent of what cgroup version present and be able to handle either version or any future one (remember, ocbrain must be future proof)".
**Related:** LAW 1 (governance before capability), LAW 4 (determinism over magic), PROJECT_INSTRUCTIONS 14.1 and 14.4; the sandbox network-isolation specification (B04, DG-2, OD-15); DEBT-040; report rev 16 §10.6 and §12.18.

Evidence tags: `[FACT]` verified in this session on `main` `4fb2de714ebc` (2026-12-11) or on `b01-base` `e2266603cf21`; `[PROPOSED]` a decision awaiting the owner; `[INFER]` reasoning, not observation; `[UNVERIFIED]` my general knowledge, not checked here.

## 1. The requirement and proposed acceptance criteria

The owner's words are in **Origin**. Proposed criteria, so that "independent" and "future proof" can be tested:
- **AC1.** No resource-control capability is advertised unless a start-up self-test passes on the host in use.
- **AC2.** The detected interface and the self-test result are recorded in the event stream and in every sandbox evidence record.
- **AC3.** A host with an unknown or partly supported interface refuses admission, and the refusal names what was detected and what is missing.
- **AC4.** Each supported interface has its own implementation with its own equivalence tests.
- **AC5.** Supporting a new interface version touches one implementation module, the registry entry and its tests, and nothing else.

## 2. What the code does today `[FACT]` unless tagged

- `SandboxCapability.CGROUP_MEMORY` and `CGROUP_PIDS` exist in `core/sandbox/contracts.py`; `core/sandbox/admission.py` (lines 32 to 35) refuses a request when the backend does not support them.
- `NamespaceBackend` declares both capabilities **statically**, in the module-level `_CAPS` (`namespace_backend.py`, about lines 100 to 120). There is no self-test. It uses `/sys/fs/cgroup/memory` and `/sys/fs/cgroup/pids` as module constants (lines 93 and 94), writes `memory.limit_in_bytes`, `memory.swappiness`, `pids.max` and `cgroup.procs`, and reads `memory.failcnt` through `_read`, which returns a default of `"0"` when the file cannot be read (lines 140 to 144).
- No v2 file name (`memory.max`, `memory.events`, `cgroup.subtree_control`, `cgroup.controllers`) and no `cgroup2` appears under `core/` or `tests/` on `main` or on `b01-base`.
- The tests' skip gate is the same v1 condition (`/sys/fs/cgroup/memory` exists and is writable): `tests/core/sandbox/test_namespace_backend.py` on `main`, and `test_allowed_hosts.py` on the stack.
- `DockerBackend` exists on the stack, not on `main` (`main`'s `backends/` holds only `namespace_backend.py`, `stub_backend.py` and helpers). On `b01-base` it passes `--memory` and `--pids-limit` to Docker, contains no `/sys/fs/cgroup` path, and declares both capabilities.
- Host direction: systemd removed cgroup v1 in v258 (LWN, 2025-08-29, quoting the change; `[FACT]` as reported by a secondary source); Docker Engine 29 deprecates v1 and "will continue to be supported until May 2029" (Docker documentation, read 2026-12-09); Kubernetes KEP-5573 targets 1.35 for deprecating v1 with removal "no earlier than 1.38", building on the maintenance mode of KEP-4569 (read 2026-12-10; the KEP was BETA and Implementable then, and I did not confirm that it shipped as targeted).
- `[INFER]` On a cgroup v2-only host `NamespaceBackend` would still advertise both capabilities while the directories it uses do not exist, so the failure would surface at the first write, after admission has passed. I have not run it.

## 3. Decision `[PROPOSED]`

1. **R1. Capabilities are earned.** A backend advertises a resource-control capability only after a self-test passes on this host: create a control group, apply a limit, read it back, join a process, observe the effect where practical, remove it. If the test fails, the capability is not advertised and the existing admission gate refuses.
2. **R2. Detect by observation.** Detection looks at the file system type and at which controllers are usable. It never uses a distribution name or a kernel or systemd version string.
3. **R3. One module per interface.** Each host interface version has its own implementation behind a small explicit interface; it owns its file names and semantics. Selection is an explicit, ordered, logged registry; no implementation is guessed for a layout nobody has seen.
4. **R4. Unknown fails closed.** An unknown or partly supported host produces a refusal and an event, never a best-effort run.
5. **R5. "Future version" means a cheap extension point, not speculative code.** Support for a new version is added when that version exists to be tested, with its own equivalence tests (14.4).
6. **R6. Evidence names the interface.** The detected interface and the self-test result are part of every sandbox evidence record.

Scope: sandbox resource control first. The same pattern fits the iptables legacy versus nf_tables question and the IPv6 guard in the network-isolation work; each would be its own packet.

## 4. Design sketch `[PROPOSED]` (names illustrative; v2 details `[UNVERIFIED]`)

- A protocol, say `ResourceControl`: `detect()`, `self_test()`, `create(request)`, `apply_limits(handle, policy)`, `add_process(handle, pid)`, `oom_observed(handle)`, `remove(handle)`.
- **`CgroupV1Control`:** the present code moved behind the protocol with no behavior change.
- **`CgroupV2Control`:** a delegated parent cgroup that the process may write; controllers enabled through the parent's `cgroup.subtree_control`; a leaf cgroup per sandbox (v2's no-internal-process rule); `memory.max`, `memory.swap.max` set to 0 (the closest analogue of swappiness 0, not identical), `pids.max`, `cgroup.procs`; OOM observed through the `oom_kill` counter of `memory.events`. This is not `memory.failcnt`: that counter counts limit hits and `oom_kill` counts kills, so the two must be shown equivalent by test, not by renaming.
- Registry order: v2 first, v1 second (the direction of hosts); the first implementation whose self-test passes is used; none passing means no capability.
- Without a writable delegated subtree, v2's self-test fails and the host is refused.

## 5. Alternatives considered

| Alternative | Assessment |
|---|---|
| A. Status quo: v1 hard-coded, tests skip | No cost; the backend cannot run on current hosts and has no hosted coverage |
| B. v2 only | Simplest, but contradicts the owner's stated preference and leaves v1 hosts unserved while Docker still supports v1 |
| C. This proposal | Costs a protocol, two implementations and a matrix of hosts to test on |
| D. Delegate limits to another component (Docker, as `DockerBackend` already does, or systemd scopes) | Sidesteps the hierarchy; systemd scopes would tie the backend to systemd |
| E. Withdraw `NamespaceBackend` (DG-2 outcome b) | Removes the problem for this backend only; the principle still governs later backends |

## 6. Test plan `[PROPOSED]`

Unit tests over an injected root (the constructor already takes a root for the pids hierarchy) for both implementations, including self-test failures (missing directory, read-only, missing controller) that must leave the capability unadvertised; a selection-order test; an admission-refusal test. Live tests: a v1 host (local evidence, as in the B04 runbook) and a v2 host; the hosted runner is v2 `[INFER]` from the skipped tests, so it would give `NamespaceBackend` its first hosted coverage. Equivalence tests: a memory limit is enforced and the kill is observed; a process burst is capped by the pids limit; cleanup leaves nothing behind. Failure injection: a control directory removed mid-run.

## 7. Compatibility, migration, rollback

Nothing changes until the implementation is authorized. Moving the v1 code behind the protocol is behavior-preserving and verified by the existing `NamespaceBackend` tests on a v1 host; rollback is a revert. Sequencing as proposed in report rev 16: B04 as written first, then DG-2, then this work if DG-2 chooses remediation.

## 8. Non-goals

No change in B04 or in the eight-step integration; no new backend; no support for layouts nobody has tested; no change to `DockerBackend`; no iptables or IPv6 work (the pattern is cited, not applied here).

## 9. Decisions awaited from the owner (all OPEN)

| ID | Question | Proposed answer |
|---|---|---|
| D-1 | Adopt the principle as an ADR (project-wide), as an OD in the sandbox specification, or not at all? | An ADR, because it governs more than one packet |
| D-2 | Scope: sandbox host interfaces only, or every host-facing interface? | Sandbox first; extend by separate decision |
| D-3 | Sequencing | After B04 and DG-2 |
| D-4 | Does R6 apply to B04's evidence? | No; B04's runbook already records the cgroup file system type and mounts |

**ADR_INDEX.md entry, draft:** `| ADR-KERNEL-NN | Host-interface independence -- sandbox resource control depends on a verified capability (start-up self-test, detection by observation, one module per host interface, fail closed on an unknown host) and not on one cgroup version | **Proposed** (Dec 2026; owner statement of 2026-12-10; no decision recorded) |`
