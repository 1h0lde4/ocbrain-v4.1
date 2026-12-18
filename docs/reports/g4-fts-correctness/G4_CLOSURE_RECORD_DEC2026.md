# G4 closure record: FTS delete-trigger and migration correctness (amended scope)

**Date:** Dec 3, 2026. **Status of this record:** documentation only; no code, test, CI, allowlist or policy change.
**Authority:** the repository owner's decisions of Dec 3, 2026 (scope amendment, merge, ledger confirmations) and of Nov 24 and Nov 27, 2026 (implementation authorization; D-2, D-4, D-9, D-10).

## 1. Scope decision (owner, Dec 3, 2026)

G4 is amended to mean the **FTS/SQLite workstream: FTS delete-trigger and migration correctness**. On that scope G4 is **closed** (section 2).

The wider G4 isolation requirements **INV-01 to INV-22** (decision packet REV2, section 7, on branch `docs/g4-fts-errata-handoff-oct2026`) are **not part of the amended G4**. This closure does **not** satisfy or waive any of them: the packet states an FTS fix "does not close any G4 isolation requirement (INV-01...22 are unchanged by this batch)", and that remains true. They stay **OPEN**, tracked by the isolation work (spec section 12, row I-3a). The owner has not designated a gate or an owner for them; that is an open item, not a closure.

The hold on G5 to G8 that was conditional on G4 being open is released by the owner's decision. Each of those gates' own entry conditions is not assessed here. This record makes no Kernel freeze-readiness claim.

## 2. What was delivered (status: IMPLEMENTED and VERIFIED on `main`)

- **PR #124**, merge commit `dcea09c` on `main`. Files: `core/memory/backends/sqlite_storage.py`, `core/memory/unified_memory.py`, `tests/test_g4_fts_delete_trigger_migration.py`, `tests/test_session4b_memory_hardening.py`, `tests/test_session4c_architecture.py`.
- Contains revision 7.1 (`391fd074`: identifier folding must not certify a nonexistent required column) and corrective order 0013 (`7e6fed65`: only the probe's own `no such column: rowid` is a missing rowid; any other error, such as a table dropped by another connection, propagates).
- Behavior: the `ke_ad` trigger uses the documented FTS5 delete command with the OLD row values. Existing databases are migrated once, in one transaction under `BEGIN IMMEDIATE`: schema change, index rebuild, `rank=1` integrity verification against the content table, then the `PRAGMA user_version` marker, with rollback on any pre-commit failure. Unrecognised, malformed or newer state fails closed and is left untouched. A process that must not migrate constructs the backend with `migrate=False` (verify-only).
- Registered as **DEBT-047** (`KNOWN_ISSUES.md`), the owner's D-3 classification of OBS-LC-1/2/3.

## 3. Verification evidence

| Check | Result | Limits |
|---|---|---|
| CI, exact reviewed head `7e6fed65` (draft PR run) | `tests (3.11)` and `tests (3.12)`: 3038 passed, 15 skipped, 1 xfailed each; aggregate `tests`, `drift-and-ownership`, `token-acl-windows`, CodeQL: success | `tests/core/sandbox/test_namespace_backend.py` is skipped on the runners (needs `unshare` and a writable cgroup v1 memory controller): its 14 tests plus 1 baseline skip are the 15 skips |
| CI, updated PR head `228f929` (= `7e6fed65` merged with `main` `e08f77e`; the five G4 files are byte-identical to the reviewed head) | required checks `tests`, `tests (3.11)`, `tests (3.12)`, `drift-and-ownership`: success | required because branch protection is strict (branch must be up to date) |
| CI, merge commit `dcea09c` on `main` | `tests (3.11)` and `tests (3.12)`: 3038 passed, 15 skipped, 1 xfailed each; aggregate `tests`, `drift-and-ownership`, `token-acl-windows`, CodeQL: success | same namespace-backend skip |
| Local, the three G4 test files on the reviewed head | 523 passed, 1 skipped on Python 3.11.18 and 3.12.3 (SQLite 3.45.1) and on Python 3.13.18 (SQLite 3.53.1) | the one skip is `tests/test_g4_fts_delete_trigger_migration.py:1261`, which needs a real engine below the 3.34.0 floor |
| Local, full suite on the reviewed head merged with `main` (throwaway tree) | 3044 passed, 8 failed, 1 skipped, 1 xfailed on 3.11 and 3.12 | all 8 failures are `test_namespace_backend.py`; identical on unmodified `main`; already recorded in `CURRENT_STATE.md` (Nov 1 entry); `sentence-transformers` was not installed |
| Independent technical review of `7e6fed65` (external reviewer; report forwarded by the owner) | no blocking code defect; no code change requested | not a GitHub approval; accepted by the owner on Dec 3, 2026 together with the work |

**Engine identity.** PR #125 (merge `9e50e37`) adds a print-only CI step that logs, per interpreter, the SQLite engine the runner loads. Its own CI run showed, on both `tests (3.11)` (Python 3.11.18) and `tests (3.12)` (Python 3.12.16): SQLite 3.46.1, source id `2024-08-13 09:16:08 c9c2ab54ba1f5f46360f1b4f35d849cd3f080e6fc2b6c60e91b16c63f69aalt1`, FTS5 compiled in. The earlier CI runs in the table predate the step and did not record the engine; that they loaded the same engine is presumed, not shown. Engines the G4 tests have run on: 3.45.1 (local, Python 3.11 and 3.12), 3.46.1 (CI full suite, as recorded by PR #125's run), 3.53.1 (local, Python 3.13). The 3.34.0 floor itself and anything below it have not been run.

## 4. Decision ledger D-1 to D-11

Status words follow the project vocabulary. "ACCEPTED" means the owner decided it.

| ID | Decision | Status | Evidence / note |
|---|---|---|---|
| D-1 | The FTS batch is a standalone, separately verifiable batch (spec section 12 I-4 note, section 9.4) | ACCEPTED (Dec 3; implementation authorized Nov 24) | PR #124 |
| D-2 | Minimum supported SQLite 3.34.0; the backend refuses to construct below it, before touching the database | ACCEPTED (Nov 27) / IMPLEMENTED / VERIFIED on 3.45.1, 3.46.1 and 3.53.1 | a **support policy**; a real engine below 3.34.0 has **not** been exercised (section 6) |
| D-3 | OBS-LC-1/2/3 registered as a new finding | ACCEPTED (Dec 3) / DEBT-047 | the per-observation definitions (OBS-LC-3 in particular) are not in this repository; one umbrella entry covers the verified `ke_ad` stale-posting condition; the owner may split it |
| D-4 | `PRAGMA user_version` records a completed, verified migration | ACCEPTED (Nov 24) / IMPLEMENTED / VERIFIED | `tests/test_g4_fts_delete_trigger_migration.py` |
| D-5 | Physical erasure stays a separate requirement (RD-10, DEL-1 to DEL-4) | ACCEPTED (Dec 3) | this fix corrects the logical index only; it does not erase deleted text from database pages, WAL or sidecars, FTS shadow data, archives or backups. Do not enable FTS5 secure-delete as a fix (an `integrity-check` anomaly with it is unexplained). Do not claim VACUUM as erasure. The RD-10 policy itself remains OPEN |
| D-6 | Ratify the revision-2 evidence labels (option a) | ACCEPTED (Dec 3) | nothing in the product depends on it |
| D-7 | Real-database check / startup budget | PARTIAL | synthetic timings below; the read-only check on a real database copy has **not** been run (section 5) |
| D-8 | Owner of documentation corrections | ACCEPTED: this Claude session for `docs/reports/SESSION4C_REPORT.md:142`, corrected in this change | REM-012 versus the "dead code" statement in `ARCHITECTURE_HARDENING_SESSION_REPORT.md:170`, and audit-report items AF-01 to AF-14, are **unowned and not edited** |
| D-9 | The Main Process migrates; documented convention plus a guard test | ACCEPTED (Nov 27) / IMPLEMENTED / VERIFIED | `KERNEL_ARCHITECTURE_v1.0.md` section 4.1: today the Main Process handles all responsibilities; Worker Pool, Webhook Process and Task Runner are future separations, and a process that must not migrate constructs with `migrate=False`. The guard test (`test_guard_production_code_constructs_the_backend_only_where_d9_allows`) requires an explicit `migrate=` argument in production code. The concurrent-start tests (2 and 4 processes) simulate contention on one database; OCBrain does not currently deploy separate processes |
| D-10 | Unrecognised, malformed or newer migration state fails closed | ACCEPTED (Nov 24) / IMPLEMENTED / VERIFIED | state-table tests |
| D-11 | FTS batch first; the overlapping isolation work (spec I-3a, same `sqlite_storage.py` and `unified_memory.py`) follows on a `main` that contains PR #124 | ACCEPTED (Dec 3) | no assignee is designated for I-3a |

REV2 (`docs/g4-fts-errata-handoff-oct2026`) and REV3 (PR #90) are preserved **historical** evidence. They record every decision as OPEN because they pre-date the decisions above, and they say "no implementation is authorized", which is no longer true. Neither is a continuation entry point and PR #90 should not be merged as one.

## 5. Migration startup cost (D-7 / G-5, synthetic)

Method: databases as the shipped code left them (legacy `ke_ad`, about 10 percent of rows deleted through the triggers, about 200 bytes of text per row), real `SQLiteStorageBackend(..., migrate=True)`, median of 3 runs on copies. Python 3.12.3, SQLite 3.45.1, one shared container (the 1M and 2M runs overlapped with other work), so treat these as order-of-magnitude, not a budget.

| Rows | Database size | Migration (median) | Verify-only start |
|---|---|---|---|
| 10,000 | 5 MB | 0.07 s | about 1 ms |
| 50,000 | 27 MB | 0.48 s | about 1 ms |
| 200,000 | 105 MB | 1.96 s | about 1 ms |
| 500,000 | 265 MB | 5.32 s | about 1 ms |
| 1,000,000 | 531 MB | 11.1 s | about 1 ms |
| 2,000,000 | 1,067 MB | 24.0 s | about 1 ms |

Roughly linear, about 10 to 12 microseconds per row. At about 1.8 million live rows the migration takes longer than the 20 s busy timeout. That timeout applies to a process waiting for the lock, not to the migrating process, which holds it; in the current single-process model nothing waits.

To check a real database **on a copy**: run, in a transaction that is rolled back, `INSERT INTO knowledge_entries_fts(knowledge_entries_fts, rank) VALUES('integrity-check', 1);` on SQLite 3.34.0 or later. An error means the index disagrees with the content table (stale postings). Do not run it on the live file.

## 6. Residual limits and open items (not closed by this record)

1. **Below the floor:** no real SQLite at or below 3.34.0 has been exercised anywhere (the oldest engine run is 3.45.1); CI now prints the engine identity (PR #125) but does not test an older engine. In the session that produced this record, downloads of SQLite source and of distro packages were refused by the network policy (HTTP 403). Options: the owner supplies an older engine, or a CI job builds one.
2. **Wider isolation:** INV-01 to INV-22 are open and unassigned (section 1).
3. **DEBT-042** (`_fts_escape`, PR #116) is a different defect and stays **OPEN** pending independent verification; this closure does not change it. DEBT-043 is likewise unchanged.
4. **Custom schemas:** the migration is not a general compatibility validator. It accepts extra columns without checking their constraints, so an extra `NOT NULL` column with no default can be accepted as migrated while later backend writes fail (`test_limit_extra_columns_are_not_certified_for_write_compatibility`).
5. **Physical erasure** (RD-10) is not addressed (D-5).
6. **Real databases** have not been inspected; whether any carries stale postings is UNKNOWN (D-7).
7. **Namespace-backend tests** are skipped on the CI runners, so CI does not qualify them.
8. **D-8 leftovers** and the **OBS-LC-3 mapping** (D-3) need an owner decision.
9. Kernel freeze readiness is **not** declared; other freeze blockers (FZ-01, FZ-02 residuals, FZ-05, FZ-06 and others) are tracked in `KNOWN_ISSUES.md`.
