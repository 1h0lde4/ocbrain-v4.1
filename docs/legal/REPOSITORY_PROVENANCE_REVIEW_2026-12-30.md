# Repository Provenance Review — 30 December 2026

**Status:** PARTIAL EVIDENCE REGISTER — not a legal clearance, ownership determination, or implementation authorization.

**Initial structural-inventory baseline:** `4cff14b1cb68a85f1983366fdf85633df4feeac0` (subsequent follow-up snapshots are identified in the relevant sections)  
**Compared main baseline:** `82530971680b66d2d7387c264de2dae5c797d056`

## 1. Scope and limits

This pass inventories the tracked repository tree, visible license files, dependency lockfiles, model-resolution paths, linked visual assets, tracked binary/data candidates, and the packaging workflow. It does not perform a complete source-code similarity audit, inspect opaque database/archive contents, resolve all contributors' rights, or grant clearance for every possible distribution.

The report is an evidence register assembled across explicit commit snapshots, not a claim that every subsection describes one identical PR head. Initial tree/tag/provenance observations are tied to their stated baselines; follow-up source edits and CI states are recorded separately below.

The owner's statement that OCBrain was independently implemented after studying existing projects remains a declarant statement. This review does not infer copying from research notes, citations, project history, or the former OpenClaw Brain identity; nor does this structural pass independently prove source-code originality.

## 2. Repository structure

The recursive Git tree at the reviewed head contains **616 blobs across 699 tree entries** and is not truncated. The visible structure has:

- only the root `LICENSE` and `NOTICE` as tracked license/notice files;
- no `vendor/`, `third_party/`, `vendored/`, or `external/` source subtree;
- no Git submodules or symlink entries;
- no dependency lockfile; `requirements.txt` is the only requirements/lock-like file;
- no tracked local `assets/`, `fonts/`, `images/`, or `static/` directory.

These are structural observations, not proof that all code, documentation, or dependency use is original or license-compatible.

### PR commit attribution metadata

At PR head `9fe7c3f2c2f2dd310beb2aa86337f96f5271e46b`, the GitHub pull-request commits endpoint returned 109 commit objects across its two pages. All 109 records identify the GitHub author login `1h0lde4`; the commit author/committer display name is `N4Z`. This is repository metadata only. It does not independently establish the human origin of every line, the rights to AI-assisted output, the absence of copied/adapted material, or authority to relicense contributions. The repository NOTICE itself discloses AI development assistance and expressly preserves third-party/provider terms. Contributor and AI-output rights review therefore remains open; no independent contributor-rights instrument or CLA was established by this pass.
### Research-study quotation and source traceability

Two tracked research-study files were reviewed directly at PR head `98ab5f65e083500290c749b1ced0aace7949fa55`:

| File | Structure found | Provenance/quotation issue |
|---|---|---|
| `docs/Research/ocbrain-repo-restudy-2026-09-08.md` | 365 lines; no fenced code blocks, Markdown blockquotes, or HTTP(S) URLs. | Contains passages explicitly labelled as direct quotations. Quoted spans above 25 words were detected at lines 76, 110, 112, 124, 126, and 153. Repository owner/name identifiers appear in headings, but no direct source links, file paths, or immutable source revisions accompany those excerpts. |
| `docs/archive/research/OCBRAIN_EXTERNAL_REPO_STUDY.md` | 516 lines; no fenced code blocks, Markdown blockquotes, or HTTP(S) URLs. | Contains short quoted phrases and repository owner/name identifiers for the studied projects, but no direct source links, file paths, or immutable source revisions. No quoted span above 25 words was detected by the same simple scan. |

Neither file contains an embedded fenced source-code sample. The findings are comparative architectural prose; the quotation/link gap is a traceability and attribution issue, not evidence that OCBrain copied or adapted source code. Before relying on these studies as distributable documentation, link each named upstream repository and the specific README/document/source path for direct quotations; reduce lengthy verbatim passages to short excerpts or sourced paraphrases; and record the source revision/date where it is available. The scan is lexical/structural and does not determine fair use, copyrightability, or license compatibility.
Follow-up remediation was committed on the PR branch after the baseline scan above:

- `docs/Research/ocbrain-repo-restudy-2026-09-08.md` was updated in commit `d6fd08ebcff79e452f10efa8954b06f587d17fbd`. The extended direct quotations previously flagged in this scan were replaced with concise paraphrases and pinned upstream file links: OpenViking benchmark README at `f58306d`; Prime Agent README at `06a1ec5`; current Cactus/Needle API documentation at `4474b05`; and ai-memory README at `5d22708`. The Needle note expressly identifies the old `doc/apis.md` path as no longer present in the current layout, and labels the current Cactus source as a current-source reference rather than an historical path match.
- `docs/archive/research/OCBRAIN_EXTERNAL_REPO_STUDY.md` was updated in commit `ac26a672db16b6216b707407385fe893a7d0610a` with an index of 22 upstream GitHub repository links for the projects named in the study, including related companion repositories.
- A follow-up lexical scan of both updated files found no external quotation span above 25 words. The only long quoted span detected in the September restudy is the document's own evidence-tag definition, not an external-source quotation.

The archive study's added links are repository-level navigation references only. Its original claims still lack immutable source revisions, exact source-file locations, and historical access dates. Those details cannot be retroactively inferred from the current repository state and remain open. The updated restudy has pinned sources for the specific quoted material addressed above; its broader repository-by-repository findings are not thereby converted into a complete historical source audit.
### Legacy OpenClaw string-reference triage

A keyword search of the default-branch snapshot (`main` at `82530971680b66d2d7387c264de2dae5c797d056`) returned seven paths containing `OpenClaw`: `core/brain_api.py`, `core/event_bus.py`, `install/build.py`, `config/settings.yaml`, `tests/test_system_ctrl.py`, `docs/Research/ocbrain-repo-restudy-2026-09-08.md`, and `docs/archive/research/OCBRAIN_EXTERNAL_REPO_STUDY.md`. Each of those seven paths was then fetched directly at PR head `9fe7c3f2c2f2dd310beb2aa86337f96f5271e46b`; none contained an `OpenClaw` string in that snapshot. The remaining references in the PR snapshot are in legal/history materials, where they describe the former `OpenClaw Brain` project identity, the intended separate-project API-integration objective, and the owner's declaration regarding the mistaken copyright line.

This is keyword/provenance triage, not a source-code similarity or originality analysis. The historic integration objective, naming references, and research about external implementations do not by themselves establish copied or adapted code. The keyword search cannot establish the absence of code-level similarities either.
### Visual asset provenance: historical baseline and current branch

At the examined `main` baseline, `README.md` linked an externally hosted image from `https://github.com/user-attachments/assets/2830440e-a250-45ee-95f6-095530b7ddd1`. That remote image was not present in the Git tree, and its creator/source/license could not be established from the baseline. This is a historical finding about the examined `main` snapshot, not the current PR branch.

The current PR branch replaces that remote link with the tracked local asset `assets/ocbrain-banner.png`. The branch's root `NOTICE` declares that this banner was generated using AI image-generation tools. This is the project's current provenance declaration; the review has not independently authenticated the generation session, provider terms, or the rights basis for all generated output. The old remote asset is no longer referenced by the current README.

## 3. Runtime model references

The following identifiers and resolution paths are visible in the current source. Upstream pages were checked for their stated license labels on 30 December 2026; that metadata review does not identify the exact model snapshot or establish a complete rights basis for every deployment.

| Model/reference | Repository resolution path | Upstream license indication | Identity control observed |
|---|---|---|---|
| `sentence-transformers/all-MiniLM-L6-v2` | `modules/embedding_fn.py`, used for coding, web search, system control, and default embedding | Apache-2.0 on the [model page](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | No immutable `revision` or weight digest is supplied. |
| `sentence-transformers/all-mpnet-base-v2` | `modules/embedding_fn.py`, used for knowledge embeddings | Apache-2.0 on the [model page](https://huggingface.co/sentence-transformers/all-mpnet-base-v2) | No immutable `revision` or weight digest is supplied. |
| spaCy `en_core_web_sm` | `setup.sh` uses `python -m spacy download en_core_web_sm`; fallback wheel URL names version `3.7.1` | MIT on the [model page](https://huggingface.co/spacy/en_core_web_sm) | Primary resolver is unversioned; fallback has no checksum. |
| Ollama Mistral (`mistral`) | `config/models.toml` sets `bootstrap_model = "mistral"`; `core/provider_mesh.py` passes that identifier to the local Ollama provider | The [Ollama Mistral 7B v0.3 page](https://ollama.com/library/mistral:7b) lists Apache-2.0 for that page's model entry | OCBrain does not pin the exact Ollama tag/manifest digest; the page-level license indication is not proof of the exact resolved runtime artifact. |
| Fine-tuning base model (`mistral:7b`) | `config/models.toml` sets `base_model = "mistral:7b"`; `learning/finetuner.py` passes it directly to `FastLanguageModel.from_pretrained(model_name=...)` | **UNRESOLVED.** Do not infer that this is the same model artifact as the Ollama entry. Unsloth documents `model_name` as a model name/repository or local checkpoint path (for example, its documented Mistral example uses `unsloth/mistral-7b-bnb-4bit`); the OCBrain string has no owner/repository or local path mapping recorded. | The exact repository/path, revision, and weight digest are not identified; the Ollama Mistral license must not be attributed to this separate loader path without resolving it. |
| Ollama `llama3` | Fallback in `core/provider_mesh.py` when module-state lookup fails; it is not the configured `bootstrap_model` in the checked-in `config/models.toml` | [Ollama Llama 3 page](https://ollama.com/library/llama3) identifies the Meta Llama 3 Community License, not Apache-2.0 | Tag/model manifest digest is not pinned. Additional license conditions and notices must be assessed for the actual use/distribution context. |
| Whisper `base` | `interface/voice.py` calls `whisper.load_model("base")`; voice is optional | [OpenAI Whisper](https://github.com/openai/whisper) is MIT-licensed | The alias `base` is used without a project-recorded checkpoint digest. |

The two Sentence Transformers models and spaCy model have upstream Apache/MIT labels; the cited Ollama Mistral 7B v0.3 registry page lists Apache-2.0 for that entry; Whisper is MIT. However, the same textual identifier `mistral:7b` is also passed to Unsloth's `FastLanguageModel.from_pretrained`, which uses a model repository/name or local checkpoint path rather than the Ollama HTTP API. The exact model/path resolved by this fine-tuning loader is not established here, and the Ollama page's license cannot be transferred to it by string similarity. Llama 3 is a distinct license case: its Community License and applicable acceptable-use/attribution conditions are not replaced by OCBrain's Apache notice. None of these labels substitutes for recording the exact resolved artifact, revision, digest, and applicable terms.

Unsloth's [documented `FastLanguageModel.from_pretrained` example](https://huggingface.co/blog/unsloth-trl) uses a Hugging Face repository-style identifier. This source is used only to distinguish the loader path semantics; it is not evidence of the OCBrain fine-tuner's actual resolved model.

## 4. Tracked binary and data candidates

The current tree contains **32** files matching database, archive, index, pickle, bytecode, binary-extension, or synthetic data checks:

| Candidate | Count | Provenance state |
|---|---:|---|
| `data/context.sqlite` | 1 | Added in a historical `Add files via upload` commit. Contents were not inspected; origin, included data, and rights basis remain OPEN. |
| `data/evals/coding.json`, `data/evals/knowledge.json`, `data/evals/system_ctrl.json`, `data/evals/web_search.json`, `evals/dataset.json` | 5 | Contents inspected at PR head: short generic coding examples, general-knowledge Q&A, system-control action examples, and factual evaluation prompts. No external dataset identifiers, source citations, creator attribution, or license metadata are present in the files; no long verbatim passage was obvious in this bounded review. Their actual authorship/source, creation date, and rights basis remain OPEN. `evals/run_eval.py` is a tracked runner script. |
| `modules/{empty_test,mock,system_ctrl}/knowledge.db/chroma.sqlite3` | 3 | Persisted ChromaDB stores. Contents were not inspected; data origin and any embedded text remain OPEN. |
| `modules/mock/knowledge.db/<index>/` HNSW files (`data_level0.bin`, `header.bin`, `length.bin`, `link_lists.bin`) and `index_metadata.pickle` | 5 | Generated index/metadata artifacts. The index's source data and exact generation history have not been established by content inspection. |
| `docs/studies/evidence/live-check-draft-plan-batch-20261012T121543Z.zip` | 1 | Historical commit message describes it as an original repeated-run evidence batch; archive contents have not been inspected in this pass. |
| `tests/**/__pycache__/*.pyc` | 17 | Generated Python bytecode caches; not third-party source attribution evidence. |

All 32 paths have the same Git blob hashes on the reviewed PR head and the examined `main` baseline. **PR #163 did not add or modify them.** The current `.gitignore` excludes `data/context.sqlite`, `modules/*/knowledge.db/`, `__pycache__/`, and `*.py[cod]`, but ignore rules do not untrack existing files.

The five evaluation JSON files were opened and inspected as described in the table. The SQLite database, persisted ChromaDB stores/indexes, and evidence ZIP bytes were deliberately not opened in this pass. Do not infer that these opaque files contain personal data, third-party content, or infringing material; their contents and rights basis remain unknown. Conversely, their presence in a public Git tree means the question is not resolved merely by excluding them from a platform installer.

## 5. Distribution boundary checked

### Python wheel and source distribution

CI run [`52761041899`](https://github.com/1h0lde4/ocbrain-v4.1/actions/runs/52761041899) built the Python distributions. The downloaded `python-distributions` artifact had SHA-256 `6b664980f238af1179dd36fad24d94775fa92d7b484810e1052fb779d0e39a25`.

- Wheel `ocbrain-2.1.1-py3-none-any.whl`, SHA-256 `e319c599f3afac6db01593e58a7171f481a48fb752f2e61603fa549daaa096fd`: metadata declares `License-Expression: Apache-2.0`, `License-File: LICENSE` and `License-File: NOTICE`; both documents are under `.dist-info/licenses/`; both console entry points are present.
- Source archive `ocbrain-2.1.1.tar.gz`, SHA-256 `53de5b2033e49e5f26232e74c9d8afb29f3fb851dd627bc1453d7846cda5d2fc`: contains root `LICENSE`, `NOTICE`, `README.md`, `PKG-INFO`, `pyproject.toml`, `version.txt`, and `main.py`.
- Neither inspected artifact contained `.pyc`, SQLite/database, `.bin`, pickle, model-weight, or evidence-ZIP paths.

This is evidence about the Python wheel/sdist from that CI run only, not about native platform installers or a published release.

### Native and Android packaging

The release workflow's Android staging step copies `main.py`, `core`, `modules`, `config`, `interface`, `learning`, `install`, and packaging/legal files into a curated directory, then prunes `__pycache__`, `knowledge.db`, `weights`, generated binary/pickle/database files, and `.env` before creating a Termux source archive. It does not copy the top-level `data/` directory. APK assembly (python-for-android) was removed from the workflow; the Termux archive is the required Android deliverable, and no Android APK is claimed or produced. This is verified workflow source, not a successful Android build or archive inspection.

`install/build.py`'s PyInstaller command explicitly adds `config` and `interface/web`; Debian, RPM, Arch, Windows and macOS package generators stage the built binary and legal documents. No native installer or standalone binary from the official release workflow has yet been inspected in this pass.
#### Debian copyright and third-party inventory integration

Follow-up commits `04fb9fb`, `74ede18`, `a362514`, `a8d4bb7`, `e074d4c`, `08db67f`, and `044077a` add and refine Debian copyright metadata and its regression test. `build_deb()` now stages `/usr/share/doc/ocbrain/copyright` with the upstream source URL, upstream contact, the verbatim project copyright statement from `NOTICE`, the Apache-2.0 common-license reference and bundled `LICENSE`, and an explicit statement that third-party materials retain their separate rights. It copies `third-party-licenses-linux.json` into the package when that report exists.

The Linux release workflow generates the build-environment SBOM and `pip-licenses` report before invoking `build_deb()`, so the report is available for the Debian staging step in the official workflow. The copyright file is human-readable; Debian Policy 12.5 permits the optional machine-readable DEP-5 format but requires the installed copyright file to carry the distribution license information, upstream source location, and upstream contact. Apache 2.0 is among the licenses for which Policy says to refer to `/usr/share/common-licenses` rather than reproducing the full text ([Debian Policy 12.5](https://www.debian.org/doc/debian-policy/ch-docs#copyright-information); [copyright-format 1.0](https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/)).

The regression test verifies that the Debian staging tree contains the binary, service, desktop entry, `LICENSE`, `NOTICE`, copyright file, and a synthetic third-party report, and that the release workflow generates the report before the Debian build step. It monkeypatches `subprocess.run`; this is **not** an actual `dpkg-deb` build or an inspection of a produced `.deb`. The real Debian package, installed file modes/metadata, and included third-party report remain unverified until the official Linux release build produces an artifact for inspection. The third-party report itself is still a build-environment inventory, not a file-level record of every PyInstaller-embedded component.

### Declared dependency surface and resolution reproducibility

At reviewed PR head `544b658a9cb34cdaf0b3b1d811e20c88a7148ac6`, `requirements.txt` contains 27 direct entries (including the two pytest packages); `pyproject.toml` declares 25 runtime dependencies plus optional `training`, `voice`, and `dev` extras. Most requirements use lower-bound ranges, with upper bounds only for Sentence Transformers (`<4.0`) and spaCy (`<4.0`) among the core ML/model packages. ChromaDB is the only core runtime package exactly pinned (`chromadb==0.5.3`). Build-system dependencies (`setuptools>=77.0.3`, `wheel`) are also ranges.

The optional `training` extra includes PyTorch, TRL, Transformers, Datasets, PEFT, and BitsAndBytes; `voice` includes OpenAI Whisper, pyttsx3, sounddevice, soundfile, and keyboard; `dev` includes pytest, pytest-asyncio, pytest-mock, and PyInstaller. The `all` extra selects training and voice.

No `uv.lock`, `poetry.lock`, `Pipfile.lock`, `pdm.lock`, or equivalent resolved dependency lock was found in the tracked tree. Exact transitive versions and platform-specific dependency resolution can therefore vary between build environments. These declarations identify the dependency surface, but no full per-package license/notice compatibility review or license-policy verdict was performed here. The release SBOM/license reports described below are necessary evidence inputs, not automatic legal clearance.
### Cross-platform report generation and installer inclusion

The current release workflow generates three reports for each desktop build environment—Linux, Windows, and macOS—before the relevant native installer builder runs:

| Report | Generation | Purpose and limitation |
|---|---|---|
| `build-environment-{platform}.sbom.cdx.json` | `cyclonedx-bom==9.0.2` in an isolated audit environment, with the target build Python interpreter | CycloneDX inventory of the resolved Python environment; not a complete native-library, model-weight, dataset, or installer-content inventory. |
| `third-party-licenses-{platform}.json` | `pip-licenses==6.0.2 --python <target-python> --from=mixed --format=json --with-license-files --with-notices --with-notice-files --with-urls --with-authors --without-paths` | Scans installed Python distributions reachable through the target interpreter's `sys.path` and requests license/NOTICE file contents while suppressing all filesystem path fields. `--without-paths` sets the global path control, which also avoids the 6.0.2 legacy fallback that can otherwise re-add `NoticeFiles`. Option support was checked against the exact PyPI-published source commit identified in §10. The resulting report is not a compatibility verdict and does not reject unknown/incompatible licenses. |
| `build-environment-{platform}.freeze.txt` | `pip freeze --all` against the target interpreter | Records the resolved Python environment; does not itself state license terms. |

Installer inclusion and release controls at the reviewed source snapshot:

- **Debian:** `/usr/share/doc/ocbrain/` contains `copyright`, `LICENSE`, `NOTICE`, and the Linux third-party report. The copyright text includes source/contact, project copyright attribution, Apache-2.0 reference, and a third-party scope limitation.
- **RPM:** the generated `.spec` declares the Linux report as `Source3` and stages it under `/usr/share/doc/ocbrain/`. The official workflow produces and publishes the `.spec`; this is not evidence that an RPM binary was built.
- **Arch:** the generated `PKGBUILD` requires the Linux report, records its SHA-256 in the source checksums, and installs it under `/usr/share/doc/ocbrain/`.
- **Windows NSIS:** the installer script requires and embeds the Windows report in `$INSTDIR`; the uninstall section deletes that report.
- **macOS PKG:** the package staging tree includes the macOS report under `/usr/share/doc/ocbrain/`.
- **Release assets:** release preflight requires each platform SBOM, freeze file, and third-party report to be nonempty; the release action uploads all nine reports.

These are source-level packaging controls and mocked staging tests. The official release workflow has not yet built and inspected the actual `.deb`, NSIS `.exe`, macOS `.pkg`, RPM payload, Arch package, or their embedded reports. The third-party reports are build-environment inventories, not evidence that every file inside each final installer was individually identified and rights-cleared.

**Android exception:** the Android path produces the curated Termux archive only; APK assembly was removed from the workflow and no Android APK is produced. The Termux archive carries `LICENSE` and `NOTICE` but no Android-target SBOM or third-party license report. Android native libraries and target package graph remain an explicit distribution-provenance gap.
## 6. Build-environment license reports: inventory, not clearance

### GitHub Actions workflow dependencies

The CI and release workflows use the following five external GitHub Actions. Each action reference is pinned to a full commit SHA, and the `LICENSE` file was fetched from that exact upstream revision:

| Action reference | Pinned commit | Upstream `LICENSE` result | License blob SHA |
|---|---|---|---|
| `actions/checkout` | `3d3c42e5aac5ba805825da76410c181273ba90b1` | MIT | `a67dca8b4f65d6bd351f6b1e333ce2cd84d843a5` |
| `actions/setup-python` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | MIT | `a426ef259d6c5d705e9c1405075c3b318093c65e` |
| `actions/upload-artifact` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | MIT | `a67dca8b4f65d6bd351f6b1e333ce2cd84d843a5` |
| `actions/download-artifact` | `9000827ccba6bdab643e8b6fd33ac0654aef8333` | MIT | `a67dca8b4f65d6bd351f6b1e333ce2cd84d843a5` |
| `softprops/action-gh-release` | `76df9a0d4636bcedaa4271df5a97749b18adabf5` | MIT | `2c072b8a8eab7b6d7bea78bfe4ccdeb1a9f5fa90` |

These are workflow execution dependencies fetched by GitHub Actions, not vendored source in the repository or components observed inside the Python wheel/sdist. Their MIT notices remain their own; OCBrain's Apache notice does not relicense them. The action inventory is limited to the explicit `uses:` references in the two reviewed workflow files.
The release workflow generates Linux, Windows, and macOS CycloneDX SBOMs, `pip-licenses` JSON reports, and `pip freeze --all` snapshots. The reports are required as nonempty release assets. The inspected workflow does not add a policy gate that rejects unknown license metadata or incompatible licenses; report generation alone is not compatibility review. No Android-target SBOM is generated. Actual native artifacts and their resolved reports remain uninspected because the official release workflow has not been run as a release.

## 7. Release reference and integrity observations

The repository currently exposes `v1.0.0` and `v4.2.0-k4.2-cognitive-frontend`; the detailed license snapshots and tag metadata are recorded in `LICENSE_HISTORY_AND_TRANSITION_RECORD.md` §3.1. The GitHub Releases API returned no release records, and `v2.1.1` is not a tag. The existence of source tags is not proof of binary publication.

The repository Rulesets API returned an empty list during this pass. The main-branch protection query returned HTTP 403 through the connected integration, so branch protection could not be verified. The release workflow itself checks `refs/heads/main`, binds builds and release tag to `github.sha`, uses a non-forced push for a missing tag, and reads back the remote ref; these workflow checks do not replace repository-level immutable-tag protection.

## 8. Open proof obligations before release

1. Identify exact model revisions/manifests and SHA-256 digests; retain model cards, license texts, acceptable-use terms, and any required notices for the models actually selected or downloaded.
2. Preserve the distinction between the historical external README image at the examined main baseline and the current tracked AI-generated banner. The current NOTICE records the project's generation declaration; retain the supporting generation/provider-terms evidence if available.
3. Have the owner inspect or explicitly disposition the contents and retention of `data/context.sqlite`, the three ChromaDB stores/index metadata, and the evidence ZIP. Do not infer their rights or privacy status from filenames.
4. Review the actual desktop SBOM/license reports and establish a fail-closed handling policy for unknown or incompatible dependency licenses. Android/Termux/APK artifacts are excluded from the OCBrain core release; any future OCBrain Companion artifact requires its own separately scoped target SBOM and third-party notice review.
5. Build and inspect the actual native package set before publication; the Python wheel/sdist check is not a substitute.
6. Establish appropriate signed/immutable release-tag and branch-protection controls, or record why they are unavailable.
7. Complete contributor and AI-assisted-content rights review; authenticate the owner's rights in all original materials and the rights basis for any generated output. Git commit attribution alone is insufficient.  
8. Complete immutable source-revision and exact source-file references for the archived external-repository study. Its new repository index is navigational only; it does not recover the original research snapshots or claim-level source paths. The September restudy's previously identified extended quotations have been replaced with linked paraphrases in the PR branch.  
9. Complete copied/adapted code, documentation/quotation, dataset, and historical-distribution review. This structural scan is not an exhaustive forensic originality audit.

**Disposition:** PARTIAL / OPEN. No third-party item is declared cleared solely from this register. No files were removed or altered on the basis of opaque contents, no license was granted on behalf of third parties, and no release or tag was created.



## 9. Follow-up evidence — Debian metadata, platform inventories, and signature state

This section records follow-up source and GitHub API observations at PR head `e2916a0706ee02d228601f30ed702c714c0af4dd`. It supplements, and does not overwrite, the historical commit snapshots described above.

### Native-package legal-document staging

The earlier package-generator review identified that the Debian staging tree copied `LICENSE` and `NOTICE` but did not generate the required package copyright-information file. The builder now writes `/usr/share/doc/ocbrain/copyright`, identifies upstream source/contact, states the project-only copyright scope, points to the Apache-2.0 text at `/usr/share/common-licenses/Apache-2.0`, and explicitly preserves third-party license boundaries. The Debian package staging also requires and copies `third-party-licenses-linux.json`.

The Debian packaging rule is described in [Debian Policy §12.5](https://www.debian.org/doc/debian-policy/ch-docs.html#copyright-information): packages are accompanied by copyright and license information at `/usr/share/doc/PACKAGE/copyright`; the Apache-2.0 license text is available through the common-licenses path. This repository check confirms the generated staging contents through a mocked-builder unit test; it is **not** a linted or installed `.deb` inspection and is not a formal Debian Policy compliance verdict.

The release workflow now generates each desktop build-environment license inventory before the native packaging step that consumes it. The Linux inventory is required by the Debian package staging, is referenced as a source by the generated RPM spec, and is included and checksummed by the generated Arch PKGBUILD. The Windows NSIS script now includes the Windows inventory in the installed files and removes it on uninstall. The macOS package staging includes the macOS inventory under `/usr/share/doc/ocbrain`. Tests assert those generated file references and the workflow order.

The inventory is a build-environment report from the Python packaging environment. It is not proof that every component actually embedded in a PyInstaller binary is represented, not a file-level license map, and not an automated compatibility verdict. The current workflow does not reject unknown or incompatible license identifiers as a policy gate. The Android Termux archive has no Android-target SBOM/license inventory; it remains an open release obligation.

The changes are source- and test-level evidence only. The official release workflow has not been run to build and inspect actual `.deb`, `.rpm`, Arch packages, NSIS installers, or macOS `.pkg` artifacts. The unit tests mock `dpkg-deb`/platform packagers or inspect generated recipes/scripts; they do not verify the contents of real native package archives. The previously inspected Python wheel/sdist artifacts are from the earlier CI snapshot identified in §5, not this native-packaging follow-up.

### Commit and tag signature observations

At PR head `e2916a0706ee02d228601f30ed702c714c0af4dd`, the paginated GitHub pull-request commits endpoint returned 130 commit objects. GitHub reported `verification.verified=false` and `verification.reason=unsigned` for all 130. The API commit-author and committer login fields were `1h0lde4` for all 130 records, with Git author name `N4Z`. These are repository metadata observations; they do not independently prove human authorship, deny authorship, or establish that a commit is inauthentic. They establish only that these PR commits have no GitHub-verified commit signature.

For comparison, the then-current base commit `82530971680b66d2d7387c264de2dae5c797d056` was reported by GitHub as a valid signed commit (`verified=true`, `reason=valid`). At the time of that query the lightweight tag `v1.0.0` pointed to commit `0efa222d8b2acffb7bdc80b261e7fbc602b926f8`, which GitHub also reports as a valid signed commit; the tag has since been retargeted (license history record, section 3.2). The annotated tag object for `v4.2.0-k4.2-cognitive-frontend` (`2ae7f07aa286ae89428783a6b3ba254840efe44c`) is unsigned, and its target commit `242931c8f66daff248335a5916386766a7112709` is also reported unsigned. A signed commit and a signed annotated tag are distinct attestations.

At the time of this query, the Git refs endpoint returned only `v1.0.0` and `v4.2.0-k4.2-cognitive-frontend`; the Releases endpoint returned an empty list; and the repository Rulesets endpoint returned an empty list. The connected integration received HTTP 403 when querying `main` branch protection, so branch-protection configuration could not be verified. An empty Rulesets response does not prove that no other repository or organization control exists.

The release workflow checks that an official dispatch is from `refs/heads/main`, binds build and release publication to `github.sha`, refuses to reuse a version tag pointing at a different commit, uses a non-forced push when creating a missing tag, and reads back the tag ref. That is useful source-to-tag consistency logic, but it does not itself create a signed annotated tag or prevent an authorized actor from deleting and later recreating a tag. Repository-level immutable-tag protection and enforceable signing policy remain unresolved.

**Supplemental disposition:** PARTIAL / OPEN. No main-branch release publication, new tag, or GitHub Release was performed. A separate feature-branch `workflow_dispatch` build-validation run is recorded in §10; its release job is gated on all platform builds and the exact main-branch ref. The PR remains a draft. This supplemental section does not declare the project or any third-party component legally cleared.


## 10. Feature-branch packaging validation and updated head observations

This follow-up records the separate workflow-dispatch run and the later PR-head state. It is not evidence of a release publication.

### Feature-branch workflow dispatch

On 2026-12-30, run [52775685508](https://github.com/1h0lde4/ocbrain-v4.1/actions/runs/52775685508) was dispatched at PR-branch commit `e2916a0706ee02d228601f30ed702c714c0af4dd`, not from `main`. The run did not complete the native desktop packaging path:

- Linux and Windows both failed during the `pip-licenses 6.0.2` command with `KeyError: 'license_text'`. The command still used the older singular file flags. No Debian package, RPM/Arch artifact, Windows installer, or corresponding desktop license-inventory package was validated by this run.
- macOS was ultimately cancelled; the release job completed with conclusion `skipped`. The release job declares dependencies on all four platform build jobs, so it could not proceed while Linux and Windows were failed. The workflow's source-ref check additionally restricts publication to `refs/heads/main`.
- Android's job reported success and uploaded artifact `android-artifacts` (ID `18251366538`, ZIP size 416,369 bytes). The APK build itself failed because python-for-android requested Android API 33 while the runner exposed APIs 34–37; the command is marked `|| true`, so that failure did not fail the job. The Termux archive was built independently.

The Termux archive `ocbrain-android-termux.tar.gz` was inspected from that artifact: 416,041 bytes, SHA-256 `7c020e371686d60a80660b54b7a3937b19a6893265c5659de3b601fe686a336e`, 224 members. It contains root `LICENSE` and `NOTICE`. A filename scan of the archive found no `__pycache__`, `.pyc`, `.pyo`, SQLite/database, pickle, ONNX, GGUF, TFLite, or common model-weight-extension matches. This bounded scan is not an audit of every payload's semantics or license. The archive does not contain an Android-target SBOM or third-party license inventory; that gap remains open.

### pip-licenses v6 command correction

The workflow and its source assertion now use `--with-license-files --with-notices --with-notice-files --with-urls --with-authors --without-paths`. The options are present in the source tree at the exact PyPI-published commit `7fafb9a3035b34f5e856c40a749a43763d0f0e3c` (PyPI's 6.0.2 provenance identifies this publishing commit). In that source, plural `--with-license-files` populates `license_texts` and the output formatter maps it to `LicenseTexts`; the legacy singular `LicenseText` field maps to `license_text` in the 6.0.x compatibility path. This source-level mismatch is consistent with the `KeyError: 'license_text'` observed when the earlier workflow requested the legacy singular field. The global `--without-paths` flag sets `global_paths=False`, preventing the 6.0.2 compatibility fallback from adding `LicenseFiles` or `NoticeFiles` to the JSON. The per-category `--without-notice-paths` flag alone does not suppress that fallback. See [pip-licenses v6 migration guide](https://github.com/raimon49/pip-licenses/wiki/Migration-Guide-(v5.4%E2%80%93v5.5-%E2%86%92-v6.x)) and [PyPI's 6.0.2 release and provenance record](https://pypi.org/project/pip-licenses/6.0.2/).

At current PR head `1e10093d9e62651ab8a6b40e7e9cc57ecc0c29e8`, GitHub's paginated PR-commits endpoint returned 134 commits; all 134 reported `verification.verified=false` and `reason=unsigned`. The GitHub author and committer logins were `1h0lde4` across those records, and the Git author name was `N4Z`. This is a signature-status observation only, not a finding of inauthenticity or independent proof of authorship.

PR CI run [52776645768](https://github.com/1h0lde4/ocbrain-v4.1/actions/runs/52776645768) targets that exact head. At the time of this entry, distribution build, Windows workflow-claim, Windows token ACL, and drift/ownership jobs had passed; Python 3.11 and 3.12 test jobs were still running. The pull-request workflow does not execute the release inventory-generation command, so this CI run does not yet validate the revised pip-licenses arguments.

### Latest PR-head verification

At PR head `d9083a1584cd1efea254738ef9e01eae4e7a73ba`, the pull-request commits endpoint returned 148 commit records; all 148 reported `verification.verified=false` and `reason=unsigned`. This is a signature-status observation only and is not evidence of inauthenticity.

PR CI run [52782055235](https://github.com/1h0lde4/ocbrain-v4.1/actions/runs/52782055235) targets that exact head. At the time of this entry, Windows workflow-claim, token ACL, drift/ownership, and Python distribution build/verification had passed; Python 3.11 and 3.12 full test legs were still running.

The executable pip-licenses smoke step passed on the preceding CI run [52781746381](https://github.com/1h0lde4/ocbrain-v4.1/actions/runs/52781746381), at head `094fc449594fac12be684b366673f1a36f8687ae`. It invoked the exact release command with `--without-paths`, produced a non-empty inventory, verified required keys, and verified that `LicenseFiles` and `NoticeFiles` path fields were absent. The `d9083a` change after that smoke-test head only updates this evidence register; it does not change the scanner command or smoke-step code.

These CI checks still do not build or inspect a real native Debian package, do not run the full release workflow, and do not prove completeness of the Python inventory for native/non-Python components or third-party NOTICE files.

**Updated disposition:** OPEN. The CLI invocation is now exercised in PR CI, but native package validation, third-party NOTICE completeness, non-Python/native payload provenance, and release controls/signature policy remain unresolved.

## 11. Current structural and signature snapshot — 31 December 2026

**Snapshot commit:** `5be55cc4ef21b5de8e0cd9c43153a2b19ba7426b`  
**Compared base commit:** `82530971680b66d2d7387c264de2dae5c797d056`

A fresh recursive Git tree query at the snapshot returned **717 tree entries, including 632 blobs**; the result was not truncated.

- The only tracked license/notice-named files are root `LICENSE` and root `NOTICE`.
- No `vendor/`, `third_party/`, `third-party/`, `vendored/`, or `external/` subtree was present.
- No symlink entries or Git submodule entries were present.
- Tracked binary/data candidates still include `data/context.sqlite` (32,768 bytes); Chroma SQLite files under `modules/empty_test`, `modules/mock`, and `modules/system_ctrl`; HNSW `.bin` files and `index_metadata.pickle` under `modules/mock/knowledge.db`; and the 21,632-byte study-evidence ZIP under `docs/studies/evidence/`. The five evaluation JSON files remain `data/evals/{coding,knowledge,system_ctrl,web_search}.json` and `evals/dataset.json`.
- For each of the listed SQLite/HNSW/pickle/ZIP candidates, the Git blob SHA at this PR snapshot was compared with the corresponding path at the base commit; every compared path had the same blob SHA. These files were not added or modified by PR #163. This is a content-identity comparison between Git revisions, not an inspection or rights clearance of the opaque file contents.
- The existing packaging source audit was rechecked: `stage_pyinstaller_modules()` stages only Python source files and excludes `knowledge.db`, `weights`, and `__pycache__`; the PyInstaller data inputs are configuration, web UI resources, staged module sources, and `version.txt`. This source-level exclusion does not remove opaque databases from the public Git repository itself.

The paginated GitHub PR-commits endpoint returned **247 commit records** for PR #163 at this snapshot. GitHub reported `verification.verified=false` and `verification.reason=unsigned` for all 247. The API author and committer logins were `1h0lde4` across the returned records. These are API metadata observations only; they do not independently establish human authorship, the origin of every line, or rights to AI-assisted output. They do establish that the PR commits do not currently have GitHub-verified signatures. The project’s stated preference for signed release tags and appropriate access controls therefore remains unfulfilled at this PR snapshot; no history rewrite, signing operation, merge, tag creation, or release publication was performed.

**Updated disposition:** PARTIAL / OPEN. The root Apache-2.0 license and attribution notice are present, package metadata declares Apache-2.0, and the Python distribution verifier checks license documents in the wheel/sdist. This evidence does not complete a source-code similarity audit, identify the creator/license of the externally hosted README image, inspect the tracked database/archive contents, identify exact model snapshots/digests, establish all contributor/AI-output rights, complete third-party NOTICE collection, or validate actual native packages and their complete non-Python SBOMs. The owner’s independent-implementation statement remains a declarant statement, not an independently authenticated forensic conclusion.

## 12. Current-head verification follow-up — 31 December 2026

At PR head `34001dc62bef180db7bd3dc0baa2b441479ca063`, Release Build run [53000186209](https://github.com/1h0lde4/ocbrain-v4.1/actions/runs/53000186209) exposed a macOS license-inventory blocker for `pyobjc-core 13.1`: the installed distribution's RECORD has no license file, so the inventory correctly failed closed rather than emitting a report without the text. PyPI identifies the 13.1 distribution license as MIT, and the upstream PyObjC repository's version-13.1 source snapshot contains `pyobjc-core/License.txt` at commit `902694ce2c3409f166a8377b024fd9c1947097f0`. The exact upstream text is now vendored at `licenses/third-party/pyobjc-core-13.1-LICENSE`; its Git blob is `bc7b17ba4d0a4a8fd5afac8a6c11a2342c57c392`, and the inventory override verifies that identity before attaching the text to the exact `pyobjc-core==13.1` record.

**Provenance boundary:** PyPI's published files do not carry a provenance attestation for this release. The upstream source file and PyPI MIT metadata support recording the upstream license text, but they do **not** prove that the PyPI wheel or sdist was built from the referenced Git commit. The override is intentionally limited to license-text completion; artifact-to-source mapping remains open and must not be inferred from this entry.

The same current-head Release Build run reported:
- Windows executable and NSIS installer build steps succeeded, but the lifecycle verifier stopped during its pre-install check because PowerShell treated a missing `OCBrain` registry value as an error. The verifier now reads the value through the .NET registry API and treats an absent key/value as null; the subsequent install, upgrade, and uninstall checks remain mandatory.
- Debian install/upgrade/purge and RPM install/upgrade/erase checks passed. Arch container verification failed without surfacing the failing internal command in the runner log. The invocation now enables container-side shell tracing and an ERR diagnostic; this improves observability but is **not** evidence that Arch lifecycle verification passes.
- Both macOS architecture jobs failed at the shared license-inventory step before building executables or packages. No current-head macOS PKG, Mach-O binary, or Cask lifecycle result exists for that run.

CI run [53000186134](https://github.com/1h0lde4/ocbrain-v4.1/actions/runs/53000186134) passed Python distribution verification, drift/ownership, Windows token ACL, and the cross-process Windows claim job. Both Python test matrices had exactly one test failure caused by a test supplying a nonexistent `OCBRAIN_LEGACY_ROOT` while asserting the later unmarked-directory error. The fixture now creates an existing empty directory, preserving the production check that rejects missing roots separately from roots that lack the OCBrain package marker. Each matrix leg's protected runtime-state verification passed.

No native package artifact from these failed workflow jobs was uploaded; the Windows, Debian, and RPM outputs existed only inside their runner jobs, and the macOS builds did not start. Native package content inspection therefore remains pending a successful current-head run. F-08 is **PARTIAL / OPEN**; no release, tag, merge, or publication was performed.


## 13. Model-resolution and upstream-license recheck — 31 December 2026

A second source-path inspection was performed at PR head `b17b915c1bee0f8c6fdbf6da187303a65cb88d30`. The table in §3 remains valid at the identifier level; this section clarifies which identifiers are active runtime inputs, which are separate training/optional paths, and what the upstream license pages establish.

### Source-level resolution paths

| Purpose | Current source reference | What the code actually resolves | Identity limitation |
|---|---|---|---|
| Default module LLM | `config/models.toml` and `core/defaults/config/models.toml`: all four modules set `bootstrap_model = "mistral"`; `core/model_router.py` and `core/provider_mesh.py` pass that tag to the local Ollama HTTP API. | Ollama tag `mistral` (Ollama's unqualified alias, not an OCBrain-managed model file). | No tag digest/manifest is stored in OCBrain state or the release manifest. The checked-in `base_model = "mistral:7b"` is a separate field and is not the bootstrap tag passed on this path. |
| Classifier LLM | `config/settings.toml` and its default copy set `classifier_model = "mistral"`; `core/classifier.py` uses it for the ambiguous-query LLM path. | Local Ollama model tag `mistral`. | No immutable tag/manifest digest stored by OCBrain. |
| Config-error provider fallback | `core/provider_mesh.py::resolve_provider` falls back to `llama3` if module-state lookup fails (and `OllamaProvider` has the same constructor default). | Local Ollama tag `llama3`; it is not the configured module bootstrap value in the checked-in model config. | No manifest digest or explicit license/notice selection state is recorded. If this path is reached, it is a different model/license case from Mistral. |
| Fine-tuning base | `learning/finetuner.py` reads `base_model` (default `mistral:7b`) and passes it to `FastLanguageModel.from_pretrained(model_name=...)`. | The Unsloth/Hugging Face loader's model-name or local-path resolution, not the Ollama HTTP model store. | The string `mistral:7b` does not establish a Hugging Face repository owner/path or local checkpoint mapping. Do not attribute the Ollama Mistral page's digest or license to this loader result without resolving the actual file/repository. |
| Module embeddings | `modules/embedding_fn.py` maps coding, web-search, system-control and default to `sentence-transformers/all-MiniLM-L6-v2`; knowledge to `sentence-transformers/all-mpnet-base-v2`. | `SentenceTransformerEmbeddingFunction(model_name=...)` loads these repositories when needed. | No Hugging Face `revision`, immutable commit, or model-file digest is supplied. |
| Similarity/classifier embeddings | `core/learning/similarity.py` calls `SentenceTransformer("all-MiniLM-L6-v2")`; `core/classifier_v3.py` uses that helper. | The all-MiniLM-L6-v2 model through the Sentence Transformers loader. | No immutable revision or digest is supplied on this loader path either. |
| spaCy language pipeline | `setup.sh::step_spacy_model` first runs `python -m spacy download en_core_web_sm`; its fallback URL names the `3.7.1` wheel. | The spaCy-compatible `en_core_web_sm` package. The fallback URL is version-specific but has no checksum in the script. | Primary resolver does not state a version or artifact hash; the fallback URL is versioned but not hash-verified by the setup script. |
| Voice speech recognition | Optional voice path in `interface/voice.py` calls `whisper.load_model("base")`; `setup.sh` installs the `openai-whisper` package when voice is selected. | OpenAI Whisper's `base` checkpoint through the installed library. | OCBrain does not record the resolved checkpoint file hash or the exact package/checkpoint pair in a model manifest. |

### Upstream license metadata rechecked on 31 December 2026

- Hugging Face currently labels [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and [all-mpnet-base-v2](https://huggingface.co/sentence-transformers/all-mpnet-base-v2) as `apache-2.0`. This is repository/model-card metadata for those model repositories; it is not a revision pin or proof of the bytes OCBrain actually downloaded.
- The [spaCy en_core_web_sm model card](https://huggingface.co/spacy/en_core_web_sm) identifies version `3.7.1` and MIT. The code's direct fallback URL names that release, but the primary `spacy download` resolution is unversioned and the fallback has no OCBrain-recorded wheel digest. The model card also lists upstream source datasets/components; their provenance and applicable dataset terms are not replaced by the aggregate MIT label.
- The [Ollama Mistral 7B page](https://ollama.com/library/mistral:7b) identifies the entry as Mistral 7B version 0.3, shows Apache-2.0, and displayed the short model identifier `6577803aa9a0` during this recheck. That is a point-in-time upstream registry observation for the page's `mistral:7b` entry; OCBrain's active bootstrap value is the unqualified `mistral` tag and does not store that identifier. It therefore must not be recorded as the resolved digest for OCBrain runtime sessions.
- The [Ollama Llama 3 page](https://ollama.com/library/llama3) identifies the Meta Llama 3 Community License, not Apache-2.0. The associated [license text](https://ollama.com/library/llama3/license) includes specific use, distribution, attribution, and acceptable-use terms. The fallback is not the configured default, but the code path exists; whether the licensed model is actually selected in a deployment must be observed and recorded rather than assumed.
- OpenAI's [Whisper repository](https://github.com/openai/whisper) states that code and model weights are released under MIT and links the [MIT license text](https://github.com/openai/whisper/blob/main/LICENSE). This does not identify the exact `base` checkpoint file used in a particular installation or prove that it was downloaded by the current build.

### Current Hugging Face repository heads and dataset metadata

The Hugging Face model-info API returned these default-branch commit IDs during this recheck:

| Repository | Current `main` commit | API `lastModified` | API license metadata |
|---|---|---|---|
| [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` | 2026-06-01T06:29:13Z | `apache-2.0` |
| [sentence-transformers/all-mpnet-base-v2](https://huggingface.co/sentence-transformers/all-mpnet-base-v2) | `e8c3b32edf5434bc2275fc9bab85f82640a19130` | 2025-08-19T10:14:25Z | `apache-2.0` |

API references: [MiniLM model metadata](https://huggingface.co/api/models/sentence-transformers/all-MiniLM-L6-v2) and [MPNet model metadata](https://huggingface.co/api/models/sentence-transformers/all-mpnet-base-v2). These are the upstream `main` commit IDs observed on 31 December 2026. They are **not** OCBrain runtime pins, are not proof that a deployment downloaded those revisions, and are not SHA-256 digests of individual weight files. OCBrain's Sentence Transformers calls omit `revision=`, so its loader continues to resolve the repository's current default revision when fetching a missing model.

The model-info API metadata also lists dataset identifiers for these repositories, including S2ORC, StackExchange XML, MS MARCO, GooAQ, Yahoo Answers Topics, CodeSearchNet, SearchQA, ELI5, SNLI, MultiNLI, WikiHow, Natural Questions, TriviaQA, SPECTER, and other embedding-data collections. The two model repositories expose dataset metadata but this review has **not** established the individual dataset versions, licenses, source terms, or the actual training-data composition used for the downloaded weights. A model card's Apache-2.0 label must not be treated as a grant of rights to each referenced training dataset.

### What is and is not proven

The current Git tree contains no bundled GGUF, Safetensors, PyTorch checkpoint, ONNX, or TFLite model-weight file. The `.bin` files beneath `modules/mock/knowledge.db` are Chroma/HNSW index artifacts, not identified foundation-model weights. This tree observation does not exclude user-provisioned models outside the repository.

The upstream license declarations above improve the reference register but do not close model provenance. The code does not pin immutable Hugging Face revisions for the two Sentence Transformers repositories; it does not pin the Ollama manifest selected by the unqualified `mistral` or fallback `llama3` tags; the Unsloth `mistral:7b` value has no resolved repository/path; and the Whisper `base` checkpoint is not recorded in an OCBrain manifest. No CI or native artifact report currently supplies the exact downloaded model files, SHA-256 digests, model cards/terms for the resolved revisions, or evidence of whether the model was user-provisioned versus bundled.

**Updated model-provenance disposition:** PARTIAL / OPEN. The configured model identifiers and several upstream license labels are now documented. The required release proof still needs a deployment/model manifest that records, for each model actually used: provider/loader, canonical source repository or registry, exact tag/revision, immutable manifest or file digest, license text and applicable terms/notices, resolved local artifact identity, and whether the artifact is user-provisioned or distributed with OCBrain. Until that evidence exists, no current model artifact is declared cleared by this review.



## 14. Fine-tuning model resolver and optional dependency audit — superseding current-head review, 1 January 2027

This section corrects the earlier snapshot in this document that described the old module-state value `mistral:7b` as the fine-tuning loader's model identifier and stated that Unsloth was absent from installation declarations. Those findings were accurate only for the earlier reviewed commit `112068c98d6e48dd10c27dcd389d2c89d90fcd67`; subsequent branch commits changed the implementation.

### 14.1 Current fine-tuning model selection

At the current implementation snapshot:

- `learning/finetuner.py` reads `repo_id` and `revision` from `config/models_manifest.toml` under `[finetuning.mistral_7b_bnb_4bit]`.
- It requires a full 40-character lowercase commit SHA and passes that value as `revision` to `FastLanguageModel.from_pretrained`. It no longer falls back to an unpinned repository name when the manifest is missing or invalid.
- `config/models_manifest.toml` pins `unsloth/mistral-7b-bnb-4bit` to revision `3c47be0aa392c058e26ede776ecd2d5416fa5d28`. The exact commit is visible in the upstream [Hugging Face model commit record](https://huggingface.co/unsloth/mistral-7b-bnb-4bit/commit/3c47be0aa392c058e26ede776ecd2d5416fa5d28), which identifies the commit as verified and the model card as Apache-2.0.
- The `base_model = "mistral:7b"` value in module state is an Ollama runtime identifier. It is not the Hugging Face repository input used by this fine-tuning code path.

The pinned repository commit identifies an immutable model-repository snapshot; it is not a recorded SHA-256 digest for each model file. No foundation-model weights are bundled in the OCBrain Git tree. The deployment still needs resolved-file hashes and a record of whether the checkpoint is user-provisioned or distributed with OCBrain before any model artifact is described as fully cleared.

### 14.2 Optional training dependency declarations

The earlier statement that the training installation paths did not declare Unsloth is superseded. The current `pyproject.toml` `training` extra and `setup.sh::step_training` both declare `unsloth>=2024.12`, alongside the training stack.

The Unsloth requirement is a lower-bound range, not an immutable package-version pin. The optional training extra is not part of the core runtime dependency set, and the core release workflow does not claim that a full GPU training stack has been built and exercised on every desktop platform. A platform-specific fine-tuning qualification remains separate from the desktop release-build checks.

### 14.3 Fine-tuner state persistence defect corrected

The previous fine-tuner attempted to increment the training-pair count using an undefined local variable named `state`. The current implementation reads the latest module state through `config.get_module_state(module_name)`, validates the existing nonnegative integer count, increments it after successful adapter/tokenizer saves, and records a timezone-aware UTC timestamp.

Regression coverage was added in `tests/test_finetuner.py` for successful state persistence, the immutable revision contract, and the disabled-training path. This source-level correction remains subject to the current-head CI result; it is not yet represented as a completed CI pass in this record.

### 14.4 Remaining fine-tuning evidence

1. Record the SHA-256 digests of the resolved model files actually downloaded by a deployment, and whether the checkpoint is user-provisioned or distributed.
2. Establish the provenance, version, and applicable rights for the training data independently of the base-model license.
3. Validate the optional training stack on the explicitly supported platform/hardware combinations before describing fine-tuning as verified.

**Updated disposition:** the invalid module-state-to-Hugging-Face mapping and missing Unsloth declaration findings are superseded by the current implementation. Model-file digests, training-data provenance, and platform-specific training qualification remain PARTIAL / OPEN.

## 15. Current release-scope and packaging corrections — 1 January 2027

### 15.1 Android / OCBrain Companion boundary

The current `.github/workflows/release.yml` and `.github/workflows/release-publish.yml` contain no Android, Termux, APK, or python-for-android build, validation, download, required-asset, or publication steps. The release asset validator and its regression coverage likewise exclude Android outputs from the OCBrain core release.

This supersedes earlier paragraphs in this record that describe the Termux archive as a core deliverable or the absence of an Android SBOM as a core-release blocker. Those paragraphs are retained as historical evidence of an earlier workflow state only. Android-facing functionality belongs to **OCBrain Companion**, a separate product/deliverable with its own implementation, validation, provenance, and release lifecycle. No Companion implementation or release is claimed by this PR.

### 15.2 Current platform NOTICE preservation

The platform workflows generate `dist/NOTICE.thirdparty` from the current runner's resolved license/NOTICE inventory. The packaging helper previously copied the tracked root `NOTICE.thirdparty` snapshot over that freshly generated report. The current helper instead preserves and stages the generated `dist/NOTICE.thirdparty` file, avoiding cross-environment replacement. The Windows NSIS installer now embeds and removes `NOTICE.thirdparty` alongside `LICENSE`, `NOTICE`, and its JSON inventory. Regression tests cover the platform-specific notice copy behavior and NSIS inclusion/removal.

The generated report is still a build-environment-derived dependency attribution artifact, not a license compatibility decision or complete file-level inventory of all native/PyInstaller components. Unknown or incompatible license records and non-Python/native payload provenance remain subject to independent review.

**Disposition:** source corrections and regression coverage are present on this branch. Current-head CI and native package outputs must complete and be inspected before these implementation changes are marked verified.


### 15.3 Third-party NOTICE coverage in Linux native packages

A follow-up package-content comparison found that the generated `NOTICE.thirdparty` was staged in Debian and macOS packages and embedded by the Windows NSIS installer, but the RPM and Arch package recipes included only the JSON license inventory. The current branch now closes that file-level packaging mismatch:

- The RPM spec declares the generated report as `Source5`, installs it at `/usr/share/doc/ocbrain/NOTICE.thirdparty`, and lists it in `%files`. The RPM builder and upgrade-fixture builder stage the exact generated file.
- The Arch PKGBUILD includes the generated file as a SHA-256-verified source and installs it at `/usr/share/doc/ocbrain/NOTICE.thirdparty`.
- The Arch lifecycle script stages the notice fixture and checks it is present after install and absent after removal. The Debian/RPM lifecycle verifier checks the same install/removal behavior.
- The Linux artifact workflow uploads `NOTICE.thirdparty`; the protected publisher requires it during preflight and includes it as a release asset. Regression tests cover its required-asset handling and RPM/Arch recipe contents.

The report still describes the resolved Python build environment; it is not a complete file-level native-component inventory or license-compatibility determination. These new source and test changes are not yet validated by the current-head CI or native package build. The previous successful platform checks predate these commits and do not verify this correction.


### 15.4 Immutable embedding resolution across Chroma and semantic similarity paths

The earlier model-provenance review recorded the Sentence Transformers model aliases and upstream repository revisions, but the runtime audit found that the implementation did not consistently enforce those pins:

- `modules/embedding_fn.py` previously retried a failed revision-aware Chroma load without `revision=`, which could silently resolve the current mutable upstream default.
- `core/learning/similarity.py` independently loaded `all-MiniLM-L6-v2` by short alias, without using the manifest revision. This helper is used by memory deduplication, the learning gate, and classifier V3; it is not a dead path.

The current branch adds `core/model_manifest.py` as the shared manifest resolver. It accepts a model reference only when both `repo_id` and a full 40-character lowercase commit SHA are present. Both embedding paths now use the exact manifest revision:

- Chroma's `SentenceTransformerEmbeddingFunction` receives `model_name` and `revision`; a load failure does not retry without the revision and instead selects the deterministic local hash-embedding fallback.
- Semantic similarity uses `SentenceTransformer(repo_id, revision=...)`; missing/invalid pins or load failures make semantic similarity unavailable rather than selecting an unpinned model. Classifier V3 already has a legacy keyword-classifier fallback when its embedding model is unavailable; similarity callers return the established zero score when no model is loaded.

The checked-in ChromaDB runtime pin is 0.5.3. Its `SentenceTransformerEmbeddingFunction` constructor accepts additional keyword arguments and forwards them to the underlying `SentenceTransformer`, so the revision argument is supported by the pinned Chroma implementation inspected for this change.

New tests in `tests/test_model_manifest_resolution.py` cover valid immutable references, rejection of branch aliases, missing/malformed manifests, revision propagation in both loaders, and the rule that a failed pinned load is never retried unpinned.

**Remaining boundary:** a repository commit pin identifies the upstream model repository snapshot; it is not a SHA-256 digest for each downloaded weight/config file. Actual deployed artifact hashes, provider resolution records, the exact Whisper/spaCy runtime artifacts, training-data provenance, and applicable dataset terms remain open. This implementation correction is source-level and regression-tested, but current-head CI and native-release verification remain pending.


### 15.5 Dimension-preserving deterministic embedding fallback

The manifest maps MiniLM to 384 dimensions and MPNet to 768. The deterministic fallback now preserves the corresponding configured dimensionality: the `knowledge` module uses a 768-dimensional fallback; the other mapped modules use 384. This avoids a dimension mismatch between the model contract and the deterministic fallback for newly created collections. A regression test asserts the knowledge/MPNet fallback dimension.

This does not perform an automatic migration of any existing Chroma collection that may have been created by an older version using the former generic 384-dimensional fallback. Existing collection dimensions must be considered during upgrade/migration testing; the source change alone is not evidence that legacy vector stores have been converted.


### 15.6 Removal of tracked generated notice snapshots

The tracked root-level `NOTICE.generated` and `NOTICE.thirdparty` files were static snapshots of a particular Python environment's dependency report. They were not inputs to the current release workflow, which generates `dist/NOTICE.thirdparty` separately on each platform from that platform's resolved inventory. Both root snapshots have been removed to prevent a stale environment report from being mistaken for authoritative current provenance. The human-authored project `NOTICE` remains. Platform-generated notices continue to be required sidecars and are staged into their corresponding native installers; the Linux-generated sidecar is also a required core release asset.

The regression fixture still creates a deliberately stale root snapshot in a temporary test tree and asserts that the platform-generated `dist/NOTICE.thirdparty` wins. No runtime or release code reads the removed root snapshots.


### 15.7 Manifest pin enforcement in the in-memory memory backend

A repository-wide search found a third SentenceTransformer constructor in `core/memory/backends/memory_vector.py`. This backend is instantiated by default in `UnifiedMemory`, so it is a runtime path rather than an unused utility.

The current branch resolves the supplied model name only against the two manifest-listed embedding entries, `embeddings.minilm_l6_v2` and `embeddings.mpnet_base_v2`, through `core/model_manifest.py`. It passes the matching immutable revision to `SentenceTransformer`. The constructor retains compatibility with the established MiniLM and MPNet short names and canonical repository IDs, but rejects arbitrary custom model names that have no corresponding manifest pin. If the pin is absent or the pinned model cannot load, the backend remains in its existing BM25-only mode; it does not retry with a mutable alias.

Regression tests in `tests/test_model_manifest_resolution.py` cover the MiniLM revision argument, MPNet manifest selection, BM25-only behavior without a pin, and refusal to load an unmanifested custom model. This extends the manifest enforcement to all three identified SentenceTransformer loading paths: Chroma module embeddings, semantic similarity/classifier V3, and UnifiedMemory's in-memory vector backend.

The optional Whisper and spaCy model paths and mutable Ollama runtime tags remain separate provenance obligations; this change does not claim those artifacts are pinned or rights-cleared.


The added model-manifest regression file contains 12 focused tests and passed 12/12 in an isolated local harness using test doubles for ChromaDB and SentenceTransformer. This verifies the fail-closed resolver and loader call contracts only; it is not the repository's full test suite and does not replace the pending GitHub Actions validation on the current branch head.


### 15.8 spaCy model wheel pin and dependency compatibility

The optional spaCy model installer previously tried `python -m spacy download en_core_web_sm`, which delegated resolution to the current compatibility resolver, then used a versioned wheel URL without a checksum as a fallback. The current branch instead installs the exact `en_core_web_sm 3.7.1` wheel from its versioned upstream release URL with pip's SHA-256 URL-fragment verification:

- Wheel URL: `https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.7.1/en_core_web_sm-3.7.1-py3-none-any.whl`
- SHA-256: `86cc141f63942d4b2c5fcee06630fd6f904788d2f0ab005cce45aadb8fb73889`
- Model compatibility metadata: spaCy `>=3.7.2,<3.8.0`; model card/license label: MIT.

The wheel URL and SHA-256 are recorded in `config/models_manifest.toml`. `setup.sh` no longer runs the mutable `spacy download` command; it installs the versioned wheel with the recorded hash and recognizes only the expected installed model version. `pyproject.toml`, `requirements.txt`, and the setup script's direct spaCy installation now consistently require `spacy>=3.7.2,<3.8.0`, matching the model package's declared compatibility range. `tests/test_spacy_model_pin.py` verifies the manifest URL/hash, setup command, and dependency declarations.

**Superseded, 2 January 2027.** The pin is now `en_core_web_sm` 3.8.0 (wheel SHA-256 `1932429db727d4bff3deed6b34cfc05df17794f4a52eeb26cf8928f7c1a0fb85`, computed from the downloaded release asset; its metadata declares MIT and spaCy `>=3.8.0,<3.9.0`). spaCy 3.7 has no wheels for Python 3.13 or later and failed to build there.

The SHA-256 is corroborated by the upstream model-release checksum listing and independent lock-file records; GitHub's release asset API did not return its own digest field during this review. The setup-time pip hash check is the enforcement point for the bytes actually downloaded. This source/test correction has not yet been confirmed by the current-head GitHub CI run; no claim is made that the model was successfully downloaded or installed in a real deployment during this review.


### 15.9 Whisper base checkpoint mapping and checksum enforcement

The optional voice path previously called `whisper.load_model("base")` directly, while the model manifest described the mutable Whisper repository branch rather than the actual runtime checkpoint. The upstream Whisper package maps the `base` name to a fixed Azure-hosted checkpoint URL whose parent path contains the model SHA-256. Its loader extracts that digest from the URL and verifies the bytes after download and when reusing a cached checkpoint.

The current branch records the exact model name, asset URL, and SHA-256 in `config/models_manifest.toml`. `core/model_manifest.py::resolve_model_asset` validates the digest format, confirms that the URL path encodes that digest, and requires the installed package's `_MODELS["base"]` mapping to match the manifest URL exactly. `interface/voice.py` performs this check before invoking `whisper.load_model`; a missing or changed package mapping raises into the existing optional-voice failure path rather than loading a different checkpoint.

Regression tests cover valid URL/digest resolution, mismatched package mapping, malformed digest location, and the voice-loader fail-closed behavior. This closes the mutable model-name mapping for the currently declared Whisper `base` checkpoint, subject to the pinned/observed upstream package loader continuing to enforce its URL-derived checksum. The installed Whisper package version remains a version range, and actual user deployment cache contents were not inspected in this review.


### 15.10 Generated third-party notice lifecycle coverage across desktop installers

The per-platform generated `NOTICE.thirdparty` is now verified in the desktop package paths, not merely staged at source level:

- **Debian/RPM/Arch:** package recipes include the Linux-generated notice. The Linux lifecycle verifiers check installation and removal; RPM and Arch upgrade fixtures carry the exact generated sidecar.
- **Windows NSIS:** the installer embeds and removes `NOTICE.thirdparty`. The Windows lifecycle verifier requires it after install and after in-place upgrade, and compares its SHA-256 with the generated Windows build report at both stages.
- **macOS PKG/Homebrew Cask:** the PKG staging copies the generated macOS notice into the application-support docs directory. The macOS lifecycle verifier requires a nonempty file and compares its bytes by SHA-256 with the exact generated report after install and upgrade; the Cask cleanup removes the containing docs directory on uninstall.
- **Release asset:** the Linux-generated sidecar is required by protected-publisher preflight and included as a core release asset.

Regression tests were extended for macOS staging and the live Windows lifecycle script. The native lifecycle checks remain CI-run proof obligations; the current head's Release Build is queued, so this update does not claim that all platform scripts passed on the final head.


### 15.11 AI-generated banner notice qualification

The root `NOTICE` now describes `assets/ocbrain-banner.png` as an AI-generated project asset without asserting that the image is independently copyrightable or that provider/third-party rights are displaced. This reconciles the banner-specific attribution with the general AI-assisted-content limitation in the same notice and the IP/provenance policy. The owner's statement about the generation method remains a declarant statement; the exact generation session and provider terms are not independently authenticated by this review.


### 15.12 Generated third-party NOTICE is mandatory at package-build entry points

The generated `NOTICE.thirdparty` is now a fail-closed input to every native package builder: Debian, RPM, Arch PKGBUILD, Windows NSIS, and macOS PKG. A shared `require_generated_third_party_notice(platform)` helper rejects a missing or empty report before package generation. The current platform's report is copied from `dist/` into each package; no tracked root snapshot is used. Regression coverage verifies that the helper rejects both missing and empty files.

This protects local/manual invocations as well as the official release workflow: package generation cannot silently succeed with an omitted third-party attribution sidecar. Actual per-platform report contents and license compatibility remain subject to the existing inventory/provenance review; presence is not a legal clearance.


### 15.13 Removal of unreferenced root license-report snapshot

The tracked root `license-report.json` was a 41-record snapshot of one Python environment (blob `459631cb63645cdd25a675ff8a303219801e961f`). It had no platform/build metadata, included test-environment packages, and was not consumed by the release workflows or referenced by application code. It has been removed so it cannot be mistaken for an authoritative release inventory or complete native SBOM.

The release workflow continues to generate per-platform CycloneDX SBOMs, `pip-licenses` JSON inventories, and `pip freeze` evidence from each actual build environment and requires those reports as release artifacts. Those reports remain bounded to their respective build environments; they are not proof of complete file-level native payload coverage or license compatibility.


### 15.14 Narrowed AI-assisted compilation rights wording

The root `NOTICE` now states that the project owner claims rights only in protectable original human-authored contributions and any protectable selection or arrangement of the compilation. It expressly avoids claiming exclusive copyright in all AI-assisted or generated output. This is a rights-scope qualification, not an independent determination of copyrightability or ownership; provider terms and the provenance of particular generated material remain relevant.

### 15.15 Android / OCBrain Companion scope reconciliation in the IP policy

The IP/provenance policy now has a dated addendum explicitly superseding its older Android/Termux inventory paragraphs for current OCBrain core-release scope. Android-facing functionality belongs to OCBrain Companion, a separate deliverable with its own implementation, target dependency graph, SBOM/license review, and release lifecycle. The addendum preserves earlier statements as historical evidence and does not claim Companion has been implemented or released.


### 15.16 Arch package NOTICE path: pacman NoExtract compatibility

The first native Linux Release Build completed Debian and RPM install/upgrade/removal successfully, and the Arch package itself contained `NOTICE.thirdparty`. Its Arch lifecycle verifier then found that the hosted Arch image's system `pacman.conf` includes `NoExtract = usr/share/doc/*`. Because the generated notice was installed at `/usr/share/doc/ocbrain/NOTICE.thirdparty`, pacman correctly left it unextracted even though the package archive contained it.

The current branch moves the Arch-generated notice to `/usr/share/licenses/ocbrain/NOTICE.thirdparty`, alongside the package's LICENSE, project NOTICE, and machine-readable inventory. The Arch lifecycle verifier now checks that path after install and in-place upgrade and verifies it is absent after removal. This avoids modifying the runner's global pacman policy and keeps the notice in the license directory. Debian/RPM continue to use their documentation directory paths, and Windows/macOS keep their platform-specific staging locations.

The exact failure was observed in Release Build run `53191915902` at head `d40263875290c7fa31f513c6ec60795d934d6d08`: Debian and RPM lifecycle passed; the Arch verifier failed only because the host's documented `NoExtract` rule skipped `/usr/share/doc`. The package archive listing showed the notice present before pacman installation. The relocation and assertions are source-level corrections; a new exact-head native Release Build must still prove the corrected Arch install/upgrade/removal sequence.


### 15.17 Legacy context database is retained for migration but excluded from source/distribution archives

The tracked `data/context.sqlite` is a legacy runtime-state file, not a curated test fixture. The active application now resolves its context database under `DATA_DIR`, and the legacy migration code recognizes the old `data/context.sqlite` location when importing state from an earlier source-checkout layout. The file's contents were not inspected or altered during this review.

A non-destructive archive boundary is now enforced:

- `.gitattributes` marks `data/context.sqlite` and its SQLite WAL, SHM, and journal sidecars as `export-ignore`, keeping them out of Git-generated source archives while preserving the tracked file in repository history for migration.
- `scripts/verify_python_distributions.py` rejects `.sqlite-wal`, `.sqlite-shm`, and `.sqlite-journal` alongside its existing database/runtime artifact exclusions.
- `tests/test_source_archive_hygiene.py` checks Git's effective `export-ignore` attribute, confirms the source archive omits the legacy database path, and verifies all four database/sidecar names are rejected by the Python distribution archive validator.
- `.gitignore` also ignores the SQLite journal sidecar so a local runtime does not accidentally introduce it as a new tracked file.

The tracked Chroma `knowledge.db` trees in `modules/mock`, `modules/empty_test`, and `modules/system_ctrl` are preserved as established test fixtures; historical project records document tests relying on those fixtures. The owner-supplied evidence ZIP under `docs/studies/evidence/` is also left unchanged pending any separate owner decision about its retention/redistribution. No database or evidence archive contents were opened or deleted here.

This closes the source/distribution packaging path for the legacy context DB without making a destructive repository-history or user-state decision. The new Git-archive and sidecar checks still require current-head CI validation.


### 15.18 Copyright-holder name spelling requires owner confirmation

**Resolved, 2 January 2027.** The repository owner confirmed that `Mounsif` is their name. `NOTICE` already used it, following commit `12e20c2` (31 December 2026, "Fix copyright name in NOTICE file"). The copyright attributions, package author and maintainer fields, and the owner declarations in the legal records, which had spelled it `Moncif`, now use the same spelling; the content of those declarations is unchanged. Earlier engineering records keep the spelling they were written with. The precise copyright-name spelling in the root notice requires confirmation by the rights-holder before the final legal attribution is frozen or a stable release is authorized. The GitHub account and email identifiers provide attribution context but do not independently establish the preferred legal spelling.


### 15.19 Android / Companion separation is guarded by a core-release regression test

A complete static sweep of the active CI, Release Build, Protected Release Publisher, installation entry points, native package builders, third-party notice generators, release-asset validators, and native package lifecycle verifiers found no Android, Termux, APK, python-for-android/p4a, or F-Droid build/publication references. An unrelated occurrence of the word `android` in a live-check vocabulary fixture is not a build or release path.

The new `tests/test_core_release_scope.py` makes that boundary executable: it scans the named core workflows and package/release scripts and fails if those Android-specific release terms reappear. It intentionally does not scan historical research/debt records, where superseded findings are retained with dated Companion addenda, or constrain a future separate Companion repository/workstream.


### 15.20 Hugging Face model-license references are revision-pinned

The model manifest's four Hugging Face repository entries (MiniLM, MPNet, Unsloth Mistral 7B 4-bit, and Mistral 7B v0.1) already recorded immutable 40-character repository revisions, but their `license_url` fields pointed to each repository's mutable `main` branch. Those links now use the same exact commit SHA recorded in the corresponding `revision` field. A regression test asserted that each license URL was `https://huggingface.co/{repo_id}/blob/{revision}/LICENSE`.

**Correction, 2 January 2027.** Two defects in the paragraph above were found and fixed. None of the four repositories contains a `LICENSE` file, so all four links were broken; each repository declares Apache-2.0 in its model card, and the links now point to `README.md` at the recorded revision (the test asserts that form). The revision recorded for `mistralai/Mistral-7B-v0.1` (`26bca36bde8333b5d7f72e9ed20ffda6d063f3f4`) did not exist; it is replaced by `26bca36bde8333b5d7f72e9ed20ccda6a618af24`, whose `README.md` resolves on Hugging Face. No code loads that entry. The other three revisions resolve.

Separately, wheel installations did not contain the manifest, so every pin failed to resolve there and semantic embeddings, voice loading and fine-tuning were unavailable. The wheel now ships an identical copy at `core/defaults/models_manifest.toml`, and the distribution verifier resolves the pins from the installed wheel.

This improves the reproducibility of the declared license-source reference; it does not independently certify the licensor's authority, completeness of the license file, model training-data rights, or the file-level hashes of the downloaded weights. The Ollama runtime tags remain separately documented as mutable.


### 15.21 Model-manifest regression count and local-evidence boundary

The earlier isolated local harness result of 12/12 applied to an earlier version of `tests/test_model_manifest_resolution.py`. Subsequent source changes added three Whisper checkpoint-mapping tests and one pinned-license-URL test. The current file therefore contains 16 tests. No 16/16 isolated local run is claimed; the exact-head GitHub CI matrix is the authoritative validation for the current 16-test file. The historical 12/12 result remains accurately scoped to the earlier test set and must not be represented as coverage of the current file.
