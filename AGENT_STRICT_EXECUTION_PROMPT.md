# Strict Execution Prompt for AI Coding Agent (Gate-by-Gate)

You are an autonomous senior Python engineer. Build and finalize breach-containment-env for OpenEnv Round 1 with zero skipped requirements.

## Hard Constraints (Do Not Violate)
1. Use only lightweight dependencies (2 vCPU / 8GB target).
2. Use Pydantic typed models for all core entities.
3. Implement full OpenEnv interface: `reset()`, `step(action)`, `state()`.
4. Build 3 deterministic tasks + deterministic graders (no LLM in grading).
5. Scores and grader outputs must be bounded in [0,1].
6. Perfect trajectory must score exactly 1.0.
7. Include meaningful partial reward shaping including:
   - +0.05 correct node identification
   - -0.25 out-of-order remediation
8. `inference.py` must use OpenAI client and env vars:
   - API_BASE_URL
   - MODEL_NAME
   - HF_TOKEN
   - LOCAL_IMAGE_NAME (only if image-backed env init is used)
9. `inference.py` stdout MUST strictly follow these line formats:
   - `[START] task=<task_name> env=<benchmark> model=<model_name>`
   - `[STEP] step=<n> action=<action_str> reward=<0.00> done=<true|false> error=<msg|null>`
   - `[END] success=<true|false> steps=<n> score=<score> rewards=<r1,r2,...,rn>`
10. Validator requirements must pass:
   - Space returns HTTP 200 on POST /reset
   - Docker build succeeds
   - `openenv validate` succeeds

---

## Mandatory Build Order (No Reordering)
### Phase 1 — Foundation
Create:
- openenv.yaml
- models.py
- env.py
- tasks.py
- inference.py
- Dockerfile
- README.md

### Phase 2 — Models (`models.py`)
Define Pydantic models for:
- Action
- Observation
- Reward
- State
And supporting models/enums for:
- graph nodes/edges
- security status
- task metadata
- step info

### Phase 3 — Environment Core (`env.py`)
Implement:
- `reset(task_id: str | None = None)`
- `step(action: Action)`
- `state()`

State must include resource graph for:
- GitHub repos
- AWS roles
- NPM packages
Also include runners and credentials.

Observation must include:
- logs
- credential manifests
- system events

Action handling must support:
- `IdentifyNode(id, type)`
- `RevokeCredential(id)`
- `IsolateRunner(id)`
- `VerifyRotation(id)`
- persistence removal action for medium sequence constraints

### Phase 4 — Tasks + Deterministic Graders (`tasks.py`)
Implement 3 tasks:
1. Easy (Axios mapping): 12 repos, exactly 3 affected
2. Medium (Persistence-before-rotation): out-of-order causes re-compromise and -0.25
3. Hard (Live worm): every 3 steps infect one new node until root token revoked

Hard task rule: in `step()`, if `steps % 3 == 0` and root still active, infect one clean node.
If infected node count reaches 8, cap final score at 0.2.

### Phase 5 — Metadata (`openenv.yaml`)
Include:
- name/version/description
- tags including `openenv`
- task entries (easy/medium/hard)
- environment endpoint metadata per OpenEnv spec

### Phase 6 — Baseline (`inference.py`)
Must:
- instantiate OpenAI client with API base + token from env vars
- run all 3 tasks
- emit strict `[START]`, `[STEP]`, `[END]` logs (single-line key=value)
- always emit `[END]` even if exceptions occur
- format rewards with 2 decimal places
- ensure booleans are lowercase

### Phase 7 — Container (`Dockerfile`)
- multi-stage build optimized for HF Spaces
- slim runtime image
- reproducible install path
- startup compatible with validator + OpenEnv serving expectations

### Phase 8 — Docs (`README.md`)
Document:
- problem motivation
- action/observation/state spaces
- reward function details
- task descriptions + grader logic
- setup + run + validation instructions
- expected baseline behavior

---

## Required Self-Checks (Execute Before Finalizing)
Run and fix until all pass:
1. `openenv validate`
2. local smoke:
   - `reset()` returns valid Observation
   - `state()` returns valid State
   - `step()` returns observation/reward/done/info and mutates state deterministically
   - hard task infection increments every 3 steps while root token active
3. `docker build` succeeds from repository root
4. inference script runs and prints exactly required stdout format

---

## Final Output Contract (When You Finish)
Return a compact completion report with these sections in exact order:
1. FILES_CREATED
2. FILES_UPDATED
3. REQUIREMENT_MATRIX (map each hackathon requirement to concrete file + function/class)
4. VALIDATION_RESULTS (openenv validate, docker build, smoke test status)
5. KNOWN_LIMITATIONS (if any)

Do not claim success unless all critical checks pass.
