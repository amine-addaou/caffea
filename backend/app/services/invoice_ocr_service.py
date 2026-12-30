"""Turn a caller-uploaded invoice into a reviewable purchase-order receipt draft."""

from __future__ import annotations

import logging
import time
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime
from unicodedata import normalize

from anyio import CancelScope
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.ai.invoice_ocr import INVOICE_PROMPT_VERSION, extract_using_gemini
from app.ai.provider_usage import ProviderCall
from app.api.dependencies import AuthPrincipal
from app.core.config import Settings
from app.core.errors import AppError
from app.database.session import tenant_scoped_session
from app.models.ai import AIUsageLedger
from app.models.inventory import Supplier
from app.schemas.phase5 import (
    PurchaseOrderItemReceiptInput,
    PurchaseOrderItemResponse,
    SupplierInvoiceExtractedItem,
    SupplierInvoiceExtractionResponse,
)
from app.security.file_storage import MAX_INVOICE_DOCUMENT_BYTES, detect_safe_invoice_type
from app.services.audit_service import record_audit_event
from app.services.billing_service import (
    finalize_interrupted_ai_request,
    record_ai_usage,
    remove_ai_reservation,
    reserve_ai_request,
)
from app.services.inventory_service import get_receivable_purchase_order

logger = logging.getLogger(__name__)


def _matching_text(value: str | None) -> str:
    return " ".join(normalize("NFKC", value or "").casefold().split())


def _match_receipt_lines(
    invoice_items: list[SupplierInvoiceExtractedItem], order_items: list[PurchaseOrderItemResponse]
) -> list[PurchaseOrderItemReceiptInput]:
    available: dict[tuple[str, str], list[PurchaseOrderItemResponse]] = defaultdict(list)
    for order_line in order_items:
        available[_matching_text(order_line.item_name), _matching_text(order_line.unit)].append(
            order_line
        )

    extracted_keys = [
        (_matching_text(line.name), _matching_text(line.unit)) for line in invoice_items
    ]
    repeats = Counter(extracted_keys)
    draft = []
    for line, key in zip(invoice_items, extracted_keys, strict=True):
        candidates = available.get(key, [])
        if line.quantity is None or repeats[key] != 1 or len(candidates) != 1:
            continue
        ordered = candidates[0]
        if line.quantity <= ordered.quantity_ordered - ordered.quantity_received:
            draft.append(
                PurchaseOrderItemReceiptInput(
                    purchase_order_item_id=ordered.id, quantity_received_now=line.quantity,
                    quantity_received_before=ordered.quantity_received,
                )
            )
    return draft


async def extract_supplier_invoice(
    data: bytes,
    declared_mime: str | None,
    purchase_order_id: uuid.UUID | None,
    *,
    principal: AuthPrincipal,
    settings: Settings,
) -> SupplierInvoiceExtractionResponse:
    assert principal.organization_id is not None
    organization_id = principal.organization_id
    if len(data) > MAX_INVOICE_DOCUMENT_BYTES:
        raise AppError(
            code="file_too_large",
            title="File Too Large",
            detail="Invoice document must not exceed 5 MB.",
            status_code=413,
        )
    mime_type, _ = detect_safe_invoice_type(data)
    supplied = (declared_mime or "").partition(";")[0].strip().lower()
    if supplied not in {"", "application/octet-stream", mime_type}:
        raise AppError(
            code="invoice_mime_mismatch",
            title="Invoice File Type Mismatch",
            detail="The upload type does not match the file contents.",
            status_code=415,
        )

    api_key = settings.gemini_api_key
    if settings.ai_gateway_provider == "gemini" and not (
        api_key and api_key.get_secret_value().strip()
    ):
        api_key = settings.ai_gateway_api_key
    if (
        settings.ai_gateway_provider == "deterministic_local"
        or api_key is None
        or not api_key.get_secret_value().strip()
    ):
        raise AppError(
            code="invoice_ocr_unavailable",
            title="Invoice Extraction Unavailable",
            detail="Gemini invoice extraction is not configured. Enter the invoice manually.",
            status_code=503,
        )

    order_items: list[PurchaseOrderItemResponse] = []
    supplier_name = None
    reservation = None
    completed = False
    provider_calls: list[ProviderCall] = []
    started = time.perf_counter()
    try:
        async with tenant_scoped_session(organization_id, user_id=principal.user_id) as db:
            if purchase_order_id is not None:
                order = await get_receivable_purchase_order(
                    db, purchase_order_id, principal=principal
                )
                supplier_name = await db.scalar(
                    select(Supplier.company_name).where(Supplier.id == order.supplier_id)
                )
                order_items = [
                    PurchaseOrderItemResponse.model_validate(item) for item in order.items
                ]
            reservation = await reserve_ai_request(db, organization_id)

        invoice = await extract_using_gemini(
            data, mime_type, api_key=api_key, settings=settings, provider_calls=provider_calls
        )
        async with tenant_scoped_session(organization_id, user_id=principal.user_id) as db:
            admitted_at = await remove_ai_reservation(
                db,
                organization_id=organization_id,
                reservation_id=reservation,
                active_at=datetime.now(UTC),
            )
            if admitted_at is None:
                raise AppError(
                    code="ai_request_expired",
                    title="Invoice Extraction Expired",
                    detail="Invoice extraction took too long. Please try again.",
                    status_code=503,
                )
            usage = AIUsageLedger(
                id=reservation,
                organization_id=organization_id,
                user_id=principal.user_id,
                latency_ms=int((time.perf_counter() - started) * 1000),
                created_at=admitted_at,
            )
            await record_ai_usage(
                db, usage=usage, calls=provider_calls, settings=settings
            )
            await record_audit_event(
                db,
                action="inventory.invoice_ocr",
                resource_type="purchase_order",
                resource_id=str(purchase_order_id) if purchase_order_id else None,
                organization_id=organization_id,
                actor_user_id=principal.user_id,
                details={
                    "prompt_version": INVOICE_PROMPT_VERSION,
                    "recognized": invoice.is_supplier_invoice,
                },
            )
        completed = True
    finally:
        if reservation is not None and not completed:
            with CancelScope(shield=True):
                try:
                    async with tenant_scoped_session(
                        organization_id, user_id=principal.user_id
                    ) as db:
                        await finalize_interrupted_ai_request(
                            db, principal=principal, reservation_id=reservation,
                            calls=provider_calls, settings=settings,
                            latency_ms=int((time.perf_counter() - started) * 1000),
                        )
                except SQLAlchemyError as exc:
                    logger.warning(
                        "invoice_ocr_quota_finalization_failed", extra={"error": type(exc).__name__}
                    )

    if not invoice.is_supplier_invoice:
        raise AppError(
            code="not_a_supplier_invoice",
            title="Supplier Invoice Required",
            detail="Upload a document containing one supplier invoice.",
            status_code=422,
        )
    supplier_matches = (
        bool(
            supplier_name and _matching_text(supplier_name) == _matching_text(invoice.supplier_name)
        )
        if purchase_order_id is not None
        else None
    )
    return SupplierInvoiceExtractionResponse(
        **invoice.model_dump(exclude={"is_supplier_invoice"}),
        purchase_order_id=purchase_order_id,
        supplier_matches_purchase_order=supplier_matches,
        receipt_draft=_match_receipt_lines(invoice.items, order_items) if supplier_matches else [],
    )
