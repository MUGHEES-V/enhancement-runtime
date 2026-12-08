"""STAND-IN: a percentile contrast stretch.

This is a simple NumPy and Pillow enhancement written to exercise the runtime.
It is not a product-quality enhancement and uses no model.
"""

from __future__ import annotations

import numpy as np
from PIL import Image
from pydantic import Field

from ..base import Enhancement, Params, Plan


class ContrastParams(Params):
    low_percentile: float = Field(1.0, ge=0, le=20, description="Brightness percentile that becomes black.")
    high_percentile: float = Field(99.0, ge=80, le=100, description="Brightness percentile that becomes white.")
    tolerance: float = Field(
        8.0, ge=0, le=60, description="Grey levels of slack at each end before the photo counts as already spanning the range."
    )


class Contrast(Enhancement):
    name = "contrast"
    description = "Stand-in. Linear stretch between two brightness percentiles. Unchanged when the photo already spans the range."
    Params = ContrastParams

    def compute(self, image: Image.Image, params: ContrastParams) -> Plan:
        luma = np.asarray(image.convert("L"))
        lo, hi = (float(v) for v in np.percentile(luma, [params.low_percentile, params.high_percentile]))
        details = {"low": round(lo, 2), "high": round(hi, 2)}
        if hi - lo < 1.0:
            return Plan(unchanged=True, reason="The photo is flat, so there is nothing to stretch.", details=details)
        if lo <= params.tolerance and hi >= 255 - params.tolerance:
            return Plan(unchanged=True, reason="The photo already spans the brightness range.", details=details)
        return Plan(unchanged=False, reason=f"Stretch brightness {lo:.0f}..{hi:.0f} to 0..255.", details=details)

    def apply(self, image: Image.Image, plan: Plan) -> Image.Image:
        lo, hi = plan.details["low"], plan.details["high"]
        data = np.asarray(image, dtype=np.float32)
        out = np.clip((data - lo) * (255.0 / (hi - lo)), 0, 255)
        return Image.fromarray(out.round().astype(np.uint8), "RGB")
