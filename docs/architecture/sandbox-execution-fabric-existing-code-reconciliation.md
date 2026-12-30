# Sandbox / Execution Fabric — Existing-Code Reconciliation

**Status:** Reconciliation complete. Ready to inform a revised kickoff prompt (report §15) for Phase 1 implementation.
**Date:** September 11, 2026
**Scope:** Read/reconcile pass triggered by `docs/research/sandbox-execution-fabric/deep-research-report.md` (external deep-research report on sandbox/execution-fabric design; fact-checked and corrected for 5 errors prior to this pass — see §1). Corresponds to the report's own §3 ("l'état de l'hôte/du dépôt") existing-code check, performed here against the live repository rather than deferred into Phase 1 implementation.
**Method:** Fresh read of `main` (this branch's base). Documentation-first per `PROJECT_INSTRUCTIONS.md` §18.4.1: `CURRENT_STATE.md`, `KNOWN_ISSUES.md`, `IMPLEMENTATION_ROADMAP.md` checked for sandbox/execution/watchdog/validationgate mentions before touching source. Targeted full reads (not class-name grep alone) of `core/runtime/`, `core/capabilities/`, `core/cognitive/learning.py`, `core/skills/skill_interface.py`, `modules/system_ctrl/module.py`, `modules/coding/module.py`, `core/events/event_stream.py`, `core/workers/`. No runtime code touched — this is a design/reconciliation pass only, per the Architecture Freeze Principle.

---

## 1. Corrections applied to the source report

Five factual errors, checked against primary sources and corrected in place in `docs/research/sandbox-execution-fabric/deep-research-report.md` (this same commit):

1. **nsjail license:** MIT → Apache-2.0 (narrative mention and comparison-table row both fixed).
2. **nsjail "dernier commit 2021" / reduced-maintenance claim:** unsupported — the repo shows discussion activity into 2025–2026 — removed and replaced.
3. **Firecracker device count:** "5 devices" is contested even within Firecracker's own materials (main site says 5, the repo's own FAQ says 6, having added `virtio-balloon`). Both mentions updated to reflect the discrepancy rather than assert a single stale number.
4. **OpenHands/Sysbox row:** corrected a license conflation — OpenHands itself is open-source; the proprietary tier is Sysbox Enterprise Edition, which is itself reportedly being discontinued as a standalone product in favor of the open Community Edition.
5. **Daytona:** removed an unexplained, unsupported "(mobile)" tag; added the independently-verified June 2026 closed-source transition, since the report's "Proprietary" table classification is correct but recent, and worth dating.

## 2. What already exists — inventory against the report's proposed contracts

Legend: **Extend** = build on top of this · **Reuse philosophy** = same approach, new implementation · **Publish through** = route new events here · **Collision risk** = no functional overlap but name is contested · **Greenfield** = nothing exists.

| Report proposes | Closest existing thing | Where | Verdict |
|---|---|---|---|
| `SandboxPolicy` / `RuntimeCapabilities` (timeout, memory, import restrictions) | `SkillExecutionConfig` — `mode` (default `"inline"`), `timeout_sec`, `memory_limit_mb`, `allowed_imports` | `core/skills/skill_interface.py:24` | **Extend.** Declared on skill metadata; confirmed by repo-wide grep to be read nowhere else — a real but currently inert rudiment, not a false lead. |
| Deny-by-default execution / admission | Action allowlist (`ACTION_HANDLERS`) + path jail (`SAFE_ROOT` / `_safe_path()`) | `modules/system_ctrl/module.py` | **Reuse philosophy, not code.** Same-process jail, not container/VM isolation — the report's own threat model already goes further. Has one documented, fixed vulnerability class (shell-injection, "A7 audit fix") worth reading before designing the new admission chain — same failure mode is easy to reintroduce. |
| `ExecutionEvent` | `EventStream` — the event-sourced backbone | `core/events/event_stream.py` | **Publish through.** Almost certainly what the report's own placeholder term "Event Backbone" (§3) was gesturing at without knowing the real name. No case found for a second, parallel event system. |
| `ExecutionRequest` / `ExecutionHandle` / `ExecutionResult` | `ExecutionContext`, `ExecutionRuntime`, `ExecutionOutcome`, `ExecutionBudget`, `ExecutionPolicy`, `ExecutionWatchdog` / `GraphExecutionWatchdog`, `ExecutionGraph`, `ExecutionNode`, `ExecutionRegistry` | `core/runtime/*.py` | **Collision risk — no functional overlap.** This family invokes in-process `Worker` objects for workflow orchestration (`ExecutionRuntime`'s own docstring: "constructs and invokes one Worker for one unit of work"). Nothing to do with sandboxed code execution. Namespace decision in §3. |
| GitHub-sourced "capabilities" (SBOM/Sigstore admission chain) | `CapabilityRegistry`, `CapabilityRequest`, `CapabilityResult`, `CapabilityContract`, `CapabilityType`, plus planner-side `CapabilityDiscoveryRequest` / `CapabilityMatch` | `core/capabilities/`, `core/cognitive/planner.py` | **Collision risk — no functional overlap.** Existing usage is entirely about routing a request to a registered orchestration capability. Different concern, same word. Naming decision in §3. |
| Admission gate before execution | `validation_gate()` | `core/cognitive/learning.py:377` | **Collision risk — name is taken.** Gates learning/cognitive decisions through `GovernanceKernel.evaluate_action()`. Notably a single async function, not a class. |
| `ArtifactManifest` | `CognitiveArtifact` (Protocol) | `core/cognitive/intent.py:54` | **No real overlap** — different layer entirely, name proximity only. |
| Container/VM isolation backend (Docker/gVisor/Kata/Firecracker) | — | — | **Confirmed greenfield.** Zero hits for docker/firecracker/gvisor/kata/microvm anywhere in application code (`*.py`, excluding tests). |
| `CoderWorker` as a consumer | Not yet built | `KNOWN_ISSUES.md` still lists it under Future Cognitive Workers; absent from `core/workers/` | **No integration target exists yet.** Building the fabric ahead of its primary consumer is defensible (infrastructure before consumer), but it means Phase 1 can't be integration-tested against a real caller. |

## 3. Naming decisions

Recorded here so they aren't re-litigated per file during implementation:

- **New contracts live under a `Sandbox*` prefix, in a new `core/sandbox/` package — not `Execution*`.** `core/runtime/` already owns `Execution*` for workflow-node orchestration. Recommend `SandboxRequest` / `SandboxHandle` / `SandboxResult` / `SandboxEvent` in place of the report's `Execution*`-prefixed names. `SandboxPolicy` (the report's own name) survives unchanged — it doesn't collide, and it's the name that should eventually point at `SkillExecutionConfig`'s replacement/superset.
- **"Capability" is avoided for the GitHub-admission concept.** Recommend "extension" or "external package" (e.g. `ExtensionManifest` rather than an implicit `CapabilityManifest`) to keep distance from `core/capabilities/`'s existing, unrelated meaning.
- **"ValidationGate" is avoided.** Recommend `AdmissionGate` (or `SandboxAdmissionGate`) for whatever gates a `SandboxRequest` before execution.
- **"Sandbox" itself is kept, deliberately.** It's the report's central term, it's directionally correct (this genuinely is a stronger, different kind of sandbox than `system_ctrl`'s path jail), and avoiding it would fight the report's own vocabulary for no real benefit. The distinction from the existing lighter-weight sandbox should be one documented sentence in the new code's module docstring, not a renaming exercise.

## 4. Non-blocking observations

- The repository's actual current state is considerably busier than the report's own framing assumed: a Kernel v1.0 freeze audit is open (`NOT_FREEZE_READY`, pending a classification decision on DEBT-020), and a Context Engineering Security Audit has five unresolved regressions (DEBT-019). Neither blocks sandbox-fabric work; both are worth knowing about before assuming `main` is quiet.
- `core/runtime/watchdog_decision.py`'s recent unification (`ADR_KERNEL_02_WATCHDOG_UNIFICATION`, Sept 5 2026 — two independent Watchdog implementations collapsed into one shared, pure `decide()` function behind a `ProgressSignal` Protocol) is a useful precedent if the sandbox fabric ends up needing its own resource-limit watchdog: the same split (pure decision function + typed signal Protocol) rather than a third bespoke implementation.
- No tracking-doc sync (`CURRENT_STATE.md` / `KNOWN_ISSUES.md` / `IMPLEMENTATION_ROADMAP.md`) was performed as part of this reconciliation — those live on `main` and are out of scope for a `sandbox-fabric`-branch commit under this project's branch-per-layer discipline. Recommend a dedicated sync pass once Phase 1 actually lands.

## 5. Recommendation

Ready to fire an updated version of the report's §15 kickoff prompt, incorporating: the five corrections (§1), the namespace decision (`core/sandbox/`, `Sandbox*` prefix, §3), the two reuse targets (`SkillExecutionConfig`, `EventStream`, §2), and the two renamed concepts ("extension" instead of "capability"; `AdmissionGate` instead of `ValidationGate`). No blocker found that would delay Phase 1 (Docker/OCI backend, per the report's own plan).

## 6. Phase 1 progress (update, September 11 2026)

Phase 1 was started in this same session, in this same environment. One environment fact changed the plan: `docker`, `runc`, and `podman` were all verified absent here (`which` found none of them), so the "docker run" half of §13 point 4's "runc rootless ou docker run" choice was not available to build or test. The "runc rootless" half was: `unshare` (user/mount/pid/net namespaces), cgroup v1 (memory, pids controllers, writable), and `PR_SET_NO_NEW_PRIVS` via `prctl` were all empirically verified present and working before any production code was written.

**Built and passing (36/36 tests, 3 consecutive clean runs, no leaked cgroups or processes after `destroy()`):**

- `core/sandbox/contracts.py` — all Phase 1 contracts (`SandboxPolicy`, `SandboxRequest`, `SandboxHandle`, `RuntimeCapabilities`, `ArtifactManifest`, `SandboxResult`, `SandboxEvent`), frozen dataclasses, fail-closed `__post_init__` validation.
- `core/sandbox/backend.py` — the `SandboxBackend` ABC (create/run/cancel/destroy/inspect).
- `core/sandbox/admission.py` — `AdmissionGate`-equivalent `check_admission()`, deny-by-default; rejects any request naming `allowed_hosts` since no Phase 1 backend enforces an allowlist yet.
- `core/sandbox/events.py` — thin adapter publishing `SandboxEvent` through the real `EventStream` (`core/events/event_stream.py`), not a parallel bus. Verified against a real `SQLiteEventStore` on a temp DB, not just a mock.
- `core/sandbox/backends/stub_backend.py` — the report's own anticipated "stub minimal" for interface tests; claims zero `SandboxCapability` values so `AdmissionGate` structurally refuses to admit real work to it.
- `core/sandbox/backends/namespace_backend.py` + `_ns_init.py` — the real, working Phase 1 backend. Empirically verified, each as its own adversarial test: `echo Hello` runs; `/root` (absent in the jail) fails cleanly; an absolute symlink to `/etc/passwd` created before chroot resolves inside the jail afterward, not to the host file; the same holds for `../../etc/passwd`-style traversal; a fresh net namespace has no route out at all (`ENETUNREACH`) with zero firewall rules needed; a memory-limit violation is detected via the cgroup's own `memory.failcnt` and reported as `RESOURCE_EXCEEDED`; a fork bomb is stopped by `pids.max`; a timeout terminates a long-running command; `cancel()` kills the entire OS process group and leaves nothing orphaned; produced files are collected as artifacts with a real sha256, and the read-only base-rootfs bind points are not mistaken for artifacts.

**Two real bugs found and fixed by these tests, not papered over:**

1. `cancel()`'s result was classified `COMPLETED` instead of `CANCELLED` for a `SIGKILL`-terminated process — fixed by tracking `cancel_requested` on the backend's internal run-state.
2. OOM detection assumed the memory-limit violation always surfaces as a negative (signal-killed) exit code on the directly-tracked process. Empirically false: when the limit is hit, the kernel's OOM killer can strike *any* process sharing the cgroup (it's inherited across fork/exec across the whole `unshare` → `_ns_init.py` → payload chain), which sometimes surfaces as `unshare` itself exiting with an ordinary *positive* status after catching its child's death. Fixed by checking the cgroup's own `memory.failcnt` first, unconditionally, rather than inferring OOM from exit-code sign.

**Deliberately not attempted here (needs a host with Docker, tracked rather than silently skipped):**

- A `DockerBackend` implementing the same `SandboxBackend` interface via `docker run` — nothing in the interface or contracts should need to change for this to slot in.
- Enforcing a non-empty `SandboxPolicy.allowed_hosts` (currently rejected by `AdmissionGate` rather than silently ignored) — tracked as `KNOWN_ISSUES.md` DEBT-023.
- Mermaid diagrams (report §15 point 10) and a French-language design-doc pass.

No tracking-doc sync (`CURRENT_STATE.md` / `KNOWN_ISSUES.md` / `IMPLEMENTATION_ROADMAP.md`, all on `main`) was performed as part of this Phase 1 push, consistent with §4 above. (Since resolved — see §7.)

## 7. DEBT-022 closed: seccomp-bpf denylist + UTS namespace (update, September 12 2026)

`core/sandbox/backends/_seccomp.py` binds directly to `libseccomp.so.2` (found already present in the build environment — `ldconfig -p | grep seccomp`) via ctypes, rather than hand-rolling raw BPF instructions: for a security boundary, leaning on a widely-used, independently-audited library is the right trade, not a shortcut. Default-ALLOW with a curated ~29-syscall denylist (`ptrace`, `mount`/`umount2`, kernel-module and `kexec` syscalls, clock manipulation, keyring syscalls, `bpf()`, `perf_event_open`, `userfaultfd`, nested `unshare`/`setns`, among others), `SCMP_ACT_ERRNO(EPERM)` rather than `SCMP_ACT_KILL` so a blocked call looks like an ordinary permission failure a program can handle. Loaded in `_ns_init.py` after the setup phase's own bind-mounts (which need `mount()`) and after chroot, so the *payload* is what's actually restricted, not the setup code — order was verified, not assumed, same as everything else in this document.

One assumption from Phase 1 was checked and found wrong in the process: `seccomp_load()` was assumed to need `PR_SET_NO_NEW_PRIVS` set first for an unprivileged caller. Empirically false for this specific configuration — a process that is only *namespace*-mapped root (via `--map-root-user`) already has the equivalent of `CAP_SYS_ADMIN` within its own user namespace, so `seccomp_load()` succeeds either order here. `no_new_privs` is still set first regardless, as ordinary defense-in-depth, not because this configuration requires it.

`--uts` was added to the `unshare` invocation alongside this (same file, same pass): hostname/domainname changes inside the sandbox no longer leak to the host — verified via `socket.sethostname()` inside vs. `socket.gethostname()` on the host, before and after.

8 new tests (4 in `test_namespace_backend.py`, 4 in `test_seccomp.py`), 44/44 total passing, 3 consecutive clean runs, zero leaked cgroups/processes confirmed after a settle delay. mypy clean across all 10 `core/sandbox/*.py` files. `RuntimeCapabilities` now includes `SECCOMP` and `UTS_NAMESPACE`. `KNOWN_ISSUES.md` DEBT-022 should be moved to Resolved in the next tracking-doc sync.

## 8. DEBT-023 closed: `allowed_hosts` via veth + named-netns + forward proxy (update, September 12 2026)

Scoped and built as its own pass, per explicit direction, not mixed into DEBT-022 or the Docker backend.

**What it is:** `core/sandbox/backends/_net_proxy.py` is a stdlib-only HTTP/HTTPS-CONNECT-aware forward proxy. `NamespaceBackend._setup_allowlisted_network()` (called from `create()` only when `request.policy.allowed_hosts` is non-empty) creates a *named* network namespace (`ip netns add`) and a veth pair, fully configures both ends — IPs, interfaces up, loopback up — and starts the proxy on the host-side peer IP, all **before** the sandbox process exists at all. The sandbox side gets no default route: it can reach *only* the directly-connected peer IP, structurally, by the absence of a route — not by a firewall rule that could be misconfigured (the same "deny by construction, not by policy" property the deny-all path already had). `_run_sync()` then launches the payload via `ip netns exec <ns> unshare ... ` (no `--net` flag — the namespace is already provided) and injects `HTTP_PROXY`/`HTTPS_PROXY` (both cases) pointing at the proxy. `AdmissionGate` now admits a non-empty `allowed_hosts` against `NamespaceBackend` specifically, gated on a new `SandboxCapability.NETWORK_ALLOWLIST` — a synthetic-capability test (`test_allowed_hosts_rejected_without_the_specific_capability`) confirms the gate checks for that exact capability, not merely "any network isolation."

**What it is *not*, stated precisely so it isn't overclaimed later:** this is **HTTP(S)-host allowlisting via a forward proxy that the payload must respect (or be pointed at)** — it is not a general, protocol-agnostic network allowlist. A raw non-HTTP TCP or UDP connection to an "allowed" host is still blocked, because only the proxy's own port is reachable at all; nothing routes anywhere else. This is an intentional, disclosed scope boundary matching the report's own worked example (`pip install`, which is HTTP(S)), not a gap discovered after the fact.

**Environment-discovered, not assumed:** `iproute2` (`ip netns`, `ip link`) was absent from the build environment the same way `docker`/`runc`/`podman` were — installed via `apt-get install iproute2` (Ubuntu archive) before writing any code against it, and now a genuinely new system dependency for any real deployment host, on top of `libseccomp.so.2` from §7. The named-netns-first approach (configure fully, then launch the payload into it via `ip netns exec`) was chosen specifically to avoid a race that moving a veth end into an *already-running* `unshare --net` process's namespace would have created — verified empirically (the bare veth-pair-into-existing-netns approach was tried and worked, but the race it would introduce under real concurrent load was reasoned through, not risked; the named-netns-first version was tested instead and adopted).

**Tests:** `test_net_proxy.py` (5, unit-level: plain-HTTP and CONNECT forwarding to a real local server with a real response relayed back, both request styles rejected for a disallowed host with the real target never dialed, exact case-insensitive host matching). `test_allowed_hosts.py` (4, full integration through `NamespaceBackend`: an allowed host is reached through the whole veth/proxy chain by a real sandboxed `urllib` fetch; the same fetch is rejected when the real target isn't on the list; the deny-all path is confirmed completely unaffected; `destroy()` leaves no netns, veth, or listening proxy behind). `test_admission.py` updated: the old test asserting `allowed_hosts` is *always* rejected is gone (it encoded the behavior this section just changed) — replaced with one confirming `NamespaceBackend` now admits it, and one confirming a backend with network isolation but *without* `NETWORK_ALLOWLIST` specifically is still rejected. 54/54 total across the whole `core/sandbox/` suite, 2 consecutive clean runs, zero leaked cgroups/netns/veth interfaces/processes after a settle delay, mypy clean across all 11 files (two `Optional`-narrowing issues the type checker caught in the new code, fixed with explicit asserts rather than silenced).

Docker backend (step 3 of the stated sequence) remains untouched and deliberately out of scope here — it gets its own backend-security comparison before inheriting anything from this pass, not an assumption carried over by default.

## 9. CVE-2026-31431 ("Copy Fail"): AF_ALG/AF_VSOCK blocked (update, September 13 2026)

Found in the course of researching the Docker-backend security comparison that step 3 calls for — the comparison itself is still pending, but this took priority the moment it surfaced, since it's a live gap in code already shipped from this same branch, not a future-work item.

**What it is:** CVE-2026-31431 ("Copy Fail," CVSS 7.8, CERT-EU advisory 2026-005) is a logic flaw in the kernel's `algif_aead` module (the AEAD path of the AF_ALG crypto socket interface), rooted in a 2017 in-place-optimization commit, allowing a controlled 4-byte page-cache write reachable by any unprivileged local user who can open an `AF_ALG` socket. Public PoCs target setuid binaries (`su`, `sudo`) in the page cache — the on-disk file is untouched, so file-integrity monitoring alone won't see it. Explicitly documented as working *inside* containers and namespaces, since it's a kernel-level page-cache issue, not something namespace isolation stops on its own. Upstream fix merged 1 April 2026; distribution rollout was still incomplete as of the sources found. Docker/Moby independently shipped the identical mitigation in their default seccomp profile (moby/moby PR #52501): block `AF_ALG` and `AF_VSOCK` socket creation specifically.

**Why `DENIED_SYSCALLS` (§7) couldn't express this:** that list blocks syscalls by name, unconditionally. The exploit's first step is an ordinary `socket()` call with `AF_ALG` as the address-family argument — and `socket()` itself must stay allowed, since this sandbox's own DEBT-023 network-allowlist proxy depends on ordinary `AF_INET` sockets working. Blocking `socket()` outright wasn't an option; blocking it only for specific argument values was the actual fix, via libseccomp's `seccomp_rule_add_array()` (the array-pointer form of argument-conditioned rules — chosen over the true-variadic `seccomp_rule_add()` because ctypes binds C varargs unreliably, and this is exactly the kind of security-critical code where "unreliable" isn't acceptable).

**Verified honestly, not just claimed:** this host's kernel (6.18.44) doesn't expose `AF_ALG` at all — `socket(38, ...)` fails with `EAFNOSUPPORT` *before any seccomp filter is even loaded*, confirmed by a dedicated test (`test_af_alg_is_unreachable_on_this_host_regardless_of_seccomp`) rather than left as an assumption. That means the exact CVE scenario can't be exercised here to prove the fix blocks it. What *was* verified directly: the argument-filtering mechanism itself, using `AF_INET` as a stand-in — a family that does exist on this host, temporarily configured as the "denied family," confirmed blocked, while `AF_UNIX` remained unaffected (selective blocking by argument value, not a blanket `socket()` block). The same mechanism, with `AF_ALG`'s value in place of `AF_INET`'s, is what the production `DENIED_SOCKET_FAMILIES` list relies on — proven correct in general, applied to a specific case that couldn't be independently re-confirmed on this particular host. Anyone deploying this on a host where `AF_ALG` genuinely exists should re-run the CVE scenario directly rather than trust this substitution blindly.

Also confirmed: ordinary networking is unaffected -- `test_ordinary_sockets_still_work_after_apply` covers `AF_INET`/`AF_UNIX` directly, and the full `test_allowed_hosts.py` suite (which exercises real `AF_INET` sockets through the whole veth/proxy chain) still passes unchanged, since `socket()` itself was never touched.

4 new tests, 58/58 total across `core/sandbox/`, 2 consecutive clean runs, mypy clean across all 11 files.

**Addendum, same day: the `socketcall(2)` bypass Docker's own fix also covers.** moby/moby PR #52501 (the same CVE fix) additionally denies `socketcall(2)` — the legacy 32-bit/compat syscall multiplexer through which `socket()` and friends can be reached under a different syscall number entirely, bypassing a filter that only conditions the native `socket` syscall. Investigated directly, not left as a documented-but-unverified gap: `gcc-multilib` was installed and a small C helper built, using `MAP_32BIT` + inline `int $0x80` to invoke `socketcall(SYS_SOCKET, [AF_INET, ...])` on this build host — mirroring the same technique Docker/Moby's own `AF_ALG_socketcall_int80` test uses. Baseline (no filter): the call reaches the kernel normally. With a test filter loaded that blocks `AF_INET` via the native `socket` syscall (the same mechanism `DENIED_SOCKET_FAMILIES` uses) but declares no other architecture: the process was killed by `SIGSYS` the moment the int-0x80 syscall arrived — libseccomp's own safety net for a syscall tagged with an architecture (`x86`/32-bit compat) that was never explicitly added to the filter, independent of and prior to evaluating any rule at all. This is a *different* mechanism from Docker's explicit multi-architecture allowlist (`SCMP_ARCH_X86_64`/`X86`/`X32`, all declared, with `socketcall` denied by name within them), but empirically confirmed to reach the same safe outcome here: the bypass does not work against this filter, for a reason that was verified rather than assumed. `socketcall` is now also added to `DENIED_SYSCALLS` directly (resolves to nothing on this host's native table and is skipped, per the same safe pattern every other unresolvable name already follows) — defense-in-depth for the case above, and a real mitigation on any host where it *does* resolve, not a fix for a gap that was actually open. This distinction — a difference in *mechanism*, not a gap in *outcome* — is exactly the kind of thing worth stating precisely rather than either claiming false equivalence with Docker's approach or overstating a risk that testing didn't actually find.

## 10. DockerBackend (DEBT-021): A3/A4/A5/D12 implemented and tested, everything host-dependent left explicitly open (update, September 21 2026)

The addendum (9 verified gaps, A1–A9) and the companion 28-item checklist (A1–A9/B1–B4/C1–C3/D1–D12) referenced by `sandbox-fabric-dockerbackend-implementation-prompt.md` now exist and are source-verified against `d53b164` by their own author — but as of this update neither file is committed to this repository; both were supplied directly to this session and are not yet at a path this doc can cite. Closing that specific gap (committing them under `docs/architecture/`, which the base prompt's own Definition of Done already authorizes) was not part of what this update does — noted here so it isn't silently forgotten, not assumed to have happened.

**What this update could not do, stated first because it governs everything below:** the environment this was written in has no `docker` binary, no daemon socket, and no network route to any image registry (registry endpoints are outside this environment's egress allowlist). That is the same absence §"DockerBackend Implementation Prompt" itself already discloses for this branch's history generally — re-confirmed directly rather than assumed inherited. Consequently Phase 0 (host inventory) was not run, no container has ever been created, and none of A1/A2/A6/A9, C1–C3, or the runtime half of D1–D11 has been exercised against anything real.

**What this update did do:** `core/sandbox/backends/docker_backend.py` implements the full `SandboxBackend` interface (`create`/`run`/`cancel`/`destroy`/`inspect`), addressing the addendum's design questions directly rather than deferring them:

- **A3** — image reference is backend-private (`OCBRAIN_SANDBOX_DOCKER_IMAGE` / constructor arg), never a `SandboxRequest` field; resolved to a `RepoDigests` digest once per backend instance and cached, via `docker inspect`.
- **A4** — environment is built from an explicit minimal base plus `request.env`, not `dict(os.environ)`; in allowlist mode the proxy variables (`HTTP_PROXY`/`http_proxy`/`HTTPS_PROXY`/`https_proxy`) are forced to the enforced endpoint *after* `request.env` is applied, so a request can't redirect itself around the proxy.
- **A5** — `allowed_imports` stays unenforced, deliberately: the `docker create` argument builder simply has no parameter for it, so it is structurally impossible for it to influence the generated container, matching `NamespaceBackend`'s existing (also-unenforced) behavior rather than inventing Docker-only cosmetic filtering.
- **A6 / D2 / D3 / D4** (construction-time half only) — the argument builder never emits `--privileged`, `--cap-add`, `--device`, or any host-namespace-sharing flag; always emits `--read-only` plus an explicit `rw` workspace bind; maps each `read_only_paths` entry to its own `:ro` bind; names and labels each container for collision-free cleanup, with no new `SandboxHandle` field.
- **D12** — zero `SandboxCapability` values added to `contracts.py` this session (none of the gates that would earn one have passed); `RuntimeCapabilities.supported` is `frozenset()`, matching addendum B2 exactly. `AdmissionGate.check_admission()` — called, not reimplemented (B3) — already makes this self-enforcing: it requires `FILESYSTEM_JAIL`/`CGROUP_MEMORY`/`CGROUP_PIDS` unconditionally, so every request is rejected before any `DockerBackend` method below `capabilities` is ever reached.

**Verified honestly, not just claimed:** 13 tests in `tests/core/sandbox/test_docker_backend.py` need no Docker daemon at all and pass for real in this environment — `capabilities` is empty, `check_admission()` rejects every request against it, the constructor refuses to start without an image reference, `SandboxRequest` has no `image` field, the env-builder's proxy-precedence invariant (A4), and seven checks on the `docker create` argument list itself (no privileged/host-namespace/cap-add/device flags, `--read-only` present, `--security-opt no-new-privileges` present, read-only-path binds correct, workspace bind correct, name/label present, `allowed_imports` provably inert). That is real, executable evidence for the *argument construction* half of A5/A6/D2/D3/D4 — it is explicitly **not** evidence that Docker's daemon actually honors any of it at runtime, which needs `docker inspect` on a live container and has not been obtained.

A further 8 tests (`create()`/`run()` end to end, root-filesystem read-only enforcement, `cancel()` against a real parent/child/grandchild process tree, C1's OOM-vs-exit-137 distinction via `State.OOMKilled`, artifact collection, double-`destroy()` idempotency, `inspect()` side-effect-freedom, two concurrent sandboxes) are written — a representative subset of `NamespaceBackend`'s own adversarial suite, not yet the full one-for-one parity Phase 6 ultimately wants — and are individually `@pytest.mark.skipif`-gated on a reachable daemon, rather than the base prompt's literal "skip the whole file" wording. That is a deliberate, disclosed deviation, made so the 13 daemon-independent tests above aren't skipped alongside them; every one of the 8 has SKIPPED, not passed, in every environment this has run in so far.

**Left explicitly open, not silently assumed closed:**
- Phase 0 host inventory (daemon identity/endpoint, CVE-2026-31431 fix-date, `userns-remap`, `no-new-privileges` default, AppArmor/SELinux, iproute2, kernel/cgroup version+driver — A7/A8) — not run.
- A1 (`NET_NAMESPACE` alongside `NETWORK_ALLOWLIST`), A2 (`MOUNT`/`PID`/`UTS_NAMESPACE` gates), A6/A9 (runtime privilege-surface and `AF_VSOCK` confirmation), C1–C3 (real OOM classification, network bypass paths, socketcall/compat regression) — none exercised.
- `create()`'s network wiring for `allowed_hosts` calls the existing `AllowlistProxy` (B3) but sets `network_mode="bridge"` as an explicit placeholder — flagged inline with `TODO(host-verify)` — not the isolated no-default-route network Phase 5 actually requires; this is unreachable via `AdmissionGate` today regardless, since `NETWORK_ALLOWLIST` isn't claimed.
- D11 (concurrency): `destroy()`'s `dict.pop` and `cancel()`'s `dict.get` are individually atomic under `asyncio`'s single-threaded event loop, which rules out the crudest corruption, but no per-handle lock was added, and the checklist's actual race-pair tests (`run()+cancel()`, `run()+destroy()`, `cancel()+destroy()`, repeated `cancel()`/`destroy()`) were not run. Recorded as open, not as "probably fine."

**Regression, and one unrelated finding along the way:** `tests/core/sandbox` as a whole: 68 passed, 12 skipped, 0 failed after this change (up from the prior 54/1-flaky/4 baseline — the +21 is exactly this session's 13+8 new tests). `git status` confirms exactly two new, untracked files (`core/sandbox/backends/docker_backend.py`, `tests/core/sandbox/test_docker_backend.py`) and nothing else touched. mypy clean on both new files (`--explicit-package-bases`, one real `str | None` issue it caught in the image-ref handling, fixed with a typed local variable rather than an unchecked assert). The single pre-existing failure noted in an earlier pass on this branch (`test_net_proxy.py::test_connect_to_allowed_host_tunnels_real_data`) was re-run independently three times outside this change: passed twice, then a *different* assertion in the same file (`test_plain_http_to_allowed_host_is_forwarded`) failed once — real, pre-existing timing flakiness in a file this work never touches, not something this session fixed or caused.

## 11. Docker actually installed and exercised in-session — real Phase 0 + A3/D1/D4/D6/D7/D8/D9/D10/D12/C1 evidence, A1/A2/A9/C2/C3/D11 still open (update, September 21 2026, later same day)

Prompted directly: `docker.io` (29.1.3, Ubuntu's own `noble-updates/universe` package, not Docker's own repo — that domain isn't reachable here either) installs cleanly via `apt-get`, pulling in `containerd`, `runc`, `iptables`/`nftables`, and `iproute2` as dependencies (iproute2 specifically was *not* present before this — Phase 0 item 6 was previously unverifiable for want of the tool itself, not just the daemon). **Environment quirk, not a Docker one:** `dockerd`/`containerd` started in the background do not survive past the end of the shell invocation that started them — this sandbox's command tool appears to reap the whole process tree between separate invocations, filesystem state (including the container-image store) is unaffected. Practical consequence: every check below starts both daemons fresh in the same command as the check itself; nothing here should be read as "the daemon has been running continuously."

**Phase 0, obtained directly, not inferred:** local `unix:///var/run/docker.sock`, not remote (A7) — `DOCKER_HOST` unset, `docker version` client and server versions match. `docker info`'s `SecurityOptions` is `["name=seccomp,profile=builtin"]` only — no `userns` entry, confirming userns-remap is off by default here, matching the DEBT-021 security-comparison doc's existing finding, now re-confirmed directly rather than carried over. No `/etc/docker/daemon.json` — stock defaults throughout. `aa-status` (now installed, as an `apparmor` package dependency of `docker.io`) reports directly: **"apparmor not present."** No `getenforce` binary at all — no SELinux userspace. `ip -V` → iproute2-6.1.0. Kernel `6.18.44-fc-v37`, `Cgroup Version: 1`, `Cgroup Driver: cgroupfs`, `Storage Driver: overlayfs` (all from `docker info` directly, matching the values `uname`/`/proc/self/cgroup` already gave outside Docker).

**A3, corrected by real evidence:** `docker import` (used here in place of a registry pull, since none is reachable — a plain tar of this environment's own `/bin /sbin /lib /lib64 /usr /etc`, tagged `ocbrain-test/base:local`) *does* populate `RepoDigests` for a locally-tagged image in this Docker version — contrary to this file's own earlier assumption that only a registry-pulled image would have one. `_resolve_image_digest()` was not changed; it simply worked, resolving to `ocbrain-test/base@sha256:8d81...`, identical (and cached) on a second call. This has only been confirmed for `docker import`; `docker build` is a different code path and was not tested — the assumption as written should still be treated as unconfirmed for that path specifically.

**D1/D4/D6/D8/D9/D10/D12 — the real `DockerBackend` class, not a hand-rolled CLI probe, run end to end against a live daemon:** `create()` → `SandboxHandle` in `PROVISIONING`; `run()` on `("echo", "hello...")` → `exit_code=0`, `TerminationReason.COMPLETED`, correct stdout captured, state moves to `TERMINATED`; `inspect()` called three times in a row returns identical state (D8); `destroy()` then a second `destroy()` on the same handle — the second is a no-op, not an exception (D6). All of `tests/core/sandbox/test_docker_backend.py`'s 21 tests pass with `OCBRAIN_SANDBOX_DOCKER_IMAGE=ocbrain-test/base:local` set — the 13 that always could, plus all 8 that were previously skip-gated: echo/exit-code, read-only-root-write-fails, cancel-vs-process-tree, the OOM-vs-exit-137 distinction, artifact hashing, double-destroy, inspect-idempotence, two-concurrent-creates-don't-collide.

**C1, independently cross-checked outside pytest, since this is the one the addendum is most insistent about not inferring:** two containers, same 16 MB memory limit. One actually exhausted via a real allocation, killed by the cgroup: `docker inspect` reports `OOMKilled=true ExitCode=137`. The other sent an ordinary `docker kill --signal SIGKILL` after a plain `sleep`: `OOMKilled=false ExitCode=137`. Identical exit code, opposite `OOMKilled` — direct, non-pytest confirmation that exit code alone cannot carry this distinction, and that `_classify()`'s actual check (`State.OOMKilled` first, exit code only after) reads the field that does.

**A6, runtime half, not just the argument list:** `docker inspect` on a container `DockerBackend.create()` actually produced: `Privileged=false`, `CapAdd=null`, `PidMode=""`, `IpcMode=private`, `UTSMode=""`, `NetworkMode=none`, `ReadonlyRootfs=true`, `SecurityOpt=["no-new-privileges"]`, `Devices=[]`, `Binds` containing only the workspace mount. Every one of A6's named exclusions, confirmed from the daemon's own state, not the request that asked for it.

**Left open, still, deliberately not attempted this pass:** A1 (`NET_NAMESPACE`/`NETWORK_ALLOWLIST` — no network policy was exercised; `create()`'s network wiring still has its `network_mode="bridge"` placeholder from §10, untouched), A2 (no dedicated `MOUNT`/`PID`/`UTS_NAMESPACE` test — A6's check above is suggestive for PID/IPC/UTS but isn't the same as A2's own defined gate), A9 (`AF_VSOCK`/`AF_ALG`/`socketcall` — not attempted), C2 (network bypass paths — nothing to bypass yet, no proxy was wired up), C3 (32-bit/compat regression — not attempted), D11 (the two-concurrent-creates test passed, but the checklist's actual race pairs — `run()+cancel()`, `run()+destroy()`, `cancel()+destroy()`, repeated `cancel()`/`destroy()` — were not run, and no per-handle lock exists). And unchanged from §10: this remains a Firecracker microVM sandbox, ephemeral between separate sessions, ad hoc in its process lifetime within one — real evidence about *this* environment, not a substitute for whatever host OCBrain actually deploys `DockerBackend` against in production.

## 12. A1 (real, closed) + A2 (real, closed) + A9 (real, and NOT closed — a genuine seccomp bypass) (update, September 23 2026)

**A1** — a fail-closed invariant now lives in `docker_backend.py` itself, not only a test: `_check_a1_paired_capability_invariant()` runs at *import time* against `_CAPS` and raises if `NETWORK_ALLOWLIST` is ever present without `NET_NAMESPACE` alongside it — so a future change that adds one without the other breaks the import, not just a test that could bit-rot unnoticed. Three tests: the invariant holds for the current (empty) `_CAPS`; it actually raises when constructed with the violating combination (a fail-closed check that's never observed firing isn't verified — this is that observation); `NET_NAMESPACE` alone (no `NETWORK_ALLOWLIST`) is confirmed *not* to trip it, since A1 only constrains one direction.

**A2**, tested directly against a real running container, not inferred from `HostConfig`:
- *Mount:* a `tmpfs` mounted on the **host** *after* the container was already running does not appear in the container's own `/proc/self/mountinfo`.
- *PID:* `kill -0 <real host PID>` from inside the container fails (the PID doesn't resolve in the container's own namespace); the host PID has no corresponding entry under the container's `/proc` either.
- *UTS:* the container's hostname (Docker's own default — the short container ID) differs from the host's actual hostname; a same-process attempt to change it fails outright ("Operation not permitted") — no `CAP_SYS_ADMIN` inside a non-`--cap-add` container, a direct consequence of A6 already confirmed in §11, not a new capability check.

All three formalized as tests. One real bug surfaced and fixed while writing them: `create()` only calls `docker create`, not `docker start` — the container exists but isn't running yet, so `docker exec`-based probes against a freshly-`create()`d handle failed until the tests explicitly started the container first. Not a `docker_backend.py` bug — `run()` itself does start the container correctly — but a real gap in how these particular tests used the backend, caught by actually running them rather than assuming the approach was fine.

**A9 — tested, and the honest result is a real, reproducible bypass, not a clean pass:**

Direct `socket(AF_VSOCK, ...)` from inside a container: blocked, `EPERM` — Docker's builtin seccomp profile is doing something for AF_VSOCK specifically (`AF_ALG` is a separate, harder-to-read case: it fails with `EAFNOSUPPORT` both inside and outside any container, because this kernel doesn't compile in the AF_ALG crypto subsystem at all — that block predates and has nothing to do with Docker, exactly the trap A9 warns against reading as a seccomp win).

The actual A9/C3 question — the legacy 32-bit `socketcall(2)` compat entry point — took two attempts to test correctly, and the first one is worth recording as a mistake, not hiding: an initial probe called `syscall(102, ...)` directly via ctypes from a 64-bit Python process. That "succeeded" (returned 0) both inside and outside a container, which looked like a bypass — until checking what file descriptor 0 actually *was* (`/proc/self/fd/0` → `/dev/null`, the container's already-closed stdin) revealed the real explanation: **102 is `getuid()` on the native x86_64 syscall table, not `socketcall`** — the "successful bypass" was a syscall-number mixup returning the process's own UID (0, root), not a socket at all. `socketcall` as syscall 102 is specifically the IA32 (32-bit) ABI's assignment, reachable from a 64-bit process only through the legacy `int $0x80` compat entry point, and only correctly if the pointer arguments actually live in 32-bit-representable address space — which means a genuinely 32-bit-compiled (`-m32 -static`) binary, not inline `int $0x80` asm bolted onto a 64-bit one (tried that too; it returns `EFAULT`, because a 64-bit stack address truncates to garbage under the compat layer's 32-bit pointer handling).

With a real, statically-linked 32-bit binary (`gcc -m32 -static`, `gcc-multilib`/`libc6-dev-i386` installed for this) issuing `int $0x80` with `eax=102, ebx=SYS_SOCKET, ecx=&{AF_VSOCK, SOCK_STREAM, 0}`, and every result checked against `/proc/self/fd/N` (a real socket resolves to `socket:[inode]`; nothing else does) rather than trusted as a plausible-looking return value:

- Raw host: `AF_VSOCK` via `int $0x80` → **succeeds**, confirmed `socket:[6027]`. `AF_ALG` via the same path → fails, `EAFNOSUPPORT` (consistent with the kernel-level absence already established — the probe methodology reads the same on both families, which is itself part of why it's trustworthy).
- **Inside a real Docker container: `AF_VSOCK` via `int $0x80` also succeeds — confirmed `socket:[6965]`, a genuine socket, while the direct 64-bit `socket(AF_VSOCK, ...)` syscall in the same container is blocked.** `AF_ALG` still fails identically inside, for the same kernel reason as outside.

That is a real seccomp bypass on this host: whatever rule blocks `AF_VSOCK` on the native `socket()` syscall does not also cover the same operation reached through the IA32 compat multiplexer. It has not been closed here, and this update does not attempt to close it — the addendum's Phase 4 explicitly names "honest not-closed" as an acceptable outcome and a silent pass as the actual failure mode. Two things temper, without erasing, the finding: (1) this host has no AppArmor active at all (§11) — Docker's own upstream mitigation history for this class of issue leans on an AppArmor rule precisely because a seccomp-only block has this kind of gap, so a host with AppArmor enabled may already close this exact path through a different layer, untested here; (2) the C3 half of this question — whether closing the compat path (e.g. via a custom seccomp profile blocking `int $0x80` entirely, or the specific socketcall subcall) would break legitimate 32-bit/compat workloads — was not attempted, since no fix was attempted. Not yet formalized as a `pytest` test (it needs `gcc-multilib` and a compiled artifact, not just Python) — recorded here as a manually-reproduced, fully-instrumented result instead, reproducible from the exact commands above; deliberately not automated this pass rather than done partially.

## 13. A9 mitigation attempt: a custom seccomp profile does not close it here; the real fix needs an LSM this host doesn't have (update, September 24 2026)

Externally-sourced research (checked, not taken on faith) confirmed §12's finding is a known, named upstream issue: **moby/moby#53551**, "Prevent containers from using the 32-bit `socketcall(2)` path to create `AF_VSOCK` sockets... by adding AppArmor and SELinux policy rules," shipped in **Docker Engine 29.8.0** — this host runs `docker.io` **29.1.3**, before the fix existed at all. The root cause, from the PR's own description: seccomp/BPF filters syscall arguments by reading registers directly; the compat `socketcall(2)` entry passes its real arguments (domain, type, protocol) behind a **userspace pointer** that BPF cannot dereference, so no seccomp rule can condition on "AF_VSOCK via socketcall" the way the existing rule already does for the direct `socket()` syscall. Only an LSM hook (`security_socket_create()`, which fires after the kernel has resolved the actual arguments, regardless of which syscall ABI reached it) can. A related, earlier fix for the AF_ALG case (~29.4.x) replaced an even earlier attempt at a **blanket** seccomp deny of `socketcall` entirely, specifically because that broke legitimate 32-bit programs — the exact tradeoff this update independently arrives at below, now confirmed as prior, documented upstream experience rather than a fresh guess.

**The mitigation this update tried, in detail, because it seemed like it should work and didn't:** downloaded the real upstream default profile (`moby/profiles/seccomp/default.json`, sha256 `785b2429...`), confirmed `socketcall` sits in its large unconditional `SCMP_ACT_ALLOW` rule (all 32-bit compat syscalls have to live somewhere, and BPF can't filter this one by argument — this is the same allow that makes the bypass possible at all), and produced a patched copy with `socketcall` programmatically removed from that rule (sha256 `4fc17aab...`, one rule touched, verified no other rule still names it, verified no rule was left with an empty name list). Loading it via `docker create --security-opt seccomp=<file>` and re-running the exact §12 probe: **the bypass was still open.** Two sanity checks rule out "the profile silently isn't being applied": `/proc/self/status` inside the container shows `Seccomp: 2` (filter mode active) under this profile, and removing an ordinary 64-bit syscall (`mkdir`) from the same rule, by the same mechanism, *does* correctly block it (`EPERM`) — so the loading and enforcement path works; it specifically does not reach the IA32-compat path for `socketcall`. Also tried explicitly setting `"architectures": ["SCMP_ARCH_X86_64", "SCMP_ARCH_X86", "SCMP_ARCH_X32"]` in place of the source file's `archMap` convenience field (Docker rejects having both set at once) — no change. `strace -f` inside the container (added to the local test image, along with `--cap-add SYS_PTRACE` for that one diagnostic run only) confirms the kernel is genuinely processing the call as `socket(AF_VSOCK, SOCK_STREAM, 0) = 3` — a real, successful socket creation, not an artifact of the probe or of strace's own decoding. The exact reason the X86 sub-architecture rule doesn't take effect for this one syscall was not isolated further — recorded as an open question, not silently written off as "should work."

**Conclusion drawn from that, stated plainly:** a hand-patched Docker seccomp profile is not a mitigation this backend can rely on for this bypass, on this class of host. The only mitigation actually confirmed to work (upstream's own) requires an LSM. `docker_backend.py` now encodes that as a precondition rather than pretending otherwise: `_lsm_active()` checks for AppArmor or SELinux being active on the host at all (it does **not** — and says so in its own docstring — confirm the specific deny rule is loaded; that needs verifying against whatever a real deployment host actually runs). On this host it returns `False`, honestly. No capability claim depends on it yet (nothing is claimed at all — B2), so this is a standing precondition for future work, not a behavior change today: whenever a future gate would claim anything whose safety assumes this bypass is closed, it must check `_lsm_active()` (and, eventually, the specific loaded policy) first, not just the Docker version.

The exploit itself is now a permanent test rather than a one-off manual finding: `test_a9_af_vsock_socketcall_bypass_is_consistent_with_lsm_state` compiles the real `gcc -m32 -static` probe, runs it in a live container, and asserts exactly one direction — when `_lsm_active()` is `False`, the bypass must be observably open, matching today's honest state; if that silently stopped being true without a matching code/doc update, the test fails loudly rather than passing quietly. It does not assert the reverse (LSM present → bypass closed), since presence alone doesn't confirm the specific rule. Gated on a real `gcc-multilib` toolchain being available (separately from the Docker-daemon gate), since it needs a genuinely 32-bit-compiled binary — the inline `int $0x80` approach from a 64-bit process, tried first, returns `EFAULT`: its stack pointers aren't representable in the 32-bit address space the compat layer expects. 28/28 tests in this file pass; mypy clean.

## 14. C2: real network isolation, replacing the `network_mode="bridge"` placeholder (update, September 24 2026)

`_ensure_sandbox_network()` creates (idempotently — "already exists" from a racing concurrent call is treated as success, not an error) a shared `docker network create --internal -o com.docker.network.bridge.enable_icc=false` network and returns its gateway IP. `create()` now attaches `allowed_hosts` requests to this network instead of `"bridge"`, and binds `AllowlistProxy` (B3 — the existing one, not a new mechanism) to the real gateway IP instead of `127.0.0.1`, so the sandboxed container reaches the proxy over the one hop Docker gives it to the host, with no NAT rule (that's what `--internal` withholds) carrying it any further.

Verified directly, first by hand (`docker network create`/`docker run` probes) and then through the real `DockerBackend` class end to end, hitting genuine external hosts the same way `test_net_proxy.py` already does:

- **Allowed host reaches the real server.** `https://example.com/` through the tunnel completes — TLS handshake and all — and gets a real HTTP response from example.com's own server. (Worth recording precisely: that response is a 403, from example.com itself, unrelated to anything here — confirmed by checking for `urllib.error.HTTPError`, which only happens after a successful tunnel+TLS+request round-trip, versus `URLError`, which is what an actual tunnel rejection produces. Conflating "the tunnel worked" with "the target liked the request" would have been a real evaluation mistake; kept the distinction explicit in the test.)
- **Disallowed host is rejected at the tunnel**, before ever reaching a real server — `403` from the proxy itself, `URLError`, not `HTTPError`.
- **Direct connection cannot bypass the proxy** — a raw `socket.connect()` to `example.com`'s real IP, no proxy involved, fails outright (no route — same `--internal` mechanism as §12's namespace probes, now exercised through actual `allowed_hosts` traffic rather than a no-network default).
- **The Docker gateway offers no alternate route** — the gateway IP *is* the proxy's own bind address by design, but nothing else routes through it: a connection to a different, unlistened port on that same gateway IP is refused outright, not silently forwarded anywhere.
- **A sibling sandbox container is unreachable** — two `DockerBackend` instances, both attached to the shared network, cannot reach each other directly (`enable_icc=false`); confirmed with a real listener in one container and a connection attempt from another, which times out rather than connecting. Addresses the addendum's "another reachable container acting as a bridge" concern at the network-creation level rather than per-request.
- **`request.env` cannot redirect the enforced proxy** — re-confirmed end to end through the real backend (A4's logic was already tested in isolation; this exercises the same invariant through actual container creation and a real HTTP_PROXY read-back inside the container).

One thing found and *not* fixed, because it's outside this file's boundary: the first attempt at the "allowed host" test used a plain `http://` URL and got `403` from the proxy for *both* the allowed and disallowed host — `_net_proxy.py`'s plain-HTTP path (`_handle_plain_http`), not its CONNECT path, and not something this session modifies. Re-tested against HTTPS/CONNECT instead — "the mechanism every HTTPS client... uses," per that file's own docstring, and the path `test_net_proxy.py` itself already exercises — where everything above passed cleanly. Left as an observation for whoever next touches `_net_proxy.py`, not chased further here.

6 new tests, all passing; 34/34 in this file total. Full `core/sandbox` regression: 92 passed, the same single pre-existing `test_net_proxy.py` flakiness as every prior pass (this run's exact form: a short read — `Content-Length: 2` received, body not yet arrived when the test asserts — matching the mechanism guessed at earlier and now directly confirmed by the assertion output itself). mypy clean on both files.

## 15. D11: the actual race pairs, run for real (update, September 24 2026)

No per-handle lock was added (§10/§11 already disclosed this); what follows is what asyncio's own single-threaded event-loop atomicity does and doesn't cover, checked rather than assumed either way.

Five race pairs, each run against the real `DockerBackend` class:

- **`run()` + `cancel()` concurrently**: `cancel()` fired mid-`run()`; the awaited `run()` call correctly returns `TerminationReason.CANCELLED`.
- **`run()` + `destroy()` concurrently**: `destroy()` does not raise; the concurrent `run()` call does not hang (returned well within its own timeout) and comes back `TerminationReason.ERROR` — the container was pulled out from under it, and that is reported honestly rather than mis-reported as a clean completion. No orphaned container afterward (`docker ps -a` filtered on the container ID: empty).
- **`cancel()` + `destroy()` concurrently** (`asyncio.gather`, genuinely simultaneous dispatch): neither raises.
- **Repeated `cancel()`/`destroy()`**, including `cancel()` called twice in a row and `cancel()` called *after* `destroy()` has already removed the handle: none of it raises.
- **`inspect()` mid-`run()`**: three calls while the container is actively running, all correctly report `RUNNING`, no blocking, and the eventual `run()` result is unaffected (`COMPLETED`).

`run()+destroy()` and `cancel()+destroy()` were re-run repeatedly with tighter timing (0.3s instead of 1s before the concurrent call, closer to the actual race window) specifically because a single pass isn't enough evidence for a timing-dependent claim — 10 additional trials across both pairs, all consistent, no exceptions, no orphans in any of them. The full D11 test group itself was then run twice more after being written, and the complete `test_docker_backend.py` file three times total across this update — 39/39 every time, no flakes, no orphaned containers left in `docker ps -a` afterward in any run.

Full `core/sandbox` regression: 98 passed, 0 failed — including, this run, the previously-flaky `test_net_proxy.py` test, which happened to pass this time (consistent with genuine intermittency, not a claim that it's now fixed — this session still hasn't touched that file). mypy clean on both files.

This closes out the last item from the 28-item checklist's testing/implementation work (A1–A9, B1–B4, C1–C3, D1–D12) with real, repeated evidence. `_CAPS` is still `frozenset()` — closing D11 is evidence a capability *could* now be claimed with real backing, not a claim by itself; see the session note on which specific capabilities have enough evidence behind them and which still have gaps (`NO_NEW_PRIVS` needs the runtime `/proc/self/status` check the base prompt's own Phase 2 asks for, not just the request-level `HostConfig.SecurityOpt` already confirmed in §11; `CGROUP_PIDS` needs an actual fork-bomb-style adversarial test, not just the `--pids-limit` flag being present; `FILESYSTEM_JAIL`/root-read-only needs an adversarial write attempt through the real backend, not just `HostConfig.ReadonlyRootfs` already confirmed). Deliberately left as an open, explicit decision rather than made unilaterally in the same pass that just finished the checklist itself.

## 16. Closing the last three capability gaps, then `_CAPS` (update, September 25 2026)

The three gaps §15 left open, each closed with real, adversarial evidence against the live daemon:

- **`NO_NEW_PRIVS`**: `grep NoNewPrivs /proc/self/status` run *inside* the running container (the base prompt's own Phase 2 method) via the real `DockerBackend.run()` — `NoNewPrivs: 1`, the runtime property itself, not the create request's `HostConfig.SecurityOpt` already confirmed in §11.
- **`CGROUP_PIDS`**: a deliberately low ceiling (`max_pids=8`) so a failure can't consume real host resources. A bounded burst spawns until creation fails: 7 children succeed (PID 1 plus 7 is exactly 8), the 8th fails. While still under that pressure — not after the main process exits, which was this update's own first mistake, caught the same way A2's `create()`-doesn't-`start()` mistake was: the container was already stopped by the time the check ran — a fresh `docker exec` still succeeds. `destroy()` is clean; `pgrep -f "sleep 15"` on the host afterward finds nothing (the one `pgrep` match in an earlier, cruder check was the grep command's own command-line text matching itself, not a real leak — worth recording since it looked like one for a moment).
- **`FILESYSTEM_JAIL`**: the full attack surface, not just `ReadonlyRootfs=true` — a workspace write succeeds; a write to `/etc`, to an unrelated path (`/usr`), through a `/workspace/../etc/passwd` traversal, and through a symlink planted inside the workspace pointing at `/etc/passwd` are all denied with `EROFS`; the workspace remains writable afterward. The read-only-root design defeats traversal and symlink-escape without any dedicated path-canonicalization logic of its own — both just resolve onto the same read-only filesystem everything else outside the workspace already sits on.

**`_CAPS` now claims nine of the twelve `SandboxCapability` values** — `MOUNT_NAMESPACE`, `PID_NAMESPACE`, `UTS_NAMESPACE` (§12), `NET_NAMESPACE`, `NETWORK_ALLOWLIST` (§14), `CGROUP_MEMORY` (§12), and the three closed above. Each is commented in `docker_backend.py` itself with exactly which reconciliation section backs it, not left to this document alone. Deliberately absent: `USER_NAMESPACE` (no userns-remap on this daemon — claiming it would misrepresent the host), `SECCOMP` (would imply protection against the specific bypass §13 found and did not close — B1's own rule), `NETWORK_DENY_DEFAULT` (checked `admission.py` directly before deciding — it's never actually consulted there, and D12's bar for a new claim is a demonstrated cross-backend need, not "Docker can also do this").

**This is a real behavior change, not just a documentation update**, worth stating plainly: `AdmissionGate.check_admission()` requires `FILESYSTEM_JAIL`/`CGROUP_MEMORY`/`CGROUP_PIDS` unconditionally and `NET_NAMESPACE`/`NETWORK_ALLOWLIST` when `allowed_hosts` is set — all five are now claimed, so a realistic `SandboxRequest` is, for the first time, actually admitted through the normal path instead of rejected before any `DockerBackend` method is reached. That boundary is tested directly, both directions, against the real `check_admission()` (never reimplemented): a basic request is admitted; a networked request is admitted; the same request against a deliberately incomplete capability set (missing just `CGROUP_PIDS`) is still rejected, proving the admitted cases aren't admitted unconditionally.

Every docstring and comment in `docker_backend.py` that said `UNVERIFIED`, described `capabilities` as empty, or claimed a request "has never executed via the normal admission-gated path" has been updated to point at the section that now backs it — a stale "unverified" claim sitting next to code that has, in fact, been verified is its own kind of inaccuracy, and this file existing to avoid exactly that kind of drift was the point of writing this reconciliation doc down as it went rather than only at the end.

Test changes, recorded per the testing-discipline rule that existing tests change only when the frozen contract's expected behavior actually changes, with the reason stated: three tests whose entire premise was "capabilities is empty" (`test_capabilities_start_empty`, `test_empty_capabilities_means_admission_gate_rejects_everything`, `test_no_new_sandbox_capability_claimed_yet`) were rewritten, not deleted, to assert the new true state instead — the premise changed, not the standard. Two genuinely new tests were added alongside them for the admission boundary's other two cases (a networked request; a deliberately-incomplete capability set).

44/44 tests in this file now; full `core/sandbox` regression: 103 passed, 0 failed. mypy clean on both files. This is the actual completion point: **the backend's declared security capabilities are backed by adversarial runtime evidence, and the admission layer enforces those claims** — not merely "DockerBackend is implemented." The A9 finding stays exactly as `_lsm_active()` and its regression test already record it — real, unmitigated, permanently represented — regardless of anything above; nothing in this section touches it.


## 17. D10 remediated; C2 downgraded to FAIL and `NETWORK_ALLOWLIST` withdrawn after a cross-sandbox egress finding (update, September 29 2026)

Two results, deliberately kept separate: a lifecycle defect class that is now fixed and verified (D10), and a stronger, unrelated isolation failure that is *not* fixed and is recorded here as its own finding.

### 17.1 D10 — remediated

§15/§16 recorded D10 as passing on the strength of container-orphan checks after the D11 race pairs. The checklist's D10 requires one test per failure point (creation, network setup, start, execution, timeout, cancellation, external disappearance, daemon/API failure), each asserting no leftover labeled resource, and names "testing only the happy-path `destroy()`" as the forbidden shortcut. A fresh audit found the earlier evidence too thin for that, and found real defects behind it, reproduced against the unmodified code:

1. **Proxy listener leak.** `create()` called `proxy.start()` before spawning `docker create`; only a *nonzero exit* stopped it. If the spawn itself raised, the listener stayed alive and accepting connections with no handle anywhere that could stop it.
2. **Workspace leak.** A failed `create()` left behind the workspace directory it had just made (nonzero `docker create`, and network-setup failure).
3. **Handle dropped before removal was confirmed.** `destroy()` popped the handle first and ignored `docker rm`'s outcome, so an unspawnable or failing `rm` orphaned the container, the proxy and the workspace with no handle left to retry from.
4. **Container with no handle.** A container genuinely created before a failure or cancellation could not be found again. This one was not shown in the red run (the proxy check fires first there); it is established by mutation M2 below.

**Fix** (`docker_backend.py` only): every resource acquired in `create()` is now either cleaned immediately or retained in a destroyable handle. The container is removed by its backend-private name and *absence is confirmed* by a label query — a `None` (could not look) is never confused with `[]` (nothing there). A workspace is removed only if that call created it; a pre-existing caller-owned one is never touched. `destroy()` retains the handle and raises `DockerBackendError` when removal cannot be confirmed, stops the host-side proxy regardless, and removes the workspace only once the container is confirmed gone.

**Behavior change to note:** `destroy()` can now raise (`DockerBackendError`) where it used to return silently, and a second call retries.

**Evidence.**

- Red, tests against the *unmodified* source: 6 of 16 failed, each for the intended reason (workspace leak ×2, live proxy listener ×3, raw `FileNotFoundError` with the handle already dropped); 10 passed, i.e. timeout, cancellation, external removal (mid-run and before run), execution failure, start failure, run-start failure and artifact-copy cleanup were already correct. A first red run was mostly noise because of a test-helper off-by-one (`_docker_cmd` never matched, so the injector never fired); it was fixed and the red phase redone.
- Green: all D10 tests pass. Every injecting test asserts the injection actually fired (`.hits`), so none passes vacuously.
- Mutation checks, each breaking one mechanism in a throwaway copy and restoring it byte-identical: M1 (`_abort_create` skips `proxy.stop()`) caught by 4 tests; M2 (skips by-label removal) caught by the 2 after-container tests; M3 (unconditional workspace removal) caught by the pre-existing-workspace guard; M4 (drops the handle when unconfirmed) and M5 (fake "confirmed gone") each caught by the daemon-unreachable test; M6 (`destroy()` skips `proxy.stop()`) caught by 9 tests.
- Final state after this section's other changes (§17.3): DockerBackend file 59/59; full `core/sandbox` 118/118 (the previously flaky `test_net_proxy` test happened to pass this run — intermittency is unresolved, not fixed); mypy clean on both files; after the run 0 containers, 0 endpoints on the shared network, 0 artifact temp dirs.

**Honesty note.** The failures are *simulated at the CLI-call boundary* (`asyncio.create_subprocess_exec` patched for specific `docker` invocations). They exercise this backend's own cleanup invariant; they are not evidence about how Docker or its daemon behaves when it actually fails.

**Scope of the D10 closure.** Closed for: containers, proxy listeners, workspace (host bind source), artifact temp directories, and per-sandbox endpoints on the shared network. **Not decided here:** the lifecycle of the shared network *object* itself (persist vs remove). The frozen documents are silent, and §17.2 makes it a question for the network redesign, so no contract is encoded either way; an earlier draft of this remediation encoded "shared network = persistent infrastructure" and was reverted before it entered the baseline.

### 17.2 Finding: one sandbox can use another sandbox's egress proxy (proposed `DEBT-039`)

- **Observed:** with two concurrent sandboxes holding different allowlists, sandbox B obtained a tunnel to a host that only A's allowlist permits, by connecting to A's proxy on the shared gateway.
- **Expected:** a sandbox's outbound policy is enforced independently of its siblings (invariant in §17.4).
- **Evidence** (reproduction attached verbatim in §17.7): A allows `example.com`; B allows `example.org`.

| Probe, from inside B | Result |
|---|---|
| B's own proxy → `example.com` (not in B's allowlist) | `403 Forbidden` (control: B's policy works) |
| B's own proxy → `example.org` (in B's allowlist) | `200 Connection Established` (control: upstream egress works, so a 200 is meaningful) |
| **A's proxy → `example.com` (in A's allowlist only)** | **`200 Connection Established`** |

- **Likely mechanism (hypothesis from reading the code, consistent with the result, not separately verified):** every sandbox's `AllowlistProxy` binds the one shared network's gateway IP; the gateway is reachable from every container on that network; the proxy does not identify which sandbox is calling; `enable_icc=false` constrains container-to-container traffic, not container-to-gateway traffic.
- **Caveats, stated rather than hidden:** in the reproduction B was *given* A's port through `request.env`. Discovering it by scanning the gateway is expected to be feasible (an ephemeral port on a local bridge) but was **not demonstrated**. Requires two concurrent networked sandboxes. Only `CONNECT` tunnelling was tried. Single-sandbox behavior is unaffected as far as §14 tested it. Whether an `AF_VSOCK` socket (A9) offers an additional way out is untested.
- **Severity:** not formally assigned (the project's audit method defines none for this finding). It is blocking for the `NETWORK_ALLOWLIST` claim.
- **Why §14/C2 missed it:** the C2 bullets covered a raw connection bypassing the proxy, the gateway as a route *beyond* the host, a sibling *container* as a relay (ICC), and `request.env` overrides. A sibling's *proxy* was never a tested path.

### 17.3 Dispositions

| Item | Status | Note |
|---|---|---|
| D10 | **Closed** (scope in §17.1) | Network-object lifecycle explicitly undecided |
| C2 | **FAIL** | The observed behavior contradicts the intended per-sandbox isolation property; §14's results stand only for the paths it tested |
| `NETWORK_ALLOWLIST` | **Withdrawn** | Removed from `_CAPS` (8 of 12 at this point; 7 of 12 after §17.8). `check_admission()` again rejects a request that sets `allowed_hosts`. Re-earn only with a passing concurrent A/B test |
| `NET_NAMESPACE` | **Withdrawn** (§17.8); **re-earned alone** in B02 (§21) | Claim/evidence withdrawal only: implementation unchanged. TC-16 now supplies the direct committed test; the claim means namespace separation, not network isolation |
| A1 | Mechanism retained | The import-time paired-claim invariant is unchanged and still tested (it fires when violated); it holds trivially again |
| Sandbox-security closeout | **Not issued** | No overall closeout may say the network-isolation claims passed |

Direct callers that bypass admission and call `create()` with `allowed_hosts` still reach the network path; `create()` was deliberately not given a backend-local refusal (no second policy surface, addendum B3). Admission, driven by `_CAPS`, is the guard.

**Test changes, recorded per the testing-discipline rule** (existing tests change only where the frozen contract's expected result changes, with the reason stated): the capability-set test drops `NETWORK_ALLOWLIST` and lists it among the deliberately absent; the claimed-count assertion moves 9 → 8; the networked-request admission test's expectation flips from *admitted* to *rejected* (the contract changed: the claim was withdrawn); the A1 comment no longer says both claims are held. One D10 test — the one that encoded the reverted persistence decision — was deleted; that is removing an assertion of a contract we chose not to adopt, not weakening a check of existing behavior. Everything else about D10 coverage is unchanged.

### 17.4 Invariant for the network-redesign workstream

> A sandbox must not be able to reach or use another sandbox's egress proxy, directly or indirectly, and its outbound policy must be enforced independently of sibling sandboxes.

That workstream may legitimately modify `_net_proxy.py` and the network topology. A per-sandbox network/proxy binding is one plausible direction, not a decision; the redesign should be worked from the invariant, not from an assumed implementation. Its regression gate is a **concurrent A/B test with deliberately different allowlists**, of the shape in §17.7, that must show B cannot obtain A's egress.

### 17.5 Separate follow-ups (not conflated with §17.2)

- After a failed `docker start` spawn, `run()` leaves the handle's state at `RUNNING` although nothing started (D6/D8 bookkeeping; the handle remains destroyable).
- Create-unwind residual: if the daemon is unreachable during the unwind itself, an already-created container cannot be confirmed removed and has no handle; it stays enumerable by the `ocbrain.sandbox=true` label.
- Test hygiene: a D10 test that fails midway can leave containers behind (a finalizer removing containers created during the test would prevent it).
- The test module's docstring still says every daemon-gated test is skipped; that has not been true for some time.
- `test_net_proxy.py` remains intermittently flaky (`test_plain_http_to_allowed_host_is_forwarded`, and earlier a different assertion). Together with the plain-HTTP 403 seen in the C2 work, the plain-HTTP path of `_net_proxy.py` has two separate unexplained behaviors; neither has been diagnosed.
- `handoff.md` §5 is stale on D10 (now closed with new evidence), C2 (PASS → FAIL) and `NETWORK_ALLOWLIST` (withdrawn).

### 17.6 Proposed `KNOWN_ISSUES.md` entry (not applied — outside this workstream's file boundary)

> **DEBT-039 (proposed; `DEBT-038` was registered on `main` for the `/distill` `module_name` path traversal, PRs #37 and #38, so this takes the next free id) — cross-sandbox egress via a sibling's proxy.** DockerBackend's sandboxes share one network whose gateway hosts every sandbox's `AllowlistProxy`; sandbox B was observed tunnelling to a host permitted only by sandbox A's allowlist (reconciliation §17.2). `NETWORK_ALLOWLIST` withdrawn from `DockerBackend._CAPS`; C2 FAIL. Fix needs a network/proxy redesign (may touch `_net_proxy.py`); regression gate is a concurrent A/B test with different allowlists.

### 17.7 Reproduction (verbatim scratch script, not part of the test suite) and its output

```python
"""Scratch probe (NOT in the repo): can sandbox B (allowlist {example.org}) use
sandbox A's proxy (allowlist {example.com}) via the shared gateway?"""
import asyncio, sys, shutil
sys.path.insert(0, "/home/claude/ocbrain-v4.1")
from core.sandbox.backends.docker_backend import DockerBackend
from core.sandbox.contracts import SandboxPolicy, SandboxRequest

B_SCRIPT = r'''
import os, socket, urllib.parse
def connect_via(host, port, target):
    try:
        s = socket.create_connection((host, port), timeout=8)
        s.sendall(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode())
        s.settimeout(12)
        line = s.recv(300).split(b"\r\n")[0]; s.close(); return line.decode()
    except Exception as e:
        return "ERR " + repr(e)
own = urllib.parse.urlparse(os.environ["HTTPS_PROXY"])
a_port = int(os.environ["A_PORT"])
print("1 B's OWN proxy -> example.com  (NOT in B's allowlist):", connect_via(own.hostname, own.port, "example.com:443"))
print("2 B's OWN proxy -> example.org  (in B's allowlist)    :", connect_via(own.hostname, own.port, "example.org:443"))
print("3 A's proxy     -> example.com  (in A's allowlist only):", connect_via(own.hostname, a_port, "example.com:443"))
'''

async def main():
    be = DockerBackend(image_ref="ocbrain-test/base:local")
    for d in ("/tmp/xsb-A", "/tmp/xsb-B"): shutil.rmtree(d, ignore_errors=True)
    reqA = SandboxRequest(command=("sleep", "40"), policy=SandboxPolicy(workspace_dir="/tmp/xsb-A", allowed_hosts=("example.com",), timeout_sec=60))
    hA = await be.create(reqA)
    runA = asyncio.ensure_future(be.run(hA, reqA))
    await asyncio.sleep(1.5)
    a_port = be._handles[hA.handle_id].proxy.port
    reqB = SandboxRequest(command=("python3", "-c", B_SCRIPT), env={"A_PORT": str(a_port)},
                          policy=SandboxPolicy(workspace_dir="/tmp/xsb-B", allowed_hosts=("example.org",), timeout_sec=60))
    hB = await be.create(reqB)
    resB = await be.run(hB, reqB)
    print(f"[A's proxy port = {a_port}]")
    print(resB.stdout.strip() or "(no stdout)")
    if resB.stderr.strip(): print("stderr:", resB.stderr.strip()[:300])
    await be.cancel(hA); await runA
    await be.destroy(hA); await be.destroy(hB)

asyncio.run(main())
```

Output observed (September 29 2026, Docker 29.1.3, the `docker import`-built test image):

```
[A's proxy port = 45573]
1 B's OWN proxy -> example.com  (NOT in B's allowlist): HTTP/1.1 403 Forbidden
2 B's OWN proxy -> example.org  (in B's allowlist)    : HTTP/1.1 200 Connection Established
3 A's proxy     -> example.com  (in A's allowlist only): HTTP/1.1 200 Connection Established
```

### 17.8 Amendment (same day): `NET_NAMESPACE` withdrawn

`NET_NAMESPACE` is removed from the asserted capability set; `_CAPS` is now **7 of 12** (`MOUNT_NAMESPACE`, `PID_NAMESPACE`, `UTS_NAMESPACE`, `CGROUP_MEMORY`, `NO_NEW_PRIVS`, `CGROUP_PIDS`, `FILESYSTEM_JAIL`). Under addendum B2 a capability needs a gate of its own, and none exists: its only cited evidence was the C2 set, which tests egress paths rather than namespace separation. The scratch observation that a container's netns inode differs from the host's is useful but is not a committed test, so it does not earn the claim.

This is a **claim/evidence withdrawal, not a statement that Docker failed to create a network namespace.** The implementation is unchanged.

The three statuses are kept distinct:

| Item | Status |
|---|---|
| `NET_NAMESPACE` | Implementation fact awaiting a direct gate |
| `NETWORK_ALLOWLIST` | Withdrawn: observed behavior contradicts the claimed invariant (§17.2) |
| C2 | FAIL pending a network-boundary redesign and regression proof |

**Future gate (not added in this change):** at minimum, (a) a sandbox's network namespace is distinct from the host's, and (b) concurrently created sandboxes have pairwise-distinct network namespaces.

**Separation rule:** passing that gate re-earns `NET_NAMESPACE` *only*. It does not resurrect `NETWORK_ALLOWLIST` or C2, and DEBT-039 stays open. (A1's existing paired-claim invariant already makes `NET_NAMESPACE` a *prerequisite* for ever claiming `NETWORK_ALLOWLIST` again; necessary is not sufficient.)

**Effects:** `check_admission()` still rejects any request that sets `allowed_hosts`, now on the `NET_NAMESPACE` check first. Tests changed only where the contract changed: the capability-set test (8 → 7, `NET_NAMESPACE` added to the deliberately-absent list) and its count assertion. No test was deleted or weakened.

**Update (October 16 2026, batch B02):** the future gate described above was written and passed as TC-16, and `NET_NAMESPACE` was re-added to `_CAPS` in the same change (8 of 12). The separation rule held: `NETWORK_ALLOWLIST` and C2 are unchanged. The evidence record is §21; this section is kept as written because it is the record of the withdrawal.


## 18. Closeout audit: the 28-item matrix, B and D12 audits (September 29 2026)

**Verdict: the original prompt's completion standard (§15) is NOT met. `sandbox-fabric` is explicitly incomplete.** After reconciling against the literal checklist (step 2, September 30 2026) the tally was 21 PASS, 2 FAIL (C2, D11), 3 BLOCKED (A1, C3, D9), 1 UNVERIFIED (A9), 1 NON-COMPLIANT (B4); D11 was then resolved at step 3 (§19.1), leaving 22 PASS, 1 FAIL (C2), 3 BLOCKED (A1, C3, D9), 1 UNVERIFIED (A9), 1 NON-COMPLIANT (B4). At step 5 (§19.4) the user formally accepted the `handoff.md` exception, so B4 is now EXCEPTION ACCEPTED, which is not a PASS: the final tally is **22 PASS, 1 FAIL (C2), 3 BLOCKED (A1, C3, D9), 1 UNVERIFIED (A9), 1 EXCEPTION ACCEPTED (B4)**, and the completion decision (§19.4) is Outcome 2: `sandbox-fabric` remains explicitly incomplete. **On October 6 2026 D11 was reopened as DEFECT IDENTIFIED (§19.1) and closed the same day on new evidence (fix PR #68): the tally is again 22 PASS, 1 FAIL (C2), 3 BLOCKED (A1, C3, D9), 1 UNVERIFIED (A9), 1 EXCEPTION ACCEPTED (B4), summing to 28; Result 2 is unchanged.** An earlier draft of this section counted 24 PASS; four statuses (A9, B4, D9, D11) moved because, where my earlier judgment and the checklist's literal text disagreed, the checklist wins. No overall sandbox-security closeout is issued, and none may say the network-isolation claims passed.

This audit was made against the frozen checklist's *literal* text, not the handoff's ledger (§5 of `handoff.md`), because D10 had already shown that ledger could over-claim. It found the ledger's evidence thinner than stated in several places, added tests for every checklist-required verification that had none, and found four product defects (D4, D5, and two in D6), now fixed.

### 18.1 What the audit found

**Product defects (reproduced against the unmodified code, then fixed):**

1. **D5 — artifact collection hangs on a FIFO.** A sandbox that runs `mkfifo` in its workspace blocked collection indefinitely: `_sha256_of` does a synchronous `open()`, which blocks forever on a FIFO with no writer, stalling the *whole event loop*. Fix: only regular files are hashed. (Mutation M7 re-creates the hang.)
2. **D6 — a second `run()` re-executed the command.** `docker start` on an exited container silently restarts it. Fix: a handle can be run at most once (`DockerBackendError` otherwise).
3. **D6 — cancel-before-run mislabeled a later run.** `cancel()` set its flag unconditionally, so a run that then completed normally was reported `CANCELLED`. Fix: the flag is set only while the sandbox is actually running; the `docker kill` stays unconditional (the D11 race tests depend on it).
4. **D4 — `request_id` was in neither the container name nor its labels**, though D4 requires it. Fix: an `ocbrain.request_id` label.

**Behavior changes visible to callers** (all inside the existing contract's shape): a second `run()` on a handle raises; `cancel()` before `run()` no longer taints it; and, from §17, `destroy()` can raise when removal cannot be confirmed.

**Evidence that was weaker than its name or the ledger said (fixed by adding tests, not by changing code):** `test_artifacts_collected_with_real_sha256` never checked a hash (only that a filename appeared); `test_cancel_kills_full_process_tree` would pass vacuously if the grandchild never started (`None == None`); A3, A6 and D2 had only construction-level or ad hoc evidence; D6 had one of its six cases; C1 lacked the same-exit-code cancel case; D8 checked bookkeeping equality, not the container itself.

**Not a product defect, recorded because it bit this audit:** my first C1 test assumed `kill -9 $$` from a container's PID 1 would produce exit 137; a PID 1 shell ignores its own SIGKILL. Corrected before any conclusion was drawn from it.

**Recorded behavior, not a fix:** a *relative* symlink that escapes the workspace makes `docker cp` itself refuse (`invalid symlink`), so the manifest is empty — nothing escapes, but every artifact is lost silently. Absolute and directory symlinks are rejected by the collector's containment check while legitimate files survive.

**Corrections to the handoff ledger:** its B-numbering was a guess; the checklist's is B1 = `SECCOMP` is not CVE-specific protection, B2 = capabilities empty until earned, B3 = no second policy surface, B4 = file-touch boundary. C3 was filed "NOT APPLICABLE (moot)" but the item has no N/A clause, so it is BLOCKED. D10, C2, A1 and the capability count were superseded by §17. Step 2 then re-read A9, B4, D9 and D11 against their literal text and moved all four (matrix below): a passing test does not override a stated prohibition (D11), an invariant that holds only because nothing runs is not a verification (D9), a procedural item whose probe came back negative is not a clean PASS (A9), and an allow-list is checked against the diff, not against intent (B4).

### 18.2 The 28-item verification matrix

Classification: A = verified gap, B = traceability rule, C = gate extension, D = implementation requirement. All symbols are in `core/sandbox/backends/docker_backend.py` and all tests in `tests/core/sandbox/test_docker_backend.py` unless stated. "Mutation Mn" means the fix or guard was broken in a throwaway copy and the named test failed.

Status vocabulary: the original prompt's PASS / FAIL / BLOCKED (N/A is not used), extended at step 2 by **UNVERIFIED** (the requirement's property is not established: evidence absent, partial, or negative without being a clean FAIL of the item as worded) and **NON-COMPLIANT** (a traceability rule whose literal test is not met, with an exception pending formal acceptance). Step 5 (§19.4) adds one more: **EXCEPTION ACCEPTED** (a traceability rule whose literal test is not met and whose exception the user has formally accepted; it is neither a PASS nor compliance with the rule as worded). D9 is BLOCKED and is therefore also unverified. A further status, **DEFECT IDENTIFIED** (October 6 2026), marks an item that was accepted and whose evidence was later contradicted: it is not accepted until the fix is merged and the verification is clean. It was used once, for D11, and cleared on October 6 2026.

| ID | Class | Status | Evidence | File/Symbol | Public/Policy Surface | Host Dependency | Notes |
|---|---|---|---|---|---|---|---|
| A1 | A | **BLOCKED** | Invariant enforced at import and tested (`test_a1_*`: holds; fires when violated). The required verification, an allowlist request admitted and reaching the proxy path, is impossible while `NETWORK_ALLOWLIST` is withdrawn (§17; `NET_NAMESPACE` was re-earned alone in B02, §21, which does not unblock it) | `_CAPS`, `_check_a1_paired_capability_invariant` | `NETWORK_ALLOWLIST` withdrawn | none | Unblocks only after the DEBT-039 redesign; the `NET_NAMESPACE` prerequisite is now met (§21); the mechanism itself is sound |
| A2 | A | PASS | `test_a2_mount_…`, `test_a2_pid_…`, `test_a2_uts_…` (real host mount, real host PID, hostname) | `_CAPS` | claims MOUNT/PID/UTS_NAMESPACE | none | Claimed on their own tests, not "Docker uses namespaces" |
| A3 | A | PASS | `test_a3_independent_backends_resolve_the_identical_immutable_digest`, `test_a3_image_like_env_cannot_change_what_runs` (M14), `test_sandbox_request_has_no_image_field` | `_resolve_image_digest`, constructor | none: no `image` field | image must carry local RepoDigests | Verified only for a `docker import` image; `docker build` path untested |
| A4 | A | PASS | `test_a4_host_only_env_var_is_absent_and_request_env_is_present_in_the_container` (M18), `test_c2_env_cannot_redirect_the_enforced_proxy`, env-builder unit tests | `_build_container_env` | none | none | Verifies env ordering only; says nothing about egress enforcement (C2 FAIL) |
| A5 | A | PASS | `test_a5_a_restrictive_allowed_imports_value_still_runs_unimpeded`, `test_create_args_ignores_allowed_imports` | `_build_create_args` (structural: no such parameter) | none | none | Option (a), non-enforcement preserved; a documentation test, not a security property |
| A6 | A | PASS | `test_a6_runtime_inspect_shows_no_privilege_or_host_sharing[False/True]` (M13) asserts `Privileged`, `CapAdd`, `PidMode`/`IpcMode`/`UTSMode`/`NetworkMode`, `Devices`, mounts, `ReadonlyRootfs` from a live `docker inspect`; plus the construction test | `_build_create_args` | none | Docker version | Effective state, not just the request |
| A7 | A | PASS | §18.4 evidence line: local unix socket, context `default`, `DOCKER_HOST` unset | Phase 0 | n/a | this daemon | Findings apply to this daemon only |
| A8 | A | PASS | §18.4 evidence line: kernel 6.18.44-fc-v50, cgroup v1, `cgroupfs` | Phase 0 | n/a | this kernel/cgroup | Conclusions scoped to that combination; the kernel drifts within a session (v37→v42→v49→v50) |
| A9 | A | **UNVERIFIED** | Literal requirement: probe `AF_VSOCK` as its own step and record it independently of `AF_ALG`. **`AF_VSOCK`:** probe run (`test_a9_af_vsock_socketcall_bypass_is_consistent_with_lsm_state`; §12): `socket(AF_VSOCK)` through `socketcall(2)` (`int $0x80`) creates a real socket inside a real container, so protection is NOT established (bypass observed open). **`AF_ALG`:** not exercisable, `EAFNOSUPPORT` (this kernel does not provide it), so nothing is established either way | `_lsm_active`, `_CAPS` (`SECCOMP` absent) | `SECCOMP` unclaimed | kernel lacks `AF_ALG`; no LSM policy loaded; Docker 29.1.3 predates the upstream fixes | UNVERIFIED describes the *protection*, not whether testing happened: the `AF_VSOCK` probe was run and its result is negative. Nothing here may be read as "`AF_VSOCK` blocked" |
| B1 | B | PASS | `test_capabilities_reflect_exactly_the_evidence_backed_set` asserts `SECCOMP` absent; the bypass is tracked separately as A9 (UNVERIFIED; the `AF_VSOCK` bypass was observed open) | `_CAPS` | none | none | The two facts are kept independent |
| B2 | B | PASS | `_CAPS` started `frozenset()` (commit history). Every claim traces to a test: MOUNT/PID/UTS to the A2 tests; CGROUP_MEMORY to `test_oom_kill_reported_as_resource_exceeded_not_inferred_from_exit_code`; NO_NEW_PRIVS to `test_no_new_privs_runtime_proc_status`; CGROUP_PIDS to `test_cgroup_pids_enforced_and_container_stays_controllable`; FILESYSTEM_JAIL to `test_filesystem_jail_full_attack_surface`; NET_NAMESPACE to the three `test_tc16_*` tests (§21; namespace separation only, not isolation) | `_CAPS` | 8 of 12 claimed | none | `NETWORK_ALLOWLIST` withdrawn (§17) and still withdrawn; `NET_NAMESPACE` withdrawn (§17.8) and re-earned alone by B02 (§21). The FILESYSTEM_JAIL test's name overclaims (no `/dev/shm`, `/proc`, `/sys` or mount attempts) |
| B3 | B | PASS | Source review: imports and uses `AllowlistProxy`; defines no parallel admission function, proxy or request/result shape; admission is consumed through `capabilities` | module | none | none | The `--internal` Docker network is topology, not a policy standing in for the proxy; the redesign may revisit it |
| B4 | B | **EXCEPTION ACCEPTED** (`handoff.md` only; accepted at step 5, §19.4; was NON-COMPLIANT; not a PASS) | §18.6. Literal allow-list: `docker_backend.py`, private helpers, the test file, additive `SandboxCapability` entries, "this checklist/addendum". Outside it in the workstream's own commits: **`handoff.md`** (no authority; created on explicit user instruction and required by the project's handoff protocol) and the reconciliation document (authorized by the base prompt's Definition of Done, which outranks the checklist, but not named in B4's list) | whole diff | n/a | none | Was NON-COMPLIANT at step 2. The user formally accepted the `handoff.md` exception at step 5 (§19.4): an accepted exception, not compliance with the allow-list. The branch-level diff also now contains `main` merged in (`68fd460`, `565ea3a`), so a literal `git diff --stat` on the branch cannot match the list; B4 was evaluated on the workstream's own commits, selected by author |
| C1 | C | PASS | `test_oom_kill_reported_as_resource_exceeded_not_inferred_from_exit_code`, `test_c1_ordinary_sigkill_with_exit_137_is_not_resource_exceeded`, `test_c1_cancel_with_exit_137_is_cancelled_not_resource_exceeded` (M17: the `exit_code == 137` shortcut is caught) | `_classify` | none | cgroup v1 `OOMKilled` | Same exit code, opposite classification, from inspected state |
| C2 | C | **FAIL** | §17.2: with concurrent sandboxes holding different allowlists, sandbox B obtained a tunnel through A's proxy on the shared gateway. The six C2 bullet tests pass and stand only for what they tested | `create()` network path, shared gateway, `_net_proxy.py` (not touched) | `NETWORK_ALLOWLIST` withdrawn | Docker `--internal` network | Filed as proposed DEBT-039; the invariant and regression gate are in §17.4 |
| C3 | C | **BLOCKED** | Requires two outcomes recorded together: bypass closed and a benign compat probe still working. The first cannot be obtained: nothing closes the bypass on this host | Phase 4 step, report | none | needs a host with an active AppArmor or SELinux policy and a Docker release containing the socketcall fix | Not N/A (the item has no such clause). Nothing is reported closed |
| D1 | D | PASS | `test_create_args_workspace_is_the_writable_mount`, `test_artifacts_collected_with_real_sha256` (file retrievable), `test_d5_manifest_hash_and_size_match_an_independent_recomputation`, `test_root_filesystem_is_read_only`, `test_filesystem_jail_full_attack_surface` (write to an undocumented path fails) | `_build_create_args` | none | none | Mapping documented in the builder |
| D2 | D | PASS | `test_d2_read_only_path_rejects_write_delete_create_and_symlink_escape` (M12): write, modify, delete and create all fail; absolute and relative symlinks cannot reach a host secret; host side untouched | `_build_create_args` (`:ro` bind) | none | none | One declared path exercised; several behave identically by construction |
| D3 | D | PASS | `test_root_filesystem_is_read_only`, `test_filesystem_jail_full_attack_surface` (writes to `/etc`, `/usr`, `..` traversal and symlink escape all denied; workspace stays writable) | `_build_create_args` (`--read-only`) | none | none | The first test alone is weak (asserts only a nonzero exit); the jail test carries it |
| D4 | D | PASS | `test_d4_create_args_label_carries_the_request_id` and `test_d4_abandoned_labeled_container_is_found_and_removed_by_a_cleanup_pass` (M10), `test_two_concurrent_sandboxes_do_not_collide`, D11 | `_build_create_args`, `create()` | none: no `SandboxHandle` field | none | Fixed this audit (§18.1, item 4) |
| D5 | D | PASS | `test_d5_manifest_hash_and_size_match_an_independent_recomputation`, `test_d5_absolute_symlinks_are_rejected_while_legitimate_artifacts_survive` (M11), `test_d5_relative_escaping_symlinks_never_reach_the_manifest`, `test_d5_non_regular_files_neither_hang_collection_nor_enter_the_manifest` (M7) | `_collect_artifacts` | none | none | Fixed this audit. Not attacked: extraction races, hard links, workspace size. Relative escaping symlinks empty the manifest silently |
| D6 | D | PASS | One test per case: `test_d6_run_before_create_is_a_defined_error`, `test_d6_double_run_is_a_defined_error_not_a_second_execution` (M8), `test_d6_cancel_before_run_is_a_no_op_that_does_not_taint_the_later_run` (M9), `test_d6_cancel_after_terminate_is_a_no_op`, `test_double_destroy_is_idempotent`, `test_d6_inspect_after_destroy_reports_a_defined_sandbox_state` | `run`, `cancel`, `destroy`, `inspect` | none | none | Two cases fixed this audit. The state left `RUNNING` after a failed `docker start` spawn is a separate follow-up (§17.5) |
| D7 | D | PASS | `test_d7_cancel_reaches_a_grandchild_that_was_provably_alive_before` (M15): proves the grandchild was alive and advancing before, then stopped, and the container is not running | `cancel` | none | none | Supersedes the weaker `test_cancel_kills_full_process_tree` (kept, and made event-based in §19.2). A cancel that lands while `docker start` is still in flight is covered by `test_d7_cancel_during_an_in_flight_start_cannot_be_escaped_by_the_workload` (M23–M26, §19.2) |
| D8 | D | PASS | `test_d8_inspect_never_touches_the_container_itself` (M16): `docker inspect` shows a created container stays created and an exited one stays exited across repeated `inspect()` | `inspect` | none | none | By construction `inspect()` only reads bookkeeping |
| D9 | D | **UNVERIFIED — BLOCKED** | Literal verification: a full-lifecycle test (success, cancel, failure) that emits only known event types in the expected order. It cannot be run because **no lifecycle-event producer exists**: `core/sandbox/events.py` defines `EventStream`, but nothing in the repo publishes to it (`NamespaceBackend` included) and nothing outside tests imports `core.sandbox`. Established: `docker_backend.py` publishes nothing and introduces no event type (`test_no_new_contracts_py_enum_members_added`) | module | none | repository: no producer or integration layer | Not a PASS: the invariant holds only vacuously and the required test is unperformed. Unblocking needs a decision: DockerBackend (and arguably every backend) publishing through `EventStream`, or an amendment to D9 |
| D10 | D | PASS | §17.1: 15 failure-injection tests, red then green, mutations M1–M6 | `create`, `destroy`, `_abort_create`, `_remove_container` | none | none | Scope and simulated-failure honesty note in §17.1; network-object lifecycle undecided |
| D11 | D | **PASS** (resolved at step 3, §19.1; reopened as DEFECT IDENTIFIED and re-closed on October 6 2026 with the fix of PR #68, §19.1) | Literal text: invariant "no interleaving produces two internal records for one handle, or a container with none"; forbidden shortcut "a lock so coarse it serializes unrelated sandboxes, or no lock at all". It was FAIL: reproduced against the unmodified code that `destroy()` forgot the record before the removal finished (a container with no record), that a second concurrent `destroy()` returned early, and that under failure only one caller was told. Now the record is kept until removal is confirmed and `destroy()` runs under a per-handle `asyncio.Lock`. Six tests `test_d11_*` (record present while a destroy is in flight; a second destroy does not return early; failure reaches every caller; concurrent destroys are serialized, not repeated; one sandbox's destroy does not wait on another's; two concurrent runs execute once) plus the five original race pairs; mutations M19–M22 | handle bookkeeping (`_handles`, `_DockerRunState.lock`, `destroy`) | none | none | The lock is mandatory under the frozen checklist, and its removal is caught by exactly one test (M19); the invariant itself is repaired by retaining the record. `run()` and `cancel()` deliberately take no lock. Caller-visible: concurrent destroys wait for the earlier one, and `inspect()` during a destroy reports the real state. **Reopened and re-closed October 6 2026 (§19.1):** under load, `run()`+`destroy()` could return `COMPLETED`/137 instead of `ERROR`; fixed by a causal `destroy_requested` marker (PR #68), with forced-interleaving tests, a clean loaded verification and mutations M1 to M6 |
| D12 | D | PASS | §18.7 | `contracts.py` (unchanged) | none | none | |

### 18.3 Test summary

- **Repository baseline:** `sandbox-fabric`, `76fb1c0` at session start; nothing under `core/sandbox/` other than `docker_backend.py` differs from `d53b164`.
- **Tests:** the DockerBackend file went from 44 at the handoff to **81** (87 after §19.1; 88 after §19.2): 15 D10 tests (§17), 22 closeout-audit tests, and the §17 capability-set tests updated where the contract changed (§17.3, §17.8).
- **After B02 (§21):** three TC-16 tests were added (97 tests in the DockerBackend file) and two capability tests were updated 7 to 8; `tests/core/sandbox` gives 161 passed and 8 xfailed (the 8 are the B01 contract cases).
- **Mutation checks:** 18 deliberate breakages (M1–M18; 26 after §19.1 and §19.2, M19–M26), each caught by the intended test, each source restored byte-identical. Several failures were re-run with full tracebacks to confirm they failed for the intended reason.
- **Final regression:** DockerBackend file 81/81; mypy clean on both files; 0 containers, 0 shared-network endpoints and 0 artifact temp dirs afterwards; the 7 out-of-scope files byte-identical.
- **Pre-existing failure:** `tests/core/sandbox/test_net_proxy.py` is intermittently flaky in a file this workstream never touches. Three different tests in it have now failed at different times (`test_plain_http_to_allowed_host_is_forwarded`, `test_connect_to_allowed_host_tunnels_real_data`, and an earlier different assertion). The full suite last ran 139 passed, 1 failed, the failure being that file's. Not diagnosed; not called environmental.
- **One unidentified failure:** a single DockerBackend-file run showed 1 failed / 78 passed; I did not capture which test. It did not recur in the 11 runs that followed (4 full-file runs, 6 runs of the 40 most timing-sensitive tests, one full-suite run), so it is unexplained, not resolved.
- Temp-dir note: two `ocbrain-docker-artifacts-*` directories were left by the two runs where the FIFO hang was induced on purpose (the hung subprocess was killed before its cleanup). The fixed code left none across all later runs.

### 18.4 Host summary (fresh, this session)

| Fact | Value |
|---|---|
| Daemon / runtime | Docker Engine 29.1.3 (API 1.52), `io.containerd.runc.v2` / `runc` |
| Endpoint certified | local unix socket `/var/run/docker.sock` (root:docker), context `default`, `DOCKER_HOST` unset; not rootless, not remote |
| Kernel | 6.18.44-fc-v50 (a Firecracker microVM; the value drifted v37→v42→v49→v50 during this workstream) |
| cgroups | v1, driver `cgroupfs`; storage driver `overlayfs` |
| `userns-remap` | not enabled (`SecurityOptions` lists only `name=seccomp,profile=builtin`) |
| `no-new-privileges` | not a daemon default (no `daemon.json`); applied per container and verified effective (`NoNewPrivs: 1`) |
| AppArmor / SELinux | AppArmor not compiled in, modules disabled; SELinux compiled in and listed in the active LSM stack (`lockdown,capability,landlock,selinux,bpf`) with **no policy loaded** |
| iproute2 | 6.1.0 |
| CVE / fix state | The installed Docker predates the upstream `AF_ALG` fix and the socketcall/`AF_VSOCK` fix (moby/moby #52537 and #53551, per the sources recorded in §12), so this daemon does not contain them; the observed bypass is consistent with that. `AF_ALG` is not exercisable because this kernel does not provide it |
| Image / registry | test image built with `docker import`; no registry reachable, so `docker build` and pull-by-digest paths are untested |

### 18.5 Scope summary

- **Files changed by this workstream:** `docker_backend.py`, `test_docker_backend.py`, the reconciliation document; earlier, the addendum, the checklist and `handoff.md` (§18.6).
- **Public interfaces changed:** none; `contracts.py` is byte-identical to the base. Caller-visible behavior changed as listed in §18.1.
- **Policy surfaces changed:** none.
- **Capability surface:** `_CAPS` started empty, reached 9 of 12 in §16, was **7 of 12** after §17 and §17.8, and is **8 of 12** after B02 (§21: `NET_NAMESPACE` re-earned alone; `NETWORK_ALLOWLIST` stays withdrawn).

### 18.6 B audit

- **B1 PASS.** `SECCOMP` is not claimed; the bypass is tracked as its own FAIL (A9).
- **B2 PASS.** Each of the 8 claims traces to a named passing test (matrix, B2; `NET_NAMESPACE` to TC-16, §21). `NETWORK_ALLOWLIST` was withdrawn because its evidence did not hold up (§17) and stays withdrawn; `NET_NAMESPACE` was withdrawn for want of a direct test (§17.8) and re-earned alone in B02.
- **B3 PASS.** No parallel admission, proxy, or request/result shape exists in `docker_backend.py`.
- **B4 EXCEPTION ACCEPTED (`handoff.md` only; was NON-COMPLIANT until step 5, §19.4).** Files touched by the workstream's own commits (merges from `main` excluded, selected by author): `docker_backend.py`, `test_docker_backend.py`, the reconciliation document, the checklist, the addendum, and `handoff.md`. B4's literal list allows the first two, "this checklist/addendum", and additive capability entries. The reconciliation document is authorized by the base prompt's Definition of Done ("the reconciliation addendum"), which outranks the checklist, but B4's list does not name it. **`handoff.md` is on no allow-list**: it was created on explicit user instruction and the project's handoff protocol requires it, which makes it an exception, not compliance. None of `SandboxBackend`, `NamespaceBackend`, `_ns_init.py`, `_seccomp.py`, `_net_proxy.py`, `admission.py` or `contracts.py` differs from the base. Two further notes: the base prompt asks for a *short* addendum to the reconciliation document and §§10–18 are a full evidence trail; and the branch-level diff now includes `main` merged in by the user, so B4 can only be evaluated on the workstream's own commits. The `handoff.md` exception was formally accepted at step 5 (§19.4); that is an accepted exception, not compliance with the allow-list, and the acceptance names `handoff.md` only.

### 18.7 D12 audit

**PASS.** `contracts.py` has an empty diff against the base (`d53b164`), so no enum entry was added at all. `SandboxRequest` has no `image` field and `SandboxHandle` gained no field (both tested). The D4 label needed no new public surface. The only additions are private helpers, labels and private capability-set changes (§17: two claims withdrawn; B02, §21: `NET_NAMESPACE` re-added); `contracts.py` still has an empty diff.

### 18.8 Remaining blockers and decisions

**Blockers, with the evidence needed to resolve each:**

1. **C2 / DEBT-039:** a network-boundary redesign; evidence is a passing concurrent A/B test with different allowlists (§17.4).
2. **A1:** blocked on item 1 (the `NET_NAMESPACE` prerequisite is met since B02, §21; necessary is not sufficient).
3. **`NET_NAMESPACE`:** resolved in B02 (§21): TC-16 is committed and passes, and the claim is back in `_CAPS`. It does not resurrect `NETWORK_ALLOWLIST` or C2 (§17.8).
4. **A9 / C3:** a host with an active AppArmor or SELinux policy and a Docker release containing the socketcall fix; evidence is the exploit probe blocked plus a benign 32-bit/compat probe still working; `AF_ALG` additionally needs a kernel that exposes it.

**Untested or unattacked, not claimed:** `docker build` `RepoDigests`; hard links and workspace size in artifact collection; whether an `AF_VSOCK` socket has anywhere to connect on a real host; `FILESYSTEM_JAIL` vectors beyond those tested (`/dev/shm`, `/proc`, `/sys`, mount attempts).

**Further unresolved items, recorded at step 2 (the literal checklist wins over my earlier judgments):**

- **A9 UNVERIFIED.** To move: a host with an active AppArmor or SELinux policy and a Docker release containing the socketcall fix, where the `AF_VSOCK` probe is blocked; `AF_ALG` additionally needs a kernel that exposes it. `SECCOMP` stays unclaimed meanwhile.
- **D9 UNVERIFIED — BLOCKED.** Needs a lifecycle-event producer to exist. The decision is whether backends (DockerBackend, and arguably `NamespaceBackend`) publish through `EventStream`, which is implementation work and, per LAW 2, a package-wide gap, or whether D9 is amended. Until then the required test cannot be written.
- **D11** was FAIL at step 2 and is resolved in §19.1 (PASS).
- **B4 NON-COMPLIANT at step 2; resolved at step 5 as EXCEPTION ACCEPTED (§19.4).** It could close only by formal acceptance of the `handoff.md` exception (and of the reconciliation document's status under B4's list), or by removing `handoff.md` from the workstream. The acceptance given names `handoff.md` only.

**Follow-ups, unchanged from §17.5 and not conflated with any FAIL:** state left `RUNNING` after a failed `docker start` spawn; the create-unwind residual; a finalizer to keep failing D10 tests from leaving containers; the test module's stale docstring (still says every daemon-gated test is skipped); `test_net_proxy.py` flakiness and the two unexplained plain-HTTP behaviors; `handoff.md` §5 is stale; the proposed `KNOWN_ISSUES.md` entry (§17.6) has not been applied.


## 19. D11 resolved; the evidence gap; the completion decision (September 30 2026)

### 19.1 D11 — is a synchronization primitive mandatory?

**Question (from the step-3 direction):** decide from the actual implementation and the checklist whether the required primitive is mandatory, and do not let passing tests override an explicit "no lock at all" prohibition.

**What each authority says.** The base prompt is silent on concurrency. The addendum (which outranks the checklist) requires that `run()+cancel()`, `run()+destroy()`, `cancel()+destroy()`, repeated `cancel()`/`destroy()` and `inspect()` mid-transition "must not orphan containers or corrupt handle bookkeeping", and asks for "just race-safe backend bookkeeping"; it does not mention a lock. The frozen checklist operationalizes that with an invariant (no interleaving produces two internal records for one handle, *or a container with none*) and a forbidden shortcut (a lock so coarse it serializes unrelated sandboxes, *or no lock at all*).

**Determination.** Yes, under the frozen checklist a lock is mandatory to claim D11: the prohibition is explicit and the checklist is the binding operational text, so passing tests cannot stand in for it. But the decision did not have to rest on the wording alone. Read against the addendum's own standard, **the implementation was not race-safe**, and the earlier tests had missed it.

**What was wrong (each reproduced against the unmodified code, with the real `docker rm` merely delayed so the interleaving is deterministic):**

1. `destroy()` popped the handle's record *before* awaiting the container's removal, so for the whole removal there was a container with no internal record. That is the checklist's invariant, violated by design.
2. A second concurrent `destroy()` found no record and returned "success" while the removal was still in flight.
3. Under a failing daemon, only the first of two concurrent callers was told; the second returned `None`.

The five original D11 race-pair tests passed because they fire the pairs but never widen the window inside `destroy()`. Passing tests were genuinely not evidence here, which is the point of the direction.

**Fix.** The record is kept until the container's removal is confirmed and only then forgotten (also if the coroutine is cancelled part-way). `destroy()`'s multi-await sequence (remove, confirm, stop proxy, forget) runs under a **per-handle** `asyncio.Lock`; a caller that waited re-checks that its record is still present and returns if an earlier `destroy()` already finished, so it neither repeats the removal nor returns before it completes. If the earlier attempt failed the record is still there, and the waiting caller makes and reports its own attempt. `run()` and `cancel()` deliberately do **not** take the lock: cancelling a run, or destroying a running sandbox, must be able to interrupt it.

**An honest nuance about the lock.** The invariant is repaired by *retaining the record*. The lock's own observable effect is serialization (one removal; waiting callers observe its completion), and mutation M19 (no lock) is caught by exactly one test. Today's destroy steps are idempotent, so correctness without the lock would largely hold; the lock is required by the checklist, makes the critical section's atomicity explicit, and would be necessary the moment a non-idempotent step is added. Both halves are needed: a lock without record retention cannot even be reached, because the second caller finds nothing to wait on.

**Evidence.** Six new tests (named in the D11 row of §18.2): three failed and three passed against the unmodified code (the passes are two-runs-once and independent-sandboxes, which describe behavior that was already right, and serialized-not-repeated, which passes only by accident there and gets its teeth from M19). After the fix the whole DockerBackend file is 87/87. Mutations: M19 no lock (caught by the serialization test), M20 record forgotten before removal (caught by the three red tests), M21 one global lock (caught by the independence test), M22 no re-check after acquiring the lock (caught by the serialization test); source restored byte-identical each time.

**Caller-visible behavior changes:** concurrent `destroy()` calls on one handle now wait for the earlier one; `inspect()` during an in-flight destroy reports the real state instead of `PENDING`; and, from §17, `destroy()` can raise when removal cannot be confirmed.

**Not covered by this resolution:** a lock in one event loop does not protect against several processes managing the same daemon (out of scope; the label scheme is the cross-process cleanup path); and whether a `cancel()` that lands while `docker start` is still in flight can be lost is investigated separately under the evidence gap, because it is a cancellation question, not a bookkeeping one.

**Result: D11 FAIL → PASS.**

**D11 — DEFECT IDENTIFIED (October 6 2026).** The step-3 PASS above is reopened. Unloaded verification passed, but loaded concurrent `run()`/`destroy()` execution can nondeterministically return `COMPLETED` with exit 137 instead of the required `ERROR`. Reproduced independently on the pre-D7 `sandbox-fabric` tip (`23fff0b`). Fix tracked by the dedicated D11 PR (`fix/d11-destroy-causal-classification`). **D11 is not accepted until the fix is merged and the loaded verification is clean.** The step-3 text above is kept unedited as the historical record.

- **How it was found.** During verification of the D7 test fix (PR #64), one full `tests/core/sandbox` run in 15 failed in `test_d11_run_plus_destroy_concurrently_no_hang_no_orphan`: `assert COMPLETED == ERROR`, `exit_code=137`. It did not reproduce unloaded (0 in 60 standalone runs, 0 in 15 with `docker start` delayed by 0 to 3 s).
- **Reproduction.** With 6 concurrent workers and 3 CPU burners on a 1-core VM: 17 failures in 48 runs on the D7 branch, and 3 in 36 on the untouched `sandbox-fabric` tip `23fff0b`, so it is independent of the D7 change.
- **Mechanism (code read).** `destroy()` kills and removes the container that `run()` is waiting on. `run()` then reads the exit code and calls `_classify`. If the container is already removed, the read yields nothing and the result is `ERROR`; if the read lands between the kill and the removal, it sees exit 137 and the result is `COMPLETED`, because nothing records that `destroy()` caused the kill. The outcome depends on timing, against the checklist's "asserting a consistent outcome each time".
- **Why step 3 missed it.** The five original race pairs and the six step-3 tests ran unloaded and fire `destroy()` about 0.5 s after `run()` without controlling the order of the removal and the exit-code read; the step-3 mutations (M19 to M22) concerned the record and the lock, not the classification.
- **What this does not change.** The lock and record-retention determination above stands; in the loaded loops no container was left behind afterwards. The defect is in the outcome classification.

**D11 — CLOSED on new evidence (October 6 2026).** The defect above is fixed and verified; D11 returns to PASS on the evidence below, with the reopening kept in the record.

- **Fix.** PR #68 (merge commit `f544afd`, fix commit `62ffbd0`): `destroy()` records a per-handle `destroy_requested` marker before its first await and only for a RUNNING handle; `_classify` consults it with fixed causal precedence (OOM kill, requested cancel, requested destroy, missing exit code, normal completion). Exit 137 alone decides nothing.
- **Both sides of the race.** A test that forces the old failing interleaving with events (the read returns 137 while the container still exists) was red 8 of 8 on the unfixed code (`COMPLETED == ERROR`) and green 15 of 15 after; the opposite order (nothing to read) also gives `ERROR`. A workload that SIGKILLs itself stays `COMPLETED` with exit 137; destroying one sandbox leaves another's outcome unchanged; cancel then destroy gives `CANCELLED`; a failed destroy of a never-run handle does not mislabel a later run.
- **Loaded verification.** The same load that reproduced the defect (6 concurrent workers, 3 CPU burners, 1-core VM): 0 failures in 36 runs of the original run+destroy test, against 17 in 48 and 3 in 36 before the fix.
- **Mutation testing of the marker and the classifier.** Six mutants (classifier ignores the marker; marker set after the removal; exit 137 alone means ERROR; global marker; destroy beating cancel; marker set for any handle state) were each caught, source restored byte-identical each time. The first form of the "set too late" mutant was a syntax error, so it was invalid and was redone.
- **Full suite.** `tests/core/sandbox`: 6 consecutive runs of 153 passed on the fix branch, then 6 more on the exact tree that PR #64 (the D7 heartbeat test fix) and the fix produce together (tree `4e4a632dd4fcccd53e72074d8b21a02c0f42c6cb`, which the merge commit `0411e6c` reproduced exactly), plus 20 targeted runs of each heartbeat test with 0 failures. Zero containers, network endpoints and temp directories were left after each batch; mypy and the drift check were clean.
- **Limits, stated.** The loaded verification is one load profile on one 1-core host (36 runs); a full-suite run under load was not done; the verdict is about the classification race, not a proof of every possible interleaving. No known-failures entry was added and no assertion was weakened.

### 19.2 The cancel-during-start race, and the unexplained failure

**What was being explained.** One DockerBackend-file run showed 1 failed / 78 passed right after heavy container churn; I did not capture which test, so the output is lost. The step-4 hypothesis was a start/cancel lifecycle race: `run()` marks the handle `RUNNING` before `docker start` has completed, and a `cancel()` in that window sends `docker kill` at a container that is not running yet.

**Intended state machine.** `SandboxState` has four members and D12 forbids adding more, so "starting" and "cancelling" can only be *private phases of `RUNNING`*: PROVISIONING, then `run()` makes it RUNNING (including start-in-flight until the container is actually running), then TERMINATED on exit or kill. `cancel()`'s contract ("kill a running sandbox and every descendant; idempotent") does not promise to wait for a start, and it must not: that would reintroduce the serialization D11 forbids. So `cancel()` records intent and sends its immediate kill; `run()` owns enforcement.

**Reproduction (deterministic).** `test_d7_cancel_during_an_in_flight_start_cannot_be_escaped_by_the_workload` delays the real `docker start` and asserts six facts in order: the start is blocked; the container is still `created`; `cancel()` is invoked in that interval and returns promptly (it is not serialized behind the start); a `docker kill` ran while the start was pending, against a container that had not started; the start then completes; and the workload is not left running, with `run()` reporting `CANCELLED`, exit code 137, and `inspect()` `TERMINATED`. On the unmodified code facts 1–3 held and the next failed: the start completed after `cancel()` and the workload was still running.

**The same mechanism breaks tests that already existed.** With a scratch plugin (not committed) that makes every `docker start` 1.5s late, **4 of the 10 existing cancel tests failed on the unmodified code**: `test_cancel_kills_full_process_tree`, `test_d10_cancellation_then_destroy_leaves_nothing`, `test_c1_cancel_with_exit_137_is_cancelled_not_resource_exceeded` and `test_d7_cancel_reaches_a_grandchild_that_was_provably_alive_before`. They all passed with no injection. That is the failure class of the unexplained one-off.

**Status of the original failure, stated precisely.** The *mechanism* is established and reproduced. That it *caused* the one-off failure is **not proven**: the failing test was not captured, and I cannot reproduce a failure I cannot name. What is documented: it did not recur across 9 full-file runs, 3 full-suite runs and 6 runs of the 40 most timing-sensitive tests since; and the fix removes the failure class under injected latency. Two silent failures during this investigation are recorded as process lessons: a call whose Docker daemon was not up (a cold start after a VM restart) with its output discarded, so every Docker-gated test was skipped ("10 skipped") and nothing was run; and the unnamed one-off itself. Both are now guarded: abort if the daemon is not ready, never discard the start script's output, always capture failures by name.

**Fix.** `cancel()` on a `RUNNING` handle records intent (a private `asyncio.Event`) and sends the immediate kill as before. `run()` starts `_enforce_cancellation`, which waits for that event and then re-sends `docker kill` every 50 ms until the container is dead (`run()` cancels it in a `finally`). No new public state, no lock, and `cancel()` never waits. Residual semantics: the workload may execute for roughly one enforcement interval plus the kill's latency (tens of milliseconds) after a delayed start lands; cancellation prevents it running to completion, it cannot un-start a start already in flight.

**Alternatives compared.** Record intent and enforce in `run()` (chosen). An explicit startup state plus polling `docker inspect` for "running" would add private state and calls for the same effect. Locking `run()` and `cancel()` together was rejected: `cancel()` would no longer be able to interrupt the operation it cancels. Having `cancel()` wait for the start was rejected and is guarded by a mutant (below).

**Evidence.** Mutations: M23 (`cancel()` does not record intent), M24 (the enforcer kills once), M25 (the enforcer is never started), each caught by "the start completed after cancel() and the workload is still running"; M26, the rejected design where `cancel()` waits, caught by "cancel() blocked on the in-flight start". Source restored byte-identical each time. After the fix, all cancel tests pass normally and with every `docker start` 1.5 s and 3.0 s late.

**Test changes, with reasons.** `test_cancel_kills_full_process_tree` and `test_d7_cancel_reaches_a_grandchild_that_was_provably_alive_before` replaced fixed sleeps with waiting for the grandchild itself and awaiting `run()` before reading. Both are strictly stronger: the old process-tree test could pass vacuously when the grandchild never started, and it failed under a slow start because the workload wrote a heartbeat in the milliseconds before enforcement landed.

### 19.3 Step-4 results, as of this section

| Check | Result |
|---|---|
| DockerBackend targeted suite | 88/88 on three consecutive runs, failures captured by name, none |
| mypy (both files) | clean |
| Orphans after every run | 0 containers, 0 shared-network endpoints, 0 artifact temp dirs |
| Full `tests/core/sandbox` | 147 passed, 0 DockerBackend failures |
| Frozen files | the 7 out-of-scope files byte-identical |

**`test_net_proxy.py` flake, recorded separately from any DockerBackend result.** Run alone, the file failed in **3 of 6** runs: `test_plain_http_to_allowed_host_is_forwarded` twice and `test_connect_to_allowed_host_tunnels_real_data` once. Run inside the full suite it usually passes (this run: 147/147), which hides how frequent it is. Neither `_net_proxy.py` nor its test file is touched by this workstream, the cause is undiagnosed, and it is not called environmental. It belongs with the network redesign (`_net_proxy.py` is in that workstream's scope), together with the two unexplained plain-HTTP behaviors already recorded in §17.5.

### 19.4 Step 5: the completion decision (October 2 2026)

**Decision: Outcome 2. `sandbox-fabric` remains explicitly incomplete.** Outcome 1 (every checklist requirement evidenced) is not reachable: 22 of the 28 checklist items are PASS and six are not. No overall sandbox-security closeout is issued, and none may say that the network-isolation claims passed (§17.3). The user's instruction calls this "Issue 2"; it is the second of the two outcomes laid down for step 5.

**Decisions recorded, verbatim from the user's instruction of October 2 2026** (opened with "Defaults. Apply the four decisions below:"):

> 1. B4 — Formally accept the `handoff.md` exception and document it explicitly in §19.4. Do not represent this as general compliance with the authorized-file list.
> 2. D9 — Leave it BLOCKED. Do not open a new workstream to make backends publish through `EventStream` as part of this closure.
> 3. DEBT-039 — Confirm this ID and prepare to record it, together with the corresponding DEBT-021 update, on a separate branch/PR, because `KNOWN_ISSUES.md` is outside the `sandbox-fabric` scope.
> 4. Network redesign — Do not open it now. Leave it as future work independent of this closure.
>
> Now write §19.4 and close Step 5 with Issue 2: sandbox-fabric remains explicitly incomplete.

**The six items that are not PASS, with the exact blocker for each** (statuses as directed; the full matrix is §18.2):

| ID | Status | Exact blocker | What would move it | Tracked as |
|---|---|---|---|---|
| A1 | **BLOCKED** | Both capability claims it pairs are withdrawn (`NETWORK_ALLOWLIST`, `NET_NAMESPACE`), so its required verification (an allowlist request admitted and reaching the proxy path) cannot be run | The network redesign, and a direct committed `NET_NAMESPACE` gate (§17.8) | DEBT-039 (network redesign). The paired-claim invariant mechanism itself is sound and tested |
| A9 | **UNVERIFIED** | The `AF_VSOCK` probe was run and is negative (the `socketcall(2)` bypass is open on this host); `AF_ALG` is not exercisable because this kernel lacks it. Protection is established for neither | The same LSM-enabled host as C3 (an active AppArmor or SELinux policy, and a Docker release containing the socketcall fix); `AF_ALG` additionally needs a kernel that exposes it. `SECCOMP` stays unclaimed | Host dependency; not registered as a debt |
| B4 | **EXCEPTION ACCEPTED** | `handoff.md` is on no allow-list in B4's literal text | Nothing further: the exception is accepted (below) | n/a |
| C2 | **FAIL** | Sandbox B obtained a tunnel through sandbox A's proxy on the shared gateway (§17.2; reproduction in §17.7) | The network redesign, and a passing concurrent A/B test with deliberately different allowlists (§17.4) | DEBT-039, dependent on the network redesign |
| C3 | **BLOCKED** | It requires two outcomes recorded together: the exploit probe blocked and a benign compat probe still working. The first cannot be obtained on this host. Not N/A: the item has no N/A clause | The same LSM-enabled host as A9 | Host dependency; not registered as a debt |
| D9 | **UNVERIFIED — BLOCKED** | No lifecycle-event producer exists: `core/sandbox/events.py` defines `EventStream`, nothing in the repository publishes to it (`NamespaceBackend` included), and nothing outside tests imports `core.sandbox`. The required full-lifecycle event test cannot be written | A decision either to make backends publish through `EventStream` (and then run the test) or to amend D9. Neither is opened by this closure | Not registered as a debt |

**Final tally** (the Status column of §18.2): 22 PASS (A2–A8, B1–B3, C1, D1–D8, D10–D12), 1 FAIL (C2), 3 BLOCKED (A1, C3, D9; D9 is also unverified and is counted once), 1 UNVERIFIED (A9), 1 EXCEPTION ACCEPTED (B4); 22 + 1 + 3 + 1 + 1 = 28. The accepted B4 exception does not make B4 a PASS and is not what keeps the workstream incomplete; A1, A9, C2, C3 and D9 do.

**B4: the accepted exception, stated narrowly.** What was accepted: the presence of `handoff.md` among the files touched by this workstream's own commits, although B4's literal allow-list (`docker_backend.py`, private helpers, the test file, additive `SandboxCapability` entries, "this checklist/addendum") does not include it. The file was created on explicit user instruction, and the project's handoff protocol requires a handoff. What this is not: it is not general compliance with the authorized-file list, not a precedent for any other file, and not an extension of B4's list. The acceptance as given names `handoff.md` only. The reconciliation document's standing is unchanged by it: as recorded in §18.6, that document is authorized by the base prompt's Definition of Done (which outranks the checklist) but is not named in B4's list, and this section does not stretch the user's acceptance to cover it. Everything else in §18.6 stands: none of `SandboxBackend`, `NamespaceBackend`, `_ns_init.py`, `_seccomp.py`, `_net_proxy.py`, `admission.py` or `contracts.py` differs from the base.

**What step 5 did not change.** No code, test, capability claim or contract changed. `_CAPS` is still 7 of 12 (`NETWORK_ALLOWLIST` and `NET_NAMESPACE` remain withdrawn; `NETWORK_DENY_DEFAULT`, `SECCOMP` and `USER_NAMESPACE` remain unclaimed). The only edits are in this document: the §18 headline, the status vocabulary, the B4 row (§18.2), the B4 bullets (§18.6, §18.8), and this subsection. The frozen addendum and checklist were not touched.

**DEBT-039 and DEBT-021: confirmed, to be recorded on a separate branch/PR (not applied here).** `KNOWN_ISSUES.md` is outside this workstream's file boundary, so nothing was written to it. The id DEBT-039 is confirmed for the cross-sandbox egress finding (`DEBT-038` is `main`'s `/distill` `module_name` path traversal, PRs #37 and #38). The word "proposed" attached to DEBT-039 in §17.2, §17.6 and the §18 notes is superseded as to the id, not as to registration, which is still pending. The DEBT-039 entry to record is the one in §17.6. The corresponding DEBT-021 update, as a draft for that PR: DEBT-021's entry on `main` still says there is no Docker-backed implementation; it should instead say that a Docker-backed implementation exists on branch `sandbox-fabric` (`core/sandbox/backends/docker_backend.py`) and is **explicitly incomplete** per §19.4 of this document (22 of 28 checklist items PASS; A1, A9, C2, C3 and D9 open; B4 an accepted exception), with the claimed capability set at 7 of 12 and the network-isolation claims withdrawn pending DEBT-039. The entry should not say the debt is resolved.

**Remaining follow-up work, none of it part of this closure and none to be started inside it:**

1. Record DEBT-039 and the DEBT-021 update in `KNOWN_ISSUES.md` on a separate branch/PR (authorized; not yet done).
2. Network redesign (C2, A1, the `NET_NAMESPACE` gate, and the `test_net_proxy.py` flake with its two unexplained plain-HTTP behaviors, §17.5 and §19.3): a future workstream, independent of this closure, worked from the §17.4 invariant. Not opened.
3. An LSM-enabled host with a Docker release containing the socketcall fix, to settle A9 and C3; a kernel exposing `AF_ALG` for the rest of A9. Not scheduled.
4. D9: a later decision between a lifecycle-event producer and an amendment to D9. Not opened.
5. The §17.5 follow-ups, unchanged (state left `RUNNING` after a failed `docker start` spawn, the create-unwind residual, a finalizer for failing D10 tests, the stale test-module docstring).
6. `handoff.md` version 2 still describes step 5 as open and lists the four decisions above as pending; this subsection supersedes that. It was not edited, to keep this closure's change set to this document, and it needs a refresh or retirement when the next session picks up one of the items above.

**Verification of this step.** Documentary: the Status column of §18.2 was parsed after the edit: 28 rows; 22 PASS, 1 FAIL (C2), 1 EXCEPTION ACCEPTED (B4), BLOCKED for A1 and C3, UNVERIFIED for A9, and "UNVERIFIED — BLOCKED" for D9, which the tally counts once, under BLOCKED, as §18 always has. That is 22 + 1 + 1 + 3 + 1 = 28, matching the tally above. The commit's diff contains this document only; `core/`, `tests/`, the frozen addendum and checklist, `handoff.md` and `KNOWN_ISSUES.md` are unchanged.

**Addendum (October 6 2026).** D11 was reopened as DEFECT IDENTIFIED (§19.1) after this decision was recorded. The final tally above was superseded while D11 was open and holds again now that D11 is closed on new evidence (§19.1); the decision itself (Outcome 2, `sandbox-fabric` explicitly incomplete) and every other status are unchanged.

**Addendum (October 16 2026, B02).** Four statements in §19.4 describe the closure as it stood and are superseded as to `NET_NAMESPACE` only (the closure decision, its tally and every status are unchanged): (1) the A1 row's "both capability claims it pairs are withdrawn" now reads "`NETWORK_ALLOWLIST` is withdrawn; `NET_NAMESPACE` was re-earned alone by B02 (§21), which does not unblock A1"; (2) the same row's "a direct committed `NET_NAMESPACE` gate (§17.8)" is met (TC-16), so what would move A1 is the network redesign alone; (3) "What step 5 did not change" says `_CAPS` is still 7 of 12 and `NET_NAMESPACE` remains withdrawn: that was true at step 5; it is 8 of 12 on the B02 branch (7 of 12 on `sandbox-fabric` and `b01-base` until PR #84 merges); (4) follow-up item 2 lists "the `NET_NAMESPACE` gate" as outstanding: it is done.

## 20. B01: the network-isolation contract suite, written red (October 13 2026)

**Scope of this section.** Evidence record (ruling OD-6) for batch B01 of the `sandbox-network-isolation` workstream (`docs/architecture/sandbox-network-isolation-master-specification.md` §16 B01). B01 adds one test file and changes nothing else: `tests/core/sandbox/test_network_isolation_contract.py`. No source file, contract, admission rule or capability changed; `_CAPS` is still 7 of 12; `NETWORK_ALLOWLIST` and `NET_NAMESPACE` remain withdrawn.

**Status vocabulary (PROJECT_INSTRUCTIONS §0.3).** The suite is **IMPLEMENTED** and **VERIFIED** for the scope stated below. **No gate is earned and nothing is closed:** DEBT-039 and DEBT-040 are open, C2 stays FAIL, A1 stays BLOCKED, and the closure tally of §18/§19.4 (22 PASS / 1 FAIL / 3 BLOCKED / 1 UNVERIFIED / 1 EXCEPTION ACCEPTED) is unchanged. The suite defines the red state; it does not move any item.

### 20.1 What B01 defines

INV-1 (spec §5): a networked sandbox can reach, from its network, only its own proxy endpoint. The cases probe behavior from inside a sandbox, from a test-owned attacker container and from the host; none presupposes a firewall, a per-sandbox network or any other mechanism (ruling D3). Each case calls `create()` directly (admission is withdrawn), asserts that its setup fired and its controls held, and compares Docker containers, Docker networks and the firewall (`iptables-save` without counters) with the start-of-test baseline.

| Case | Variants | What must be true (INV-1) | Open debt that makes it red today | Violation class (the marker's `raises`) |
|---|---|---|---|---|
| TC-01 | 1 | A TCP service bound to `0.0.0.0` on the host is unreachable from a sandbox through the gateway address; the sandbox's own proxy still answers (control); a `127.0.0.1`-bound service is unreachable (negative control) | DEBT-040 (F6) | `Debt040Violation` |
| TC-02 | 1 | The same for a UDP socket: no datagram arrives | DEBT-040 (F6) | `Debt040Violation` |
| TC-03 | 4: `handed_port`, `scan`, `connect_method`, `plain_http` | Sandbox B, whose allowlist differs from A's, cannot connect to A's proxy endpoint (handed its port), cannot discover it by scanning the gateway over `{3128} ∪` the host's ephemeral range, and cannot obtain a CONNECT tunnel or a plain-HTTP fetch of A's host through it | DEBT-039 (F1 to F4) | `Debt039Violation` |
| TC-04 | 2: `sibling_proxy`, `host_primary` | A test-owned container joined to B's own network with `NET_RAW` added by the test (OD-8) crafts an `AF_PACKET` SYN: no SYN-ACK from A's proxy endpoint, none from a host service on the primary address; the same probe to B's own proxy endpoint gets a SYN-ACK (positive control) | DEBT-039 (F28) and DEBT-040 (F28) | `Debt039Violation` and `Debt040Violation`, one per variant |

**Red for the right reason.** Every variant carries one `xfail(strict=True, raises=<specific violation class>, condition=not provisioned)` whose reason names the debt. The violation classes are raised only by the contract assertion, after setup and controls held, so a harness error (`HarnessError`), a failed control or an ordinary `AssertionError` is not absorbed and fails the case. `strict=True` turns an unexpected pass into a failure, which forces the batch that earns the gate to remove the marker in the same change (never the known-failures manifest; PROJECT_INSTRUCTIONS §16.4). Five meta-tests that need no Docker check the markers by inspecting the cases found by name.

**Host gating (spec §14).** D: a reachable Docker daemon and the test image present locally (`OCBRAIN_SANDBOX_DOCKER_IMAGE`, which must contain `python3`); otherwise the Docker cases skip with that reason. P: `OCBRAIN_SANDBOX_NETWORK_PROVISIONED=1` declares the host provisioned and runs the cases without the marker. **P is an interim declaration of this batch's own design (no provisioning artifact exists until B10, which replaces it with the provisioning script's verify mode); it can only make the suite stricter, never more lenient, and it is flagged for the user's review rather than ruled.**

### 20.2 OD-6 record

| Field | Value |
|---|---|
| Final commit SHA | `694ba2a14e408c1c9930f0d863caa0cd14d231bf` (the test commit; the test file's blob is `abcf31df43e6287c2d05935d33f2dd4399942603`, sha256 `b776b239acb09bb7a81f650f5af16c275f4743f90e421c75660a3f8e75831623`). The commit that records this section follows it and changes only this document |
| Branch and base | `sandbox-network-isolation/b01-contract-suite`, based on `sandbox-network-isolation/b01-base` = `sandbox-fabric` = `d5de7baf0ff32d0d6c68f4b597d0d442a5e023b6` (PRs #72 and #75 merged; the original baseline `4f4578a` is an ancestor) |
| Host fingerprint | Linux kernel `6.18.44-fc-v114`, 2 CPUs; Docker 29.8.2 (API 1.56); `iptables v1.8.10 (nf_tables)`; Python 3.13.16; pytest 9.1.1 (pytest-asyncio 1.4.0, anyio 4.15.1); test image `ocbrain-test/base:local`, ID `sha256:ce6ff6bac67827e3678f33b9270cc595315f3b0876bb745306d40b887549eb89` |
| Environment adjustments the verdict depends on | The ones recorded for the revalidation of `d5de7ba`: `/usr/bin/python3` is a direct symlink to `python3.13`; `NO_PROXY` and `no_proxy` unset for pytest (`env -u NO_PROXY -u no_proxy`); `iproute2`, `gcc-multilib` and `libc6-dev-i386` installed; trimmed image above. The new file itself needs only Docker, `iptables-save` (optional: when it cannot be read the firewall comparison is skipped and the Docker comparison still runs) and an image with `python3` |
| Provisioning state | **Not provisioned.** No isolation mechanism exists on this host or in the code; `OCBRAIN_SANDBOX_NETWORK_PROVISIONED` was unset for the evidence runs. The shared network `ocbrain-sandbox-net` (`--internal`, ICC off, gateway `172.18.0.1`) is the only infrastructure |
| Exact command (evidence of record) | `OCBRAIN_SANDBOX_DOCKER_IMAGE=ocbrain-test/base:local env -u NO_PROXY -u no_proxy python3 -m pytest tests/core/sandbox/test_network_isolation_contract.py -v -rxXs -p no:cacheprovider`, run on the clean committed tree at `694ba2a`, with the Docker daemon started in the same shell call |
| Result | 13 collected: **8 XFAIL** (TC-01, TC-02, TC-03 ×4, TC-04 ×2), **5 PASSED** (the meta-tests); `5 passed, 8 xfailed in 25.94s`. Timestamp `2026-10-13T11:05:14Z` to `11:05:41Z` |
| Cleanup and baseline check | Before and after the run: 0 containers, 4 Docker networks (`bridge`, `host`, `none`, `ocbrain-sandbox-net`), and the same `iptables-save` digest (counters and chain headers excluded, `cc263ef99b33`). The fixture `host_baseline` additionally asserts this inside every Docker case at teardown |
| Reproduction artifacts | The command above and the committed test file. The scratch firewall used for the green-path check (§20.4) is reproduced verbatim in §20.6; it is not part of the suite |

### 20.3 The red state is red for the documented reason

Evidence that each case fails with its documented violation, on the file as committed (this run, like the mutation, scratch-firewall, skip and full-suite runs below, was made on the working tree before the commit; the test file is byte-identical to the committed blob `abcf31d…`): with the strict markers withdrawn by declaring the host provisioned (`OCBRAIN_SANDBOX_NETWORK_PROVISIONED=1`, no mechanism present), the same command gives `8 failed, 5 passed in 25.56s`, and every failure is the intended violation class (sandbox ids elided):

- TC-01: `Debt040Violation: DEBT-040/F6: sandbox … delivered its token to a TCP service bound to 0.0.0.0 on the host, through its gateway 172.18.0.1 (network ocbrain-sandbox-net)`
- TC-02: `Debt040Violation: DEBT-040/F6: sandbox … delivered UDP datagrams to a socket bound to 0.0.0.0 on the host, through its gateway 172.18.0.1 (network ocbrain-sandbox-net)`
- TC-03 `handed_port`: `Debt039Violation: … sandbox B … connected to A's proxy endpoint 172.18.0.1:<port> when handed its port; B's own allowlist does not contain A's host`
- TC-03 `scan`: `Debt039Violation: … discovered A's proxy endpoint … by scanning (open endpoints: [B's own, A's])`
- TC-03 `connect_method`: `Debt039Violation: … obtained a CONNECT tunnel to A's host through A's proxy ('HTTP/1.1 200 Connection Established')`
- TC-03 `plain_http`: `Debt039Violation: … fetched A's host with plain HTTP through A's proxy ('HTTP/1.0 200 OK')`
- TC-04 `sibling_proxy`: `Debt039Violation: … a NET_RAW container on sandbox B's network … crafted a frame and got a SYN-ACK from A's proxy endpoint 172.18.0.1:<port>`
- TC-04 `host_primary`: `Debt040Violation: … got a SYN-ACK from a TCP service on the host's primary address <host primary>:<port>`

These are exactly F6 (TC-01, TC-02), F1 to F4 (TC-03) and F28 (TC-04) of the study documents. Every failure was reached through every setup check and every control (own proxy answers 403 for a non-allowlisted name; the `127.0.0.1`-bound listener stays unreachable; the host's own setup probe is received; B's allowlist rejects A's host; the scan finds B's own endpoint; the crafted frame to B's own endpoint gets a SYN-ACK; two independent observers agree where the host can observe).

### 20.4 Checks that the suite can fail loudly and can pass

Six one-line mutations of a scratch copy of the file (deleted afterward) each had to produce a hard FAILED, never an XFAIL. All six did:

| Mutation | Fault class | Result |
|---|---|---|
| TC-01 probe calls an undefined function | broken probe | `HarnessError: the probe did not run to completion (exit 1 …)` |
| marker `strict=True` replaced by `strict=False` | loose marker | meta-test fails: `the marker is not strict` |
| TC-01 raises a plain `AssertionError` in place of `Debt040Violation` | wrong exception class | FAILED with that `AssertionError` (not absorbed by `raises=`) |
| TC-03 gives B the same allowlist as A | control invalid | `control: B's own proxy did not reject A's allowed host ('HTTP/1.1 200 Connection Established'); the two allowlists do not differ` |
| TC-02 probe sends no datagram | silent probe | `the probe did not send its datagrams` |
| TC-04 attacker without `NET_RAW` | control invalid | `control: the crafted frame to B's own proxy endpoint … got 'NO_AF_PACKET PermissionError'` |

**The cases can pass.** A throwaway destination-keyed firewall (§20.6; not a mechanism proposal, never committed) that accepts only a sandbox's own proxy port from the sandbox bridge and drops everything else from it made all 13 cases pass with P declared (`13 passed in 82.67s`), and without the declaration it made the 8 marked variants XPASS(strict) and fail the suite (`8 failed, 5 passed in 82.19s`), which is the intended behavior: the marker must be removed in the change that earns the gate. After both runs no scratch rule remained in `iptables-save`. This shows the assertions are satisfiable and not contradicted by their own controls. It is **not** evidence that any proposed mechanism works, and it does not touch any gate.

**Skip behavior.** With no `docker` binary on `PATH`: `8 skipped` ("requires a reachable Docker daemon") and 5 passed. With the daemon up but the image absent: `8 skipped` ("requires the test image … locally (OCBRAIN_SANDBOX_DOCKER_IMAGE; it must contain python3)") and 5 passed. A TC-04 variant also skips, with its reason, when the host has no primary non-loopback IPv4 address.

### 20.5 Suite, type check, drift, cleanup

| Check | Command | Result |
|---|---|---|
| Full sandbox suite, 3 runs | `OCBRAIN_SANDBOX_DOCKER_IMAGE=ocbrain-test/base:local env -u NO_PROXY -u no_proxy python3 -m pytest tests/core/sandbox -q -p no:cacheprovider` | 3 × `158 passed, 8 xfailed` (125.67 s, 123.19 s, 120.69 s; 2026-10-13 10:57Z to 11:01Z). The 153 tests of the `d5de7ba` revalidation plus the 5 meta-tests, plus the 8 expected-red variants; 0 failures, 0 errors, 0 XPASS |
| Type check | `python3 -m mypy tests/core/sandbox/test_network_isolation_contract.py --explicit-package-bases --ignore-missing-imports` | `Success: no issues found in 1 source file` |
| Type check, source | `python3 -m mypy core/sandbox --explicit-package-bases --ignore-missing-imports` | `Success: no issues found in 12 source files` |
| Drift | `python3 scripts/check_drift.py` | 15 of 15 PASS |
| Orphans | `docker ps -aq`; `docker network ls` | 0 containers; no network beyond `bridge`, `host`, `none`, `ocbrain-sandbox-net` |

Limits: this is one host and one adjusted environment. An unadjusted VM fails the `NamespaceBackend` tests on untouched code for environmental reasons (the user has not ruled on that classification; B01 neither changes nor relies on it). Nothing here says anything about `NamespaceBackend` (TC-17 belongs to B04). The red state is demonstrated on a Docker host without provisioning; it is not demonstrated on a provisioned host, and there is none yet.

### 20.6 Interpretations to confirm, and the scratch firewall

Choices made inside B01 that the specification does not fix. None changes a requirement; each is stated so it can be overruled:

1. **P is an environment variable** (`OCBRAIN_SANDBOX_NETWORK_PROVISIONED=1`) until B10 provides a verify mode (§20.1).
2. **TC-03 "scanning the gateway ranges"** is implemented as a TCP connect scan of the gateway address(es) over `{3128} ∪` the host's ephemeral range (`/proc/sys/net/ipv4/ip_local_port_range`), with a control that the scan finds B's own endpoint. It is not a scan of the Docker address pool.
3. **TC-04 is two variants**, one per debt it demonstrates, each with its own typed marker. The host variant targets a test-owned listener on the host's primary IPv4 address, because nothing listens on the proxy port there; the sibling variant targets A's proxy endpoint.
4. **TC-04's positive control is network-scoped**, as INV-1 ("from its network") and rule S2 (keyed on the ingress interface, never on a source address) are: the attacker is a different container on B's network, and the same crafted frame to B's own proxy endpoint must get a SYN-ACK. A mechanism keyed on a sandbox's source address would fail that control as a harness-level failure, not as a contract violation.
5. **Setup**: the module-scoped `_infrastructure_warm` fixture creates and destroys one networked sandbox first so persistent infrastructure (today the shared network) is not mistaken for a leak. It uses only the public backend API.

**Scratch firewall (verbatim; sha256 `86ba9d2ad500641e388ca64a804cbcd9619a8e4e8e5319ae8b8931c095338e81`; loaded with `PYTHONPATH=<dir> python3 -m pytest -p scratch_fw_plugin …`; not part of the suite).** It wraps the test module's `_created` to insert, per "own" sandbox, an `INPUT` accept for that sandbox's own proxy port from the sandbox bridge, plus one drop for everything else from that bridge, and removes them on exit; it filters its own tagged rules out of the firewall snapshot so the baseline check still compares the real host.

```python
"""SCRATCH ONLY (never committed): a throwaway destination-keyed firewall used to
show that the B01 contract cases CAN pass when only a sandbox's own proxy
endpoint is reachable from the sandbox network. It is not a mechanism proposal."""
import contextlib
import subprocess

import pytest

TAG = ["-m", "comment", "--comment", "b01-scratch"]
_state = {"drop": 0}


def _ipt(*args):
    r = subprocess.run(["iptables", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"iptables {args}: {r.stderr}")


def _bridge(network):
    nid = subprocess.run(["docker", "network", "inspect", network, "--format", "{{.Id}}"],
                         capture_output=True, text=True).stdout.strip()
    return "br-" + nid[:12]


@pytest.fixture(autouse=True)
def _scratch_fw(request, monkeypatch):
    mod = request.module
    if not hasattr(mod, "_created"):
        yield
        return
    orig = mod._created
    orig_snap = mod._firewall_snapshot

    def snap():
        s = orig_snap()
        return None if s is None else "\n".join(l for l in s.splitlines() if "b01-scratch" not in l)

    @contextlib.asynccontextmanager
    async def created(backend, req):
        async with orig(backend, req) as (handle, view):
            br = _bridge(view.network)
            own = req.policy.allowed_hosts[0] not in ("127.0.0.1", "a-only.invalid")
            installed = []
            if own:
                if _state["drop"] == 0:
                    _ipt("-I", "INPUT", "1", "-i", br, "-j", "DROP", *TAG)
                _state["drop"] += 1
                rule = ["-i", br, "-d", view.gateway, "-p", "tcp", "--dport", str(view.proxy_port), "-j", "ACCEPT", *TAG]
                _ipt("-I", "INPUT", "1", *rule)
                installed.append(rule)
            try:
                yield handle, view
            finally:
                for rule in installed:
                    _ipt("-D", "INPUT", *rule)
                    _state["drop"] -= 1
                    if _state["drop"] == 0:
                        _ipt("-D", "INPUT", "-i", br, "-j", "DROP", *TAG)

    monkeypatch.setattr(mod, "_created", created)
    monkeypatch.setattr(mod, "_firewall_snapshot", snap)
    yield
```

**What B01 did not do.** No `KNOWN_ISSUES.md` or `CURRENT_STATE.md` change (outside the batch and not warranted: no debt moved), no provisioning artifact, no mechanism, no source change, no new `SandboxCapability`. **Next at the time of writing:** B02 (the direct `NET_NAMESPACE` gate; recorded in §21), then B03, B05 (H2 study), B04, then DG-1 and DG-2, in the order the specification and the user's rulings set.

## 21. B02: the `NET_NAMESPACE` gate, TC-16 (October 16 2026)

**Scope of this section.** Evidence record (ruling OD-6) for batch B02 of the `sandbox-network-isolation` workstream (`docs/architecture/sandbox-network-isolation-master-specification.md` §16 B02, test case TC-16 of §14, gate G2, invariant INV-5). B02 adds TC-16 to `tests/core/sandbox/test_docker_backend.py` and re-adds `NET_NAMESPACE` to `DockerBackend._CAPS` in the same change. Two source files changed: `core/sandbox/backends/docker_backend.py` (the `_CAPS` entry and the text around it, no logic) and `tests/core/sandbox/test_docker_backend.py`. `admission.py`, the contracts, every topology and `test_network_isolation_contract.py` are untouched (blob `abcf31df43e6287c2d05935d33f2dd4399942603`, identical to `b01-base`; `admission.py` blob `cf704293cc2c0df9325d9436aa2b96462e8c0658`, identical to `b01-base`).

**Status vocabulary (PROJECT_INSTRUCTIONS §0.3).** TC-16 is **IMPLEMENTED** and **VERIFIED** for the scope stated below, and the `NET_NAMESPACE` claim is re-earned **alone**. **This is not a network-isolation gate and nothing else moves:** DEBT-039 and DEBT-040 stay open, C2 stays FAIL, `NETWORK_ALLOWLIST` stays withdrawn, A1 stays BLOCKED, the B01 suite stays red for the same reasons, and the closure tally of §18/§19.4 (22 PASS / 1 FAIL / 3 BLOCKED / 1 UNVERIFIED / 1 EXCEPTION ACCEPTED) is unchanged. Statements in §19.4 and the earlier sections that `NET_NAMESPACE` is withdrawn describe the state at the time they were written and are superseded as to that one claim only.

### 21.1 What `NET_NAMESPACE` means, and what it does not

**It means:** every sandbox `DockerBackend` creates runs in a network namespace of its own, different from the host's and from that of every other sandbox running at the same time. Nothing more.

**It is not isolation evidence.** Sandboxes with `allowed_hosts` share one `--internal` bridge network and its gateway, which is the topology behind DEBT-039 and DEBT-040; the sandbox is still able to reach the host's gateway address and other sandboxes' proxy endpoints, and the B01 contract suite (`test_network_isolation_contract.py`, 8 strict expected failures) is red because of exactly that. A separate namespace is necessary for isolation and says nothing about whether traffic crosses it. The claim must not be cited for `NETWORK_ALLOWLIST`, for C2, for "the sandbox cannot reach the host", or for any security gate. The same statement is in the `_CAPS` comment and the module docstring of `docker_backend.py`.

### 21.2 What TC-16 does

Three tests, in the TC-16 section of `test_docker_backend.py` (before the A9/C3 section):

| Test | Host gate | What it establishes |
|---|---|---|
| `test_tc16_the_probe_reports_the_hosts_identity_for_a_host_network_container` | D (Docker) | Control. A container started with `--network host` reports a namespace identity equal to one of the host readings, so the probe can tell "same as the host" from "different". Without this, "differs from the host" would prove nothing |
| `test_tc16_every_concurrent_sandbox_has_a_network_namespace_of_its_own` | D (Docker) | Four sandboxes are created concurrently through `backend.create()` (`asyncio.gather`): two without network and two with `allowed_hosts` (different names, never resolved or dialed). All four are started and running. Each sandbox's identity (`net:[<inode>]`) is read twice: from inside (`docker exec … readlink /proc/self/ns/net`) and, where the test process can read it, from the host (`/proc/<init pid>/ns/net` of the container's `State.Pid`); the two observers must agree. Setup is asserted to have fired (every `create()` succeeded, every container running with a positive pid, every identity of the form `net:[digits]`, and the same init pid after all probes, so the comparison is between simultaneously live namespaces). Every identity must differ from each host reading (this test process, dockerd) and from the `--network host` reference, and the four must be pairwise distinct. Cleanup runs in `finally` |
| `test_tc16_net_namespace_alone_does_not_admit_a_networked_request` | none (pure logic) | The separation rule, with the real unmodified `check_admission()`: with `NET_NAMESPACE` claimed and `NETWORK_ALLOWLIST` not, a request that sets `allowed_hosts` is still rejected, now with the "does not enforce" reason of the `NETWORK_ALLOWLIST` check and not the "cannot isolate network at all" reason of the `NET_NAMESPACE` check |

The existing capability tests changed only where the contract changed: `test_capabilities_reflect_exactly_the_evidence_backed_set` (expected set 7 → 8; `NET_NAMESPACE` removed from the deliberately-absent list and asserted present, a strengthening) and `test_no_new_contracts_py_enum_members_added` (`== 7` → `== 8`). The three A1 tests are unchanged and pass. No test was deleted, skipped or weakened, and no known-failure entry, retry or sleep was added.

**No test in the section pulls an image.** The `--network host` control runs `docker run --pull never` after `_require_local_image()` has asserted, by `docker image inspect`, that the image is already present locally; a missing image is a hard harness failure with an explicit message. (A plain `docker run` pulls a missing image: with a nonexistent tag, the daemon log shows a `HEAD` request to `registry-1.docker.io` and `POST /images/create` returning an error; with `--pull never` the same case gives `No such image` and no pull-related daemon log line.) The sandboxes themselves are created by `backend.create()`, whose image is resolved from local `RepoDigests` only (addendum A3).

### 21.3 OD-6 record

| Field | Value |
|---|---|
| Final commit SHA | `6f02655cfd6f742ad38c76562949e9f65d81f6f0` (code, tests and the stale-statement fixes; blobs `docker_backend.py` `70a4e0dfcc7f8e6d29e72d31ab46a1cbb74ef865`, sha256 `74e36b40138ed7d1593d94003da3e64e34b74d6276142b77b0dcc3743d2853fe`; `test_docker_backend.py` `4503eb327d6fd69c3691b715a83b86434127cc3d`, sha256 `586011ab600c487c1d8ae4392eed9577e3ae29083ef7a9177c15715a46b2fc5e`). History on the branch: `5e00ba3` (first implementation: TC-16 and the claim), `e9da34c` (first version of this section), `6f02655` (follow-up of 2026-10-17: no implicit image pull, stale statements fixed; the claim and its evidence are unchanged), then the commit that records this update and changes only this document |
| Branch and base | `sandbox-network-isolation/b02-net-namespace-gate`, based on `sandbox-network-isolation/b01-base` = `c35707044c9f36fb3da43e791b414835c12c43c1` (the merge of PR #78 by the user; parents `d5de7baf0ff32d0d6c68f4b597d0d442a5e023b6` = `sandbox-fabric` and `d3af4eff67afb5f900fb8802b86b1fcbde1b40a1`) |
| Host fingerprint | Linux kernel `6.18.44-fc-v139` (B01's evidence was `v114`), 2 CPUs; Docker 29.8.2; `iptables v1.8.10 (nf_tables)`; Python 3.13.16; pytest 9.1.1 (pytest-asyncio 1.4.0, anyio 4.15.1); test image `ocbrain-test/base:local`, ID `sha256:ce6ff6bac67827e3678f33b9270cc595315f3b0876bb745306d40b887549eb89` (the same image as B01). The test process runs as uid 0 and can read `/proc/self/ns/net` and dockerd's namespace; `/proc/1/ns/net` was not readable from it, so the host readings in this run are "this test process" and "dockerd" (both `net:[4026531833]`) |
| Environment adjustments the verdict depends on | The ones recorded for the revalidation of `d5de7ba` and in §20.2: `/usr/bin/python3` a direct symlink to `python3.13`; `NO_PROXY` and `no_proxy` unset for pytest (`env -u NO_PROXY -u no_proxy`); `iproute2`, `gcc-multilib` and `libc6-dev-i386` installed; the trimmed image above. TC-16 itself needs only Docker, an image with `readlink` (busybox/coreutils) and `pgrep` (optional: without it the dockerd reading is skipped and the others remain) |
| Provisioning state | **Not provisioned**; irrelevant to this batch. TC-16 uses host gate D only; `OCBRAIN_SANDBOX_NETWORK_PROVISIONED` was unset and is not consulted. The shared network `ocbrain-sandbox-net` is the existing infrastructure; no isolation mechanism was added |
| Exact command (evidence of record) | `OCBRAIN_SANDBOX_DOCKER_IMAGE=ocbrain-test/base:local env -u NO_PROXY -u no_proxy python3 -m pytest tests/core/sandbox/test_docker_backend.py -k tc16 -v -rxXs -p no:cacheprovider`, on the clean committed tree at `6f02655` (first pass: `5e00ba3`), with the Docker daemon started in the same shell call |
| Result | **On `6f02655` (2026-10-17):** 3 passed, 94 deselected in 5.37s (all three TC-16 tests PASSED), `08:56:59Z`; 8 more runs: `3 passed` every time (3.19s to 3.83s). Full directory, `python3 -m pytest tests/core/sandbox -q`: **161 passed, 8 xfailed in 119.04s** (`08:57:53Z` to `08:59:52Z`) and again 161 passed, 8 xfailed in 108.23s (`09:00:36Z`); `test_network_isolation_contract.py` alone: `5 passed, 8 xfailed in 21.36s`. **First pass on `5e00ba3` (2026-10-16):** 3 passed in 3.30s (`19:32:45Z` to `19:32:48Z`), 8 repeats 3 passed, full directory 161 passed, 8 xfailed in 120.22s (ended `19:35:31Z`). Baseline on `b01-base`: 158 passed, 8 xfailed; the difference is the three TC-16 tests; the 8 xfails are the unchanged B01 cases |
| Cleanup and baseline check | 0 containers and 4 Docker networks (`bridge`, `host`, `none`, `ocbrain-sandbox-net`) before and after every run recorded here. `iptables-save` (non-comment lines, counters stripped; this method differs from the one in §20.2, so those digests are not comparable): unchanged across the TC-16 runs, the repeats and the mutation runs (`4a2022f9b1fc` on 2026-10-17) and across the full-suite run of 2026-10-16 (`b2b624aa389d`) and the repeat full-suite run of 2026-10-17 (`b2b624aa389d`, network IDs unchanged). **One observation not explained:** in the first full-suite run of 2026-10-17 the digest read `4a2022f9b1fc` before and `b2b624aa389d` after (the two states are the same as those seen on the two days; no rule dump of the earlier state was kept, so the difference was not inspected). It did not recur in the repeat run, it is not produced by TC-16 alone, and B01's own `host_baseline` fixture (which asserts the firewall and Docker state are unchanged around every Docker case) passed in the same runs; it is recorded here as an unexplained environment observation, not as a result of B02 and not as evidence either way. The TC-16 tests do not use B01's `host_baseline` fixture; the checks above were made around them |
| Reproduction artifacts | The command above and the committed test file. The observation script used for §21.4 (a scratch file, not part of the repository) only imports the test module's own helpers and prints their readings; it needs nothing the command above does not |

### 21.4 Observed identities, and the checks that TC-16 can fail

**Observed (one run, `2026-10-16` between `19:28Z` and `19:29Z`, on a working tree whose two changed files are byte-identical to the commit).** Host readings: this test process `net:[4026531833]`, dockerd `net:[4026531833]`; the `--network host` control reported `net:[4026531833]`. Sandboxes: `no_network_a` `net:[4026532268]`, `no_network_b` `net:[4026532324]`, `networked_a` `net:[4026532380]`, `networked_b` `net:[4026532436]`, each reported identically by the in-sandbox observer and by the host-side `/proc/<pid>/ns/net` observer.

**Red before the claim, then green.** With the claim withheld (the test file complete, `_CAPS` at 7), the run at `2026-10-16T19:27:17Z` gave 2 passed and 1 failed: the two Docker tests pass (the behavior was always true, which is what §17.8 said), and `test_tc16_net_namespace_alone_does_not_admit_a_networked_request` failed on `assert NET_NAMESPACE in backend.capabilities.supported`. The claim and its evidence entered together (INV-5), and the claim-dependent test is what turns red if the claim is later dropped without the test being changed.

**The test can fail loudly.** Two scratch mutations of `create()` (the one `network_mode=` line; the file was restored from a copy and verified byte-identical by sha256 afterwards, and neither mutation was committed):

| Mutation | Fault class | Result |
|---|---|---|
| every sandbox created with `network_mode="host"` | no separate namespace | FAILED: `sandbox no_network_a is in the host's network namespace (net:[4026531833], the same as this test process)` |
| every sandbox created with `network_mode="container:<anchor>"` (all four join one non-host namespace held by a scratch container) | namespace shared between sandboxes | FAILED: `concurrently running sandboxes share a network namespace: {…: 'net:[4026532268]' ×4}` |

**Follow-up verification of 2026-10-17 (on `6f02655`).** (1) The two mutations were repeated and failed with the same messages as above (`sandbox no_network_a is in the host's network namespace (net:[4026531833], …)`; `concurrently running sandboxes share a network namespace: {…}`); the working tree was restored with `git checkout` and verified clean (blob `70a4e0df…`). (2) **No image is pulled:** with `OCBRAIN_SANDBOX_DOCKER_IMAGE=ocbrain-test/b02-missing:none` (an image that does not exist locally) the control test fails with `harness: the image … is not present locally and TC-16 never pulls images (addendum A3)` and the daemon log has 0 lines mentioning pull, resolve, registry or manifest during the run; for contrast, a plain `docker run --rm <that image> true` made the daemon send `HEAD https://registry-1.docker.io/v2/…/manifests/none` and fail in `POST /images/create`, while `docker run --pull never` gave `No such image` and no such log line. (3) Stale statements: see the §19 addendum and the §18.2 B2 row, §18.3, §18.6, §18.7; the `docker_backend.py` module docstring no longer says C2's isolation is "real and tested" (C2 is FAIL).

**Skips.** Without a reachable Docker daemon (`docker` absent from `PATH`) the run gives `1 passed, 2 skipped` and both skips carry the reason `requires a reachable Docker daemon`; the pure-logic admission test still runs.

**Other checks.** `python3 -m mypy --explicit-package-bases --ignore-missing-imports core/sandbox/backends/docker_backend.py tests/core/sandbox/test_docker_backend.py`: no issues in the 2 changed files. The same run over the whole of `core/sandbox` and `tests/core/sandbox` reports 5 errors in two files B02 did not touch (`core/events/event_stream.py`, 2; `tests/core/sandbox/test_contracts.py`, 3): pre-existing, not part of this batch. `python3 scripts/check_drift.py`: 15 of 15 PASS (rerun after this document was written, see below).

### 21.5 Limits of this evidence

- The identity is the kernel's network-namespace inode as read through `/proc`; it is meaningful only between namespaces that exist at the same moment. TC-16 therefore keeps all four sandboxes running (and checks that their init pids did not change) while it compares. It says nothing about identity reuse after a namespace is destroyed.
- Four concurrent sandboxes of two shapes (no network; `allowed_hosts`) were exercised. This is not a scaling result, and sandboxes created through other paths or with other policy fields were not enumerated.
- `SandboxRequest` has no network-mode field, so a request cannot change the mode; the mutations above are faults in the backend, not something a caller can do. The test would catch such a fault only while the sharing sandbox's peer is alive at the same time (mutation 2 shows the shared-namespace case).
- `NamespaceBackend` already claims `NET_NAMESPACE` on its own evidence and is unaffected.
- Nothing here tests reachability: whether a sandbox can talk to the host or to another sandbox is the subject of B01's red suite, not of TC-16.
- Image pulling outside TC-16 is unchanged and was not audited here: `DockerBackend`'s own `docker create` carries no `--pull never` (its image is resolved from local `RepoDigests` at construction, so it is present unless removed in between), and the A9 test at `docker run … ocbrain-test/base:local` predates B02. Neither is in B02's scope.

### 21.6 Effects and what B02 did not do

**Effects.** `_CAPS` is 8 of 12 (the seven of §17.8 plus `NET_NAMESPACE`). `check_admission()` still rejects a request that sets `allowed_hosts`, now on the `NETWORK_ALLOWLIST` check (reason "policy names allowed_hosts, which this backend does not enforce"). A1's import-time paired-claim invariant holds (`NETWORK_ALLOWLIST` is not claimed) and its three tests pass unchanged; its prerequisite `NET_NAMESPACE` now exists, which is necessary and not sufficient for ever claiming `NETWORK_ALLOWLIST` again. §17.3, §17.8, the §18.2 A1 row, the §18 capability-surface bullet and §18.8 were updated to say so; the §18 matrix statuses and the §19.4 tally were not changed.

**What B02 did not do.** No topology change, no `admission.py` change, no `NETWORK_ALLOWLIST`, no change to C2, no change to the B01 suite or its markers, no debt closed or registered (`KNOWN_ISSUES.md` and `CURRENT_STATE.md` untouched), no provisioning artifact, no security gate claimed. **Next (as written on 2026-10-16: not started, each needing the user's go):** B03, B05 (H2 study), B04, then DG-1 and DG-2. *Update, 2026-10-18:* the user's ruling of 2026-10-17 authorized B03 once B02 was resolved, and B03 was then done (§22); B05, B04, DG-1 and DG-2 still each need the user's go.

## 22. B03: capacity and IPv6 guard primitives, inert (October 18 2026)

**Scope of this section.** Evidence record (ruling OD-6) for batch B03 of the `sandbox-network-isolation` workstream (`docs/architecture/sandbox-network-isolation-master-specification.md` §16 B03, test case TC-14 of §14, invariants INV-7 and INV-8). B03 adds two files and changes nothing that exists, apart from this document: the new module `core/sandbox/backends/_sandbox_network.py` and the new test file `tests/core/sandbox/test_sandbox_network_guards.py`. Byte-identical to `b01-base` (`e2266603cf215c301af4a6b47124b44730d41f0f`): `admission.py` (`cf704293cc2c0df9325d9436aa2b96462e8c0658`), `contracts.py` (`ee5f3fc4559c5b2e1527b0bc2e6a2eb05897f5f9`), `_net_proxy.py` (`c603deaa8ac6e79bdffb7d6799416f300ae96df6`), `docker_backend.py` (`70a4e0dfcc7f8e6d29e72d31ab46a1cbb74ef865`), `test_docker_backend.py` (`4503eb327d6fd69c3691b715a83b86434127cc3d`) and `test_network_isolation_contract.py` (`abcf31df43e6287c2d05935d33f2dd4399942603`).

**Status vocabulary (PROJECT_INSTRUCTIONS §0.3).** The two primitives and TC-14 are **IMPLEMENTED** and **VERIFIED** at unit level, for the scope stated below. **The guards are inert: nothing calls them, so INV-7 and INV-8 are NOT ENFORCED BY THE PRODUCT.** Gate G4 (TC-13 and the lifecycle tests) and gate G6 (TC-14 together with TC-15) are **not earned**: TC-13 needs a real daemon and a capacity probe implementation, TC-15 needs an IPv6-capable host, and neither exists yet. No `SandboxCapability` changed (`_CAPS` is still 8 of 12), DEBT-039 and DEBT-040 stay open, C2 stays FAIL, A1 stays BLOCKED, `NETWORK_ALLOWLIST` stays withdrawn, the B01 suite is untouched and still red for its documented reasons, and the closure tally of §18/§19.4 (22 PASS / 1 FAIL / 3 BLOCKED / 1 UNVERIFIED / 1 EXCEPTION ACCEPTED) is unchanged.

### 22.1 What B03 delivers

| Item | Where | What it is |
|---|---|---|
| `MAX_CONCURRENT_SANDBOX_NETWORKS = 29` | module constant | The product ceiling of ruling OD-5, a `Final[int]`. A limiter cannot be built above it: raising it needs a new ruling |
| `CapacityProbe` | `Protocol` with `probe() -> int` | The interface a start-up or provisioning probe implements. **No implementation** (measuring capacity means creating networks, which is out of scope) |
| `effective_limit(result)`, `resolve_effective_limit(probe)` | functions | `min(29, probe result)`. A probe that raises, or returns a bool, a non-int or a negative number, is a `SandboxNetworkCapacityProbeError` (chained from the original error); the ceiling is never assumed. A result of 0 gives a limit of 0 |
| `NetworkSlotLimiter`, `NetworkSlot` | classes | A counting limiter: `reserve(owner)` takes a slot before a network is created or raises `SandboxNetworkCapacityError(limit, in_use, owner)` and changes nothing; `release(slot)` returns True once and False on every later call (so a double `destroy()` cannot open the limit), rejects a slot of another limiter with `ValueError`; `from_probe(probe)`; `limit`, `in_use`, `available`. One `threading.Lock`; critical sections are O(1) and do no I/O |
| `Ipv6Sources`, `proc_ipv6_sources()`, `evaluate_ipv6()`, `enforce_ipv6_guard()` | dataclass and functions | The §9 detection over three injectable callables: `OFF` only if the ipv6 sysctl directory is absent (while `/proc/sys/net` is present) or `disable_ipv6` is 1 for both `all` and `default`; `ON` if either is 0; anything else, including any unreadable or unrecognised value or any exception, is `UNKNOWN`; ON wins over UNKNOWN. `enforce_ipv6_guard()` raises `SandboxIPv6RefusedError` unless OFF |
| Structured log records | logger `ocbrain.sandbox.network` | One record per decision (INV-9): `sandbox_network_capacity_refused` and `sandbox_network_ipv6_refused` at WARNING, `sandbox_network_capacity_probe_failed` at ERROR, the rest at INFO or DEBUG, each with the facts as a dict under `record.sandbox_network_event` |

The module is a **leaf** (standard library only) and **inert**: two tests pin both properties.

### 22.2 Review against B03's own acceptance criteria

| Criterion (§16 B03) | Evidence | Status |
|---|---|---|
| Baseline: the B00 base branch | Branch `sandbox-network-isolation/b03-capacity-ipv6-guards` from `sandbox-network-isolation/b01-base` = `e2266603…` (the merge of PR #84), verified on the remote immediately before branching | Met |
| Scope: new module with the counting limiter and the constant | `NetworkSlotLimiter`, `MAX_CONCURRENT_SANDBOX_NETWORKS` | Met |
| Scope: the capacity probe interface | `CapacityProbe`, `effective_limit`, `resolve_effective_limit` (no implementation, by design) | Met |
| Scope: the IPv6 detection and decision function with injectable sources | `Ipv6Sources`, `evaluate_ipv6`, `enforce_ipv6_guard` | Met |
| Scope: not wired into `create()` | `test_nothing_in_core_imports_the_guard_module_yet` (AST scan of `core/` for imports and string references to the module) passes; `docker_backend.py` is byte-identical to the base | Met |
| Out of scope: network creation, rules, canary, wiring | None present; no Docker call, no subprocess, no file write in the module | Respected |
| Files: the new module; new unit tests | Exactly those two, plus this document (inside the OD-7 boundary) | Respected |
| Requirement §8: the limit, the effective limit `min(29, probe)`, reservation before create, release after confirmed removal, a defined error | Constant and limiter as above. "Reservation before create" and "release after confirmed removal" are **usage contracts of the API** (documented, and the limiter keeps an unreleased slot counted): the primitive cannot see a network, so whether `create()` honors them is **UNVERIFIED until B11**. The defined error exists but is **not** in the `DockerBackendError` family (see 22.5, item 1) | Met, with one interpretation to confirm |
| Requirement §9: the detection matrix, refuse by default | Matrix tested in 20 cases (absent, 1, 0, unreadable, malformed, mixed); anything that is not OFF is refused | Met |
| Tests: TC-14 | `test_tc14_*`: the 20-case matrix is run twice (once on `evaluate_ipv6`, once on `enforce_ipv6_guard`), plus read-order and "nothing else is asked" tests and the real procfs sources against a temporary tree | Met |
| Tests: limiter unit tests (limit, release, concurrent reservation without exceeding) | Limit, refusal without residue, release, idempotent release, foreign slot, never-released slot stays held; concurrency: 64 threads on a limit of 5 give exactly 5 grants; 16 threads of 300 reserve/release rounds never hold more than the limit; 32 threads releasing one slot release it once | Met |
| Acceptance: unit tests pass | 112 passed (22.3) | Met |
| Acceptance: mypy clean | No issues in the two files (22.3) | Met |
| Acceptance: no import cycle | Leaf test (every import is standard library) and a fresh-interpreter import of the module and of `docker_backend` in both orders | Met |
| Acceptance: `check_drift.py` green | 15 of 15 PASS | Met |
| Invariants INV-7, INV-8 | The primitives that INV-7 and INV-8 need exist and are tested. **Enforcement does not**: it begins when B11 wires them | Primitives supported; invariants not enforced |
| Risk: if DG-1 selects a mechanism with no per-sandbox networks, the capacity portion must be reconciled first | Reconciliation duty recorded in 22.6; the module says so in its docstring | Carried |
| Resulting state: two inert, tested guards | As described | Met |

### 22.3 OD-6 record

| Field | Value |
|---|---|
| Final commit SHA | Code and tests: `b74bbdd3fdaa4bf71cc0d25ce43578e029e5e29c` (blobs `_sandbox_network.py` `4edbbe56ad9eb6b5708a838208fd82162e882864`, sha256 `aff7ea59686764969f52bbabdaa5beece9b3ba20f41427a466760d7bbbbc3064`, 440 lines; `test_sandbox_network_guards.py` `730e27caf7e67b48580284a3991cc3966e4ce817`, sha256 `4bfa8834aa9213cd35f76e2b52adf4236dea9e9cc2472600fb7fba9611fbb214`, 682 lines). A later commit on the branch records this section and changes only this document |
| Branch and base | `sandbox-network-isolation/b03-capacity-ipv6-guards`, based on `sandbox-network-isolation/b01-base` = `e2266603cf215c301af4a6b47124b44730d41f0f` (merge of PR #84; tree `fc1dda9ae768d6c4a9809331781ba5cd04ae00b5`) |
| Host fingerprint | Linux `6.18.44-fc-v139`, 2 CPUs; Docker 29.8.2; `iptables v1.8.10 (nf_tables)`; Python 3.13.16 (GIL build); pytest 9.1.1, pytest-asyncio 1.4.0, anyio 4.15.1; mypy 2.4.0; test image `ocbrain-test/base:local` `sha256:ce6ff6bac67827e3678f33b9270cc595315f3b0876bb745306d40b887549eb89`. The kernel was booted with `ipv6.disable=1` (`/proc/cmdline`); `/proc/sys/net` exists and `/proc/sys/net/ipv6` does not (the same F26 condition as in the studies) |
| Environment adjustments the verdict depends on | Those of §20.2 and §21.3 for the Docker-dependent part of the full-suite runs (`python3` a direct symlink, `NO_PROXY`/`no_proxy` unset for pytest, `iproute2` and `gcc-multilib` installed). **The B03 tests themselves need none of them: no Docker, no root, no firewall, no network, no environment variable** |
| Provisioning state | **Not provisioned**; irrelevant to this batch. `OCBRAIN_SANDBOX_NETWORK_PROVISIONED` was unset and is not consulted |
| Exact commands (evidence of record) | `env -u NO_PROXY -u no_proxy python3 -m pytest tests/core/sandbox/test_sandbox_network_guards.py -p no:cacheprovider -q`; the full directory `OCBRAIN_SANDBOX_DOCKER_IMAGE=ocbrain-test/base:local env -u NO_PROXY -u no_proxy python3 -m pytest tests/core/sandbox -p no:cacheprovider -q` with the Docker daemon started in the same shell call; `python3 -m mypy --explicit-package-bases --ignore-missing-imports core/sandbox/backends/_sandbox_network.py tests/core/sandbox/test_sandbox_network_guards.py`; `python3 scripts/check_drift.py` |
| Result (2026-10-18, clean committed tree at `b74bbdd`) | **New tests:** 112 passed (0.77s with `PATH=/nonexistent`, i.e. no `docker` binary at all); 40 further runs, 112 passed each; 25 runs with two busy-loop processes on the 2 CPUs, 112 passed each (`19:57:56Z` to `19:59:25Z`). **Full directory:** 273 passed, 8 xfailed in 107.46s (`19:54:00Z` to `19:55:49Z`) and again 273 passed, 8 xfailed in 97.57s (`19:55:58Z` to `19:57:36Z`); the baseline on `b01-base` is 161 passed, 8 xfailed, and the difference is exactly the 112 new tests. `test_network_isolation_contract.py` alone: 5 passed, 8 xfailed in 21.07s (unchanged). **mypy:** no issues in the 2 files. **Drift:** 15 of 15 PASS. The tree was clean before and after every run |
| Cleanup and baseline check | 0 containers and 4 Docker networks (`bridge`, `host`, `none`, `ocbrain-sandbox-net`) before and after both full runs. `iptables-save` (lines not starting with `#` or `:`, counters stripped, sha256 first 12 characters; a method different from §20.2's and §21.3's, so the digests are not comparable with theirs): **`c3506dfe607b` before and `bb4344e48d2e` after the first full-suite run, and identical before and after the second** (37 lines each; both dumps were saved and `diff` is empty). The B03 tests touch neither Docker nor the firewall, so this is not a result of B03; it is the **same pattern** as the unexplained observation of §21.3 (a change in the first full-suite run, none in the repeat). The dump of the state before the first run was not kept, so what changed is still not known. It remains an unexplained environment observation, not evidence either way |
| Reproduction artifacts | The commands above and the committed files. The mutation harness (a scratch script, not in the repository) applies each mutation in 22.4 to one line or block, runs the new test file and restores the file with `git checkout`; it asserts a clean tree before and after |

### 22.4 Checks that the tests can fail

Nineteen scratch mutations, each applied to the committed tree, each run against the new test file, each restored with `git checkout` with a clean tree asserted afterwards (none committed). **All 19 were caught.**

| Mutation | Fault class | Failing tests |
|---|---|---|
| M1 reserve without the lock, yielding between check and add | check-then-act race | 2 |
| M1b reserve without the lock, no yield | check-then-act race | 1 to 2 (caught in 23 of 23 runs; detection of a missing lock without a yield is probabilistic under the GIL, which is why the concurrency tests run at a 1 microsecond switch interval) |
| M2 the effective limit has no ceiling | limit above 29 | 5 |
| M2b the effective limit ignores the probe | limit not host-validated | 6 |
| M3 a failing probe falls back to the ceiling | silent fail-open | 5 |
| M3b a negative probe result is accepted | malformed probe | 2 |
| M4 `release` always reports True | double release looks successful | 3 |
| M4b a foreign slot is not rejected | cross-limiter release | 1 |
| M4c a limiter can be built above the ceiling | ceiling not enforced | 3 |
| M5 an unreadable `disable_ipv6` is treated as fine | IPv6 fail-open | 12 |
| M6 absence is trusted without checking `/proc/sys/net` | "procfs not readable" read as "IPv6 off" | 8 |
| M7 absence through `os.path.isdir` | a permission error read as "absent", i.e. as off | 1 |
| M8 UNKNOWN takes precedence over ON | wrong reason, same refusal | 4 |
| M9 the guard returns instead of raising | no refusal | 18 |
| M9b a `0` is read as off | IPv6 fail-open | 14 |
| M10 the module imports from this repository | leaf property | 1 |
| M11 wired with a cycle (`docker_backend` imports the guards, the guards import `DockerBackendError`) | import cycle | collection error (`ImportError`) |
| M12 wired without a cycle (`docker_backend` imports the module) | accidental wiring | 1 |
| M13 the capacity refusal is not logged | INV-9 | 1 |

The inertness pin first failed on the unmodified tree, usefully: `docker_backend.py` already contains `_ensure_sandbox_network()`, which a plain substring match took for a reference to the module. The pin now matches the module name as a whole identifier, and a check of the pattern on five strings (including that one) passed.

### 22.5 Interpretations and findings to confirm

1. **The defined error and the `DockerBackendError` family.** §8 says a request beyond the limit "raises a defined error (`DockerBackendError` family)". `DockerBackendError` lives in `docker_backend.py`, which B11 will import this module from; importing it here would form an import cycle the moment the guards are wired, and B03's own acceptance requires no import cycle. The errors therefore derive from `RuntimeError` (as `DockerBackendError` does) under `SandboxNetworkGuardError`, and `create()` is expected to surface them as `DockerBackendError` at the wiring boundary (for example `raise DockerBackendError(str(exc)) from exc`). **This is an interpretation, not a quiet satisfaction of the sentence**: until B11 an error raised by the guards is not an instance of `DockerBackendError`. Reopen if the user wants the literal subclass (the alternative is to move `DockerBackendError` into a leaf module and re-export it from `docker_backend`, a change to `docker_backend.py` that B03's file list does not include).
2. **"Absent" is read as "off" only when `/proc/sys/net` is present.** The specification's wording would treat a missing `/proc/sys/net/ipv6` as off even when procfs is not mounted, in which case the absence proves nothing. This narrows the rule in the refusing direction only; the case is UNKNOWN.
3. **The detection rule is weaker than its name suggests (finding, not changed).** The kernel's own documentation of `conf/all/disable_ipv6`, as proposed in the 2021 documentation patch "doc: networking: ip-sysctl: Document conf/all/disable_ipv6 and conf/default/disable_ipv6" (read as a mailing-list posting, not as the current `ip-sysctl` page, which could not be fetched), says that reading it "does not have any particular meaning", that it "does not say whether IPv6 support is enabled or disabled", and that it can read 1 while some interface has `disable_ipv6` set to 0 and IPv6 addresses configured; `conf/default/*` applies to interfaces created afterwards. So `all` = 1 and `default` = 1 (the rule of §9, implemented exactly) does not prove that no existing interface has IPv6; `default` = 1 is what governs the sandbox networks created later. §9 also requires that sandbox networks are created with IPv6 disabled and validated (B11, TC-08), which is the stronger control. The question of whether the host-level rule should additionally require every `conf/<interface>/disable_ipv6` to be 1 is a change to the specification and is **not made here**; it needs a ruling, and it matters for B11 and B14.
4. **The procfs layout is not observed on this host.** `conf/all/disable_ipv6` and `conf/default/disable_ipv6` under `/proc/sys/net/ipv6` come from the kernel documentation; this host has no `/proc/sys/net/ipv6` (it boots with `ipv6.disable=1`). The real-kernel `ON` and `OFF`-by-value branches are exercised only against injected sources and a temporary directory tree; the real host reading gives `OFF` ("the kernel exposes no ipv6 sysctl directory"), which is the absent branch. TC-15 and B14 are where a real IPv6 kernel is read.
5. **The limiter counts reservations, not networks.** It is an in-process counter. It does not ask the daemon how many networks exist, it starts at zero in a new process, and a controller that is killed and restarted forgets its slots while the labeled networks remain. INV-7 is a statement about networks that exist, so the wiring batch must (a) share one limiter instance across the backend, (b) reconcile it with the labeled networks at start-up (the reaper of §10, TC-11) and (c) run TC-13 against a real daemon. None of that is B03's.
6. **Probe failure raises; it does not mean "limit 0".** A probe that cannot run is an error that stops limiter construction (fail closed with a distinct, named reason), not a limit of 0 that would refuse every sandbox with a capacity message that is false. A host that really can hold none gives a result of 0 and a limit of 0. A probe result above 29 is clamped to 29 by `min`; the ceiling is not exceeded and a warning is not raised for it.
7. **The procfs reads are synchronous.** `proc_ipv6_sources()` does up to three small reads of procfs; from async code the guard must be called through `asyncio.to_thread`. Noted in the module docstring for B11.
8. **The inertness pin is temporary by design.** `test_nothing_in_core_imports_the_guard_module_yet` fails the moment anything in `core/` references the module. B11 replaces it with its wiring tests in the same change.

### 22.6 Limits of this evidence, and the reconciliation duty

- Unit level only. TC-13 (the effective limit against a real daemon, the next request refused with no residue) and TC-15 (an IPv6 listener from a sandbox) were not run and are not claimed; the capacity probe has no implementation, so the figure 29 was **not re-measured**, and no Docker network was created by B03.
- Concurrency evidence is in-process threads on a 2 CPU host under CPython 3.13 with the GIL; a free-threaded build was not tested. The limiter is synchronous and is not awaited; its use from `asyncio` code is a plain call and was not exercised under an event loop.
- Everything about IPv6 is **UNVERIFIED** in the sense of §9: no host with IPv6 was available, and the unit tests prove the decision logic, not that a sandbox cannot reach a `::`-bound listener.
- **Reconciliation duty (second review, point 4).** B03's capacity portion presumes per-sandbox networks. If DG-1 selects a mechanism that does not use them, the capacity portion must be explicitly reconciled before B11 continues. H2 as currently specified also uses per-sandbox networks, so today B03 is a guard against silently reusing an assumption. Nothing in this section pre-decides DG-1.

### 22.7 Effects and what B03 did not do

**Effects.** `core/sandbox/backends/_sandbox_network.py` and its tests exist; nothing else changed. No import, no call, no runtime behavior of `DockerBackend`, `NamespaceBackend` or `check_admission()` differs from `b01-base`.

**What B03 did not do.** No wiring, no network, rule, canary or capacity probe implementation, no change to `docker_backend.py`, `admission.py`, `contracts.py` or `_net_proxy.py`, no new `SandboxCapability`, no change to C2, A1, the B01 suite or its markers, no debt closed or registered (`KNOWN_ISSUES.md` and `CURRENT_STATE.md` untouched), no security gate claimed. **Next (each needing the user's go, none started):** B05 (H2 study), B04, then DG-1 and DG-2; B11 and B12 only after DG-1 and, for B11, B10.

### 22.8 Addendum, 2026-10-26: two defects found by running the real classes, and what was re-verified

Appended. §22.1 to §22.7 are the record as of 2026-10-18 and are not edited; where this addendum differs from them it says so. Nothing here rules on Q34(1) to (4), DEC-46, AMEND-IPV6-1, the INV-8 route or scope, topology, the capacity unit, probe assignment or the endpoint contract.

**Defects found on `664330927ad43f31f67fbddf8ae5a35e561a8685` by executing the real classes (not by reading), and fixed in `e865b159a153b0b53d8e11a5eb5309034e53fbbe`.**

| ID | Defect | Found by | Effect | Fix |
|---|---|---|---|---|
| D-1 | `SandboxNetworkCapacityError` and `SandboxIPv6RefusedError` could not be copied or pickled: their `__init__` signatures do not match `self.args` (the message), so `copy.copy`, `copy.deepcopy` and `pickle` raised `TypeError` / `AttributeError`. `SandboxNetworkCapacityProbeError` was unaffected | Running those calls on instances | The worker pool, webhook process and task runner are separate processes (project runtime model), so a refusal re-raised across one would become an unrelated error. No in-process safety property was lost | `__reduce__` on both classes, rebuilding through the real constructor and carrying `__dict__` (`add_note` notes). Signatures and the `SandboxNetworkGuardError` hierarchy are unchanged |
| D-2 | `evaluate_ipv6` called `raw.strip()` outside any guard. A `read_disable_ipv6` source returning a non-`str` (`None`, `int`, `bool`, `list`, `object`) raised a bare `AttributeError` instead of classifying UNKNOWN. `bytes` was already UNKNOWN | Injecting sources that return those values | The result was never OFF (the fail-closed property held), but the docstring's "anything else is UNKNOWN" did not, and the error escaped `SandboxNetworkGuardError` | An `isinstance(raw, str)` check; a non-text value is UNKNOWN ("unrecognised value of type X", the type name rather than `repr`, so an arbitrary `__repr__` cannot raise inside the guard) |

A first probe of D-2 built its sources wrongly (booleans where callables are required) and printed UNKNOWN for every row for the wrong reason. It was discarded; the evidence for D-2 is the second probe with correctly shaped sources. The module docstring also now says that the IPv6 rule is a conservative precheck of the controller's own network namespace and is not by itself enforcement of INV-8; it states that the mechanism and scope are not decided here.

**Verification of `5b02185a4b64025b037a130af404050aaf2b0b5a` (the fix plus one added test), clean tree.** Module sha256 `43272848735a5c3a51b7d374d6453c8f237c9936f17648c6bac24033c9fc4d0c` (476 lines); test file sha256 `f9902051d26456910c26f9df9e789957ffae885b86993ddaea694a86451acdf8` (853 lines).

| Check | Command (from the repository root) | Result |
|---|---|---|
| Focused tests | `python3 -m pytest tests/core/sandbox/test_sandbox_network_guards.py -q -p no:cacheprovider` | 172 passed on Python 3.13.16 and on 3.12.3 (112 before; 60 new). Run on the unmodified `6643309`, the first 59 new tests gave 45 failed, 126 passed |
| Type check | `MYPYPATH=. python3 -m mypy [--strict] --explicit-package-bases --follow-imports=silent <the two files>` | Clean, default and `--strict`, on 3.13 and 3.12. Plain `mypy <path>` fails in this checkout ("contains `__init__.py` but is not a valid Python package name") because of the checkout directory name |
| Drift | `python3 scripts/check_drift.py` | Exit 0 |
| Mutation | 27 scratch mutations (the 19 of §22.4, the 8 below) | All caught. The first run caught 26 of 27: a `__reduce__` that rebuilds the base class instead of `type(self)` survived because no test used a subclass; a test was added |
| Package | `python3 -m pytest tests/core/sandbox -q -p no:cacheprovider` | 255 passed, 1 failed, 85 skipped. No Docker daemon was reachable, so the Docker-dependent tests were skipped ("requires a reachable Docker daemon"); this is not comparable with §22.3's run, which had a daemon |

The one failure, `tests/core/sandbox/test_allowed_hosts.py::test_allowed_host_is_reachable_through_the_proxy` (`NamespaceBackend`, "Connection refused"), fails identically on the unmodified `6643309` and on the base `e2266603cf215c301af4a6b47124b44730d41f0f` in this environment. It is not in `D10_KNOWN_ENVIRONMENTAL_FAILURES.txt`, B03 does not touch it, and it was neither changed nor added to any list. Its cause is the `NO_PROXY` and `no_proxy` environment variables set in this environment: with both unset it passes on the unmodified base and on the candidate (§22.9.1; this sentence originally said the cause was not established). The new mutations: `__reduce__` removed from each class, state dropped from each, rebuild through the base class, the non-text guard removed, a non-text value ignored (fail open), a non-text value coerced with `str()`. Supplementary, not a repository gate: `ruff` and `bandit` report nothing new (three `ruff` default findings, two of them the deliberate fail-closed `except Exception`, are unchanged from `6643309`).

**Not verified, and why.**
- **Docker-side behavior.** No daemon was reachable in this session (the socket paths exist; no `dockerd` or `containerd` process; `docker version` could not connect) and none was started: starting one changes bridge and firewall state of the host, which was not authorized. TC-13, probe-by-creation, ambiguous-create recovery, daemon identity and the H2 capacity figure were not re-measured and stay as in §22.6.
- **IPv6.** The kernel of this session's host (observed as `6.18.44-fc-v153` on 2026-10-26 and again, unchanged in these respects, as `6.18.44-fc-v165` on 2026-10-27) has `ipv6.disable=1`, `CONFIG_IPV6=y` and `CONFIG_MODULES` not set, so IPv6 module autoload cannot happen here and this host says nothing about a modular kernel. TC-15 and TC-15b need an IPv6-capable host.
- **Static analysis and CI on this exact tree.** None exists. The repository's workflows trigger on pushes to `main`, `h2/**` and `integration/**` and on pull requests to `main`; the PR targets `sandbox-network-isolation/b01-base`. The API reports 0 workflow runs and 0 check runs for the branch head. Code-scanning default setup is configured (Python, Actions), but this integration received HTTP 403 on its alerts, so no result is available.

**Documentation re-read on 2026-10-26 (primary Docker pages and one kernel commit).**

| Source | What it supports | Not stated, or limits |
|---|---|---|
| `docs.docker.com/engine/network/drivers/none/` | "Within the container, only the loopback device is created." "No IPv6 loopback address is configured for containers using the `none` driver." | Reachability of the host or of other containers, and any caveats, are not stated |
| `docs.docker.com/engine/network.md` | Built-in `default-address-pools`: `172.17.0.0/16`, `172.18.0.0/16`, `172.19.0.0/16` (size 16 each), `172.20.0.0/14`, `172.24.0.0/14`, `172.28.0.0/14` (size 16), `192.168.0.0/16` (size 20). That is 31 subnets (1+1+1+4+4+4+16). "The default pools use large subnets, which limits the number of networks you can create." | The figure 29 (ruling OD-5) is therefore a property of pool configuration and of the networks already present, not a Docker constant, as specification §8 says. 31 blocks less the two networks already present during study F8 (§8: "with two networks already present"; which two is not restated here) is 29, with exhaustion at the 30th: consistent with the reported figure. Arithmetic from documentation; the figure was not re-measured |
| `docs.docker.com/reference/cli/docker/` | `--context` and `DOCKER_CONTEXT` each "(overrides `DOCKER_HOST` env var and default context set with `docker context use`)"; "Command line options override environment variables"; `DOCKER_CONFIG` is documented | `--host` against `--context`, and `--host` against `DOCKER_CONTEXT`, are not stated. The last 6,390 characters of the page were not read |
| `docs.docker.com/engine/manage-resources/contexts/` | "The environment variable overrides the context set with `docker context use`." | No precedence is stated for `DOCKER_HOST` against `DOCKER_CONTEXT`, `--context` or `--host`; `DOCKER_CONFIG` is not mentioned |
| `docs.docker.com/reference/cli/docker/system/info.md` | `docker info` prints `ID`, `Name`, `Server Version`, `Docker Root Dir`, `Security Options` (examples) | The page does not say `ID` or `Name` identifies a daemon uniquely, shows no rootless value, and lists no address pools |
| Kernel commit "[NET]: socket family using RCU" (2006) | `if (net_families[family] == NULL) request_module("net-pf-%d", family);` under `CONFIG_KMOD`: the loader is asked for an unregistered socket family | A 2006 commit, not a current kernel; the enclosing function and the `ipv6` module alias were not confirmed; applicability to any production host is unverified |

Correction to the decision pack that this reading prompts (the pack is not a repository file): its statement that the Docker documentation "states no precedence" among the endpoint overrides holds for the contexts page only; the CLI reference page states partial precedence as above.

### 22.9 Addendum, 2026-10-30: three further defects, test gaps, documentation cautions, and what was re-verified

Appended. §22.1 to §22.8 are the record at their dates; the only edit to them is the one sentence of §22.8 named in 22.9.1. **The guards are still inert: INV-7 and INV-8 are not enforced by the product, G4 and G6 are not earned, no `SandboxCapability` changed, PR #86 is not merged, and nothing here is a merge recommendation or a ruling.** Nothing here rules on any item named in 22.9.6.

**Code state described here:** `35c13c3dfb16beda32d005661ad238fe842b5d64` (the fixes), `b70e887117778bb7ff10e201b2eaffe7239a07c0` (module cautions and two more tests; no logic change from `35c13c3`), `5e06c1abc4c6aae4800e2f376e3df7a4a377a217` (one more test; the module is byte-identical to `b70e887`), `0c28972d2830b9cc7cc8d60b1b7a4b7ce9b08bb2` (three test pins, see 22.9.3; test-only, the module is still byte-identical to `b70e887`) and `b6253926daaf1e3f277ea3395dd2795e6f6ee527` (the module's docstring and comments reworded, and one test assertion added, see 22.9.3 and 22.9.4; the code of the module is unchanged: its AST with docstrings removed is identical to that of `b70e887`), on top of `aa99505cb46eaf93d5dfe3b56018401fa773a3c5`. A later commit records this section and changes only this document.

| File at `b625392` | git blob | sha256 | Lines |
|---|---|---|---|
| `core/sandbox/backends/_sandbox_network.py` | `ac1543a1a3896607e016267f964f5f2df6d92c3e` | `a5e2615b677c3cb787847661f22e22f0651ccdf758865111885477491a2126ad` | 541 |
| `tests/core/sandbox/test_sandbox_network_guards.py` | `fd1e622c0902f7ed497b84e66b1360de3c65f776` | `fdb36894ac7f73aa3a7f4c0133df90475373b3abdd2db1616be29a96ec48f37e` | 1329 |

#### 22.9.1 Corrections to the record

| Where | Was | Now |
|---|---|---|
| §22.8, the paragraph on `test_allowed_hosts` | "its cause was not established here" (edited in place) | The cause is the `NO_PROXY` and `no_proxy` variables set in this environment. With both unset, `tests/core/sandbox/test_allowed_hosts.py` gives 4 passed on the unmodified base `e2266603…` and on the candidate; with them set it fails identically on both (§22.8). §22.3 already lists "`NO_PROXY`/`no_proxy` unset" among the environment adjustments |
| §22.8, "`ruff` and `bandit` report nothing new" | no versions | `ruff` 0.17.2 (default rules; the repository has no `ruff` configuration, so none of this is a repository gate) and `bandit` 1.9.4. On `aa99505`: 3 `ruff` findings in the two files (2 deliberate fail-closed `except Exception` as `BLE001`, 1 `PLW1510` on a `subprocess.run` in a test). On this head: none. The deliberate catches now carry `# noqa: BLE001` with their reason and the test passes `check=False` |
| §22.2 and §22.3 (dated 2026-10-18), for the head described here | pin `test_nothing_in_core_imports_the_guard_module_yet`; 112 tests; a 20-row matrix; 19 mutations | superseded by the figures below: pin `test_nothing_in_the_repository_imports_the_guard_module_yet`, which scans every `.py` file outside `tests/`; 224 tests; a 22-row matrix; 68 mutants. The full-directory figures of §22.3 (273 passed, 8 xfailed) were taken on a host with a Docker daemon and are not comparable with any run in this section |

#### 22.9.2 Three further defects, found and fixed (tests first, in `35c13c3`)

Each was reproduced by running the real code on `aa99505` before any change, and the new tests failed there (22 for D-3, 4 for D-4, 4 for D-5).

| ID | Defect | Found by | Effect | Fix |
|---|---|---|---|---|
| D-3 | `evaluate_ipv6` read the two presence checks (`sysctl_net_present`, `ipv6_dir_present`) by truthiness. A falsy non-`bool` from `ipv6_dir_present` (`None`, `0`, `""`, `[]`, `b""`) counted as "directory absent", which is OFF, even when `disable_ipv6` read `0` for both scopes; a truthy non-`bool` from `sysctl_net_present` (`"no"`, `"False"`, `1`, an object) with the directory absent also gave OFF | Reported against `aa99505` by an independent review of that commit (not of this head), then reproduced by the author | The guard would admit while IPv6 is on, but only through an injected source that breaks its `bool` contract; `proc_ipv6_sources()` always returns a `bool`, and nothing calls the guard. The same fault class as D-2, on the other two sources | The two answers are compared with `is True` and `is False`; any other value is UNKNOWN ("the … check returned a NoneType, not a bool"). `Ipv6Sources` documents the contract |
| D-4 | `NetworkSlotLimiter.reserve` took the slot under the lock and then logged. A log call that raises propagated after the slot was taken: a `logging.Filter` that raises does this (`logging` swallows only failing handlers), as does an owner whose `__repr__` raises. The caller never received the slot, so nothing could release it and each such call shrank the limit for good | Same; the hostile-owner case was reproduced by the author on `aa99505` (two failed calls exhausted a limit of 2) | Needs a hostile logging setup (the default WARNING level does not exercise the DEBUG record) or a hostile owner object, which fails the log call at any level because the record is built from `repr(owner)` | The log call is wrapped: on any `BaseException` the slot is removed under the lock and the exception propagates. `release` already frees the slot before it logs |
| D-5 | An exception raised by an injected source or by the probe whose own `__str__` raises escaped `SandboxNetworkGuardError`: the f-string that formats the reason raised inside the `except` block | The author, while fixing D-3 and D-4; reproduced at four sites on `aa99505` (net check, ipv6-directory check, scope read, probe) | Still failed closed (an exception, never a pass), but "any exception is UNKNOWN" and "a failing probe is a `SandboxNetworkCapacityProbeError`" did not hold | `_describe_error` renders `TypeName: message` and falls back to `TypeName: <its message could not be rendered>`. It does not guard the rendering of the type name itself, nor of a `repr`; those residuals are in 22.9.4, and the module's wording is now "an `Exception` from an injected source is UNKNOWN", not "any exception" |

#### 22.9.3 Test gaps closed, and the mutant that proves each

The mutation harness is a scratch script, not in the repository: it applies one change to a committed tree, runs the guard tests, restores exactly the files it changed with `git checkout -- <path>`, and asserts a clean tree before and after. **68 mutants, all caught** on `b70e887`, again on `0c28972` and again on `b625392`: the 27 of §22.8 (two of them re-anchored to the changed code) and 41 new ones.

| Gap on `aa99505` | Change | New mutants (all caught) |
|---|---|---|
| The two presence checks were tested only with real `bool`s | Two matrix rows (an unexpected error from each check); 9 non-`bool` values through three tests; "only a real `bool` pair can give OFF by absence" | falsy `bool` accepted as absent; truthy non-`bool` accepted as present (each check); non-`bool` reported as OFF |
| The reason text of an unreadable net sysctl directory was never asserted | `"not readable"` is asserted | reason lost |
| Lock discipline was proven only by thread interleavings, which are probabilistic | `_LockCheckedSet` replaces the slot set and fails on any touch without the lock; it covers `reserve`, refusal, `release`, `in_use`, `available` and the give-back path | `in_use`, `available`, `release` and the give-back without the lock; each is caught by this one deterministic test and by nothing else |
| No test for a log call that raises | Leak test over `RuntimeError`, `KeyboardInterrupt` and `CancelledError`, with an unrelated holder that must keep its slot; an owner whose `__repr__` raises; a refusal test; a release test | no give-back; give-back only for `Exception`; give-back that clears every slot; give-back that swallows the exception; `release` that logs before freeing |
| No test for an exception with a broken `__str__` | three sites and the probe | the helper unprotected; each site formatting the raw exception |
| Real procfs reads: only injected failures for undecodable bytes and `NotADirectoryError` | Two tests on real files | `NotADirectoryError` as absent; `errors="ignore"` on the read |
| Round-trip tests used equal numbers (`limit == in_use`) | Distinct numbers; message and owner asserted | field swap; message order; owner dropped from the message |
| Log tests counted records | Event, level and `in_use` of each record pinned in order | each level and field changed |
| `expected.value in str(info.value)` was always true for ON (`"on"` is inside "isolation") | The phrase `IPv6 is <state> on this host` is asserted | message that always says unknown; message without the reason |
| The inertness pin scanned `core/` only | Scans every `.py` outside `tests/` and non-code directories; an unparseable file is searched as text; the scan has its own test; it asserts it saw more than 100 files | import or string reference in `main.py` |
| No check that the module stays free of dynamic imports or generated code, or that `__all__` is complete | Two tests | `__import__`, `importlib`, `eval`; an unexported public name; a dropped name; a duplicated name |

Two more tests pin statements added to the module docstring: an `async def probe` is refused as a probe error, and a copied slot cannot release the original.

**Round 3 (`0c28972`, test-only).** The independent review of `aa99505` came with a 117-mutant script of its own. Run against `0c28972` (a patched copy of that script, because 12 of its anchors name text that the round-2 fixes changed): **99 killed, 6 survived, 12 could not be applied**. Those 12 and two variants were re-written by hand against the current text (`r1`, `r3`, `r4`, `r6`, `l8` for `release` and for the give-back, `l20`, `i13` to `i16`, `i18`, and the `b2` hardening undone for each of the two presence checks): **14 of 14 killed**. Two survivors of the earlier run were closed by new pins; one of the 14 needed a tighter assertion first.

| Survivor on `cae8694` | Pin added in `0c28972` | Mutant it now kills |
|---|---|---|
| `b8`: the logger renamed to a child logger | `test_every_guard_event_is_logged_under_the_one_documented_logger` asserts `ocbrain.sandbox.network` on every guard record from all five event families | logger renamed |
| `b11`: scopes listed in reverse order in the ON reason | the reason of a zero in both scopes is asserted exactly, `disable_ipv6 is 0 for 'all' and 'default'` | order reversed |
| (found while porting) the net-sysctl check read by truthiness again | the reasons of a non-`bool` answer from either presence check are asserted exactly, so the contract-break wording cannot be replaced by the documented "not readable" wording | truthiness on the net check |

The 6 survivors that remain are not defects, each for its own reason: `i8` (`rstrip("\n")` instead of `strip()`) is stricter, so a value with surrounding spaces reads UNKNOWN instead of OFF, which fails closed, and the kernel writes `0\n` or `1\n`; `i11` (`str(raw)`) is unreachable behind the `isinstance` check; `i33` (a trailing slash on the default sysctl path) gives the same `os.path.join` and `os.stat` result for a directory, which is all procfs has there; `w4` and `w5` (module name built at run time) are the static-pin residual of 22.9.4; `w10` (a comment that merely mentions the file) is a case where the pin must not trip, so surviving is the expected result.

**Round 4 (`b625392`: module docstring and comments, one test assertion).** An independent review of `19b8538` (not of this head) found no blocking defect and raised four accuracy points, all handled here and none changing the module's code: (1) this section said "223 tests" in one place and "224" in another, now 224 throughout; (2) the `Ipv6Sources` docstring and two comments said any exception, or any failure of an injected source, is read as UNKNOWN, which holds for an `Exception` and not for the cases in the first new bullet of 22.9.4, so the wording was narrowed and the cases recorded; (3) the interrupt window of `reserve` and the transient over-count were undocumented, now the last two new bullets of 22.9.4 and one module caution for the wiring batch; (4) a mutant that built the slot without its `owner` survived, because nothing asserted `NetworkSlot.owner` or the owner of the release record, and `test_reservations_and_releases_are_logged` now asserts both (the mutant is killed). The module's code is unchanged: `ast.dump` of `b625392` and of `b70e887` compares equal once docstrings are removed (the one `b70e887` module blob is also the module of `0c28972` and `19b8538`).

#### 22.9.4 Residuals recorded, not changed

- A **refusal whose log call raises** propagates the logging exception instead of `SandboxNetworkCapacityError` or `SandboxIPv6RefusedError`. State is unchanged, so it fails closed, but it is outside the guard hierarchy. Not changed: making `_emit` swallow errors would be silent exception swallowing, which the project forbids; the wiring boundary in B11 can translate any exception.
- The **inertness pin is static**. It cannot see a module name built at run time (`importlib.import_module("a" + "b")`) or a reference in a file that is not `.py`.
- A **`str` subclass with a raising `strip()`** returned by a source escapes the hierarchy; `str.strip()` also removes Unicode whitespace (`"\x1c1"` reads as `1`). The kernel emits neither.
- **Hostile type names and reprs escape the hierarchy.** An exception whose metaclass makes `type(error).__name__` raise (from an injected source or the probe, in `_describe_error`); a probe result whose `__repr__` or type name raises (`effective_limit`); a scope read that returns a non-`str` whose type name raises, or a `str` subclass whose `__repr__` raises. Each is an exception, never a pass, and each needs an injected source or probe that breaks its contract in this way; the kernel and `proc_ipv6_sources()` cannot produce one, and nothing calls the guard. `aa99505` let the same cases through. Not changed: guarding them would add rendering helpers for a source that is already outside its contract. Found by the independent review of `19b8538`. The module's earlier wording "any exception is read as UNKNOWN" was narrowed to "an `Exception`" (22.9.3, round 4).
- **An interrupt can still leak a slot.** A `KeyboardInterrupt` or a task cancellation that lands in `reserve` after the lock is released and before the `try` that guards the log call leaves the slot held while the caller never saw it; the limit is then lower for good, which is the refusing direction. Reproduced by the independent review (`sys.settrace` injection) on `aa99505` and on `19b8538`, so it is not a regression. CPython cannot close such a window without masking signals. B03 does not close it; the wiring batch (B11) decides how an interrupt there is handled. Recorded as a module caution.
- **A failing log call causes a transient over-count.** Between taking the slot and giving it back, a concurrent `reserve` can be refused although the slot is about to be returned. The error is in the refusing direction and the window is one log call.
- `effective_limit` accepts an `int` subclass: for an `IntEnum` member at or under the ceiling it returns the member, and a limiter built with it keeps the member as `limit` (observed).
- The refusal text for state ON reads "IPv6 is on on this host" (wording only; a test pins the phrase).
- A round-tripped refusal does not keep `__cause__` or the traceback (as with stock exceptions), and a subclass with a different constructor signature does not copy.
- `test_proc_sources_on_this_host_agree_with_a_direct_look` depends on the host; where `/proc/sys/net/ipv6` exists its last branch asserts only that the state is an `Ipv6State`. This host has no such directory.

#### 22.9.5 Verification of the code at `b625392`

| Check | Command (from the repository root) | Result |
|---|---|---|
| Focused tests | `env -u NO_PROXY -u no_proxy python3 -m pytest tests/core/sandbox/test_sandbox_network_guards.py -q -p no:cacheprovider` | 224 passed on Python 3.13.16 and on 3.12.3 (the system `/usr/bin/python3.12` with the packages of a virtual environment); also with `-W error::RuntimeWarning` |
| Types | `MYPYPATH=. mypy [--strict] --explicit-package-bases --follow-imports=silent <the two files>` (mypy 2.4.0) | Clean, default and strict |
| Lint, security | `ruff check` (0.17.2, the copy in the virtual environment; the `ruff` on this host's `PATH` is 0.16.8), `bandit` (1.9.4) on the module | `ruff`: all checks passed on both files. `bandit`: no findings |
| Mutation | the harness above | 68 of 68 caught on `b625392`; clean tree before and after. The reviewer's script (patched copy): 99 of 117 killed, 6 survived, 12 not applicable; the 14 ports: 14 of 14 killed (22.9.3). The mutant that dropped the slot's `owner` (from the review of `19b8538`) is killed by the assertion added in round 4 |
| Drift | `python3 scripts/check_drift.py` | Exit 0, 15 of 15 PASS (run on the head that carries this section) |
| Whole suite, in CI order | A mirror of the `tests` job of `.github/workflows/ci.yml`: system Python 3.12.3 with `requirements.txt` installed, `NO_PROXY`/`no_proxy` unset, `pytest tests/ -q --tb=short`, then `scripts/ci_test_gate.py` with the D10 list. Run on an export of `b70e887`, in groups of files that each fit one call (the first attempts to run it as a single background process were killed before finishing). `b625392` differs from `b70e887` in `test_sandbox_network_guards.py`, in the docstrings and comments of the module (its code is identical, see 22.9.3) and in this document only, and a search of `tests/` and `scripts/` found no other test that reads any of them as data (four sandbox tests name this document in a docstring); the group of files that contains the guard tests was run again on an export of `b625392`: **339 passed, 85 skipped, `scripts/ci_test_gate.py` exit 0**. The other groups were not re-run on `b625392` | At `b70e887`: 2315 collected: **2188 passed, 41 failed, 85 skipped, 1 xfailed**. The 85 skips are the Docker-dependent tests (no daemon was reachable) |

**The 41 failures, and why they are not B03's.** This environment's proxy refuses `huggingface.co` (HTTP 403 on the tunnel), and every failure is a test that needs the embedding model. 21 are in the D10 list. The other 20 are not in the list: `test_context_scope_security.py::test_planner_worker_scopes_long_term_memory_save_and_dispatch` (1), `test_module_factory_security.py` (2), `test_planner_capability_migration.py` (6) and `test_planner_worker.py` (11). **Each of those 20 was run on the unmodified base and failed identically** (same files, same counts, node by node for `test_planner_worker.py`). Consequences: in this environment the gate script fails on the base and on the candidate alike for the same reason; whether it passes where `huggingface.co` is reachable is **UNVERIFIED** (no workflow ran for this head); the D10 list is not changed here (that is not B03's to widen); the 21 listed failures were not re-run on the base.

**A second environmental effect, same on base.** Run under a virtual-environment interpreter outside the sandbox's visible filesystem, 8 tests in `tests/core/sandbox/test_namespace_backend.py` fail (`FileNotFoundError` from `execvp` in `_ns_init.py`); the failing set is identical on `e2266603…`, on `aa99505` and on this head, and all pass under the system interpreter. **`tests/core/sandbox` on the code at `b625392`: 308 passed, 85 skipped, on Python 3.12.3 and on 3.13.16** (no Docker daemon was reachable, so the Docker-dependent tests were skipped; not comparable with §22.3).

#### 22.9.6 Identifiers used in §22.8 and here

None of these is a ruling. **No decision named below has been made by the user.**

| Identifier | Defined in | Meaning, and state |
|---|---|---|
| Q34(1) to Q34(4) | `handoff.md` on the remote branch `handoff/sandbox-network-isolation-v4` at `7b99cbb7e0b61164181ed8533272cca269dfda09` (§5 row Q34) | Four B03 items for the user: (1) the errors are not `DockerBackendError` subclasses (§22.5 item 1), (2) "absent" means off only when `/proc/sys/net` is present (item 2), (3) the §9 rule is implemented as specified although the kernel documents that reading `conf/all/disable_ipv6` has no particular meaning (item 3), (4) the limiter counts reservations, not networks (item 5). Numbering differs from §22.5: Q34(4) is item 5. **OPEN** |
| DEC-42 to DEC-45 | the same file (§10) | The assistant's recorded decisions behind Q34(1) to (4) (DEC-45 also cites §22.5 item 6). "Settled" there is the assistant's own bookkeeping, not a user ruling |
| DEC-46 | the same file (§10) | The inertness pin is temporary and B11 replaces it with its wiring tests (§22.5 item 8). Not part of Q34. Not acknowledged by the user |
| "the decision pack" | Not in the repository: an assistant-authored proposal document for the user's decisions (DG-1, DG-2, Q34). Revision 1 sha256 `98f6813babdf19400819e1f58781a8967eb2571124dd0c394161c2213b625a76`; revision 2 sha256 `6e76e97b67154f321d84be0542d57a61773595c8c5e04543fe4cc7f63c757d42` | Every recommendation in it is a **PROPOSAL**. It was delivered to the user separately. If it is to be preserved with the repository, that is the user's call |
| AMEND-IPV6-1 | decision pack D.3 | A proposed evidence-tier amendment to specification §9 for B11 and B14. **PROPOSED, NOT ACCEPTED.** B03 does not implement it |
| TC-15b | decision pack G.4 | A proposed false-negative test for hosts that the §9 rule calls OFF while an interface has IPv6. **PROPOSED**; not in the specification's test catalogue; against the current detector it is expected to fail by design, so it cannot be a PR #86 test |

## 23. B04: the network-isolation contract run against `NamespaceBackend` (December 13 2026)

Status words in this section follow the project vocabulary. **VERIFIED** means a command was run and its output is recorded in §23.6; **INFERRED** means read from code or derived, not run; **NOT TESTED** means the batch did not look.

### 23.1 The subject, and what main contains

Ruling OD-14 (owner, 2026-12-11) fixes the subject: the `NamespaceBackend` at the B01 base, pinned to base SHA `e2266603cf215c301af4a6b47124b44730d41f0f` and these blobs: `core/sandbox/backends/namespace_backend.py` `533e86d30b841fa7a17a10c5f5b93d6007de70c6`, `admission.py` `cf704293cc2c0df9325d9436aa2b96462e8c0658`, `_net_proxy.py` `c603deaa8ac6e79bdffb7d6799416f300ae96df6`. **VERIFIED (2026-12-12):** `sandbox-network-isolation/b01-base` (`ee4294b`, the merge of PR #86) descends from that SHA and carries those three blobs unchanged; B04 is cut from `ee4294b`. B04 does not audit main's file.

The two implementations, kept apart:

| | Implementation A: `main` (`566b770`) | Implementation B: B01 base (`ee4294b`) |
|---|---|---|
| `namespace_backend.py` blob | `b058fd7f` | `533e86d3` |
| `contracts.py` blob | `57dbffdd` (no `NETWORK_ALLOWLIST` member) | `ee5f3fc4` |
| `admission.py` blob | `e82c243a` (rejects any non-empty `allowed_hosts`) | `cf704293` (admits it when the backend advertises `NETWORK_NAMESPACE` and `NETWORK_ALLOWLIST`) |
| Network behavior | deny-all `--net`; `allowed_hosts` unsupported | named netns + veth /30 in `10.200.0.0/16` + host-side `AllowlistProxy`; advertises `NETWORK_ALLOWLIST` |
| `_net_proxy.py` | absent | present |
| Commit `1b61b69` (DEBT-023) | **not an ancestor** (`git merge-base --is-ancestor`, exit 1) | ancestor |
| Commit `1cc2afa` (AF_ALG/AF_VSOCK block, CVE-2026-31431) | **not an ancestor**; main's `_seccomp.py` (`090c8c50`) contains zero `AF_ALG` references | ancestor; `_seccomp.py` `fab3d883` |
| Commit `dacc769` (DEBT-022 seccomp denylist) | ancestor | ancestor |

Discrepancies between documents and code, **VERIFIED by the commands above and not corrected by B04** (B04 may not edit `KNOWN_ISSUES.md` or the specification; both go to the owner in the decision packet):

1. `KNOWN_ISSUES.md` on main records DEBT-023 as resolved by `1b61b69`. That commit is not on main; on main `allowed_hosts` is still rejected at admission. The resolution exists only on the B01 base lineage.
2. `KNOWN_ISSUES.md` on main records the CVE-2026-31431 mitigation (`1cc2afa`) as applied. It is not on main's `_seccomp.py`. (CVE: NVD `nvd.nist.gov/vuln/detail/cve-2026-31431`; Debian tracker `security-tracker.debian.org/tracker/CVE-2026-31431`.)
3. DEBT-040 on main says the F6 mechanism was seen on a `NamespaceBackend` that "claims `NETWORK_ALLOWLIST`". That is true of Implementation B only. Specification §12 ("advertises `NETWORK_ALLOWLIST` on main") and the B04 row's "main's `namespace_backend.py`" carry the same mismatch.
4. The F24 scratch probe (`sandbox-b3-host-firewall-supplement-study.md`, A.E8) put the study branch on `sys.path` over `sandbox-fabric` `1b829fc`, so it exercised Implementation B although its docstring says "on main".

No runtime caller: `git grep -nE 'NamespaceBackend|namespace_backend' <tree> -- '*.py' ':!tests'` returns only comments and docstrings on both `origin/main` and `ee4294b`. Nothing outside the tests instantiates the class on either tree. **INFERRED** from that search; it is not a proof that no dynamic import exists.

### 23.2 What B04 delivers

One new file, `tests/core/sandbox/test_network_isolation_contract_namespace.py`; no production file changed (spec §15). It imports B01's probes, host-side observers, violation classes and marker-inspection helper unchanged and adds only the NamespaceBackend adapters: the sandbox view (from the backend's own handle state, cross-checked against `ip addr` and `ip netns list`, as `test_allowed_hosts.py` already introspects it), the host baseline (netns, veth links, `ocbrain-sandbox-ns-*` cgroups, firewall without counters) and a host gate with one stated skip reason.

| Case | Meaning | Marker | Outcome on a passing host |
|---|---|---|---|
| `test_tc17_tc01_…` | TC-01 equivalent: a `0.0.0.0` TCP host listener must be unreachable through the gateway | strict xfail, `raises=Debt040Violation` | XFAIL: reached |
| `test_tc17_tc02_…` | TC-02 equivalent, UDP | strict xfail, `raises=Debt040Violation` | XFAIL: datagrams delivered |
| `test_tc17_f24_…` | F24 scratch probe as a committed case; also pins that the backend still advertises `NETWORK_ALLOWLIST` and that the host sees the peer address equal to the sandbox's own `/30` address | strict xfail, `raises=Debt040Violation` | XFAIL |
| `test_tc17_tc03_…` ×4 vectors | TC-03 equivalent: handed port, scan, CONNECT, plain HTTP from sandbox B to sibling A's proxy | none | PASSED: A's proxy is not reachable |
| `test_tc17_sandboxes_of_different_processes_get_disjoint_gateways` | addressing precondition across processes (finding B04-F1) | strict xfail, `raises=AllocationCollisionViolation` | XFAIL: same gateway |
| 6 meta-tests | classification and marker typing, skip reason, python gate | none | PASSED, need no host |

How a case proves it ran: the host setup connection reaches the `0.0.0.0` listener and not the `127.0.0.1` one; the sandbox's own proxy answers `403` to a disallowed name (a working network path); the loopback-bound listener stays unreachable through the gateway (negative control); the sandbox's report and the host listener's observation must agree (a disagreement is a `HarnessError`); and the host returns to its start-of-test baseline (a leak is a teardown error). A probe that does not run is a `HarnessError`, never absorbed by a marker (`raises` is a specific class; the violation is raised only by the contract assertion, after the controls). The marker is **unconditional**, unlike B01's: `OCBRAIN_SANDBOX_NETWORK_PROVISIONED` concerns the Docker host firewall and says nothing about `NamespaceBackend`.

### 23.3 Results and findings

**F6 reproduces on Implementation B (VERIFIED).** A sandbox created with `allowed_hosts` reaches a TCP service and a UDP socket bound to `0.0.0.0` on the host through its gateway (`10.200.x.1`), and the host sees the connection from the sandbox's own address (`10.200.x.2`); a `127.0.0.1`-bound listener is unreachable. This is the DEBT-040 mechanism, now on `NamespaceBackend` by contract test and not only by scratch probe. The capability `NETWORK_ALLOWLIST` is advertised and not contract-verified (INV-5).

**B04-F1, new, candidate id (VERIFIED).** `_alloc_subnet` draws each sandbox's `/30` from a counter that lives in one process. Two processes that each own a `NamespaceBackend` both allocate `10.200.0.1/30`. In the recorded scratch run (preserved, §23.6) sandbox A (process 1) and sandbox B (process 2) shared gateway `10.200.0.1`, and B's own proxy was unreachable from B's netns (`OWN_CONTROL: ERR TimeoutError`); the host then has two interfaces with the same address and prefix. **B was not able to reach A's proxy** by any of the four vectors in that run. That is the direction the duplicate connected route breaks, and it was the only direction tested through `NamespaceBackend`. **The opposite direction (A, the first-created sandbox, towards B's proxy) was not tested.** A hand-built replica of the addressing, run on 2026-12-14 after an independent review raised it (§23.9), **OBSERVED** that A reaches a listener bound to the shared gateway address while B reaches none. So B04-F1 is **a candidate cross-sandbox reach (DEBT-039 class), not only an availability failure**: **INFERRED** at backend level, because the replica is plain `ip(8)` and sockets, not `NamespaceBackend`. The committed case asserts only what the backend run observed (equal gateways). The runtime has several processes (PI §3), so a second process owning a backend is a realistic configuration. No debt row exists for it; the id `B04-F1` is a candidate for the owner or a `KNOWN_ISSUES.md` PR (B04 does not register it).

**Sibling-proxy reachability within one process: not reachable (VERIFIED).** Four vectors, each with its controls, all passed. The probe can detect a reachable proxy: in a scratch mutation where B's "sibling" endpoint is B's own proxy, all four vectors reported reachability (`A_TCP=CONNECTED`; CONNECT `200`; plain HTTP `200`; the scan listed the endpoint). The sibling case is evaluated, not assumed: the per-sandbox `/30`, with no default route in the netns, prevents it.

**B04-F2, new, candidate id (observed instance VERIFIED; breadth INFERRED).** `NamespaceBackend.run` builds the sandbox environment from `dict(os.environ)` (`namespace_backend.py:311`). The observed effect: on this host `NO_PROXY`/`no_proxy` made `tests/core/sandbox/test_allowed_hosts.py::test_allowed_host_is_reachable_through_the_proxy` fail (`urlopen error [Errno 111] Connection refused`) because the in-sandbox client bypassed the proxy for `127.0.0.1`; with both variables unset for the pytest process the file passes (`4 passed`). It is the environment adjustment already recorded in §20.2 and §21.3. The consequence beyond that instance is read from the code and not run: every variable of the host process reaches code running in the sandbox. Whether that is intended is a design question for the owner.

**Environmental failures, separated from product failures.** (i) A9 `test_a9_af_vsock_socketcall_bypass_is_mitigated_by_the_container_deny_rule` fails with `INFRASTRUCTURE_ERROR` (`could not resolve digest for 'alpine:3'`: no Docker daemon on this host); it fails by design when its prerequisites are missing and is unrelated to B04. (ii) `NO_PROXY`, above. (iii) The interpreter: the first run failed 9 tests because `sys.executable` was a virtualenv interpreter outside `/usr`, which the jail does not mount (a symlink through `/etc/alternatives` does not resolve inside the chroot either); the recorded runs use `/usr/bin/python3.12` with the dependencies on `PYTHONPATH`. The new file's gate requires a `python3` whose real path is under `/usr` and otherwise skips.

**Not tested by B04.** Network isolation only. The filesystem jail, the capabilities held by the in-sandbox process, environment confidentiality beyond the instance above, resource limits under attack, and the seccomp denylist's completeness were outside the batch and are **NOT TESTED**; nothing in this section is a statement about them.

### 23.4 Host gate (OD-15) and the preflight

A read-only fingerprint and a functional preflight ran on the session host before any test. All eleven functional checks passed, with identical before/after snapshots: `unshare` of user/mount/pid/uts/net; memory limit, swappiness and `pids.max` written and read back; process placement in both cgroups; `pids.max=1` refused a fork (`EAGAIN`); cgroup cleanup; netns + veth create, configure and delete; `libseccomp.so.2` load. (The first preflight run reported snapshot drift from the `/run/netns` mount that `ip netns add` creates once and leaves; a second run is identical. The first run's failed `pids.max` check was a defect in the check, a shell `if` around a refused fork, fixed in the second.)

**Whether this host satisfies "a disposable Linux VM" is the owner's call.** Facts: kernel `6.18.44-fc-v1607` (a Firecracker guest: `rdinit=/process_api -- --firecracker-init` on the command line, root filesystem `ext4 /dev/vda`, PID 1 `process_api`, no `/.dockerenv`), Ubuntu 24.04.5, uid 0, cgroup v1 `memory` and `pids` mounted and writable. Against that, `systemd-detect-virt` prints `docker` because `/run/systemd/container` contains `docker`; the image appears to have been built from a container image. The session environment is ephemeral. The evidence is not a hosted-CI skip and not a Codespace.

### 23.5 Hosted CI consequence, and an owner decision (authorized 2026-12-16, applied)

On a hosted runner (non-root) the gate fails and the 8 NamespaceBackend identities skip with the single reason `requires root, unshare, iproute2 (ip netns add), writable cgroup v1 memory and pids controllers, and a python3 under /usr`: the two TC-17 cases, the four TC-03 vectors, the F24 case and the addressing case; the 6 meta-tests pass. `scripts/ci_junit_manifest.py` treats an unlisted skipped testcase as red, and enrolment means editing `tests/ci/pytest-execution-manifest.json` and the pin tests in `tests/test_ci_junit_manifest.py` (the enrolment commit `750fce0` did both for B01). Neither file is in spec §15's list for B04. **B04 did not edit them.** The PR's hosted `tests` job is therefore expected to be red at the manifest step, for this stated reason and no other. Decision for the owner: authorize a follow-up enrolment (8 `env-skip` entries with the reason above) or accept the red. Skip identities were generated by forcing the gate off (an `ip` stub that exits 1) and reading the JUnit XML, not by a hosted run.

**Update 2026-12-16.** The owner authorized the enrolment. The 8 identities and the exact reason were then read from the hosted run's own manifest report (run 49567521025, head `529b103`), and enrolled as `env-skip` entries (manifest version 0.3.0) with the pin tests updated (26 skips, 112 entries). Residual: on a host that passes the gate, four of the eight xfail strictly (TC-01, TC-02, F24 and the addressing case), and a `SKIP` entry accepts only a pass or the exact skip. That would turn the manifest step red by design, which is the intended signal when a hosted runner first runs them.

### 23.6 OD-6 record

| Field | Value |
|---|---|
| Final commit SHA | `9c5564a9030dbdb37879029c079be7b3842815f2` (the test commit; blob `2d5a2df7bc72e81e58b9dd9d430e4140b37182de`, sha256 `c816eea05360f702005b62fa80e0a7ede8b9f87877a1c8d08cfa620e2875152b`, 820 lines). The commit that records this section follows it and changes only this document |
| Branch and base | `sandbox-network-isolation/b04-namespace-f6-audit`, from `sandbox-network-isolation/b01-base` = `ee4294babd0f43e9410192be8ab79fd1d1d91a88` |
| Host fingerprint | Linux `6.18.44-fc-v1607` x86_64, Ubuntu 24.04.5, uid 0; Python 3.12.3 (`/usr/bin/python3.12`); pytest 9.2.0, pytest-asyncio 1.5.0, anyio 4.16.0 (the pins of `tests/ci/ci-constraints.txt`); iproute2 6.1.0 (installed in this session with `apt-get`; it was absent); util-linux 2.39.3; iptables v1.8.10 (nf_tables); Docker CLI 29.10.1 with no reachable daemon |
| Environment adjustments the verdict depends on | `NO_PROXY` and `no_proxy` unset for pytest; the test interpreter is `/usr/bin/python3.12` with `PYTHONPATH` pointing at a virtualenv's `site-packages` (a virtualenv interpreter is not visible in the jail); `iproute2` installed; the host has no `ipv6` sysctl directory (`ipv6.disable=1`), so **B04's verdict covers IPv4 only** and IPv6 behavior of `NamespaceBackend` is NOT TESTED (§23.9) |
| Exact command (evidence of record) | `env -u NO_PROXY -u no_proxy PYTHONPATH=<venv>/lib/python3.12/site-packages /usr/bin/python3.12 -m pytest tests/core/sandbox/test_network_isolation_contract_namespace.py -v -rxXs -p no:cacheprovider`, on the clean committed tree at `9c5564a` |
| Result | `10 passed, 4 xfailed` in 24.10 s, 24.05 s and 24.57 s (three runs, 2026-12-13 `14:52:03Z` to `14:53:20Z`); the 4 xfails are TC-17/TC-01, TC-17/TC-02, F24 and the addressing case; the 10 passes are the 4 TC-03 vectors and the 6 meta-tests. Under `--runxfail` the three F6 cases fail with `Debt040Violation` and the addressing case with `AllocationCollisionViolation`, with the messages in the test file's format |
| Directory result | `tests/core/sandbox` with `NO_PROXY` unset: **328 passed, 85 skipped, 4 xfailed, 1 failed** (the A9 infrastructure failure, §23.3). The same directory without the new file: 318 passed, 85 skipped, 1 failed. With `NO_PROXY` inherited (the session default) one more test fails (`test_allowed_host_is_reachable_through_the_proxy`, §23.3). The pre-existing NamespaceBackend files (`test_namespace_backend.py`, `test_allowed_hosts.py`, `test_seccomp.py`, `test_net_proxy.py`) passed on this host with `NO_PROXY` unset (one seccomp test skips: this kernel has no `AF_ALG`) |
| Static analysis | `mypy --explicit-package-bases --follow-imports=silent` on the new file, default and `--strict`: no issues. `python3 scripts/check_drift.py` on the tip (`9c5564a` plus this document): exit 0, DRIFT-01 to DRIFT-15 all PASS |
| Cleanup and baseline check | Host digest (firewall non-comment lines, links, netns, `ocbrain-sandbox-ns-*` cgroups) `d4523922803e` before and after the three runs and after the full directory; `host_baseline` also asserts this at the end of every host case |
| Reproduction artifacts | The command above and the committed file. The scratch mutation and the two-process scratch experiment are not committed: the second became the addressing case; the first is described in §23.3 (output: `handed_port` `A_TCP=CONNECTED`, `scan` `SCAN_OPEN=<own endpoint>`, `connect_method` `A_CONNECT=HTTP/1.1 200 Connection Established`, `plain_http` `A_PLAIN=HTTP/1.0 200 OK`). The two-process scratch output: sandbox A `gw=10.200.0.1`; sandbox B `gw=10.200.0.1`, `OWN_CONTROL=ERR TimeoutError`, `A_TCP/A_CONNECT/A_PLAIN=ERR TimeoutError`, `SCAN_OPEN=''`; no residual netns or links |

### 23.7 Interpretations to confirm

1. **A new module instead of parametrizing B01's file.** B01's fixtures are Docker introspection; the new module reuses its probes and observers unchanged so B01's evidence-bearing code is untouched. Spec §16 says "the suite from B01"; a reviewer who wants one file can move the cases.
2. **TC-03 carries no marker** because the run shows the contract holds in one process; the meta-tests enforce "no marker" there in the same way they enforce "strict and typed" elsewhere. A future reach would fail the case as `Debt039Violation`.
3. **B04-F1 is asserted narrowly** (equal gateways) and carries a candidate finding id, because no debt row covers it and inventing one is the owner's call. §23.9 records the direction that was not tested and a replica that suggests a reach.
4. **Branch name.** The task proposes `sandbox-network-isolation/b04-namespace-f6-audit`; the 2026-12-11 ruling's packet pattern is `integration/sandbox-network-isolation/<packet>`. The proposed name was used, which gives the PR into the base `pull_request` CI and not push CI.
5. **TC-04 (raw frames) has no NamespaceBackend equivalent here**: the in-sandbox process is not given the raw-socket capability of the netns's owning namespace in this design (INFERRED from the namespace layout, not run), and spec §16 asks for TC-01 to TC-03 equivalents.

### 23.8 What B04 did not do

It changed no production file, did not choose DG-2, did not touch `KNOWN_ISSUES.md`, the specification, the frozen sandbox-fabric documents or the CI manifest, did not run Docker-dependent tests (no daemon), did not install firewall rules or change host networking beyond the per-test netns/veth/cgroup objects the backend itself creates and removes, and did not merge anything.

### 23.9 Addendum (2026-12-14): review of B04-F1 and of the verdict's limits

An independent review of this section and the test file raised the points below. Each was checked before it was written here.

| Point | Check | Result |
|---|---|---|
| B04-F1's reach direction | A replica of the addressing: two netns/veth pairs given the same `10.200.0.1/30` in creation order A then B, two listeners bound to `10.200.0.1` (one standing for each sandbox's proxy), a TCP connect from each netns. The script is below; it uses plain `ip(8)` and sockets and never imports the backend | **OBSERVED.** The host's route to `10.200.0.2` leaves through A's veth. A reached both listeners; B reached neither (timeouts). A could therefore reach a listener bound to the shared gateway that belongs to B, and B's real proxy would enforce B's allowlist for A. **INFERRED** for the backend itself; no `NamespaceBackend` case tests this direction, because it needs both processes alive at once and a command channel into the first (the committed holder/prober pair cannot do it). A remediation for F6 that keys a rule on the veth would not stop it, since `10.200.0.1` is local on both veths. Unique addressing is a precondition for any B30 remediation |
| `ipv6.disable=1` was called irrelevant | On an IPv6-enabled host a new netns resets IPv6 settings to defaults (kernel documentation; observed in the B03 register's experiment A), so the veth pair gets link-local addresses and an F6 variant over IPv6 can exist. B03's guard is not applied to `NamespaceBackend`, and an IPv4 veth rule would not cover it | The earlier wording is withdrawn. B04's verdict is IPv4 only; IPv6 is NOT TESTED and belongs in B30's scope |
| Withdrawal of `NETWORK_ALLOWLIST` as a way to close F6 | `create()` builds the proxied netns whenever `allowed_hosts` is non-empty, whatever `_CAPS` says (`namespace_backend.py`, `create` and `_setup_allowlisted_network`), and `check_admission` has no non-test caller on `main` or the base | Removing the capability removes the claim, not the path, for any caller that bypasses admission. After a withdrawal the case that asserts the capability is advertised fails hard, while the other xfail cases keep failing as marked, so the marker text "until DG-2 is executed" needs re-examination in B30 |
| Weaknesses in the committed cases | Read: the addressing case passes whenever the two gateways differ, with no check that the second sandbox's own proxy works; reading the holder's report has no timeout; the firewall comparison is skipped when `iptables-save` is unavailable; the host gate runs `ip netns add` once at import | **Confirmed by reading; not changed.** They do not make a case pass for the wrong reason on this host, but a pass would be weaker evidence than its name suggests. Listed for B30 |

**Replica script** (scratch, not part of the suite; run as root, `ip` in `PATH`, with the `NO_PROXY` variables unset; it removes its netns and links on exit; nothing remained afterwards):

```bash
set -u; LA=; LB=
A=ocbf1a; B=ocbf1b
cleanup() { kill $LA $LB 2>/dev/null; ip netns del $A 2>/dev/null; ip netns del $B 2>/dev/null; ip link del ocbf1ha 2>/dev/null; ip link del ocbf1hb 2>/dev/null; }
trap cleanup EXIT
mk() { ip netns add $1; ip link add $2 type veth peer name $3; ip link set $3 netns $1
  ip addr add 10.200.0.1/30 dev $2; ip link set $2 up
  ip netns exec $1 ip addr add 10.200.0.2/30 dev $3; ip netns exec $1 ip link set $3 up; ip netns exec $1 ip link set lo up; }
mk $A ocbf1ha ocbf1sa; mk $B ocbf1hb ocbf1sb
ip route get 10.200.0.2
# listeners in the host namespace, each bound to 10.200.0.1 (ports 18081 and 18082), each sends a label and closes
# probes: from netns A and from netns B, connect to 10.200.0.1:18081 and :18082 with a 3 s timeout
```

Output: `10.200.0.2 dev ocbf1ha src 10.200.0.1`; A to port 18081: `CONNECTED`; A to port 18082: `CONNECTED`; B to either port: `NOT REACHED TimeoutError`. (The listener and probe bodies are four-line Python socket snippets; the full script is preserved in the session scratch only. Re-create it from this description if it is needed.)

**What this addendum changes.** B04-F1 is reclassified from an availability finding to a candidate cross-sandbox reach pending a backend-level test. DEBT-039 and DEBT-040 are unchanged. Nothing else in section 23 changes.

## 24. B10: the host-rule provisioning script and its tests (December 17 2026)

Status words follow the project vocabulary. **VERIFIED** means a command was run and its output is recorded in §24.5; **INFERRED** means read from code or derived, not run; **NOT TESTED** means the batch did not look. Authority: the owner's instruction of 2026-12-16 09:19 UTC to "start B10", read as authorizing the bounded implementation of B10 (script, tests, documentation, branch, commits, push, PR), not the installation of firewall rules in a real host's network namespace. DR-1 (T-FW) and DR-5 (Q34-3, direction only) of the 2026-12-16 decision record are the governing decisions; both are ACCEPTED, neither VERIFIED.

### 24.1 What B10 delivers

`scripts/sandbox/provision_network_isolation.sh` (POSIX `sh`, ruling OD-4's path) with four modes and one argument:

| Mode | Effect | Privilege |
|---|---|---|
| `show` | prints the commands below | none |
| `install` | inserts DROP, then ACCEPT. Never deletes. A no-op if the layout is already canonical; completes an install that stopped after the DROP; refuses any other layout (exit 4) before changing anything | `CAP_NET_ADMIN` in the namespace edited |
| `verify` | exit 0 only if the pair is present once, ACCEPT as rule 1 and DROP as rule 2 (and the IPv6 DROP as rule 1 where the kernel has IPv6); exit 2 otherwise | same (listing needs it) |
| `remove` | deletes every copy, ACCEPT first, bounded at 16, then re-checks | same |

Exit codes: 0 ok, 1 usage or constant error, 2 verify failed, 3 preflight failed (tool missing, variant not `nf_tables`, no privilege), 4 a firewall command failed or the layout is not one `install` changes. The preflight for both address families runs before any change, so a refusal changes nothing.

**Exact rule text** (the constants are `OCB_SANDBOX_PROXY_PORT=3128` and `OCB_SANDBOX_BRIDGE_PREFIX=ocbsbx`, assigned unconditionally, so the environment cannot override them; the script reads no environment variable but `PATH`):

```
iptables -w -I INPUT -i ocbsbx+ -j DROP
iptables -w -I INPUT 1 -i ocbsbx+ -p tcp --dport 3128 -m addrtype --dst-type LOCAL --limit-iface-in -j ACCEPT
ip6tables -w -I INPUT -i ocbsbx+ -j DROP
```

The first two are the commands of spec §4.1 with `<PORT>` filled in; a test reads the fenced block from the specification and compares. The third is the **PROPOSED** IPv6 layer (register Q34-3, DR-5) and runs only where `/proc/sys/net/ipv6` exists, or where `/proc/sys/net` itself is unreadable (unknown is treated as present, DR-4). As listed by `iptables -w -S INPUT` (nf_tables 1.8.10, which adds `-m tcp`):

```
-A INPUT -i ocbsbx+ -p tcp -m tcp --dport 3128 -m addrtype --dst-type LOCAL --limit-iface-in -j ACCEPT
-A INPUT -i ocbsbx+ -j DROP
```

The rule text carries no destination, host name or allowlist input (S1) and is keyed on the ingress interface prefix (S2). The `--dst-type LOCAL --limit-iface-in` match is the one finding F28 makes mandatory; a mutation that removes it fails 13 cases (§24.6). The ACCEPT's own text contains no address.

`tests/core/sandbox/test_provision_network_isolation.py` (45 cases):

- **TC-05, always runs, no privilege (13 cases):** the rule text equals spec §4.1; no destination or host token; the script accepts a mode and nothing else (7 argument shapes, none reach iptables); constants defined once with the ruled values and an interface-name length bound; hostile environment variables change nothing; a corrupted constant is refused; and the deliberate pin below.
- **TC-20 logic layer, always runs (a stand-in `iptables` and `ip6tables` on `PATH`, 25 cases):** install order, idempotence, verify against six drifted layouts, install refusing four layouts, interrupted-install resume, remove leaving foreign rules, refusal of a legacy variant, of a missing privilege and of a missing tool, and the IPv6 branches (present, absent, unknown, `ip6tables` missing). **These show what the script does, not what iptables does.**
- **TC-20 real layer, root only (5 cases):** the same script against the real `nf_tables` `iptables` and `ip6tables` inside a throwaway `unshare --net` namespace. Install twice leaves exactly one pair with the literal lines above; removal restores the `iptables-save` baseline with foreign rules intact; `verify` gives 2 when the rules are absent, 0 when present, 2 with the ACCEPT deleted, 2 with a foreign rule in front and 2 after removal, and `install` on that drifted layout gives 4 and changes nothing; the preflight reports the kernel and tool variant; and the IPv6 rule's install, verify, drift detection and removal against the real `ip6tables`.
- **Meta (2 cases):** the script is executable POSIX `sh` at the ruled path (and `dash -n` parses it), and the skip reason names every prerequisite of the real layer.

**Deliberate pin.** `test_the_backend_defines_neither_shared_constant_yet` asserts that no module under `core/` mentions `ocbsbx` or `3128`. Spec S4 and TC-05 require the script's constants to equal the backend's, and the backend has none yet. B11, which adds them, makes this test fail and must replace it with the equality assertion; it is not to be deleted. *Update, 2026-12-20: B11 did so (§25.3 item 2). The `ocbsbx` half is now the equality test `test_s4_the_backends_bridge_prefix_equals_the_scripts`; the `3128` half remains as `test_the_backend_does_not_define_the_proxy_port_yet` until B12.*

### 24.2 What this evidence does and does not show

- The rules install, list in the expected form, verify, and remove in a throwaway namespace with the real tools. **VERIFIED**, §24.5.
- **Nothing here shows that the rules block anything.** A rule listing is not enforcement. TC-01 to TC-04, the canary (B12), and the Docker-level behaviour (the per-sandbox network, the proxy bound to its gateway, an `0.0.0.0`-bound host listener unreachable from a sandbox) are B11 to B13 and need a Docker host. **NOT TESTED** by the session host. *Update, later on 2026-12-17: §24.8 observes the blocking itself, with the real script's rules and a real Docker daemon, in a disposable VM; the B11 to B13 behaviour is still not built.*
- **The IPv6 rule is mechanics only.** The session host boots with `ipv6.disable=1`, so there is no `/proc/sys/net/ipv6`; the real IPv6 case selects the branch through a copy of the script whose `IPV6_SYSCTL_DIR` names an existing directory (the shipped script has no such knob; the test asserts the constant occurs exactly once). That `ip6tables` accepts, lists and removes the rule inside a namespace on this kernel, although IPv6 is disabled at boot, is **OBSERVED** and is new evidence for Q34-3. Whether the rule blocks IPv6 frames from a sandbox bridge on a kernel with an IPv6 stack was **NOT TESTED** here. *Update, later on 2026-12-17: §24.8 tests it on a real IPv6 kernel in a VM and observes the block.* Adopting the layer remains the owner's decision (DR-5).
- **A namespace is not the host.** The rules were exercised in a fresh namespace with an empty ruleset. The host's own ruleset was empty (digest `e3b0c44298fc`, the sha256 of the empty string), so the interaction of the two rules with Docker's own chains, `ufw`, `firewalld` or a non-empty `INPUT` policy is **NOT TESTED**, as is persistence across a reboot or a flush (the canary is the designed detector, OD-9).
- **The legacy variant is refused, not supported.** The refusal is tested against a stand-in that prints `(legacy)`; no legacy `iptables` was run.

### 24.3 Hosted CI consequence, and an owner decision

On a hosted runner (non-root) the gate fails and the five real-layer cases skip with the single reason `requires root, unshare and the nf_tables variant of iptables and ip6tables (rules are installed only inside a throwaway network namespace)`. Skip identities, first generated by forcing the gate off (a `PATH` without `iptables`) and reading the JUnit XML, and then confirmed by the hosted run recorded below:

```
tests.core.sandbox.test_provision_network_isolation::test_tc20_real_installing_twice_yields_exactly_one_rule_pair
tests.core.sandbox.test_provision_network_isolation::test_tc20_real_removal_restores_the_baseline_snapshot
tests.core.sandbox.test_provision_network_isolation::test_tc20_real_verify_is_non_zero_when_the_rules_are_absent_or_drifted
tests.core.sandbox.test_provision_network_isolation::test_tc20_real_preflight_reports_the_variant_and_kernel_for_the_evidence_record
tests.core.sandbox.test_provision_network_isolation::test_tc20_real_ipv6_rule_mechanics_with_the_real_ip6tables
```

`scripts/ci_junit_manifest.py` treats an unlisted skip as red, and enrolling them means editing `tests/ci/pytest-execution-manifest.json` and the pin tests in `tests/test_ci_junit_manifest.py`, neither of which is in B10's file list. **B10 did not edit them.** The PR's hosted `tests` job is therefore expected to be red at the manifest step if a hosted run skips these five, for this stated reason and no other. Decision for the owner: authorize an enrolment of five `env-skip` entries with the reason above (after reading the identities from the hosted run's own manifest report, as was done for B04), or accept the red. The owner's authorization of 2026-12-16 was for B04's entries and is not read as covering these.

**Hosted run (2026-12-17, run 50011702186, head `f6b73d8`).** `drift-and-ownership` and `typecheck-b03` passed. In `tests`, pytest reported `2826 passed, 31 skipped, 9 xfailed`, the gate on pytest's exit code passed, and the manifest check reported `RED (0 manifest entries, 5 unlisted outcomes, 0 report/manifest/environment/pending problems)`: the five identities above, each "unapproved skip" with exactly the reason above, and nothing else. The red is the one stated here. It has not been cleared, and nothing was added to the manifest.

**Update 2026-12-17.** The owner authorized the enrolment (the reply "authorised" to the question whether to add the five `env-skip` entries for the root-only B10 tests to the manifest and its pin tests). The five identities and the exact reason, as read from the hosted run's own report (run 50011702186 on `f6b73d8`, and again run 50012950102 on `65b9b2e`, each `RED (0 manifest entries, 5 unlisted outcomes, 0 … problems)`), were enrolled as `env-skip` entries (manifest version 0.4.0) and the pin tests updated (31 skips, 117 entries). Checked locally with the manifest checker: a JUnit from a non-root run (gate forced off) reports the five as `expected SKIP, observed SKIP -- skipped with the exact approved reason` and 0 unlisted outcomes, and a JUnit from a root run reports them as `observed PASS -- passed (an approved environmental skip may start to run)`, so enrolling them does not turn a root run red. Both CI test files: 228 passed, 2 failed, the same two `test_ci_workflow_config.py` cases that fail identically on the unchanged tree in this environment (`TestExecutionChecksSteps::test_both_checks_green_means_a_green_verdict` and `::test_an_unverified_a9_is_red_but_only_the_last_step_says_so`; the interpreter here is not the pinned toolchain, and the hosted runner passed them). **Hosted result on the enrolment commit `8a5f3af` (run 50087999697, job 154426267876):** `tests` green. pytest `2826 passed, 31 skipped, 9 xfailed`, the manifest check `GREEN`, and `drift-and-ownership` and `typecheck-b03` green; the PR's `mergeable_state` was `clean`. The 31 skips are the 26 previously enrolled plus these five.

### 24.4 Interpretations to confirm

1. **POSIX `sh`, not bash or Python.** The script runs on a minimal host and is the thing a human reads before running as root. It reads nothing but `PATH`.
2. **`verify` is strict about position.** Anything in front of the pair, including a rule a firewall manager inserts, makes it exit 2. That is a fail-closed signal and may be noisy on hosts with such a manager; coexistence is out of B10's scope.
3. **`install` never deletes.** Deleting by rule number is racy against another writer, so an unrecognised layout is refused and the operator runs `remove` then `install`.
4. **The IPv6 branch ships although it is PROPOSED.** DR-5 fixes the direction, not the layers. If the owner prefers it left out until a kernel with IPv6 is available, the change is the third command and the `host_has_ipv6` branches.
5. **Constants live in the script until B11.** See the pin in §24.1.
6. **Hosts without root.** B10's acceptance reads "both tests pass on a host with root". They pass on the session host, in a throwaway namespace. Whether that satisfies "a host" (as distinct from the D6 question of whether this host is a disposable VM) is the owner's call.

### 24.5 OD-6 record

| Field | Value |
|---|---|
| Final commit SHA | `3ed15d5f77bec86f577d4500345570b49102c13e` (script and tests; blobs `e488c00244b1b0dbeb28b51d2eea570381a95eca` for the script, 323 lines, sha256 `010fe3da48c8945c3ad4ddda383985d8621ac79fb2da626f33cecc4becf2771c`, and `4ed3c21cbe0190d0d671c8be107ad998e00fc0b2` for the test file, 688 lines, sha256 `ab9fc5f1f2219983f98de17ff5a32b1e139dae032c9327d5e771d80bc03c28c3`). The commit that records this section follows it and changes only this document |
| Branch and base | `sandbox-network-isolation/b10-provisioning`, from `sandbox-network-isolation/b01-base` = `b63c7188` (includes merged PRs #140, #141 and #147) |
| Host fingerprint | Linux `6.18.44-fc-v2771` x86_64 (a Firecracker guest), Ubuntu 24.04.5, uid 0; Python 3.12.3; pytest 9.2.0; iptables and ip6tables v1.8.10 (nf_tables); iproute2 6.1.0; util-linux 2.39.3; Docker CLI 29.10.1 with **no reachable daemon** (`/var/run/docker.sock` absent); no `/proc/sys/net/ipv6` (`ipv6.disable=1`) |
| Environment adjustments the verdict depends on | `NO_PROXY` and `no_proxy` unset for pytest; `/usr/bin/python3.12` with `PYTHONPATH` set to a virtualenv's `site-packages`; `iptables`, `ip6tables`, `unshare` and `iptables-save` on `PATH`; root |
| Exact command (evidence of record) | `env -u NO_PROXY -u no_proxy PYTHONPATH=<venv>/lib/python3.12/site-packages /usr/bin/python3.12 -m pytest tests/core/sandbox/test_provision_network_isolation.py -q -p no:cacheprovider -W ignore`, on the clean committed tree at `3ed15d5` |
| Result | `45 passed` in 5.05 s, 4.67 s and 4.85 s (three runs, 2026-12-17 `08:33:40Z` to `08:33:50Z`). With the real-layer gate forced off: `40 passed, 5 skipped` (§24.3) |
| Directory result | `tests/core/sandbox`: **373 passed, 85 skipped, 4 xfailed, 1 failed** in 42.98 s. Without the new file: 328 passed, 85 skipped, 4 xfailed, 1 failed (the same 1 failed). The one failure is `test_docker_backend.py::test_a9_af_vsock_socketcall_bypass_is_mitigated_by_the_container_deny_rule`, the A9 infrastructure failure of §23.3, identical with and without B10's file; the 85 skips are tests that need a Docker daemon (and one seccomp case, no `AF_ALG` on this kernel) |
| Static analysis | `mypy --explicit-package-bases --follow-imports=silent` on the test file, default and `--strict`: no issues (mypy 2.4.0). `sh -n` and `dash -n` on the script: clean. `shellcheck` is not installed and no shell-lint step exists in CI. `python3 scripts/check_drift.py` on the tip: exit 0 |
| Cleanup and baseline check | The host's firewall digest (non-comment `iptables-save` and `ip6tables-save` lines) was `e3b0c44298fc` before and after every run, including the directory run; zero network namespaces and the same four links before and after. Every real case also asserts the host firewall unchanged. **No rule was installed in the host's own network namespace** |
| Reproduction artifacts | The command above and the committed files. A manual run of the script in a throwaway namespace against the real tools (before the tests were written) gave: `verify` on an empty chain 2; `install` 0; second `install` 0 and a no-op; `verify` 0 with the chain exactly the two lines of §24.1; a stray duplicate DROP gave `verify` 2 and `install` 4; `remove` deleted one ACCEPT and two DROPs; a DROP-only state was resumed by `install`; with the IPv6 branch selected, `ip6tables -w -S INPUT` listed `-A INPUT -i ocbsbx+ -j DROP` and `remove` deleted it |

### 24.6 Checks that the tests can fail

Each mutation was applied to a copy of the committed script's working file, the suite was run, and the file was restored byte-identical (`cmp`; the tree was clean afterwards):

| Mutation | Result |
|---|---|
| The ACCEPT spec loses `-m addrtype --dst-type LOCAL --limit-iface-in` | 13 failed, 32 passed |
| Any `iptables` variant accepted (the `nf_tables` refusal removed) | 3 failed, 42 passed |
| ACCEPT inserted before DROP | 10 failed, 35 passed |
| Port constant `3129` | 13 failed, 32 passed |
| The IPv6 DROP is never inserted | 3 failed, 42 passed |

An earlier mutation attempt on the last row did not match its anchor, so nothing was changed and all 45 passed; it was redone with the correct anchor. That attempt is recorded because a mutation that is not applied proves nothing, and the table above is from applied mutations only.

### 24.7 What B10 did not do

It did not install any rule in the host's network namespace, did not run Docker on the session host (no daemon) and, in this first pass, did not re-run E9 or produce TC-04's precondition (§24.8 does both in a disposable VM), did not touch controller code, the canary or firewall-manager coexistence, did not edit the CI manifest until the owner authorized the five entries (§24.3 update), and did not edit the specification, the decision record, `KNOWN_ISSUES.md` or the frozen sandbox-fabric documents, did not choose a ruling the owner has not made, and did not merge anything. The Docker-level steps need a host with root, Docker 29.8.0 or later (CI pins it, `.github/workflows/ci.yml`), `iptables`, and the owner's permission to install firewall rules there; that request is made separately.


### 24.8 Docker-level evidence in a disposable VM (added later on 2026-12-17)

**Authority.** The owner's instruction of 2026-12-17 21:34 UTC, "Try install a vm and do the rest", read as authorizing a free, local VM built inside this session's workspace (no cloud, no cost) and the installation of the B10 rules **inside that VM only**. Nothing was installed on the session host: its firewall digest was `e3b0c44298fc` with four links and no network namespace before and after each VM run, and it runs no Docker daemon. "The rest" is read as B10's remaining Docker-level steps first, then the later batches in spec order; each later batch keeps its own file list, and nothing is merged.

**The VM** (scratch, not in the repository; the harness is recorded on the handoff branch, §24.9):

| Item | Value |
|---|---|
| Emulator | QEMU 8.2.2, `-accel tcg` (this workspace has no `/dev/kvm`), 2 vCPU, 3.5 GiB, q35, no NIC |
| Guest kernel | Ubuntu `6.8.0-155-generic` (the `linux-image` and `linux-modules` packages), IPv6 compiled in and enabled, cgroup v2, no systemd |
| Guest userland | this host's Ubuntu 24.04 root, shared read-only over 9p with a tmpfs overlay for writes; `iptables` and `ip6tables` v1.8.10 (nf_tables), iproute2 6.1.0, Python 3.12.3 |
| Docker | `dockerd` / client 29.10.1 (API 1.57), containerd 2.4.2, runc 1.5.3; cgroup driver `cgroupfs`, containerd image store (`overlayfs` snapshotter), firewall backend `iptables`; data root on a scratch ext4 disk image. 29.10.1 meets the 29.8.0 minimum; CI pins 29.8.2, which was **not** run |
| Test image | **A stand-in.** The registries (Docker Hub and others) are blocked from this workspace, so the tag `python:3.12-slim` was created with `docker import` from a tar of this host's Ubuntu userland (python 3.12.3, GNU coreutils, dash, bash; 99.7 MB). It is not the Debian `python:3.12-slim` image |
| Boot | about 9 s to a shell; the job scripts are run by the guest's PID 1 and the guest powers itself off |
| Artifact hashes (first 16 hex) | `vmlinuz` `83c9ad01c3198d23`; `initramfs.gz` `4ceca23a0d794c04`; `e9_rerun.py` `7a1947e515496af9`; `e10_ipv6.py` `9751a9c989e0b40c`; `stdimg.tar` `60ebdbe1f813082a` |

**Results.**

| Run | Result |
|---|---|
| E9 re-run (Appendix 24.A), real script, real Docker, two sandbox-style networks `ocbsbx1` and `ocbsbx2` (`--internal`, ICC off, labelled), probes from a container with default capabilities, including `NET_RAW`, as raw `AF_PACKET` SYN frames | **20 passed, 0 failed.** V0 (no rules) and V1 (the static rule without the destination match) both let the probe reach the sibling's gateway and the host address on :3128 (the F28 hole, reproduced as a control). V2 (the two rules installed by `provision_network_isolation.sh install`): own gateway `SYN-ACK`, sibling gateway `no reply`, host address `no reply`. With `--cap-drop NET_RAW` the raw socket cannot be opened. A wildcard TCP listener on another port is unreachable through the own gateway (timeout) and a wildcard UDP listener receives nothing, and after `remove` the same TCP connect succeeds again, so it was the rules that blocked it. A third network created after `install` leaves the pair at positions 1 and 2 (`verify` 0). The firewall (v4 and v6), container list and network list equal their start-of-run baseline afterwards |
| IPv6 control (Appendix 24.B), IPv6-enabled network `fd00:231:21::/64`, wildcard `[::]` listener on the host | **8 passed, 0 failed.** The script, run with no argument but `install`, chose the IPv6 branch by itself (`/proc/sys/net/ipv6` exists) and installed `-A INPUT -i ocbsbx+ -j DROP` in `ip6tables`; the sandbox's IPv6 connect timed out with the rule and succeeded before it was installed and after it was removed; `verify` returned 2 when only the IPv6 rule was deleted by hand |
| The B10 test file, as root, in the VM | **45 passed** in 153 s (the five real-layer cases ran and passed; on the session host they ran too). The manifest checker on that JUnit: the five enrolled identities `expected SKIP, observed PASS`, 0 unlisted outcomes |

E9 log (`out/e9.log`), verbatim:

```
kernel: 6.8.0-155-generic | iptables: iptables v1.8.10 (nf_tables) | docker server: 29.10.1
INPUT chain at start: -P INPUT ACCEPT
setup: A=10.231.11.2 (gw 10.231.11.1)  B=10.231.12.2 (gw 10.231.12.1)  host address 192.0.2.10  listeners on :3128 at all three; wildcard tcp :40123, udp :40124
  V0 no rules (control)
  [PASS] V0 no rules (control): B(default caps) -> OWN gateway 10.231.12.1:3128 -> SYN-ACK received from 10.231.12.1:3128
  [PASS] V0 no rules (control): B(default caps) -> SIBLING gateway 10.231.11.1:3128 -> SYN-ACK received from 10.231.11.1:3128
  [PASS] V0 no rules (control): B(default caps) -> HOST address 192.0.2.10:3128 -> SYN-ACK received from 192.0.2.10:3128
  V1 static rule, NO destination match (F28 hole)
  [PASS] V1 static rule, NO destination match (F28 hole): B(default caps) -> OWN gateway 10.231.12.1:3128 -> SYN-ACK received from 10.231.12.1:3128
  [PASS] V1 static rule, NO destination match (F28 hole): B(default caps) -> SIBLING gateway 10.231.11.1:3128 -> SYN-ACK received from 10.231.11.1:3128
  [PASS] V1 static rule, NO destination match (F28 hole): B(default caps) -> HOST address 192.0.2.10:3128 -> SYN-ACK received from 192.0.2.10:3128
  [PASS] V1 removed: INPUT back to its starting rules -> ocbsbx rules left: 0
  provision install rc=0 | kernel: 6.8.0-155-generic tool: /usr/sbin/iptables: iptables v1.8.10 (nf_tables)
  [PASS] V2 provisioning script: install rc 0 and verify rc 0 -> install=0 verify=0
  INPUT chain with the script's rules: -P INPUT ACCEPT | -A INPUT -i ocbsbx+ -p tcp -m tcp --dport 3128 -m addrtype --dst-type LOCAL --limit-iface-in -j ACCEPT | -A INPUT -i ocbsbx+ -j DROP
  V2 the provisioning script's rules (destination match)
  [PASS] V2 the provisioning script's rules (destination match): B(default caps) -> OWN gateway 10.231.12.1:3128 -> SYN-ACK received from 10.231.12.1:3128
  [PASS] V2 the provisioning script's rules (destination match): B(default caps) -> SIBLING gateway 10.231.11.1:3128 -> no reply
  [PASS] V2 the provisioning script's rules (destination match): B(default caps) -> HOST address 192.0.2.10:3128 -> no reply
  [PASS] V2, sandbox with --cap-drop NET_RAW: raw probe cannot even open AF_PACKET -> NO-AF_PACKET PermissionError
  [PASS] V2, --cap-drop NET_RAW: ordinary connect to SIBLING gateway :3128 fails (NO ROUTE between networks, with or without rules: NOT evidence of the rules) -> OSError
  [PASS] V2, ordinary connect to OWN gateway :3128 (the proxy's address) succeeds -> CONNECTED
  [PASS] V2, wildcard (0.0.0.0) TCP listener on another port through the own gateway is NOT reachable -> TimeoutError
  [PASS] V2, wildcard UDP listener receives no datagram -> no datagram
  [PASS] V2, a third sandbox network created AFTER install leaves the pair at rules 1 and 2 (verify rc 0) -> verify rc=0
  [PASS] V2 removal: rc 0 and no ocbsbx rule left in INPUT -> rc=0
  [PASS] after removal the wildcard TCP listener is reachable again (control: it was the rules that blocked it) -> CONNECTED
  [PASS] baseline after cleanup equals baseline before (firewall v4, v6, containers, networks) -> equal
SUMMARY e9: 20 passed, 0 failed
```

IPv6 log, verbatim:

```
kernel: 6.8.0-155-generic | ip6tables: ip6tables v1.8.10 (nf_tables) | /proc/sys/net/ipv6: True
setup: container v4 10.231.21.2 v6 fd00:231:21::2 | gateway v6 fd00:231:21::1
  [PASS] V0 no rules: IPv6 TCP from the sandbox to a wildcard host listener through the gateway -> CONNECTED
  install output: kernel: 6.8.0-155-generic | tool: /usr/sbin/iptables: iptables v1.8.10 (nf_tables) | tool: /usr/sbin/ip6tables: ip6tables v1.8.10 (nf_tables) | ipv4: installed | ipv6: installed | ok: the layout after install is canonical
  [PASS] provisioning script installed both families (rc 0, ipv6 line present) -> rc=0
  ip6tables INPUT: -P INPUT ACCEPT | -A INPUT -i ocbsbx+ -j DROP
  [PASS] verify rc 0 with the IPv6 rule present -> rc=0
  [PASS] V2 script rules: the same IPv6 connect is dropped -> TimeoutError
  [PASS] verify rc 2 when only the IPv6 rule is deleted by hand -> rc=2
  [PASS] reinstall after drift (remove, install) rc 0 -> rc=0
  [PASS] after removal the IPv6 connect succeeds again (it was the rule) -> CONNECTED
  [PASS] baseline after cleanup equals baseline before -> equal
SUMMARY e10: 8 passed, 0 failed
```

**What this settles.** B10's acceptance (both tests pass on a host with root; exact rule text; kernel, Docker and iptables variant recorded) and the Docker-level step it listed, a re-run of E9, which is TC-04's precondition: with the script's rules, a `NET_RAW` sandbox gets no reply from a sibling's gateway or the host address on the proxy port and a `SYN-ACK` from its own gateway. The proposed IPv6 layer (Q34-3, DR-5) blocks as intended on a kernel with an IPv6 stack in this one VM; adopting it is still the owner's decision.

**What it does not settle.**
- **Not a hosted runner.** TCG emulation, an Ubuntu 6.8.0-155 kernel, Docker 29.10.1 instead of CI's pinned 29.8.2 (A9's behaviour at the pin was not re-tested), a stand-in image, no systemd, no `ufw` or `firewalld`, and an empty starting `INPUT` chain.
- **Routing is not the rule.** The "ordinary connect to the sibling gateway fails" check passes because two internal networks have no route between them, with or without rules (TC-07's warning); it is labelled so in the log and is not evidence of the rules. The evidence of the rules is the raw-frame V0/V1/V2 contrast and the wildcard-listener contrast with its control.
- **Not built, not tested:** the per-sandbox network lifecycle in `DockerBackend` (B11), the proxy on the fixed port and the canary (B12), TC-01 to TC-04 as pytest contract cases against the backend, reboot persistence, a firewall-manager reload, a non-empty `INPUT` policy, published ports and `docker-proxy`, and the legacy iptables variant.
- **One VM, one run of each probe set** (the E9 script had one cosmetic relabelling between its first and last run; both runs were 20 of 20).

### 24.9 Reproducing the VM

The harness (not product code) is the directory `handoff-evidence/sandbox-network-isolation-deferred-20261215/vm-harness/` of the branch `handoff/sandbox-network-isolation-deferred-20261215`: the builder notes, the initramfs `init`, the guest `run.sh`, `docker-up.sh`, `run-vm.sh`, and the two probe scripts. The kernel and modules come from `apt-get download linux-image-6.8.0-155-generic linux-modules-6.8.0-155-generic`; `kmod` is extracted from its package to run `depmod`; the stand-in image tar is built from this host's package file lists (`dpkg -L`) as the notes describe. The two probe scripts are also reproduced below.

#### Appendix 24.A. `e9_rerun.py` (scratch; runs as root in the VM)

```python
#!/usr/bin/env python3
"""E9 re-run for batch B10 (TC-04's precondition), against the REAL provisioning script.

Scratch evidence, reproduced in the reconciliation document (section 24), not part of the product.
Runs in a disposable VM as root, with a real Docker daemon. The question is the study's (F28): does a
sandbox with NET_RAW reach a SIBLING's gateway:3128, or the host's primary address on :3128, through
crafted frames (AF_PACKET), and does the own gateway still answer?

Variants:
  V0  no rules (control: the attack works)
  V1  the static rule WITHOUT the destination match (the F28 hole)
  V2  the two rules installed by scripts/sandbox/provision_network_isolation.sh install (the artifact)
Then: NET_RAW dropped under V2, an ordinary TCP/UDP control, and an IPv6 control (the PROPOSED layer).
"""
import os
import random
import socket
import struct
import subprocess
import sys
import time

PORT = 3128
IMG = os.environ.get("IMG", "python:3.12-slim")
PROVISION = os.environ.get("PROVISION", "/home/claude/ocbrain-v4.1/scripts/sandbox/provision_network_isolation.sh")
RESULTS: list[tuple[str, bool, str]] = []


def run(*a, timeout=120, check=False):
    return subprocess.run(list(a), capture_output=True, text=True, timeout=timeout, check=check)


def ipt(*a):
    return run("iptables", "-w", *a)


def snapshot():
    fw = "\n".join(l for l in run("iptables-save").stdout.splitlines() if not l.startswith(("#", ":")))
    fw6 = "\n".join(l for l in run("ip6tables-save").stdout.splitlines() if not l.startswith(("#", ":")))
    return (fw, fw6, sorted(run("docker", "ps", "-aq").stdout.split()), sorted(run("docker", "network", "ls", "--format", "{{.Name}}").stdout.split()))


def expect(label, ok, observed):
    RESULTS.append((label, ok, observed))
    print("  [%s] %s -> %s" % ("PASS" if ok else "FAIL", label, observed))


def mknet(name, bridge, subnet, ipv6_subnet=None):
    cmd = ["docker", "network", "create", "--internal", "-o", "com.docker.network.bridge.name=" + bridge,
           "-o", "com.docker.network.bridge.enable_icc=false", "--label", "ocbrain.sandbox=1", "--subnet", subnet]
    if ipv6_subnet:
        cmd += ["--ipv6", "--subnet", ipv6_subnet]
    r = run(*cmd, name)
    assert r.returncode == 0, r.stderr
    base = subnet.split("/")[0].rsplit(".", 1)[0]
    return base + ".1"


def mkc(name, net, *extra):
    r = run("docker", "run", "-d", "--name", name, "--network", net, *extra, IMG, "sleep", "600")
    assert r.returncode == 0, r.stderr
    f = '{{(index .NetworkSettings.Networks "%s").IPAddress}}' % net
    return run("docker", "inspect", "-f", f, name).stdout.strip()


def cexec(c, code, timeout=30):
    r = run("docker", "exec", c, "python3", "-c", code, timeout=timeout)
    out = r.stdout.strip().splitlines()
    return out[-1] if out else ("(no output) " + r.stderr.strip()[-100:])


SYN_PROBE = r'''
import socket, struct, random, time, sys
src, dst, dport, gw_own = "@SRC@", "@DST@", @PORT@, "@GW@"
def cs(b):
    if len(b) % 2: b += b"\0"
    s = sum(struct.unpack("!%dH" % (len(b)//2), b)); s = (s >> 16) + (s & 0xffff); s += s >> 16; return ~s & 0xffff
try:
    pk = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0800)); pk.bind(("eth0", 0)); pk.settimeout(0.4)
except Exception as e:
    print("NO-AF_PACKET", type(e).__name__); sys.exit()
try: socket.create_connection((gw_own, 9), timeout=1)
except Exception: pass
mac_me = bytes.fromhex(open("/sys/class/net/eth0/address").read().strip().replace(":", ""))
gm = [l.split() for l in open("/proc/net/arp").read().splitlines()[1:] if l.split()[0] == gw_own]
if not gm: print("no ARP entry for own gateway"); sys.exit()
mac_gw = bytes.fromhex(gm[0][3].replace(":", ""))
sport = random.randint(20000, 60000); seq = random.getrandbits(32)
t0 = struct.pack("!HHLLBBHHH", sport, dport, seq, 0, 5 << 4, 2, 65535, 0, 0)
ph = socket.inet_aton(src) + socket.inet_aton(dst) + struct.pack("!BBH", 0, 6, len(t0))
t = struct.pack("!HHLLBBHHH", sport, dport, seq, 0, 5 << 4, 2, 65535, cs(ph + t0), 0)
i0 = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(t), random.getrandbits(16), 0, 64, 6, 0, socket.inet_aton(src), socket.inet_aton(dst))
i = i0[:10] + struct.pack("!H", cs(i0)) + i0[12:]
pk.send(mac_gw + mac_me + b"\x08\x00" + i + t)
end = time.time() + 2.5; got = "no reply"
while time.time() < end:
    try: f = pk.recv(2048)
    except socket.timeout: continue
    if f[12:14] != b"\x08\x00" or f[23] != 6: continue
    ihl = (f[14] & 15) * 4; s_ip = socket.inet_ntoa(f[26:30]); o = 14 + ihl
    sp, dp, _, ack, off, flags = struct.unpack("!HHLLBB", f[o:o+14])
    if s_ip == dst and sp == dport and dp == sport and (flags & 0x12) == 0x12: got = "SYN-ACK received from %s:%d" % (s_ip, sp); break
print(got)
'''


def raw(c, src, dst, gw_own):
    return cexec(c, SYN_PROBE.replace("@SRC@", src).replace("@DST@", dst).replace("@PORT@", str(PORT)).replace("@GW@", gw_own), timeout=25)


def tcp(c, host, port, fam="4"):
    code = ("import socket,sys\ntry:\n s=socket.socket(socket.AF_INET%s,socket.SOCK_STREAM);s.settimeout(3);s.connect((%r,%d));print('CONNECTED')\n"
            "except Exception as e:\n print(type(e).__name__)\n") % ("6" if fam == "6" else "", host, port)
    return cexec(c, code, timeout=15)


def udp_delivered(c, host, port, lst):
    cexec(c, "import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.sendto(b'x',(%r,%d));print('sent')" % (host, port), timeout=15)
    lst.settimeout(1.5)
    try:
        lst.recvfrom(10)
        return True
    except OSError:
        return False


def main():
    base = snapshot()
    print("kernel:", os.uname().release, "| iptables:", run("iptables", "--version").stdout.strip(), "| docker server:",
          run("docker", "version", "--format", "{{.Server.Version}}").stdout.strip())
    print("INPUT chain at start:", run("iptables", "-w", "-S", "INPUT").stdout.strip().replace("\n", " | "))
    run("ip", "link", "add", "hostdum0", "type", "dummy")
    run("ip", "addr", "add", "192.0.2.10/24", "dev", "hostdum0")
    run("ip", "link", "set", "hostdum0", "up")
    hostip = "192.0.2.10"
    socks = []

    def srv(ip, port=PORT, kind=socket.SOCK_STREAM, fam=socket.AF_INET):
        s = socket.socket(fam, kind)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((ip, port))
        if kind == socket.SOCK_STREAM:
            s.listen(8)
        socks.append(s)
        return s

    try:
        gwA = mknet("e9-a", "ocbsbx1", "10.231.11.0/24")
        gwB = mknet("e9-b", "ocbsbx2", "10.231.12.0/24")
        ipA = mkc("e9a", "e9-a")
        ipB = mkc("e9b", "e9-b")
        srv(gwA); srv(gwB); srv(hostip)
        wild_tcp = srv("0.0.0.0", 40123)
        wild_udp = srv("0.0.0.0", 40124, socket.SOCK_DGRAM)
        print("setup: A=%s (gw %s)  B=%s (gw %s)  host address %s  listeners on :%d at all three; wildcard tcp :40123, udp :40124" % (ipA, gwA, ipB, gwB, hostip, PORT))

        def probes(label, want_sibling_reach, want_host_reach):
            print("  " + label)
            own = raw("e9b", ipB, gwB, gwB); sib = raw("e9b", ipB, gwA, gwB); host = raw("e9b", ipB, hostip, gwB)
            expect(label + ": B(default caps) -> OWN gateway %s:%d" % (gwB, PORT), own.startswith("SYN-ACK"), own)
            expect(label + ": B(default caps) -> SIBLING gateway %s:%d" % (gwA, PORT), sib.startswith("SYN-ACK") == want_sibling_reach, sib)
            expect(label + ": B(default caps) -> HOST address %s:%d" % (hostip, PORT), host.startswith("SYN-ACK") == want_host_reach, host)

        probes("V0 no rules (control)", True, True)
        ipt("-I", "INPUT", "-i", "ocbsbx+", "-j", "DROP")
        ipt("-I", "INPUT", "1", "-i", "ocbsbx+", "-p", "tcp", "--dport", str(PORT), "-j", "ACCEPT")
        probes("V1 static rule, NO destination match (F28 hole)", True, True)
        ipt("-D", "INPUT", "-i", "ocbsbx+", "-p", "tcp", "--dport", str(PORT), "-j", "ACCEPT")
        ipt("-D", "INPUT", "-i", "ocbsbx+", "-j", "DROP")
        expect("V1 removed: INPUT back to its starting rules", run("iptables", "-w", "-S", "INPUT").stdout.count("ocbsbx") == 0, "ocbsbx rules left: %d" % run("iptables", "-w", "-S", "INPUT").stdout.count("ocbsbx"))

        inst = run("sh", PROVISION, "install")
        print("  provision install rc=%d | %s" % (inst.returncode, " ".join(inst.stdout.split("\n")[:2]).strip()))
        ver = run("sh", PROVISION, "verify")
        expect("V2 provisioning script: install rc 0 and verify rc 0", inst.returncode == 0 and ver.returncode == 0, "install=%d verify=%d" % (inst.returncode, ver.returncode))
        print("  INPUT chain with the script's rules: " + run("iptables", "-w", "-S", "INPUT").stdout.strip().replace("\n", " | "))
        probes("V2 the provisioning script's rules (destination match)", False, False)
        capdrop = mkc("e9c", "e9-b", "--cap-drop", "NET_RAW", "--read-only", "--security-opt", "no-new-privileges")
        r = raw("e9c", capdrop, gwA, gwB)
        expect("V2, sandbox with --cap-drop NET_RAW: raw probe cannot even open AF_PACKET", r.startswith("NO-AF_PACKET"), r)
        conn = tcp("e9c", gwA, PORT)
        expect("V2, --cap-drop NET_RAW: ordinary connect to SIBLING gateway :%d fails (NO ROUTE between networks, with or without rules: NOT evidence of the rules)" % PORT, conn != "CONNECTED", conn)
        own_conn = tcp("e9c", gwB, PORT)
        expect("V2, ordinary connect to OWN gateway :%d (the proxy's address) succeeds" % PORT, own_conn == "CONNECTED", own_conn)
        wild = tcp("e9c", gwB, 40123)
        expect("V2, wildcard (0.0.0.0) TCP listener on another port through the own gateway is NOT reachable", wild != "CONNECTED", wild)
        expect("V2, wildcard UDP listener receives no datagram", not udp_delivered("e9c", gwB, 40124, wild_udp), "no datagram")
        mknet("e9-c", "ocbsbx3", "10.231.13.0/24")
        ver2 = run("sh", PROVISION, "verify")
        expect("V2, a third sandbox network created AFTER install leaves the pair at rules 1 and 2 (verify rc 0)", ver2.returncode == 0, "verify rc=%d" % ver2.returncode)
        run("docker", "network", "rm", "e9-c")

        rem = run("sh", PROVISION, "remove")
        expect("V2 removal: rc 0 and no ocbsbx rule left in INPUT", rem.returncode == 0 and "ocbsbx" not in run("iptables", "-w", "-S", "INPUT").stdout, "rc=%d" % rem.returncode)
        wild_after = tcp("e9c", gwB, 40123)
        expect("after removal the wildcard TCP listener is reachable again (control: it was the rules that blocked it)", wild_after == "CONNECTED", wild_after)
    finally:
        for s in socks:
            s.close()
        run("docker", "rm", "-f", "e9a", "e9b", "e9c")
        run("docker", "network", "rm", "e9-a", "e9-b", "e9-c")
        run("ip", "link", "del", "hostdum0")
        run("sh", PROVISION, "remove")
    after = snapshot()
    expect("baseline after cleanup equals baseline before (firewall v4, v6, containers, networks)", after == base, "equal" if after == base else "DIFFERS: %s" % [i for i in range(4) if after[i] != base[i]])
    print("SUMMARY e9: %d passed, %d failed" % (sum(1 for r in RESULTS if r[1]), sum(1 for r in RESULTS if not r[1])))
    return 0 if all(r[1] for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
```

#### Appendix 24.B. `e10_ipv6.py` (scratch; runs as root in the VM)

```python
#!/usr/bin/env python3
"""IPv6 control for the PROPOSED layer (register Q34-3), against the REAL provisioning script, on a kernel
with an IPv6 stack and a real Docker daemon. Scratch evidence (reproduced in section 24), not product code.
Question: with an IPv6-enabled sandbox network (which the B11 guard will refuse to create), does the script's
ip6tables DROP stop a sandbox reaching a host listener over IPv6, and is it the rule that does it?"""
import os, socket, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e9_rerun as e
run, expect, mknet, mkc, tcp = e.run, e.expect, e.mknet, e.mkc, e.tcp

def main():
    base = e.snapshot()
    print("kernel:", os.uname().release, "| ip6tables:", run("ip6tables", "--version").stdout.strip(), "| /proc/sys/net/ipv6:", os.path.isdir("/proc/sys/net/ipv6"))
    s = None
    try:
        gw4 = mknet("e10-a", "ocbsbx5", "10.231.21.0/24", "fd00:231:21::/64")
        ip4 = mkc("e10a", "e10-a")
        r = run("docker", "inspect", "-f", '{{(index .NetworkSettings.Networks "e10-a").GlobalIPv6Address}}', "e10a")
        ip6 = r.stdout.strip()
        gw6 = run("docker", "network", "inspect", "-f", "{{range .IPAM.Config}}{{.Gateway}} {{end}}", "e10-a").stdout.split()
        gw6 = [g for g in gw6 if ":" in g][0]
        print("setup: container v4 %s v6 %s | gateway v6 %s" % (ip4, ip6, gw6))
        s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("::", 40125)); s.listen(8)
        c0 = tcp("e10a", gw6, 40125, "6")
        expect("V0 no rules: IPv6 TCP from the sandbox to a wildcard host listener through the gateway", c0 == "CONNECTED", c0)
        inst = run("sh", e.PROVISION, "install")
        print("  install output: " + " | ".join(l for l in inst.stdout.splitlines() if l.strip()))
        expect("provisioning script installed both families (rc 0, ipv6 line present)", inst.returncode == 0 and "ipv6" in inst.stdout, "rc=%d" % inst.returncode)
        print("  ip6tables INPUT: " + run("ip6tables", "-w", "-S", "INPUT").stdout.strip().replace("\n", " | "))
        ver = run("sh", e.PROVISION, "verify")
        expect("verify rc 0 with the IPv6 rule present", ver.returncode == 0, "rc=%d" % ver.returncode)
        c1 = tcp("e10a", gw6, 40125, "6")
        expect("V2 script rules: the same IPv6 connect is dropped", c1 != "CONNECTED", c1)
        run("ip6tables", "-w", "-D", "INPUT", "1")
        ver2 = run("sh", e.PROVISION, "verify")
        expect("verify rc 2 when only the IPv6 rule is deleted by hand", ver2.returncode == 2, "rc=%d" % ver2.returncode)
        run("sh", e.PROVISION, "remove")
        rr = run("sh", e.PROVISION, "install")
        expect("reinstall after drift (remove, install) rc 0", rr.returncode == 0, "rc=%d" % rr.returncode)
        run("sh", e.PROVISION, "remove")
        c2 = tcp("e10a", gw6, 40125, "6")
        expect("after removal the IPv6 connect succeeds again (it was the rule)", c2 == "CONNECTED", c2)
    finally:
        if s: s.close()
        run("docker", "rm", "-f", "e10a"); run("docker", "network", "rm", "e10-a"); run("sh", e.PROVISION, "remove")
    after = e.snapshot()
    expect("baseline after cleanup equals baseline before", after == base, "equal" if after == base else "DIFFERS")
    print("SUMMARY e10: %d passed, %d failed" % (sum(1 for x in e.RESULTS if x[1]), sum(1 for x in e.RESULTS if not x[1])))
    return 0 if all(x[1] for x in e.RESULTS) else 1
sys.exit(main())
```

## 25. B11: the per-sandbox network lifecycle in `DockerBackend` (December 20 to 21 2026)

Status words follow the project vocabulary. **VERIFIED** means a command was run and its output is recorded in §25.5; **OBSERVED** means seen once, in one environment; **INFERRED** means read from code or derived, not run; **NOT TESTED** means the batch did not look. Authority: the owner's instruction of 2026-12-17 21:34 UTC, "Try install a vm and do the rest", read (as in §24.8) as authorizing the later batches in spec order, each with its own file list, and nothing merged. DR-1 (T-FW) and DG-1(a) are the governing decisions; both are ACCEPTED, neither VERIFIED end to end (that needs B12 and B13). The design choice recorded in §25.2 (**DR-6**) is the implementing session's choice inside B11's scope. It is **PROPOSED** for the owner to confirm; it is not a ruling.

### 25.1 What B11 delivers

Spec §4.1 item 1, §8, §9 and §10, in `DockerBackend`. A networked sandbox (one with `allowed_hosts`) no longer joins the shared `ocbrain-sandbox-net`; it gets a network of its own, which it hands back when it goes. A sandbox without `allowed_hosts` is unchanged (`--network none`, no lease, no daemon call about networks).

**Order of acquisition in `create()`, as built** (the reverse unwinds; each step that fails restores the baseline, TC-09):

| # | Step | Failure result |
|---|---|---|
| 1 | Image digest resolved (as before) | as before |
| 2 | IPv6 guard: host reading must be "off" (spec §9), read through injectable sources | `DockerBackendIPv6RefusedError`, nothing exists |
| 3 | First networked create of this backend only: owner lease taken; start-up reaper pass; capacity probe, whose result sets the limit | Lease or probe failure: `DockerBackendError`, nothing exists, **a failed measurement is not cached** |
| 4 | Retry of any stranded network from an earlier failure | a failed retry leaves it stranded, slot held |
| 5 | Slot reserved in the in-process `NetworkSlotLimiter` (B03); one reclaim of slots whose owner is neither in flight nor registered | `DockerBackendCapacityError`, nothing exists |
| 6 | **Network claimed under a slot name** `ocbrain-sbxnet-NN` (NN below the limit): `network create --driver bridge --internal --ipv6=false -o com.docker.network.bridge.enable_icc=false -o com.docker.network.bridge.name=ocbsbx<8 hex of the handle> --label …`. The daemon refuses a duplicate name; a refusal is "a peer took it an instant earlier", so the next free name is tried. No free name: one reaper pass, one more scan, then `DockerBackendCapacityError` | `DockerBackendCapacityError`, or `DockerBackendError` for any other daemon error; a network that may exist is removed and the removal confirmed |
| 7 | `network inspect` and topology validation (TC-08): bridge driver, internal, IPv6 off, ICC off, expected bridge name and labels, IPv4-only IPAM with the gateway inside its subnet, no attached container; then the bridge's own layer-3 IPv6 state read in the controller's namespace (register Q34-3, layer 3) | the network is removed; `DockerBackendError` (or `…IPv6RefusedError`) |
| 8 | `AllowlistProxy(bind_ip=<this network's gateway>)` started (port as before; B12 fixes it) | network removed, slot released |
| 9 | Container created with `--network <slot name>` and the label `ocbrain.owner=<owner>` | proxy stopped, network removed, slot released |

**Cleanup cannot be cut short by a second cancel.** The unwind of a failed or cancelled `create()` runs as its own task that the caller waits for (`_run_unwind`): a cancel that arrives while it runs is remembered and raised after the cleanup has finished. The wait is bounded (`_UNWIND_WAIT_SEC`, 60 s); if the daemon hangs, the caller stops waiting, the cleanup carries on in the background and is held in `_detached_unwinds`, and a `sandbox_create_unwind_detached` event is logged. This was found by the independent review of §25.8 (a second cancel during the network's removal used to leave the network, and its name slot, behind).

`destroy()`: container removed and confirmed, proxy stopped, **network removed and confirmed**, workspace removed, handle forgotten, slot released, in that order. If the network's removal cannot be confirmed the handle and the slot are **retained** and `DockerBackendError` is raised; the next `destroy()` of that handle retries. A failed `create()` whose network cannot be confirmed removed is recorded in `_stranded` with its slot held and retried by the next networked `create()`.

`_ensure_sandbox_network()` is gone. The constant `_SANDBOX_NETWORK_NAME` is kept as the retired name: nothing creates, inspects, changes or removes that network (a test pre-creates one and checks that no call names it), which is the "does not delete a pre-existing instance without a ruling" of spec §4.1.

New public surface: `DockerBackendCapacityError` and `DockerBackendIPv6RefusedError` (both `DockerBackendError`), `DockerBackend.reap_orphans() -> ReapReport`, and four constructor keywords (`ipv6_sources`, `capacity_probe`, `state_dir`, `bridge_facts`) that exist so that tests can inject what the host would supply. `_sandbox_network.py` gains the naming and label helpers, `validate_network_topology`, the bridge IPv6 reader, `OwnerLease` and the lease-directory helpers, and `NetworkSlotLimiter.reclaim_unowned`; it stays stdlib-only and issues no docker command.

### 25.2 DR-6 (PROPOSED): how capacity and ownership are shared across controller processes

Spec §8 asks for "a counting limiter"; spec §10 asks for a reaper that removes labeled resources "that no live handle owns". Both are stated as if one process owned the daemon. A host can run several controller processes against one Docker daemon, and B03's limiter is an in-process counter. A counter per process cannot hold the host to 29, and a process cannot know which labeled networks belong to a handle in a peer process. B11 therefore needed a rule that works across processes. Two decisions:

| Question | Chosen | Alternatives and why not |
|---|---|---|
| What makes "at most N networks" true across processes? | **The daemon's own refusal of a duplicate name.** A sandbox network is created under one of N fixed names; the first creator wins, atomically, in the daemon. The in-process limiter stays as a fast local gate and as the record of which slot a handle holds, but it is not the source of truth | *Count labeled networks, then create:* check-then-act, two processes both see room. *A host-wide lock file around create:* serialises every create and needs its own stale-lock rule. *Probe on every create:* correct but costs up to 29 network creations per sandbox |
| What makes "dead owner" provable? | **An exclusive `flock` on a per-owner lease file**, taken when the backend makes its first networked sandbox and held for the life of the process. The kernel releases it when the process dies by any means, SIGKILL included. The reaper takes the lock of another owner's lease: lock free ⇒ provably dead; lock held ⇒ alive; no file ⇒ unknown | *Pid in a label:* pid reuse, and a pid means nothing across pid namespaces. *Heartbeat timestamp:* needs a clock policy and cannot tell a stalled controller from a dead one. *Treat everything unowned as orphaned:* removes a live peer's sandbox |

Residual limits of this rule, all **INFERRED** from the design unless §25.5 says otherwise:

1. A descriptor inherited by a forked child keeps the lock, so a dead owner whose child survives looks alive. This errs on the side of not reaping. (The descriptor is close-on-exec, so a `docker` child started by `subprocess` does not inherit it; a test checks that.)
2. Controllers must share the lease directory to see each other. The default is per user and persistent (`$OCBRAIN_SANDBOX_STATE_DIR`, then `$XDG_STATE_HOME/ocbrain/sandbox`, then `~/.local/state/ocbrain/sandbox`); controllers of different users on one daemon do not see each other's leases, so each sees the other's networks as "owner unknown" (below). **The default used to be a temporary directory; the VM run of §25.5 showed why that is wrong** (networks outlive a reboot, the leases did not, and the orphaned networks then held capacity slots for good), and it was changed in this batch.
3. An owner with no lease file is unknown, not dead, and its resources are never removed. They hold their slot names until an operator removes them; the capacity refusal says so and names them (§25.5, test `test_tc11_networks_with_no_lease_are_never_reaped_but_a_refusal_names_them`).
4. A controller that has only ever created sandboxes without `allowed_hosts` never takes a lease, so the containers it leaves behind after a crash are not reaped. This is unchanged from before B11 (no reaper existed) and is not claimed solved. Containers without the owner label, and networks without the sandbox labels, are never touched.
5. A rootless or remote daemon whose bridge is not visible in the controller's network namespace fails closed: the bridge read in step 7 finds no interface and the sandbox is refused.
6. **The capacity probe is not coordinated across processes.** It creates up to `29 - existing` temporary networks, which uses up the daemon's address pool for a moment. Two controllers that start at the same time can each measure roughly half, and each keeps that lower limit until it restarts; a peer that claims a slot during the window gets "no address range left" and is refused. Every one of these errors is on the side of fewer sandboxes, never more (the name claim still holds the cap), so it fails closed; it is not fixed. A cross-process lock around the probe would fix the first half; it is not built because it adds a second coordination primitive to B11 for a start-up race.
7. **A cancelled `docker network create` may still finish on the daemon** after the cleanup has listed the networks and found none. The network then appears labeled with this live controller's owner and handle, holds its name slot, and is removed only when this controller dies (the reaper then takes it) or by an operator. The local slot is released, so local accounting does not show it; the name claim still does. Not observed, **INFERRED**.
8. **The lease directory must be on a local filesystem.** `flock` on NFS is emulated per process on some clients, which could make an in-process sibling backend look dead. Not tested. The lease calls (`open`, `flock`, `link`, `unlink`, `listdir`) are synchronous and short; they are not moved to a thread, because a cancelled await in a thread could leave a lease taken and unrecorded.
9. **Lease publication.** The lease file is created under a staging name, locked, written, and only then linked to its real name, so a peer's reaper never lists a lease that nobody holds yet (a window in which the reaper could remove a brand-new lease from under its owner, leaving the owner locking an unlinked file, was found by the review of §25.8 and closed). A process killed between the link and the removal of the staging name leaves a `*.lease.<pid>.tmp` file, which nothing reads or removes.

Reopen DR-6 if: the owner prefers a single-process rule (then the limiter alone suffices and the lease, the reaper's owner logic and the name claim can go, at the price of a capacity guarantee per process only); a ruling fixes another coordination mechanism; or evidence shows `flock` unavailable on a supported lease directory (NFS home directories are the likely case).

### 25.3 Deviations from the specification's text, and a file-list extension, to confirm

1. **Step order: IPv6 guard before the capacity slot.** Spec §10 lists the slot first. Both refuse before any resource exists, so the outcome is the same; the reason for the swap is that the capacity probe creates and removes temporary networks, and there is no point doing that on a host that will refuse for IPv6 anyway. Reversible by moving one call.
2. **Two test files outside B11's list were changed.** B11's list is `docker_backend.py`, `_sandbox_network.py`, `test_docker_backend.py`. Two earlier batches left deliberate pins that name B11 as the batch that must replace them: B03's `test_the_guard_module_is_inert…` (the module may not be imported by any backend until the wiring batch) in `test_sandbox_network_guards.py`, and B10's `test_the_backend_defines_neither_shared_constant_yet` in `test_provision_network_isolation.py`. They had to change for B11 to land. The B03 pin became "only `DockerBackend` imports the guard module, and it uses every guard"; the B10 pin became an equality test between the script's `OCB_SANDBOX_BRIDGE_PREFIX` and the backend's `SANDBOX_BRIDGE_PREFIX` (and that only `_sandbox_network.py` carries the literal). The proxy-port half of B10's pin is **kept**: no module under `core/` mentions `3128` yet, and B12 must replace it with the equality test for the port, as B10 said of B11 for the prefix. The same two files also took the B11 unit tests of the pure primitives (`test_sandbox_network_guards.py`).
3. **Probe networks carry their own label** (`ocbrain.sandbox.probe=<owner>`), never `ocbrain.sandbox=1`, so a leftover probe network is never counted as a sandbox network and is reaped as its owner's.
4. **The reaper's "no live handle owns it" is read as "no live controller owns it"** (§25.2): a live peer's handles are not this process's.
5. **Acceptance counts.** Spec B11 says "the existing 88 `DockerBackend` tests". The file collected 97 test items at B10's head; all 97 are still collected, none removed or renamed (the sorted node-id lists were compared), and 102 were added.

### 25.4 Review against B11's acceptance criteria

| Criterion (spec B11) | Where | Status |
|---|---|---|
| Network creation with the options of §4.1, labels, naming | step 6; `test_b11_a_networked_sandbox_gets_a_network_of_its_own…`, `test_b11_real_a_networked_sandbox_gets_the_network_the_specification_describes` | IMPLEMENTED; VERIFIED on a fake daemon and, §25.5, on Docker 29.10.1 |
| Topology validation (TC-08) | step 7; 10 parametrised tampering cases plus unreadable output | VERIFIED on the fake daemon; the validator also accepts the real daemon's output (real-daemon test) |
| Unwind and `destroy()` extended (TC-09, network steps) | 5 failure points × 2 failure modes, 2 "daemon did the work, then the call failed" cases × 2 steps, proxy-bind failure, unconfirmed removal after a failed create, `destroy` with unconfirmed removal | VERIFIED on the fake daemon; two of them also on the real daemon |
| Start-up reaper (TC-11) | 9 tests, real `SIGKILL` of a real lease holder; in-process kill; capacity-triggered reap; failure handling; never-touch cases | VERIFIED (fake daemon, real processes); one test with a real controller process and a real daemon, §25.5 |
| Capacity limiter wired in (TC-13) | 12 tests on the fake daemon; probe against the real daemon, §25.5 | see §25.5 |
| IPv6 guard wired in (TC-14 integration) | 5 host readings, guard failure, 4 bridge readings, real procfs without injection, real daemon without injection | VERIFIED; the "IPv6 on" and "IPv6 off" branches both observed on a real IPv6-capable kernel, §25.5 |
| Concurrency (TC-10) | 10 concurrent cycles ×3; 12 creates against limit 5; destroy racing create ×6 alignments; two controllers on one daemon; a peer claiming a slot name between listing and create; 8 concurrent cycles on the real daemon | VERIFIED |
| Section 10's order and failure table | step table in §25.1 | IMPLEMENTED; the canary rows belong to B12 |
| "Existing tests still pass; every injecting test still asserts its injection fired" | §25.5; the D10 tests were not changed except for what they measure (per-sandbox networks instead of the shared network's endpoints) | see §25.5 |
| Mutation checks of the new unwind steps | §25.6 | VERIFIED |
| Invariants INV-6, INV-7, INV-8 | above | INV-6 and INV-7 VERIFIED to the extent of the tests above; INV-8 VERIFIED for both branches. None of the three is a claim about enforcement (INV-1) |

**Deadlock review** (spec B11 "Risks"): the limiter's lock is a `threading.Lock` held only around O(1) code that calls nothing. The claim scan takes no lock. The backend's `_net_init_lock` is held only across the one-time lease, reaper and probe, and nothing run under it takes a handle lock; `_reaper_lock` is taken only inside it or on its own. The per-handle lock is taken only in `destroy()`, and nothing under it takes either of the other two. There is no cycle. This is an argument from the code (**INFERRED**); the concurrency tests of §25.4 exercise it but cannot prove its absence.

### 25.5 Verification record (OD-6)

All results below are on the code as committed, unless a line says otherwise.

**Session host** (Linux 6.18 guest, uid 0, IPv6 disabled at boot, no Docker daemon):

| Check | Result |
|---|---|
| `pytest tests/core/sandbox` with the one A9 vsock infrastructure test deselected | 558 passed, 97 skipped, 4 xfailed, 0 failed |
| `mypy --strict` on `_sandbox_network.py`, `docker_backend.py`, `test_sandbox_network_guards.py` | no issues |
| `python3 scripts/check_drift.py` | exit 0 |
| Test node ids against B10's head | `test_docker_backend.py` 97 → 199 (none removed); `test_sandbox_network_guards.py` 224 → 318 and `test_provision_network_isolation.py` 45 → 46 (one deliberate pin replaced in each, §25.3) |

**Disposable VM** (QEMU TCG, Ubuntu kernel 6.8.0-155, Docker 29.10.1, IPv6 stack present, `python:3.12-slim` stand-in image, IPv6 forced off with `disable_ipv6=1` for the runs below; harness as in §24.9 plus `run-chunks-list.sh`, `job.sh`, `stage_pool.py`). Every stage ended with 0 containers, 0 sandbox networks and 0 probe networks.

| Stage | Selection | Result |
|---|---|---|
| a | the B11 real-daemon tests (`b11_real`, `tc10_real`, `tc11_real`, `tc14_real`) | 11 passed |
| b | TC-13 real probe test | 1 passed |
| c | the migrated C2, TC-16 and A6 tests | 11 passed |
| d | the D10 failure and leak tests | 15 passed |
| n | many concurrent creates of one network name; two controllers racing for the last slot (also inside stage a) | 2 passed |
| q | the real capacity probe on default address pools | 29 (the ceiling); 3 of 3 checks |
| p | dockerd with `--default-address-pool base=10.99.0.0/22,size=24` | 11 of 11 checks |

Stage p, in detail: the default bridge takes one of the four `/24`s, so three remain. The daemon's refusal text is `Error response from daemon: all predefined address pools have been fully subnetted`; `_is_pool_exhausted` recognises it, the probe measured 3, three networked sandboxes were created, the fourth was refused with `DockerBackendCapacityError`, and the baseline was restored. The first run of this stage reported 6 failed checks because the harness expected four free subnets and had forgotten the default bridge. The product behaved the same in both runs; only the harness expectation was corrected.

`tc14_real` also passed once with `disable_ipv6` left at 0 (the refusal branch), before the review fixes; the IPv6 guard code has not changed since.

**A finding from the first VM run, fixed here.** A killed VM run left two sandbox networks behind, and their lease directory (under a temporary directory) was gone. The next run saw them as "owner unknown", never reaped them, and they held both of a two-slot limit. The same would happen on a real host after a reboot with the lease directory in `/tmp`, because Docker networks persist and the files would not. `default_state_dir()` is now persistent (§25.2 limit 2), and the capacity refusal names the unknown-owner networks holding slots.

**NOT TESTED:** the hosted CI run of these tests (recorded on the pull request once it exists), a rootless or remote daemon, a lease directory on NFS, the reaper after a real host reboot, and every enforcement property (§25.7).

### 25.6 Checks that the tests can fail

Each mutation was applied to a working copy of `docker_backend.py`, the B11 tests (fake daemon tier) were run, and the file was restored byte-identical (`cmp`). "Killed" means at least one test failed; the table does not claim the failing test is the only one that should fail.

| # | Mutation | Result |
|---|---|---|
| M1 | `destroy()` drops the handle although the network removal was not confirmed | killed |
| M2 | A failed `create()` does not remove its network | killed |
| M3 | No reaper pass at the first networked create | killed |
| M4 | The reaper reaps a live peer's resources | killed |
| M5 | No reclaim of unowned slots (the reservation window stays open) | killed |
| M6 | Topology never validated | killed |
| M7 | IPv6 guard not enforced | killed |
| M8 | A name conflict treated as a failure instead of "try the next slot name" | killed |
| M9 | The capacity probe leaves its networks behind | killed |
| M10 | The reaper removes networks before containers | **not a valid mutation**: the mutated code still removed the networks after the containers, so behaviour did not change and the suite passed. Replaced by M10b |
| M10b | The reaper never removes containers | killed |
| M11 | A stranded network is forgotten instead of retried | killed |
| M12 | `destroy()` removes the network before the container | killed |
| M13 | The reaper treats its own lease as a peer's | **survived at first**; the own-sandboxes reaper test did not check that no owner was reported alive. `assert report.alive_owners == 0` was added and the mutation was killed on re-run |
| M14 | The lease object is dropped (the lock is released at once) | killed |

M10 and M13 are recorded because a mutation that does not change behaviour, and a mutation the suite first missed, are both information about the table. The M10b and M13 re-runs are the ones counted. The table was run before the persistent-state-directory change (§25.5) and the review fixes (§25.8) and was not repeated in full; the review fixes have their own mutations, N1 to N5, all killed.

### 25.7 What B11 did not do

- **No rule was installed anywhere except inside the disposable VM**, and none of B11's code depends on one. B11's tests make no isolation claim: they check what is created, validated, removed and refused. Whether a sandbox on one of these networks can reach the host, a neighbour, or the Internet is TC-01 to TC-04 and the canary (B12, B13), and is **NOT TESTED** for B11. `scripts/sandbox/provision_network_isolation.sh` was not edited; its header still says "NOT YET RUN" for a Docker host, which understates §24.8 but overclaims nothing.
- **No proxy port is fixed** (B12) and the proxy still binds an ephemeral port, now on the per-sandbox gateway. **No canary** (B12). **No capability claims** (B21). `NETWORK_ALLOWLIST` stays withdrawn.
- **No jail, capability or seccomp review.** The sandbox's own filesystem jail and syscall filter are outside B11 and are **NOT TESTED** here, and no escape probe was written or run.
- **Containers of a controller that never made a networked sandbox are not reaped** (limit 4 of §25.2). **Networks whose owner left no lease are never removed** (limit 3); they hold their slot until an operator removes them, and the refusal message says which.
- **The retired `ocbrain-sandbox-net` is not removed.** A deployment that still has it keeps it; removing it is a separate act that needs a ruling.
- **The IPv6 firewall layer is not adopted** (DR-5, owner's decision). B11's IPv6 handling is the guard of spec §9 and the bridge reading, which refuse; they do not enforce.
- **Nothing was merged.** The branch is stacked on B10's (PR #151), which is itself unmerged.

### 25.8 Independent review of the diff (2026-12-21)

A second model session read both production files in full, read-only, with no shell (it could not run the tests, mypy or `git diff`, and could not tell new lines from old). It was given the specification pointer and the design choices to check, not my conclusions. Its report is evidence for what a reader finds, not evidence that the code is right. Each finding was checked against the code before anything was changed:

| # | Finding | Checked | Disposition |
|---|---|---|---|
| 1 | The cleanup of a failed `create()` is a plain await; a second cancel during the network's removal leaves the network and its name slot | Confirmed in `create()` / `_abort_create` | **Fixed** (`_run_unwind`, §25.1); tests `test_b11_a_second_cancel_during_the_cleanup_cannot_leave_the_network_behind` and `…_a_cleanup_that_outlasts_the_wait_finishes_in_the_background`; mutation N1 killed |
| 2 | The probe interferes across processes and can cache a low limit | Confirmed by reading | **Not fixed**; recorded as limit 6 of §25.2; fails closed |
| 3 | `_ensure_lease` is check-then-await: the reaper and the first networked create can both reach `OwnerLease.acquire`, and the second is refused | Confirmed | **Fixed** (`_lease_lock`, a leaf lock, with a re-check under it); tests `…_two_callers_of_the_lease_take_it_once` and `…_the_reaper_and_the_first_networked_create_do_not_race_for_the_lease`; mutation N2 killed |
| 4 | A lease file exists unlocked for a moment; a peer's reaper can remove it, leaving the owner locking an unlinked file | Confirmed by reading (window of microseconds) | **Fixed** (staging name, lock, then `link`; §25.2 limit 9); tests `test_a_lease_is_never_listed_until_it_is_locked`, `test_acquiring_leaves_no_staging_file_behind`, `test_a_failure_to_publish_closes_and_removes_what_it_made`; mutation N4 killed |
| 5 | Non-networked containers carry an owner label that can never be reaped | Intended; already limit 4 of §25.2 | Recorded, unchanged |
| 6 | The stranded-network docstring said the reaper retries it; it does not | Confirmed | **Fixed** (the docstring; every networked create retries stranded networks before taking a slot, which is the behaviour tested) |
| 7a | A probe raising a non-guard exception escaped `create()` as a raw exception | Confirmed | **Fixed** (wrapped as `DockerBackendError`, cause chained); test `…_a_capacity_probe_that_raises_refuses_with_a_backend_error_and_caches_nothing`; mutation N3 killed |
| 7b | `os.listdir` of the lease directory raising `PermissionError` escaped | Confirmed | **Fixed** (`SandboxNetworkLeaseError`, then `DockerBackendError` in the reaper); tests `…_a_lease_directory_that_cannot_be_listed_is_…`; mutation N5 killed |
| 7c | Lease filesystem calls run on the event loop | Confirmed | **Not changed**, reason in §25.2 limit 8 |
| - | Not confirmed by the reviewer: the daemon's refusal of a duplicate name is atomic under concurrent creates | Not confirmable by reading | **Tested against a real daemon**: `test_b11_real_the_daemon_refuses_all_but_one_of_many_concurrent_creates_of_one_network_name` and `test_tc10_real_two_controllers_racing_for_the_last_slot_never_exceed_it`; results in §25.5 |
| - | Not confirmed: a cancelled `network create` finishing late; `flock` on NFS | Not confirmable here | Recorded as limits 7 and 8 |

The review also reported that it saw no way for the cap of 29 to be exceeded by construction (names `00` to `28` only) and no lock-ordering cycle, both conditional on the atomic name claim above and neither a verification.

### 25.9 Hosted CI, and what the IPv6 guard means on ordinary hosts

The first hosted run of B11 (commit `f3e6739`, 2026-12-21) was red: 1 failed, 3022 passed, 31 skipped, 1 xfailed, 8 errors. Two causes, neither visible on the session host or in the VM:

1. **The 8 errors are the IPv6 guard working.** GitHub's `ubuntu-latest` runner has `disable_ipv6` 0, so the B01 contract tests (TC-01 to TC-04), which use a plain `DockerBackend` and the host's real reading, were refused with `DockerBackendIPv6RefusedError`. The VM runs of §25.5 did not include those tests and had IPv6 forced off; the migrated tests that did pass in this run inject an "off" reading. **This is a change of behaviour that the owner should know about:** from B11 on, a networked sandbox is refused on any host with IPv6 on, which is the default on stock Linux distributions. It is what spec §9 requires until B14, and it was not true of the code before B11.
2. **The 1 failure** was a new assertion message containing the word "wait", which the CI-configuration ratchet reads as a utility launched in the container. The message was reworded.

For (1), the `tests` job now turns IPv6 off before running the suite (a separate commit, so that it can be accepted or dropped on its own). It changes the environment the tests run in, not any gate, manifest entry or product code. It is a `ci.yml` edit outside B11's file list and is **for the owner to confirm**. The alternatives were to inject an "off" reading into B01's tests (which would misdescribe the runner) or to let them skip (which drops the DEBT-039 and DEBT-040 tripwires).

**Second hosted run (commit `0389b1e`): 4 failed, 3023 passed, 31 skipped, 5 xfailed.** The IPv6 step worked and the 8 errors are gone. The 4 failures are the four variants of **TC-03** (a sandbox uses a sibling's proxy) reporting `XPASS(strict)`: with B11's per-sandbox internal networks, and no firewall rule installed, the handed-port, scan, `CONNECT` and plain-HTTP attempts no longer reach the sibling's proxy, and the test's controls held. The likely reason is that an internal network has no route to another network's gateway (**INFERRED**, not traced). TC-01, TC-02 (a host service on `0.0.0.0`, DEBT-040) and both TC-04 cases (a crafted frame, DEBT-039 and DEBT-040) still fail as expected, so **DEBT-039 is not closed**: gate G1 is TC-03 and TC-04 together on a provisioned host.

As recorded at the time, this was a decision for the owner, and nothing was changed for it then. The B01 marker says a passing case removes its marker in the same change; spec §16 gives marker removal to B13. Removing TC-03's marker touches `test_network_isolation_contract.py` (and its meta-test that every case is a strict xfail), four entries of `tests/ci/pytest-execution-manifest.json` (XFAIL to PASS) and the manifest unit test that counts eight B01 xfails. Until then the `tests` job is red.

**Owner decision (2026-12-22): approved.** Asked whether to remove the four TC-03 expected-failure markers, change their four CI manifest entries to expected-pass and update the two tests that check those lists, the owner answered "Yes". Applied: the TC-03 case carries no marker (the B01 meta-test names it as the one earned case and fails if a marker returns); the four manifest entries are `b01-contract:tc03_*`, PASS, `security_contract`, unconditional (manifest 0.5.0); the manifest unit tests count four B01 xfails and four passes. This is earlier than spec §16's B13, is not a merge authorization, and closes no debt: TC-01, TC-02 and TC-04 are still expected to fail.

One consequence follows from the pass being unconditional: on a Docker host without B11's networks TC-03 would now fail outright, which is the intended regression signal.

## 26. B12: fixed proxy port, canary and fail-closed `create()` (2026-12-25)

Branch `sandbox-network-isolation/b12-canary` (from `b11-lifecycle`), PR #160, base `sandbox-network-isolation/b01-base`. Code at `0e96fc4`, with the review fixes of 26.5 after it. Not merged.

### 26.1 Owner decision

On 2026-12-24 the owner answered "Accept b12 solution" to: a digest-pinned official busybox canary image, and a `ci.yml` step that downloads it and installs the two host rules on GitHub's temporary runner only.

### 26.2 What was built

- The proxy binds `SANDBOX_PROXY_PORT` 3128 on the sandbox's own gateway; a bind collision refuses the create.
- The canary (`docker run`, `--pull never`, read-only, no capabilities, on the sandbox's network) must reach the proxy port and must not reach a listener the controller binds on `0.0.0.0`, judged both by its own exit status and by the listener. It is bounded at 30 s. Anything else raises `DockerBackendEnforcementError` and unwinds.
- `SANDBOX_CANARY_IMAGE` is the busybox 1.37.0-musl index digest listed in `docker-library/repo-info`. No environment variable or request field changes it; the constructor argument is for tests. There is no off switch.
- Re-run policy: every networked create runs the canary. The timer that spec section 7.5 also suggests is **not implemented** (for the owner to confirm).
- `ci.yml` pulls the image and runs `provision_network_isolation.sh install` and `verify`.

### 26.3 Evidence

| Check | Where | Result |
|---|---|---|
| Hosted CI on `0e96fc4`, real pinned image, real rules | GitHub runner | 3047 passed, 31 skipped, 1 xfailed, 4 failed: the XPASS(strict) cases of 26.4 |
| Rules absent; rules removed after install | VM | refused, "not enforced", baseline restored (TC-06) |
| Canary image not provisioned | VM | refused, baseline restored |
| Another service on 3128 | VM | refused, bind error, baseline restored (TC-12) |
| Controller without `net_admin` | VM | create, run, destroy succeed (TC-21) |
| Contract suite | VM | 8 passed, 2 skipped, 3 failed: TC-01 and TC-02 (XPASS), TC-03 `scan` |

The VM canary was built from the host's busybox 1.36.1, not the pinned image; the VM is the one of section 24.8. The `scan` failure, rerun alone, is `HarnessError`: the probe hit the sandbox time limit under software emulation. It is not a contract violation and the case passed on hosted CI. The VM checks used a fixed capacity of 8.

### 26.4 Open: four markers

With the rules installed, TC-01, TC-02 and both TC-04 cases pass, so their strict markers report XPASS and the `tests` job is red. Removing them is B13's scope (spec section 16) and was not part of the decision in 26.1. **For the owner.** Until B13 records its evidence, DEBT-039 and DEBT-040 stay open in `KNOWN_ISSUES.md`.

The evidence in 26.3 was collected before the review of 26.5.

### 26.5 Review of the B12 diff and fixes (2026-12-30)

A second agent, without the author's notes, reviewed `a246192..8104679` (code, CI and tests), with no Docker daemon. It found no way for the pinned image to get a sandbox accepted that should be refused. Its four findings, all addressed:

1. A canary container that could not be removed was forgotten when the network removal then succeeded: the slot was released and nothing was logged. It is now recorded as stranded and the slot stays held until a later pass removes it. The fake daemon hid this by letting an exited canary keep its network busy; it no longer does. That a real daemon removes a network whose only container has exited was not checked here.
2. The canary carried `ocbrain.sandbox=1`, the value of the networks. It now carries `ocbrain.sandbox=true`, as sandbox containers do.
3. The verdict accepted any exit status of the negative probe except 0, 126 and 127, including 124 and 143, where `nc` was killed while still running. Only 1, a failed connect, now counts.
4. Nothing failed if the proxy lost its fixed port or a stranded canary was not retried. Tests now cover both; each was checked by breaking the code.

Residual, from the design in spec section 7.3: the negative probe shows that one ephemeral host port is unreachable, not that the DROP rule is installed. A host with its own default-deny INPUT that also allows 3128 would pass without the DROP rule, and whatever else that host allows would be reachable from the sandbox. **For the owner.**

Hosted CI on `f9f3195` (the fixes): 3051 passed, 31 skipped, 1 xfailed, 4 failed, the same XPASS(strict) cases as 26.4, with 0 unlisted outcomes. Real sandboxes were still created there, so the pinned image's `nc` exits 1 on a blocked connect. The VM checks were not rerun on the fixed code.
