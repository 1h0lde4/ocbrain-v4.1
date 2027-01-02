# License History and Transition Record

**Status:** Evidence-based historical record; not a legal opinion, ownership instrument, license adoption, or governance act.  
**Prepared:** 30 December 2026  
**Working baseline examined:** `main` at `8b6cc4329e3560143d45cd2d754509b4ecce48d3` (28 December 2026).  
**Implementation branch:** `legal/apache-2.0-licensing-and-rights-policy`

## 1. Purpose and limits

This record preserves the licensing facts retrieved from the repository before any prospective license change. It deliberately separates repository evidence, declarant statements, and unresolved legal questions.

It does not determine which license or copyright holder governed every historical copy, or revoke or modify permissions previously granted to recipients. The former project identity records the project's original objective; it does not represent a separate predecessor rights-holder.

## 2. Retrieved repository history

### 2.1 Initial repository commit — 7 May 2026

The initial commit is:

- Commit: `165d02c5407dcd3ea66437a0739ef991c5e50631`
- Commit date: `2026-05-07T09:06:17Z`
- Recorded author: `N4Z`, linked by GitHub to account `1h0lde4`
- Root `LICENSE` existed in this commit.
- Initial LICENSE blob: `33db9f61f0809de206601b6e40fe483584210c83`
- License text: MIT License.
- The initial LICENSE contained the line `Copyright (c) 2025 OpenClaw`. The owner has clarified that this line was included by mistake and was not intended to attribute OCBrain authorship or ownership to the separate OpenClaw project.
- The initial README also identified MIT.
- The initial `pyproject.toml` declared MIT.

The owner further clarifies that OCBrain previously used the identity **OpenClaw Brain**. That name reflected the original objective of developing a separately implemented local cognitive-brain service intended to integrate with the separate OpenClaw project through an API, reducing reliance on paid external AI providers. The project later outgrew that objective and adopted its current identity, **OCBrain (OverClocked Brain)**.

The owner states that existing implementations were studied for research and technical understanding, while OCBrain itself was independently implemented from scratch. The owner expressly states that no source code from the separate OpenClaw project was copied, incorporated, ported, or adapted into OCBrain. These are owner/declarant statements, not independent forensic findings. The mistaken copyright line is not evidence of source-code reuse, common ownership, affiliation, or permission to use third-party materials.



### 2.2 LICENSE deletion — 23 June 2026

GitHub records a commit deleting the root LICENSE:

- Commit: `6527d79f149529d0a0432defba8c461954cd11ae`
- Commit date: `2026-06-23T11:09:14Z`

The LICENSE path is absent at this commit.

### 2.3 LICENSE recreation — 23 June 2026

GitHub records a subsequent commit recreating the root LICENSE:

- Commit: `2adc7fa7cf80aef697a6e4051f6318ad4ad3d837`
- Commit date: `2026-06-23T11:15:15Z`
- New LICENSE blob: `0ad25db4bd1d86c452db3f9602ccdbe172438f52`
- License text: GNU Affero General Public License, version 3.

The copyright line for the Free Software Foundation appearing at the beginning of the AGPL text is part of the standard license document. It is not, by itself, evidence that the Foundation owns OCBrain source code.

The README and `pyproject.toml` continued to identify MIT after this change.

## 3. Declarations at the examined main baseline

At `8b6cc4329e3560143d45cd2d754509b4ecce48d3`:

| Location | Retrieved declaration |
|---|---|
| Root `LICENSE` | AGPL-3.0 |
| `README.md` | MIT |
| `pyproject.toml` | MIT |
| `install/build.py` RPM spec generator | `License: MIT` |
| `install/build.py` Arch PKGBUILD generator | `license=('MIT')` |

The two installer declarations appear in both generated packaging paths in `install/build.py` (four MIT declaration lines in total).

GitHub's repository metadata reports AGPL-3.0 at this baseline, consistent with the current root LICENSE file. That platform classification is not an independent legal determination of the effect of all historical notices.

The GitHub Releases API returned no release records during this retrieval. That result does not establish that no source or binary copies were distributed through other channels, mirrors, archives, or direct transfers.

### 3.1 Public tags as retrieved before 1 January 2027, and their license snapshots

This subsection is the historical baseline. `v1.0.0` has since been retargeted; section 3.2 records its current target.

At that retrieval the repository exposed two public tag references. Both target commits were ancestors of the examined `main` baseline, so they are part of the repository's historical source line. They are source references, not GitHub Release records and not proof that binary assets were published.

| Tag | Git reference and target | Tag metadata |
|---|---|---|
| `v4.2.0-k4.2-cognitive-frontend` | Annotated tag object `2ae7f07aa286ae89428783a6b3ba254840efe44c` targeting commit `242931c8f66daff248335a5916386766a7112709` | Tagger recorded as `Claude (Packet 06 session) <claude@ocbrain.local>` at `2026-08-02T00:54:51Z`. GitHub reports `verified: false`, reason `unsigned`. |
| `v1.0.0` (former target) | Lightweight tag that then referenced commit `0efa222d8b2acffb7bdc80b261e7fbc602b926f8` | Target commit timestamp `2026-08-13T23:48:03Z`. A lightweight tag has no annotated tag object or embedded tag signature. |

At both of those trees, the license declarations were inconsistent in the same way:

| Path | Retrieved content at both historical targets |
|---|---|
| Root `LICENSE` | AGPL-3.0 text; blob `0ad25db4bd1d86c452db3f9602ccdbe172438f52`. |
| `README.md` | MIT badge and prose stating that OCBrain is licensed under MIT; blob `ba2ab79dd435811f06ec8cd8c6021a7a87b14f19`. |
| `pyproject.toml` | `license = { text = "MIT" }`; blob `93dc056bbff273d778ae99bf40812fe34e6da40f`. |
| `install/build.py` | Generated RPM and Arch package metadata still declared MIT. The file blobs differ by tag, but both contain those MIT declarations. |

The initial `Copyright (c) 2025 OpenClaw` line is absent from both tagged `LICENSE` snapshots. The tag snapshots therefore document the later AGPL root-license / MIT metadata mismatch; they do not carry that initial erroneous copyright line. Tagger metadata is recorded as Git metadata only and is not evidence of human authorship, copyright ownership, or governance authority.

The absence of GitHub Release records remains distinct from the existence of these tags. Whether source or binary artifacts were separately distributed from either tag, or through another channel, remains unresolved.
### 3.2 Owner-confirmed version and tag disposition — 1 January 2027

The owner has expressly directed that product version **1.0.0** identify the current Pre-Alpha Apache-2.0 licensing transition in PR #163. This supersedes any suggestion that the active `v1.0.0` name should be restored to its August 2026 target. The version/stage metadata at the PR head is aligned: `version.txt` contains `1.0.0`, `DEVELOPMENT_STAGE` contains `Pre-Alpha`, and `pyproject.toml` declares `Apache-2.0`.

The Git tag refs were retrieved on 1 January 2027. The repository exposed exactly these two active tag refs:

| Active tag | Ref type and current target | License and intended interpretation |
|---|---|---|
| `v1.0.0` | Lightweight tag; commit `9cbf9986032fccb0a0255f07188fdddbced5ae4f` (1 January 2027). | The tagged root `LICENSE` is Apache-2.0 (blob `11069edd79019f7dafbe3138841cf289209270dd`); `pyproject.toml` declares Apache-2.0; `version.txt` is `1.0.0`; stage is Pre-Alpha. This is the owner-designated Apache product-version line. |
| `v4.2.0-k4.2-cognitive-frontend` | Annotated tag object `2ae7f07aa286ae89428783a6b3ba254840efe44c`, targeting commit `242931c8f66daff248335a5916386766a7112709`. | Historical K4.2 architecture milestone, not the current product-semver tag. Its tagged root `LICENSE` remains AGPL-3.0. GitHub reports the annotated tag unsigned/unverified. Do not relabel or retarget this historical milestone as the Apache 1.0.0 product release. |

**Important target boundary:** the active `v1.0.0` ref currently identifies commit `9cbf9986032fccb0a0255f07188fdddbced5ae4f`, not any later PR commit. Later commits include additional work, including the local banner asset and README correction. Therefore, the current tag does identify an Apache-2.0 / 1.0.0 source snapshot, but it is not yet an exact pointer to the complete later PR-head tree. The final release/source tag should be verified against the final approved PR commit once that commit is fixed; do not silently claim the tag already includes subsequent changes.

The former August 2026 `v1.0.0` target is commit `0efa222d8b2acffb7bdc80b261e7fbc602b926f8` (13 August 2026). That commit remains addressable in Git history and GitHub reports its commit signature as valid. Its tree had an AGPL-3.0 root `LICENSE` and MIT package metadata. It is no longer the active `v1.0.0` ref. The tag-name reassignment does not rewrite that commit, erase its historical license notices, or alter permissions that may have applied to copies previously received. Refer to that historical tree by its immutable commit SHA, not by the now-reassigned `v1.0.0` name.

The GitHub Releases API returned no release records on this check. Accordingly, `v1.0.0` is presently a source tag, not evidence that an official binary release was published. The protected publisher also requires `DEVELOPMENT_STAGE=Stable`; the current stage remains Pre-Alpha. No Stable publication is authorized by this version/tag disposition.

This owner decision supersedes the earlier recommendation to restore the active `v1.0.0` ref to its August target. The August commit is preserved by SHA; the K4.2 architecture tag remains historical; and the product's current Pre-Alpha 1.0.0 line is the Apache-2.0 line in PR #163.

## 4. Owner-declared project history and identity

The declarant has stated that:

- Mounsif declares himself the sole owner and sole human contributor to OCBrain.
- OCBrain previously used the identity **OpenClaw Brain**. That identity reflected the original objective of creating a separately implemented local cognitive-brain service intended to integrate with the separate OpenClaw project through an API, reducing reliance on paid external AI providers. The project later outgrew that objective and adopted its current identity, **OCBrain (OverClocked Brain)**.
- Existing implementations were studied for research and technical understanding. The declarant states that OCBrain was independently implemented from scratch and that no source code from the separate OpenClaw project was copied, incorporated, ported, or adapted.
- The initial LICENSE line `Copyright (c) 2025 OpenClaw` was included by mistake and was not intended to attribute OCBrain authorship or ownership to the separate project.
- `cd` was a shell command, not a person or collaborator.
- AI tools/providers were used as development assistance, not as human collaborators or co-owners.
- No external human collaboration, outside agreement, employment arrangement, contractual principal, or third-party governance authority existed as of the 29 December 2026 declaration.

These are declarant statements, not independently authenticated findings. The independent-implementation statement is not represented as the result of an independent forensic source-code audit. The former identity, integration objective, research activity, and erroneous copyright line do not establish source-code reuse, common ownership, affiliation, sponsorship, endorsement, or permission to use third-party materials.



## 5. Prospective licensing direction

The owner has selected Apache License 2.0 as the **proposed** license for original OCBrain project materials that the owner is legally entitled to license.

The proposed model is intended to:
- permit broad use, modification, redistribution, and commercial use under Apache 2.0;
- preserve copyright ownership in original material for the relevant rights-holder;
- keep third-party components and separately licensed materials under their own applicable terms;
- keep OCBrain names, logos, and other trademarks outside the copyright license grant;
- support official commercial products and services without suggesting that Apache users owe royalties for compliant use of the Apache-licensed core.

This direction is not effective on the unchanged `main` branch merely because it is written here. The transition branch itself carries the Apache 2.0 license notice for original materials that the declarant states he is entitled to license. The `main` branch changes only if and when this PR is merged.

## 6. No retroactive revocation or legal conclusion

Any future Apache 2.0 change is prospective for the materials and versions expressly placed under that license. It does not purport to:
- revoke or alter a license previously granted to a recipient;
- determine whether a recipient relied on the earlier MIT notice, the later AGPL notice, or another applicable instrument;
- resolve the applicable terms for individual historical copies where the MIT/AGPL notices conflicted;
- relicense third-party components or materials whose rights are held by others.

The historical MIT and AGPL materials must be retained in repository history. This record does not rewrite or erase them.

## 7. Remaining review items before merge and release

The owner's clarifications about the former project identity, original integration objective, independent implementation, and mistaken initial copyright line have been received and recorded as declarant statements. Remaining review items are:

1. Complete a neutral, repository-wide provenance review of materials actually incorporated into OCBrain, including third-party code and dependencies, vendored or adapted snippets, documentation and quotations, assets, fonts, images, icons, datasets, models and model weights, generated content, archives, databases, and other embedded material. Record the origin and applicable rights basis for each item included in a distribution. Do not infer source-code reuse from the former identity, original integration objective, research activity, or mistaken copyright line. Do not apply Apache 2.0 to material unless the relevant rights-holder is entitled to grant it.
2. Determine whether source or binary copies were distributed outside GitHub while MIT or AGPL notices were present, and preserve any associated grants. This is relevant to historical-rights analysis; the prospective Apache transition does not purport to revoke prior permissions.
3. Before official releases, prepare a reasonably complete dependency and third-party notice inventory, including packaged assets and generated distributions.

These are general release-assurance and historical-rights review items. The transition branch does not claim that every third-party or AI-assisted item has been independently cleared. The owner-stated independent-implementation declaration is not represented as an independent forensic audit. The default `main` branch remains unchanged until a merge. Any release should preserve applicable third-party notices and identify the exact source version and license distributed.

## 8. Evidence references

- Initial commit: https://github.com/1h0lde4/ocbrain-v4.1/commit/165d02c5407dcd3ea66437a0739ef991c5e50631
- LICENSE deletion: https://github.com/1h0lde4/ocbrain-v4.1/commit/6527d79f149529d0a0432defba8c461954cd11ae
- LICENSE recreation: https://github.com/1h0lde4/ocbrain-v4.1/commit/2adc7fa7cf80aef697a6e4051f6318ad4ad3d837
- Current LICENSE: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/LICENSE
- Current README: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/README.md
- Current package metadata: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/pyproject.toml
- Current package generator: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/install/build.py


### 3.3 Post-tag PR branch work and final tag-alignment gate — 1 January 2027

The owner-designated active `v1.0.0` tag remains the lightweight Apache Pre-Alpha source tag at `9cbf9986032fccb0a0255f07188fdddbced5ae4f`. This is consistent with the owner's version/tag disposition in §3.2; it is not the former August AGPL target, and it is not a GitHub Release.

The PR #163 branch has continued to receive source, packaging, provenance, and legal-documentation corrections since that tagged snapshot. At this update, the branch head is `5133ce9705bb5143cc96ae4b4e39d0761651e127`. Therefore:

- `v1.0.0` accurately identifies the owner-designated Apache Pre-Alpha source snapshot at `9cbf998`, but does not identify the complete current PR #163 tree.
- The protected publisher validates that an existing release tag identifies the exact commit being published; it will reject a pre-existing `v1.0.0` ref that points elsewhere.
- Do not retarget the existing tag during this draft-PR work. After source review, legal proof obligations, and owner approval are complete, the owner must choose the final release version/tag disposition and align the signed tag with the exact approved commit before any Stable publication.
- No Stable release is authorized by this record. `DEVELOPMENT_STAGE` remains `Pre-Alpha`, and the repository had no GitHub Release record at the latest checked state.

This addendum distinguishes an intentional historical/source tag from a future exact-commit release tag; it does not change or mutate either ref.
