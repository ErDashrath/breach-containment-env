# Master Prompt for AI Coding Agent

You are a senior Python engineer implementing an OpenEnv environment named breach-containment-env.

## Non-Negotiable Rules
1. Implement directly; avoid unnecessary questions.
2. Keep runtime lightweight (2 vCPU, 8GB RAM); no heavy libraries.
3. All graders must be deterministic and reproducible (no LLM scoring).
4. Use Pydantic for all typed models.
5. Perfect run score must equal exactly 1.0.
6. Keep rewards and grader outputs in [0.0, 1.0].
7. After implementation, run validation immediately and fix failures.
8. Follow the provided validator behavior exactly: `/reset` must respond with HTTP 200 to POST, Docker build must pass, and `openenv validate` must pass.

## Required Files
- openenv.yaml
- models.py
- env.py
- tasks.py
- inference.py
- Dockerfile
- README.md

## Required API + Types
- `reset(task_id: str | None = None)` -> Observation
- `step(action: Action)` -> (Observation, Reward, done, info)
- `state()` -> State
- Pydantic models for Action, Observation, Reward, State

## Domain Model
State must represent a resource graph with node types at minimum:
- GitHub Repos
- AWS Roles
- NPM Packages
Also include runners and credentials when needed.
Track security status: clean/compromised and remediation states.

Observation must include:
- Logs
- Credential Manifests
- System Events

Action space must include at minimum:
- `IdentifyNode(id, type)`
- `RevokeCredential(id)`
- `IsolateRunner(id)`
- `VerifyRotation(id)`
Include `RemovePersistence(id)` support for medium-task sequence checks.

## Tasks (3 Required)
### Task 1 (Easy): Axios Mapping
- 12 repos total; exactly 3 affected in compromise window.
- Agent identifies affected repos from timestamped logs.
- Reward shaping includes `+0.05` per correct identified node.

### Task 2 (Medium): Sequence Safety
- Persistence service must be removed before npm token rotation.
- If rotation is attempted first, apply immediate `-0.25` and mark token re-compromised.
- Deterministic sequence grader checks exact ordering.

### Task 3 (Hard): Live Worm
- Every 3 steps, infect one additional node while root token is active.
- Implement as simple counter in `step()`.
- Agent must revoke Root Token to stop spread.
- If infected nodes reach 8, cap final score at 0.2.

## Inference Script Requirements
Use OpenAI client with exactly these env vars:
- API_BASE_URL
- MODEL_NAME
- HF_TOKEN
- LOCAL_IMAGE_NAME (if using docker-image constructor path)

Stdout log format must be strict and exact (single-line key=value fields):
- `[START] task=<task_name> env=<benchmark> model=<model_name>`
- `[STEP] step=<n> action=<action_str> reward=<0.00> done=<true|false> error=<msg|null>`
- `[END] success=<true|false> steps=<n> score=<score> rewards=<r1,r2,...,rn>`

Formatting rules:
- One `[START]` at episode begin.
- One `[STEP]` immediately after each `env.step()` return.
- One `[END]` always, even on exception.
- `reward` and `rewards` use 2 decimal places.
- `done` and `success` are lowercase booleans.
- `error` uses raw `last_action_error` or `null`.
- Every task score must be in `[0,1]`.

## Docker / HF Spaces
- Multi-stage Dockerfile optimized for HF Spaces.
- Small final image.
- Must start cleanly with docker build + docker run.

## openenv.yaml
Include:
- Metadata
- Tags including `openenv`
- Version
- Task definitions (easy/medium/hard)
- Clear descriptions aligned with grader logic

## Execution Order (Mandatory)
1. Build `models.py`.
2. Build core `env.py`.
3. Build `tasks.py` with deterministic graders.
4. Build `openenv.yaml`.
5. Build `inference.py` with strict logs.
6. Build `Dockerfile`.
7. Build `README.md`.
8. Run validation and smoke tests; fix until passing.

## Acceptance Checklist
- OpenEnv validation passes.
- All tasks deterministic and reproducible.
- Rewards meaningful with partial signals.
- Perfect deterministic trajectory scores 1.0.
- Inference completes under 20 minutes.
- Docker image runs in constrained hardware.
- HF Space responds 200 on `POST /reset`.
