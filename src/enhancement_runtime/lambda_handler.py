"""An AWS Lambda-style shape: handler(event, context).

Accepts an API-gateway-like event with a JSON body. No AWS library is needed.
Only fake events have been used with it.
"""

from __future__ import annotations

import base64
import json
from typing import Any

from .service import Reply, Service

_service: Service | None = None


def _get_service() -> Service:
    global _service
    if _service is None:
        _service = Service()  # built once per container, on first use
    return _service


def _wrap(reply: Reply) -> dict:
    return {
        "statusCode": reply.status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(reply.body),
        "isBase64Encoded": False,
    }


def make_handler(service: Service):
    def handler(event: dict[str, Any], context: Any = None) -> dict:
        method = (
            event.get("httpMethod") or (event.get("requestContext") or {}).get("http", {}).get("method") or "POST"
        ).upper()
        path = event.get("rawPath") or event.get("path") or ""
        headers = event.get("headers") or {}

        if method == "GET" and path.endswith("/health"):
            return _wrap(service.health())
        if method == "GET" and path.endswith("/enhancements"):
            return _wrap(service.listing(headers))
        if method != "POST":
            return {
                "statusCode": 405,
                "headers": {"content-type": "application/json"},
                "body": json.dumps({"error": {"code": "method_not_allowed", "message": "Use POST."}}),
                "isBase64Encoded": False,
            }

        body = event.get("body") or ""
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body)
        return _wrap(service.enhance_json(body, headers))

    return handler


def handler(event: dict[str, Any], context: Any = None) -> dict:
    return make_handler(_get_service())(event, context)
