# Independent enforcement of the ownership check: local draft (2026-12-07)

Status: **PROPOSED, UNVERIFIED, local only.** No branch, push, PR, repository setting or workflow was changed. You authorized this draft on 2026-12-07 ("Draft the enforcement workflow locally").

`packet-ownership-report.yml.draft` is candidate mechanism (i) of design v1.2 §4.12: a `pull_request_target` workflow that, if it runs from the default branch, cannot be edited by the pull request it judges. It reads the PR's file list by REST as data and never checks out or runs PR code.

## Facts read this session (settings, 2026-12-07, read-only REST)

| Fact | Result |
|---|---|
| Rulesets | 0 |
| `b01-base` branch protection | none (HTTP 404 "Branch not protected") |
| `main` branch protection | required status checks `tests` and `drift-and-ownership`, strict (branch must be up to date); `enforce_admins` on; no required reviews; force pushes and deletions off; no push restrictions |
| Actions permissions and the Actions event policy | UNKNOWN: the session proxy refuses every `actions/permissions` path ("not permitted through this proxy"), not a token problem |

## What has to be true before this means anything

1. **A checker exists.** The H2 checker (`scripts/check_packet_ownership.py --packet`) is branch-based. This draft assumes a file-list interface that is not built. Under O1 the checker lands only at the final integration, so nothing here can be judged before then.
2. **The workflow runs from `main`.** That means a PR into `main`, outside the B-chain, with its own authorization, and `main`'s required checks apply to it.
3. **The Actions event policy allows `pull_request_target`** in this public repository. GitHub announced it is blocked by default for public repositories from 2026-12-02 unless a policy allows it. UNKNOWN here; only you, as owner, can read or change it.
4. **A required status check or ruleset** makes the result matter. Today `b01-base` is unprotected and there are 0 rulesets, so even a correct report gates nothing. Adding a ruleset is a settings change that needs your authorization.
5. **A tamper test is recorded** (design 4.12): a PR that edits the manifest, the checker and any invoking workflow is still reported as failing. Until then the output stays REPORT-ONLY and may say only "ownership NOT VERIFIED (report only)".

## What it cannot do

- It does nothing for branches that are not pull requests. Under option E the packet branches under `integration/**` are push-event runs; a push event has no base ref and no trusted reference (design 4.10), so push-event results stay REPORT-ONLY.
- It does not prove ownership of the final integration; that is the O1 scope-group check, still to be built.
- It is not evidence that GitHub honors the default-branch rule for a PR whose base is `b01-base`. If it does, this would give packet PRs a run that `b01-base`'s own `ci.yml` cannot (the only `pull_request` filter there lists `main`). UNVERIFIED; settling it needs a real run, which needs a PR, which is not authorized.

## Review notes

- Pinned action SHAs are the ones `main`'s `ci.yml` uses today (`actions/checkout` v7.0.1).
- The workflow only reads; `permissions` is `contents: read` and `pull-requests: read`.
- Not linted with actionlint (not installed here); only parsed as YAML.
