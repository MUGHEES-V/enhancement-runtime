"""The CI smoke script, checked against the in-process app so a mistake in it shows up here."""

import base64
import importlib.util
import io
import pathlib

from fastapi.testclient import TestClient
from PIL import Image

from enhancement_runtime import Service, Settings
from enhancement_runtime.http_app import create_app

spec = importlib.util.spec_from_file_location(
    "smoke_test", pathlib.Path(__file__).resolve().parents[1] / "tools" / "smoke_test.py"
)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


def test_hand_written_png_is_a_valid_picture():
    img = Image.open(io.BytesIO(smoke.low_contrast_png()))
    img.load()
    assert img.size == (16, 16) and img.mode == "RGB"
    assert img.getpixel((0, 0)) == (100, 100, 100) and img.getpixel((15, 3)) == (145, 145, 145)


def test_the_smoke_check_accepts_a_real_answer_and_rejects_a_wrong_one():
    client = TestClient(create_app(Service(Settings())))
    payload = {"enhancement": "contrast", "image_base64": base64.b64encode(smoke.low_contrast_png()).decode()}
    answer = client.post("/enhance", json=payload).json()
    assert smoke.check(answer) == []

    wrong = dict(answer, changed=False, enhancement="straighten")
    assert len(smoke.check(wrong)) == 2
    assert smoke.check({"error": {}})  # an error body fails
