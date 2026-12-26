"""Organization, onboarding questionnaire, branch, role, and audit log endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status

from app.api.dependencies import (
    AuthPrincipal,
    get_current_principal,
    require_permission,
)
from app.api.private_files import private_file_response
from app.schemas.phase2 import (
    AuditLogResponse,
    BranchCreateRequest,
    BranchResponse,
    BranchUpdateRequest,
    CreateOrganizationRequest,
    OnboardingRequest,
    OrganizationResponse,
    RoleResponse,
    UpdateOrganizationRequest,
)
from app.security.file_storage import MAX_EMPLOYEE_PHOTO_BYTES
from app.services import organization_service

router = APIRouter(tags=["organizations_and_rbac"])


@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    payload: CreateOrganizationRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> OrganizationResponse:
    return await organization_service.create_organization(payload, principal=principal)


@router.get("/organizations/current", response_model=OrganizationResponse)
async def get_current_organization(
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> OrganizationResponse:
    return await organization_service.get_current_organization(principal)


@router.patch("/organizations/current", response_model=OrganizationResponse)
async def update_current_organization(
    payload: UpdateOrganizationRequest,
    principal: AuthPrincipal = Depends(require_permission("org.settings.manage")),
) -> OrganizationResponse:
    return await organization_service.update_current_organization(payload, principal=principal)


@router.put("/organizations/current/logo", response_model=OrganizationResponse)
async def upload_private_logo(
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(require_permission("org.settings.manage")),
) -> OrganizationResponse:
    return await organization_service.upload_private_organization_logo(
        data=await file.read(MAX_EMPLOYEE_PHOTO_BYTES + 1),
        filename=file.filename,
        declared_content_type=file.content_type,
        principal=principal,
    )


@router.get("/organizations/current/logo")
async def download_private_logo(
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> Response:
    download = await organization_service.download_private_organization_logo(principal)
    return private_file_response(download)


@router.put("/organizations/current/onboarding", response_model=OrganizationResponse)
async def complete_onboarding(
    payload: OnboardingRequest,
    principal: AuthPrincipal = Depends(require_permission("org.settings.manage")),
) -> OrganizationResponse:
    return await organization_service.complete_onboarding(payload, principal=principal)


@router.get("/branches", response_model=list[BranchResponse])
async def list_branches(
    principal: AuthPrincipal = Depends(require_permission("branches.read")),
) -> list[BranchResponse]:
    return await organization_service.list_branches(principal)


@router.post(
    "/branches",
    response_model=BranchResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_branch(
    payload: BranchCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("branches.manage")),
) -> BranchResponse:
    return await organization_service.create_branch(payload, principal=principal)


@router.patch("/branches/{branch_id}", response_model=BranchResponse)
async def update_branch(
    branch_id: uuid.UUID,
    payload: BranchUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("branches.manage")),
) -> BranchResponse:
    return await organization_service.update_branch(branch_id, payload, principal=principal)


@router.get("/roles", response_model=list[RoleResponse])
async def list_roles(
    principal: AuthPrincipal = Depends(require_permission("roles.read")),
) -> list[RoleResponse]:
    return await organization_service.list_roles(principal)


@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(require_permission("audit_logs.read")),
) -> list[AuditLogResponse]:
    return await organization_service.list_audit_logs(principal, limit=limit, offset=offset)
