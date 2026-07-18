from __future__ import annotations

import logging
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from zhiweave.models import ApiResponse, HealthStatus
from zhiweave.pdf_extractor import PdfExtractionError
from zhiweave.repository import (
    ArtifactCorruptError,
    PageNotFoundError,
    TextbookArtifactRepository,
    TextbookNotFoundError,
)
from zhiweave.router import (
    InvalidUploadError,
    UploadTooLargeError,
    router as textbook_router,
)
from zhiweave.service import TextbookService


DEFAULT_MAX_UPLOAD_BYTES = 128 * 1024 * 1024
logger = logging.getLogger("zhiweave.api")


def create_app(
    data_dir: str | Path | None = None,
    *,
    max_upload_bytes: int | None = None,
) -> FastAPI:
    resolved_data_dir = Path(
        data_dir
        or os.getenv("ZHIWEAVE_DATA_DIR")
        or Path(__file__).resolve().parent / "data"
    )
    resolved_upload_limit = (
        max_upload_bytes
        if max_upload_bytes is not None
        else int(os.getenv("ZHIWEAVE_MAX_UPLOAD_BYTES", DEFAULT_MAX_UPLOAD_BYTES))
    )
    if resolved_upload_limit < 1:
        raise ValueError("max_upload_bytes must be positive")

    repository = TextbookArtifactRepository(resolved_data_dir)
    application = FastAPI(
        title="ZhiWeave API",
        version="0.1.0",
        description="A lightweight, evidence-first textbook knowledge graph backend.",
    )
    application.state.textbook_repository = repository
    application.state.textbook_service = TextbookService(repository)
    application.state.max_upload_bytes = resolved_upload_limit
    application.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(textbook_router, prefix="/api")

    @application.get("/api/sys_check", response_model=ApiResponse[HealthStatus])
    def sys_check() -> ApiResponse[HealthStatus]:
        return ApiResponse(data=HealthStatus())

    @application.get("/api/sys_health", response_model=ApiResponse[HealthStatus])
    def sys_health() -> ApiResponse[HealthStatus]:
        return ApiResponse(data=HealthStatus())

    @application.exception_handler(TextbookNotFoundError)
    @application.exception_handler(PageNotFoundError)
    async def handle_not_found(
        request: Request, exc: TextbookNotFoundError | PageNotFoundError
    ) -> JSONResponse:
        return _error_response(404, str(exc))

    @application.exception_handler(PdfExtractionError)
    async def handle_pdf_error(request: Request, exc: PdfExtractionError) -> JSONResponse:
        return _error_response(422, str(exc))

    @application.exception_handler(InvalidUploadError)
    async def handle_invalid_upload(
        request: Request, exc: InvalidUploadError
    ) -> JSONResponse:
        return _error_response(422, str(exc))

    @application.exception_handler(UploadTooLargeError)
    async def handle_large_upload(
        request: Request, exc: UploadTooLargeError
    ) -> JSONResponse:
        return _error_response(413, str(exc))

    @application.exception_handler(ArtifactCorruptError)
    async def handle_corrupt_artifact(
        request: Request, exc: ArtifactCorruptError
    ) -> JSONResponse:
        _log_internal_error(request, exc, "Stored artifact is corrupt")
        return _error_response(500, "stored textbook data is corrupted")

    @application.exception_handler(RequestValidationError)
    async def handle_request_validation(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        first_error = exc.errors()[0] if exc.errors() else {}
        message = str(first_error.get("msg") or "request validation failed")
        return _error_response(422, message)

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return _error_response(exc.status_code, str(exc.detail))

    @application.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        _log_internal_error(request, exc, "Unhandled backend error")
        return _error_response(500, "internal server error")

    return application


def _error_response(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": status_code, "msg": message, "data": None},
    )


def _log_internal_error(request: Request, exc: Exception, message: str) -> None:
    logger.error(
        "%s while handling %s",
        message,
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )


app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=os.getenv("ZHIWEAVE_HOST", "127.0.0.1"),
        port=int(os.getenv("ZHIWEAVE_PORT", "8001")),
    )
