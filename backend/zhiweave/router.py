from functools import partial
from typing import Annotated

from fastapi import APIRouter, File, Form, Path, Request, Response, UploadFile, status
from starlette.concurrency import run_in_threadpool

from .models import ApiResponse, PageText, TextbookDetail, TextbookListResponse
from .service import TextbookService


UPLOAD_CHUNK_BYTES = 1024 * 1024
ALLOWED_PDF_CONTENT_TYPES = {"application/pdf", "application/octet-stream"}


class UploadTooLargeError(ValueError):
    pass


class InvalidUploadError(ValueError):
    pass


router = APIRouter(prefix="/textbooks", tags=["textbooks"])


def get_textbook_service(request: Request) -> TextbookService:
    return request.app.state.textbook_service


def validate_upload_metadata(upload: UploadFile) -> str:
    filename = upload.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise InvalidUploadError("uploaded filename must end with .pdf")
    content_type = (upload.content_type or "").partition(";")[0].strip().lower()
    if content_type and content_type not in ALLOWED_PDF_CONTENT_TYPES:
        raise InvalidUploadError(
            f"unsupported PDF Content-Type: {upload.content_type}"
        )
    return filename


async def read_upload_limited(upload: UploadFile, maximum_bytes: int) -> bytes:
    content = bytearray()
    try:
        while chunk := await upload.read(UPLOAD_CHUNK_BYTES):
            if len(content) + len(chunk) > maximum_bytes:
                raise UploadTooLargeError(
                    f"PDF exceeds the {maximum_bytes // (1024 * 1024)} MiB upload limit"
                )
            content.extend(chunk)
    finally:
        await upload.close()
    return bytes(content)


@router.post(
    "",
    response_model=ApiResponse[TextbookDetail],
    status_code=status.HTTP_201_CREATED,
)
async def upload_textbook(
    request: Request,
    response: Response,
    file: Annotated[UploadFile, File(description="PDF textbook")],
    title: Annotated[str | None, Form()] = None,
    subject: Annotated[str | None, Form()] = None,
    grade: Annotated[str | None, Form()] = None,
) -> ApiResponse[TextbookDetail]:
    try:
        filename = validate_upload_metadata(file)
    except InvalidUploadError:
        await file.close()
        raise
    source_pdf = await read_upload_limited(file, request.app.state.max_upload_bytes)
    ingest = partial(
        get_textbook_service(request).ingest_pdf,
        source_pdf,
        filename,
        title=title,
        subject=subject,
        grade=grade,
    )
    result = await run_in_threadpool(ingest)
    response.status_code = (
        status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    )
    return ApiResponse(data=result.detail)


@router.get("", response_model=ApiResponse[TextbookListResponse])
def list_textbooks(request: Request) -> ApiResponse[TextbookListResponse]:
    textbooks = get_textbook_service(request).list_textbooks()
    return ApiResponse(data=textbooks)


@router.get("/{textbook_id}", response_model=ApiResponse[TextbookDetail])
def get_textbook(
    textbook_id: str, request: Request
) -> ApiResponse[TextbookDetail]:
    detail = get_textbook_service(request).get_textbook(textbook_id)
    return ApiResponse(data=detail)


@router.get(
    "/{textbook_id}/pages/{page_number}", response_model=ApiResponse[PageText]
)
def get_textbook_page(
    textbook_id: str,
    page_number: Annotated[int, Path(ge=1)],
    request: Request,
) -> ApiResponse[PageText]:
    page = get_textbook_service(request).get_page(textbook_id, page_number)
    return ApiResponse(data=page)
