"""The contract every enhancement implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field


class Plan(BaseModel):
    """What an enhancement would change. Cheap to produce, safe to return to a client.

    unchanged: True when the photo needs nothing. The runner then skips apply.
    reason: one plain sentence saying why.
    details: JSON-friendly numbers that apply (and the client) can use.
    """

    unchanged: bool
    reason: str
    details: dict[str, Any] = Field(default_factory=dict)


class Params(BaseModel):
    """Base class for an enhancement's parameters. Unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")


class Enhancement(ABC):
    """One enhancement: decide what to do, then do it.

    Subclasses set `name`, `description` and, if they take parameters, `Params`.
    Instances are made fresh for each request, so they may keep state on self.
    """

    name: ClassVar[str]
    description: ClassVar[str]
    Params: ClassVar[type[Params]] = Params

    @abstractmethod
    def compute(self, image: Image.Image, params: Params) -> Plan:
        """Cheap step. Look at the RGB image and say what would change."""

    @abstractmethod
    def apply(self, image: Image.Image, plan: Plan) -> Image.Image:
        """Expensive step. Render the output from the plan. Not called when plan.unchanged."""
