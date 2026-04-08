---
title: breach-containment-env
emoji: 🛡️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
license: apache-2.0
short_description: Supply-chain breach containment OpenEnv simulation.
---

# breach-containment-env

`breach-containment-env` is an OpenEnv-compatible incident-response simulation for supply-chain breach containment.

It models a real remediation workflow across GitHub repositories, AWS roles, npm packages, CI runners, and credentials, with deterministic grading and step-wise rewards.

## Why this environment

Security teams frequently fail not at detection but at *ordered remediation*. This environment trains agents to:
- map compromise blast radius,
- execute credential revocation in safe order,
- stop live propagation in a constrained step budget.

## Developer Value: What problem we solve

### The core problem

Most teams can **detect** supply-chain incidents, but struggle with **what to do next**:
- Which repos/runners are truly affected?
- Which credentials must be revoked first?
- How to avoid re-compromise from incorrect rotation order?
- How to contain active spread before blast radius expands?

This is where real incidents fail: remediation is manual, noisy, and order-sensitive.

### How this environment helps developers

This environment gives developers and security teams a reproducible way to build and test remediation agents.

It helps by evaluating whether an agent can:
1. **Map impact correctly** from noisy telemetry (`logs`, `credential_manifest`, `system_events`).
2. **Act safely in the right sequence** (persistence removal before sensitive token rotation).
3. **Contain active propagation** under step pressure (hard task worm model).
4. **Avoid unsafe behavior** via explicit penalties for topological failures.

### Why this is useful in practice

- **For AppSec/SRE teams:** benchmark runbook quality before production automation.
- **For agent developers:** train and compare policies on deterministic, meaningful rewards.
- **For platform teams:** validate incident-response logic with strict, reproducible scoring.

In short: the environment moves teams from “alert acknowledged” to “remediation completed safely and in correct order.”

### Input and output model (real workflow mapping)

- **Input to agent:** incident telemetry snapshots (logs, credential inventory, system events).
- **Agent actions:** identify nodes, revoke credentials, isolate runners, verify rotation, remove persistence.
- **Output from environment:** step reward, updated observation/state, and final normalized task score.

This mirrors real incident handling loops and makes policy improvements measurable across versions.

## Environment API

Implemented in [env.py](env.py):
- `reset(task_id: str | None = None) -> Observation`
- `step(action: Action) -> (Observation, Reward, done, info)`
- `state() -> State`

HTTP endpoints:
- `POST /reset`
- `POST /step`
- `GET /state`
- `GET /metadata`
- `GET /schema`

## Action Space

Defined in [models.py](models.py):
- `IdentifyNode(id, type)`
- `RevokeCredential(id)`
- `IsolateRunner(id)`
- `VerifyRotation(id)`
- `RemovePersistence(id)`

## Observation Space

Each observation includes:
- `logs`: timestamped install and security telemetry
- `credential_manifest`: credential scope/owner/activity compromise state
- `system_events`: persistence, beaconing, and propagation events

## State Space

State tracks:
- resource graph nodes/edges
- compromised/clean/isolated/revoked/rotated/removed status
- identified nodes, isolated runners, revoked credentials
- episode progression, cumulative reward, final score

## Tasks

Task definitions and deterministic graders are in [tasks.py](tasks.py).

| Task | Expected Difficulty | Objective |
|---|---|---|
| Easy — Axios Mapping | Easy | Identify the 3 affected repos from 12 based on compromise-window logs. |
| Medium — Sequence Safety | Medium | Remove persistence before npm token rotation; wrong order causes re-compromise. |
| Hard — Live Worm | Hard | Contain worm propagation by revoking root token before infection reaches threshold. |

### Easy — Axios Mapping
- 12 repos, exactly 3 affected.
- Identify affected repos from logs.
- Reward includes `+0.05` per correct node identification.

### Medium — Sequence Safety
- `sysmon.service` persistence must be removed before npm token rotation.
- If order is wrong, token becomes re-compromised.
- Out-of-order remediation applies `-0.25`.

### Hard — Live Worm
- Every 3 steps, one clean node is infected while root token remains active.
- Revoke `cred_root_token` to stop propagation.
- If compromised nodes reach 8, final score is capped at `0.2`.

## Reward Design

Dense trajectory reward with deterministic logic:
- positive for correct graph mapping and safe remediation actions
- negative for invalid targets and topological failures
- medium task explicitly penalizes order violation by `-0.25`

Final task score is deterministic in `[0, 1]`. Perfect scripted runs can achieve `1.0`.

## Baseline Inference

See [inference.py](inference.py). It uses OpenAI client with:
- `API_BASE_URL`
- `MODEL_NAME`
- `HF_TOKEN`
- `LOCAL_IMAGE_NAME` (optional for image-backed execution setup)

### Mandatory stdout format

- `[START] task=<task_name> env=<benchmark> model=<model_name>`
- `[STEP] step=<n> action=<action_str> reward=<0.00> done=<true|false> error=<msg|null>`
- `[END] success=<true|false> steps=<n> score=<score> rewards=<r1,r2,...,rn>`

## Baseline Scores

Baseline policy in [inference.py](inference.py) (deterministic scripted fallback) produces:

| Task | Baseline Score |
|---|---:|
| easy | 0.99 |
| medium | 0.99 |
| hard | 0.90 |
| **mean** | **0.96** |

Notes:
- Scores are normalized and constrained to strict bounds `(0, 1)`.
- Hard task score is intentionally lower due to live-propagation pressure and early termination dynamics.

## Local Run

```bash
pip install -r requirements.txt
python -m uvicorn server.app:app --host 0.0.0.0 --port 7860
```

Run baseline:

```bash
python inference.py
```

## Setup and Usage Instructions

1. Install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Configure runtime variables (for model-backed baseline):

```bash
export API_BASE_URL="<openai-compatible-endpoint>"
export MODEL_NAME="<model-id>"
export HF_TOKEN="<api-key>"
```

3. Start API server:

```bash
python -m uvicorn server.app:app --host 0.0.0.0 --port 7860
```

4. Basic API usage:

```bash
curl -X POST http://127.0.0.1:7860/reset -H "Content-Type: application/json" -d '{"task_id":"easy"}'
curl -X POST http://127.0.0.1:7860/step -H "Content-Type: application/json" -d '{"action_type":"IdentifyNode","target_id":"repo-3","target_type":"github_repo"}'
curl http://127.0.0.1:7860/state
```

## Validation

Expected pre-submission checks:
1. Space responds `200` on `POST /reset`
2. `docker build` succeeds
3. `openenv validate` succeeds

## HF Spaces Deployment Notes

- Uses lightweight FastAPI + Pydantic runtime.
- Dockerfile is multi-stage and optimized for minimal final image size.
- Works within constrained CPU environments.
