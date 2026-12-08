"""Errors are handled once, in the runtime. These run against every registered enhancement."""

import base64
import time

import pytest

from enhancement_runtime import Settings, default_registry
from helpers import changing_case, png_b64, request_for, scene, unchanged_case

NAMES = default_registry.names()

BAD_VALUE = {  # one out-of-range value per built-in, and the field it should name
    "contrast": {"low_percentile": 50},
    "white_balance": {"threshold": 9},
    "straighten": {"angle_degrees": 90},
}


@pytest.mark.parametrize("name", NAMES)
def test_undecodable_image(make_shape, name):
    shape = make_shape()
    bad = base64.b64encode(b"this is not a picture").decode()
    status, body = shape.post({"enhancement": name, "image_base64": bad})
    assert status == 400
    assert body["error"]["code"] == "undecodable_image"
    assert body["error"]["request_id"]


@pytest.mark.parametrize("name", NAMES)
def test_invalid_base64(make_shape, name):
    status, body = make_shape().post({"enhancement": name, "image_base64": "%%%not base64%%%"})
    assert status == 400 and body["error"]["code"] == "undecodable_image"


@pytest.mark.parametrize("name", NAMES)
def test_image_too_large(make_shape, name):
    shape = make_shape(Settings(max_pixels=100))
    status, body = shape.post(request_for(name, unchanged_case(name)))  # 160 x 100 pixels
    assert status == 413
    assert body["error"]["code"] == "image_too_large"


@pytest.mark.parametrize("name", NAMES)
def test_image_at_the_limit_is_accepted(make_shape, name):
    shape = make_shape(Settings(max_pixels=160 * 100))
    status, _ = shape.post(request_for(name, unchanged_case(name)))
    assert status == 200


def test_unknown_enhancement(make_shape):
    status, body = make_shape().post({"enhancement": "no_such_thing", "image_base64": png_b64(scene())})
    assert status == 404
    assert body["error"]["code"] == "unknown_enhancement"
    assert "contrast" in body["error"]["message"]


@pytest.mark.parametrize("name", NAMES)
def test_bad_parameter_value_names_the_field(make_shape, name):
    (field, value), = BAD_VALUE[name].items()
    payload = request_for(name, unchanged_case(name))
    payload["params"] = {field: value}
    status, body = make_shape().post(payload)
    assert status == 422
    assert body["error"]["field"] == f"params.{field}"
    assert field in body["error"]["message"]


@pytest.mark.parametrize("name", NAMES)
def test_unknown_parameter_is_refused(make_shape, name):
    payload = request_for(name, unchanged_case(name))
    payload["params"] = {"colour_of_the_moon": 1}
    status, body = make_shape().post(payload)
    assert status == 422
    assert body["error"]["field"] == "params.colour_of_the_moon"


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("step", ["compute", "apply"])
def test_an_enhancement_that_raises_gives_500_with_a_request_id(make_shape, monkeypatch, name, step):
    def boom(self, *args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(default_registry.get(name), step, boom)
    status, body = make_shape().post(request_for(name, changing_case(name)))
    text = str(body)
    assert status == 500
    assert body["error"]["code"] == "internal_error"
    rid = body["error"]["request_id"]
    assert rid and rid in body["error"]["message"]
    assert "secret internal detail" not in text
    assert "Traceback" not in text and "RuntimeError" not in text


@pytest.mark.parametrize("name", NAMES)
def test_a_plan_of_the_wrong_type_is_a_500_not_a_crash(make_shape, monkeypatch, name):
    monkeypatch.setattr(default_registry.get(name), "compute", lambda self, image, params: {"unchanged": True})
    status, body = make_shape().post(request_for(name, unchanged_case(name)))
    assert status == 500 and body["error"]["request_id"]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("step", ["compute", "apply"])
def test_time_budget(make_shape, monkeypatch, name, step):
    cls = default_registry.get(name)
    original = getattr(cls, step)

    def slow(self, *args, **kwargs):
        time.sleep(0.6)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(cls, step, slow)
    shape = make_shape(Settings(time_budget_s=0.1))
    started = time.perf_counter()
    status, body = shape.post(request_for(name, changing_case(name)))
    assert status == 504
    assert body["error"]["code"] == "timeout"
    assert time.perf_counter() - started < 0.5  # answered at the budget, not when the work ended


@pytest.mark.parametrize("name", NAMES)
def test_a_fast_request_inside_the_budget_succeeds(make_shape, name):
    status, body = make_shape(Settings(time_budget_s=10)).post(request_for(name, changing_case(name)))
    assert status == 200 and body["changed"] is True
