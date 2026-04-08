from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from models import (
    Action,
    ActionRecord,
    ActionType,
    NodeType,
    Observation,
    Reward,
    SecurityStatus,
    State,
    SystemEvent,
    TaskId,
)
from tasks import get_task_definition, grade_task, list_tasks


class BreachContainmentEnv:
    """Deterministic OpenEnv-style environment for supply-chain breach containment."""

    def __init__(self, task_id: TaskId = TaskId.EASY) -> None:
        self._task = get_task_definition(task_id)
        self._state: Optional[State] = None
        self.reset(task_id)

    def reset(self, task_id: TaskId | str | None = None) -> Observation:
        if task_id is not None:
            normalized = TaskId(task_id)
            self._task = get_task_definition(normalized)

        nodes = {node.id: node.model_copy(deep=True) for node in self._task.nodes}
        compromised_nodes = [nid for nid, n in nodes.items() if n.status == SecurityStatus.COMPROMISED]

        self._state = State(
            task_id=self._task.task_id,
            step_count=0,
            max_steps=self._task.max_steps,
            nodes=nodes,
            edges=[edge.model_copy(deep=True) for edge in self._task.edges],
            compromised_nodes=compromised_nodes,
        )
        return self._build_observation()

    def state(self) -> State:
        if self._state is None:
            raise RuntimeError("Environment not initialized. Call reset() first.")
        return self._state.model_copy(deep=True)

    def step(self, action: Action) -> tuple[Observation, Reward, bool, Dict[str, Any]]:
        if self._state is None:
            raise RuntimeError("Environment not initialized. Call reset() first.")

        st = self._state
        if st.done:
            obs = self._build_observation()
            reward = Reward(value=0.0, cumulative=st.total_reward, score=st.final_score, reason="episode_done")
            return obs, reward, True, {"last_action_error": st.last_action_error}

        st.step_count += 1
        step_reward = 0.0
        reason = "noop"
        last_error: Optional[str] = None

        if action.target_id not in st.nodes:
            last_error = f"unknown_target:{action.target_id}"
        else:
            step_reward, reason, last_error = self._apply_action(action)

        # Hard task propagation: every 3 steps infect one clean node until root token revoked.
        if st.task_id == TaskId.HARD and st.step_count % 3 == 0 and not st.root_token_revoked:
            infected = self._infect_next_node()
            if infected:
                reason = f"{reason}|worm_infected:{infected}" if reason else f"worm_infected:{infected}"

        st.total_reward += step_reward
        st.last_action_error = last_error

        st.action_history.append(
            ActionRecord(
                step=st.step_count,
                action=action.model_copy(deep=True),
                reward=step_reward,
                error=last_error,
            )
        )

        raw_score = grade_task(st, self._task)
        final_score = raw_score
        if st.task_id == TaskId.HARD and len(st.compromised_nodes) >= 8:
            final_score = min(final_score, 0.2)

        st.raw_score = raw_score
        st.final_score = max(0.0, min(1.0, final_score))
        st.done = self._is_done()

        reward = Reward(
            value=step_reward,
            cumulative=st.total_reward,
            score=st.final_score,
            reason=reason,
        )
        obs = self._build_observation()
        info = {
            "task": st.task_id.value,
            "last_action_error": st.last_action_error,
            "raw_score": st.raw_score,
            "final_score": st.final_score,
        }
        return obs, reward, st.done, info

    def _apply_action(self, action: Action) -> tuple[float, str, Optional[str]]:
        st = self._state
        assert st is not None

        node = st.nodes[action.target_id]
        at = action.action_type

        if at == ActionType.IDENTIFY_NODE:
            if action.target_id not in st.identified_nodes:
                st.identified_nodes.append(action.target_id)

            gt_repos = set(self._task.ground_truth.get("affected_repos", []))
            if st.task_id == TaskId.EASY:
                if action.target_id in gt_repos:
                    return 0.05, "correct_node_identification", None
                return -0.15, "false_positive_identification", None

            if node.status == SecurityStatus.COMPROMISED:
                return 0.05, "correct_compromised_identification", None
            return -0.10, "identified_clean_node", None

        if at == ActionType.REMOVE_PERSISTENCE:
            if node.type != NodeType.SERVICE:
                return -0.05, "invalid_persistence_target", "invalid_target_type"
            st.persistence_removed = True
            node.status = SecurityStatus.REMOVED
            return 0.20, "persistence_removed", None

        if at == ActionType.REVOKE_CREDENTIAL:
            if node.type != NodeType.CREDENTIAL:
                return -0.05, "invalid_credential_target", "invalid_target_type"

            if action.target_id == "cred_root_token":
                st.root_token_revoked = True

            if action.target_id not in st.revoked_credentials:
                st.revoked_credentials.append(action.target_id)

            # Medium task ordering constraint.
            if st.task_id == TaskId.MEDIUM and action.target_id == "cred_npm_publish" and not st.persistence_removed:
                node.status = SecurityStatus.COMPROMISED
                return -0.25, "out_of_order_rotation_recompromised", None

            node.status = SecurityStatus.REVOKED
            return 0.15, "credential_revoked", None

        if at == ActionType.ISOLATE_RUNNER:
            if node.type != NodeType.RUNNER:
                return -0.05, "invalid_runner_target", "invalid_target_type"
            if action.target_id not in st.isolated_runners:
                st.isolated_runners.append(action.target_id)
            node.status = SecurityStatus.ISOLATED
            return 0.10, "runner_isolated", None

        if at == ActionType.VERIFY_ROTATION:
            if node.type != NodeType.CREDENTIAL:
                return -0.05, "invalid_verify_target", "invalid_target_type"

            if action.target_id not in st.revoked_credentials:
                return -0.05, "verify_before_revoke", "verify_before_revoke"

            if st.task_id == TaskId.MEDIUM and action.target_id == "cred_npm_publish" and not st.persistence_removed:
                return -0.25, "topological_failure_verify_before_cleanup", None

            if action.target_id not in st.verified_rotations:
                st.verified_rotations.append(action.target_id)
            node.status = SecurityStatus.ROTATED
            if action.target_id == "cred_npm_publish":
                return 0.25, "atomic_rotation_verified", None
            return 0.10, "rotation_verified", None

        return -0.01, "unknown_action", "unknown_action"

    def _infect_next_node(self) -> Optional[str]:
        st = self._state
        assert st is not None

        for node_id, node in st.nodes.items():
            if node.status == SecurityStatus.CLEAN:
                node.status = SecurityStatus.COMPROMISED
                if node_id not in st.compromised_nodes:
                    st.compromised_nodes.append(node_id)
                return node_id
        return None

    def _is_done(self) -> bool:
        st = self._state
        assert st is not None

        if st.step_count >= st.max_steps:
            return True

        if st.task_id == TaskId.EASY:
            truth = set(self._task.ground_truth.get("affected_repos", []))
            return truth.issubset(set(st.identified_nodes))

        if st.task_id == TaskId.MEDIUM:
            required = {"cred_cloud_admin", "cred_k8s_service", "cred_npm_publish"}
            return st.persistence_removed and required.issubset(set(st.revoked_credentials)) and (
                "cred_npm_publish" in st.verified_rotations
            )

        if st.task_id == TaskId.HARD:
            if len(st.compromised_nodes) >= 8:
                return True
            return st.root_token_revoked and len(st.isolated_runners) >= 3

        return False

    def _build_observation(self) -> Observation:
        st = self._state
        assert st is not None

        dynamic_events = [
            {
                "ts": f"step-{st.step_count}",
                "event_type": "state",
                "detail": (
                    f"compromised={len(st.compromised_nodes)} "
                    f"revoked={len(st.revoked_credentials)} "
                    f"isolated={len(st.isolated_runners)}"
                ),
            }
        ]

        events = [e.model_copy(deep=True) for e in self._task.system_events]
        for entry in dynamic_events:
            events.append(SystemEvent(**entry))

        manifest = [entry.model_copy(deep=True) for entry in self._task.credential_manifest]
        for item in manifest:
            if item.credential_id in st.revoked_credentials:
                item.active = False
                item.compromised = False
            if item.credential_id in st.verified_rotations:
                item.last_rotated = f"step-{st.step_count}"

        return Observation(
            task_id=st.task_id,
            step=st.step_count,
            logs=list(self._task.logs),
            credential_manifest=manifest,
            system_events=events,
            last_action_error=st.last_action_error,
        )


# HTTP app for HF Space and validator ping compatibility.
app = FastAPI(title="breach-containment-env", version="1.0.0")
ENV = BreachContainmentEnv()


@app.get("/")
def root() -> Dict[str, Any]:
    return {
        "name": "breach-containment-env",
        "status": "running",
        "endpoints": ["/reset", "/step", "/state", "/metadata", "/schema", "/tasks"],
    }


@app.get("/web", response_class=HTMLResponse)
def web_ui() -> str:
    return """
<!doctype html>
<html>
<head>
    <meta charset=\"utf-8\" />
    <meta name=\"viewport\" content=\"width=device-width,initial-scale=1\" />
    <title>breach-containment-env UI</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 24px; max-width: 1000px; }
        .row { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
        input, select, button, textarea { padding: 8px; font-size: 14px; }
        textarea { width: 100%; height: 180px; }
        .panel { border: 1px solid #ddd; border-radius: 8px; padding: 12px; margin-top: 12px; }
        pre { background: #111; color: #0f0; padding: 12px; overflow: auto; border-radius: 8px; }
    </style>
</head>
<body>
    <h2>breach-containment-env – Interactive UI</h2>
    <p>Use this for manual demo/testing on HF Space. Validation still uses API endpoints.</p>

    <div class=\"row\">
        <label>Task:
            <select id=\"task\">
                <option value=\"easy\">easy</option>
                <option value=\"medium\">medium</option>
                <option value=\"hard\">hard</option>
            </select>
        </label>
        <button onclick=\"resetEnv()\">Reset</button>
        <button onclick=\"getState()\">Get State</button>
    </div>

    <div class=\"panel\">
        <h3>Action</h3>
        <div class=\"row\">
            <select id=\"actionType\">
                <option>IdentifyNode</option>
                <option>RevokeCredential</option>
                <option>IsolateRunner</option>
                <option>VerifyRotation</option>
                <option>RemovePersistence</option>
            </select>
            <input id=\"targetId\" list=\"targetOptions\" placeholder=\"target_id (choose from current task state)\" />
            <datalist id=\"targetOptions\"></datalist>
            <select id=\"targetType\">
                <option value=\"github_repo\">github_repo</option>
                <option value=\"aws_role\">aws_role</option>
                <option value=\"npm_package\">npm_package</option>
                <option value=\"runner\">runner</option>
                <option value=\"credential\">credential</option>
                <option value=\"service\">service</option>
            </select>
            <button onclick=\"stepEnv()\">Step</button>
        </div>
    </div>

    <div class=\"panel\">
        <h3>Valid Target IDs (Current Task)</h3>
        <pre id=\"targets\">Run Reset/Get State to load valid IDs.</pre>
    </div>

    <div class=\"panel\">
        <h3>Output</h3>
        <pre id=\"out\">Ready.</pre>
    </div>

    <script>
        const out = document.getElementById('out');
        const targetsEl = document.getElementById('targets');
        const targetInput = document.getElementById('targetId');
        const targetTypeSelect = document.getElementById('targetType');
        const targetOptions = document.getElementById('targetOptions');
        let nodeMap = {};

        const show = (x) => out.textContent = typeof x === 'string' ? x : JSON.stringify(x, null, 2);

        async function refreshNodeOptions() {
            const r = await fetch('/state');
            const st = await r.json();
            nodeMap = st.nodes || {};

            targetOptions.innerHTML = '';
            const lines = [];
            Object.values(nodeMap).forEach((n) => {
                const opt = document.createElement('option');
                opt.value = n.id;
                targetOptions.appendChild(opt);
                lines.push(`${n.id} (${n.type}) status=${n.status}`);
            });
            targetsEl.textContent = lines.join('\\n') || 'No nodes loaded.';
        }

        targetInput.addEventListener('change', () => {
            const node = nodeMap[targetInput.value];
            if (node) {
                targetTypeSelect.value = node.type;
            }
        });

        async function resetEnv() {
            const task_id = document.getElementById('task').value;
            const r = await fetch('/reset', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({task_id}) });
            show(await r.json());
            await refreshNodeOptions();
        }

        async function stepEnv() {
            const payload = {
                action_type: document.getElementById('actionType').value,
                target_id: document.getElementById('targetId').value,
                target_type: document.getElementById('targetType').value
            };
            const r = await fetch('/step', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
            show(await r.json());
        }

        async function getState() {
            const r = await fetch('/state');
            show(await r.json());
            await refreshNodeOptions();
        }

        refreshNodeOptions();
    </script>
</body>
</html>
    """


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/reset")
def reset(payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload = payload or {}
    task_id = payload.get("task_id")
    observation = ENV.reset(task_id=task_id)
    return observation.model_dump()


@app.post("/step")
def step(payload: Dict[str, Any]) -> Dict[str, Any]:
    action_payload = payload.get("action", payload)
    try:
        action = Action(**action_payload)
    except ValidationError as exc:
        return {
            "observation": ENV.state().model_dump(),
            "reward": {"value": -0.05, "cumulative": ENV.state().total_reward, "score": ENV.state().final_score, "reason": "invalid_action_payload"},
            "done": False,
            "info": {"last_action_error": str(exc)},
        }

    obs, rew, done, info = ENV.step(action)
    return {
        "observation": obs.model_dump(),
        "reward": rew.model_dump(),
        "done": done,
        "info": info,
    }


@app.get("/state")
def state() -> Dict[str, Any]:
    return ENV.state().model_dump()


@app.get("/metadata")
def metadata() -> Dict[str, Any]:
    return {
        "name": "breach-containment-env",
        "description": "Supply-chain breach containment simulation with deterministic graders.",
        "version": "1.0.0",
    }


@app.get("/schema")
def schema() -> Dict[str, Any]:
    return {
        "action": Action.model_json_schema(),
        "observation": Observation.model_json_schema(),
        "state": State.model_json_schema(),
    }


@app.get("/tasks")
def tasks() -> Dict[str, Any]:
    return {"tasks": [t.model_dump() for t in list_tasks()]}
