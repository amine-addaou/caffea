"""Phase 6 domain services: workforce scheduling, attendance, tasks, handovers & equipment."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AuthPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, ForbiddenError
from app.database.session import tenant_scoped_session
from app.integrations.telegram_dispatch import (
    build_telegram_url,
    is_bot_push_configured,
    resolve_owner_telegram_chat_ids,
    send_telegram_text,
)
from app.models.employees import EmployeeProfile, FileMetadata
from app.models.tenant import Branch, Organization
from app.models.workforce_equipment import (
    AttendanceRecord,
    EquipmentAsset,
    MaintenanceRecord,
    ShiftHandover,
    WorkforceShift,
    WorkforceTask,
)
from app.schemas.phase6 import (
    AttendanceClockInRequest,
    AttendanceClockOutRequest,
    AttendanceResponse,
    EquipmentAlertResponse,
    EquipmentCreateRequest,
    EquipmentReminderItem,
    EquipmentRemindersResponse,
    EquipmentResponse,
    EquipmentUpdateRequest,
    MaintenanceRecordCreateRequest,
    MaintenanceRecordResponse,
    MaintenanceRecordUpdateRequest,
    ShiftCreateRequest,
    ShiftHandoverCreateRequest,
    ShiftHandoverResponse,
    ShiftResponse,
    ShiftUpdateRequest,
    TaskCreateRequest,
    TaskResponse,
    TaskUpdateRequest,
)
from app.security.file_storage import (
    read_private_object,
    validate_invoice_document,
    write_private_object,
)
from app.services.audit_service import record_audit_event
from app.services.automation_service import create_notification_row

TWO_DP = Decimal("0.01")
MAINTENANCE_DUE_SOON_DAYS = 14
WARRANTY_EXPIRING_DAYS = 30
RECURRING_INCIDENT_WINDOW_DAYS = 90
RECURRING_INCIDENT_THRESHOLD = 2


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _ensure_branch_scope(principal: AuthPrincipal, branch_id: uuid.UUID) -> None:
    if principal.all_branches:
        return
    if branch_id not in principal.allowed_branch_ids:
        raise ForbiddenError("You do not have access to this branch.")


def _to_attendance_response(rec: AttendanceRecord) -> AttendanceResponse:
    worked_minutes: int | None = None
    if rec.clock_out_at is not None:
        raw_mins = int((rec.clock_out_at - rec.clock_in_at).total_seconds() // 60)
        worked_minutes = max(0, raw_mins - rec.break_minutes)
    return AttendanceResponse(
        id=rec.id,
        organization_id=rec.organization_id,
        branch_id=rec.branch_id,
        employee_profile_id=rec.employee_profile_id,
        shift_id=rec.shift_id,
        clock_in_at=rec.clock_in_at,
        clock_out_at=rec.clock_out_at,
        break_minutes=rec.break_minutes,
        status=rec.status,
        notes=rec.notes,
        worked_minutes=worked_minutes,
    )


def _to_equipment_response(asset: EquipmentAsset) -> EquipmentResponse:
    today = datetime.now(UTC).date()
    is_due = (
        asset.status != "retired"
        and asset.next_maintenance_due is not None
        and asset.next_maintenance_due <= (today + timedelta(days=MAINTENANCE_DUE_SOON_DAYS))
    )
    is_warranty = (
        asset.status != "retired"
        and asset.warranty_expires_on is not None
        and today <= asset.warranty_expires_on <= (today + timedelta(days=WARRANTY_EXPIRING_DAYS))
    )
    return EquipmentResponse(
        id=asset.id,
        organization_id=asset.organization_id,
        branch_id=asset.branch_id,
        asset_code=asset.asset_code,
        name=asset.name,
        equipment_type=asset.equipment_type,
        brand=asset.brand,
        model=asset.model,
        serial_number=asset.serial_number,
        photo_file_id=asset.photo_file_id,
        purchase_date=asset.purchase_date,
        warranty_expires_on=asset.warranty_expires_on,
        location_in_branch=asset.location_in_branch,
        maintenance_interval_days=asset.maintenance_interval_days,
        last_maintenance_date=asset.last_maintenance_date,
        next_maintenance_due=asset.next_maintenance_due,
        service_provider_name=asset.service_provider_name,
        service_provider_phone=asset.service_provider_phone,
        status=asset.status,
        notes=asset.notes,
        is_maintenance_due=is_due,
        is_warranty_expiring=is_warranty,
        created_at=asset.created_at,
    )


# ---------------------------------------------------------------------------
# Workforce: Shifts, Attendance, Tasks & Handovers
# ---------------------------------------------------------------------------


async def list_shifts(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> list[ShiftResponse]:
    if branch_id is not None:
        _ensure_branch_scope(principal, branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(WorkforceShift).order_by(
            WorkforceShift.shift_date.desc(), WorkforceShift.start_time.asc()
        )
        if branch_id is not None:
            stmt = stmt.where(WorkforceShift.branch_id == branch_id)
        elif not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(WorkforceShift.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt.limit(100))).scalars().all()
        return [ShiftResponse.model_validate(r) for r in rows]


async def _ensure_no_shift_overlap(
    db: AsyncSession,
    *,
    employee_profile_id: uuid.UUID,
    shift_date: date,
    start_time: time,
    end_time: time,
    exclude_id: uuid.UUID | None = None,
) -> None:
    """Refuse planning one person twice at the same time; back-to-back shifts are fine."""
    # Locking the employee serialises two managers planning at the same moment.
    await db.execute(
        select(EmployeeProfile.id)
        .where(EmployeeProfile.id == employee_profile_id)
        .with_for_update()
    )
    stmt = select(WorkforceShift.id).where(
        WorkforceShift.employee_profile_id == employee_profile_id,
        WorkforceShift.shift_date == shift_date,
        WorkforceShift.status != "cancelled",
        WorkforceShift.start_time < end_time,
        WorkforceShift.end_time > start_time,
    )
    if exclude_id is not None:
        stmt = stmt.where(WorkforceShift.id != exclude_id)
    if (await db.execute(stmt.limit(1))).scalar_one_or_none() is not None:
        raise AppError(
            code="shift_overlap",
            title="Shift Overlap",
            detail="This employee already has a shift at this time.",
            status_code=409,
        )


async def create_shift(payload: ShiftCreateRequest, *, principal: AuthPrincipal) -> ShiftResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    if payload.end_time <= payload.start_time:
        raise AppError(
            code="invalid_shift_window",
            title="Invalid Shift Time",
            detail="Shift end_time must be after start_time.",
            status_code=422,
        )

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        branch = (
            await db.execute(select(Branch).where(Branch.id == payload.branch_id))
        ).scalar_one_or_none()
        if branch is None:
            raise AppError(
                code="branch_not_found",
                title="Branch Not Found",
                detail="Branch does not exist in your organization.",
                status_code=404,
            )
        emp = (
            await db.execute(
                select(EmployeeProfile).where(
                    EmployeeProfile.id == payload.employee_profile_id,
                    EmployeeProfile.employment_status == "active",
                )
            )
        ).scalar_one_or_none()
        if emp is None:
            raise AppError(
                code="employee_not_found",
                title="Active Employee Not Found",
                detail="Employee profile is not active in your organization.",
                status_code=404,
            )

        await _ensure_no_shift_overlap(
            db,
            employee_profile_id=emp.id,
            shift_date=payload.shift_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
        )
        shift = WorkforceShift(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            employee_profile_id=emp.id,
            shift_date=payload.shift_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
            role_label=payload.role_label.strip(),
            status="scheduled",
            notes=payload.notes,
            created_by_user_id=principal.user_id,
        )
        db.add(shift)
        await db.flush()
        return ShiftResponse.model_validate(shift)


async def update_shift(
    shift_id: uuid.UUID, payload: ShiftUpdateRequest, *, principal: AuthPrincipal
) -> ShiftResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        shift = (
            await db.execute(select(WorkforceShift).where(WorkforceShift.id == shift_id))
        ).scalar_one_or_none()
        if shift is None:
            raise AppError(
                code="shift_not_found",
                title="Shift Not Found",
                detail="Shift does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, shift.branch_id)
        previous_slot = (shift.shift_date, shift.start_time, shift.end_time)
        was_cancelled = shift.status == "cancelled"
        for k, v in updates.items():
            if v is None and k != "notes":
                continue
            setattr(shift, k, v)
        if shift.end_time <= shift.start_time:
            raise AppError(
                code="invalid_shift_window",
                title="Invalid Shift Time",
                detail="Shift end_time must be after start_time.",
                status_code=422,
            )
        if shift.status != "cancelled" and (
            was_cancelled
            or (shift.shift_date, shift.start_time, shift.end_time) != previous_slot
        ):
            await _ensure_no_shift_overlap(
                db,
                employee_profile_id=shift.employee_profile_id,
                shift_date=shift.shift_date,
                start_time=shift.start_time,
                end_time=shift.end_time,
                exclude_id=shift.id,
            )
        await db.flush()
        return ShiftResponse.model_validate(shift)


async def list_attendance(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> list[AttendanceResponse]:
    if branch_id is not None:
        _ensure_branch_scope(principal, branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(AttendanceRecord).order_by(AttendanceRecord.clock_in_at.desc())
        if branch_id is not None:
            stmt = stmt.where(AttendanceRecord.branch_id == branch_id)
        elif not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(AttendanceRecord.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt.limit(100))).scalars().all()
        return [_to_attendance_response(r) for r in rows]


async def clock_in_attendance(
    payload: AttendanceClockInRequest, *, principal: AuthPrincipal
) -> AttendanceResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    clock_in_time = payload.clock_in_at or datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        emp = (
            await db.execute(
                select(EmployeeProfile).where(
                    EmployeeProfile.id == payload.employee_profile_id,
                    EmployeeProfile.employment_status == "active",
                )
            )
        ).scalar_one_or_none()
        if emp is None:
            raise AppError(
                code="employee_not_found",
                title="Active Employee Not Found",
                detail="Employee profile is not active in your organization.",
                status_code=404,
            )
        open_rec = (
            await db.execute(
                select(AttendanceRecord).where(
                    AttendanceRecord.employee_profile_id == emp.id,
                    AttendanceRecord.status == "clocked_in",
                )
            )
        ).scalar_one_or_none()
        if open_rec is not None:
            raise AppError(
                code="already_clocked_in",
                title="Already Clocked In",
                detail="This employee already has an open attendance shift. Clock out first.",
                status_code=409,
            )
        rec = AttendanceRecord(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            employee_profile_id=emp.id,
            shift_id=payload.shift_id,
            clock_in_at=clock_in_time,
            status="clocked_in",
            notes=payload.notes,
            recorded_by_user_id=principal.user_id,
        )
        db.add(rec)
        await db.flush()
        return _to_attendance_response(rec)


async def clock_out_attendance(
    attendance_id: uuid.UUID,
    payload: AttendanceClockOutRequest,
    *,
    principal: AuthPrincipal,
) -> AttendanceResponse:
    clock_out_time = payload.clock_out_at or datetime.now(UTC)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rec = (
            await db.execute(
                select(AttendanceRecord)
                .where(AttendanceRecord.id == attendance_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if rec is None:
            raise AppError(
                code="attendance_not_found",
                title="Attendance Record Not Found",
                detail="Attendance record does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, rec.branch_id)
        if rec.status != "clocked_in":
            raise AppError(
                code="already_clocked_out",
                title="Already Clocked Out",
                detail="This employee has already clocked out.",
                status_code=409,
            )
        if clock_out_time < rec.clock_in_at:
            raise AppError(
                code="invalid_clock_out",
                title="Invalid Clock-Out Time",
                detail="Clock-out time cannot precede clock-in time.",
                status_code=422,
            )
        rec.clock_out_at = clock_out_time
        rec.break_minutes = payload.break_minutes
        rec.status = "clocked_out"
        if payload.notes is not None:
            rec.notes = payload.notes
        await db.flush()
        return _to_attendance_response(rec)


async def list_tasks(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> list[TaskResponse]:
    if branch_id is not None:
        _ensure_branch_scope(principal, branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(WorkforceTask).order_by(WorkforceTask.created_at.desc())
        if branch_id is not None:
            stmt = stmt.where(WorkforceTask.branch_id == branch_id)
        elif not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(WorkforceTask.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt.limit(100))).scalars().all()
        return [TaskResponse.model_validate(r) for r in rows]


async def create_task(payload: TaskCreateRequest, *, principal: AuthPrincipal) -> TaskResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        branch = (
            await db.execute(select(Branch).where(Branch.id == payload.branch_id))
        ).scalar_one_or_none()
        if branch is None:
            raise AppError(
                code="branch_not_found",
                title="Branch Not Found",
                detail="Branch not found.",
                status_code=404,
            )
        task = WorkforceTask(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            assigned_employee_id=payload.assigned_employee_id,
            title=payload.title.strip(),
            description=payload.description,
            category=payload.category,
            priority=payload.priority,
            due_at=payload.due_at,
            status="pending",
        )
        db.add(task)
        await db.flush()
        return TaskResponse.model_validate(task)


async def update_task(
    task_id: uuid.UUID, payload: TaskUpdateRequest, *, principal: AuthPrincipal
) -> TaskResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        task = (
            await db.execute(select(WorkforceTask).where(WorkforceTask.id == task_id))
        ).scalar_one_or_none()
        if task is None:
            raise AppError(
                code="task_not_found",
                title="Task Not Found",
                detail="Operational task not found.",
                status_code=404,
            )
        _ensure_branch_scope(principal, task.branch_id)
        for k, v in updates.items():
            setattr(task, k, v)
        if updates.get("status") == "completed":
            task.completed_at = datetime.now(UTC)
            task.completed_by_user_id = principal.user_id
        await db.flush()
        return TaskResponse.model_validate(task)


async def list_handovers(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> list[ShiftHandoverResponse]:
    if branch_id is not None:
        _ensure_branch_scope(principal, branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(ShiftHandover).order_by(
            ShiftHandover.handover_date.desc(), ShiftHandover.created_at.desc()
        )
        if branch_id is not None:
            stmt = stmt.where(ShiftHandover.branch_id == branch_id)
        elif not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(ShiftHandover.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt.limit(50))).scalars().all()
        return [ShiftHandoverResponse.model_validate(r) for r in rows]


async def create_handover(
    payload: ShiftHandoverCreateRequest, *, principal: AuthPrincipal
) -> ShiftHandoverResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        ho = ShiftHandover(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            outgoing_employee_id=payload.outgoing_employee_id,
            incoming_employee_id=payload.incoming_employee_id,
            handover_date=payload.handover_date,
            shift_label=payload.shift_label,
            summary=payload.summary.strip(),
            cash_drawer_note=payload.cash_drawer_note,
            stock_note=payload.stock_note,
            equipment_note=payload.equipment_note,
            created_by_user_id=principal.user_id,
        )
        db.add(ho)
        await db.flush()
        return ShiftHandoverResponse.model_validate(ho)


async def acknowledge_handover(
    handover_id: uuid.UUID, *, principal: AuthPrincipal
) -> ShiftHandoverResponse:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        ho = (
            await db.execute(select(ShiftHandover).where(ShiftHandover.id == handover_id))
        ).scalar_one_or_none()
        if ho is None:
            raise AppError(
                code="handover_not_found",
                title="Shift Handover Not Found",
                detail="Shift handover record not found.",
                status_code=404,
            )
        _ensure_branch_scope(principal, ho.branch_id)
        ho.acknowledged_at = datetime.now(UTC)
        ho.acknowledged_by_user_id = principal.user_id
        await db.flush()
        return ShiftHandoverResponse.model_validate(ho)


# ---------------------------------------------------------------------------
# Equipment Registry, Maintenance History, Attachments & Preventive Reminders
# ---------------------------------------------------------------------------


async def list_equipment(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> list[EquipmentResponse]:
    if branch_id is not None:
        _ensure_branch_scope(principal, branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(EquipmentAsset).order_by(
            EquipmentAsset.equipment_type.asc(), EquipmentAsset.name.asc()
        )
        if branch_id is not None:
            stmt = stmt.where(EquipmentAsset.branch_id == branch_id)
        elif not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(EquipmentAsset.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt)).scalars().all()
        return [_to_equipment_response(r) for r in rows]


async def create_equipment(
    payload: EquipmentCreateRequest, *, principal: AuthPrincipal
) -> EquipmentResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    code = payload.asset_code.upper()
    next_due = payload.next_maintenance_due
    if next_due is None and payload.maintenance_interval_days is not None:
        base_date = (
            payload.last_maintenance_date or payload.purchase_date or datetime.now(UTC).date()
        )
        next_due = base_date + timedelta(days=payload.maintenance_interval_days)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        branch = (
            await db.execute(select(Branch).where(Branch.id == payload.branch_id))
        ).scalar_one_or_none()
        if branch is None:
            raise AppError(
                code="branch_not_found",
                title="Branch Not Found",
                detail="Branch does not exist in your organization.",
                status_code=404,
            )
        dup = (
            await db.execute(select(EquipmentAsset).where(EquipmentAsset.asset_code == code))
        ).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                code="asset_code_exists",
                title="Duplicate Asset Code",
                detail=f"Equipment asset code '{code}' already exists.",
                status_code=409,
            )
        asset = EquipmentAsset(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            asset_code=code,
            name=payload.name.strip(),
            equipment_type=payload.equipment_type,
            brand=payload.brand,
            model=payload.model,
            serial_number=payload.serial_number,
            purchase_date=payload.purchase_date,
            warranty_expires_on=payload.warranty_expires_on,
            location_in_branch=payload.location_in_branch,
            maintenance_interval_days=payload.maintenance_interval_days,
            last_maintenance_date=payload.last_maintenance_date,
            next_maintenance_due=next_due,
            service_provider_name=payload.service_provider_name,
            service_provider_phone=payload.service_provider_phone,
            status="operational",
            notes=payload.notes,
        )
        db.add(asset)
        await db.flush()
        await record_audit_event(
            db,
            action="equipment.registered",
            resource_type="equipment",
            resource_id=str(asset.id),
            organization_id=principal.organization_id,
            branch_id=asset.branch_id,
            actor_user_id=principal.user_id,
            details={"asset_code": asset.asset_code, "type": asset.equipment_type},
        )
        return _to_equipment_response(asset)


async def update_equipment(
    equipment_id: uuid.UUID,
    payload: EquipmentUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> EquipmentResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        asset = (
            await db.execute(select(EquipmentAsset).where(EquipmentAsset.id == equipment_id))
        ).scalar_one_or_none()
        if asset is None:
            raise AppError(
                code="equipment_not_found",
                title="Equipment Not Found",
                detail="Equipment asset not found in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, asset.branch_id)
        for k, v in updates.items():
            setattr(asset, k, v)
        await db.flush()
        return _to_equipment_response(asset)


async def list_maintenance_records(
    equipment_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[MaintenanceRecordResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        asset = (
            await db.execute(select(EquipmentAsset).where(EquipmentAsset.id == equipment_id))
        ).scalar_one_or_none()
        if asset is None:
            raise AppError(
                code="equipment_not_found",
                title="Equipment Not Found",
                detail="Equipment asset not found.",
                status_code=404,
            )
        _ensure_branch_scope(principal, asset.branch_id)
        rows = (
            (
                await db.execute(
                    select(MaintenanceRecord)
                    .where(MaintenanceRecord.equipment_id == asset.id)
                    .order_by(MaintenanceRecord.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [MaintenanceRecordResponse.model_validate(r) for r in rows]


async def create_maintenance_record(
    equipment_id: uuid.UUID,
    payload: MaintenanceRecordCreateRequest,
    *,
    principal: AuthPrincipal,
) -> MaintenanceRecordResponse:
    assert principal.organization_id is not None
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        asset = (
            await db.execute(
                select(EquipmentAsset).where(EquipmentAsset.id == equipment_id).with_for_update()
            )
        ).scalar_one_or_none()
        if asset is None:
            raise AppError(
                code="equipment_not_found",
                title="Equipment Not Found",
                detail="Equipment asset not found.",
                status_code=404,
            )
        _ensure_branch_scope(principal, asset.branch_id)

        completed_at = now if payload.status in ("resolved", "closed") else None
        rec = MaintenanceRecord(
            organization_id=principal.organization_id,
            branch_id=asset.branch_id,
            equipment_id=asset.id,
            record_type=payload.record_type,
            severity=payload.severity,
            status=payload.status,
            title=payload.title.strip(),
            description=payload.description,
            performed_by=payload.performed_by,
            cost_amount=_q2(payload.cost_amount),
            currency=payload.currency.upper(),
            scheduled_for=payload.scheduled_for,
            completed_at=completed_at,
            recorded_by_user_id=principal.user_id,
        )
        db.add(rec)

        if (
            payload.record_type == "incident"
            and payload.severity in ("high", "critical")
            and payload.status in ("open", "in_progress")
        ):
            asset.status = "under_repair"
        if payload.record_type == "preventive" and completed_at is not None:
            done_date = now.date()
            asset.last_maintenance_date = done_date
            if asset.maintenance_interval_days:
                asset.next_maintenance_due = done_date + timedelta(
                    days=asset.maintenance_interval_days
                )
            if asset.status == "maintenance_due":
                asset.status = "operational"

        await db.flush()
        await record_audit_event(
            db,
            action=f"equipment.maintenance_{payload.record_type}",
            resource_type="equipment",
            resource_id=str(asset.id),
            organization_id=principal.organization_id,
            branch_id=asset.branch_id,
            actor_user_id=principal.user_id,
            details={"record_id": str(rec.id), "status": rec.status, "severity": rec.severity},
        )
        return MaintenanceRecordResponse.model_validate(rec)


async def update_maintenance_record(
    record_id: uuid.UUID,
    payload: MaintenanceRecordUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> MaintenanceRecordResponse:
    updates = payload.model_dump(exclude_unset=True)
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rec = (
            await db.execute(
                select(MaintenanceRecord).where(MaintenanceRecord.id == record_id).with_for_update()
            )
        ).scalar_one_or_none()
        if rec is None:
            raise AppError(
                code="maintenance_record_not_found",
                title="Maintenance Record Not Found",
                detail="Maintenance record not found.",
                status_code=404,
            )
        _ensure_branch_scope(principal, rec.branch_id)
        for k, v in updates.items():
            if k == "cost_amount" and v is not None:
                v = _q2(Decimal(str(v)))
            setattr(rec, k, v)

        if updates.get("status") in ("resolved", "closed") and rec.completed_at is None:
            rec.completed_at = now
            asset = (
                await db.execute(
                    select(EquipmentAsset)
                    .where(EquipmentAsset.id == rec.equipment_id)
                    .with_for_update()
                )
            ).scalar_one()
            if rec.record_type == "preventive":
                done_date = now.date()
                asset.last_maintenance_date = done_date
                if asset.maintenance_interval_days:
                    asset.next_maintenance_due = done_date + timedelta(
                        days=asset.maintenance_interval_days
                    )
            if asset.status in ("maintenance_due", "under_repair"):
                asset.status = "operational"

        await db.flush()
        return MaintenanceRecordResponse.model_validate(rec)


async def upload_maintenance_attachment(
    record_id: uuid.UUID,
    *,
    data: bytes,
    filename: str | None,
    principal: AuthPrincipal,
) -> MaintenanceRecordResponse:
    assert principal.organization_id is not None
    validated = validate_invoice_document(
        data, organization_id=principal.organization_id, original_filename=filename
    )
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rec = (
            await db.execute(select(MaintenanceRecord).where(MaintenanceRecord.id == record_id))
        ).scalar_one_or_none()
        if rec is None:
            raise AppError(
                code="maintenance_record_not_found",
                title="Maintenance Record Not Found",
                detail="Maintenance record not found.",
                status_code=404,
            )
        _ensure_branch_scope(principal, rec.branch_id)
        write_private_object(validated.storage_key, data)
        fm = FileMetadata(
            organization_id=principal.organization_id,
            uploaded_by_user_id=principal.user_id,
            category="maintenance_attachment",
            storage_key=validated.storage_key,
            original_filename_sanitized=validated.sanitized_filename,
            content_type=validated.content_type,
            size_bytes=validated.size_bytes,
            sha256_checksum=validated.sha256_checksum,
        )
        db.add(fm)
        await db.flush()
        rec.attachment_file_id = fm.id
        await db.flush()
        return MaintenanceRecordResponse.model_validate(rec)


async def download_maintenance_attachment(
    record_id: uuid.UUID, *, principal: AuthPrincipal
) -> tuple[bytes, str, str]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rec = (
            await db.execute(select(MaintenanceRecord).where(MaintenanceRecord.id == record_id))
        ).scalar_one_or_none()
        if rec is None or rec.attachment_file_id is None:
            raise AppError(
                code="maintenance_file_not_found",
                title="Attachment Not Found",
                detail="No attachment found for this maintenance record.",
                status_code=404,
            )
        _ensure_branch_scope(principal, rec.branch_id)
        fm = (
            await db.execute(select(FileMetadata).where(FileMetadata.id == rec.attachment_file_id))
        ).scalar_one_or_none()
        if fm is None:
            raise AppError(
                code="maintenance_file_not_found",
                title="Attachment Not Found",
                detail="Attachment metadata is missing.",
                status_code=404,
            )
        content = read_private_object(fm.storage_key)
        if content is None:
            raise AppError(
                code="maintenance_file_missing",
                title="Attachment Unavailable",
                detail="Stored maintenance attachment could not be read.",
                status_code=404,
            )
        return content, fm.content_type, fm.original_filename_sanitized


async def get_equipment_reminders(principal: AuthPrincipal) -> EquipmentRemindersResponse:
    """Surface preventive reminders, warranty expiry, open incidents & recurring patterns."""
    now = datetime.now(UTC)
    today = now.date()
    incident_cutoff = now - timedelta(days=RECURRING_INCIDENT_WINDOW_DAYS)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        asset_stmt = select(EquipmentAsset).where(EquipmentAsset.status != "retired")
        rec_stmt = select(MaintenanceRecord).where(MaintenanceRecord.created_at >= incident_cutoff)
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return EquipmentRemindersResponse(
                    overdue_count=0,
                    due_soon_count=0,
                    open_incidents_count=0,
                    recurring_pattern_count=0,
                    reminders=[],
                )
            asset_stmt = asset_stmt.where(
                EquipmentAsset.branch_id.in_(principal.allowed_branch_ids)
            )
            rec_stmt = rec_stmt.where(MaintenanceRecord.branch_id.in_(principal.allowed_branch_ids))

        assets = (await db.execute(asset_stmt)).scalars().all()
        recent_records = (await db.execute(rec_stmt)).scalars().all()

        incidents_by_asset: dict[uuid.UUID, int] = {}
        open_incidents_by_asset: dict[uuid.UUID, list[MaintenanceRecord]] = {}
        for r in recent_records:
            if r.record_type in ("incident", "repair"):
                incidents_by_asset[r.equipment_id] = incidents_by_asset.get(r.equipment_id, 0) + 1
            if r.record_type == "incident" and r.status in ("open", "in_progress"):
                open_incidents_by_asset.setdefault(r.equipment_id, []).append(r)

        reminders: list[EquipmentReminderItem] = []
        overdue = 0
        due_soon = 0
        open_inc_total = 0
        recurring_count = 0

        for a in assets:
            if a.next_maintenance_due is not None:
                if a.next_maintenance_due < today:
                    overdue += 1
                    reminders.append(
                        EquipmentReminderItem(
                            reminder_type="maintenance_overdue",
                            severity="critical",
                            equipment_id=a.id,
                            branch_id=a.branch_id,
                            asset_code=a.asset_code,
                            equipment_name=a.name,
                            detail=(
                                f"Preventive maintenance was due on "
                                f"{a.next_maintenance_due.isoformat()}."
                            ),
                            due_date=a.next_maintenance_due,
                        )
                    )
                elif a.next_maintenance_due <= today + timedelta(days=MAINTENANCE_DUE_SOON_DAYS):
                    due_soon += 1
                    reminders.append(
                        EquipmentReminderItem(
                            reminder_type="maintenance_due_soon",
                            severity="warning",
                            equipment_id=a.id,
                            branch_id=a.branch_id,
                            asset_code=a.asset_code,
                            equipment_name=a.name,
                            detail=(
                                f"Preventive maintenance scheduled by "
                                f"{a.next_maintenance_due.isoformat()}."
                            ),
                            due_date=a.next_maintenance_due,
                        )
                    )

            if (
                a.warranty_expires_on is not None
                and today <= a.warranty_expires_on <= today + timedelta(days=WARRANTY_EXPIRING_DAYS)
            ):
                reminders.append(
                    EquipmentReminderItem(
                        reminder_type="warranty_expiring",
                        severity="info",
                        equipment_id=a.id,
                        branch_id=a.branch_id,
                        asset_code=a.asset_code,
                        equipment_name=a.name,
                        detail=f"Warranty expires on {a.warranty_expires_on.isoformat()}.",
                        due_date=a.warranty_expires_on,
                    )
                )

            for inc in open_incidents_by_asset.get(a.id, []):
                open_inc_total += 1
                reminders.append(
                    EquipmentReminderItem(
                        reminder_type="open_incident",
                        severity="critical" if inc.severity in ("high", "critical") else "warning",
                        equipment_id=a.id,
                        branch_id=a.branch_id,
                        asset_code=a.asset_code,
                        equipment_name=a.name,
                        detail=f"Open incident ({inc.severity}): {inc.title}",
                    )
                )

            inc_cnt = incidents_by_asset.get(a.id, 0)
            if inc_cnt >= RECURRING_INCIDENT_THRESHOLD:
                recurring_count += 1
                reminders.append(
                    EquipmentReminderItem(
                        reminder_type="recurring_incidents",
                        severity="warning",
                        equipment_id=a.id,
                        branch_id=a.branch_id,
                        asset_code=a.asset_code,
                        equipment_name=a.name,
                        detail=(
                            f"Recurring maintenance pattern observed ({inc_cnt} incidents/repairs "
                            f"in the last {RECURRING_INCIDENT_WINDOW_DAYS} days); "
                            "preventive technician inspection recommended."
                        ),
                    )
                )

        return EquipmentRemindersResponse(
            overdue_count=overdue,
            due_soon_count=due_soon,
            open_incidents_count=open_inc_total,
            recurring_pattern_count=recurring_count,
            reminders=reminders,
        )


async def delete_equipment(
    equipment_id: uuid.UUID, *, principal: AuthPrincipal
) -> dict[str, str]:
    """Delete an equipment asset, or mark it retired if maintenance history exists."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        asset = (
            await db.execute(select(EquipmentAsset).where(EquipmentAsset.id == equipment_id))
        ).scalar_one_or_none()
        if asset is None:
            raise AppError(
                code="equipment_not_found",
                title="Equipment Not Found",
                detail="Cet équipement n'existe pas dans votre établissement.",
                status_code=404,
            )
        _ensure_branch_scope(principal, asset.branch_id)
        name = asset.name
        has_logs = (
            await db.execute(
                select(MaintenanceRecord.id)
                .where(MaintenanceRecord.equipment_id == equipment_id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if has_logs is not None:
            asset.status = "retired"
            status_val = "archived"
            msg = f"Équipement « {name} » retiré du service (historique maintenance conservé)."
        else:
            await db.delete(asset)
            status_val = "deleted"
            msg = f"Équipement « {name} » supprimé."
        await record_audit_event(
            db,
            action=f"equipment.{status_val}",
            resource_type="equipment_asset",
            resource_id=str(equipment_id),
            organization_id=principal.organization_id,
            branch_id=asset.branch_id,
            actor_user_id=principal.user_id,
            details={"name": name, "asset_code": asset.asset_code},
        )
        await db.flush()
        return {
            "status": status_val,
            "resource_type": "equipment_asset",
            "resource_id": str(equipment_id),
            "message": msg,
        }


def _equipment_checklist(equipment_type: str) -> list[str]:
    if equipment_type == "espresso_machine":
        return [
            "Vérifier la pression chaudière (9 bars) et les joints de groupes",
            "Contrôler la cartouche filtrante / adoucisseur d'eau anti-calcaire",
            "Effectuer un backflush complet et vérifier les buses vapeur",
        ]
    if equipment_type == "grinder":
        return [
            "Nettoyer les meules et vérifier l'usure / calibration de mouture",
            "Contrôler le refroidissement moteur et le débit de dose",
        ]
    if equipment_type in ("refrigerator", "freezer"):
        return [
            "Vérifier la sonde de température (chaîne du froid) et les joints de porte",
            "Dépoussiérer le condenseur arrière pour éviter toute surchauffe",
        ]
    return [
        "Effectuer un contrôle préventif complet et relever les codes erreur",
        "Consigner l'intervention et la facture dans le carnet matériel",
    ]


async def dispatch_equipment_alert(
    equipment_id: uuid.UUID, *, principal: AuthPrincipal
) -> EquipmentAlertResponse:
    """Create a structured technical alert + WhatsApp technician message for an equipment asset."""
    assert principal.organization_id is not None
    today = datetime.now(UTC).date()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        asset = (
            await db.execute(select(EquipmentAsset).where(EquipmentAsset.id == equipment_id))
        ).scalar_one_or_none()
        if asset is None:
            raise AppError(
                code="equipment_not_found",
                title="Equipment Not Found",
                detail="Cet équipement n'existe pas dans votre établissement.",
                status_code=404,
            )
        _ensure_branch_scope(principal, asset.branch_id)
        recent = list(
            (
                await db.execute(
                    select(MaintenanceRecord)
                    .where(MaintenanceRecord.equipment_id == equipment_id)
                    .order_by(MaintenanceRecord.created_at.desc())
                    .limit(5)
                )
            )
            .scalars()
            .all()
        )
        open_inc = [
            r for r in recent if r.record_type == "incident" and r.status in ("open", "in_progress")
        ]
        due_note = ""
        if asset.next_maintenance_due is not None:
            delta = (asset.next_maintenance_due - today).days
            if delta < 0:
                due_note = f" Entretien préventif en retard de {abs(delta)} jour(s)."
            elif delta <= 14:
                due_note = f" Entretien préventif prévu dans {delta} jour(s)."
        inc_note = (
            f" Incident ouvert : « {open_inc[0].title} » ({open_inc[0].severity})."
            if open_inc
            else ""
        )
        brand_part = f" ({asset.brand})" if asset.brand else ""
        provider_part = (
            f" — Prestataire : {asset.service_provider_name}"
            if asset.service_provider_name
            else ""
        )
        msg = (
            f"Alerte matériel CAFFÉA : {asset.name}{brand_part} [{asset.asset_code}]"
            f"{due_note}{inc_note}{provider_part}. Merci de planifier une intervention."
        )
        tg_url = build_telegram_url(message=msg, phone=asset.service_provider_phone)
        tg_api_sent = False
        settings = get_settings()
        if is_bot_push_configured(settings):
            org_row = (
                await db.execute(
                    select(Organization).where(Organization.id == principal.organization_id)
                )
            ).scalar_one_or_none()
            org_prefs = (
                org_row.business_preferences
                if org_row and isinstance(org_row.business_preferences, dict)
                else {}
            )
            for cid in await resolve_owner_telegram_chat_ids(
                db, organization_id=principal.organization_id, org_prefs=org_prefs
            ):
                if await send_telegram_text(settings, cid, msg):
                    tg_api_sent = True

        await create_notification_row(
            db,
            organization_id=principal.organization_id,
            recipient_user_id=principal.user_id,
            branch_id=asset.branch_id,
            category="equipment",
            severity="warning" if (open_inc or due_note) else "info",
            channel="in_app",
            title=f"Suivi matériel — {asset.name}",
            body=msg,
            is_confidential=False,
            resource_route="/equipment",
        )
        await record_audit_event(
            db,
            action="equipment.alert_dispatched",
            resource_type="equipment_asset",
            resource_id=str(asset.id),
            organization_id=principal.organization_id,
            branch_id=asset.branch_id,
            actor_user_id=principal.user_id,
            details={
                "asset_code": asset.asset_code,
                "telegram_ready": bool(tg_url),
                "telegram_api_sent": tg_api_sent,
            },
        )
        await db.flush()
        return EquipmentAlertResponse(
            status="dispatched",
            equipment_id=asset.id,
            equipment_name=asset.name,
            alert_message_fr=msg,
            recommended_steps_fr=_equipment_checklist(asset.equipment_type),
            telegram_url=tg_url,
            telegram_api_sent=tg_api_sent,
            whatsapp_url=None,
            provider_name=asset.service_provider_name,
            provider_phone=asset.service_provider_phone,
        )
