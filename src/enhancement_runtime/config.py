"""Settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

API_KEY_VARIABLE = "ENHANCE_API_KEY"
MAX_PIXELS_VARIABLE = "ENHANCE_MAX_PIXELS"
TIME_BUDGET_VARIABLE = "ENHANCE_TIME_BUDGET_S"


@dataclass(frozen=True)
class Settings:
    """Runtime settings.

    api_key: when None the servers are open. When set, a request must send it
        in the x-api-key header.
    max_pixels: images with more pixels than this are refused (width times height).
    time_budget_s: seconds one request may spend in compute and apply.
    """

    api_key: str | None = None
    max_pixels: int = 25_000_000
    time_budget_s: float = 30.0

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environ is None else environ
        key = env.get(API_KEY_VARIABLE) or None
        max_pixels = int(env.get(MAX_PIXELS_VARIABLE, cls.max_pixels))
        budget = float(env.get(TIME_BUDGET_VARIABLE, cls.time_budget_s))
        if max_pixels < 1:
            raise ValueError(f"{MAX_PIXELS_VARIABLE} must be at least 1")
        if budget <= 0:
            raise ValueError(f"{TIME_BUDGET_VARIABLE} must be above 0")
        return cls(api_key=key, max_pixels=max_pixels, time_budget_s=budget)
