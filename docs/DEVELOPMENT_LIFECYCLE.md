# OCBrain Development Lifecycle and Version Policy

## Current designation

**Project version:** `1.0.0`  
**Development stage:** **Pre-Alpha**  
**Stage marker:** `DEVELOPMENT_STAGE`  
**Python package classifier:** `Development Status :: 2 - Pre-Alpha`

The numeric version identifies the initial 1.0.0 development line. It is not a declaration of feature completeness, API stability, production readiness, or Kernel v1.0 freeze. The explicit development stage is authoritative for maturity claims.

## Stage transitions

| Stage | Entry condition | Meaning |
|---|---|---|
| **Pre-Alpha** | Current stage | Active subsystem development; integration and correctness work remain. |
| **Alpha** | C-MoE is implemented | C-MoE has moved from research/design to an implemented subsystem. This transition does not imply that all subsystems are integrated or that the system is stable. |
| **Beta** | All subsystems are integrated and known bugs are fixed and verified | The integrated system has reached the project's beta-readiness threshold. A green CI run alone does not establish this condition. |

A stage transition requires an explicit project-owner decision and matching updates to `DEVELOPMENT_STAGE`, package classifiers, and the current status documentation. Implementation activity or a passing test suite does not silently advance the stage.

## Versioning and release controls

- Keep the current project version at `1.0.0` during the Pre-Alpha baseline.
- Do not interpret `1.0.0` as a stable or production release while `DEVELOPMENT_STAGE` is `Pre-Alpha`.
- The release workflow is intentionally gated: it may build and publish stable release assets only when `DEVELOPMENT_STAGE` is explicitly changed to `Stable`.
- The project has not yet defined the criteria for a later Stable stage. Beta entry does not automatically satisfy that separate release gate.
- When the stage changes, update the version classifier and lifecycle record in the same change. Do not infer the next version suffix or release-tag policy without an explicit versioning decision.

## Evidence discipline

Development-stage labels describe project maturity, not proof that a particular subsystem works. Subsystem completion, integration, bug closure, release readiness, and kernel-freeze authorization remain separate claims requiring their own evidence.
