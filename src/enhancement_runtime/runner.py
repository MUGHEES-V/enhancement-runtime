"""The runner: validate, compute, return early if unchanged, apply.

This is the only place that calls an enhancement. Every serving shape goes
through it, so a fix here is a fix for every enhancement.
"""

from __future__ import annotations

import base64
import binascii
import io
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .base import Plan
from .config import Settings
from .errors import RuntimeFailure
from .registry import Registry


class EnhanceRequest(BaseModel):
    """The request every shape accepts. Parameters are validated per enhancement later."""

    model_config = ConfigDict(extra="forbid")

    enhancement: str = Field(min_length=1)
    image_base64: str | None = None
    image_path: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    plan_only: bool = False
    output_format: Literal["png", "jpeg"] = "png"

    @model_validator(mode="after")
    def _one_image_source(self) -> "EnhanceRequest":
        if (self.image_base64 is None) == (self.image_path is None):
            raise ValueError("give exactly one of image_base64 or image_path")
        return self


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def _field_name(loc: tuple) -> str:
    return ".".join(str(part) for part in loc)


def _validation_failure(exc: ValidationError, prefix: str = "") -> RuntimeFailure:
    first = exc.errors()[0]
    field = _field_name(first["loc"]) or ("image_base64 or image_path" if not prefix else prefix)
    if prefix and first["loc"]:
        field = f"{prefix}.{field}"
    message = first["msg"].removeprefix("Value error, ")
    return RuntimeFailure(422, "invalid_request", f"{field}: {message}", field=field)


class Runner:
    def __init__(self, settings: Settings, registry: Registry, allow_paths: bool = False):
        self.settings = settings
        self.registry = registry
        self.allow_paths = allow_paths

    # -- steps -------------------------------------------------------------

    def _parse(self, payload: Any) -> EnhanceRequest:
        if not isinstance(payload, dict):
            raise RuntimeFailure(400, "invalid_json", "The request body must be a JSON object.")
        try:
            request = EnhanceRequest.model_validate(payload)
        except ValidationError as exc:
            raise _validation_failure(exc) from None
        if request.image_path is not None and not self.allow_paths:
            raise RuntimeFailure(
                422, "invalid_request", "image_path: local paths are not accepted by this server.", field="image_path"
            )
        return request

    def _read_bytes(self, request: EnhanceRequest) -> bytes:
        if request.image_path is not None:
            try:
                return Path(request.image_path).read_bytes()
            except OSError as exc:
                raise RuntimeFailure(
                    400, "unreadable_image_path", f"Could not read {request.image_path}: {exc.strerror}", field="image_path"
                ) from None
        try:
            return base64.b64decode(request.image_base64 or "", validate=True)
        except (binascii.Error, ValueError):
            raise RuntimeFailure(400, "undecodable_image", "image_base64 is not valid base64.", field="image_base64") from None

    def _decode(self, raw: bytes) -> Image.Image:
        too_large = RuntimeFailure(
            413, "image_too_large", f"The image has more than {self.settings.max_pixels} pixels.", field="image_base64"
        )
        try:
            image = Image.open(io.BytesIO(raw))
            width, height = image.size
            if width * height > self.settings.max_pixels:
                raise too_large
            image.load()
            return image.convert("RGB")
        except Image.DecompressionBombError:
            raise too_large from None
        except RuntimeFailure:
            raise
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError):
            raise RuntimeFailure(400, "undecodable_image", "The image could not be decoded.", field="image_base64") from None

    @staticmethod
    def _encode(image: Image.Image, fmt: str) -> str:
        buffer = io.BytesIO()
        if fmt == "jpeg":
            image.convert("RGB").save(buffer, format="JPEG", quality=92)
        else:
            image.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")

    # -- the contract ------------------------------------------------------

    def run(self, payload: Any, request_id: str | None = None) -> dict:
        """Handle one request. Returns the response dict or raises RuntimeFailure."""
        request_id = request_id or new_request_id()
        started = time.perf_counter()

        request = self._parse(payload)
        cls = self.registry.get(request.enhancement)
        try:
            params = cls.Params.model_validate(request.params)
        except ValidationError as exc:
            raise _validation_failure(exc, prefix="params") from None

        image = self._decode(self._read_bytes(request))
        decoded = time.perf_counter()

        outcome: dict[str, Any] = {}
        cancelled = threading.Event()

        def work() -> None:
            try:
                enhancement = cls()
                t0 = time.perf_counter()
                plan = enhancement.compute(image, params)
                if not isinstance(plan, Plan):
                    raise TypeError(f"{cls.name}.compute must return a Plan")
                outcome["plan"] = plan
                outcome["compute_ms"] = (time.perf_counter() - t0) * 1000

                result: Image.Image | None
                if request.plan_only:
                    result = None
                elif plan.unchanged:
                    result = image
                else:
                    if cancelled.is_set():
                        return
                    t1 = time.perf_counter()
                    result = enhancement.apply(image, plan)
                    if not isinstance(result, Image.Image):
                        raise TypeError(f"{cls.name}.apply must return a PIL image")
                    outcome["apply_ms"] = (time.perf_counter() - t1) * 1000
                if result is not None:
                    t2 = time.perf_counter()
                    outcome["image"] = self._encode(result, request.output_format)
                    outcome["size"] = result.size
                    outcome["encode_ms"] = (time.perf_counter() - t2) * 1000
                outcome["done"] = True
            except BaseException as exc:  # handed back to the calling thread
                outcome["error"] = exc

        worker = threading.Thread(target=work, name=f"enhance-{request_id}", daemon=True)
        worker.start()
        worker.join(self.settings.time_budget_s)
        if worker.is_alive():
            cancelled.set()
            raise RuntimeFailure(
                504, "timeout", f"The request used more than its {self.settings.time_budget_s:g} second budget."
            )
        if "error" in outcome:
            raise outcome["error"]

        plan: Plan = outcome["plan"]
        total = (time.perf_counter() - started) * 1000
        return {
            "request_id": request_id,
            "enhancement": cls.name,
            "changed": bool(outcome.get("image") is not None and not plan.unchanged),
            "plan_only": request.plan_only,
            "plan": plan.model_dump(mode="json"),
            "timings_ms": {
                "decode": round((decoded - started) * 1000, 2),
                "compute": round(outcome["compute_ms"], 2),
                "apply": round(outcome["apply_ms"], 2) if "apply_ms" in outcome else None,
                "encode": round(outcome["encode_ms"], 2) if "encode_ms" in outcome else None,
                "total": round(total, 2),
            },
            "image_base64": outcome.get("image"),
            "image_format": request.output_format if "image" in outcome else None,
            "width": outcome["size"][0] if "size" in outcome else None,
            "height": outcome["size"][1] if "size" in outcome else None,
        }
