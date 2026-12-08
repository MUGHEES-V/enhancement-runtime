"""One error type for everything the runtime refuses or fails to do.

Every serving shape turns a RuntimeFailure into the same JSON body, so a
client sees the same error whichever enhancement or shape it used.
"""

from __future__ import annotations


class RuntimeFailure(Exception):
    """A failure with a status code, a stable code string and, if known, the field at fault."""

    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.field = field

    def body(self, request_id: str) -> dict:
        error = {"code": self.code, "message": self.message, "request_id": request_id}
        if self.field is not None:
            error["field"] = self.field
        return {"error": error}
