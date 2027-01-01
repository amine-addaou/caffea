"""Phase 5 API routes: Inventory, Suppliers, Procurement & Restricted Supplier Portal."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from starlette.datastructures import UploadFile as ParsedUploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from app.api.dependencies import (
    AuthPrincipal,
    get_current_principal,
    require_permission,
)
from app.api.private_files import private_file_response
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.schemas.phase5 import (
    BranchStockTransferRequest,
    DeliveryCreateOrUpdateRequest,
    DeliveryResponse,
    InventoryAlertsResponse,
    InventoryItemCreateRequest,
    InventoryItemResponse,
    InventoryItemUpdateRequest,
    PurchaseOrderCreateRequest,
    PurchaseOrderDecisionRequest,
    PurchaseOrderReceiveRequest,
    PurchaseOrderResponse,
    StockMovementCreateRequest,
    StockMovementResponse,
    SupplierCatalogueCreateRequest,
    SupplierCatalogueItemResponse,
    SupplierCatalogueUpdateRequest,
    SupplierCreateRequest,
    SupplierInvoiceCreateRequest,
    SupplierInvoiceExtractionResponse,
    SupplierInvoiceResponse,
    SupplierInvoiceStatusUpdateRequest,
    SupplierMessageCreateRequest,
    SupplierMessageResponse,
    SupplierPortalAcceptRequest,
    SupplierPortalAccessResponse,
    SupplierPortalInviteRequest,
    SupplierPortalRelationshipResponse,
    SupplierPortalSelfProfileUpdateRequest,
    SupplierResponse,
    SupplierUpdateRequest,
)
from app.security.file_storage import (
    INVOICE_OCR_ROUTE,
    MAX_INVOICE_DOCUMENT_BYTES,
    MAX_INVOICE_OCR_REQUEST_BYTES,
)
from app.services import inventory_service, invoice_ocr_service, supplier_portal_service

router = APIRouter(tags=["inventory_suppliers_procurement"])


class _InvoiceUploadTooLarge(MultiPartException):
    pass


async def _invoice_upload_stream(request: Request) -> AsyncGenerator[bytes, None]:
    received = 0
    try:
        async for chunk in request.stream():
            received += len(chunk)
            if received > MAX_INVOICE_OCR_REQUEST_BYTES:
                raise _InvoiceUploadTooLarge("Invoice upload exceeds the request limit.")
            yield chunk
    except ClientDisconnect as exc:
        raise MultiPartException("Invoice upload was interrupted.") from exc


async def _read_invoice_upload(request: Request) -> tuple[bytes, str | None]:
    content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if content_type != "multipart/form-data":
        raise AppError(
            code="invoice_multipart_required", title="Invoice Upload Required",
            detail="Upload the invoice as the multipart file field.", status_code=415,
        )
    try:
        form = await MultiPartParser(
            request.headers, _invoice_upload_stream(request), max_files=1, max_fields=0
        ).parse()
    except _InvoiceUploadTooLarge as exc:
        raise AppError(
            code="file_too_large", title="File Too Large",
            detail="Invoice document must not exceed 5 MB.", status_code=413,
        ) from exc
    except MultiPartException as exc:
        raise AppError(
            code="invalid_invoice_upload", title="Invalid Invoice Upload",
            detail="Send exactly one complete invoice file.", status_code=422,
        ) from exc

    try:
        file = form.get("file")
        if not isinstance(file, ParsedUploadFile):
            raise AppError(
                code="invoice_file_required", title="Invoice File Required",
                detail="The multipart upload must include a file field.", status_code=422,
            )
        return await file.read(MAX_INVOICE_DOCUMENT_BYTES + 1), file.content_type
    finally:
        await form.close()


# ---------------------------------------------------------------------------
# Cafe Inventory & Stock Ledger
# ---------------------------------------------------------------------------


@router.get("/inventory/items", response_model=list[InventoryItemResponse])
async def list_inventory_items(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> list[InventoryItemResponse]:
    return await inventory_service.list_inventory_items(principal, branch_id=branch_id)


@router.post(
    "/inventory/items",
    response_model=InventoryItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_inventory_item(
    payload: InventoryItemCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("inventory.update")),
) -> InventoryItemResponse:
    return await inventory_service.create_inventory_item(payload, principal=principal)


@router.patch("/inventory/items/{item_id}", response_model=InventoryItemResponse)
async def update_inventory_item(
    item_id: uuid.UUID,
    payload: InventoryItemUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("inventory.update")),
) -> InventoryItemResponse:
    return await inventory_service.update_inventory_item(item_id, payload, principal=principal)


@router.delete("/inventory/items/{item_id}")
async def delete_inventory_item(
    item_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("inventory.update")),
) -> dict[str, str]:
    return await inventory_service.delete_inventory_item(item_id, principal=principal)


@router.get("/inventory/movements", response_model=list[StockMovementResponse])
async def list_stock_movements(
    inventory_item_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> list[StockMovementResponse]:
    return await inventory_service.list_stock_movements(
        principal, inventory_item_id=inventory_item_id, limit=limit
    )


@router.post(
    "/inventory/movements",
    response_model=StockMovementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_stock_movement(
    payload: StockMovementCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("inventory.update")),
) -> StockMovementResponse:
    return await inventory_service.record_stock_movement(payload, principal=principal)


@router.post(
    "/inventory/transfers",
    response_model=list[StockMovementResponse],
    status_code=status.HTTP_201_CREATED,
)
async def transfer_stock_between_branches(
    payload: BranchStockTransferRequest,
    principal: AuthPrincipal = Depends(require_permission("inventory.update")),
) -> list[StockMovementResponse]:
    return await inventory_service.transfer_stock_between_branches(payload, principal=principal)


@router.get("/inventory/alerts", response_model=InventoryAlertsResponse)
async def get_inventory_alerts(
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> InventoryAlertsResponse:
    return await inventory_service.get_inventory_alerts(principal)


# ---------------------------------------------------------------------------
# Cafe Suppliers, Portal Invitations, Catalogues & Messages
# ---------------------------------------------------------------------------


@router.get("/suppliers", response_model=list[SupplierResponse])
async def list_suppliers(
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> list[SupplierResponse]:
    return await inventory_service.list_suppliers(principal)


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: SupplierCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> SupplierResponse:
    return await inventory_service.create_supplier(payload, principal=principal)


@router.patch("/suppliers/{supplier_id}", response_model=SupplierResponse)
async def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> SupplierResponse:
    return await inventory_service.update_supplier(supplier_id, payload, principal=principal)


@router.get(
    "/suppliers/{supplier_id}/portal-access",
    response_model=list[SupplierPortalAccessResponse],
)
async def list_supplier_portal_access(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> list[SupplierPortalAccessResponse]:
    return await inventory_service.list_supplier_portal_access(supplier_id, principal=principal)


@router.post(
    "/suppliers/{supplier_id}/portal-invitations",
    response_model=SupplierPortalAccessResponse,
    status_code=status.HTTP_201_CREATED,
)
async def invite_supplier_portal_contact(
    supplier_id: uuid.UUID,
    payload: SupplierPortalInviteRequest,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
    settings: Settings = Depends(get_settings),
) -> SupplierPortalAccessResponse:
    return await inventory_service.invite_supplier_portal_contact(
        supplier_id, payload, principal=principal, settings=settings
    )


@router.post(
    "/suppliers/{supplier_id}/portal-access/{access_id}/revoke",
    response_model=SupplierPortalAccessResponse,
)
async def revoke_supplier_portal_access(
    supplier_id: uuid.UUID,
    access_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> SupplierPortalAccessResponse:
    return await inventory_service.revoke_supplier_portal_access(
        supplier_id, access_id, principal=principal
    )


@router.get(
    "/suppliers/{supplier_id}/catalogue",
    response_model=list[SupplierCatalogueItemResponse],
)
async def list_supplier_catalogue(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> list[SupplierCatalogueItemResponse]:
    return await inventory_service.list_supplier_catalogue(supplier_id, principal=principal)


@router.post(
    "/suppliers/{supplier_id}/catalogue",
    response_model=SupplierCatalogueItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_supplier_catalogue_item(
    supplier_id: uuid.UUID,
    payload: SupplierCatalogueCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> SupplierCatalogueItemResponse:
    return await inventory_service.create_supplier_catalogue_item(
        supplier_id, payload, principal=principal
    )


@router.patch(
    "/suppliers/{supplier_id}/catalogue/{item_id}",
    response_model=SupplierCatalogueItemResponse,
)
async def update_supplier_catalogue_item(
    supplier_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: SupplierCatalogueUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> SupplierCatalogueItemResponse:
    return await inventory_service.update_supplier_catalogue_item(
        supplier_id, item_id, payload, principal=principal
    )


@router.get(
    "/suppliers/{supplier_id}/messages",
    response_model=list[SupplierMessageResponse],
)
async def list_supplier_messages_cafe(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> list[SupplierMessageResponse]:
    return await inventory_service.list_supplier_messages_cafe(supplier_id, principal=principal)


@router.post(
    "/suppliers/{supplier_id}/messages",
    response_model=SupplierMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_supplier_message_cafe(
    supplier_id: uuid.UUID,
    payload: SupplierMessageCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> SupplierMessageResponse:
    return await inventory_service.send_supplier_message_cafe(
        supplier_id, payload, principal=principal
    )


# ---------------------------------------------------------------------------
# Cafe Procurement: Purchase Orders, Approval Gate, Goods Receipt, Deliveries & Invoices
# ---------------------------------------------------------------------------


@router.get("/purchase-orders", response_model=list[PurchaseOrderResponse])
async def list_purchase_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> list[PurchaseOrderResponse]:
    return await inventory_service.list_purchase_orders(principal, status_filter=status_filter)


@router.post(
    "/purchase-orders",
    response_model=PurchaseOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_purchase_order(
    payload: PurchaseOrderCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("po.create")),
) -> PurchaseOrderResponse:
    return await inventory_service.create_purchase_order(payload, principal=principal)


@router.post("/purchase-orders/{po_id}/decision", response_model=PurchaseOrderResponse)
async def decide_purchase_order(
    po_id: uuid.UUID,
    payload: PurchaseOrderDecisionRequest,
    principal: AuthPrincipal = Depends(require_permission("po.approve")),
) -> PurchaseOrderResponse:
    return await inventory_service.decide_purchase_order(po_id, payload, principal=principal)


@router.post("/purchase-orders/{po_id}/confirm-manual", response_model=PurchaseOrderResponse)
async def confirm_po_manually(
    po_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> PurchaseOrderResponse:
    return await inventory_service.mark_po_confirmed_manually(po_id, principal=principal)


@router.post("/purchase-orders/{po_id}/receive", response_model=PurchaseOrderResponse)
async def receive_purchase_order_goods(
    po_id: uuid.UUID,
    payload: PurchaseOrderReceiveRequest,
    principal: AuthPrincipal = Depends(require_permission("inventory.update")),
) -> PurchaseOrderResponse:
    return await inventory_service.receive_purchase_order_goods(po_id, payload, principal=principal)


@router.get("/deliveries", response_model=list[DeliveryResponse])
async def list_deliveries(
    purchase_order_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> list[DeliveryResponse]:
    return await inventory_service.list_deliveries(principal, purchase_order_id=purchase_order_id)


@router.put("/purchase-orders/{po_id}/delivery", response_model=DeliveryResponse)
async def upsert_po_delivery_cafe(
    po_id: uuid.UUID,
    payload: DeliveryCreateOrUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("inventory.update")),
) -> DeliveryResponse:
    return await inventory_service.upsert_po_delivery_cafe(po_id, payload, principal=principal)


@router.get("/supplier-invoices", response_model=list[SupplierInvoiceResponse])
async def list_supplier_invoices_cafe(
    supplier_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> list[SupplierInvoiceResponse]:
    return await inventory_service.list_supplier_invoices_cafe(principal, supplier_id=supplier_id)


@router.post(
    INVOICE_OCR_ROUTE,
    response_model=SupplierInvoiceExtractionResponse,
    openapi_extra={"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["file"],
        "properties": {"file": {"type": "string", "format": "binary"}},
    }}}}},
)
async def extract_supplier_invoice(
    request: Request,
    purchase_order_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("inventory.update")),
    settings: Settings = Depends(get_settings),
) -> SupplierInvoiceExtractionResponse:
    data, mime_type = await _read_invoice_upload(request)
    return await invoice_ocr_service.extract_supplier_invoice(
        data, mime_type, purchase_order_id, principal=principal, settings=settings
    )


@router.post(
    "/supplier-invoices",
    response_model=SupplierInvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_supplier_invoice_cafe(
    payload: SupplierInvoiceCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> SupplierInvoiceResponse:
    return await inventory_service.create_supplier_invoice_cafe(payload, principal=principal)


@router.patch("/supplier-invoices/{invoice_id}", response_model=SupplierInvoiceResponse)
async def update_supplier_invoice_status(
    invoice_id: uuid.UUID,
    payload: SupplierInvoiceStatusUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("po.approve")),
) -> SupplierInvoiceResponse:
    return await inventory_service.update_supplier_invoice_status(
        invoice_id, payload, principal=principal
    )


@router.post(
    "/supplier-invoices/{invoice_id}/file",
    response_model=SupplierInvoiceResponse,
)
async def upload_invoice_attachment_cafe(
    invoice_id: uuid.UUID,
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(require_permission("suppliers.manage")),
) -> SupplierInvoiceResponse:
    data = await file.read(MAX_INVOICE_DOCUMENT_BYTES + 1)
    return await inventory_service.upload_invoice_attachment_cafe(
        invoice_id,
        data=data,
        filename=file.filename,
        declared_content_type=file.content_type,
        principal=principal,
    )


@router.get("/supplier-invoices/{invoice_id}/file")
async def download_invoice_attachment_cafe(
    invoice_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("inventory.read")),
) -> Response:
    download = await inventory_service.download_invoice_attachment_cafe(
        invoice_id, principal=principal
    )
    return private_file_response(download)


# ---------------------------------------------------------------------------
# Restricted External Supplier Portal (Zero Access to Cafe Internal Resources)
# ---------------------------------------------------------------------------


@router.post(
    "/supplier-portal/invitations/accept",
    response_model=SupplierPortalRelationshipResponse,
)
async def accept_supplier_portal_invitation(
    payload: SupplierPortalAcceptRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> SupplierPortalRelationshipResponse:
    return await supplier_portal_service.accept_supplier_portal_invitation(
        payload, principal=principal
    )


@router.get(
    "/supplier-portal/relationships",
    response_model=list[SupplierPortalRelationshipResponse],
)
async def list_my_supplier_relationships(
    principal: AuthPrincipal = Depends(get_current_principal),
) -> list[SupplierPortalRelationshipResponse]:
    return await supplier_portal_service.list_my_supplier_relationships(principal)


@router.get("/supplier-portal/{supplier_id}/profile", response_model=SupplierResponse)
async def get_supplier_self_profile(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> SupplierResponse:
    return await supplier_portal_service.get_supplier_self_profile(supplier_id, principal=principal)


@router.patch("/supplier-portal/{supplier_id}/profile", response_model=SupplierResponse)
async def update_supplier_self_profile(
    supplier_id: uuid.UUID,
    payload: SupplierPortalSelfProfileUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> SupplierResponse:
    return await supplier_portal_service.update_supplier_self_profile(
        supplier_id, payload, principal=principal
    )


@router.get(
    "/supplier-portal/{supplier_id}/catalogue",
    response_model=list[SupplierCatalogueItemResponse],
)
async def list_portal_catalogue(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> list[SupplierCatalogueItemResponse]:
    return await supplier_portal_service.list_portal_catalogue(supplier_id, principal=principal)


@router.post(
    "/supplier-portal/{supplier_id}/catalogue",
    response_model=SupplierCatalogueItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_portal_catalogue_item(
    supplier_id: uuid.UUID,
    payload: SupplierCatalogueCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> SupplierCatalogueItemResponse:
    return await supplier_portal_service.create_portal_catalogue_item(
        supplier_id, payload, principal=principal
    )


@router.patch(
    "/supplier-portal/{supplier_id}/catalogue/{item_id}",
    response_model=SupplierCatalogueItemResponse,
)
async def update_portal_catalogue_item(
    supplier_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: SupplierCatalogueUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> SupplierCatalogueItemResponse:
    return await supplier_portal_service.update_portal_catalogue_item(
        supplier_id, item_id, payload, principal=principal
    )


@router.get(
    "/supplier-portal/{supplier_id}/purchase-orders",
    response_model=list[PurchaseOrderResponse],
)
async def list_portal_purchase_orders(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> list[PurchaseOrderResponse]:
    return await supplier_portal_service.list_portal_purchase_orders(
        supplier_id, principal=principal
    )


@router.post(
    "/supplier-portal/{supplier_id}/purchase-orders/{po_id}/confirm",
    response_model=PurchaseOrderResponse,
)
async def confirm_portal_purchase_order(
    supplier_id: uuid.UUID,
    po_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> PurchaseOrderResponse:
    return await supplier_portal_service.confirm_portal_purchase_order(
        supplier_id, po_id, principal=principal
    )


@router.get("/supplier-portal/{supplier_id}/deliveries", response_model=list[DeliveryResponse])
async def list_portal_deliveries(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> list[DeliveryResponse]:
    return await supplier_portal_service.list_portal_deliveries(supplier_id, principal=principal)


@router.put(
    "/supplier-portal/{supplier_id}/purchase-orders/{po_id}/delivery",
    response_model=DeliveryResponse,
)
async def upsert_portal_delivery(
    supplier_id: uuid.UUID,
    po_id: uuid.UUID,
    payload: DeliveryCreateOrUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> DeliveryResponse:
    return await supplier_portal_service.upsert_portal_delivery(
        supplier_id, po_id, payload, principal=principal
    )


@router.get(
    "/supplier-portal/{supplier_id}/invoices",
    response_model=list[SupplierInvoiceResponse],
)
async def list_portal_invoices(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> list[SupplierInvoiceResponse]:
    return await supplier_portal_service.list_portal_invoices(supplier_id, principal=principal)


@router.post(
    "/supplier-portal/{supplier_id}/invoices",
    response_model=SupplierInvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_portal_invoice(
    supplier_id: uuid.UUID,
    payload: SupplierInvoiceCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> SupplierInvoiceResponse:
    return await supplier_portal_service.submit_portal_invoice(
        supplier_id, payload, principal=principal
    )


@router.post(
    "/supplier-portal/{supplier_id}/invoices/{invoice_id}/file",
    response_model=SupplierInvoiceResponse,
)
async def upload_portal_invoice_attachment(
    supplier_id: uuid.UUID,
    invoice_id: uuid.UUID,
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(get_current_principal),
) -> SupplierInvoiceResponse:
    data = await file.read(MAX_INVOICE_DOCUMENT_BYTES + 1)
    return await supplier_portal_service.upload_portal_invoice_attachment(
        supplier_id,
        invoice_id,
        data=data,
        filename=file.filename,
        declared_content_type=file.content_type,
        principal=principal,
    )


@router.get("/supplier-portal/{supplier_id}/invoices/{invoice_id}/file")
async def download_portal_invoice_attachment(
    supplier_id: uuid.UUID,
    invoice_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> Response:
    download = await supplier_portal_service.download_portal_invoice_attachment(
        supplier_id, invoice_id, principal=principal
    )
    return private_file_response(download)


@router.get(
    "/supplier-portal/{supplier_id}/messages",
    response_model=list[SupplierMessageResponse],
)
async def list_portal_messages(
    supplier_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> list[SupplierMessageResponse]:
    return await supplier_portal_service.list_portal_messages(supplier_id, principal=principal)


@router.post(
    "/supplier-portal/{supplier_id}/messages",
    response_model=SupplierMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_portal_message(
    supplier_id: uuid.UUID,
    payload: SupplierMessageCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> SupplierMessageResponse:
    return await supplier_portal_service.send_portal_message(
        supplier_id, payload, principal=principal
    )
