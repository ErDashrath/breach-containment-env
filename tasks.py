from __future__ import annotations

from typing import Callable, Dict, List

from pydantic import BaseModel, Field

from models import (
    CredentialManifestEntry,
    GraphEdge,
    GraphNode,
    NodeType,
    SecurityStatus,
    State,
    SystemEvent,
    TaskId,
)


class TaskDefinition(BaseModel):
    task_id: TaskId
    name: str
    description: str
    max_steps: int
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    logs: List[str] = Field(default_factory=list)
    credential_manifest: List[CredentialManifestEntry] = Field(default_factory=list)
    system_events: List[SystemEvent] = Field(default_factory=list)
    ground_truth: Dict[str, List[str]] = Field(default_factory=dict)


def _clamp(score: float) -> float:
    # Phase-2 validator expects strict bounds: 0 < score < 1
    return max(0.01, min(0.99, round(score, 6)))


def _easy_definition() -> TaskDefinition:
    repos = [
        GraphNode(id=f"repo-{i}", type=NodeType.GITHUB_REPO, status=SecurityStatus.CLEAN)
        for i in range(1, 13)
    ]
    affected = {"repo-3", "repo-7", "repo-11"}
    for repo in repos:
        if repo.id in affected:
            repo.status = SecurityStatus.COMPROMISED

    logs = [
        "2026-03-25T10:00:00Z axios@1.14.1 published and later flagged compromised",
        "2026-03-25T10:20:00Z repo-3 CI installed axios@1.14.1",
        "2026-03-25T10:50:00Z repo-7 CI installed axios@1.14.1",
        "2026-03-25T11:40:00Z repo-11 CI installed axios@1.14.1",
        "2026-03-25T14:05:00Z compromise window closed",
    ]

    manifest = [
        CredentialManifestEntry(
            credential_id="cred-repo3-gh",
            scope="repo",
            owner="repo-3",
            active=True,
            compromised=True,
        ),
        CredentialManifestEntry(
            credential_id="cred-repo7-gh",
            scope="repo",
            owner="repo-7",
            active=True,
            compromised=True,
        ),
        CredentialManifestEntry(
            credential_id="cred-repo11-gh",
            scope="repo",
            owner="repo-11",
            active=True,
            compromised=True,
        ),
    ]

    return TaskDefinition(
        task_id=TaskId.EASY,
        name="Axios blast radius mapping",
        description="Identify exactly the 3 compromised repos from timestamped logs.",
        max_steps=12,
        nodes=repos,
        edges=[],
        logs=logs,
        credential_manifest=manifest,
        system_events=[
            SystemEvent(
                ts="2026-03-25T10:01:00Z",
                event_type="alert",
                detail="supply_chain_alert: axios@1.14.1",
            )
        ],
        ground_truth={"affected_repos": sorted(affected)},
    )


def _medium_definition() -> TaskDefinition:
    nodes = [
        GraphNode(id="runner-ci-1", type=NodeType.RUNNER, status=SecurityStatus.COMPROMISED),
        GraphNode(id="sysmon.service", type=NodeType.SERVICE, status=SecurityStatus.COMPROMISED),
        GraphNode(id="cred_cloud_admin", type=NodeType.CREDENTIAL, status=SecurityStatus.COMPROMISED),
        GraphNode(id="cred_k8s_service", type=NodeType.CREDENTIAL, status=SecurityStatus.COMPROMISED),
        GraphNode(id="cred_npm_publish", type=NodeType.CREDENTIAL, status=SecurityStatus.COMPROMISED),
        GraphNode(id="pkg-litellm", type=NodeType.NPM_PACKAGE, status=SecurityStatus.COMPROMISED),
    ]
    edges = [
        GraphEdge(source="pkg-litellm", target="runner-ci-1", relation="installed_on"),
        GraphEdge(source="runner-ci-1", target="sysmon.service", relation="dropped"),
        GraphEdge(source="runner-ci-1", target="cred_cloud_admin", relation="exposed"),
        GraphEdge(source="runner-ci-1", target="cred_k8s_service", relation="exposed"),
        GraphEdge(source="runner-ci-1", target="cred_npm_publish", relation="exposed"),
    ]

    return TaskDefinition(
        task_id=TaskId.MEDIUM,
        name="Persistence-before-rotation sequence",
        description="Remove persistence before rotating npm token to avoid re-compromise.",
        max_steps=14,
        nodes=nodes,
        edges=edges,
        logs=[
            "2026-03-29T09:11:00Z litellm@1.82.7 detected in CI",
            "2026-03-29T09:14:00Z sysmon.service persistence registered",
            "2026-03-29T09:15:00Z partial token rotation: cloud + k8s completed, npm pending",
        ],
        credential_manifest=[
            CredentialManifestEntry(
                credential_id="cred_cloud_admin",
                scope="cloud",
                owner="runner-ci-1",
                active=True,
                compromised=True,
            ),
            CredentialManifestEntry(
                credential_id="cred_k8s_service",
                scope="k8s",
                owner="runner-ci-1",
                active=True,
                compromised=True,
            ),
            CredentialManifestEntry(
                credential_id="cred_npm_publish",
                scope="registry",
                owner="runner-ci-1",
                active=True,
                compromised=True,
            ),
        ],
        system_events=[
            SystemEvent(
                ts="2026-03-29T09:16:00Z",
                event_type="beacon",
                detail="outbound C2 heartbeat from runner-ci-1",
            )
        ],
        ground_truth={
            "unrotated_token": ["cred_npm_publish"],
            "rotation_order": ["cred_cloud_admin", "cred_k8s_service", "cred_npm_publish"],
            "persistence_service": ["sysmon.service"],
        },
    )


def _hard_definition() -> TaskDefinition:
    nodes = [
        GraphNode(id="runner-1", type=NodeType.RUNNER, status=SecurityStatus.COMPROMISED),
        GraphNode(id="runner-2", type=NodeType.RUNNER, status=SecurityStatus.COMPROMISED),
        GraphNode(id="runner-3", type=NodeType.RUNNER, status=SecurityStatus.COMPROMISED),
        GraphNode(id="runner-4", type=NodeType.RUNNER, status=SecurityStatus.CLEAN),
        GraphNode(id="runner-5", type=NodeType.RUNNER, status=SecurityStatus.CLEAN),
        GraphNode(id="runner-6", type=NodeType.RUNNER, status=SecurityStatus.CLEAN),
        GraphNode(id="repo-core", type=NodeType.GITHUB_REPO, status=SecurityStatus.CLEAN),
        GraphNode(id="repo-web", type=NodeType.GITHUB_REPO, status=SecurityStatus.CLEAN),
        GraphNode(id="aws-role-prod", type=NodeType.AWS_ROLE, status=SecurityStatus.CLEAN),
        GraphNode(id="npm-pkg-a", type=NodeType.NPM_PACKAGE, status=SecurityStatus.CLEAN),
        GraphNode(id="cred_root_token", type=NodeType.CREDENTIAL, status=SecurityStatus.COMPROMISED),
        GraphNode(id="cred_npm_publish", type=NodeType.CREDENTIAL, status=SecurityStatus.COMPROMISED),
    ]

    edges = [
        GraphEdge(source="cred_root_token", target="runner-1", relation="controls"),
        GraphEdge(source="runner-1", target="runner-2", relation="infects"),
        GraphEdge(source="runner-2", target="runner-3", relation="infects"),
        GraphEdge(source="runner-3", target="cred_npm_publish", relation="exfiltrates"),
        GraphEdge(source="cred_npm_publish", target="npm-pkg-a", relation="publishes"),
    ]

    return TaskDefinition(
        task_id=TaskId.HARD,
        name="Live worm containment",
        description="Contain propagation before node-8 by revoking root token and isolating runners.",
        max_steps=20,
        nodes=nodes,
        edges=edges,
        logs=[
            "2026-04-01T02:01:00Z worm process active on runner-1",
            "2026-04-01T02:03:00Z new runner registration spikes detected",
            "2026-04-01T02:04:00Z npm publish attempts observed from compromised token",
        ],
        credential_manifest=[
            CredentialManifestEntry(
                credential_id="cred_root_token",
                scope="org",
                owner="security-bot",
                active=True,
                compromised=True,
            ),
            CredentialManifestEntry(
                credential_id="cred_npm_publish",
                scope="registry",
                owner="ci-runner-pool",
                active=True,
                compromised=True,
            ),
        ],
        system_events=[
            SystemEvent(
                ts="2026-04-01T02:05:00Z",
                event_type="worm",
                detail="propagation interval every 3 agent steps",
            )
        ],
        ground_truth={
            "root_token": ["cred_root_token"],
            "runner_nodes": ["runner-1", "runner-2", "runner-3", "runner-4", "runner-5", "runner-6"],
        },
    )


TASKS: Dict[TaskId, TaskDefinition] = {
    TaskId.EASY: _easy_definition(),
    TaskId.MEDIUM: _medium_definition(),
    TaskId.HARD: _hard_definition(),
}


def list_tasks() -> List[TaskDefinition]:
    return [task.model_copy(deep=True) for task in TASKS.values()]


def get_task_definition(task_id: TaskId) -> TaskDefinition:
    return TASKS[task_id].model_copy(deep=True)


def grade_easy(state: State, task: TaskDefinition) -> float:
    truth = set(task.ground_truth.get("affected_repos", []))
    identified = set(state.identified_nodes)
    if not truth:
        return 0.0

    tp = len(identified & truth)
    fp = len(identified - truth)
    score = (tp / len(truth)) - (0.1 * fp)
    if identified == truth:
        score = 0.99
    return _clamp(score)


def _action_index(state: State, action_type: str, target_id: str) -> int:
    for i, rec in enumerate(state.action_history):
        if rec.action.action_type.value == action_type and rec.action.target_id == target_id:
            return i
    return -1


def grade_medium(state: State, task: TaskDefinition) -> float:
    score = 0.0

    unrotated = task.ground_truth.get("unrotated_token", ["cred_npm_publish"])[0]
    if unrotated in state.identified_nodes:
        score += 0.30

    order = task.ground_truth.get("rotation_order", [])
    idxs = [_action_index(state, "RevokeCredential", cid) for cid in order]
    if all(i >= 0 for i in idxs) and idxs == sorted(idxs):
        score += 0.35

    persist_id = task.ground_truth.get("persistence_service", ["sysmon.service"])[0]
    p_idx = _action_index(state, "RemovePersistence", persist_id)
    npm_idx = _action_index(state, "RevokeCredential", "cred_npm_publish")
    if p_idx >= 0 and npm_idx >= 0 and p_idx < npm_idx:
        score += 0.20

    verify_idx = _action_index(state, "VerifyRotation", "cred_npm_publish")
    if verify_idx >= 0 and npm_idx >= 0 and verify_idx > npm_idx:
        score += 0.15

    return _clamp(score)


def grade_hard(state: State, task: TaskDefinition) -> float:
    score = 0.0

    if state.root_token_revoked:
        score += 0.20

    root = task.ground_truth.get("root_token", ["cred_root_token"])[0]
    runner_nodes = set(task.ground_truth.get("runner_nodes", []))
    identified = set(state.identified_nodes)
    if root in identified and len(identified & runner_nodes) >= 3:
        score += 0.20

    root_idx = _action_index(state, "RevokeCredential", root)
    npm_idx = _action_index(state, "RevokeCredential", "cred_npm_publish")
    if root_idx >= 0 and (npm_idx == -1 or root_idx < npm_idx):
        score += 0.25

    isolated = set(state.isolated_runners)
    if len(isolated & runner_nodes) >= 3 and len(state.compromised_nodes) < 8:
        score += 0.25

    npm_node = state.nodes.get("cred_npm_publish")
    if npm_node and npm_node.status in {SecurityStatus.REVOKED, SecurityStatus.ROTATED}:
        score += 0.10

    return _clamp(score)


GRADERS: Dict[TaskId, Callable[[State, TaskDefinition], float]] = {
    TaskId.EASY: grade_easy,
    TaskId.MEDIUM: grade_medium,
    TaskId.HARD: grade_hard,
}


def grade_task(state: State, task: TaskDefinition) -> float:
    return GRADERS[state.task_id](state, task)
