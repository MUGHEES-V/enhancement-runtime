"""A new enhancement defined in a test needs no change to the runner or the servers."""

import pytest
from PIL import ImageOps

from enhancement_runtime import Enhancement, Params, Plan, Registry, default_registry
from pydantic import Field

from helpers import decode_image, png_b64, scene


class InvertParams(Params):
    strength: float = Field(1.0, ge=0, le=1)


class Invert(Enhancement):
    name = "invert_for_test"
    description = "Defined inside a test."
    Params = InvertParams

    def compute(self, image, params):
        return Plan(unchanged=params.strength == 0, reason="invert", details={})

    def apply(self, image, plan):
        return ImageOps.invert(image)


def test_builtins_are_registered():
    assert {"contrast", "white_balance", "straighten"} <= set(default_registry.names())


def test_a_new_enhancement_runs_on_every_shape(make_shape, registered):
    registered(Invert)
    shape = make_shape()
    img = scene()
    status, body = shape.post({"enhancement": "invert_for_test", "image_base64": png_b64(img)})
    assert status == 200
    assert body["enhancement"] == "invert_for_test" and body["changed"] is True
    assert decode_image(body["image_base64"]).tobytes() == ImageOps.invert(img).tobytes()


def test_a_new_enhancement_gets_the_shared_error_handling(make_shape, registered):
    registered(Invert)
    shape = make_shape()
    status, body = shape.post(
        {"enhancement": "invert_for_test", "image_base64": png_b64(scene()), "params": {"strength": 5}}
    )
    assert status == 422
    assert body["error"]["field"] == "params.strength"


def test_a_new_enhancement_is_listed_with_its_schema(registered):
    registered(Invert)
    listed = {item["name"]: item for item in default_registry.describe()}
    assert listed["invert_for_test"]["params_schema"]["properties"]["strength"]["maximum"] == 1


def test_the_enhancement_is_gone_after_the_test():
    assert "invert_for_test" not in default_registry.names()


def test_duplicate_and_nameless_registration_are_refused():
    reg = Registry()
    reg.register(Invert)
    with pytest.raises(ValueError):
        reg.register(Invert)

    class Nameless(Enhancement):
        def compute(self, image, params): ...
        def apply(self, image, plan): ...

    with pytest.raises(ValueError):
        reg.register(Nameless)


def test_register_works_as_a_decorator():
    reg = Registry()

    @reg.register
    class Another(Invert):
        name = "another"

    assert reg.names() == ["another"]
    assert Another.name == "another"
