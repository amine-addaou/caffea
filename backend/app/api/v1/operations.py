"""Cafe operations routes: products, CSV import, tables, QR codes, orders, bookings, public menu."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile, status

from app.api.dependencies import (
    AuthPrincipal,
    extract_client_meta,
    get_rate_limiter,
    require_permission,
)
from app.core.errors import AppError
from app.schemas.phase4 import (
    AiMenuImportApplyRequest,
    AiMenuImportApplyResponse,
    AiMenuImportExtractResponse,
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
    CsvProductImportResponse,
    DeleteResourceResponse,
    OrderResponse,
    OrderStatusUpdateRequest,
    PosConnectorConfigureRequest,
    PosConnectorStatusResponse,
    PosCsvImportResponse,
    PosTicketIngestRequest,
    PosTicketIngestResponse,
    PosWebhookIgnoredResponse,
    ProductCreateRequest,
    ProductResponse,
    ProductUpdateRequest,
    PublicLoyaltyLookupRequest,
    PublicLoyaltyLookupResponse,
    PublicMenuResponse,
    PublicOrderCreatedResponse,
    PublicOrderCreateRequest,
    PublicOrderTrackingResponse,
    PublicReservationConfirmedResponse,
    PublicReservationCreateRequest,
    QRCodeBatchCreateRequest,
    QRCodeBatchCreateResponse,
    QRCodeCreateRequest,
    QRCodeResponse,
    QRCodeUpdateRequest,
    ReservationCreateRequest,
    ReservationLateAlertResponse,
    ReservationResponse,
    ReservationUpdateRequest,
    StaffOrderCreateRequest,
    TableCreateRequest,
    TableResponse,
    TableUpdateRequest,
)
from app.services import menu_ai_import_service, operations_service

router = APIRouter(tags=["cafe_operations"])


# --- Categories & Products ---


@router.get("/categories", response_model=list[CategoryResponse])
async def list_categories(
    principal: AuthPrincipal = Depends(require_permission("products.read")),
) -> list[CategoryResponse]:
    return await operations_service.list_categories(principal)


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> CategoryResponse:
    return await operations_service.create_category(payload, principal=principal)


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: uuid.UUID,
    payload: CategoryUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> CategoryResponse:
    return await operations_service.update_category(category_id, payload, principal=principal)


@router.delete("/categories/{category_id}", response_model=DeleteResourceResponse)
async def delete_category(
    category_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> DeleteResourceResponse:
    return await operations_service.delete_category(category_id, principal=principal)


@router.get("/products", response_model=list[ProductResponse])
async def list_products(
    principal: AuthPrincipal = Depends(require_permission("products.read")),
) -> list[ProductResponse]:
    return await operations_service.list_products(principal)


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> ProductResponse:
    return await operations_service.create_product(payload, principal=principal)


@router.patch("/products/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> ProductResponse:
    return await operations_service.update_product(product_id, payload, principal=principal)


@router.delete("/products/{product_id}", response_model=DeleteResourceResponse)
async def delete_product(
    product_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> DeleteResourceResponse:
    return await operations_service.delete_product(product_id, principal=principal)


@router.post("/operations/menu/ai-import", response_model=AiMenuImportExtractResponse)
async def ai_import_menu_document(
    file: UploadFile | None = File(default=None),
    raw_text: str | None = Form(default=None),
    auto_apply: bool = Form(default=False),
    overwrite_existing: bool = Form(default=True),
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> AiMenuImportExtractResponse:
    file_bytes = await file.read() if file is not None else None
    return await menu_ai_import_service.import_menu_with_ai(
        data=file_bytes,
        filename=file.filename if file is not None else None,
        content_type=file.content_type if file is not None else None,
        raw_text=raw_text,
        auto_apply=auto_apply,
        overwrite_existing=overwrite_existing,
        principal=principal,
    )


@router.post("/operations/menu/ai-import/apply", response_model=AiMenuImportApplyResponse)
async def apply_ai_menu_import(
    payload: AiMenuImportApplyRequest,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> AiMenuImportApplyResponse:
    return await menu_ai_import_service.apply_ai_menu_import(payload, principal=principal)


@router.post("/products/import-csv", response_model=CsvProductImportResponse)
async def import_products_csv(
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> CsvProductImportResponse:
    data = await file.read()
    if len(data) > 2 * 1024 * 1024:
        raise AppError(
            code="file_too_large",
            title="CSV File Too Large",
            detail="CSV upload must not exceed 2 MB.",
            status_code=413,
        )
    return await operations_service.import_products_csv(data, principal=principal)


# --- Tables & QR Codes ---


@router.get("/tables", response_model=list[TableResponse])
async def list_tables(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("tables.manage")),
) -> list[TableResponse]:
    return await operations_service.list_tables(principal, branch_id=branch_id)


@router.post("/tables", response_model=TableResponse, status_code=status.HTTP_201_CREATED)
async def create_table(
    payload: TableCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("tables.manage")),
) -> TableResponse:
    return await operations_service.create_table(payload, principal=principal)


@router.patch("/tables/{table_id}", response_model=TableResponse)
async def update_table(
    table_id: uuid.UUID,
    payload: TableUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("tables.manage")),
) -> TableResponse:
    return await operations_service.update_table(table_id, payload, principal=principal)


@router.delete("/tables/{table_id}", response_model=DeleteResourceResponse)
async def delete_table(
    table_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("tables.manage")),
) -> DeleteResourceResponse:
    return await operations_service.delete_table(table_id, principal=principal)


@router.get("/qr-codes", response_model=list[QRCodeResponse])
async def list_qr_codes(
    principal: AuthPrincipal = Depends(require_permission("menus.manage")),
) -> list[QRCodeResponse]:
    return await operations_service.list_qr_codes(principal)


@router.post("/qr-codes", response_model=QRCodeResponse, status_code=status.HTTP_201_CREATED)
async def create_qr_code(
    payload: QRCodeCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("menus.manage")),
) -> QRCodeResponse:
    return await operations_service.create_qr_code(payload, principal=principal)


@router.post(
    "/qr-codes/batch-generate",
    response_model=QRCodeBatchCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def batch_generate_qr_codes(
    payload: QRCodeBatchCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("menus.manage")),
) -> QRCodeBatchCreateResponse:
    return await operations_service.batch_generate_qr_codes(payload, principal=principal)


@router.patch("/qr-codes/{qr_id}", response_model=QRCodeResponse)
async def update_qr_code(
    qr_id: uuid.UUID,
    payload: QRCodeUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("menus.manage")),
) -> QRCodeResponse:
    return await operations_service.update_qr_code(qr_id, payload, principal=principal)


@router.delete("/qr-codes/{qr_id}", response_model=DeleteResourceResponse)
async def delete_qr_code(
    qr_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("menus.manage")),
) -> DeleteResourceResponse:
    return await operations_service.delete_qr_code(qr_id, principal=principal)


# --- Staff Orders ---


@router.get("/orders", response_model=list[OrderResponse])
async def list_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    principal: AuthPrincipal = Depends(require_permission("orders.read")),
) -> list[OrderResponse]:
    return await operations_service.list_orders(principal, status_filter=status_filter, limit=limit)


@router.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_staff_order(
    payload: StaffOrderCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("orders.create")),
) -> OrderResponse:
    return await operations_service.create_staff_order(payload, principal=principal)


@router.patch("/orders/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: uuid.UUID,
    payload: OrderStatusUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("orders.update")),
) -> OrderResponse:
    return await operations_service.update_order_status(order_id, payload, principal=principal)


# --- Reservations & Waitlist ---


@router.get("/reservations", response_model=list[ReservationResponse])
async def list_reservations(
    waitlist_only: bool = Query(default=False),
    principal: AuthPrincipal = Depends(require_permission("reservations.manage")),
) -> list[ReservationResponse]:
    return await operations_service.list_reservations(principal, waitlist_only=waitlist_only)


@router.post(
    "/reservations", response_model=ReservationResponse, status_code=status.HTTP_201_CREATED
)
async def create_reservation(
    payload: ReservationCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("reservations.manage")),
) -> ReservationResponse:
    return await operations_service.create_reservation(payload, principal=principal)


@router.patch("/reservations/{reservation_id}", response_model=ReservationResponse)
async def update_reservation(
    reservation_id: uuid.UUID,
    payload: ReservationUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("reservations.manage")),
) -> ReservationResponse:
    return await operations_service.update_reservation(reservation_id, payload, principal=principal)


@router.delete("/reservations/{reservation_id}", response_model=DeleteResourceResponse)
async def delete_reservation(
    reservation_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("reservations.manage")),
) -> DeleteResourceResponse:
    return await operations_service.delete_reservation(reservation_id, principal=principal)


@router.post(
    "/reservations/{reservation_id}/alert-late",
    response_model=ReservationLateAlertResponse,
)
async def alert_late_reservation(
    reservation_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("reservations.manage")),
) -> ReservationLateAlertResponse:
    return await operations_service.alert_late_reservation(reservation_id, principal=principal)


# --- Public Customer Digital Menu, QR Ordering & Reservations ---


@router.get("/public/menu/{org_slug}", response_model=PublicMenuResponse)
async def get_public_menu(
    org_slug: str,
    qr_code: str | None = Query(default=None),
    table: str | None = Query(default=None),
) -> PublicMenuResponse:
    return await operations_service.get_public_menu(org_slug, qr_code=qr_code, table=table)


@router.post(
    "/public/menu/{org_slug}/loyalty-lookup",
    response_model=PublicLoyaltyLookupResponse,
)
async def lookup_public_loyalty(
    org_slug: str,
    payload: PublicLoyaltyLookupRequest,
    request: Request,
) -> PublicLoyaltyLookupResponse:
    ip, _ = extract_client_meta(request)
    allowed, _ = await get_rate_limiter().check_and_increment(
        key=f"loyalty_lookup:{ip or 'unknown'}:{org_slug.lower()}",
        limit=15,
        window_seconds=300,
    )
    if not allowed:
        raise AppError(
            code="rate_limit_exceeded",
            title="Too Many Loyalty Lookups",
            detail="Please wait a moment before checking loyalty again.",
            status_code=429,
        )
    return await operations_service.lookup_public_loyalty(org_slug, payload)


@router.post(
    "/public/orders",
    response_model=PublicOrderCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def place_public_qr_order(
    payload: PublicOrderCreateRequest,
    request: Request,
) -> PublicOrderCreatedResponse:
    ip, ua = extract_client_meta(request)
    rate_suffix = (payload.qr_code or payload.org_slug or "menu")[:12]
    allowed, _ = await get_rate_limiter().check_and_increment(
        key=f"qr_order:{ip or 'unknown'}:{rate_suffix}",
        limit=15,
        window_seconds=300,
    )
    if not allowed:
        raise AppError(
            code="rate_limit_exceeded",
            title="Too Many Orders",
            detail="Order rate limit reached. Please wait a moment before ordering again.",
            status_code=429,
        )
    return await operations_service.place_public_qr_order(payload, ip_address=ip, user_agent=ua)


@router.get("/public/orders/{tracking_token}", response_model=PublicOrderTrackingResponse)
async def track_public_order(tracking_token: str) -> PublicOrderTrackingResponse:
    return await operations_service.track_public_order(tracking_token)


@router.post(
    "/public/reservations/{org_slug}",
    response_model=PublicReservationConfirmedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_public_reservation(
    org_slug: str,
    payload: PublicReservationCreateRequest,
    request: Request,
) -> PublicReservationConfirmedResponse:
    ip, _ = extract_client_meta(request)
    allowed, _ = await get_rate_limiter().check_and_increment(
        key=f"pub_res:{ip or 'unknown'}:{org_slug.lower()}",
        limit=10,
        window_seconds=300,
    )
    if not allowed:
        raise AppError(
            code="rate_limit_exceeded",
            title="Too Many Reservation Requests",
            detail="Please wait before submitting another reservation.",
            status_code=429,
        )
    return await operations_service.create_public_reservation(org_slug, payload)


# --- Universal POS Connector (Webhook + CSV/Excel Z-Caisse + Live Sync) ---


@router.get("/operations/pos-connector", response_model=PosConnectorStatusResponse)
async def get_pos_connector_status(
    principal: AuthPrincipal = Depends(require_permission("branches.manage")),
) -> PosConnectorStatusResponse:
    return await operations_service.get_pos_connector_status(principal)


@router.post("/operations/pos-connector/configure", response_model=PosConnectorStatusResponse)
async def configure_pos_connector(
    payload: PosConnectorConfigureRequest,
    principal: AuthPrincipal = Depends(require_permission("branches.manage")),
) -> PosConnectorStatusResponse:
    return await operations_service.configure_pos_connector(payload, principal=principal)


@router.post(
    "/operations/pos-connector/test-ticket",
    response_model=PosTicketIngestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_pos_ticket_authenticated(
    payload: PosTicketIngestRequest,
    principal: AuthPrincipal = Depends(require_permission("branches.manage")),
) -> PosTicketIngestResponse:
    return await operations_service.ingest_pos_ticket_authenticated(payload, principal=principal)


@router.post(
    "/operations/pos-connector/import-csv",
    response_model=PosCsvImportResponse,
)
async def import_pos_orders_csv(
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(require_permission("branches.manage")),
) -> PosCsvImportResponse:
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise AppError(
            code="file_too_large",
            title="POS Export File Too Large",
            detail="Le fichier d'export caisse (CSV/Excel) ne doit pas dépasser 5 Mo.",
            status_code=413,
        )
    return await operations_service.import_pos_orders_csv(
        data, filename=file.filename, principal=principal
    )


@router.post(
    "/operations/pos-connector/webhook/{org_slug}",
    response_model=PosTicketIngestResponse | PosWebhookIgnoredResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_pos_webhook_ticket(
    org_slug: str,
    raw_payload: dict[str, Any],
    secret: str | None = Query(default=None),
    x_pos_webhook_secret: str | None = Header(default=None, alias="X-POS-Webhook-Secret"),
) -> PosTicketIngestResponse | PosWebhookIgnoredResponse:
    return await operations_service.ingest_pos_webhook_raw(
        org_slug,
        raw_payload,
        raw_webhook_secret=x_pos_webhook_secret or secret,
    )
