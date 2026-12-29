# License History and Transition Record

**Status:** Evidence-based historical record; not a legal opinion, ownership instrument, license adoption, or governance act.  
**Prepared:** 29 December 2026  
**Working baseline examined:** `main` at `8b6cc4329e3560143d45cd2d754509b4ecce48d3` (28 December 2026).  
**Implementation branch:** `legal/apache-2.0-licensing-and-rights-policy`

## 1. Purpose and limits

This record preserves the licensing facts retrieved from the repository before any prospective license change. It deliberately separates repository evidence, declarant statements, and unresolved legal questions.

It does not determine which license or copyright holder governed every historical copy, resolve rights in material created under an earlier project identity, or revoke or modify permissions previously granted to recipients.

## 2. Retrieved repository history

### 2.1 Initial repository commit — 7 May 2026

The initial commit is:

- Commit: `165d02c5407dcd3ea66437a0739ef991c5e50631`
- Commit date: `2026-05-07T09:06:17Z`
- Recorded author: `N4Z`, linked by GitHub to account `1h0lde4`
- Root `LICENSE` existed in this commit.
- Initial LICENSE blob: `33db9f61f0809de206601b6e40fe483584210c83`
- License text: MIT License.
- The initial LICENSE contained a copyright attribution to a separate third-party project. The exact attribution remains visible in the original Git object but is not reproduced in current project materials.
- The initial README also identified MIT.
- The initial `pyproject.toml` declared MIT.

The declarant's current clarification, dated **29 December 2026**, is that the project named in the historical copyright attribution is a separate project belonging to another party, not OCBrain and not an earlier identity of OCBrain. This is declarant-stated information, not independent authentication. No affiliation, succession, common ownership, permission, or source-code provenance is inferred from the historical attribution.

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

## 4. Owner-declared project history and identity

The declarant has stated that:

- Moncif declares himself the sole owner and sole human contributor to OCBrain.
- The separate project named in the initial copyright attribution belongs to another party and is not OCBrain, a predecessor of OCBrain, or an OCBrain rights-holder.
- `cd` was a shell command, not a person or collaborator.
- AI tools/providers were used as development assistance, not as human collaborators or co-owners.
- No external human collaboration, outside agreement, employment arrangement, contractual principal, or third-party governance authority existed as of the 29 December 2026 declaration.

These are declarant statements, not independently authenticated findings. The historical third-party attribution is not adopted as an OCBrain copyright notice and does not establish that any source code, documentation, assets, or other materials associated with that separate project may be included or relicensed by OCBrain.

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

The declarant's separation clarification has been received and recorded. The historical third-party attribution creates a provenance-review item. Remaining review items are:

1. Complete a source-level provenance review, including any material potentially derived from the separate third-party project named in the historical attribution. Identify copied, adapted, generated, vendored, or embedded content and establish an applicable rights basis for each item. Do not apply Apache 2.0 to material unless the relevant rights-holder is entitled to grant it.
2. Determine whether source or binary copies were distributed outside GitHub while MIT or AGPL notices were present, and preserve any associated grants. This is relevant to historical-rights analysis; the prospective Apache transition does not purport to revoke prior permissions.
3. Before official releases, prepare a reasonably complete dependency and third-party notice inventory, including packaged assets and generated distributions.

These are release-assurance and historical-review items. The transition branch does not claim that every third-party or AI-assisted item has been independently cleared.
The implementation branch now carries Apache 2.0 as the proposed prospective license for original OCBrain materials that the declarant states he is entitled to license. The branch does not claim that every third-party or AI-assisted item has been independently cleared, and it does not revoke prior grants. The default `main` branch remains unchanged until a merge. Any release should preserve the applicable third-party notices and identify the exact source version and license distributed.

## 8. Evidence references

- Initial commit: https://github.com/1h0lde4/ocbrain-v4.1/commit/165d02c5407dcd3ea66437a0739ef991c5e50631
- LICENSE deletion: https://github.com/1h0lde4/ocbrain-v4.1/commit/6527d79f149529d0a0432defba8c461954cd11ae
- LICENSE recreation: https://github.com/1h0lde4/ocbrain-v4.1/commit/2adc7fa7cf80aef697a6e4051f6318ad4ad3d837
- Current LICENSE: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/LICENSE
- Current README: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/README.md
- Current package metadata: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/pyproject.toml
- Current package generator: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/install/build.py
