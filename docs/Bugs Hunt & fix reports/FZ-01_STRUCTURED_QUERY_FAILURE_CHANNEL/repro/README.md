# FZ-01 reproduction scripts

Read-only experiments behind the FZ-01 Evidence Record (E-1 to E-12). Nothing here modifies the repository: run them against a **scratch clone** at the pinned baseline.

## Setup
```
git clone https://github.com/1h0lde4/ocbrain-v4.1.git ocbrain-baseline
cd ocbrain-baseline && git checkout --detach e08f77e8f138f50d265a74ed4cc0157ad4cc2102
python3 -m venv ../venv && . ../venv/bin/activate
pip install aiofiles aiohttp beautifulsoup4 click datasketch fastapi feedparser httpx "pydantic>=2.7" pytest pytest-asyncio PyYAML requests rich scipy tomli tomli-w "uvicorn[standard]" numpy
export OCBRAIN_REPO="$PWD"          # the scratch clone
```
Run each script from the clone root, e.g. `python /path/to/e01_baseline_defect.py`. Filter noise with `2>&1 | grep -v '^{"trace_id'`. The tests dir of the clone supplies the harness (`_build_runtime_stack`). `e03` needs `OCBRAIN_API_AUTH=disabled` for its TestClient probe. Running tests modifies `data/context.sqlite` in the clone (DEBT-012); that is expected in a scratch clone.

| Script | Evidence | What it shows |
|---|---|---|
| e01_baseline_defect.py | E-1 | failing K4.2 adapter: `success=True`, empty answer, `query_completed outcome=success` |
| e02_e04_e05_side_effects_early_returns_streaming.py | E-2, E-4, E-5 | side effects after failure; WorkflowRuntime early returns; multi-module streaming misreporting |
| e03_memory_overwrite_and_testclient.py | E-3 | failed run overwrites the earlier good L1 entry; real TestClient response |
| e06_evidence_handler_option_f.py | E-6 | request-scoped EventStream handler (Option F only; not adopted) |
| e07_raw_error_sentinel.py | E-7 | raw-error sentinel: baseline live queue clean; graph `failure_message` leaks |
| e08_root_terminal_append_failure.py | E-8 | root terminal append failure: root terminal in memory, no persisted event |
| e09_live_queue_inventory.py | E-9 | event types and keys the live queue receives at the baseline |
| e10_model_check_option_f_rules.py | E-10 | model check of the Option F rules (no repository needed; Option F not adopted) |
| e12_model_check_option_s_helper.py | E-12 | finite-state model of the adopted Option S specification (needs the clone for ExecutionStatus) |

**E-11 (drift gate):** in the scratch clone create an untracked `core/query_result.py` containing a `QueryOutcome` enum and a frozen `QueryResult` dataclass, run `python scripts/check_drift.py` (expect exit 0), then delete the file.

Experiments E-6 and E-10 concern Option F, which the owner did not adopt (RT-i = Option S); they remain as history.
