from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TaskId(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class NodeType(str, Enum):
    GITHUB_REPO = "github_repo"
    AWS_ROLE = "aws_role"
    NPM_PACKAGE = "npm_package"
    RUNNER = "runner"
    CREDENTIAL = "credential"
    SERVICE = "service"


class SecurityStatus(str, Enum):
    CLEAN = "clean"
    COMPROMISED = "compromised"
    ISOLATED = "isolated"
    REVOKED = "revoked"
    ROTATED = "rotated"
    REMOVED = "removed"


class ActionType(str, Enum):
    IDENTIFY_NODE = "IdentifyNode"
    REVOKE_CREDENTIAL = "RevokeCredential"
    ISOLATE_RUNNER = "IsolateRunner"
    VERIFY_ROTATION = "VerifyRotation"
    REMOVE_PERSISTENCE = "RemovePersistence"


class Action(BaseModel):
    action_type: ActionType
    target_id: str
    target_type: Optional[NodeType] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class GraphNode(BaseModel):
    id: str
    type: NodeType
    status: SecurityStatus = SecurityStatus.CLEAN
    metadata: Dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    source: str
    target: str
    relation: str


class CredentialManifestEntry(BaseModel):
    credential_id: str
    scope: str
    owner: str
    active: bool = True
    compromised: bool = False
    last_rotated: Optional[str] = None


class SystemEvent(BaseModel):
    ts: str
    event_type: str
    detail: str


class Observation(BaseModel):
    task_id: TaskId
    step: int
    logs: List[str] = Field(default_factory=list)
    credential_manifest: List[CredentialManifestEntry] = Field(default_factory=list)
    system_events: List[SystemEvent] = Field(default_factory=list)
    last_action_error: Optional[str] = None


class Reward(BaseModel):
    value: float = 0.0
    cumulative: float = 0.0
    score: float = 0.0
    reason: str = ""


class ActionRecord(BaseModel):
    step: int
    action: Action
    reward: float
    error: Optional[str] = None


class State(BaseModel):
    task_id: TaskId
    step_count: int = 0
    max_steps: int = 20
    nodes: Dict[str, GraphNode] = Field(default_factory=dict)
    edges: List[GraphEdge] = Field(default_factory=list)
    compromised_nodes: List[str] = Field(default_factory=list)
    identified_nodes: List[str] = Field(default_factory=list)
    isolated_runners: List[str] = Field(default_factory=list)
    revoked_credentials: List[str] = Field(default_factory=list)
    verified_rotations: List[str] = Field(default_factory=list)
    persistence_removed: bool = False
    root_token_revoked: bool = False
    done: bool = False
    total_reward: float = 0.0
    raw_score: float = 0.0
    final_score: float = 0.0
    last_action_error: Optional[str] = None
    action_history: List[ActionRecord] = Field(default_factory=list)


class StepResult(BaseModel):
    observation: Observation
    reward: Reward
    done: bool
    info: Dict[str, Any] = Field(default_factory=dict)
