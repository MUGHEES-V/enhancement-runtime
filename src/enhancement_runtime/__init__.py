"""One runtime for several image enhancements."""

from .base import Enhancement, Params, Plan
from .config import Settings
from .enhancements import register_builtins
from .errors import RuntimeFailure
from .registry import Registry, default_registry
from .runner import EnhanceRequest, Runner
from .service import Reply, Service

register_builtins(default_registry)

__version__ = "0.1.0"

__all__ = [
    "Enhancement",
    "EnhanceRequest",
    "Params",
    "Plan",
    "Registry",
    "Reply",
    "Runner",
    "RuntimeFailure",
    "Service",
    "Settings",
    "default_registry",
]
