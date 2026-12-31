# Session Handoff: sandbox-network-isolation, deferred work after PR #86

This file lives under `handoff-evidence/` on purpose: the repository root `handoff.md` is an earlier, unrelated handoff (version 3, 2026-10-03) and is left untouched.

## 1. Handoff Metadata

- Handoff version: 1 (this workstream)
- Created at: 2026-12-15; updated 2026-12-16 after the owner's instruction recorded in section 3 (the session ran 2026-12-12 to 2026-12-16, with several long pauses)
- Workstream: `sandbox-network-isolation`, deferred work after PR #86 (batches B04, B05 and the decision packet; Stage F not started)
- Task identifiers: DG-1, DG-2, Q34-1 to Q34-4, B04-F1, B04-F2, DEBT-021, DEBT-023, DEBT-039, DEBT-040, DEBT-041
- Source session purpose: carry out the owner's task document (section 2), up to the point where owner decisions are required
- Model note: the session was switched by the owner to Sonnet 5.5 (`/model claude-sonnet-5-5`); the task asked for Opus for review. One independent review was attempted with Opus, hit a usage limit twice, and was completed by the same subagent after it fell back to Sonnet 5.5. It was **not** an Opus review.
- Transfer status: section 19

## 2. Original Starting Prompt

Verbatim copy of the task document the owner attached (sent 2026-12-12 17:16):

````text
OCBrain — Complete deferred sandbox-network-isolation work after PR #86

Workstream: "sandbox-network-isolation"
Repository: "1h0lde4/ocbrain-v4.1"
Instruction: Continue the existing workstream, close the deferred work and its proof obligations.
Mode: One fresh Claude Code session. Use Opus for architecture/security review and bounded implementation. Do not create parallel sessions.

1. Mission

PR #86 is merged. It delivered B03, the capacity and IPv6 guard primitives, together with CI remediation.

The remaining work must now be completed in the prescribed sequence.

The objective is not simply to produce reports. It is to:

1. Finish the B05 H2 comparative-study review.
2. Complete B04, the NamespaceBackend security audit.
3. Resolve the outstanding PR #86 questions and their technical consequences.
4. Prepare DG-1 and DG-2 with sufficient evidence for owner decisions.
5. Execute the selected DockerBackend isolation architecture.
6. Wire and prove capacity and IPv6 enforcement.
7. Earn C2 and restore the capability claims only when their requirements are genuinely satisfied.
8. Complete the separately gated NamespaceBackend disposition.

Keep the work focused on these objectives. No adjacent architectural redesign.

2. Authority and authorization

The owner's instruction to start the deferred work authorizes execution of the bounded B05 and B04 workstreams, including:

- Working on the existing B05 branch.
- Creating the dedicated B04 branch.
- Editing files permitted by the accepted specification.
- Creating commits and pushing the work.
- Preparing and opening the corresponding PRs.

It does NOT authorize:

- Merging any PR.
- Choosing DG-1 or DG-2 on behalf of the owner.
- Changing production behavior outside an authorized implementation batch.
- Installing host firewall rules.
- Making privileged host networking changes.
- Provisioning paid infrastructure or incurring cloud costs.
- Modifying protected historical documents or unrelated branches.

Do not stop to request permission for every ordinary action covered by this instruction.

When a genuine owner decision or a paid/privileged operation becomes necessary, present the exact decision and its consequences. Continue other authorized work that does not depend on it.

3. Governing documents and technical research

Read the complete relevant portions of:

- "docs/architecture/sandbox-network-isolation-master-specification.md"
- "docs/architecture/sandbox-execution-fabric-existing-code-reconciliation.md"
- "tests/core/sandbox/test_network_isolation_contract.py"
- "core/sandbox/backends/_sandbox_network.py"
- "tests/core/sandbox/test_sandbox_network_guards.py"
- The B05 study and its experimental appendices.

Before making architectural decisions or implementing security behavior, consult current authoritative technical sources.

At minimum:

- Linux kernel IPv6 sysctl documentation.
- Docker Engine networking documentation.
- Docker network addressing and bridge-driver behavior.
- Linux network namespaces, veth interfaces and relevant kernel behavior.
- Relevant Docker Engine version compatibility information.

Use primary sources where available. Record which facts are documented, experimentally observed or inferred.

Important authoritative reference:

https://docs.kernel.org/networking/ip-sysctl.html

The research must be tied to the specific unresolved questions in this workstream. Do not reopen unrelated sandbox research.

4. Verified starting state — refresh before relying on it

The following snapshot was observed on 2026-12-12.

PR #86:
https://github.com/1h0lde4/ocbrain-v4.1/pull/86

- State: CLOSED / MERGED.
- Target: "sandbox-network-isolation/b01-base".
- Merge commit: "ee4294babd0f43e9410192be8ab79fd1d1d91a88".
- Previous base: "e2266603cf215c301af4a6b47124b44730d41f0f".
- PR head: "cdc16193a854b2732238ee87970bf68be51f2d72".

Current B01 integration base:

"sandbox-network-isolation/b01-base"

"ee4294babd0f43e9410192be8ab79fd1d1d91a88"

Other completed batches:

- B01: merged, PR #78.
- B02: merged, PR #84.
- B03: merged, PR #86.

B03 remains an inert foundation. Its primitives are not yet integrated into DockerBackend.

Do not merge "main" wholesale into the integration base.

Do not repeat B01, B02 or B03.

CI closeout qualification

The merge record identifies CI run "45736208613" on PR #86 head "cdc16193a854".

The recorded tests, "typecheck-b03" and "drift-and-ownership" jobs were green, with the ownership check skipped.

Reconcile the actual run and all evidence against the exact merged head.

There is a documentation discrepancy to investigate:

- PR description records 112 B03 tests.
- Later reconciliation evidence records 224 tests.
- Mutation evidence also has multiple documented rounds and counts.
- The PR description says no CI ran, whereas the subsequent merge record identifies a CI run.

Establish the authoritative evidence for the exact merged commit. Do not repeat stale figures or claim a skipped ownership check passed.

The H2 packet-ownership manifest must not be modified to conceal that skip.

5. Stage A — B05 acceptance review

Existing branch:

"integration/sandbox-network-isolation/b05-h2-comparative-study"

Commit:

"4eb5ffce364c36912edce180c87f218f25f5f91e"

Document:

"docs/architecture/sandbox-b05-h2-comparative-study.md"

The study is DRAFT for owner review. It has been committed and pushed, but has no PR.

Review it against specification §13 and the B05 acceptance requirements.

Do not redo the four-hour study.

Examine the four criteria:

1. Privilege.
2. Lifecycle.
3. IPv4/IPv6.
4. Sidecar complexity.

Pay particular attention to the actual findings:

- H2's address-less bridge does not independently prevent the observed "NET_RAW" raw-frame path to a host service.
- "--cap-drop NET_RAW" showed promise but was not comprehensively tested for bypasses and portability.
- The sidecar's own egress creates a second F6-class path.
- ICC disabled prevents sandbox-to-sidecar communication.
- Actual DockerBackend D10/D11 behavior was not tested.
- IPv6 was unavailable in the study environment.

Preserve the distinction between Docker CLI experiments and DockerBackend verification.

Determine whether B05 meets its formal acceptance criteria even though some questions remain OPEN or UNVERIFIED.

Do not make the study artificially complete by assigning unsupported VERIFIED statuses.

Review the existing branch against the current B01 base. It is behind the base but contains a documentation-only study commit. Do not rebase or rewrite its history unnecessarily. Verify that any PR would contain only the intended B05 document.

Prepare its review, closeout findings and a precise PR description. No merge without explicit instruction.

6. Stage B — B04 baseline reconciliation

This is a security-critical discrepancy.

Observed refs:

- "main": "2d1b9b948e97a32a6ad00a7a7b213ea82c976989"
- B01 base: "ee4294babd0f43e9410192be8ab79fd1d1d91a88"

"namespace_backend.py" differs:

Ref| Blob| Relevant state
main| "b058fd7fc3a55321a55e835f1416a63cf6ca437d"| Does not advertise "NETWORK_ALLOWLIST"
B01 base| "533e86d30b841fa7a17a10c5f5b93d6007de70c6"| Contains the DEBT-023 named-netns/veth/proxy implementation and advertises the capability

The B01-base implementation comes from the sandbox-fabric lineage, including the DEBT-023 implementation commit "1b61b69".

The current main source and the integration-base source must never be described as the same implementation.

There is an additional tracking discrepancy:

"KNOWN_ISSUES.md" records DEBT-023 as resolved through the sandbox-fabric implementation. Reconcile that status against the actual current-main code.

Required treatment

Establish two separate facts:

Implementation A — current main

Identify what current main actually supports, advertises and accepts. Determine the precise behavior of non-empty "allowed_hosts".

Implementation B — integration base

Identify what the B01-base implementation actually does and which capability it advertises.

The executable B04 audit must identify its exact implementation subject and commit.

Use the same behavioral contract wherever technically valid, but do not mix implementation snapshots or misattribute results.

The accepted specification says B04 audits main's NamespaceBackend. Its baseline statement must therefore be reconciled against the actual repository state.

Do not silently correct §12, the B04 specification or the debt register.

Present the smallest necessary owner decision if the intended target cannot be established from the accepted rulings.

7. Stage C — B04 implementation and verification

Once the B04 subject is established, implement B04 according to specification §16.

Proposed branch:

"sandbox-network-isolation/b04-namespace-f6-audit"

Starting point:

The exact verified B01 integration-base tip.

Scope:

1. Extend the shared B01 contract suite for NamespaceBackend.
2. Implement the TC-17 equivalents.
3. Use strict, typed expected-failure markers for genuine DEBT-040 violations.
4. Evaluate sibling-proxy reachability independently.
5. Convert the historical F24 probe into a reproducible committed test.
6. Record actual findings in the canonical reconciliation document.

Do not change:

- "core/sandbox/backends/namespace_backend.py"
- "admission.py"
- "contracts.py"
- "_net_proxy.py"
- DockerBackend runtime behavior.
- Capability claims.
- Frozen sandbox-fabric documents.

Test requirements:

- Every setup and positive control must prove it actually executed.
- Every expected failure must have the correct specific exception type.
- A harness defect must fail normally.
- Preserve reliable cleanup.
- Explicitly skip when required host capabilities are unavailable.
- Document why every environmental skip occurred.

Do not weaken the B01 contract suite.

B04 is diagnostic and must not implement the eventual remediation.

Run targeted tests, full sandbox tests, static analysis and drift checks. Preserve the exact output and environment fingerprint.

Open a separate B04 PR after validation. Do not merge it.

8. Stage D — Resolve every outstanding B03 question

Do not leave PR #86's questions as vague future notes.

Create one consolidated B03 decision/evidence register covering the following.

Q34-1 — Error family

The guard module currently defines its own error hierarchy to avoid the import cycle involving "DockerBackendError".

Determine the correct wiring-boundary behavior.

A candidate design is to translate guard failures into the documented DockerBackend error family while preserving the original exception as the cause.

Verify that the actual exception contract, inheritance and failure semantics are correct.

Do not silently claim that the existing guard exceptions are already "DockerBackendError" instances.

Q34-2 — Absent procfs interpretation

The conservative treatment of absent "/proc/sys/net" must be preserved unless stronger evidence justifies a different interpretation.

An unavailable procfs path must not silently establish IPv6-off status.

Document the accepted rule.

Q34-3 — IPv6 detection correctness

This is a mandatory deep review before B11.

The current kernel documentation says reading "conf/all/disable_ipv6" is not a reliable indication of whether IPv6 is enabled, and existing individual interfaces may still have IPv6 enabled even when its value is 1.

Investigate:

- Existing interface-specific "disable_ipv6" settings.
- "conf/default/disable_ipv6" for new interfaces.
- Whether an absent IPv6 sysctl directory proves permanent disablement or merely an unloaded module.
- Whether the controller and Docker daemon share the same network namespace.
- Whether Docker can create a network with IPv6 behavior that differs from the controller's detected state.
- How the new bridge's actual IPv6 state is validated.

Do not count "all=1" and "default=1" as sufficient proof of host-wide IPv6 disablement.

Determine whether AMEND-IPV6-1 is necessary.

Recommend the safest implementable detection and validation contract. Any specification change requires owner approval.

Q34-4 — Limiter versus actual networks

The current limiter counts reservations, not actual Docker networks.

B11 must establish a truthful global invariant.

Examine:

- Multiple backend instances.
- Multiple controller processes.
- Concurrent reservations and creates.
- Controller crash and restart.
- Existing labeled networks.
- Orphaned networks.
- Uncertain removal results.
- Daemon identity and daemon availability.
- Startup reconciliation and concurrent initialization.

A process-local counter is not enough if multiple independent processes can create networks.

Either establish and enforce a single-writer architecture or design a suitable cross-process coordination mechanism.

The effective limit must reflect actual host capacity, including networks already present.

Implement a real capacity probe; the B03 interface alone is not a probe.

TC-13 must prove the behavior against a real daemon.

Additional B03 proof obligations

Review and explicitly disposition:

- Reservation interruption window.
- Logging exceptions during reserve and release.
- Release only after confirmed network removal.
- Synchronous procfs reads and probe execution from asynchronous code.
- Safe use of "asyncio.to_thread" and cancellation behavior.
- Temporary inertness pin replacement during B11.
- Structured logging for all relevant decisions.

The documented interrupt window must not be dismissed as something the caller can necessarily repair. A reservation may have been taken without a usable slot handle reaching the caller.

Test the actual guard boundary and fix or formally accept every remaining residual before claiming INV-7.

9. Stage E — Consolidated owner decision packet

After B05 review and B04 evidence, prepare a single compact decision packet.

It must contain:

DG-1 — Mechanism selection

Compare T-FW, H2 and a possible hybrid using:

- Host privilege.
- Operational complexity.
- Lifecycle and failure behavior.
- IPv4 security.
- IPv6 security.
- Sidecar egress risk.
- "NET_RAW" threat coverage.
- Capacity.
- Evidence strength.

Include the actual B05 experimental findings.

Give an engineering recommendation with explicit residual risks.

Do not choose on the owner's behalf.

DG-2 — NamespaceBackend

Use the B04 results and the current-main versus integration-base discrepancy.

Clarify which implementation the decision governs.

Present the three specification outcomes:

1. Remediate the isolation contract.
2. Withdraw the capability and reopen DEBT-023 where applicable.
3. Retain an explicit, time-limited exception.

Do not make the decision on behalf of the owner.

Additional B03 decisions

Present Q34-1 to Q34-4 with:

- Existing behavior.
- Actual defect or interpretation.
- Security consequence.
- Recommended resolution.
- Required code and specification changes.
- Whether the decision is required before B10, B11, or B14.

Do not leave a question open merely because it is old.

Do not treat assistant-generated DEC-42 to DEC-46 records as owner decisions.

10. Stage F — Execute the selected architecture

Only after the relevant owner decisions are recorded.

If DG-1 selects T-FW

Follow the specification exactly:

B10 — Provisioning

- "scripts/sandbox/provision_network_isolation.sh".
- Install, verify and remove.
- Exact rule definitions.
- Port 3128 and shared source of truth.
- Idempotence.
- Evidence of actual kernel, Docker Engine and firewall backend.
- No firewall privilege inside the long-lived controller.

B11 — Lifecycle and guard integration

- Per-sandbox Docker networks.
- Correct labels and bridge naming.
- Startup reconciliation/reaper.
- Real capacity probe.
- Globally correct limiter behavior.
- IPv6 detection and validation under the accepted rule.
- Ordered creation and destruction.
- Complete cleanup.
- D10/D11 race preservation.
- All failure paths tested.

B12 — Proxy and canary

- Fixed-port proxy bound to the sandbox's own gateway.
- Dedicated pre-provisioned immutable-digest canary image.
- Positive and negative controls for every networked create.
- Fail-closed behavior.
- No silent fallback or canary omission.

B13 — C2 closure

- Remove strict B01 expected-failure markers only when the corresponding gates are earned.
- Execute G1, G3, G4, G5 and G6.
- Verify the required tests on the provisioned host.
- Record evidence, host fingerprint and limitations.
- Establish DEBT-039/040 closure only for the backend actually proven.

B21 — Capability

Restore "NETWORK_ALLOWLIST" only with C2 and "NET_NAMESPACE" evidence in the same change.

B22 — Completion

Reconcile the complete workstream status.

If DG-1 selects H2 or a hybrid

Do not implement T-FW.

Prepare an owner-approved supplement specification that explicitly addresses:

- "NET_RAW".
- The sidecar's second F6.
- ICC requirements.
- Sidecar lifecycle under DockerBackend D10/D11.
- IPv6.
- Capacity and network ownership.
- Security equivalence against the T-FW invariants.

Do not regard the existing B05 study as proof that H2 is already secure.

B14

Optional IPv6 equivalence proof, requiring an IPv6-capable host.

Until the required evidence exists, preserve the refuse-by-default requirement.

B30

Execute only after DG-2 and within its selected scope.

DEBT-041

Remain scheduled after B13 and B21, according to OD-8.

Do not pull it into the critical path without a new reason or owner ruling.

11. Verification and acceptance discipline

Use PDCA for each batch:

Plan: verify dependencies, baseline, files and acceptance criteria.

Do: implement only the authorized batch.

Check: run targeted tests, regression tests, static analysis, mutation checks where required, drift and ownership checks.

Act: fix detected gaps and repeat verification. Record the actual final result.

Every batch must provide:

- Exact base and head SHA.
- Changed-file list.
- Environment fingerprint.
- Tests and exact results.
- Failures and skips.
- Static-analysis result.
- Drift result.
- Mutation evidence when required.
- Remaining risks.
- Acceptance criteria disposition.

A green CI run is not proof of tests that skipped.

A locally passing test is not evidence of production enforcement.

An implementation is not a security closure until its required behavioral proof exists.

Keep separate statuses for SPECIFIED, PROPOSED, ACCEPTED, DECIDED, IMPLEMENTED and VERIFIED.

12. Scope and repository hygiene

The accepted master specification §15 defines the file-touch boundary.

Respect it.

Every batch gets its own branch, PR and evidence record.

No force pushes, history rewrites, unrelated merges or branch deletions.

Do not modify frozen sandbox-fabric documents.

Do not modify the H2 ownership manifest for this workstream.

Do not introduce new architecture merely to simplify implementation.

Do not change main's product behavior as part of B04.

No PR merge without explicit owner approval.

13. Definition of completion

The deferred work is complete only when the following are accounted for:

- B05 formally reviewed and accepted or corrected.
- B04 executed and its findings recorded.
- Current-main and integration-base NamespaceBackend states reconciled.
- Every outstanding PR #86 technical question has a disposition.
- DG-1 and DG-2 have explicit owner decisions.
- The selected DockerBackend mechanism is implemented and tested.
- Capacity and IPv6 requirements are genuinely enforced.
- C2 is earned with the required evidence.
- "NETWORK_ALLOWLIST" is restored only where justified.
- NamespaceBackend is dealt with according to DG-2.
- DEBT-039/040 and related debt records reflect the proven reality.
- Remaining exceptions and optional work are explicitly recorded.

A decision gate that has not received an owner decision is not complete.

An optional B14 or deferred DEBT-041 item must have its dependency and outstanding status recorded rather than silently omitted.

14. First actions in this session

Start executing, not merely drafting another plan.

1. Refresh live GitHub refs, PRs, merged commits and CI.
2. Read the complete B05 document and critically verify its acceptance.
3. Reconcile the main/B01 NamespaceBackend mismatch and DEBT-023 tracking.
4. Run the available read-only environment preflight for B04.
5. Review B03's exact merged source, test count and evidence inconsistencies.
6. Produce the B05 closeout and proceed with B04 under its established scope.
7. Prepare the consolidated owner decision packet when the evidence is ready.

If a privileged host or paid VM is required, finish all other work and request only that specific authorization.

Do not spend the session repeating completed investigations, generating multiple alternative architecture proposals or waiting on unrelated workstreams.

Primary operating principle: resolve the identified blocker, close its proof obligations, and move to the next authorized batch. No drift, no unnecessary parallelism, no hanging work.
````

## 3. Subsequent User Instructions / Corrections

| When | Instruction | Effect |
|---|---|---|
| 2026-12-12 | "Continue with the task described in the conversation above." (after a tool interruption) | Re-run the interrupted repository attach; assume nothing from it |
| 2026-12-12 to 2026-12-15 | "Continue" / "continue" (7 messages) | Keep going. **Not** a merge authorization and not a choice of DG-1 or DG-2 |
| 2026-12-12 | `/model claude-sonnet-5-5` | Session ran on Sonnet 5.5; the Opus review the task asked for was only attempted (section 1) |
| 2026-12-16 | "You can add them for now, if everything checks out, you can merge" (answer to my question about enrolling PR #140's 8 skips in the CI manifest) | Done: enrolled and, with green hosted CI, **PR #140 merged** into `b01-base`. **Interpretation, recorded as such:** I took "merge" to mean PR #140 only, since the question was about it. I then asked about #141 and #147 |
| 2026-12-16 | "Continue merging" (answer to my question whether to merge PR #141 and PR #147) | Done: both merged into `b01-base` after a re-check (green, `mergeable_state` clean, head SHAs pinned, diffs docs-only) |
| Standing, project memory | Use the owner's GitHub token per command, never store it, do not ask each time (owner, 2026-10-11) | The token was not needed: push and REST PR creation worked through the session's repository attachment |
| Standing, project memory | Never answer in French, even if the prompt is in French | Applies |
| Standing, session rules | Stop only programs this session started; end an approval request with the question in its own paragraph; `gh pr create` (GraphQL) is blocked, use `gh api repos/1h0lde4/ocbrain-v4.1/pulls` | Applied |

Safety constraint kept for every future session: do **not** write or run any probe that tests whether code inside a `NamespaceBackend` sandbox can escape its filesystem jail or other containment. A classifier stopped one earlier attempt at that. Escape resistance is NOT TESTED and stays so unless the owner arranges a dedicated review.

## 4. Goal, Scope & Success Criteria

### Goal
The task's mission: (1) finish the B05 H2 comparative-study review; (2) complete the B04 `NamespaceBackend` security audit; (3) resolve outstanding PR #86 questions; (4) prepare DG-1 and DG-2 with evidence for the owner; (5) execute the selected DockerBackend isolation architecture; (6) wire and prove capacity and IPv6 enforcement; (7) earn C2 and restore capability claims only when satisfied; (8) complete the separately gated `NamespaceBackend` disposition.

### In scope (done in this session)
Items 1 to 4, and the Q34 questions inside item 3 and 4.

### Out of scope (not authorized, per the task)
Merging any PR; choosing DG-1 or DG-2; changing production behavior outside an authorized batch; installing host firewall rules or other privileged host networking changes; paid infrastructure; protected historical documents; unrelated branches; force pushes; the H2 packet-ownership manifest. Items 5 to 8 (Stage F) wait for owner decisions.

### Success criteria
Each item is closed only with evidence (task §11 to §14). Stage F is not started, so the overall workstream is **not** complete.

## 5. Requirement Ledger

| ID | Requirement | Source | Status | Evidence | Notes |
|---|---|---|---|---|---|
| R1 | Finish B05 H2 review | task §2, mission 1 | VERIFIED and MERGED (owner's instruction 2026-12-16) | PR #141 merged into `b01-base` as `3aee7767015b631a36a9ffd5a93e589251161d7c` (head `fb6f960`), checks green | Addendum §11 (C-1 to C-5) |
| R2 | Complete B04 NamespaceBackend audit | mission 2 | VERIFIED and MERGED (owner's instruction 2026-12-16) | PR #140 merged into `b01-base` as `abb73f2` (head `8c446f5`); test file 10 passed, 4 xfailed on the disposable host; hosted CI green incl. manifest step GREEN | D5 done. The findings stay open (B04-F1, B04-F2, DEBT-040) |
| R3 | Resolve PR #86 questions (CI run, 112 vs 224, mutation rounds) | mission 3, task §4 | VERIFIED | Register §1, §2 | Ownership check for #86 stays NOT VERIFIED |
| R4 | Prepare DG-1, DG-2 decision packet | mission 4, task §9 | IMPLEMENTED and MERGED as documents; the decisions D1 to D4, D6, D8 are still open | PR #147 merged as `b63c7183173b269f81195e84a9dd136cafebd6bb` (head `ecb45bf`) | Both gates already had recorded rulings; framed as confirm or reopen |
| R5 | Q34-1..4 each with behavior, defect or interpretation, consequence, resolution, change, needed-before | task §8, §9 | IMPLEMENTED (as proposals) | Register §4, §5; packet §4 | Proposals untested against Docker |
| R6 | Execute selected DockerBackend architecture | mission 5 | BLOCKED on owner (D1, D3, D8) | none | Stage F, not authorized |
| R7 | Wire and prove capacity / IPv6 enforcement | mission 6 | DEFERRED (B10 to B13) | none | Guard module is inert: nothing imports it |
| R8 | Earn C2, restore capability claims | mission 7 | NOT EARNED | DEBT-039, DEBT-040 open | |
| R9 | NamespaceBackend disposition | mission 8 | BLOCKED on D2 | packet §3 | B30 after the decision |
| R10 | No merge, no DG choice, no host firewall rules, no paid infra | task authorization | KEPT | none done | |
| R11 | Do not modify the H2 ownership manifest or frozen sandbox-fabric docs | task §12 | KEPT | `git diff` of the three PRs | |

## 6. Current Verified State

### VERIFIED (evidence in section 13)
- PR #86 merged (merge `ee4294b`, head `cdc16193`); the merge tree equals the head tree; CI run 45736208613 succeeded on that head; the ownership step was skipped, so ownership is NOT VERIFIED.
- B03 guard tests at the merged state: 224 passed; an 8-mutation spot-check was caught 8 of 8.
- B04: `F6` reproduces on `NamespaceBackend` at the base (host `0.0.0.0` services reachable through the gateway); within one process a sibling's proxy is not reachable.
- IPv6 detection: the merged guard reported OFF while a peer namespace connected over IPv6 (QEMU guest, experiment A, E2).
- On a hand-made sandbox-shaped bridge, IPv6 reach to a host service existed without rules and stopped after one `ip6tables` rule (experiment B).
- Plumbing replica: with two veth/netns pairs sharing `10.200.0.1/30`, the first-created side connected to listeners on the shared address and the second reached none.
- `main` (at `18db156`) passes `env=request.env or None` to the sandbox, so an empty `env` inherits the host environment (sentinel check, 2026-12-14); no `NETWORK_ALLOWLIST` on `main`'s `NamespaceBackend`.

### IMPLEMENTED BUT NOT VERIFIED
- All three PRs' documents (their accuracy rests on the evidence above plus one independent review).

### PROPOSED (untested against Docker)
- Q34-1 translate guard errors at the B11 boundary; Q34-2 accept the absent-`/proc/sys/net` narrowing; Q34-3 four-plus-one IPv6 layers; Q34-4 ownership, lock keyed on the daemon, lease, daemon-derived count.

### DEFERRED / BLOCKED
Stage F (B10 to B14, B21, B22, B30); D1 to D8 in the packet.

### UNKNOWN
Docker's own IPv6 settings on an IPv4-only bridge; `ip6tables` behavior on a host with `ipv6.disable=1`; first-to-second reach through the real backend; behavior on rootless or remote daemons; the `legacy` iptables variant and Docker's nftables backend; jail, capability and seccomp completeness of `NamespaceBackend` (NOT TESTED).

## 7. Git / Repository Checkpoint

- Primary repository: `1h0lde4/ocbrain-v4.1` (public)
- Base branch of the stack: `sandbox-network-isolation/b01-base`, now `b63c7183173b269f81195e84a9dd136cafebd6bb` after PRs #140, #141 and #147 (it was `ee4294b`); `main` at `41cf1f3` when last checked (the sandbox files and the specification are unchanged since `c94a4f5`; unrelated auth work moved it) (sandbox files unchanged since `c94a4f5`)
- Work branches and tips (all pushed, no force pushes):

| Branch | Tip | PR (into `b01-base`) |
|---|---|---|
| `sandbox-network-isolation/b04-namespace-f6-audit` | `8c446f5465bdbfb1e59ddd0f9bb81433a103428c` | #140 **merged** (merge `abb73f2e99644e9c9987fbf1e20334896a2eb193`) |
| `integration/sandbox-network-isolation/b05-h2-comparative-study` | `fb6f960de1693d9f4aeeaf18892bf418681735fb` | #141 **merged** (merge `3aee7767015b631a36a9ffd5a93e589251161d7c`) |
| `sandbox-network-isolation/dg-decision-packet` | `ecb45bf` (merge of the new base `abb73f2`, then a state update) | #147 **merged** (merge `b63c7183173b269f81195e84a9dd136cafebd6bb`) |
| `handoff/sandbox-network-isolation-deferred-20261215` | the tip of this branch; parent `05144b1` | none |

- Transfer commit: the three tips above (implementation state). Handoff commit: the tip of this branch (a file cannot contain its own hash)
- Working tree: clean for the transferred workstream at the time of writing
- Remote push status: all branches pushed; verification in section 13
- Submodules: none relevant

## 8. Active Files / Modified Files / Artifacts

- `tests/core/sandbox/test_network_isolation_contract_namespace.py` (PR #140, new, ~820 lines): the NamespaceBackend conformance cases and the two-process addressing case
- `docs/architecture/sandbox-execution-fabric-existing-code-reconciliation.md` (PR #140): section 23 appended, including 23.9 (review addendum)
- `docs/architecture/sandbox-b05-h2-comparative-study.md` (PR #141): section 11 review addendum
- `docs/architecture/sandbox-network-isolation-decision-packet.md` and `docs/architecture/sandbox-b03-evidence-and-q34-register.md` (PR #147), plus two experiment scripts `sandbox-b03-evidence-ipv6-probe.py.txt` and `sandbox-b03-evidence-ip6tables-probe.py.txt`
- External, not in the repository: the throwaway QEMU guest and kernel packages used for the IPv6 experiments, in the old session's scratch only. The two committed scripts and the register's method section reproduce them; the guest itself cannot be reproduced byte for byte.

## 9. Changes Made

Documents and one test file only. No production code, no CI configuration, no specification, no manifest changed. The B04 test file's only post-review change is a docstring. Contracts: none changed. Governance: none. Security: findings recorded (sections 6, 15).

## 10. Decisions & Rationale

| ID | Decision | Status | Authority | Evidence | Reopen condition |
|---|---|---|---|---|---|
| DE1 | DG-1 mechanism: T-FW (DG-1(a)) | ACCEPTED by the owner 2026-12-05; recorded in the rev15 integration report §12.14 on `handoff/pr86-stack-integration-20261208`; **not** written into the specification | Owner | rev15 §12.14; project memory | Owner reopens (packet §2 gives the case) |
| DE2 | DG-2 policy: no time-limited advertised-but-unproven exception; if F6 reproduces prefer remediation, else withdraw and reconcile DEBT-023 | ACCEPTED policy, owner 2026-12-11 (project memory); F6 reproduced | Owner | packet §3 | Owner reopens |
| DE3 | Treat B04-F1 as a candidate cross-sandbox reach, not only availability | Decided in this session after review | Evidence (section 13, replica) | reconciliation §23.9 | A backend-level test shows no reach |
| DE4 | Enrol the 8 new B04 skips in the CI manifest (manifest 0.3.0, pin tests 26 skips and 112 entries) | **DONE**, authorized by the owner 2026-12-16 (two files outside spec §15) | Owner | commit `8c446f5`; hosted run: manifest GREEN, 2786 passed, 26 skipped, 9 xfailed | If a hosted runner passes the OD-15 gate, 4 of the 8 xfail and the manifest goes red by design (provenance says so) |
| DE5 | Do not modify the earlier decision pack (rev 2, not in the repository) | Kept | Task | | |
| DE6 | Handoff stored under `handoff-evidence/` | Chosen to avoid overwriting root `handoff.md` v3 | This session | | Owner prefers another place |

## 11. Investigation Already Performed

| Area | Inspected | Result | Revisit trigger |
|---|---|---|---|
| PR #86 | Merge commit, head, base, trees, CI run 45736208613, artifacts, guard module and tests | Reconciled; counts explained | Base or head changes |
| B03 test counts | Three commits' counts, reviewer figures, fresh run | 224 passed now; the PR description's 112 is stale | |
| B04 | Base `NamespaceBackend`, shared conformance cases, F6, TC-03, allocator, environment passthrough, main-versus-base | Section 23 of the reconciliation document | Backend code changes |
| B05 | Study, review addendum | C-1 to C-5 | |
| IPv6 | Kernel documentation, guard code, QEMU guest experiments A and B | Register §3 | Another kernel or Docker run |
| Main versus base | Records for DEBT-023, the CVE mitigation, `NETWORK_ALLOWLIST` | Commits `1b61b69`, `1cc2afa` are not on `main` | `main` moves |
| CI manifest | `scripts/ci_junit_manifest.py` | Unlisted skip is red | |
| Not investigated | Docker daemon behavior, provisioned host, rootless or remote daemons, jail and capability completeness, Python 3.11 CI evidence for the new files | | Stage F |

## 12. Failed Attempts / Dead Ends

- A virtualenv interpreter outside `/usr` is not visible in the jail: use `/usr/bin/python3.12` with `PYTHONPATH`. Do not retry.
- `NO_PROXY` inherited into the sandbox changes results: unset it for tests.
- `gh pr create` (GraphQL) is blocked: use the REST call.
- A probe that tested jail escape was stopped by a classifier: never write or run it (section 3).
- PR #141's first push run showed 76 "no such object: alpine:3" failures because the branch predates CI's Docker provisioning; merging the base into the branch fixed it. Not a product failure.
- QEMU guest: needed `LD_LIBRARY_PATH`, `busybox depmod`, and the `libcrc32c` module before `nf_tables` loaded. Do not redo without those.
- Opus review: two usage-limit stops, then Sonnet fallback (section 1).

## 13. Verification Evidence

| Check | Command or source | Result |
|---|---|---|
| Guard tests at base export | pytest of the B03 guard tests | 224 passed |
| Mutation spot-check | 8 hand mutations | 8 of 8 caught |
| B04 file after review edit | `python3.12 -m pytest tests/core/sandbox/test_network_isolation_contract_namespace.py -q`, root, disposable VM | 10 passed, 4 xfailed; no leftover netns or veths |
| B04 hosted CI before enrolment | run for `529b103`, `tests` job | red only at the manifest step: 8 unlisted outcomes; pytest 2786 passed, 26 skipped, 9 xfailed |
| B04 hosted CI after enrolment | run for `8c446f5`, job 153025389991 | `junit manifest check: GREEN`; pytest 2786 passed, 26 skipped, 9 xfailed; typecheck-b03 and drift-and-ownership success (ownership step not verified, O1); PR `mergeable_state` clean; no reviews |
| Local manifest tests | `tests/test_ci_junit_manifest.py` and `tests/test_ci_workflow_config.py`, Python 3.12 | 228 passed, 2 failed; the same 2 fail on the unchanged tree because the local interpreter has pytest 9.1.1, not the pinned 9.2.0 (environmental; hosted CI passed) |
| Merge of PR #140 | `gh api -X PUT .../pulls/140/merge` with the head sha, merge method `merge` | merged; `b01-base` is `abb73f2`; head `8c446f5` is its ancestor; `main` unchanged at `18db156` |
| PR #141 hosted CI | head `fb6f960` | tests, typecheck-b03, drift-and-ownership success; Graphify neutral |
| PR #147 hosted CI | heads `05144b1` and `ecb45bf` | tests, drift-and-ownership, typecheck-b03 success on both; Graphify neutral. A docs-only change, so this says nothing about sandbox behavior |
| Merges of PR #141 and PR #147 | `gh api -X PUT .../pulls/{141,147}/merge` with the head sha, merge method `merge` | both merged; `b01-base` is `b63c718`; heads `fb6f960` and `ecb45bf` are its ancestors; the merged tree has the packet, register, scripts, B05 study and section 23 |
| Drift check | `python3 scripts/check_drift.py` | exit 0 on the packet branch |
| Secret scan | grep for token patterns in the new files | none |
| Remote verification | `git ls-remote origin refs/heads/<branch>` for each branch | see the final section of the session report; re-run in section 18 |
| Independent review | one subagent (Sonnet fallback) | 1 blocker, 9 should-fix, 2 nits; each checked; the blocker confirmed by replica, items on B04 test weaknesses confirmed by reading and not changed |

Limits: the experiments ran in a disposable guest or a disposable VM; nothing ran on a provisioned Docker host; the replica is not the backend.

## 14. Environment / Tooling Assumptions

Linux disposable session VM, root; Python 3.12 at `/usr/bin/python3.12` with a scratch virtualenv's `site-packages` on `PYTHONPATH` (the old scratch may be gone); `iproute2`, `iptables`; cgroup v1 memory and pids writable (the OD-15 gate in the test file); `NO_PROXY` unset for tests; QEMU 8.2.2 only for the IPv6 guest. CI: pull requests into `main` and `b01-base`; pushes to `main`, `h2/**`, `integration/**`. Secrets: the owner's preference block contains a plaintext GitHub token. It is not recorded here and was not needed; the owner should consider rotating it.

## 15. Unresolved Questions / Risks / Blockers

1. D1 to D8 in the packet (owner). Work may continue only on items not depending on them.
2. B04-F1 first-to-second reach through the real backend: UNKNOWN, needs a two-process case with both alive.
3. Q34-3 layers: untested on Docker and on hosts with `ipv6.disable=1`.
4. Q34-4 reaper hazard: INFERRED from spec §10.
5. B04-F2: affects `main`; no caller today; needs a fix before one exists.
6. `main`'s `KNOWN_ISSUES.md` records DEBT-023 resolved and mentions the CVE mitigation although neither commit is on `main`; needs its own PR from `main`. B04-F1 and B04-F2 have no debt rows.
7. Jail, capability and seccomp completeness of `NamespaceBackend`: NOT TESTED. The owner was told in chat that a dedicated review is advisable.
8. (closed) Hosted CI for PR #140 was red until D5; enrolled and merged 2026-12-16.
9. Proxy reach beyond the allowlist's intent (`_net_proxy.py` lines 145, 157): needs a ruling whichever mechanism is chosen.

## 16. Relevant Information / References

Spec: `docs/architecture/sandbox-network-isolation-master-specification.md` (§4, §7, §9, §10, §12, §15). Rev15 report on `handoff/pr86-stack-integration-20261208` (§12.13, §12.14). Redesign study §5 O3 and the B3 study (line 115): the unevaluated Unix-socket option. Kernel documentation: `ip-sysctl` for `disable_ipv6`. Docker: CVE-2024-32473; gateway mode `isolated` needs Engine 28.0.0 or later.

## 17. Next Steps

1. Wait for the owner's answers to D1 to D8. Do not infer them from "continue".
2. (done 2026-12-16) D5: enrolment and merge of PR #140.
2a. (done 2026-12-16) PR #141 and PR #147 merged on the owner's "Continue merging". Nothing is open in this stage except the owner decisions in the packet.
3. If D1 and D3 are confirmed and a disposable host with root, Docker 29.8.0 or later and iptables, and permission for firewall rules are provided: start B10 (provisioning script with the `ip6tables` decision), then B11, B12, B13; in B11 replace the inertness test with wiring tests (register §5).
4. If D2 is confirmed as remediate: B30 with unique addressing first, the environment fix, IPv6 in scope, and a two-process test with both sandboxes alive; if withdraw: change `create()` as well as the capability.
5. Separate PRs from `main`: `KNOWN_ISSUES.md` corrections and rows for B04-F1, B04-F2; the B04-F2 environment fix.
6. Before B10: run the one-time check of Q34-3 layer 3 on a real Docker daemon.

## 18. Resume Instructions

1. `git fetch`; confirm the branches and tips in section 7 (`b01-base` should be at or after `b63c718`), and that `main` has not moved in `core/sandbox` or in the specification.
2. PRs #140, #141 and #147 are merged; read any new comments on them or on the base before acting.
3. Read the packet and the register; do not redo the investigation in section 11 unless a revisit trigger fired.
4. Ask the owner only for the open decisions in section 15 that block the next step.
5. Do not merge anything.

## 19. Transfer Status

TRANSFER READY for the documents and tests of this stage, once the push of this branch is verified (checked after the push, see the session report). Stage F is not started by design.

## 20. Addendum, 2026-12-17: DG review recorded, and B10 started

This addendum supersedes sections 17 and 18 where they differ. It was written by the same session after the original transfer; the repository, not this text, is the authority.

### 20.1 Instruction received after the transfer

| When | Instruction | Effect and interpretation |
|---|---|---|
| 2026-12-16 09:19 UTC | "review DG-1/DG-2 and if nothing is wrong confirm it, do the same with Q34 proposals. afterwards, start B10" | The review found nothing that changes a recommendation; DG-1 (T-FW) and DG-2 (remediate via B30) were recorded as ACCEPTED, not VERIFIED, with the owner's own earlier choices cited (2026-12-05, 2026-12-11), in PR #149. "Start B10" was read as authorizing B10's bounded implementation (script, tests, docs, branch, push, PR). **It was not read as permission to install firewall rules in a real host's network namespace, and none were installed.** "Continue" messages after it are still not merge authorizations |

### 20.2 What exists now (all pushed, none merged)

| PR | Branch | Tip | State |
|---|---|---|---|
| #149 decision record (DR-1 to DR-6, spec amendment notes) | `sandbox-network-isolation/dg-confirmation-record` | `950686826a2c539e319a12c683e6856d53ba23aa` | open; hosted CI green (`tests`, `drift-and-ownership`, `typecheck-b03`); `mergeable_state` clean; the only comment is a bot notice that its reviews are paused |
| #151 B10 provisioning script and tests | `sandbox-network-isolation/b10-provisioning` | `65b9b2e8b2f7c5d56982f3f818150e2a2cbd9b60` (implementation `3ed15d5`, evidence record `f6b73d8`, hosted result `65b9b2e`) | open; `drift-and-ownership` and `typecheck-b03` green; `tests` red **only** at the JUnit manifest step: 5 unlisted skips, exactly the root-only `test_tc20_real_*` cases, reason `requires root, unshare and the nf_tables variant of iptables and ip6tables (rules are installed only inside a throwaway network namespace)`; pytest itself `2826 passed, 31 skipped, 9 xfailed`. Run 50011702186 on head `f6b73d8` |

B10 evidence is in section 24 of `docs/architecture/sandbox-execution-fabric-existing-code-reconciliation.md` on the B10 branch: 45 test cases pass on the session host (three runs), five applied mutations each fail the suite, the host firewall digest `e3b0c44298fc` (empty) was unchanged before and after every run, and no rule was installed in the host namespace. **NOT TESTED:** enforcement (TC-01 to TC-04, the canary), B10's Docker-level steps (the E9 re-run and TC-04's precondition; no Docker daemon on the session host), the IPv6 rule on a kernel with an IPv6 stack (the host has none), a non-empty host ruleset, firewall managers, persistence, the legacy iptables variant.

### 20.2a Update, later on 2026-12-17

The owner replied "authorised" to the question whether to enrol the five root-only B10 skips in the CI manifest. Done in commit `8a5f3af` on the B10 branch (manifest 0.4.0, 31 skips, 117 entries). PR #151 tip is now `7fa0384468f093c91535827dcc041e7ee5bb6f37`; hosted run 50087999697 on `8a5f3af`: `tests` green, manifest check GREEN, `mergeable_state` clean. This supersedes the "red only at the manifest step" row of 20.2 and item 1 of 20.3. The authorization covered those five entries only; it is not a merge authorization. Nothing is merged.

### 20.3 Open items that need the owner (unchanged in kind, updated in detail)

1. ~~**CI manifest enrolment for PR #151**~~ RESOLVED, see 20.2a. Was: **CI manifest enrolment for PR #151**: five `env-skip` entries in `tests/ci/pytest-execution-manifest.json` plus the pin tests in `tests/test_ci_junit_manifest.py`, identities in §24.3. The 2026-12-16 authorization covered B04's entries only; not applied.
2. **A host for B10's Docker-level steps** (and B11 to B13): root, Docker 29.8.0 or later, iptables, and permission to install firewall rules there. D6 (does the session host count as a disposable VM) is still the owner's call.
3. **Merging** #149 and #151: no merge without the owner's explicit word.
4. Still open from section 15 and the decision record §5: the proxy dial-anywhere ruling on `_net_proxy.py`; the Unix-socket relay option; the `KNOWN_ISSUES.md` PR from `main` (B04-F1/F2 rows, DEBT-023 record); jail, capability and seccomp review of `NamespaceBackend` (NOT TESTED; do not write or run an escape probe).

### 20.4 Updated next steps and resume

1. `git fetch`; confirm #149 and #151 tips above, that `b01-base` is still `b63c718` unless the owner merged something, and read any new comments.
2. Do not start B11 to B14, B21, B22 or B30: they are gated on the owner's host and enrolment decisions above.
3. When B11 adds the shared constants (port 3128, prefix `ocbsbx`) to the backend, replace the deliberate pin `test_the_backend_defines_neither_shared_constant_yet` with the S4 equality test; do not delete it.
4. Do not merge anything.

## 21. Addendum, 2026-12-21: B11

- **State.** B10 Docker-level evidence was done in the disposable VM (reconciliation 24.8, 24.9). B11 is implemented on `sandbox-network-isolation/b11-lifecycle` (head `ce26a35`), PR #155, base `sandbox-network-isolation/b01-base` so that CI runs; it also shows B10's commits until #151 merges. Nothing is merged. Evidence and limits: reconciliation section 25.
- **Hosted CI is red:** only the four TC-03 variants, `XPASS(strict)` (25.9). Waiting on the owner's decision about removing their markers and updating the manifest entries.
- **To confirm:** DR-6 (PROPOSED), the IPv6-before-capacity order, the `ci.yml` IPv6-off step, two extra test files. From B11 on, networked sandboxes are refused on hosts with IPv6 on.
- **Next after the decision:** B12 (fixed proxy port and canary; replace the `3128` pin with an equality test), from `b11-lifecycle`.
- The session ran on Sonnet 5.5 and then 5.6, not the Opus the task asked for.

## 22. Addendum, 2026-12-23: TC-03 approval, CI green

This supersedes section 21 where they differ.

- **Owner decision.** On 2026-12-22 01:27 the owner answered "Yes" to: "Do you approve removing the four TC-03 \"expected to fail\" markers on PR #155, changing their four CI manifest entries to \"expected to pass\", and updating the two tests that check those lists?" It is not a merge authorization.
- **Applied** in `a246192` (branch `sandbox-network-isolation/b11-lifecycle`, pushed): reconciliation section 25.9.
- **Hosted CI on `a246192`:** tests (3027 passed, 31 skipped, 5 xfailed; verdict green), typecheck-b03 and drift-and-ownership all succeeded.
- **Local:** sandbox and CI test files 853 passed, 97 skipped, 4 xfailed, 2 failed (the `TestExecutionChecksSteps` pair, which also fails on this host without the change); one A9 test deselected for host reasons.
- **Still open:** DEBT-039 (TC-04), DEBT-040 (TC-01, TC-02, TC-04). #149, #151, #155 unmerged. The "To confirm" list in section 21 stands.
- **Next step:** B12 from `b11-lifecycle` (fixed proxy port 3128 and canary; replace the pin test with the S4 equality test), stopping at genuine owner decisions.

## 23. Addendum, 2026-12-25: B12

- **Owner decision 2026-12-24** ("Accept b12 solution"): digest-pinned busybox canary; CI pulls it and installs the two rules on the hosted runner only.
- **State:** `sandbox-network-isolation/b12-canary`, PR #160, code `0e96fc4` plus a docs commit. Evidence: reconciliation section 26. Nothing merged.
- **Waiting on the owner:** removing the TC-01, TC-02 and TC-04 markers (CI is red only for their XPASS). Also to confirm: no canary timer.
- **Not done:** independent review of the B12 diff; B13.
- VM job for the refusal checks: `vm-harness/job-b12.sh` and `vm-harness/b12_checks.py`.

## 24. Addendum, 2026-12-30: review of #160

- **Merged by the owner on 2026-12-26:** #149, #151 and #155, into `sandbox-network-isolation/b01-base` (now `c0139f5`). This supersedes "not merged" for them above.
- **Owner request 2026-12-28:** "review #160 and its errors".
- **CI errors:** only the four XPASS(strict) cases (TC-01, TC-02, both TC-04).
- **Review:** an independent review of the B12 diff found four defects or test gaps; fixed in `f9f3195`, recorded in reconciliation 26.5 (`102117f`).
- **Verification:** hosted CI on `f9f3195`: 3051 passed, 31 skipped, 1 xfailed, 4 XPASS failures, 0 unlisted. Local sandbox and CI tests: 1126 passed, 97 skipped, 4 xfailed, 3 known environmental failures (A9 needs Docker; the two `TestExecutionChecksSteps` cases); `mypy --strict` and the drift check pass. The VM checks were not rerun on the fixed code.
- **Waiting on the owner:** the TC-01, TC-02 and TC-04 markers; no canary timer; the negative probe covers one host port only (26.5); merging #160.
- **Next:** B13, once the markers are decided.

## 25. Addendum, 2026-12-31: B30 started

- **Why now:** B30 depends on B04 (merged) and DG-2 (decided, DR-2), not on #160.
- **Done:** B04-F2 fixed on `sandbox-network-isolation/b30-namespace` (`36e7e63`), draft PR #167 into `b01-base`; hosted CI green. Behaviour change: `NamespaceBackend` sandboxes get a fixed system `PATH` and `request.env`, not the controller's environment.
- **Left in B30:** B04-F1 (unique addressing across processes), the veth host rule, canary and fail-closed gate (need #160), IPv6, the strict markers, the reconciliation entry (after #160, which adds section 26).
- **Still waiting on the owner:** the markers and merge of #160; merge of #167.
