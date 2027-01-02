# Changelog

## [Unreleased]

### 1.0.0 Pre-Alpha: Apache 2.0 licensing, version reset and packaging (PR #163)

This is a new 1.0.0 line, separate from the "[1.0.0] — initial release" entry at the bottom of this file.

- **License:** original project materials move from AGPL-3.0 to Apache 2.0. See `LICENSE`, `NOTICE` and
  `docs/legal/`.
- **The version number goes down, from 2.1.1 to 1.0.0.** The update check and package managers treat 1.0.0 as
  older than 2.1.1, so they will not offer it. Reinstall explicitly.
- **The `v1.0.0` Git tag was moved** to the Apache line; see the license history record, section 3.2.
- **In-app updates work only in source checkouts.** Wheel users upgrade with pip; packaged installs reinstall.
- **Packaged installs keep writable state in a per-user directory** and migrate older state on first start.
  `OCBRAIN_STATE_DIR` overrides the state location and must be an absolute path.
- **Hugging Face, spaCy and Whisper models are pinned** to exact revisions or checksums; Ollama models still
  use mutable tags. If a pin cannot be loaded, the feature degrades or turns off instead of downloading an
  unpinned copy.
- **Shipped modules are synchronised at startup** in packaged installs; see "Packaged installs" in `README.md`.
- **spaCy moves to 3.8** with `en_core_web_sm` 3.8.0, because 3.7 cannot be installed on Python 3.13+.
- **State is no longer relative to the launch directory.** A source checkout reads `.data` in the checkout. If you
  used to start OCBrain from another directory, startup warns you; set `OCBRAIN_STATE_DIR` to that `.data`.

### Security: API token handling (DEBT-025). **Action may be required when you upgrade**

- **The token file must be private.** On Linux/macOS any group or other permission bit on the file refuses it; on
  Windows, access by anyone other than you, SYSTEM, Administrators or OWNER RIGHTS does. The file is never
  "repaired" for you: the server does not serve requests (503), and the launcher stops at start, with a message
  naming the cause.
- **A token that was ever seen exposed stays refused** until it is replaced, even after you fix the permissions and
  restart. Its SHA-256 fingerprint (never the token) is kept next to the token file in `<token file>.revoked`.
- **Recover with `ocbrain token --rotate`.** Clients need the new token.
- **Rotate once if your token may have been readable before upgrading** (for example a hand-made `0644` file or a
  shared Windows folder). Exposures that happened before this change were not recorded.
- **Containers and secret mounts:** mount the token `0400`. A mount with a group or other permission bit is refused.
- A running server notices a permission change: on the next request on Linux/macOS, and on the first request after a
  30-second interval on Windows.

## [4.2.0] — 2026-08 — K4.2 Cognitive Front-End Complete

All 9 K4.2 implementation packets verified complete. Tag: `v4.2.0-k4.2-cognitive-frontend`.

### Packets 01–03 — Intent, Goal Formation, Planner Contracts
- **Intent / IntentHypothesis** — multi-hypothesis inference, input normalization (`core/cognitive/intent.py`)
- **Goal / interpret_request()** — goal formation, compound-request splitting
- **Constraint / PlannerRequest / PlannerResult** — constraint extraction, contradiction detection (`core/cognitive/planner.py`)

### Packets 02, 03 — Capability Discovery, Planner Completion
- **discover_capabilities()** — description-overlap capability ranking
- **ExecutionPlan / PlanStep / plan()** — decomposition, sequencing, impasse detection, the second public entrypoint

### Packet 06 — Plan Compilation
- **compile()** — the third public entrypoint; the single seam from reasoning to execution
- **CompilationResult** — governed `ExecutionPlan` → `WorkflowDefinition` translation, `plan_compile` governance gate

### Packet 04 — Shared ValidationGate + Learning Wiring
- **validation_gate() / LearningRecord / CognitiveDecision** — governed learning-candidate evaluation (`core/cognitive/learning.py`)

### Packet 05 — User Cognitive Model
- **assemble_user_cognitive_model()** — read-only projection over existing memory (`core/cognitive/user_model.py`)

### Packet 07 — Reflection + Evaluation Workers
- **EvaluatorWorker / EvaluationRecord** — objective, deterministic post-execution measurement (`core/workers/evaluator.py`)
- **ReflectionWorker** — deterministic hypothesis detection, candidate `KnowledgeEntry` writes (`core/workers/reflection.py`)

### Packet 08 — Supervisor Worker
- **SupervisorWorker** — reacts to compilation-gate outcomes and retries failed worker invocations via the existing `ExecutionRuntime.invoke()`; introduces no governance authority of its own (`core/workers/supervisor.py`)

### Packet 09 — Integration: Full Cognitive Pipeline
- End-to-end test suite proving `interpret() → plan() → compile()` works correctly together with real objects
- Found and fixed one pre-existing defect from Packet 03: `plan()` wasn't forwarding `event_stream` to `_extract_constraints()`
- All 9 K4 §16 Runtime Invariants individually verified

### Documentation
- `IMPLEMENTATION_TRACKER.md`, `CURRENT_STATE.md`, `IMPLEMENTATION_ROADMAP.md` — synchronized, all 9 packets marked complete
- 9 per-packet completion reports plus this baseline in `docs/architecture/`
- `main.py` runtime wiring intentionally deferred — not part of this release

---

## [4.1.1] — 2026-07 — K2 Implementation Complete

Documentation synchronization release. All K2 sub-phases verified complete.

### K2.1 — Execution Runtime
- **ExecutionRuntime** — worker invocation, ExecutionContext lifecycle, failure containment
- **ExecutionContext** — canonical execution parameter object (replaces WorkerContext, ADR-001)
- **CancellationToken** — cooperative cancellation
- **WorkingMemory** — L0 per-execution scratch space
- **WorkerRegistry** — worker type index
- **PlannerWorker** — canonical workflow entry worker

### K2.2 — Workflow Runtime
- **WorkflowRuntime** — DAG-based multi-worker orchestration with retry and lifecycle events
- **WorkflowDefinition / Node / Edge** — workflow graph model
- **Retrieval cutover** — ContextAssemblyEngine → GraphRAGPipeline → RetrievalContextBuilder production-wired
- **RetrievalFusionEngine** — converted to compatibility façade over GraphRAGPipeline

### K2.3 — Capability Runtime
- **CapabilityRegistry** — metadata-only capability index (does not execute)
- **AdapterRuntime** — capability execution with adapter selection, health-based ranking, fallback
- **Adapter Protocol** — structural typing (Protocol, not ABC)
- **ModelRouterAdapter** — wraps existing ModelRouter (extension over modification)
- **OllamaAdapter** — direct Ollama API adapter
- **OpenAICompatAdapter** — OpenAI-compatible API adapter

### K2.4 — Governance Completion
- **OrchestrationGovernor** — worker type execution authorization
- **AgentGovernor** — per-call resource ceiling and delegation permission matrix
- **ConversationGuardrails** — session-level content policy
- **MemoryGovernor** — reconciled with Governor base class, registered in GovernanceKernel
- Total: 7 governors registered and active

### Documentation
- **CURRENT_STATE.md** — authoritative implementation status
- **IMPLEMENTATION_ROADMAP.md** — living roadmap
- **KNOWN_ISSUES.md** — technical debt register
- **PROJECT_INDEX.md** — repository map
- Architecture Decision Records organized into `docs/architecture/decisions/`
- All documents synchronized with implementation status

---

## [4.1.0] — 2026-07-10 — Kernel Architecture v1.0

Architecture freeze release. All kernel contracts are locked. The project transitions
from Architecture Era to Implementation Era.

### Kernel Constitution
- **Kernel Constitution v1.0** — 9 laws, 9 invariants governing all system behaviour
- Constitution rationale document and pressure test record
- Constitutional enforcement integrated into GovernanceKernel at runtime

### Architecture Specification
- **KERNEL_ARCHITECTURE_v1.0.md** — consolidated engineering specification (frozen)
- **8 Architecture Decision Records (ADRs)** — rationale for all major design choices
- **Canonical vocabulary** — 37 defined terms for cross-document consistency
- **Frozen public contracts** for all K2 services (ExecutionRuntime, WorkflowRuntime, CapabilityRegistry)

### Governance
- **GovernanceKernel** — runtime governance enforcement engine
- **RecursionGovernor** — prevents unbounded recursive worker invocations
- **BudgetGovernor** — enforces token and resource budget limits per execution
- **EvolutionGovernor** — controls worker self-modification within constitutional bounds
- Governor interface defined for future ConcurrencyGovernor, QualityGovernor+

### Event System
- **EventStream** — immutable, append-only event log on SQLite WAL
- Pub/sub event dispatch with topic-based subscriptions
- Full replay capability from any checkpoint
- Checkpoint creation and restoration

### Memory
- **UnifiedMemory** — L0 (working) through L4 (archival) tier model
- Graph backend integration for relationship-aware memory storage
- Governed memory lifecycle (no silent discard)

### Cognitive Workers
- **AbstractCognitiveWorker** — template method pattern for governed worker execution
- **MemoryCuratorWorker** — first worker subclass (implemented, not yet wired to production)

### Retrieval
- **RetrievalContextBuilder** — assembles retrieval context from multiple sources
- **GraphRAGPipeline** — graph-augmented retrieval pipeline (built, tested, not yet wired)
- **GraphIndexer** — indexes content into graph structure
- **GraphEngine** — query engine over graph-indexed knowledge
- **SQLiteGraphBackend** — local graph storage on SQLite

### Resource Model
- Protocol-based resource abstraction
- **KnowledgeEntry** as canonical Resource type
- Uniform interface for all kernel-managed data

### Repository
- Documentation restructured for architecture-first navigation
- Repository cleanup and consolidation report
- Session reports for architecture hardening (Sessions 4, 4B, 4C)

---

## [2.1.0] — 2025

### Performance — response speed

- **Ollama token streaming** — all model calls now stream tokens via `stream=true`.
  Users see the first token in ~300ms instead of waiting 3–8s for the full response.
  Single-module queries stream directly from Ollama → SSE → client with zero buffering.
- **Classifier fast-path** — keyword confidence ≥ 0.75 skips the LLM classifier entirely.
  ~80% of queries never touch Ollama for routing. Saves 1–3s on obvious queries.
- **Smart merger** — 1-module queries pass through instantly. 2-module queries use
  a template join (~0ms). LLM weave only fires for 3+ conflicting module responses.
  Eliminates an entire Ollama round-trip for the majority of multi-module queries.
- **KB retrieval LRU cache** — `retrieve()` caches last 128 results (5 min TTL).
  Repeat/near-identical queries in the same session skip ChromaDB entirely (~180ms saved).
- **Web search parallel fetch** — URLs fetched with `asyncio.gather()` instead of
  sequentially. 3 URLs in parallel cuts web_search module latency ~60% (~1–2s saved).
- **SQLite WAL mode** — `PRAGMA journal_mode=WAL` on context DB. 3–5× faster reads.
  Prompt cache: `format_for_prompt()` returns a cached string until next turn is saved.
- **Async file I/O** — `aiofiles` replaces synchronous `read_text()` in `api.py`.
  Static file serving no longer blocks the event loop.
- **Ollama model pre-warm** — at startup, all module models receive a silent 1-token
  prompt in parallel. First real query is instant — no cold-load penalty (1–3s saved).

### Summary
| Scenario | Before V2.1 | After V2.1 |
|---|---|---|
| First perceived token | 3–8s | ~300ms |
| Simple query, cached | ~4s | ~500ms |
| Simple query, cold | ~4s | ~1.5s |
| Multi-module (2) | ~8–14s | ~2.5s |
| Web search | ~12–18s | ~3.5s |

## [2.0.0] — 2025

### New features
- **Brain API v2** (`/brain/v2/*`) — versioned, stable API contract with OpenAPI docs
- **Event bus** (`core/event_bus.py`) — pub/sub system for real-time brain events
- **Streaming responses** (`/query` with `stream: true`, `/events` SSE)
- **Knowledge distillation** (`learning/distiller.py`) — use teacher LLMs to generate synthetic training data on specific topics
- **Gap detection** (`learning/gap_detector.py`) — automatically detects knowledge weaknesses and queues targeted distillation
- **Brain versioning** (`core/brain_version.py`) — separate version tracking for brain state vs app code
- **Schema migrations** (`core/migrator.py`) — safe, automatic schema upgrades on every startup
- **Brain export/import** (`core/brain_export.py`) — portable `.ocbrain` bundles for sharing trained modules
- **Distillation + gap detection scheduler loops** — runs every 12h and 6h respectively
- **pip installable from GitHub** — `pip install git+https://github.com/1h0lde4/OCBrain.git`
- **apt repo on GitHub Pages** — `sudo apt install ocbrain` after adding repo
- **winget + brew + AUR** — native package manager support on all platforms

### Improvements
- `main.py` — migration check runs before anything else starts
- `scheduler.py` — adds distillation and gap detection loops
- `interface/api.py` — adds Brain API v2 router, SSE event stream, distill/export/import endpoints
- `install.sh` — unified installer with graceful pip fallback on all platforms
- `pyproject.toml` — GitHub URLs, dynamic version from version.txt, all extras defined
- `README.md` — full installation docs, API reference, module maturity model

### Bug fixes (from V1 review)
- `evaluator.py` — was calling `asyncio.run()` inside an async context (deadlock risk)
- `model_router.py` — privacy guard was imported inside method on every call
- `finetuner.py` — `__import__("datetime")` hack replaced with proper import
- `context.py` — dataclass with mutable defaults replaced with plain class

## [1.0.0] — initial release
- Core orchestrator (parser, classifier, decomposer, dispatcher, merger)
- 4 expert modules (coding, web_search, knowledge, system_ctrl)
- Custom module system with factory + registry
- LoRA fine-tuning pipeline (Unsloth/QLoRA)
- Web crawler + ChromaDB knowledge store
- Cross-platform packaging (deb, rpm, arch, exe, pkg)
- System tray, voice input, CLI
