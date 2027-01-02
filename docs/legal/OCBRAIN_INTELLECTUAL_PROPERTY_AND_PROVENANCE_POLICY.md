# OCBrain Intellectual Property and Provenance Policy

**Status:** Draft policy proposed in PR #163; not a legal opinion, ownership instrument, contributor agreement, or governance act.  
**Owner declaration:** Mounsif (N4Z / 1h0lde4), dated 29 December 2026.  
**Intended effective point:** This public transition branch carries the proposed Apache 2.0 notice for the original materials described here; the default `main` branch changes only if and when the PR is merged. The draft PR status does not by itself suspend the license notice attached to a publicly accessible branch copy.

## 1. Purpose

This policy is intended to support broad adoption of OCBrain while preserving accurate authorship, provenance, copyright ownership, third-party rights, and a sustainable commercial ecosystem.

It is a project publication and contribution policy. It does not independently establish legal title or confer human governance authority.

## 2. Declared project identity and ownership

The declarant states that:

- Mounsif declares himself the sole owner and sole human contributor to OCBrain.
- OCBrain previously used the identity **OpenClaw Brain**. This reflected the original objective of developing a separately implemented local cognitive-brain service intended to integrate with the separate OpenClaw project through an API, reducing reliance on paid external AI providers. The project later outgrew that objective and adopted its current identity, **OCBrain (OverClocked Brain)**.
- Existing implementations were studied for research and technical understanding. The declarant states that OCBrain was independently implemented from scratch and that no source code from the separate OpenClaw project was copied, incorporated, ported, or adapted into OCBrain.
- The initial LICENSE line `Copyright (c) 2025 OpenClaw` was included by mistake and was not intended to attribute OCBrain authorship or ownership to the separate project.
- AI tools/providers were used as development assistance, not as human collaborators or co-owners.
- No outside human collaboration, employment arrangement, partnership, or other external agreement affecting the project existed as of the 29 December 2026 declaration.

These are declarant statements. This policy does not describe them as independently authenticated legal findings. The former identity, integration objective, research activity, and erroneous copyright line do not establish source-code reuse, common ownership, affiliation, sponsorship, endorsement, or permission to use third-party materials. The independent-implementation statement is not represented as an independent forensic source-code audit.

The project copyright notice applies to original materials to which the declarant holds the relevant rights. It does not claim ownership of third-party materials or resolve the copyright status of every AI-assisted/generated portion.



## 3. Public-core license

For original OCBrain project materials that the rights-holder is entitled to license, the prospective upstream license is the **Apache License, Version 2.0**.

The license grants broad permissions to use, reproduce, modify, distribute, sublicense, and commercially exploit covered materials, subject to Apache 2.0's conditions. Copyright ownership is not assigned to recipients.

The public license does not:
- grant ownership of the covered code to recipients;
- require payment of royalties for compliant use;
- grant a general right to use OCBrain trademarks;
- relicense third-party dependencies, assets, datasets, models, or other separately licensed materials;
- guarantee exclusive commercial control over the Apache-licensed core.

The proposed Apache notice accompanies the publicly accessible transition branch for the original materials described here. The default `main` branch and its future upstream releases change only if and when this PR is merged. The branch and PR do not alter or revoke prior grants made for earlier versions.

## 4. Historical licensing and previous grants

The initial repository snapshot contained an MIT LICENSE with the line `Copyright (c) 2025 OpenClaw`. The owner has clarified that this line was included by mistake and was not intended to attribute OCBrain authorship or ownership to the separate OpenClaw project. The initial README and project history separately document the original objective of developing a local cognitive-brain service for API integration. OCBrain's former identity was **OpenClaw Brain**; the project later outgrew that initial objective and adopted its current identity, **OCBrain (OverClocked Brain)**.

The owner declares that existing implementations were studied for research and technical understanding, but OCBrain was independently implemented from scratch and no source code from the separate OpenClaw project was copied, incorporated, ported, or adapted. These are owner statements, not independent forensic findings. The mistaken copyright line is not evidence of source-code reuse or permission to use third-party materials.

The root LICENSE was deleted and later recreated with AGPL-3.0 text on 23 June 2026. README and package metadata continued to declare MIT.

The prospective Apache transition does not purport to revoke, amend, or retrospectively replace permissions previously granted to recipients under an earlier valid license. Historical commits and license texts are retained. The terms applicable to a particular earlier copy must be assessed by reference to the version, notices, grant, distribution facts, and applicable law.



## 5. Copyright attribution and notices

The project-level attribution is:

`Copyright 2026 Mounsif (N4Z / 1h0lde4), for original project materials to which he holds the relevant rights.`

The root `NOTICE` file is informational and must not be read as overriding file-specific copyright notices or third-party licenses.

Do not remove or rewrite historical copyright notices merely to make current attribution uniform. Any source-level notice changes require provenance review.

## 6. Third-party materials and dependencies

Third-party dependencies and assets remain under their respective licenses and terms.

Before a release:
- retain dependency names and versions;
- identify vendored, copied, or embedded material;
- preserve upstream copyright and attribution notices;
- verify license compatibility for the intended distribution;
- include third-party notices where required;
- do not use the root Apache license as a blanket relicensing statement for third-party materials.

An incomplete inventory must be described as incomplete; absence of a discovered notice is not proof that material is original or unencumbered.

### Modified-file notices under Apache 2.0

For a distribution of the Work or a Derivative Work, Apache License 2.0 Section 4(b) requires modified files to carry prominent notices stating that they were changed. This is a file-level condition; a Git commit message, changelog entry, root NOTICE, or release note does not itself place the required notice in a modified file. Section 4(c) separately requires applicable source-form copyright, patent, trademark, and attribution notices to be retained. See the [authoritative Apache License 2.0 text, Section 4](https://www.apache.org/licenses/LICENSE-2.0.html#redistribution).

The release review must therefore:
- identify modified third-party files and preserve their upstream notices;
- ensure each modified file distributed as part of a derivative work carries an appropriate prominent modification notice;
- distinguish a modification notice from an optional SPDX/license header;
- avoid adding blanket OCBrain ownership headers to files unless the rights and provenance for that file have been established.

This rule does not convert the root project copyright statement into an ownership claim over third-party or AI-assisted material. The current PR's source changes and transition baseline are not represented as a complete file-by-file §4(b) notice audit; that check remains a release proof obligation.

## 7. AI-assisted and generated material

AI-provider assistance is disclosed as part of the development history.

Where practical, provenance records should distinguish:
- human-authored and human-edited material;
- AI-assisted or AI-generated material;
- third-party code, documentation, data, models, or assets;
- automated maintenance changes.

For material incorporated from AI tools, retain the provider, date or session reference where available, the relevant terms in effect, the human review/modification performed, and any known source attribution. Do not represent all AI-generated output as necessarily copyrightable or uniquely owned.

## 8. Future contributions

Until a separate contribution procedure is adopted:
- do not merge a contribution unless the submitter confirms they are authorized to submit it and that the contribution is intended to be licensed under Apache 2.0;
- contributions intentionally submitted for inclusion are subject to Apache 2.0 Section 5, absent a separate agreement;
- contributors retain copyright in their own contributions unless a separate written agreement provides otherwise;
- no contributor is deemed to assign copyright merely by opening an issue, discussing a proposal, reviewing code, or using GitHub;
- do not promise proprietary relicensing of a third-party contribution unless an adequate separate written rights grant has been obtained before inclusion.

If OCBrain later intends to offer dual licensing or proprietary relicensing of contributed material, a separate contributor agreement must be designed and reviewed before accepting the relevant contributions. Apache licensing alone does not give Mounsif exclusive rights to relicense another contributor's work.

## 9. Commercialization and brand

The project may be commercially supported through official distributions, enterprise deployment, support, maintenance, customization, integration, training, and separately controlled components.

Any proprietary commercial component must be genuinely separable and must not impose additional restrictions on the Apache-licensed core or incorporate third-party material incompatibly.

The OCBrain and OverClocked Brain names, logos, and other brand identifiers are separate from copyright licensing. Trademark availability and registration status have not been established by this policy.

## 10. Preservation and evidence

For each official release, retain:
- exact source commit and release tag;
- copy of LICENSE and NOTICE as distributed;
- source and binary artifact hashes;
- software bill of materials/dependency inventory where available;
- build provenance and release records;
- relevant third-party notices;
- a backup independent of the primary GitHub account.

Use signed release tags and appropriate repository access controls where feasible. These controls support provenance and integrity; they do not themselves establish legal ownership.

## 11. Review and change control

Any future change to the public-core license, trademark policy, contributor terms, or commercial licensing model requires explicit owner approval and a recorded review of:
- rights held in the affected material;
- prior license grants;
- third-party license compatibility;
- contributor permissions;
- distribution and release effects.

No change is retroactive merely because a later policy or license file says so.


## 12. Addendum — Android / OCBrain Companion release boundary (1 January 2027)

The Android/Termux statements in §§5–6 and the earlier inventory snapshots describe the historical repository state and build artifacts examined when this draft was prepared. They are superseded for the current OCBrain core release by the owner's later product-scope direction:

- Android-facing functionality is assigned to **OCBrain Companion**, a separate product/deliverable with its own implementation, dependency graph, provenance review, validation, and release lifecycle.
- The current OCBrain core CI, Release Build, and Protected Release Publisher workflows contain no Android, Termux, APK, or python-for-android build or publication path.
- The absence of an Android APK or Termux archive is not a blocker for an OCBrain core release.
- Any future Companion distribution requires its own target-specific SBOM, license/NOTICE inventory, native-component review, and release controls.

This addendum does not claim that OCBrain Companion is implemented or released, and does not close any third-party rights or security review that may apply to a future Companion artifact. Historical references above remain as evidence of what was examined at the earlier snapshot; they must not be read as current core-release requirements.
