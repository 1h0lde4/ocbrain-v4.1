# B04: baseline and evidence-route rulings (OD-14 and OD-15), DRAFT

**Status:** PROPOSED. Drafted locally on 2026-12-10 (facts re-verified 2026-12-11) at the owner's request ("I accept your proposals"). Nothing here is a ruling, and nothing here starts B04, authorizes a host, or changes a repository, branch, PR or setting. The owner turns a proposed row into RULED by changing one word and adding the date.
**Files that go with this document:** `spec_patch_draft_20261210_v3_incremental.diff` (apply after v2) and `spec_patch_draft_20261210_v3_cumulative.diff` (against the specification as stored at `b01-base`), both for `patch -p1`.
**Evidence tags:** `[VERIFIED]` read or run in this session on 2026-12-10; `[INFER]` my reasoning, not an observation; `[PROPOSED]` a decision awaiting the owner.

## 1. The two questions

1. **Baseline (OD-14).** B04's Baseline row says "`main`'s `namespace_backend.py`". Which file does B04 actually audit?
2. **Route (OD-15).** B04's acceptance needs the F6 case to fail for the documented reason. The test preflight needs a writable cgroup v1 memory controller. Where does that run come from?

## 2. Facts

| # | Fact | Evidence |
|---|---|---|
| 1 | `main`'s `namespace_backend.py` (blob `b058fd7fc3a55321a55e835f1416a63cf6ca437d`) declares `NETWORK_DENY_DEFAULT` and no `NETWORK_ALLOWLIST`. Its `admission.py` (blob `e82c243aa6cfefd38a521f55476ffb283938fd09`) rejects a non-empty `allowed_hosts` unless the backend supports `NETWORK_ALLOWLIST`. `[VERIFIED]` | `git show` at `main` `4fb2de714ebcf6a182523800e8b13f39b14e69f5` (read 2026-12-10 at `be7519a3fae7`; re-verified 2026-12-11 after `main` moved: same blobs, and #134 and #135 changed no sandbox path) |
| 2 | On `main`'s tip, `NETWORK_ALLOWLIST`, `AllowlistProxy` and `_setup_allowlisted_network` appear in no file under `core/` or `tests/`. `_net_proxy.py` was never added on `main` (no commit with `--diff-filter=A`). `git log -S NETWORK_ALLOWLIST` on `main` for `namespace_backend.py` returns nothing; only two commits (2026-09-12) ever touched that file there. `[VERIFIED]` | `git grep`, `git log` on `main` (819 commits at `be7519a`, 824 at `4fb2de7`; same result at both) |
| 3 | The stack's version (blob `533e86d30b841fa7a17a10c5f5b93d6007de70c6`) first adds `NETWORK_ALLOWLIST` in commit `1b61b69` (2026-09-13, "Sandbox-fabric: close DEBT-023 (allowed_hosts via veth+netns+proxy)"). That commit is an ancestor of `b01-base`, of the `sandbox-fabric` tip and of PR #86's head, and **not** an ancestor of `main`. `[VERIFIED]` | `git log -S`, `git merge-base --is-ancestor` |
| 4 | `main`'s `KNOWN_ISSUES.md` records DEBT-023 as "Resolved (Sept 13, 2026)", describing `NamespaceBackend._setup_allowlisted_network()` and `_net_proxy.py`, and cites "commit `1b61b69` on `sandbox-fabric`". Fact 2 shows that code is not on `main`. DEBT-040 says "`NamespaceBackend` (on `main`, which claims `NETWORK_ALLOWLIST`)" and that the F6 case was "observed once, by an unmodified-backend scratch probe on one host"; the probe is not in the repository. `[VERIFIED]` | `KNOWN_ISSUES.md` lines 96 and 104 on `main` (identical at both tips; the only row that changed is DEBT-028) |
| 5 | The specification (as at `b01-base`) says in section 12 that the backend "advertises `NETWORK_ALLOWLIST` on `main`", says in B04's Acceptance row that "`NamespaceBackend` allocates a distinct /30 per sandbox" (true only of the stack's file), and names `main`'s file only in B04's Baseline cell. `[VERIFIED]` | `spec_b01base.md` lines 181, 358 and the B04 table |
| 6 | The same three files are identical at `1b61b69`, at `b01-base` and at the `sandbox-fabric` tip: `namespace_backend.py` `533e86d3…`, `admission.py` `cf704293cc2c0df9325d9436aa2b96462e8c0658`, `_net_proxy.py` `c603deaa8ac6e79bdffb7d6799416f300ae96df6`. `1b61b69` is 249 commits before `b01-base` and holds no file of the B01 suite. `[VERIFIED]` | `git rev-parse ref:path` |
| 7 | The preflight `_namespaces_available()` requires `unshare --user --map-root-user --net --fork -- true` to succeed and `/sys/fs/cgroup/memory` to exist and be writable. The Codespace probe showed `cgroup2fs` and no such directory; the hosted runner skips the 14 `NamespaceBackend` tests (report §10.2). `[VERIFIED]` for the code and the probe paste | `tests/core/sandbox/test_namespace_backend.py` |

**Reading `[INFER]`:** the F6 observation in DEBT-040 came from a tree with the stack's networking, not from `main`'s code. The probe's source tree is not recorded, so this stays an inference.

## 3. OD-14: the baseline

**Proposed ruling.** B04 audits the base branch's `NamespaceBackend`: the three blobs above, as at `b01-base` `e2266603cf215c301af4a6b47124b44730d41f0f`. The B04 branch is cut from the base branch; the evidence records the blob ids actually under test and reports any difference before the run is used. The words "`main`'s `namespace_backend.py`" in B04's Baseline row and "on `main`" in section 12 are read accordingly. B04 records the provenance in its findings section and does not edit `KNOWN_ISSUES.md` (OD-7).

| Alternative | Result |
|---|---|
| A. Keep "`main`'s file" literally | **Rejected.** Fact 1: `main`'s backend rejects `allowed_hosts` at admission, so the F6 case cannot occur and B04's acceptance (a failure "for the documented reason") cannot be met; a green result would show nothing |
| B. Pin commit `1b61b69` | **Rejected.** Fact 6: no B01 suite exists there, so the shared cases cannot run on that commit. Blob ids give the same precision without that problem |
| C. Base-branch SHA plus the three blob ids | **Proposed** |
| D. Wait until the stack is on `main`, then audit `main` | **Rejected for B04.** The owner's sequence is B04 before DG-2 and one integration at the end; B04's result is an input to the decision about this very backend |

**Consequences.**
- B04's findings describe the stack's backend. They say nothing about `main`'s current behavior, which is deny-all. `[INFER]`
- Integration brings `NETWORK_ALLOWLIST` and the observed F6 exposure to `main`. DG-2 outcome (b) in the specification says withdrawal "changes behavior on `main`"; relative to `main` today, withdrawing after integration would restore `main`'s present behavior (admission rejects `allowed_hosts`). `[INFER]` This is an input for DG-2, not a decision.
- Two documentation statements on `main` describe code `main` does not contain (facts 2 and 4). They become true at integration. Until then they mislead anyone auditing `main`. **Owner's choice, not proposed as a ruling here:** (i) a separate `KNOWN_ISSUES.md` PR (OD-7) that qualifies DEBT-023 and DEBT-040 as "on `sandbox-fabric`, not on `main`"; (ii) leave them until the integration PR, where they are true. B04's findings section records the discrepancy either way.

**Reopen conditions.** The three blob ids at `b01-base` change; the owner re-bases or renames the base branch; B04's evidence contradicts fact 3; the owner decides B04 should audit `main` after integration.

## 4. OD-15: the evidence route

**Proposed ruling.** B04's gated run is made once on a disposable host that meets the preflight (a writable cgroup v1 memory controller, root, `unshare`, `ip`), recorded under OD-6 as local evidence; the host is created for the run and removed after it. A skip is not an acceptable B04 result. Hosted CI, which skips these cases, is recorded as a limit and not as evidence. Making `NamespaceBackend` run on a cgroup v2-only host is not part of B04 and is decided with DG-2. The runbook is in `B04_cgroup_v1_host_runbook_DRAFT_20261210.md`.

| Alternative | Result |
|---|---|
| a. Disposable cgroup v1 host, one run | **Proposed.** Matches B04's own Risks row ("where it skips in CI the evidence is local") |
| b. Give `NamespaceBackend` a cgroup v2 path first | **Not part of B04.** Needs a change to `namespace_backend.py`, which B04 forbids, and only makes sense if DG-2 chooses remediation. Design input is in `ADR_PROPOSED_host_interface_independence_DRAFT_20261210.md` |
| c. Accept the skip as B04's result | **Rejected.** The acceptance row needs a strict failure; a skip proves nothing |
| d. Use the Codespace or a hosted runner | **Not capable.** `cgroup2fs` only, so the preflight skips |

**Reopen conditions.** A v1-capable host cannot be obtained (then B04 is BLOCKED, not waived); the preflight changes; DG-2 withdraws the claim before B04 runs (then B04's purpose changes and needs a fresh ruling).

## 5. What the v3 patch changes in the specification

| Edit | Where | Effect |
|---|---|---|
| S1 | Section 12, first bullet | "It advertises `NETWORK_ALLOWLIST` on `main`" becomes a statement about the base branch's backend and about `main`'s own file |
| S2 | B04, Baseline | Names the base branch's three files by blob id; "not `main`'s `namespace_backend.py`" |
| S3 | B04, Requirements | A skip is not an acceptable result |
| S4 | B04, Risks | The gate includes the cgroup v1 memory controller; local evidence from a disposable host |
| S5 | Section 19 table | New rows OD-14 and OD-15, both PROPOSED |
| S6 | Section 19, "Still open" | One line for OD-14 and OD-15 |

Apply tests run 2026-12-10: `patch -p1 --dry-run` then apply, (1) v2 followed by the incremental v3, and (2) the cumulative v3 alone, on a copy of the specification stored at `b01-base` (sha256 `cda3ce85ff69a9e6008188b9254375bd5a90df6f6a4a6e309e396e4892ab31fb`). Both give a file with sha256 `187c8640c38d82d939c721447d6cebb942fab8db7638e24de31dfaa96f647da8`. The incremental diff has sha256 `1a715539b3fa…`, the cumulative `cb9b97769631…`.

## 6. Not decided, not authorized, not started

B04 itself and its branch; any host or VM; any edit to `KNOWN_ISSUES.md`; DG-2; the ADR; applying this patch to any branch; any PR. Each needs its own instruction.

## 7. Limits

I did not run `NamespaceBackend`, the probe or any suite in this session. The file and ancestry facts come from local clones of the repository, read on 2026-12-10 (`main` at `be7519a3fae7`) and re-checked on 2026-12-11 (`main` at `4fb2de714ebc`). The statement that the stack's file is the one DEBT-040's probe used is an inference.
