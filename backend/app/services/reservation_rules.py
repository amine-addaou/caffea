"""Booking rules shared by staff and public reservations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.operations import CafeTable, Reservation
from app.models.tenant import Organization
from app.services.cafe_hours import is_open_at

# How long a booked table is considered taken, before and after the booked time.
RESERVATION_SLOT = timedelta(hours=2)
# Walk-ins are recorded a few minutes after the guest arrives.
PAST_GRACE = timedelta(minutes=15)
ACTIVE_STATUSES = ("pending", "confirmed", "seated")


def _refuse(code: str, title: str, detail: str, status_code: int = 422) -> AppError:
    return AppError(code=code, title=title, detail=detail, status_code=status_code)


def ensure_bookable_time(
    org: Organization, reserved_for: datetime, *, now: datetime | None = None
) -> None:
    """Refuse a booking in the past or while the cafe is closed."""
    if reserved_for.tzinfo is None:
        raise _refuse(
            "reservation_timezone_required",
            "Invalid Reservation Time",
            "The reservation time must include its timezone.",
        )
    if reserved_for < (now or datetime.now(UTC)) - PAST_GRACE:
        raise _refuse(
            "reservation_in_past",
            "Reservation Time Has Passed",
            "Choose a date and time in the future.",
        )
    if not is_open_at(org.opening_hours, org.timezone, reserved_for):
        raise _refuse(
            "reservation_outside_hours",
            "Cafe Closed At This Time",
            "The cafe is closed at this time. Choose a time within opening hours.",
        )


async def ensure_table_bookable(
    db: AsyncSession,
    *,
    branch_id: uuid.UUID,
    table_id: uuid.UUID,
    party_size: int,
    reserved_for: datetime,
    exclude_id: uuid.UUID | None = None,
) -> None:
    """Refuse a table that is unknown, too small or already booked around this time."""
    table = (
        await db.execute(
            # Locking the table serialises two staff members booking it at the same moment.
            select(CafeTable)
            .where(
                CafeTable.id == table_id,
                CafeTable.branch_id == branch_id,
                CafeTable.is_active.is_(True),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if table is None:
        raise _refuse(
            "table_not_found", "Table Not Found", "This table does not exist in this branch.", 404
        )
    if party_size > table.capacity:
        raise _refuse(
            "table_too_small",
            "Table Too Small",
            f"Table {table.table_number} seats {table.capacity} people.",
        )
    stmt = select(Reservation.id).where(
        Reservation.table_id == table_id,
        Reservation.status.in_(ACTIVE_STATUSES),
        Reservation.reserved_for > reserved_for - RESERVATION_SLOT,
        Reservation.reserved_for < reserved_for + RESERVATION_SLOT,
    )
    if exclude_id is not None:
        stmt = stmt.where(Reservation.id != exclude_id)
    if (await db.execute(stmt.limit(1))).scalar_one_or_none() is not None:
        raise _refuse(
            "table_already_reserved",
            "Table Already Reserved",
            f"Table {table.table_number} is already reserved around this time.",
            409,
        )


async def ensure_seats_left(
    db: AsyncSession, *, branch_id: uuid.UUID, party_size: int, reserved_for: datetime
) -> None:
    """Refuse an online booking when the room is already full around this time."""
    seats = (
        await db.execute(
            select(func.sum(CafeTable.capacity)).where(
                CafeTable.branch_id == branch_id, CafeTable.is_active.is_(True)
            )
        )
    ).scalar_one_or_none()
    if seats is None:
        return  # No floor plan yet: the team decides when confirming.
    booked = (
        await db.execute(
            select(func.coalesce(func.sum(Reservation.party_size), 0)).where(
                Reservation.branch_id == branch_id,
                Reservation.status.in_(ACTIVE_STATUSES),
                Reservation.reserved_for > reserved_for - RESERVATION_SLOT,
                Reservation.reserved_for < reserved_for + RESERVATION_SLOT,
            )
        )
    ).scalar_one()
    if int(booked) + party_size > int(seats):
        raise _refuse(
            "reservation_full",
            "No Seats Left",
            "There are not enough seats left at this time. Choose another time.",
            409,
        )
