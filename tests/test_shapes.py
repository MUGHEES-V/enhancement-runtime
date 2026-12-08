"""The serving shapes: routes, request validation and response content."""

import base64
import json

import pytest
from fastapi.testclient import TestClient

from enhancement_runtime import Service, Settings, default_registry
from enhancement_runtime.http_app import create_app
from enhancement_runtime.lambda_handler import make_handler
from enhancement_runtime.sagemaker_app import create_app as create_sagemaker_app
from helpers import SHAPES, Shape, changing_case, decode_image, png_b64, request_for, scene

NAMES = default_registry.names()


def test_health(make_shape):
    assert make_shape().health() == (200, {"status": "ok"})


@pytest.mark.parametrize("name", NAMES)
def test_response_carries_everything_the_contract_promises(make_shape, name):
    img, params = changing_case(name)
    status, body = make_shape().post(request_for(name, (img, params)))
    assert status == 200
    assert body["enhancement"] == name
    assert body["changed"] is True
    assert body["plan"]["unchanged"] is False and body["plan"]["reason"]
    assert set(body["timings_ms"]) == {"decode", "compute", "apply", "encode", "total"}
    assert body["timings_ms"]["total"] >= body["timings_ms"]["compute"]
    assert body["request_id"]
    out = decode_image(body["image_base64"])
    assert out.size == (body["width"], body["height"]) == img.size
    assert out.tobytes() != img.convert("RGB").tobytes()


def test_the_three_shapes_agree(registered):
    answers = []
    for kind in SHAPES:
        shape = Shape(kind, Service(Settings()))
        _, body = shape.post(request_for("contrast", changing_case("contrast")))
        body.pop("request_id")
        body.pop("timings_ms")
        answers.append(body)
    assert answers[0] == answers[1] == answers[2]


def test_jpeg_output(make_shape):
    payload = request_for("contrast", changing_case("contrast"))
    payload["output_format"] = "jpeg"
    status, body = make_shape().post(payload)
    assert status == 200 and body["image_format"] == "jpeg"
    assert base64.b64decode(body["image_base64"])[:2] == b"\xff\xd8"


def test_a_photo_with_alpha_and_a_palette_photo_are_accepted(make_shape):
    shape = make_shape()
    for mode in ("RGBA", "P", "L"):
        status, body = shape.post(
            {"enhancement": "contrast", "image_base64": png_b64(scene().convert(mode)), "plan_only": True}
        )
        assert status == 200, mode


@pytest.mark.parametrize(
    "payload, field",
    [
        ({"enhancement": "contrast"}, "image_base64 or image_path"),
        ({"enhancement": "contrast", "image_base64": "AAAA", "image_path": "x.png"}, "image_base64 or image_path"),
        ({"image_base64": "AAAA"}, "enhancement"),
        ({"enhancement": "contrast", "image_base64": "AAAA", "plan_only": "maybe"}, "plan_only"),
        ({"enhancement": "contrast", "image_base64": "AAAA", "output_format": "gif"}, "output_format"),
        ({"enhancement": "contrast", "image_base64": "AAAA", "params": [1]}, "params"),
        ({"enhancement": "contrast", "image_base64": "AAAA", "extra": 1}, "extra"),
    ],
)
def test_bad_requests_are_422_with_the_field(make_shape, payload, field):
    status, body = make_shape().post(payload)
    assert status == 422
    assert body["error"]["field"] == field


def test_local_paths_are_refused_by_the_servers(make_shape, tmp_path):
    path = tmp_path / "a.png"
    scene().save(path)
    status, body = make_shape().post({"enhancement": "contrast", "image_path": str(path)})
    assert status == 422
    assert body["error"]["field"] == "image_path"


@pytest.mark.parametrize("raw", ["{not json", "", "[1, 2]", '"text"'])
def test_bad_json_bodies_are_400(make_shape, raw):
    status, body = make_shape().post_raw(raw)
    assert status == 400
    assert body["error"]["code"] == "invalid_json"


def test_listing_names_enhancements_and_their_parameter_schemas():
    client = TestClient(create_app(Service(Settings())))
    r = client.get("/enhancements")
    assert r.status_code == 200
    items = {i["name"]: i for i in r.json()["enhancements"]}
    assert {"contrast", "white_balance", "straighten"} <= set(items)
    props = items["contrast"]["params_schema"]["properties"]
    assert props["low_percentile"]["maximum"] == 20
    assert items["straighten"]["description"].startswith("Stand-in")


def test_lambda_listing_and_health():
    handler = make_handler(Service(Settings()))
    out = handler({"httpMethod": "GET", "path": "/prod/enhancements"}, None)
    assert out["statusCode"] == 200
    assert "contrast" in [i["name"] for i in json.loads(out["body"])["enhancements"]]
    assert handler({"httpMethod": "GET", "rawPath": "/health"}, None)["statusCode"] == 200


def test_lambda_accepts_http_api_v2_style_and_base64_bodies():
    handler = make_handler(Service(Settings()))
    body = json.dumps(request_for("contrast", changing_case("contrast")))
    event = {
        "requestContext": {"http": {"method": "POST"}},
        "rawPath": "/enhance",
        "headers": {},
        "body": base64.b64encode(body.encode()).decode(),
        "isBase64Encoded": True,
    }
    out = handler(event, None)
    assert out["statusCode"] == 200
    assert out["headers"]["content-type"] == "application/json"
    assert json.loads(out["body"])["changed"] is True


def test_lambda_rejects_other_methods_and_missing_body():
    handler = make_handler(Service(Settings()))
    assert handler({"httpMethod": "PUT", "path": "/enhance"}, None)["statusCode"] == 405
    assert handler({"httpMethod": "POST", "path": "/enhance", "body": None}, None)["statusCode"] == 400


def test_module_level_lambda_handler_builds_its_service_from_the_environment(monkeypatch):
    import enhancement_runtime.lambda_handler as lh

    monkeypatch.setattr(lh, "_service", None)
    monkeypatch.setenv("ENHANCE_API_KEY", "k")
    out = lh.handler({"httpMethod": "POST", "path": "/enhance", "body": "{}"}, None)
    assert out["statusCode"] == 401
    monkeypatch.setattr(lh, "_service", None)


def test_sagemaker_ping_and_invocations_are_the_only_routes():
    client = TestClient(create_sagemaker_app(Service(Settings())))
    assert client.get("/ping").status_code == 200
    assert client.get("/health").status_code == 404
    assert client.post("/enhance", content="{}").status_code == 404
