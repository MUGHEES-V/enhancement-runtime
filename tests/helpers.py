"""Small pictures drawn in code, and one way to talk to every serving shape."""

from __future__ import annotations

import base64
import io
import json

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from enhancement_runtime import Service
from enhancement_runtime.http_app import create_app as create_http_app
from enhancement_runtime.lambda_handler import make_handler
from enhancement_runtime.sagemaker_app import create_app as create_sagemaker_app

SHAPES = ["http", "sagemaker", "lambda"]


def scene(width: int = 160, height: int = 100) -> Image.Image:
    """A grey-toned picture with full-range brightness and plenty of horizontal edges."""
    img = Image.new("RGB", (width, height), (128, 128, 128))
    d = ImageDraw.Draw(img)
    for y in range(0, height, 10):  # horizontal bands of different greys
        v = 40 + (y * 7) % 180
        d.rectangle([0, y, width, y + 4], fill=(v, v, v))
    d.rectangle([10, 10, 60, 40], fill=(0, 0, 0))
    d.rectangle([80, 50, 140, 90], fill=(255, 255, 255))
    d.line([0, height // 2, width, height // 2], fill=(0, 0, 0), width=2)
    return img


def low_contrast(img: Image.Image) -> Image.Image:
    data = np.asarray(img, dtype=np.float32)
    return Image.fromarray((90 + data * (70 / 255)).astype(np.uint8), "RGB")


def tinted(img: Image.Image, gains=(1.35, 1.0, 0.7)) -> Image.Image:
    data = np.asarray(img, dtype=np.float32) * np.asarray(gains, dtype=np.float32)
    return Image.fromarray(np.clip(data, 0, 255).astype(np.uint8), "RGB")


def tilted(img: Image.Image, degrees: float) -> Image.Image:
    return img.rotate(degrees, resample=Image.BICUBIC, fillcolor=(128, 128, 128))


def png_b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def decode_image(b64: str) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


# One request that makes each built-in enhancement change the photo, and one that leaves it alone.
def changing_case(name: str) -> tuple[Image.Image, dict]:
    base = scene()
    return {
        "contrast": (low_contrast(base), {}),
        "white_balance": (tinted(base), {}),
        "straighten": (base, {"angle_degrees": 5.0}),
    }[name]


def unchanged_case(name: str) -> tuple[Image.Image, dict]:
    base = scene()
    return {
        "contrast": (base, {}),
        "white_balance": (base, {}),
        "straighten": (base, {"angle_degrees": 0.0}),
    }[name]


class Shape:
    """The same four calls against any serving shape. Each returns (status, parsed JSON)."""

    def __init__(self, kind: str, service: Service):
        self.kind = kind
        self.service = service
        if kind == "http":
            self.client = TestClient(create_http_app(service))
        elif kind == "sagemaker":
            self.client = TestClient(create_sagemaker_app(service))
        else:
            self.handler = make_handler(service)

    def post_raw(self, body: str, headers: dict | None = None):
        headers = headers or {}
        if self.kind == "lambda":
            out = self.handler({"httpMethod": "POST", "path": "/enhance", "headers": headers, "body": body}, None)
            return out["statusCode"], json.loads(out["body"])
        path = "/enhance" if self.kind == "http" else "/invocations"
        r = self.client.post(path, content=body, headers={"content-type": "application/json", **headers})
        return r.status_code, r.json()

    def post(self, payload: dict, headers: dict | None = None):
        return self.post_raw(json.dumps(payload), headers)

    def health(self):
        if self.kind == "lambda":
            out = self.handler({"httpMethod": "GET", "path": "/health"}, None)
            return out["statusCode"], json.loads(out["body"])
        r = self.client.get("/health" if self.kind == "http" else "/ping")
        return r.status_code, r.json()

    def listing(self, headers: dict | None = None):
        headers = headers or {}
        if self.kind == "lambda":
            out = self.handler({"httpMethod": "GET", "path": "/enhancements", "headers": headers}, None)
            return out["statusCode"], json.loads(out["body"])
        if self.kind == "sagemaker":
            raise NotImplementedError("the SageMaker shape has no listing route")
        r = self.client.get("/enhancements", headers=headers)
        return r.status_code, r.json()


def request_for(name: str, case) -> dict:
    img, params = case
    return {"enhancement": name, "image_base64": png_b64(img), "params": params}
