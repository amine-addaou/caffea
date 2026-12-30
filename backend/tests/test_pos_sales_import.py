"""Tests for finalized POS sale CSV parsing, preview, and replay handling."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC
from decimal import Decimal
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_mock_engine
from sqlalchemy.sql import ClauseElement

from app.api import dependencies
from app.api.dependencies import AuthPrincipal
from app.api.v1 import pos
from app.core.errors import AppError, ForbiddenError
from app.integrations.pos_csv import POS_CSV_HEADER, parse_pos_csv
from app.services import pos_sales_service as service
from app.services.automation_service import _automation_principal


def _row(
    sale_id: str = "ticket-1", line_id: str = "1", price: str = "10.00", total: str = "22.00"
) -> list[str]:
    return [
        sale_id,
        line_id,
        "2020-02-01T08:30:00+01:00",
        "MAD",
        "card",
        "paid",
        "takeaway",
        "Café",
        "1",
        price,
        "2.00",
        total,
    ]


def _csv(*rows: list[str], separator: str = ",") -> bytes:
    return (
        "\ufeff" + "\n".join(separator.join(row) for row in [list(POS_CSV_HEADER), *rows])
    ).encode()


def _principal(org_id: UUID, user_id: UUID) -> AuthPrincipal:
    return replace(
        _automation_principal(org_id, user_id),
        permissions=frozenset({"orders.create", "orders.update"}),
    )


@pytest.mark.parametrize("separator", [",", ";"])
def test_normalized_sale_keeps_original_price_total_and_timestamp(separator: str) -> None:
    entries, issues = parse_pos_csv(_csv(_row(), _row(line_id="2"), separator=separator))
    assert issues == []
    sale = entries[0].sale
    assert len(sale.lines) == 2
    assert sale.subtotal == Decimal("20.00")
    assert sale.total_amount == Decimal("22.00")
    assert sale.sold_at.hour == 7 and sale.sold_at.tzinfo == UTC

    reversed_entries, _ = parse_pos_csv(_csv(_row(line_id="2", price="10"), _row(price="10.0")))
    assert service._fingerprint(sale) == service._fingerprint(reversed_entries[0].sale)


@pytest.mark.parametrize(
    "invalid_detail", ["quantity", "timezone", "duplicate_line", "totals", "ticket_fields"]
)
def test_rejects_entire_ticket_and_keeps_independent_valid_sale(invalid_detail: str) -> None:
    broken = _row(line_id="2")
    if invalid_detail == "quantity":
        broken[8] = "0"
    elif invalid_detail == "timezone":
        broken[2] = "2020-02-01T08:30:00"
    elif invalid_detail == "duplicate_line":
        broken[1] = "1"
    elif invalid_detail == "totals":
        broken[9] = "12"
    else:
        broken[4] = "cash"
    good = _row(sale_id="ticket-2", total="12")
    entries, issues = parse_pos_csv(_csv(_row(), broken, good))
    assert [entry.sale.sale_id for entry in entries] == ["ticket-2"]
    assert {issue.sale_id for issue in issues} == {"ticket-1"}


def test_file_with_unidentifiable_row_is_rejected_before_import() -> None:
    with pytest.raises(AppError, match="no valid sale_id"):
        parse_pos_csv(_csv(_row(sale_id="", total="12")))


async def test_preview_and_import_distinguish_duplicate_and_changed_tickets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tickets, issues = parse_pos_csv(
        _csv(
            _row("existing", total="12"),
            _row("conflict", total="12"),
            _row("new-ticket", total="12"),
        )
    )
    existing_rows = Mock()
    existing_rows.tuples.return_value.all.return_value = [
        ("existing", service._fingerprint(tickets[0].sale)),
        ("conflict", "different-fingerprint"),
    ]
    db = Mock(scalar=AsyncMock(return_value="MAD"), execute=AsyncMock(return_value=existing_rows))
    monkeypatch.setattr(service, "tenant_scoped_session", lambda *a, **kw: nullcontext(db))
    write = AsyncMock(return_value=True)
    audit = AsyncMock()
    monkeypatch.setattr(service, "_record_ticket", write)
    monkeypatch.setattr(service, "record_audit_event", audit)
    org_id, branch_id, user_id = uuid4(), uuid4(), uuid4()
    principal = _principal(org_id, user_id)
    preview = await service.import_pos_sales(
        tickets,
        issues=issues,
        branch_id=branch_id,
        register_ref="Till-01",
        principal=principal,
        dry_run=True,
    )
    assert (preview.ready, preview.imported, preview.duplicates, preview.rejected) == (1, 0, 1, 1)
    write.assert_not_awaited()
    audit.assert_not_awaited()

    report = await service.import_pos_sales(
        tickets,
        issues=issues,
        branch_id=branch_id,
        register_ref="Till-01",
        principal=principal,
        dry_run=False,
    )
    assert (report.ready, report.imported, report.duplicates, report.rejected) == (0, 1, 1, 1)
    assert report.errors[0].sale_id == "conflict"
    write.assert_awaited_once()
    assert write.await_args_list[0].kwargs["register_ref"] == "till-01"
    assert write.await_args_list[0].kwargs["sale"].sale_id == "new-ticket"
    audit.assert_awaited_once()


async def test_concurrent_duplicate_does_not_insert_any_lines() -> None:
    tickets, _ = parse_pos_csv(_csv(_row(total="12")))
    conflict = Mock()
    conflict.scalar_one_or_none.return_value = None
    execute = AsyncMock(return_value=conflict)
    db = Mock(execute=execute)
    created = await service._record_ticket(
        db,
        sale=tickets[0].sale,
        fingerprint=service._fingerprint(tickets[0].sale),
        organization_id=uuid4(),
        branch_id=uuid4(),
        register_ref="till",
        user_id=uuid4(),
    )
    assert created is False
    execute.assert_awaited_once()
    insert_statement: ClauseElement = execute.await_args_list[0].args[0]
    statement = insert_statement.compile(
        dialect=create_mock_engine("postgresql://", Mock()).dialect
    )
    assert (
        "ON CONFLICT (organization_id, branch_id, pos_register_ref, pos_external_sale_id)"
        in str(statement)
    )
    assert "WHERE pos_external_sale_id IS NOT NULL DO NOTHING" in str(statement)
    assert statement.params["payment_status"] == "paid"
    assert statement.params["created_at"] == tickets[0].sale.sold_at


async def test_branch_scope_is_checked_before_opening_import_transaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tickets, issues = parse_pos_csv(_csv(_row(total="12")))
    db = Mock()
    monkeypatch.setattr(service, "tenant_scoped_session", db)
    principal = replace(_principal(uuid4(), uuid4()), all_branches=False)
    with pytest.raises(ForbiddenError):
        await service.import_pos_sales(
            tickets,
            issues=issues,
            branch_id=uuid4(),
            register_ref="till",
            dry_run=False,
            principal=principal,
        )
    db.assert_not_called()


async def test_pos_endpoint_defaults_to_preview(monkeypatch: pytest.MonkeyPatch) -> None:
    app = FastAPI()
    app.include_router(pos.router)
    principal = _principal(uuid4(), uuid4())
    app.dependency_overrides[dependencies.require_org_principal] = lambda: principal
    preview = AsyncMock(
        return_value=service.PosImportReport(
            dry_run=True, ready=1, imported=0, duplicates=0, rejected=0, errors=[]
        )
    )
    monkeypatch.setattr(pos, "import_pos_sales_csv", preview)
    branch_id = uuid4()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/pos/sales/import",
            data={"branch_id": str(branch_id), "register_ref": "till-01"},
            files={"file": ("sales.csv", _csv(_row(total="12")), "text/csv")},
        )
    assert response.status_code == 200
    assert response.json()["ready"] == 1
    assert preview.await_args_list[0].kwargs["dry_run"] is True
    assert preview.await_args_list[0].kwargs["branch_id"] == branch_id
