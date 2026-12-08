"""STAND-IN: straighten by a given or an estimated angle.

This is a simple NumPy and Pillow enhancement written to exercise the runtime.
It is not a product-quality enhancement and uses no model. The estimate looks
for the rotation that makes horizontal edges line up in rows, so it needs
visible horizontal structure and can be fooled by a scene without any.
"""

from __future__ import annotations

import numpy as np
from PIL import Image
from pydantic import Field

from ..base import Enhancement, Params, Plan

_STEP = 0.5  # degrees between candidate angles
_THUMB = 200  # longest side of the picture used for the search


class StraightenParams(Params):
    angle_degrees: float | None = Field(
        None, ge=-45, le=45, description="Rotate by this much, counter-clockwise. When absent the angle is estimated."
    )
    min_angle: float = Field(1.0, ge=0, le=10, description="Angles smaller than this (in degrees) leave the photo unchanged.")
    search_degrees: float = Field(10.0, ge=1, le=45, description="How far either way the estimate looks.")


def estimate_angle(image: Image.Image, search_degrees: float) -> float:
    """Return the counter-clockwise rotation, in degrees, that best levels horizontal edges."""
    thumb = image.convert("L")
    thumb.thumbnail((_THUMB, _THUMB))
    w, h = thumb.size
    box = (int(w * 0.15), int(h * 0.15), int(w * 0.85), int(h * 0.85))  # drops the corners the rotation fills
    steps = int(search_degrees / _STEP)
    candidates = [0.0]
    for i in range(1, steps + 1):
        candidates += [i * _STEP, -i * _STEP]  # nearest to zero first, so ties go to the smaller angle
    best_angle, best_score = 0.0, -1.0
    for angle in candidates:
        rotated = thumb.rotate(angle, resample=Image.BILINEAR).crop(box)
        edges = np.abs(np.diff(np.asarray(rotated, dtype=np.float32), axis=0))
        score = float(edges.sum(axis=1).var())
        if score > best_score + 1e-9:
            best_angle, best_score = angle, score
    return best_angle


class Straighten(Enhancement):
    name = "straighten"
    description = "Stand-in. Rotate by a given or estimated angle. Unchanged when the angle is under a threshold."
    Params = StraightenParams

    def compute(self, image: Image.Image, params: StraightenParams) -> Plan:
        if params.angle_degrees is None:
            angle, source = estimate_angle(image, params.search_degrees), "estimated"
        else:
            angle, source = params.angle_degrees, "given"
        small = image.resize((1, 1), Image.BOX)
        fill = [int(v) for v in small.getpixel((0, 0))]
        details = {"angle_degrees": angle, "source": source, "fill": fill}
        if abs(angle) < params.min_angle:
            return Plan(unchanged=True, reason=f"The {source} angle is under the {params.min_angle:g} degree limit.", details=details)
        return Plan(unchanged=False, reason=f"Rotate by {angle:g} degrees ({source}).", details=details)

    def apply(self, image: Image.Image, plan: Plan) -> Image.Image:
        return image.rotate(
            plan.details["angle_degrees"],
            resample=Image.BICUBIC,
            fillcolor=tuple(plan.details["fill"]),
        )
