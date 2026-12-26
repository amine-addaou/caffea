"""Parse one CSV row per line of a finalized POS sale."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from pydantic import TypeAdapter, ValidationError

from app.core.errors import AppError
from app.integrations.pos_base import (
    MAX_POS_SALE_LINES,
    PosReference,
    PosSale,
    PosSaleHeader,
    PosSaleLine,
)

MAX_POS_CSV_BYTES = 1024 * 1024
MAX_POS_CSV_ROWS = 1000
POS_CSV_HEADER = (
    "sale_id",
    "line_id",
    "sold_at",
    "currency",
    "payment_method",
    "payment_status",
    "order_mode",
    "product_name",
    "quantity",
    "unit_price_excl_tax",
    "tax_amount",
    "total_amount",
)
_SALE_ID = TypeAdapter(PosReference)


@dataclass(frozen=True)
class PosCsvIssue:
    row: int
    sale_id: str
    detail: str


@dataclass(frozen=True)
class PosCsvTicket:
    row: int
    sale: PosSale


@dataclass
class _TicketRows:
    first_row: int
    header: PosSaleHeader | None = None
    lines: list[PosSaleLine] = field(default_factory=list)
    invalid: bool = False


def _invalid_csv(detail: str, *, too_large: bool = False) -> AppError:
    return AppError(
        code="invalid_pos_csv",
        title="Invalid POS CSV",
        detail=detail,
        status_code=413 if too_large else 422,
    )


def _validation_detail(error: ValidationError) -> str:
    item = error.errors(include_input=False, include_url=False)[0]
    location = ".".join(str(part) for part in item["loc"])
    return f"{location}: {item['msg']}" if location else item["msg"]


def parse_pos_csv(data: bytes) -> tuple[list[PosCsvTicket], list[PosCsvIssue]]:
    if len(data) > MAX_POS_CSV_BYTES:
        raise _invalid_csv("The POS CSV must not exceed 1 MiB.", too_large=True)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _invalid_csv("Save the POS export as a UTF-8 CSV.") from exc

    groups: dict[str, _TicketRows] = {}
    errors: list[PosCsvIssue] = []
    try:
        first_line = text.splitlines()[0] if text else ""
        delimiter = ";" if ";" in first_line else ","
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        columns = [name.strip() for name in next(reader, [])]
        if len(columns) != len(POS_CSV_HEADER) or set(columns) != set(POS_CSV_HEADER):
            raise _invalid_csv("Use the columns from the POS sales CSV template.")

        for row_index, values in enumerate(reader, start=2):
            if row_index > MAX_POS_CSV_ROWS + 1:
                raise _invalid_csv("The POS CSV supports up to 1,000 rows.", too_large=True)
            if not any(value.strip() for value in values):
                continue
            sale_id_index = columns.index("sale_id")
            try:
                sale_id = _SALE_ID.validate_python(values[sale_id_index])
            except (ValidationError, IndexError) as exc:
                raise _invalid_csv(f"Row {row_index} has no valid sale_id.") from exc
            group = groups.setdefault(sale_id, _TicketRows(row_index))
            if len(values) != len(columns):
                errors.append(PosCsvIssue(row_index, sale_id, "Wrong number of columns."))
                group.invalid = True
                continue

            row = dict(zip(columns, (value.strip() for value in values), strict=True))
            try:
                header = PosSaleHeader.model_validate(
                    {key: row[key] for key in PosSaleHeader.model_fields}
                )
                line = PosSaleLine.model_validate(
                    {key: row[key] for key in PosSaleLine.model_fields}
                )
            except ValidationError as exc:
                errors.append(PosCsvIssue(row_index, sale_id, _validation_detail(exc)))
                group.invalid = True
                continue
            if group.header is not None and group.header != header:
                errors.append(PosCsvIssue(row_index, sale_id, "Sale details differ between lines."))
                group.invalid = True
                continue
            if len(group.lines) >= MAX_POS_SALE_LINES:
                errors.append(PosCsvIssue(row_index, sale_id, "A sale supports up to 100 lines."))
                group.invalid = True
                continue
            group.header = header
            group.lines.append(line)
    except csv.Error as exc:
        raise _invalid_csv("The POS CSV contains an invalid quoted field.") from exc

    if not groups:
        raise _invalid_csv("The POS CSV does not contain any sales.")
    tickets: list[PosCsvTicket] = []
    for sale_id, group in groups.items():
        if group.invalid or group.header is None:
            continue
        try:
            sale = PosSale(**group.header.model_dump(), lines=tuple(group.lines))
        except ValidationError as exc:
            errors.append(PosCsvIssue(group.first_row, sale_id, _validation_detail(exc)))
        else:
            tickets.append(PosCsvTicket(group.first_row, sale))
    return tickets, errors
