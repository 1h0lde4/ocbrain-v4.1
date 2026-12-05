# C-b v2.5 design-validation prototypes (scratch, OUTSIDE the repository)

Evidence class: ALGORITHM only. `toy_v25.py` is an isolated re-implementation of the v2.5 lifecycle algorithm; it is NOT the production
`GraphExecutionWatchdog`, and nothing here is production or integration evidence.

- toy_v25.py          the algorithm (state machine, `_advance`, transactional `_request_stop`, two-stage finalizer, Model A/B clock contract)
- validate_v25.py     33 scenarios (T-B1..T-B46 analogues, fault injection, v2.4 defect reproductions) + state-table invariant checker
- experiments_v25.py  Model A vs B clock matrix, randomized invariant fuzz (120 scenarios), event-loop liveness, retention/GC
- coalesce_probe.py   F-14: two task.cancel() calls in one loop turn deliver ONE CancelledError
- shutdown_probe.py / run_shutdown.py   F-06: asyncio.run()/Runner shutdown with an abandoned cancel-suppressing child (subprocess, hard timeout)

Run (stdlib only; Python 3.11 and 3.12 were used):   python validate_v25.py   |   python experiments_v25.py [matrix fuzz liveness retention]
Debug run used:  PYTHONASYNCIODEBUG=1 python -X dev -W error validate_v25.py
