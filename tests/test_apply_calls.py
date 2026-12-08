"""apply is the expensive step. Count its calls to prove when it is skipped, on every shape."""

import pytest

from enhancement_runtime import Enhancement, Params, Plan, default_registry
from helpers import changing_case, png_b64, request_for, scene, unchanged_case

NAMES = default_registry.names()


@pytest.fixture
def apply_calls(monkeypatch):
    """Wrap apply on every built-in so each call is counted."""
    counts = {name: 0 for name in NAMES}
    for name in NAMES:
        cls = default_registry.get(name)
        original = cls.apply

        def counted(self, image, plan, _name=name, _original=original):
            counts[_name] += 1
            return _original(self, image, plan)

        monkeypatch.setattr(cls, "apply", counted)
    return counts


@pytest.mark.parametrize("name", NAMES)
def test_unchanged_photo_returns_early_without_apply(make_shape, apply_calls, name):
    status, body = make_shape().post(request_for(name, unchanged_case(name)))
    assert status == 200
    assert body["plan"]["unchanged"] is True
    assert body["changed"] is False
    assert body["timings_ms"]["apply"] is None
    assert body["image_base64"] is not None  # the photo comes back as it was
    assert apply_calls[name] == 0


@pytest.mark.parametrize("name", NAMES)
def test_plan_only_does_not_apply_or_render(make_shape, apply_calls, name):
    payload = request_for(name, changing_case(name))
    payload["plan_only"] = True
    status, body = make_shape().post(payload)
    assert status == 200
    assert body["plan_only"] is True
    assert body["plan"]["unchanged"] is False
    assert body["changed"] is False
    assert body["image_base64"] is None
    assert apply_calls[name] == 0


@pytest.mark.parametrize("name", NAMES)
def test_a_changing_photo_is_applied_exactly_once(make_shape, apply_calls, name):
    status, body = make_shape().post(request_for(name, changing_case(name)))
    assert status == 200
    assert body["changed"] is True
    assert body["timings_ms"]["apply"] is not None
    assert apply_calls[name] == 1


def test_a_counting_enhancement_defined_in_the_test(make_shape, registered):
    calls = {"compute": 0, "apply": 0}

    class Counting(Enhancement):
        name = "counting_for_test"
        description = "Counts its calls."
        Params = Params

        def compute(self, image, params):
            calls["compute"] += 1
            return Plan(unchanged=image.getpixel((0, 0)) == (1, 2, 3), reason="test")

        def apply(self, image, plan):
            calls["apply"] += 1
            return image

    registered(Counting)
    shape = make_shape()
    img = scene()
    shape.post({"enhancement": "counting_for_test", "image_base64": png_b64(img), "plan_only": True})
    assert calls == {"compute": 1, "apply": 0}

    marked = img.copy()
    marked.putpixel((0, 0), (1, 2, 3))
    shape.post({"enhancement": "counting_for_test", "image_base64": png_b64(marked)})
    assert calls == {"compute": 2, "apply": 0}

    shape.post({"enhancement": "counting_for_test", "image_base64": png_b64(img)})
    assert calls == {"compute": 3, "apply": 1}
