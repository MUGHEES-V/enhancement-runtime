"""The built-in enhancements and their registration.

To add an enhancement: put a file next to these, import it here and add one
registry.register(...) line to register_builtins.
"""

from ..registry import Registry
from .contrast import Contrast
from .straighten import Straighten
from .white_balance import WhiteBalance


def register_builtins(registry: Registry) -> None:
    registry.register(Contrast)
    registry.register(WhiteBalance)
    registry.register(Straighten)
