"""Employee management, invitations, private photos, and mandatory-justification removal routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status

from app.api.dependencies import (
    AuthPrincipal,
    get_current_principal,
    require_permission,
)
from app.api.private_files import private_file_response
from app.core.config import Settings, get_settings
from app.schemas.phase3 import (
    EmployeeCreateRequest,
    EmployeeRemovalRecordResponse,
    EmployeeRemoveRequest,
    EmployeeRemoveResponse,
    EmployeeResponse,
    EmployeeUpdateRequest,
    InvitationAcceptRequest,
    InvitationAcceptResponse,
    InvitationCreateRequest,
    InvitationResponse,
)
from app.security.file_storage import MAX_EMPLOYEE_PHOTO_BYTES
from app.services import employee_service

router = APIRouter(tags=["employees_and_invitations"])


@router.get("/employees", response_model=list[EmployeeResponse])
async def list_employees(
    principal: AuthPrincipal = Depends(require_permission("employees.read")),
) -> list[EmployeeResponse]:
    return await employee_service.list_employees(principal)


@router.post("/employees", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
async def create_employee(
    payload: EmployeeCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("employees.create")),
) -> EmployeeResponse:
    return await employee_service.create_employee(payload, principal=principal)


@router.get(
    "/employees/removal-history",
    response_model=list[EmployeeRemovalRecordResponse],
)
async def list_removal_history(
    limit: int = Query(default=50, ge=1, le=100),
    principal: AuthPrincipal = Depends(require_permission("employees.removal_audit.read")),
) -> list[EmployeeRemovalRecordResponse]:
    return await employee_service.list_removal_history(principal, limit=limit)


@router.get("/employees/{employee_id}", response_model=EmployeeResponse)
async def get_employee(
    employee_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("employees.read")),
) -> EmployeeResponse:
    return await employee_service.get_employee(employee_id, principal=principal)


@router.patch("/employees/{employee_id}", response_model=EmployeeResponse)
async def update_employee(
    employee_id: uuid.UUID,
    payload: EmployeeUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("employees.update")),
) -> EmployeeResponse:
    return await employee_service.update_employee(employee_id, payload, principal=principal)


@router.post("/employees/{employee_id}/photo", response_model=EmployeeResponse)
async def upload_employee_photo(
    employee_id: uuid.UUID,
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(require_permission("employees.update")),
) -> EmployeeResponse:
    data = await file.read(MAX_EMPLOYEE_PHOTO_BYTES + 1)
    return await employee_service.upload_employee_photo(
        employee_id,
        data=data,
        filename=file.filename,
        declared_content_type=file.content_type,
        principal=principal,
    )


@router.get("/employees/{employee_id}/photo")
async def get_employee_photo(
    employee_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("employees.read")),
) -> Response:
    download = await employee_service.download_employee_photo(employee_id, principal=principal)
    return private_file_response(download)


@router.post("/employees/{employee_id}/suspend", response_model=EmployeeResponse)
async def suspend_employee(
    employee_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("employees.suspend")),
) -> EmployeeResponse:
    return await employee_service.suspend_or_reactivate_employee(
        employee_id, suspend=True, principal=principal
    )


@router.post("/employees/{employee_id}/reactivate", response_model=EmployeeResponse)
async def reactivate_employee(
    employee_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("employees.suspend")),
) -> EmployeeResponse:
    return await employee_service.suspend_or_reactivate_employee(
        employee_id, suspend=False, principal=principal
    )


@router.post("/employees/{employee_id}/remove", response_model=EmployeeRemoveResponse)
async def remove_employee(
    employee_id: uuid.UUID,
    payload: EmployeeRemoveRequest,
    principal: AuthPrincipal = Depends(require_permission("employees.remove")),
    settings: Settings = Depends(get_settings),
) -> EmployeeRemoveResponse:
    return await employee_service.remove_employee_with_justification(
        employee_id,
        payload,
        principal=principal,
        settings=settings,
    )


@router.get("/invitations", response_model=list[InvitationResponse])
async def list_invitations(
    principal: AuthPrincipal = Depends(require_permission("employees.invite")),
) -> list[InvitationResponse]:
    return await employee_service.list_invitations(principal)


@router.post(
    "/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_invitation(
    payload: InvitationCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("employees.invite")),
    settings: Settings = Depends(get_settings),
) -> InvitationResponse:
    return await employee_service.create_invitation(payload, principal=principal, settings=settings)


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_200_OK)
async def revoke_invitation(
    invitation_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("employees.invite")),
) -> dict[str, str]:
    await employee_service.revoke_invitation(invitation_id, principal=principal)
    return {"status": "revoked"}


@router.post("/invitations/accept", response_model=InvitationAcceptResponse)
async def accept_invitation(
    payload: InvitationAcceptRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> InvitationAcceptResponse:
    return await employee_service.accept_invitation(payload.token, principal=principal)
