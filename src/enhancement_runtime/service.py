"""The service: the one object every serving shape calls.

It owns the API key check, JSON parsing and the translation of every failure
into the same error body. The FastAPI app, the SageMaker-style app, the Lambda
handler and the CLI are thin wrappers around it.
"""

from __future__ import annotations

import hmac
import json
import logging
from dataclasses import dataclass
from typing import Any, Mapping

from .config import Settings
from .errors import RuntimeFailure
from .registry import Registry, default_registry
from .runner import Runner, new_request_id

log = logging.getLogger("enhancement_runtime")

API_KEY_HEADER = "x-api-key"


@dataclass
class Reply:
    status: int
    body: dict


class Service:
    def __init__(self, settings: Settings | None = None, registry: Registry | None = None, allow_paths: bool = False):
        self.settings = Settings.from_env() if settings is None else settings
        self.registry = default_registry if registry is None else registry
        self.runner = Runner(self.settings, self.registry, allow_paths=allow_paths)

    # -- helpers -----------------------------------------------------------

    def _failure(self, failure: RuntimeFailure, request_id: str) -> Reply:
        return Reply(failure.status, failure.body(request_id))

    def _check_key(self, headers: Mapping[str, str] | None, request_id: str) -> Reply | None:
        expected = self.settings.api_key
        if expected is None:
            return None
        given = {str(k).lower(): str(v) for k, v in (headers or {}).items()}.get(API_KEY_HEADER, "")
        if hmac.compare_digest(given.encode(), expected.encode()):
            return None
        failure = RuntimeFailure(401, "unauthorised", "A valid x-api-key header is required.")
        return self._failure(failure, request_id)

    # -- routes ------------------------------------------------------------

    def health(self) -> Reply:
        return Reply(200, {"status": "ok"})

    def listing(self, headers: Mapping[str, str] | None = None) -> Reply:
        denied = self._check_key(headers, new_request_id())
        if denied:
            return denied
        return Reply(200, {"enhancements": self.registry.describe()})

    def enhance(self, payload: Any, request_id: str | None = None) -> Reply:
        """Run a payload that is already parsed. No key check (used by the CLI)."""
        request_id = request_id or new_request_id()
        try:
            return Reply(200, self.runner.run(payload, request_id))
        except RuntimeFailure as failure:
            return self._failure(failure, request_id)
        except Exception:
            # The trace goes to the log, never to the client.
            log.exception("enhancement failed, request %s", request_id)
            failure = RuntimeFailure(
                500, "internal_error", f"The enhancement failed. Quote request id {request_id} when reporting it."
            )
            return self._failure(failure, request_id)

    def enhance_json(self, body: bytes | str, headers: Mapping[str, str] | None = None) -> Reply:
        """Check the key, parse the JSON body and run it."""
        request_id = new_request_id()
        denied = self._check_key(headers, request_id)
        if denied:
            return denied
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            return self._failure(RuntimeFailure(400, "invalid_json", "The request body is not valid JSON."), request_id)
        return self.enhance(payload, request_id)
