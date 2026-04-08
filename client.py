from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests

from models import Action, Observation, Reward, State


@dataclass
class StepResponse:
    observation: Observation
    reward: Reward
    done: bool
    info: Dict[str, Any]


class BreachContainmentEnvClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def reset(self, task_id: Optional[str] = None) -> Observation:
        payload: Dict[str, Any] = {}
        if task_id:
            payload["task_id"] = task_id
        response = requests.post(f"{self.base_url}/reset", json=payload, timeout=30)
        response.raise_for_status()
        return Observation(**response.json())

    def step(self, action: Action) -> StepResponse:
        response = requests.post(
            f"{self.base_url}/step",
            json={"action": action.model_dump()},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        return StepResponse(
            observation=Observation(**data["observation"]),
            reward=Reward(**data["reward"]),
            done=bool(data["done"]),
            info=dict(data.get("info", {})),
        )

    def state(self) -> State:
        response = requests.get(f"{self.base_url}/state", timeout=30)
        response.raise_for_status()
        return State(**response.json())
