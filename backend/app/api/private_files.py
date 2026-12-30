"""HTTP responses for authenticated private file routes."""

from fastapi import Response
from fastapi.responses import RedirectResponse

from app.services.storage_service import PRIVATE_CACHE_CONTROL, PrivateFileDownload


def private_file_response(download: PrivateFileDownload) -> Response:
    headers = {"Cache-Control": PRIVATE_CACHE_CONTROL}
    if download.signed_url is not None:
        return RedirectResponse(download.signed_url, status_code=307, headers=headers)
    if download.filename is not None:
        headers["Content-Disposition"] = f'attachment; filename="{download.filename}"'
    return Response(content=download.content, media_type=download.content_type, headers=headers)
