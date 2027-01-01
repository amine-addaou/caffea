"""Phase 6 API routes: Workforce scheduling, attendance, tasks, handovers & equipment."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status

from app.api.dependencies import AuthPrincipal, require_permission
from app.schemas.phase6 import (
    AttendanceClockInRequest,
    AttendanceClockOutRequest,
    AttendanceResponse,
    EquipmentAlertResponse,
    EquipmentCreateRequest,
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
from app.services import workforce_equipment_service as svc

router = APIRouter(tags=["workforce_and_equipment"])


# ---------------------------------------------------------------------------
# Workforce Scheduling, Attendance, Operational Tasks & Shift Handover
# ---------------------------------------------------------------------------


@router.get("/workforce/shifts", response_model=list[ShiftResponse])
async def list_shifts(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> list[ShiftResponse]:
    return await svc.list_shifts(principal, branch_id=branch_id)


@router.post(
    "/workforce/shifts",
    response_model=ShiftResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_shift(
    payload: ShiftCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> ShiftResponse:
    return await svc.create_shift(payload, principal=principal)


@router.patch("/workforce/shifts/{shift_id}", response_model=ShiftResponse)
async def update_shift(
    shift_id: uuid.UUID,
    payload: ShiftUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> ShiftResponse:
    return await svc.update_shift(shift_id, payload, principal=principal)


@router.get("/workforce/attendance", response_model=list[AttendanceResponse])
async def list_attendance(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> list[AttendanceResponse]:
    return await svc.list_attendance(principal, branch_id=branch_id)


@router.post(
    "/workforce/attendance/clock-in",
    response_model=AttendanceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def clock_in_attendance(
    payload: AttendanceClockInRequest,
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> AttendanceResponse:
    return await svc.clock_in_attendance(payload, principal=principal)


@router.post(
    "/workforce/attendance/{attendance_id}/clock-out",
    response_model=AttendanceResponse,
)
async def clock_out_attendance(
    attendance_id: uuid.UUID,
    payload: AttendanceClockOutRequest,
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> AttendanceResponse:
    return await svc.clock_out_attendance(attendance_id, payload, principal=principal)


@router.get("/workforce/tasks", response_model=list[TaskResponse])
async def list_tasks(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> list[TaskResponse]:
    return await svc.list_tasks(principal, branch_id=branch_id)


@router.post(
    "/workforce/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_task(
    payload: TaskCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> TaskResponse:
    return await svc.create_task(payload, principal=principal)


@router.patch("/workforce/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> TaskResponse:
    return await svc.update_task(task_id, payload, principal=principal)


@router.get("/workforce/handovers", response_model=list[ShiftHandoverResponse])
async def list_handovers(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> list[ShiftHandoverResponse]:
    return await svc.list_handovers(principal, branch_id=branch_id)


@router.post(
    "/workforce/handovers",
    response_model=ShiftHandoverResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_handover(
    payload: ShiftHandoverCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> ShiftHandoverResponse:
    return await svc.create_handover(payload, principal=principal)


@router.post(
    "/workforce/handovers/{handover_id}/acknowledge",
    response_model=ShiftHandoverResponse,
)
async def acknowledge_handover(
    handover_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("workforce.manage")),
) -> ShiftHandoverResponse:
    return await svc.acknowledge_handover(handover_id, principal=principal)


# ---------------------------------------------------------------------------
# Equipment Registry, Maintenance History, Attachments & Preventive Reminders
# ---------------------------------------------------------------------------


@router.get("/equipment", response_model=list[EquipmentResponse])
async def list_equipment(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> list[EquipmentResponse]:
    return await svc.list_equipment(principal, branch_id=branch_id)


@router.get("/equipment/reminders", response_model=EquipmentRemindersResponse)
async def get_equipment_reminders(
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> EquipmentRemindersResponse:
    return await svc.get_equipment_reminders(principal)


@router.post(
    "/equipment",
    response_model=EquipmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_equipment(
    payload: EquipmentCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> EquipmentResponse:
    return await svc.create_equipment(payload, principal=principal)


@router.patch("/equipment/{equipment_id}", response_model=EquipmentResponse)
async def update_equipment(
    equipment_id: uuid.UUID,
    payload: EquipmentUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> EquipmentResponse:
    return await svc.update_equipment(equipment_id, payload, principal=principal)


@router.delete("/equipment/{equipment_id}")
async def delete_equipment(
    equipment_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> dict[str, str]:
    return await svc.delete_equipment(equipment_id, principal=principal)


@router.post("/equipment/{equipment_id}/alert", response_model=EquipmentAlertResponse)
async def dispatch_equipment_alert(
    equipment_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> EquipmentAlertResponse:
    return await svc.dispatch_equipment_alert(equipment_id, principal=principal)


@router.get(
    "/equipment/{equipment_id}/maintenance",
    response_model=list[MaintenanceRecordResponse],
)
async def list_maintenance_records(
    equipment_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> list[MaintenanceRecordResponse]:
    return await svc.list_maintenance_records(equipment_id, principal=principal)


@router.post(
    "/equipment/{equipment_id}/maintenance",
    response_model=MaintenanceRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_maintenance_record(
    equipment_id: uuid.UUID,
    payload: MaintenanceRecordCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> MaintenanceRecordResponse:
    return await svc.create_maintenance_record(equipment_id, payload, principal=principal)


@router.patch(
    "/equipment/maintenance/{record_id}",
    response_model=MaintenanceRecordResponse,
)
async def update_maintenance_record(
    record_id: uuid.UUID,
    payload: MaintenanceRecordUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> MaintenanceRecordResponse:
    return await svc.update_maintenance_record(record_id, payload, principal=principal)


@router.post(
    "/equipment/maintenance/{record_id}/attachment",
    response_model=MaintenanceRecordResponse,
)
async def upload_maintenance_attachment(
    record_id: uuid.UUID,
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> MaintenanceRecordResponse:
    data = await file.read()
    return await svc.upload_maintenance_attachment(
        record_id, data=data, filename=file.filename, principal=principal
    )


@router.get("/equipment/maintenance/{record_id}/attachment")
async def download_maintenance_attachment(
    record_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("equipment.manage")),
) -> Response:
    content, content_type, filename = await svc.download_maintenance_attachment(
        record_id, principal=principal
    )
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )
