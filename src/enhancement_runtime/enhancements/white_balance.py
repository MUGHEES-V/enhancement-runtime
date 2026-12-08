"""STAND-IN: a grey-world white balance.

This is a simple NumPy and Pillow enhancement written to exercise the runtime.
It is not a product-quality enhancement and uses no model. The grey-world idea
(the average colour of a scene should be grey) is wrong for any scene that is
mostly one colour.
"""

from __future__ import annotations

import numpy as np
from PIL import Image
from pydantic import Field

from ..base import Enhancement, Params, Plan


class WhiteBalanceParams(Params):
    threshold: float = Field(0.03, ge=0, le=0.5, description="Largest channel gain change below which the photo is left alone.")
    max_gain: float = Field(2.0, ge=1, le=4, description="No channel is scaled by more than this, or by less than its inverse.")


class WhiteBalance(Enhancement):
    name = "white_balance"
    description = "Stand-in. Grey-world gains per channel. Unchanged when the colour cast is under a threshold."
    Params = WhiteBalanceParams

    def compute(self, image: Image.Image, params: WhiteBalanceParams) -> Plan:
        means = np.asarray(image, dtype=np.float64).reshape(-1, 3).mean(axis=0)
        if means.mean() < 1.0:
            return Plan(unchanged=True, reason="The photo is almost black, so no cast can be measured.")
        gains = np.clip(means.mean() / np.maximum(means, 1e-6), 1 / params.max_gain, params.max_gain)
        cast = float(np.abs(gains - 1).max())
        details = {"gains": [round(float(g), 4) for g in gains], "cast": round(cast, 4)}
        if cast < params.threshold:
            return Plan(unchanged=True, reason="The colour cast is under the threshold.", details=details)
        return Plan(unchanged=False, reason="Scale the channels so their averages match.", details=details)

    def apply(self, image: Image.Image, plan: Plan) -> Image.Image:
        gains = np.asarray(plan.details["gains"], dtype=np.float32)
        out = np.clip(np.asarray(image, dtype=np.float32) * gains, 0, 255)
        return Image.fromarray(out.round().astype(np.uint8), "RGB")
