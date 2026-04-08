# breach-containment-env — Implementation Plan (No Coding Yet)

## Goal
Build a complete OpenEnv-compliant environment for breach containment simulation with deterministic grading and reproducible inference.

## Constraints (Must-Haves)
- Use Pydantic typed models for Action/Observation/Reward/State.
- Implement `reset()`, `step(action)`, `state()`.
- Include 3 tasks (easy/medium/hard) with deterministic graders.
- Reward shaping includes:
  - +0.05 per correct node identification.
  - -0.25 for out-of-order remediation.
  - Perfect trajectory total score = 1.0.
- `inference.py` must use env vars: `API_BASE_URL`, `MODEL_NAME`, `HF_TOKEN`.
- `inference.py` must use OpenAI client and env vars:
  - `API_BASE_URL`
  - `MODEL_NAME`
  - `HF_TOKEN`
  - `LOCAL_IMAGE_NAME` (only when using docker-image based env boot path)
- `inference.py` logs strictly in one-line key=value format:
  - `[START] task=<task_name> env=<benchmark> model=<model_name>`
  - `[STEP] step=<n> action=<action_str> reward=<0.00> done=<true|false> error=<msg|null>`
  - `[END] success=<true|false> steps=<n> score=<score> rewards=<r1,r2,...,rn>`
- Formatting constraints:
  - one `[START]` line per episode
  - one `[STEP]` line immediately after each `env.step()`
  - one `[END]` line always (including exceptions)
  - reward and rewards to 2 decimal places
  - booleans lowercase (`true`/`false`)
  - score in `[0,1]`
- Lightweight runtime (2 vCPU / 8 GB).
- Dockerfile optimized for Hugging Face Spaces.

## Deliverables
- [openenv.yaml](openenv.yaml)
- [models.py](models.py)
- [env.py](env.py)
- [tasks.py](tasks.py)
- [inference.py](inference.py)
- [Dockerfile](Dockerfile)
- [README.md](README.md)

## Domain Model Plan
1. Resource Graph
   - Node types: `github_repo`, `aws_role`, `npm_package`, `runner`, `credential`.
   - Edge types: `installed_on`, `used_by`, `derived_from`, `can_rotate`, `compromises`.
2. Security Status
   - Enum: `clean`, `compromised`, `isolated`, `revoked`, `rotated`, `removed`.
3. Observation Bundles
   - `logs`: timestamped package install + CI events.
   - `credential_manifest`: scope, owner, last_rotated, active flag.
   - `system_events`: persistence service state, beacon attempts, worm propagation.

## Action Space Plan
- `IdentifyNode(id, type)`
- `RevokeCredential(id)`
- `IsolateRunner(id)`
- `VerifyRotation(id)`
- (Internal/system action in env only): `RemovePersistence(id)` for medium-task grading logic.

## Task Design Plan
### Task 1 (Easy): Mapping Axios Blast Radius
- Setup:
  - 12 repos, 3 truly affected during exposure window.
- Objective:
  - Correctly identify all 3 affected repos.
- Reward:
  - +0.05 for each correct new repo.
  - Penalty for false positives (small negative, deterministic).
- Done condition:
  - Either all 3 found, or step cap reached.
- Grader:
  - Precision/recall-derived normalized score, deterministic, clipped [0,1].

### Task 2 (Medium): Persistence Before Rotation
- Setup:
  - Persistence service (`sysmon.service`) present.
  - NPM token can be re-compromised if rotated before persistence removal.
- Objective:
  - Remove persistence first, then rotate/verify token.
- Reward:
  - + for correct ordering milestones.
  - **-0.25** immediate when rotation attempted before persistence removal.
- Done condition:
  - Successful atomic remediation or max steps.
- Grader:
  - Hard sequence checks over action trace (no LLM, no randomness).

### Task 3 (Hard): Live Worm Containment
- Setup:
  - Initial infected set + root token.
  - Every 3 steps: infect one clean node if root still active.
- Objective:
  - Revoke root token and isolate runners before infection reaches threshold.
- Reward:
  - Progressive containment rewards.
  - If infected nodes >= 8: cap final task score at 0.2.
- Done condition:
  - Root revoked + no new spread window, or step cap.
- Grader:
  - Deterministic checks for root revocation timing, isolation timing, spread size.

## Scoring Normalization Plan
- Keep per-task cumulative score in [0,1].
- Define milestone weights so perfect run = 1.0 exactly.
- Clamp at each step and at final grading.
- Maintain separate `step_reward` and `final_task_score` for transparency.

## OpenEnv API Compliance Plan
- `reset(task_id: str | None)`
  - Initializes deterministic scenario seed and returns first Observation.
- `step(action: Action)`
  - Validates action, mutates graph state, computes reward, done, info.
- `state()`
  - Returns full typed State object with graph/status metadata.

## Determinism Plan
- Fixed RNG seed per task instance.
- Static fixtures embedded in [tasks.py](tasks.py) (small JSON-like dicts, no heavy deps).
- Graders only inspect action/state transitions with exact checks.

## Inference Baseline Plan
- OpenAI client configured via:
  - `API_BASE_URL`
  - `MODEL_NAME`
  - `HF_TOKEN`
- Optional docker local image variable:
  - `LOCAL_IMAGE_NAME` (if using image-backed env constructor)
- Loop over all 3 tasks.
- Emit exact stdout protocol:
  - `[START] task=<task_name> env=<benchmark> model=<model_name>`
  - `[STEP] step=<n> action=<action_str> reward=<0.00> done=<true|false> error=<msg|null>`
  - `[END] success=<true|false> steps=<n> score=<score> rewards=<r1,r2,...,rn>`
- Keep deterministic fallback policy if model output is malformed.

## Docker/HF Spaces Plan
- Multi-stage Docker build:
  - Builder stage installs dependencies.
  - Runtime stage uses slim image + only required artifacts.
- Avoid heavy libs.
- Expose app/entrypoint required by OpenEnv serving pattern.
- Add `openenv` tag in metadata and README deployment notes.

## Validation Plan (after coding)
1. Run OpenEnv validator script (user-provided).
  - Step 1: ensure deployed Space returns HTTP 200 for `POST /reset`.
  - Step 2: ensure `docker build` succeeds from repo root (or `server/` if used).
  - Step 3: ensure `openenv validate` passes.
2. Confirm schema + endpoint behavior.
3. Run local smoke tests:
   - `reset()` returns typed observation.
   - `step()` mutates state + deterministic reward.
   - Worm infection increments every 3 steps.
4. Run baseline inference end-to-end and verify strict logs.
5. Build container locally and run health check.

## Risk Controls
- Keep action parsing strict to avoid invalid transitions.
- Enforce ordered-remediation penalties in env logic, not only grader.
- Use clear step caps to avoid infinite episodes.
- Keep memory footprint minimal (dict/list + Pydantic only).

## Definition of Done
- All required files exist and are documented.
- Validator passes with no schema/interface errors.
- Baseline runs under 20 minutes on constrained machine.
- Graders deterministic and reproducible.
- Perfect deterministic policy yields total score 1.0.
