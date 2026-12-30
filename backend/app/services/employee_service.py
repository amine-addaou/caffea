"""Employee profiles, invitations, private photo upload, and mandatory-justification removal."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, text, update
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.config import Settings
from app.core.errors import AppError, ForbiddenError, UnauthorizedError
from app.core.logging import request_id_ctx
from app.database.session import apply_rls_context, db_session, tenant_scoped_session
from app.models.employees import (
    EmployeeInvitation,
    EmployeeProfile,
    EmployeeRemovalRecord,
    FileMetadata,
)
from app.models.identity import Session, User
from app.models.tenant import (
    Branch,
    MembershipBranch,
    Organization,
    OrganizationMembership,
    Role,
    RolePermission,
)
from app.schemas.phase3 import (
    EmployeeCreateRequest,
    EmployeeRemovalRecordResponse,
    EmployeeRemoveRequest,
    EmployeeRemoveResponse,
    EmployeeResponse,
    EmployeeUpdateRequest,
    InvitationAcceptResponse,
    InvitationCreateRequest,
    InvitationResponse,
)
from app.security.encryption import decrypt_secret
from app.security.file_storage import validate_private_image
from app.security.passwords import verify_password
from app.security.tokens import generate_opaque_token, hash_token, verify_totp_code
from app.services.audit_service import record_audit_event
from app.services.automation_service import emit_business_event
from app.services.billing_service import enforce_employee_entitlement
from app.services.email_service import send_employee_invitation_email
from app.services.storage_service import (
    PrivateFileDownload,
    resolve_private_download,
    store_private_upload,
)


def _ensure_branch_access(principal: AuthPrincipal, branch_id: uuid.UUID | None) -> None:
    if branch_id is None or principal.all_branches:
        return
    if branch_id not in principal.allowed_branch_ids:
        raise ForbiddenError("You are not authorized to manage employees for this branch.")


def _to_employee_response(
    emp: EmployeeProfile,
    membership: OrganizationMembership | None = None,
) -> EmployeeResponse:
    role_slug = membership.role.slug if membership and membership.role else None
    role_name = membership.role.name if membership and membership.role else None
    membership_status = membership.status if membership else None
    return EmployeeResponse(
        id=emp.id,
        organization_id=emp.organization_id,
        branch_id=emp.branch_id,
        user_id=emp.user_id,
        membership_id=emp.membership_id,
        employee_code=emp.employee_code,
        full_name=emp.full_name,
        job_title=emp.job_title,
        department=emp.department,
        email=emp.email,
        phone_number=emp.phone_number,
        photo_file_id=emp.photo_file_id,
        has_login_account=emp.user_id is not None and membership_status == "active",
        role_slug=role_slug,
        role_name=role_name,
        membership_status=membership_status,
        start_date=emp.start_date,
        employment_status=emp.employment_status,
        schedule=emp.schedule,
        employment_notes=emp.employment_notes,
        terminated_at=emp.terminated_at,
        removed_at=emp.removed_at,
        created_at=emp.created_at,
    )


async def _load_membership_map(
    db: object, membership_ids: list[uuid.UUID]
) -> dict[uuid.UUID, OrganizationMembership]:
    if not membership_ids:
        return {}
    from sqlalchemy.ext.asyncio import AsyncSession

    assert isinstance(db, AsyncSession)
    rows = (
        (
            await db.execute(
                select(OrganizationMembership)
                .options(selectinload(OrganizationMembership.role))
                .where(OrganizationMembership.id.in_(membership_ids))
            )
        )
        .scalars()
        .all()
    )
    return {m.id: m for m in rows}


async def list_employees(principal: AuthPrincipal) -> list[EmployeeResponse]:
    """List organization employees within RLS & caller branch scope."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(EmployeeProfile).order_by(EmployeeProfile.created_at.desc())
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(EmployeeProfile.branch_id.in_(principal.allowed_branch_ids))

        profiles = (await db.execute(stmt)).scalars().all()
        membership_ids = [p.membership_id for p in profiles if p.membership_id is not None]
        mem_map = await _load_membership_map(db, membership_ids)
        return [
            _to_employee_response(p, mem_map.get(p.membership_id) if p.membership_id else None)
            for p in profiles
        ]


async def create_employee(
    payload: EmployeeCreateRequest,
    *,
    principal: AuthPrincipal,
) -> EmployeeResponse:
    """Create an employee profile (no platform user account required)."""
    assert principal.organization_id is not None
    _ensure_branch_access(principal, payload.branch_id)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        await enforce_employee_entitlement(db, principal.organization_id)
        if payload.branch_id is not None:
            branch = (
                await db.execute(select(Branch).where(Branch.id == payload.branch_id))
            ).scalar_one_or_none()
            if branch is None:
                raise AppError(
                    code="branch_not_found",
                    title="Branch Not Found",
                    detail="Assigned branch does not exist in your organization.",
                    status_code=404,
                )

        existing = (
            await db.execute(
                select(EmployeeProfile).where(
                    EmployeeProfile.employee_code == payload.employee_code
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise AppError(
                code="employee_code_exists",
                title="Duplicate Employee ID",
                detail=f"Employee code '{payload.employee_code}' is already in use.",
                status_code=409,
            )

        emp = EmployeeProfile(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            employee_code=payload.employee_code,
            full_name=payload.full_name,
            job_title=payload.job_title,
            department=payload.department,
            email=str(payload.email).lower() if payload.email else None,
            phone_number=payload.phone_number,
            start_date=payload.start_date,
            employment_status="active",
            schedule=payload.schedule,
            employment_notes=payload.employment_notes,
        )
        db.add(emp)
        await db.flush()

        await record_audit_event(
            db,
            action="employee.created",
            resource_type="employee_profile",
            resource_id=str(emp.id),
            organization_id=principal.organization_id,
            branch_id=emp.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"employee_code": emp.employee_code, "job_title": emp.job_title},
        )
        return _to_employee_response(emp)


async def get_employee(employee_id: uuid.UUID, *, principal: AuthPrincipal) -> EmployeeResponse:
    """Read a single employee profile strictly within RLS & branch scope."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        emp = (
            await db.execute(select(EmployeeProfile).where(EmployeeProfile.id == employee_id))
        ).scalar_one_or_none()
        if emp is None:
            raise AppError(
                code="employee_not_found",
                title="Employee Not Found",
                detail="Employee record does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_access(principal, emp.branch_id)
        mem = None
        if emp.membership_id is not None:
            mem_map = await _load_membership_map(db, [emp.membership_id])
            mem = mem_map.get(emp.membership_id)
        return _to_employee_response(emp, mem)


async def update_employee(
    employee_id: uuid.UUID,
    payload: EmployeeUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> EmployeeResponse:
    """Update employee profile fields and optional role/branch scope (with privilege ceiling)."""
    assert principal.organization_id is not None
    updates = payload.model_dump(exclude_unset=True)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        emp = (
            await db.execute(select(EmployeeProfile).where(EmployeeProfile.id == employee_id))
        ).scalar_one_or_none()
        if emp is None:
            raise AppError(
                code="employee_not_found",
                title="Employee Not Found",
                detail="Employee record does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_access(principal, emp.branch_id)
        if "branch_id" in updates:
            _ensure_branch_access(principal, updates["branch_id"])

        for field in (
            "full_name",
            "job_title",
            "department",
            "phone_number",
            "branch_id",
            "start_date",
            "schedule",
            "employment_notes",
        ):
            if field in updates:
                setattr(emp, field, updates[field])
        if "email" in updates:
            emp.email = str(updates["email"]).lower() if updates["email"] else None

        mem: OrganizationMembership | None = None
        if emp.membership_id is not None:
            mem = (
                await db.execute(
                    select(OrganizationMembership)
                    .options(selectinload(OrganizationMembership.role))
                    .where(OrganizationMembership.id == emp.membership_id)
                )
            ).scalar_one_or_none()

        # Optional role reassignment with strict privilege-ceiling check
        if "role_slug" in updates and updates["role_slug"] is not None:
            if mem is None:
                raise AppError(
                    code="no_linked_membership",
                    title="No Platform Account",
                    detail="Invite the employee first before assigning a platform role.",
                    status_code=400,
                )
            target_role = (
                await db.execute(
                    select(Role)
                    .options(
                        selectinload(Role.role_permissions).selectinload(RolePermission.permission)
                    )
                    .where(Role.slug == updates["role_slug"])
                )
            ).scalar_one_or_none()
            if target_role is None:
                raise AppError(
                    code="role_not_found",
                    title="Role Not Found",
                    detail=f"Role '{updates['role_slug']}' does not exist in this organization.",
                    status_code=404,
                )
            target_perms = {rp.permission.code for rp in target_role.role_permissions}
            if not target_perms.issubset(principal.permissions):
                raise ForbiddenError(
                    "Privilege escalation blocked: cannot assign permissions you do not hold."
                )
            mem.role_id = target_role.id
            mem.role = target_role

        if mem is not None and "all_branches" in updates and updates["all_branches"] is not None:
            if updates["all_branches"] and not principal.all_branches:
                raise ForbiddenError("Cannot grant all-branch access without holding it yourself.")
            mem.all_branches = bool(updates["all_branches"])

        if mem is not None and "allowed_branch_ids" in updates:
            branch_ids = updates["allowed_branch_ids"] or []
            await db.execute(
                delete(MembershipBranch).where(MembershipBranch.membership_id == mem.id)
            )
            for b_id in branch_ids:
                _ensure_branch_access(principal, b_id)
                db.add(
                    MembershipBranch(
                        membership_id=mem.id,
                        branch_id=b_id,
                        organization_id=principal.organization_id,
                    )
                )

        await record_audit_event(
            db,
            action="employee.updated",
            resource_type="employee_profile",
            resource_id=str(emp.id),
            organization_id=principal.organization_id,
            branch_id=emp.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"updated_fields": sorted(updates.keys())},
        )
        await db.flush()
        return _to_employee_response(emp, mem)


async def upload_employee_photo(
    employee_id: uuid.UUID,
    *,
    data: bytes,
    filename: str | None,
    declared_content_type: str | None = None,
    principal: AuthPrincipal,
) -> EmployeeResponse:
    """Validate image magic bytes and store private tenant-isolated employee photo."""
    assert principal.organization_id is not None
    validated = validate_private_image(
        data,
        organization_id=principal.organization_id,
        original_filename=filename,
        category="employee_photo",
        declared_content_type=declared_content_type,
    )

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        emp = (
            await db.execute(select(EmployeeProfile).where(EmployeeProfile.id == employee_id))
        ).scalar_one_or_none()
        if emp is None:
            raise AppError(
                code="employee_not_found",
                title="Employee Not Found",
                detail="Employee record does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_access(principal, emp.branch_id)

        meta = await store_private_upload(
            db,
            organization_id=principal.organization_id,
            user_id=principal.user_id,
            category="employee_photo",
            upload=validated,
            data=data,
        )
        emp.photo_file_id = meta.id

        await record_audit_event(
            db,
            action="employee.photo_uploaded",
            resource_type="file_metadata",
            resource_id=str(meta.id),
            organization_id=principal.organization_id,
            branch_id=emp.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"content_type": meta.content_type, "size_bytes": meta.size_bytes},
        )
        mem = None
        if emp.membership_id is not None:
            mem = (await _load_membership_map(db, [emp.membership_id])).get(emp.membership_id)
        return _to_employee_response(emp, mem)


async def download_employee_photo(
    employee_id: uuid.UUID, *, principal: AuthPrincipal
) -> PrivateFileDownload:
    """Fetch private employee photo strictly after tenant RLS & permission verification."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        emp = (
            await db.execute(select(EmployeeProfile).where(EmployeeProfile.id == employee_id))
        ).scalar_one_or_none()
        if emp is None or emp.photo_file_id is None:
            raise AppError(
                code="photo_not_found",
                title="Photo Not Found",
                detail="No photo is available for this employee.",
                status_code=404,
            )
        _ensure_branch_access(principal, emp.branch_id)
        meta = (
            await db.execute(select(FileMetadata).where(FileMetadata.id == emp.photo_file_id))
        ).scalar_one_or_none()
        if meta is None:
            raise AppError(
                code="photo_not_found",
                title="Photo Not Found",
                detail="File metadata record not found.",
                status_code=404,
            )
        download = await resolve_private_download(
            meta, organization_id=emp.organization_id, category="employee_photo"
        )
        if download is None:
            raise AppError(
                code="photo_not_found",
                title="Photo Not Found",
                detail="Stored photo object could not be retrieved.",
                status_code=404,
            )
        return download


async def create_invitation(
    payload: InvitationCreateRequest,
    *,
    principal: AuthPrincipal,
    settings: Settings,
) -> InvitationResponse:
    """Create a cryptographically signed single-use employee invitation."""
    assert principal.organization_id is not None
    _ensure_branch_access(principal, payload.branch_id)
    for bid in payload.allowed_branch_ids:
        _ensure_branch_access(principal, bid)
    if payload.all_branches and not principal.all_branches:
        raise ForbiddenError("Cannot issue an all-branch invitation without all-branch scope.")

    raw_token = generate_opaque_token(32)
    token_digest = hash_token(raw_token)
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        role = (
            await db.execute(
                select(Role)
                .options(
                    selectinload(Role.role_permissions).selectinload(RolePermission.permission)
                )
                .where(Role.slug == payload.role_slug)
            )
        ).scalar_one_or_none()
        if role is None:
            raise AppError(
                code="role_not_found",
                title="Role Not Found",
                detail=f"Role '{payload.role_slug}' does not exist in your organization.",
                status_code=404,
            )

        # Enforce privilege ceiling: inviter cannot invite a role exceeding their own permissions
        role_perms = {rp.permission.code for rp in role.role_permissions}
        if not role_perms.issubset(principal.permissions):
            raise ForbiddenError(
                "Cannot invite an employee with permissions exceeding your own role."
            )

        if payload.employee_profile_id is not None:
            emp = (
                await db.execute(
                    select(EmployeeProfile).where(EmployeeProfile.id == payload.employee_profile_id)
                )
            ).scalar_one_or_none()
            if emp is None:
                raise AppError(
                    code="employee_not_found",
                    title="Employee Not Found",
                    detail="Target employee profile does not exist in your organization.",
                    status_code=404,
                )

        inv = EmployeeInvitation(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            employee_profile_id=payload.employee_profile_id,
            invited_by_user_id=principal.user_id,
            role_id=role.id,
            email=str(payload.email).lower(),
            all_branches=payload.all_branches,
            allowed_branch_ids=[str(bid) for bid in payload.allowed_branch_ids],
            token_hash=token_digest,
            status="pending",
            expires_at=now + timedelta(hours=payload.expires_in_hours),
        )
        db.add(inv)
        await db.flush()

        await record_audit_event(
            db,
            action="employee.invitation_created",
            resource_type="employee_invitation",
            resource_id=str(inv.id),
            organization_id=principal.organization_id,
            branch_id=inv.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"email": inv.email, "role_slug": role.slug},
        )

        org_name_row = (
            await db.execute(
                select(Organization.name).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        await send_employee_invitation_email(
            settings=settings,
            to_email=inv.email,
            role_name=role.name,
            organization_name=str(org_name_row or "CAFFÉA"),
            token=raw_token,
            locale=settings.default_locale,
        )

        dev_token = raw_token if settings.app_env in ("development", "test") else None
        return InvitationResponse(
            id=inv.id,
            organization_id=inv.organization_id,
            branch_id=inv.branch_id,
            employee_profile_id=inv.employee_profile_id,
            email=inv.email,
            role_slug=role.slug,
            role_name=role.name,
            all_branches=inv.all_branches,
            allowed_branch_ids=inv.allowed_branch_ids,
            status=inv.status,
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            revoked_at=inv.revoked_at,
            created_at=inv.created_at,
            dev_invitation_token=dev_token,
        )


async def list_invitations(principal: AuthPrincipal) -> list[InvitationResponse]:
    """List organization invitations strictly inside RLS scope."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        invs = (
            (
                await db.execute(
                    select(EmployeeInvitation).order_by(EmployeeInvitation.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        role_ids = {i.role_id for i in invs}
        roles = (
            (await db.execute(select(Role).where(Role.id.in_(role_ids)))).scalars().all()
            if role_ids
            else []
        )
        role_map = {r.id: r for r in roles}
        return [
            InvitationResponse(
                id=i.id,
                organization_id=i.organization_id,
                branch_id=i.branch_id,
                employee_profile_id=i.employee_profile_id,
                email=i.email,
                role_slug=role_map[i.role_id].slug if i.role_id in role_map else "",
                role_name=role_map[i.role_id].name if i.role_id in role_map else "",
                all_branches=i.all_branches,
                allowed_branch_ids=i.allowed_branch_ids,
                status=i.status,
                expires_at=i.expires_at,
                accepted_at=i.accepted_at,
                revoked_at=i.revoked_at,
                created_at=i.created_at,
            )
            for i in invs
        ]


async def revoke_invitation(invitation_id: uuid.UUID, *, principal: AuthPrincipal) -> None:
    """Revoke a pending employee invitation inside the active organization."""
    now = datetime.now(UTC)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        inv = (
            await db.execute(
                select(EmployeeInvitation).where(EmployeeInvitation.id == invitation_id)
            )
        ).scalar_one_or_none()
        if inv is None:
            raise AppError(
                code="invitation_not_found",
                title="Invitation Not Found",
                detail="Invitation does not exist in your organization.",
                status_code=404,
            )
        if inv.status == "pending":
            inv.status = "revoked"
            inv.revoked_at = now
            await record_audit_event(
                db,
                action="employee.invitation_revoked",
                resource_type="employee_invitation",
                resource_id=str(inv.id),
                organization_id=principal.organization_id,
                branch_id=inv.branch_id,
                actor_user_id=principal.user_id,
                ip_address=principal.ip_address,
                user_agent=principal.user_agent,
            )


async def accept_invitation(
    raw_token: str, *, principal: AuthPrincipal
) -> InvitationAcceptResponse:
    """Accept a single-use invitation and link the authenticated user to the organization."""
    digest = hash_token(raw_token.strip())
    now = datetime.now(UTC)

    async with db_session(user_id=principal.user_id) as db:
        await db.execute(
            text("SELECT set_config('app.invite_token_hash', :h, true)"),
            {"h": digest},
        )
        inv = (
            await db.execute(
                select(EmployeeInvitation).where(EmployeeInvitation.token_hash == digest)
            )
        ).scalar_one_or_none()

        if inv is None or inv.status != "pending" or inv.expires_at <= now:
            raise AppError(
                code="invalid_or_expired_invitation",
                title="Invalid Invitation",
                detail="This invitation is invalid, expired, already used, or revoked.",
                status_code=400,
            )

        # Ensure invitation belongs to the accepting user's verified email
        if inv.email.lower() != principal.email.lower():
            raise ForbiddenError("This invitation was issued for a different email address.")

        # Bind transaction-local PostgreSQL RLS to the invitation's organization
        await apply_rls_context(db, user_id=principal.user_id, organization_id=inv.organization_id)

        role = (await db.execute(select(Role).where(Role.id == inv.role_id))).scalar_one()

        existing_mem = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == inv.organization_id,
                    OrganizationMembership.user_id == principal.user_id,
                )
            )
        ).scalar_one_or_none()

        if existing_mem is not None:
            existing_mem.role_id = role.id
            existing_mem.all_branches = inv.all_branches
            existing_mem.status = "active"
            existing_mem.revoked_at = None
            existing_mem.token_version += 1
            membership = existing_mem
        else:
            membership = OrganizationMembership(
                organization_id=inv.organization_id,
                user_id=principal.user_id,
                role_id=role.id,
                all_branches=inv.all_branches,
                status="active",
            )
            db.add(membership)
            await db.flush()

        await db.execute(
            delete(MembershipBranch).where(MembershipBranch.membership_id == membership.id)
        )
        for bid_str in inv.allowed_branch_ids:
            db.add(
                MembershipBranch(
                    membership_id=membership.id,
                    branch_id=uuid.UUID(bid_str),
                    organization_id=inv.organization_id,
                )
            )

        linked_profile_id = inv.employee_profile_id
        if linked_profile_id is not None:
            emp = (
                await db.execute(
                    select(EmployeeProfile).where(EmployeeProfile.id == linked_profile_id)
                )
            ).scalar_one_or_none()
            if emp is not None:
                emp.user_id = principal.user_id
                emp.membership_id = membership.id
                if emp.employment_status != "active":
                    emp.employment_status = "active"

        inv.status = "accepted"
        inv.accepted_at = now
        inv.accepted_by_user_id = principal.user_id

        # Automatically switch caller's active org if they currently had none
        if principal.organization_id is None:
            await db.execute(
                update(Session)
                .where(Session.id == principal.session_id)
                .values(active_organization_id=inv.organization_id)
            )

        await record_audit_event(
            db,
            action="employee.invitation_accepted",
            resource_type="employee_invitation",
            resource_id=str(inv.id),
            organization_id=inv.organization_id,
            branch_id=inv.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"role_slug": role.slug, "membership_id": str(membership.id)},
        )

        return InvitationAcceptResponse(
            organization_id=inv.organization_id,
            membership_id=membership.id,
            role_slug=role.slug,
            employee_profile_id=linked_profile_id,
            status="accepted",
        )


async def suspend_or_reactivate_employee(
    employee_id: uuid.UUID,
    *,
    suspend: bool,
    principal: AuthPrincipal,
) -> EmployeeResponse:
    """Suspend (revoking org sessions) or reactivate a suspended employee."""
    assert principal.organization_id is not None
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        emp = (
            await db.execute(
                select(EmployeeProfile).where(EmployeeProfile.id == employee_id).with_for_update()
            )
        ).scalar_one_or_none()
        if emp is None:
            raise AppError(
                code="employee_not_found",
                title="Employee Not Found",
                detail="Employee record does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_access(principal, emp.branch_id)
        if emp.employment_status == "removed":
            raise AppError(
                code="employee_already_removed",
                title="Employee Already Removed",
                detail="A removed employee cannot be suspended or reactivated directly.",
                status_code=409,
            )
        if suspend and emp.user_id == principal.user_id:
            raise AppError(
                code="self_suspension_forbidden",
                title="Action Not Permitted",
                detail="You cannot suspend your own account.",
                status_code=409,
            )

        mem: OrganizationMembership | None = None
        if emp.membership_id is not None:
            mem = (
                await db.execute(
                    select(OrganizationMembership)
                    .options(selectinload(OrganizationMembership.role))
                    .where(OrganizationMembership.id == emp.membership_id)
                )
            ).scalar_one_or_none()

        newly_suspended = suspend and emp.employment_status != "suspended"
        if suspend:
            emp.employment_status = "suspended"
            if mem is not None:
                mem.status = "suspended"
                mem.token_version += 1
            if emp.user_id is not None:
                await db.execute(
                    update(Session)
                    .where(
                        Session.user_id == emp.user_id,
                        Session.active_organization_id == principal.organization_id,
                        Session.revoked_at.is_(None),
                    )
                    .values(revoked_at=now, revoked_reason="employee_suspended")
                )
            action = "employee.suspended"
        else:
            emp.employment_status = "active"
            if mem is not None and mem.status == "suspended":
                mem.status = "active"
            action = "employee.reactivated"

        audit_event = await record_audit_event(
            db,
            action=action,
            resource_type="employee_profile",
            resource_id=str(emp.id),
            organization_id=principal.organization_id,
            branch_id=emp.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
        )
        if newly_suspended:
            await emit_business_event(
                db,
                organization_id=principal.organization_id,
                branch_id=emp.branch_id,
                actor_user_id=principal.user_id,
                trigger_type="employee_action",
                idempotency_key=f"employee_suspended:{audit_event.id}",
                trigger_payload={"employee_id": str(emp.id), "action": "suspended"},
            )
        return _to_employee_response(emp, mem)


async def remove_employee_with_justification(
    employee_id: uuid.UUID,
    payload: EmployeeRemoveRequest,
    *,
    principal: AuthPrincipal,
    settings: Settings,
) -> EmployeeRemoveResponse:
    """Execute mandatory-justification employee removal with atomic revocation & immutable audit.

    Preserves global user accounts used by other organizations and all historical business records.
    """
    assert principal.organization_id is not None
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        # 1. Step-up verification: accept active step-up window OR inline password/MFA re-auth
        acting_user = (
            await db.execute(select(User).where(User.id == principal.user_id))
        ).scalar_one()

        step_up_ok = principal.step_up_active
        if payload.confirm_password:
            if not verify_password(payload.confirm_password, acting_user.password_hash):
                raise UnauthorizedError("Re-authentication password is incorrect.")
            step_up_ok = True
        elif payload.confirm_mfa_code:
            if not acting_user.mfa_enabled or not acting_user.mfa_secret_encrypted:
                raise UnauthorizedError("MFA is not enabled on your account.")
            secret = decrypt_secret(
                acting_user.mfa_secret_encrypted,
                master_secret=settings.secret_key.get_secret_value(),
            )
            if not verify_totp_code(secret=secret, code=payload.confirm_mfa_code):
                raise UnauthorizedError("Invalid MFA verification code.")
            step_up_ok = True

        if not step_up_ok:
            raise AppError(
                code="step_up_required",
                title="Re-Authentication Required",
                detail=(
                    "Confirm your password or MFA code (or verify step-up) before removing "
                    "an employee."
                ),
                status_code=403,
            )

        # 2. Load target employee under strict PostgreSQL RLS (Café B -> 404)
        emp = (
            await db.execute(
                select(EmployeeProfile).where(EmployeeProfile.id == employee_id).with_for_update()
            )
        ).scalar_one_or_none()
        if emp is None:
            raise AppError(
                code="employee_not_found",
                title="Employee Not Found",
                detail="Employee record does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_access(principal, emp.branch_id)

        if emp.employment_status == "removed":
            raise AppError(
                code="employee_already_removed",
                title="Already Removed",
                detail="This employee has already been removed from the organization.",
                status_code=409,
            )

        # 3. Prevent self-removal of acting owner
        if emp.user_id is not None and emp.user_id == principal.user_id:
            raise AppError(
                code="self_removal_forbidden",
                title="Cannot Remove Own Account",
                detail=(
                    "An owner cannot remove their own account directly. "
                    "Use an ownership-transfer procedure instead."
                ),
                status_code=409,
            )

        # 4. Load linked membership & enforce last-active-owner lock (FOR UPDATE)
        mem: OrganizationMembership | None = None
        if emp.membership_id is not None:
            mem = (
                await db.execute(
                    select(OrganizationMembership)
                    .options(selectinload(OrganizationMembership.role))
                    .where(OrganizationMembership.id == emp.membership_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
        elif emp.user_id is not None:
            mem = (
                await db.execute(
                    select(OrganizationMembership)
                    .options(selectinload(OrganizationMembership.role))
                    .where(
                        OrganizationMembership.organization_id == principal.organization_id,
                        OrganizationMembership.user_id == emp.user_id,
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()

        if mem is not None and mem.role.slug == "owner" and mem.status == "active":
            owner_role = (await db.execute(select(Role).where(Role.slug == "owner"))).scalar_one()
            active_owners = (
                (
                    await db.execute(
                        select(OrganizationMembership)
                        .where(
                            OrganizationMembership.organization_id == principal.organization_id,
                            OrganizationMembership.role_id == owner_role.id,
                            OrganizationMembership.status == "active",
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            if len(active_owners) <= 1:
                raise AppError(
                    code="last_owner_protected",
                    title="Last Active Owner Protected",
                    detail=(
                        "Cannot remove the last active owner of this organization. "
                        "Transfer ownership to another active owner first."
                    ),
                    status_code=409,
                )

        prev_emp_status = emp.employment_status
        prev_mem_status = mem.status if mem is not None else None

        # 5. Soft-terminate/remove employee profile while preserving historical records
        emp.employment_status = "removed"
        emp.removed_at = now
        if emp.terminated_at is None:
            emp.terminated_at = now

        # 6. Immediately revoke organization membership & bump token_version
        new_mem_status: str | None = None
        if mem is not None:
            mem.status = "revoked"
            mem.revoked_at = now
            mem.token_version += 1
            new_mem_status = "revoked"

        # 7. Immediately revoke active sessions scoped to THIS organization ONLY
        #    (sessions active in OTHER organizations remain untouched!)
        revoked_sessions_count = 0
        if emp.user_id is not None:
            res_sess = await db.execute(
                update(Session)
                .where(
                    Session.user_id == emp.user_id,
                    Session.active_organization_id == principal.organization_id,
                    Session.revoked_at.is_(None),
                )
                .values(revoked_at=now, revoked_reason="employee_removed")
                .returning(Session.id)
            )
            revoked_sessions_count = len(res_sess.fetchall())

        # 8. Invalidate all outstanding pending invitations for this employee in this org
        inv_filters = [
            EmployeeInvitation.status == "pending",
            EmployeeInvitation.employee_profile_id == emp.id,
        ]
        res_inv_by_profile = await db.execute(
            update(EmployeeInvitation)
            .where(*inv_filters)
            .values(status="revoked", revoked_at=now)
            .returning(EmployeeInvitation.id)
        )
        revoked_inv_ids = set(res_inv_by_profile.scalars().all())
        if emp.email:
            res_inv_by_email = await db.execute(
                update(EmployeeInvitation)
                .where(
                    EmployeeInvitation.status == "pending",
                    EmployeeInvitation.email == emp.email.lower(),
                )
                .values(status="revoked", revoked_at=now)
                .returning(EmployeeInvitation.id)
            )
            revoked_inv_ids.update(res_inv_by_email.scalars().all())
        revoked_invitations_count = len(revoked_inv_ids)

        # 9. Record immutable removal audit entry (append-only PostgreSQL table)
        removal_record = EmployeeRemovalRecord(
            organization_id=principal.organization_id,
            branch_id=emp.branch_id,
            employee_profile_id=emp.id,
            target_user_id=emp.user_id,
            acting_user_id=principal.user_id,
            action_type="remove_employee",
            reason_code=payload.reason_code,
            justification_text=payload.justification,
            previous_employment_status=prev_emp_status,
            new_employment_status="removed",
            previous_membership_status=prev_mem_status,
            new_membership_status=new_mem_status,
            revoked_sessions_count=revoked_sessions_count,
            revoked_invitations_count=revoked_invitations_count,
            global_user_preserved=True,
            notification_dispatched=True,
            step_up_verified=True,
            approval_metadata={
                "step_up_method": (
                    "password"
                    if payload.confirm_password
                    else "mfa"
                    if payload.confirm_mfa_code
                    else "active_session_step_up"
                )
            },
            request_id=request_id_ctx.get(),
        )
        db.add(removal_record)
        await db.flush()

        # 10. Record general audit_logs event (confidential justification stays restricted to
        #     employee_removal_records guarded by employees.removal_audit.read)
        await record_audit_event(
            db,
            action="employee.removed",
            resource_type="employee_profile",
            resource_id=str(emp.id),
            organization_id=principal.organization_id,
            branch_id=emp.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={
                "removal_event_id": str(removal_record.id),
                "reason_code": payload.reason_code,
                "revoked_sessions_count": revoked_sessions_count,
                "revoked_invitations_count": revoked_invitations_count,
                "global_user_preserved": True,
            },
        )

        await emit_business_event(
            db,
            organization_id=principal.organization_id,
            branch_id=emp.branch_id,
            actor_user_id=principal.user_id,
            trigger_type="employee_action",
            idempotency_key=f"employee_removed:{removal_record.id}",
            trigger_payload={"employee_id": str(emp.id), "action": "removed"},
        )

        rec_resp = EmployeeRemovalRecordResponse(
            id=removal_record.id,
            organization_id=removal_record.organization_id,
            branch_id=removal_record.branch_id,
            employee_profile_id=removal_record.employee_profile_id,
            employee_full_name=emp.full_name,
            employee_code=emp.employee_code,
            target_user_id=removal_record.target_user_id,
            acting_user_id=removal_record.acting_user_id,
            acting_user_name=acting_user.full_name,
            action_type=removal_record.action_type,
            reason_code=removal_record.reason_code,
            justification_text=removal_record.justification_text,
            previous_employment_status=removal_record.previous_employment_status,
            new_employment_status=removal_record.new_employment_status,
            previous_membership_status=removal_record.previous_membership_status,
            new_membership_status=removal_record.new_membership_status,
            revoked_sessions_count=removal_record.revoked_sessions_count,
            revoked_invitations_count=removal_record.revoked_invitations_count,
            global_user_preserved=removal_record.global_user_preserved,
            notification_dispatched=removal_record.notification_dispatched,
            step_up_verified=removal_record.step_up_verified,
            request_id=removal_record.request_id,
            created_at=removal_record.created_at,
        )

        return EmployeeRemoveResponse(
            status="removed",
            message=(
                f"Employee '{emp.full_name}' has been removed from this organization. "
                "Access revoked and removal recorded in immutable audit history."
            ),
            removal_record=rec_resp,
        )


async def list_removal_history(
    principal: AuthPrincipal, *, limit: int = 50
) -> list[EmployeeRemovalRecordResponse]:
    """Return confidential employee removal justification history for authorized users only."""
    safe_limit = min(max(limit, 1), 100)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(EmployeeRemovalRecord)
                    .order_by(EmployeeRemovalRecord.created_at.desc())
                    .limit(safe_limit)
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            return []

        emp_ids = {r.employee_profile_id for r in rows}
        actor_ids = {r.acting_user_id for r in rows}
        emps = {
            e.id: e
            for e in (
                await db.execute(select(EmployeeProfile).where(EmployeeProfile.id.in_(emp_ids)))
            )
            .scalars()
            .all()
        }
        actors = {
            u.id: u
            for u in (await db.execute(select(User).where(User.id.in_(actor_ids)))).scalars().all()
        }

        return [
            EmployeeRemovalRecordResponse(
                id=r.id,
                organization_id=r.organization_id,
                branch_id=r.branch_id,
                employee_profile_id=r.employee_profile_id,
                employee_full_name=(
                    emps[r.employee_profile_id].full_name if r.employee_profile_id in emps else None
                ),
                employee_code=(
                    emps[r.employee_profile_id].employee_code
                    if r.employee_profile_id in emps
                    else None
                ),
                target_user_id=r.target_user_id,
                acting_user_id=r.acting_user_id,
                acting_user_name=actors[r.acting_user_id].full_name
                if r.acting_user_id in actors
                else None,
                action_type=r.action_type,
                reason_code=r.reason_code,
                justification_text=r.justification_text,
                previous_employment_status=r.previous_employment_status,
                new_employment_status=r.new_employment_status,
                previous_membership_status=r.previous_membership_status,
                new_membership_status=r.new_membership_status,
                revoked_sessions_count=r.revoked_sessions_count,
                revoked_invitations_count=r.revoked_invitations_count,
                global_user_preserved=r.global_user_preserved,
                notification_dispatched=r.notification_dispatched,
                step_up_verified=r.step_up_verified,
                request_id=r.request_id,
                created_at=r.created_at,
            )
            for r in rows
        ]
