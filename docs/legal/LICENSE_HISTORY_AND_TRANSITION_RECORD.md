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
- Copyright line in that file: `Copyright (c) 2025 OpenClaw`.
- The initial README also identified MIT.
- The initial `pyproject.toml` declared MIT.

The declarant clarified on **29 December 2026** that **OpenClaw was the predecessor identity of the same personal project**, later renamed **OCBrain (OverClocked Brain)**, and did not denote a separate person, organization, or rights-holder. This is a declarant clarification, not an independently authenticated finding. The historical copyright line is preserved as evidence of the earlier project identity; it is not treated as evidence of a separate owner.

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

- Moncif is the sole owner and sole human contributor to OpenClaw Brain and OCBrain.
- OpenClaw Brain was the predecessor project and OCBrain is its successor under a new project identity.
- `cd` was a shell command, not a person or collaborator.
- AI tools/providers were used as development assistance, not as human collaborators or co-owners.
- No external human collaboration, outside agreement, employment arrangement, contractual principal, or third-party governance authority existed as of the 29 December 2026 declaration.

These are declarant statements. The historical LICENSE attribution `Copyright (c) 2025 OpenClaw` remains a specific item requiring clarification; it must not be silently replaced or treated as proof of a separate rights-holder.

## 5. Prospective licensing direction

The owner has selected Apache License 2.0 as the **proposed** license for original OCBrain project materials that the owner is legally entitled to license.

The proposed model is intended to:
- permit broad use, modification, redistribution, and commercial use under Apache 2.0;
- preserve copyright ownership in original material for the relevant rights-holder;
- keep third-party components and separately licensed materials under their own applicable terms;
- keep OCBrain names, logos, and other trademarks outside the copyright license grant;
- support official commercial products and services without suggesting that Apache users owe royalties for compliant use of the Apache-licensed core.

This direction is not effective merely because it is written here. It becomes operative only after the owner resolves the historical rights questions, approves the final scope, and merges a consistent licensing change into the designated distribution baseline.

## 6. No retroactive revocation or legal conclusion

Any future Apache 2.0 change is prospective for the materials and versions expressly placed under that license. It does not purport to:
- revoke or alter a license previously granted to a recipient;
- determine whether a recipient relied on the earlier MIT notice, the later AGPL notice, or another applicable instrument;
- decide the legal effect of the `OpenClaw` copyright attribution;
- relicense third-party components or materials whose rights are held by others.

The historical MIT and AGPL materials must be retained in repository history. This record does not rewrite or erase them.

## 7. Required resolution before the operative license change

Before replacing the current root LICENSE or changing package metadata, the owner must clarify:

1. The identity ambiguity in the historical `OpenClaw` copyright label is resolved as a declarant clarification: it referred to the same project's predecessor identity, not a separate rights-holder. Independent authentication is not claimed.
2. Whether all material carried forward from the predecessor project is original material controlled by the declarant, or whether any third-party material, licenses, or other rights require separate treatment.
3. Whether source or binary copies were distributed outside GitHub while MIT or AGPL notices were present, and what license notices accompanied those copies.

The implementation branch now carries Apache 2.0 as the proposed prospective license for original OCBrain materials that the declarant states he is entitled to license. The branch does not claim that every third-party or AI-assisted item has been independently cleared, and it does not revoke prior grants. The default `main` branch remains unchanged until a merge. Any release should preserve the applicable third-party notices and identify the exact source version and license distributed.

## 8. Evidence references

- Initial commit: https://github.com/1h0lde4/ocbrain-v4.1/commit/165d02c5407dcd3ea66437a0739ef991c5e50631
- LICENSE deletion: https://github.com/1h0lde4/ocbrain-v4.1/commit/6527d79f149529d0a0432defba8c461954cd11ae
- LICENSE recreation: https://github.com/1h0lde4/ocbrain-v4.1/commit/2adc7fa7cf80aef697a6e4051f6318ad4ad3d837
- Current LICENSE: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/LICENSE
- Current README: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/README.md
- Current package metadata: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/pyproject.toml
- Current package generator: https://github.com/1h0lde4/ocbrain-v4.1/blob/main/install/build.py
