"""The optional API key: open when unset, 401 without it when set."""

import pytest

from enhancement_runtime import Service, Settings
from helpers import Shape, SHAPES, changing_case, request_for

PAYLOAD = request_for("contrast", changing_case("contrast"))


def test_servers_are_open_when_no_key_is_set(make_shape):
    status, _ = make_shape(Settings(api_key=None)).post(PAYLOAD)
    assert status == 200


@pytest.mark.parametrize("headers", [{}, {"x-api-key": "wrong"}, {"x-api-key": ""}])
def test_requests_without_the_key_get_401(make_shape, headers):
    status, body = make_shape(Settings(api_key="secret")).post(PAYLOAD, headers)
    assert status == 401
    assert body["error"]["code"] == "unauthorised"
    assert "secret" not in str(body)


def test_requests_with_the_key_succeed(make_shape):
    status, body = make_shape(Settings(api_key="secret")).post(PAYLOAD, {"x-api-key": "secret"})
    assert status == 200 and body["changed"] is True


def test_the_header_name_is_not_case_sensitive(make_shape):
    status, _ = make_shape(Settings(api_key="secret")).post(PAYLOAD, {"X-Api-Key": "secret"})
    assert status == 200


def test_the_key_is_checked_before_the_body_is_read(make_shape):
    status, body = make_shape(Settings(api_key="secret")).post_raw("{not json")
    assert status == 401


def test_health_stays_open(make_shape):
    assert make_shape(Settings(api_key="secret")).health()[0] == 200


@pytest.mark.parametrize("kind", ["http", "lambda"])
def test_listing_needs_the_key_too(kind):
    shape = Shape(kind, Service(Settings(api_key="secret")))
    assert shape.listing()[0] == 401
    assert shape.listing({"x-api-key": "secret"})[0] == 200


@pytest.mark.parametrize("kind", SHAPES)
def test_the_key_comes_from_the_environment(kind, monkeypatch):
    monkeypatch.setenv("ENHANCE_API_KEY", "from-env")
    shape = Shape(kind, Service())  # no settings given: read the environment
    assert shape.post(PAYLOAD)[0] == 401
    assert shape.post(PAYLOAD, {"x-api-key": "from-env"})[0] == 200
    monkeypatch.delenv("ENHANCE_API_KEY")
    assert Shape(kind, Service()).post(PAYLOAD)[0] == 200
