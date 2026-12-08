# DQ-3: descriptive "Files" items in the specification, proposed for your review (2026-12-07)

**Status: PROPOSED, design only. Version 2 (2026-12-08): row D3-15 and finding F-1 updated for your decision to add a ruling.** You accepted DQ-3 on 2026-12-07 as "you review a list I propose". This is that list. It is not a manifest, nothing here is built, and no name below is decided: where a file name does not exist yet, the row says so and leaves the name to you. Sources: the specification as stored at `b01-base` `e226660` (the "Files" row of each packet, and section 15 / OD-7), and `git ls-tree` of `b01-base` and of the B05 branch, both read on 2026-12-07.

## Scope of the list

Per DQ-5 (accepted 2026-12-07) the lower layers count as a verified foundation range and are not re-checked. At `b01-base`, B01 and B02 are present (merge commits for PRs #78 and #84 in `git log sandbox-fabric..b01-base`); B03 is PR #86's head. The rows below therefore cover B04, B05, B10 to B14, B21, B22 and B30. B00's row says "none"; it is a baseline decision, not a file change.

## Kinds

- **EXACT**: the row names a path or a file that exists, so a check can pin it.
- **DESCRIPTIVE**: the row names a kind of file ("tests", "the new module"), so a check cannot pin it until a name or a pattern is chosen.
- **HUNK**: the row limits a change inside a file (`_CAPS` only). Under DQ-6 (accepted) this stays a MANUAL review item, recorded NOT VERIFIED.

## The list

| ID | Packet | Spec "Files" wording | Item | Kind | State at `b01-base` | What I need from you |
|---|---|---|---|---|---|---|
| D3-01 | B04 | "the suite from B01; the reconciliation document" | `tests/core/sandbox/test_network_isolation_contract.py` | EXACT | exists | Nothing, unless the F24 probe case goes into a new file (D3-02) |
| D3-02 | B04 | (Scope: "the F24 probe turned into a committed case") | where the case lives | DESCRIPTIVE | the Files row does not say | Confirm it goes in the B01 suite file; a separate file would need a name |
| D3-03 | B04, B10, B13, B21, B22 | "the reconciliation document" | `docs/architecture/sandbox-execution-fabric-existing-code-reconciliation.md` | EXACT in effect | exists (the repository has one reconciliation document under `docs/architecture/`; section numbers 20 and 21 record B01 and B02) | Confirm this is the document the specification means |
| D3-04 | B05 | "one study document" | `docs/architecture/sandbox-b05-h2-comparative-study.md` | EXACT | exists on the B05 branch only | Rev 13 §12.10 row a still asks whether you want this path or another |
| D3-05 | B10 | "`scripts/sandbox/provision_network_isolation.sh` (ruled path)" | that script | EXACT | `scripts/sandbox/` does not exist yet (new directory; section 15 allows it) | Nothing |
| D3-06 | B10 | "tests for TC-05 and TC-20" | the new test file or files | DESCRIPTIVE | none yet, name unknown | A name, or a rule such as "one new file directly under `tests/core/sandbox/`, name approved before the packet starts" |
| D3-07 | B10 | (Scope: "documentation of the privilege, of the nf_tables variant tested, and of the untested items") | where this documentation lives | DESCRIPTIVE | the Files row lists only the reconciliation document | Confirm it goes in the reconciliation document, or name another document |
| D3-08 | B11 | "`docker_backend.py`, `_sandbox_network.py`, `test_docker_backend.py`" | all three | EXACT | `_sandbox_network.py` is B03's file, present through PR #86 | B11's Tests row lists TC-08, TC-09, TC-10, TC-11, TC-13, TC-14 and its acceptance says "The new tests pass". Confirm those new tests go inside `test_docker_backend.py`; a new test file is outside the row |
| D3-09 | B12 | "`docker_backend.py`, `_sandbox_network.py`, tests" | "tests" | DESCRIPTIVE | none yet | Which files: my reading is `test_docker_backend.py` and the B01 suite, plus at most one new file you name |
| D3-10 | B12 | (Scope: the canary image "digest is fixed here after verification") | where the digest constant lives | DESCRIPTIVE | not stated | Say whether it lives in `docker_backend.py` or `_sandbox_network.py` (both are in the row) |
| D3-11 | B13 | "the B01 suite, the reconciliation document; `KNOWN_ISSUES.md` by its own PR" | the B01 suite and the reconciliation document | EXACT | exist | Nothing. `KNOWN_ISSUES.md` is a separate PR from `main`, so it must be absent from the packet branch |
| D3-12 | B14 | "provisioning artifact, `_sandbox_network.py`, tests" | "tests" | DESCRIPTIVE | none yet; B14 is optional | Decide only if B14 is ever started |
| D3-13 | B21 | "`docker_backend.py` (`_CAPS`), tests, the reconciliation document" | `_CAPS` only | HUNK | n/a | MANUAL per DQ-6 |
| D3-14 | B21 | same row | "tests" (TC-18, TC-19) | DESCRIPTIVE | none yet | My reading is the B01 suite file; confirm |
| D3-15 | B22 | "the reconciliation document, `handoff.md`, `KNOWN_ISSUES.md` (own PR)" | `handoff.md` | EXACT, **allowed for B22 only once OD-13 is applied (F-1)** | a root file, exists | Decided 2026-12-08: add a ruling. It is drafted as OD-13 in `spec_patch_draft_20261208_v2.diff`; review the wording before anything is applied |
| D3-16 | B30 | "`namespace_backend.py`, `test_allowed_hosts.py` and the shared suite; `KNOWN_ISSUES.md` (own PR)" | the three code and test files | EXACT | exist | Nothing until DG-2 is decided; see F-2 |

## Findings from reading the rows (verified against the specification text)

| ID | Finding | Evidence | Consequence |
|---|---|---|---|
| F-1 | **B22 lists `handoff.md`, which section 15 does not allow.** | Spec B22 "Scope" and "Files" rows name `handoff.md`; the section 15 table and OD-7 contain no mention of it (0 matches for "handoff" in section 15). The allowed list is `docker_backend.py`, `_sandbox_network.py`, tests under `tests/core/sandbox/`, `scripts/sandbox/`, `docs/architecture/` documents, and `KNOWN_ISSUES.md` through its own PR | Under OD-7 ("anything outside needs a fresh ruling") B22 cannot touch `handoff.md` without a ruling or an amendment to section 15. I did not find a ruling in the specification's OD table. UNKNOWN whether one was given outside it. **Decided 2026-12-08: add a ruling (not drop the file from B22).** Drafted as OD-13: B22 only; section 15's list stays as it is; any other root file, or `handoff.md` in another batch, still needs a fresh ruling. Not applied |
| F-2 | **B30 option (a) says "extend provisioning", and the Files row does not list the provisioning script.** Option (b) says "adjust its tests" and the row names only `test_allowed_hosts.py` and the shared suite, not `test_namespace_backend.py` | Spec B30 Scope and Files rows | Depends on DG-2. If you choose (a) or (b), the row needs a correction first |
| F-3 | **Three rows locate things only in the Scope text** (D3-02, D3-07, D3-10) | The Files rows are silent | A mechanical check cannot see them until the row says where they go |

## What this does not do

- It does not decide a name or edit the specification. Any change to a Files row is a specification edit and needs your go, with the OD-10 to OD-12 edit still in review.
- It does not cover what a packet's *tests* must contain, only which files it may touch.
- It treats the specification at `b01-base` as the text. If a newer text exists elsewhere, this list is stale.
