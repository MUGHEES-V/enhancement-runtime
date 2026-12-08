import pytest

from enhancement_runtime import Service, Settings, default_registry
from helpers import SHAPES, Shape


@pytest.fixture(params=SHAPES)
def make_shape(request):
    """Build a serving shape (http, sagemaker or lambda) around a Service with the given settings."""

    def build(settings: Settings | None = None, registry=None) -> Shape:
        service = Service(settings or Settings(), registry=registry or default_registry)
        return Shape(request.param, service)

    return build


@pytest.fixture
def registered():
    """Register enhancements for one test and take them out again afterwards."""
    added: list[str] = []

    def add(cls):
        default_registry.register(cls)
        added.append(cls.name)
        return cls

    yield add
    for name in added:
        default_registry.unregister(name)
