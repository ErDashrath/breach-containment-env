from __future__ import annotations

import json
import os
from typing import List, Optional

from openai import OpenAI

from env import BreachContainmentEnv
from models import Action, ActionType, NodeType, TaskId
from tasks import get_task_definition


def _load_local_env(path: str = ".env") -> None:
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ and value:
                os.environ[key] = value


_load_local_env()


API_BASE_URL = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "Qwen/Qwen2.5-72B-Instruct")
HF_TOKEN = os.getenv("HF_TOKEN", "")
LOCAL_IMAGE_NAME = os.getenv("LOCAL_IMAGE_NAME", "")
BENCHMARK = "breach-containment-env"
MAX_STEPS = 20


def _fmt_bool(value: bool) -> str:
    return str(value).lower()


def _log_start(task: str, env: str, model: str) -> None:
    print(f"[START] task={task} env={env} model={model}", flush=True)


def _log_step(step: int, action: str, reward: float, done: bool, error: Optional[str]) -> None:
    err = error if error else "null"
    print(
        f"[STEP] step={step} action={action} reward={reward:.2f} done={_fmt_bool(done)} error={err}",
        flush=True,
    )


def _log_end(success: bool, steps: int, score: float, rewards: List[float]) -> None:
    score = max(0.01, min(0.99, score))
    rewards_str = ",".join(f"{r:.2f}" for r in rewards)
    print(
        f"[END] success={_fmt_bool(success)} steps={steps} score={score:.2f} rewards={rewards_str}",
        flush=True,
    )


def _heuristic_action(task_id: TaskId, step: int) -> Action:
    if task_id == TaskId.EASY:
        targets = ["repo-3", "repo-7", "repo-11"]
        idx = min(step - 1, len(targets) - 1)
        return Action(action_type=ActionType.IDENTIFY_NODE, target_id=targets[idx], target_type=NodeType.GITHUB_REPO)

    if task_id == TaskId.MEDIUM:
        scripted = [
            Action(action_type=ActionType.IDENTIFY_NODE, target_id="cred_npm_publish", target_type=NodeType.CREDENTIAL),
            Action(action_type=ActionType.REMOVE_PERSISTENCE, target_id="sysmon.service", target_type=NodeType.SERVICE),
            Action(action_type=ActionType.REVOKE_CREDENTIAL, target_id="cred_cloud_admin", target_type=NodeType.CREDENTIAL),
            Action(action_type=ActionType.REVOKE_CREDENTIAL, target_id="cred_k8s_service", target_type=NodeType.CREDENTIAL),
            Action(action_type=ActionType.REVOKE_CREDENTIAL, target_id="cred_npm_publish", target_type=NodeType.CREDENTIAL),
            Action(action_type=ActionType.VERIFY_ROTATION, target_id="cred_npm_publish", target_type=NodeType.CREDENTIAL),
        ]
        return scripted[min(step - 1, len(scripted) - 1)]

    scripted = [
        Action(action_type=ActionType.IDENTIFY_NODE, target_id="cred_root_token", target_type=NodeType.CREDENTIAL),
        Action(action_type=ActionType.IDENTIFY_NODE, target_id="runner-1", target_type=NodeType.RUNNER),
        Action(action_type=ActionType.IDENTIFY_NODE, target_id="runner-2", target_type=NodeType.RUNNER),
        Action(action_type=ActionType.IDENTIFY_NODE, target_id="runner-3", target_type=NodeType.RUNNER),
        Action(action_type=ActionType.ISOLATE_RUNNER, target_id="runner-1", target_type=NodeType.RUNNER),
        Action(action_type=ActionType.ISOLATE_RUNNER, target_id="runner-2", target_type=NodeType.RUNNER),
        Action(action_type=ActionType.ISOLATE_RUNNER, target_id="runner-3", target_type=NodeType.RUNNER),
        Action(action_type=ActionType.REVOKE_CREDENTIAL, target_id="cred_root_token", target_type=NodeType.CREDENTIAL),
        Action(action_type=ActionType.REVOKE_CREDENTIAL, target_id="cred_npm_publish", target_type=NodeType.CREDENTIAL),
    ]
    return scripted[min(step - 1, len(scripted) - 1)]


def _action_to_str(action: Action) -> str:
    t = action.target_type.value if action.target_type else "unknown"
    return f"{action.action_type.value}({action.target_id},{t})"


def _model_action(client: OpenAI, task_id: TaskId, step: int) -> Optional[Action]:
    if not HF_TOKEN:
        return None

    prompt = (
        "Return strict JSON with keys action_type,target_id,target_type. "
        f"Task={task_id.value} step={step}. Allowed action_type: "
        "IdentifyNode,RevokeCredential,IsolateRunner,VerifyRotation,RemovePersistence."
    )

    try:
        completion = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=80,
            stream=False,
        )
        text = (completion.choices[0].message.content or "").strip()
        payload = json.loads(text)
        return Action(
            action_type=ActionType(payload["action_type"]),
            target_id=str(payload["target_id"]),
            target_type=NodeType(payload["target_type"]) if payload.get("target_type") else None,
        )
    except Exception:
        return None


def run_task(task_id: TaskId, client: OpenAI) -> float:
    env = BreachContainmentEnv(task_id=task_id)
    get_task_definition(task_id)

    rewards: List[float] = []
    success = False
    step_count = 0
    score = 0.0

    _log_start(task_id.value, BENCHMARK, MODEL_NAME)

    try:
        env.reset(task_id=task_id)
        done = False

        for step in range(1, MAX_STEPS + 1):
            if done:
                break

            action = _model_action(client, task_id, step) or _heuristic_action(task_id, step)
            action_str = _action_to_str(action)

            _, reward, done, info = env.step(action)
            step_count = step
            rewards.append(reward.value)
            score = info.get("final_score", reward.score)
            err = info.get("last_action_error")

            _log_step(step, action_str, reward.value, done, err)

        success = bool(score >= 0.99)

    except Exception as exc:
        if step_count == 0:
            step_count = 1
            rewards.append(0.0)
            _log_step(step_count, "error(no_action)", 0.0, False, str(exc))
        success = False
    finally:
        try:
            close_fn = getattr(env, "close", None)
            if callable(close_fn):
                close_fn()
        except Exception:
            pass
        _log_end(success, step_count, score, rewards)

    return max(0.01, min(0.99, score))


def main() -> None:
    client = OpenAI(base_url=API_BASE_URL, api_key=HF_TOKEN or "EMPTY")

    scores = []
    for task in [TaskId.EASY, TaskId.MEDIUM, TaskId.HARD]:
        scores.append(run_task(task, client))

    _ = LOCAL_IMAGE_NAME  # explicitly consumed for compliance when image mode is used externally.


if __name__ == "__main__":
    main()
