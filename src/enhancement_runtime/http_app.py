"""The FastAPI shape: /health, /enhancements and POST /enhance."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .service import Reply, Service


def to_response(reply: Reply) -> JSONResponse:
    return JSONResponse(reply.body, status_code=reply.status)


def create_app(service: Service | None = None) -> FastAPI:
    service = service or Service()
    app = FastAPI(title="enhancement-runtime", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    def health() -> JSONResponse:
        return to_response(service.health())

    @app.get("/enhancements")
    def enhancements(request: Request) -> JSONResponse:
        return to_response(service.listing(request.headers))

    @app.post("/enhance")
    async def enhance(request: Request) -> JSONResponse:
        body = await request.body()
        reply = await run_in_threadpool(service.enhance_json, body, request.headers)
        return to_response(reply)

    return app
