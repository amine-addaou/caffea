"""Organization provisioning, onboarding equipment logic, branches, roles, and audit queries."""

from __future__ import annotations

import base64
import re
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.errors import AppError, ForbiddenError
from app.database.session import db_session, tenant_scoped_session
from app.integrations.telegram_dispatch import normalize_telegram_username, parse_chat_id
from app.models.audit import AuditLog
from app.models.employees import FileMetadata
from app.models.identity import Session
from app.models.tenant import (
    Branch,
    Organization,
    OrganizationMembership,
    Permission,
    Role,
    RolePermission,
)
from app.schemas.phase2 import (
    AuditLogResponse,
    BranchCreateRequest,
    BranchResponse,
    BranchUpdateRequest,
    CreateOrganizationRequest,
    EquipmentQuestionnaire,
    OnboardingRequest,
    OrganizationResponse,
    RoleResponse,
    UpdateOrganizationRequest,
)
from app.security.file_storage import validate_private_image
from app.security.rbac import ROLE_TEMPLATES
from app.services.audit_service import record_audit_event
from app.services.automation_service import provision_architecture_workflows
from app.services.billing_service import (
    enforce_branch_entitlement,
    provision_trial_subscription,
)
from app.services.cafe_hours import DEFAULT_OPENING_HOURS, normalize_opening_hours
from app.services.storage_service import (
    PrivateFileDownload,
    resolve_private_download,
    store_private_upload,
)

CORE_ALWAYS_AVAILABLE_MODULES: dict[str, bool] = {
    "digital_menu": True,
    "qr_ordering": True,
    "tables": True,
    "reservations": True,
    "inventory": True,
    "suppliers": True,
    "employees": True,
    "equipment_maintenance": True,
    "analytics": True,
    "ai_assistant": True,
}


def _to_org_response(org: Organization) -> OrganizationResponse:
    resp = OrganizationResponse.model_validate(org)
    prefs: dict[str, Any] = (
        org.business_preferences if isinstance(org.business_preferences, dict) else {}
    )
    logo = prefs.get("logo_data_url")
    resp.logo_data_url = logo if isinstance(logo, str) and logo.strip() else None
    resp.daily_report_enabled = bool(prefs.get("daily_report_enabled", True))
    rep_email = prefs.get("daily_report_email")
    resp.daily_report_email = (
        rep_email if isinstance(rep_email, str) and rep_email.strip() else None
    )
    resp.daily_report_telegram_enabled = bool(prefs.get("daily_report_telegram_enabled", True))
    tg_chat = prefs.get("daily_report_telegram_chat_id")
    resp.daily_report_telegram_chat_id = (
        str(tg_chat).strip() if tg_chat is not None and str(tg_chat).strip() else None
    )
    tg_user = prefs.get("owner_telegram_username")
    resp.owner_telegram_username = (
        tg_user if isinstance(tg_user, str) and tg_user.strip() else None
    )
    resp.opening_hours = normalize_opening_hours(org.opening_hours)
    return resp


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "cafe"
    return f"{base}-{secrets.token_hex(3)}"


def derive_enabled_modules(
    equipment: EquipmentQuestionnaire,
    desired: dict[str, bool],
) -> dict[str, bool]:
    """Configure platform modules from questionnaire answers without requiring hardware."""
    modules = dict(CORE_ALWAYS_AVAILABLE_MODULES)
    for key, val in desired.items():
        if key in modules:
            modules[key] = bool(val)

    modules["pos_connector"] = equipment.pos_system != "none" and desired.get("pos_connector", True)
    modules["kitchen_display_sync"] = equipment.kitchen_display != "none"
    modules["cold_chain_sensors"] = equipment.refrigerator_sensors != "none"
    # Computer vision is strictly opt-in AND requires compatible cameras (never forced)
    modules["smart_vision"] = equipment.cameras != "none" and bool(
        desired.get("smart_vision", False)
    )
    modules["multi_branch"] = bool(desired.get("multi_branch", False))
    modules["automation_engine"] = bool(desired.get("automation_engine", True))
    return modules


async def create_organization(
    payload: CreateOrganizationRequest,
    *,
    principal: AuthPrincipal,
) -> OrganizationResponse:
    """Create a cafe tenant, primary branch, 9 default RBAC roles, and owner membership."""
    default_equipment = EquipmentQuestionnaire()
    initial_modules = derive_enabled_modules(default_equipment, {})

    org_id = uuid.uuid4()
    initial_prefs: dict[str, Any] = {"daily_report_enabled": True}
    if payload.logo_data_url:
        initial_prefs["logo_data_url"] = payload.logo_data_url
    initial_hours = (
        normalize_opening_hours(payload.opening_hours)
        if payload.opening_hours
        else dict(DEFAULT_OPENING_HOURS)
    )
    async with db_session(user_id=principal.user_id, organization_id=org_id) as db:
        org = Organization(
            id=org_id,
            name=payload.name.strip(),
            slug=_slugify(payload.name),
            description=payload.description,
            business_category=payload.business_category,
            address=payload.address,
            country=payload.country,
            city=payload.city,
            contact_email=str(payload.contact_email) if payload.contact_email else None,
            contact_phone=payload.contact_phone,
            opening_hours=initial_hours,
            currency=payload.currency,
            timezone=payload.timezone,
            reporting_language=payload.reporting_language,
            tax_rate_percent=payload.tax_rate_percent,
            table_capacity=payload.table_capacity,
            equipment_profile=default_equipment.model_dump(),
            enabled_modules=initial_modules,
            business_preferences=initial_prefs,
        )
        db.add(org)
        await db.flush()

        primary_branch = Branch(
            organization_id=org.id,
            name=payload.first_branch_name.strip(),
            code="MAIN",
            address=payload.address,
            city=payload.city,
            country=payload.country,
            phone=payload.contact_phone,
            timezone=payload.timezone,
            table_capacity=payload.table_capacity,
            is_primary=True,
            is_active=True,
        )
        db.add(primary_branch)

        # Load global seeded permissions
        perm_rows = (await db.execute(select(Permission))).scalars().all()
        perm_by_code = {p.code: p.id for p in perm_rows}

        owner_role: Role | None = None
        for slug, template in ROLE_TEMPLATES.items():
            role = Role(
                organization_id=org.id,
                slug=slug,
                name=str(template["name"]),
                description=str(template["description"]),
                is_system=True,
            )
            db.add(role)
            await db.flush()
            if slug == "owner":
                owner_role = role

            template_perms = template["permissions"]
            assert isinstance(template_perms, tuple)
            for perm_code in template_perms:
                perm_id = perm_by_code.get(perm_code)
                if perm_id is not None:
                    db.add(
                        RolePermission(
                            role_id=role.id,
                            permission_id=perm_id,
                            organization_id=org.id,
                        )
                    )

        assert owner_role is not None
        membership = OrganizationMembership(
            organization_id=org.id,
            user_id=principal.user_id,
            role_id=owner_role.id,
            all_branches=True,
            status="active",
        )
        db.add(membership)

        # Provision default 14-day evaluation subscription & backend entitlements
        await provision_trial_subscription(
            db, organization_id=org.id, currency=org.currency
        )

        # Bind current session to the new organization
        await db.execute(
            update(Session)
            .where(Session.id == principal.session_id)
            .values(active_organization_id=org.id)
        )

        await record_audit_event(
            db,
            action="organization.created",
            resource_type="organization",
            resource_id=str(org.id),
            organization_id=org.id,
            branch_id=primary_branch.id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"name": org.name, "currency": org.currency},
        )
        await db.flush()
        return _to_org_response(org)


async def get_current_organization(principal: AuthPrincipal) -> OrganizationResponse:
    """Read active organization strictly inside PostgreSQL RLS tenant scope."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="organization_not_found",
                title="Organization Not Found",
                detail="Active organization was not found.",
                status_code=404,
            )
        return _to_org_response(org)


async def update_current_organization(
    payload: UpdateOrganizationRequest,
    *,
    principal: AuthPrincipal,
) -> OrganizationResponse:
    """Update active cafe profile fields inside RLS tenant scope."""
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        prefs: dict[str, Any] = dict(org.business_preferences or {})
        prefs_changed = False

        for field, value in updates.items():
            if field == "logo_data_url":
                if value:
                    prefs["logo_data_url"] = value
                else:
                    prefs.pop("logo_data_url", None)
                prefs_changed = True
                continue
            if field == "daily_report_enabled":
                prefs["daily_report_enabled"] = bool(value)
                prefs_changed = True
                continue
            if field == "daily_report_email":
                if value:
                    prefs["daily_report_email"] = str(value).lower()
                else:
                    prefs.pop("daily_report_email", None)
                prefs_changed = True
                continue
            if field == "daily_report_telegram_enabled":
                prefs["daily_report_telegram_enabled"] = bool(value)
                prefs_changed = True
                continue
            if field == "daily_report_telegram_chat_id":
                raw_cid = str(value).strip() if value is not None else ""
                if not raw_cid:
                    prefs.pop("daily_report_telegram_chat_id", None)
                else:
                    parsed_cid = parse_chat_id(raw_cid)
                    if parsed_cid is None:
                        raise AppError(
                            code="invalid_telegram_chat_id",
                            title="Invalid Telegram Chat ID",
                            detail="Telegram chat ID must be a valid integer (e.g. 123456789).",
                            status_code=422,
                        )
                    prefs["daily_report_telegram_chat_id"] = str(parsed_cid)
                prefs_changed = True
                continue
            if field == "owner_telegram_username":
                raw_u = str(value).strip() if value is not None else ""
                if not raw_u:
                    prefs.pop("owner_telegram_username", None)
                else:
                    norm_u = normalize_telegram_username(raw_u)
                    if norm_u is None:
                        raise AppError(
                            code="invalid_telegram_username",
                            title="Invalid Telegram Username",
                            detail="Telegram username must be 5 to 32 letters, digits, or _.",
                            status_code=422,
                        )
                    prefs["owner_telegram_username"] = norm_u
                prefs_changed = True
                continue
            if field == "opening_hours" and isinstance(value, dict):
                value = normalize_opening_hours(value)
            if field in ("country", "currency") and isinstance(value, str):
                value = value.upper()
            setattr(org, field, value)

        if prefs_changed:
            org.business_preferences = prefs

        await record_audit_event(
            db,
            action="organization.updated",
            resource_type="organization",
            resource_id=str(org.id),
            organization_id=org.id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"updated_fields": sorted(updates.keys())},
        )
        await db.flush()
        return _to_org_response(org)


async def upload_private_organization_logo(
    *,
    data: bytes,
    filename: str | None,
    declared_content_type: str | None,
    principal: AuthPrincipal,
) -> OrganizationResponse:
    assert principal.organization_id is not None
    validated = validate_private_image(
        data,
        organization_id=principal.organization_id,
        original_filename=filename,
        category="organization_logo",
        declared_content_type=declared_content_type,
    )
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        metadata = await store_private_upload(
            db,
            organization_id=org.id,
            user_id=principal.user_id,
            category="organization_logo",
            upload=validated,
            data=data,
        )
        org.logo_file_key = metadata.storage_key
        if len(data) <= 185_000:
            prefs = dict(org.business_preferences or {})
            b64 = base64.b64encode(data).decode("ascii")
            prefs["logo_data_url"] = f"data:{validated.content_type};base64,{b64}"
            org.business_preferences = prefs
        await record_audit_event(
            db,
            action="organization.logo_uploaded",
            resource_type="file_metadata",
            resource_id=str(metadata.id),
            organization_id=org.id,
            actor_user_id=principal.user_id,
        )
        return _to_org_response(org)


async def download_private_organization_logo(principal: AuthPrincipal) -> PrivateFileDownload:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        metadata = (
            await db.execute(
                select(FileMetadata)
                .join(Organization, Organization.logo_file_key == FileMetadata.storage_key)
                .where(
                    Organization.id == principal.organization_id,
                    FileMetadata.organization_id == principal.organization_id,
                    FileMetadata.category == "organization_logo",
                )
            )
        ).scalar_one_or_none()
        if metadata is not None:
            download = await resolve_private_download(
                metadata, organization_id=principal.organization_id, category="organization_logo"
            )
            if download is not None:
                return download
    raise AppError(
        code="logo_not_found",
        title="Logo Not Found",
        detail="No private logo is available for this organization.",
        status_code=404,
    )


async def complete_onboarding(
    payload: OnboardingRequest,
    *,
    principal: AuthPrincipal,
) -> OrganizationResponse:
    """Save equipment questionnaire answers, auto-configure modules, and mark onboarding done."""
    modules = derive_enabled_modules(payload.equipment, payload.desired_modules)
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        org.equipment_profile = payload.equipment.model_dump()
        org.enabled_modules = modules
        if payload.opening_hours:
            org.opening_hours = payload.opening_hours
        org.onboarding_completed_at = now

        workflows_created = await provision_architecture_workflows(
            db,
            organization_id=org.id,
            enabled_modules=modules,
            equipment_profile=org.equipment_profile,
            actor_user_id=principal.user_id,
        )

        await record_audit_event(
            db,
            action="organization.onboarding_completed",
            resource_type="organization",
            resource_id=str(org.id),
            organization_id=org.id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={
                "smart_vision_enabled": modules.get("smart_vision", False),
                "tailored_workflows_provisioned": workflows_created,
            },
        )
        await db.flush()
        return _to_org_response(org)


async def list_branches(principal: AuthPrincipal) -> list[BranchResponse]:
    """List branches visible to caller (RLS + branch-level scope)."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(Branch).order_by(Branch.is_primary.desc(), Branch.created_at.asc())
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(Branch.id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt)).scalars().all()
        return [BranchResponse.model_validate(row) for row in rows]


async def create_branch(
    payload: BranchCreateRequest,
    *,
    principal: AuthPrincipal,
) -> BranchResponse:
    """Create a new branch inside the active organization."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        await enforce_branch_entitlement(db, principal.organization_id)
        dup = (
            await db.execute(select(Branch).where(Branch.code == payload.code))
        ).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                code="branch_code_exists",
                title="Duplicate Branch Code",
                detail=f"A branch with code '{payload.code}' already exists in your organization.",
                status_code=409,
            )

        branch = Branch(
            organization_id=principal.organization_id,
            name=payload.name.strip(),
            code=payload.code,
            address=payload.address,
            city=payload.city,
            country=payload.country,
            phone=payload.phone,
            timezone=payload.timezone,
            table_capacity=payload.table_capacity,
            is_primary=False,
            is_active=True,
        )
        db.add(branch)
        await db.flush()

        await record_audit_event(
            db,
            action="branch.created",
            resource_type="branch",
            resource_id=str(branch.id),
            organization_id=principal.organization_id,
            branch_id=branch.id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"code": branch.code, "name": branch.name},
        )
        return BranchResponse.model_validate(branch)


async def update_branch(
    branch_id: uuid.UUID,
    payload: BranchUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> BranchResponse:
    """Update a branch after verifying RLS ownership and caller branch scope."""
    if not principal.all_branches and branch_id not in principal.allowed_branch_ids:
        raise ForbiddenError("You are not authorized to modify this branch.")

    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        branch = (
            await db.execute(select(Branch).where(Branch.id == branch_id))
        ).scalar_one_or_none()
        if branch is None:
            raise AppError(
                code="branch_not_found",
                title="Branch Not Found",
                detail="Requested branch does not exist in your organization.",
                status_code=404,
            )

        for field, value in updates.items():
            setattr(branch, field, value)

        await record_audit_event(
            db,
            action="branch.updated",
            resource_type="branch",
            resource_id=str(branch.id),
            organization_id=principal.organization_id,
            branch_id=branch.id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"updated_fields": sorted(updates.keys())},
        )
        await db.flush()
        return BranchResponse.model_validate(branch)


async def list_roles(principal: AuthPrincipal) -> list[RoleResponse]:
    """List roles and resolved granular permissions for the active organization."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(Role)
                    .options(
                        selectinload(Role.role_permissions).selectinload(RolePermission.permission)
                    )
                    .order_by(Role.slug.asc())
                )
            )
            .scalars()
            .all()
        )
        return [
            RoleResponse(
                id=role.id,
                slug=role.slug,
                name=role.name,
                description=role.description,
                is_system=role.is_system,
                permissions=sorted(rp.permission.code for rp in role.role_permissions),
            )
            for role in rows
        ]


async def list_audit_logs(
    principal: AuthPrincipal, *, limit: int = 50, offset: int = 0
) -> list[AuditLogResponse]:
    """List paginated append-only audit logs strictly inside the active organization RLS scope."""
    safe_limit = min(max(limit, 1), 100)
    safe_offset = max(offset, 0)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(AuditLog)
                    .order_by(AuditLog.created_at.desc())
                    .limit(safe_limit)
                    .offset(safe_offset)
                )
            )
            .scalars()
            .all()
        )
        return [AuditLogResponse.model_validate(row) for row in rows]
