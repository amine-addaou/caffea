"""Contracts and a normalized sale format for external point-of-sale adapters."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal, Protocol

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.phase4 import OrderMode

PosReference = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")
]
RegisterRef = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$"
    ),
]
PosAmount = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
MAX_POS_SALE_LINES = 100


class PosSaleHeader(BaseModel):
    """A finalized sale from the till, with historical amounts."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sale_id: PosReference
    sold_at: AwareDatetime
    currency: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z]{3}$")]
    payment_method: Literal["cash", "card"]
    payment_status: Literal["paid"]
    order_mode: OrderMode
    tax_amount: PosAmount
    total_amount: PosAmount

    @field_validator("sold_at", mode="before")
    @classmethod
    def require_explicit_timestamp(cls, value: object) -> datetime:
        if isinstance(value, str) and "T" in value:
            value = datetime.fromisoformat(value)
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise ValueError("Use an ISO 8601 sale timestamp with a timezone.")
        return value.astimezone(UTC)


class PosSaleLine(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    line_id: PosReference
    product_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
    ]
    quantity: int = Field(ge=1, le=9999)
    unit_price_excl_tax: PosAmount

    @field_validator("product_name")
    @classmethod
    def single_line_name(cls, value: str) -> str:
        if any(ord(char) < 32 for char in value):
            raise ValueError("The product name must be on a single line.")
        return value

    @property
    def subtotal(self) -> Decimal:
        return self.quantity * self.unit_price_excl_tax


class PosSale(PosSaleHeader):
    lines: tuple[PosSaleLine, ...] = Field(min_length=1, max_length=MAX_POS_SALE_LINES)

    @property
    def subtotal(self) -> Decimal:
        return sum((line.subtotal for line in self.lines), Decimal("0.00"))

    @model_validator(mode="after")
    def validate_ticket_totals(self) -> PosSale:
        if len({line.line_id for line in self.lines}) != len(self.lines):
            raise ValueError("A line identifier can appear only once on a sale.")
        if self.subtotal + self.tax_amount != self.total_amount:
            raise ValueError("Line subtotals plus tax must equal the recorded sale total.")
        return self


@dataclass(frozen=True)
class PosConnection:
    """Server-authorized mapping. Never derive these fields from webhook data."""

    organization_id: uuid.UUID
    branch_id: uuid.UUID
    register_ref: str


@dataclass(frozen=True)
class PosSalesPage:
    sales: tuple[PosSale, ...]
    next_cursor: str | None


class PosConnectorError(Exception):
    """Safe provider failure surfaced to the synchronization runner."""


class PosAuthenticationError(PosConnectorError):
    """Credentials are missing, expired or rejected."""


class PosRateLimitError(PosConnectorError):
    def __init__(self, retry_after_seconds: int | None = None) -> None:
        super().__init__("The POS provider rate limit was reached.")
        self.retry_after_seconds = retry_after_seconds


class PosUnavailableError(PosConnectorError):
    """The provider is unreachable or temporarily unavailable."""


class PosWebhookAuthenticationError(PosConnectorError):
    """The webhook signature or account identity is invalid."""


class PosConnector(Protocol):
    connection: PosConnection

    async def authenticate(self) -> None:
        """Establish or refresh the provider session for this connection."""
        ...

    async def fetch_sales(self, *, cursor: str | None, limit: int) -> PosSalesPage:
        """Read finalized sales. Raise typed authentication, limit or availability errors."""
        ...

    def parse_webhook(self, *, body: bytes, headers: Mapping[str, str]) -> tuple[PosSale, ...]:
        """Verify the raw request and provider account before returning finalized sales."""
        ...
