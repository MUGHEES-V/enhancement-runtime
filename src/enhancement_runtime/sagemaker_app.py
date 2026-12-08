"""A SageMaker-style shape: GET /ping and POST /invocations.

This follows the container contract as I understand it (a health check on
/ping, requests on /invocations). It has only been exercised in process.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .http_app import to_response
from .service import Service


def create_app(service: Service | None = None) -> FastAPI:
    service = service or Service()
    app = FastAPI(title="enhancement-runtime (SageMaker shape)", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/ping")
    def ping() -> JSONResponse:
        return to_response(service.health())

    @app.post("/invocations")
    async def invocations(request: Request) -> JSONResponse:
        body = await request.body()
        reply = await run_in_threadpool(service.enhance_json, body, request.headers)
        return to_response(reply)

    return app
