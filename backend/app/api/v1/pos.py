"""Authenticated endpoints for the POS sales import fallback."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.dependencies import AuthPrincipal, require_permission
from app.integrations.pos_base import RegisterRef
from app.integrations.pos_csv import MAX_POS_CSV_BYTES
from app.services.pos_sales_service import PosImportReport, import_pos_sales_csv

router = APIRouter(prefix="/pos", tags=["pos"])


@router.post(
    "/sales/import",
    response_model=PosImportReport,
    dependencies=[Depends(require_permission("orders.update"))],
)
async def import_sales(
    branch_id: Annotated[uuid.UUID, Form()],
    register_ref: Annotated[RegisterRef, Form()],
    file: Annotated[UploadFile, File()],
    principal: Annotated[AuthPrincipal, Depends(require_permission("orders.create"))],
    dry_run: Annotated[bool, Form()] = True,
) -> PosImportReport:
    return await import_pos_sales_csv(
        await file.read(MAX_POS_CSV_BYTES + 1),
        branch_id=branch_id,
        register_ref=register_ref,
        dry_run=dry_run,
        principal=principal,
    )
