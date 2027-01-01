"""Authentication, email verification, MFA, password recovery, and session lifecycle service."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.core.errors import AppError, ForbiddenError, UnauthorizedError
from app.database.session import apply_rls_context, db_session
from app.models.identity import AuthToken, Session, User
from app.models.tenant import OrganizationMembership
from app.schemas.phase2 import (
    ActiveSessionResponse,
    AuthMeResponse,
    DeleteAccountRequest,
    DeleteAccountResponse,
    LoginRequest,
    LoginResponse,
    MembershipSummary,
    MfaSetupResponse,
    PasswordChangeRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequestResponse,
    ProfileUpdateRequest,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationResponse,
    StepUpRequest,
    StepUpResponse,
    UserProfileResponse,
)
from app.security.encryption import decrypt_secret, encrypt_secret
from app.security.passwords import hash_password, validate_password_strength, verify_password
from app.security.tokens import (
    build_totp_provisioning_uri,
    generate_opaque_token,
    generate_totp_secret,
    hash_token,
    verify_totp_code,
)
from app.services.audit_service import record_audit_event
from app.services.email_service import (
    EmailDeliveryStatus,
    send_password_reset_email,
    send_verification_email,
)

MAX_CONSECUTIVE_LOGIN_FAILURES = 5
ACCOUNT_LOCKOUT_MINUTES = 15


def _normalize_email(email: str) -> str:
    return email.strip().lower()


async def register_owner(
    payload: RegisterRequest,
    *,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
) -> RegisterResponse:
    """Register a new global user account with Argon2id password and single-use email token."""
    try:
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise AppError(
            code="weak_password",
            title="Weak Password",
            detail=str(exc),
            status_code=422,
        ) from exc

    normalized_email = _normalize_email(str(payload.email))
    raw_verification_token = generate_opaque_token(32)
    token_digest = hash_token(raw_verification_token)
    now = datetime.now(UTC)

    async with db_session() as db:
        existing = (
            await db.execute(select(User).where(User.email == normalized_email))
        ).scalar_one_or_none()
        if existing is not None:
            await apply_rls_context(db, user_id=existing.id)
            has_membership = (
                await db.execute(
                    select(OrganizationMembership.id)
                    .where(OrganizationMembership.user_id == existing.id)
                    .limit(1)
                )
            ).scalar_one_or_none() is not None

            if existing.email_verified_at is not None or has_membership or not existing.is_active:
                raise AppError(
                    code="email_already_registered",
                    title="Account Already Exists",
                    detail="An account with this email address already exists.",
                    status_code=409,
                )

            # Refresh abandoned unverified registration cleanly so user is never trapped
            existing.full_name = payload.full_name
            existing.phone_number = payload.phone_number
            existing.password_hash = hash_password(payload.password)
            existing.preferred_ui_locale = payload.preferred_ui_locale
            existing.preferred_ai_locale = payload.preferred_ai_locale
            existing.country = payload.country
            existing.timezone = payload.timezone
            await db.execute(
                update(AuthToken)
                .where(
                    AuthToken.user_id == existing.id,
                    AuthToken.purpose == "email_verification",
                    AuthToken.used_at.is_(None),
                )
                .values(used_at=now)
            )
            db.add(
                AuthToken(
                    user_id=existing.id,
                    purpose="email_verification",
                    token_hash=token_digest,
                    expires_at=now + timedelta(minutes=60),
                )
            )
            await record_audit_event(
                db,
                action="auth.register_refreshed_unverified",
                resource_type="user",
                resource_id=str(existing.id),
                actor_user_id=existing.id,
                ip_address=ip_address,
                user_agent=user_agent,
                details={"locale": payload.preferred_ui_locale, "country": payload.country},
            )
            user_id = existing.id
        else:
            user = User(
                email=normalized_email,
                full_name=payload.full_name,
                phone_number=payload.phone_number,
                password_hash=hash_password(payload.password),
                preferred_ui_locale=payload.preferred_ui_locale,
                preferred_ai_locale=payload.preferred_ai_locale,
                country=payload.country,
                timezone=payload.timezone,
            )
            db.add(user)
            await db.flush()

            db.add(
                AuthToken(
                    user_id=user.id,
                    purpose="email_verification",
                    token_hash=token_digest,
                    expires_at=now + timedelta(minutes=60),
                )
            )
            await record_audit_event(
                db,
                action="auth.register",
                resource_type="user",
                resource_id=str(user.id),
                actor_user_id=user.id,
                ip_address=ip_address,
                user_agent=user_agent,
                details={"locale": payload.preferred_ui_locale, "country": payload.country},
            )
            user_id = user.id

    delivery_status = await send_verification_email(
        settings=settings,
        to_email=normalized_email,
        full_name=payload.full_name,
        token=raw_verification_token,
        locale=payload.preferred_ui_locale,
    )
    dev_token = raw_verification_token if settings.app_env in ("development", "test") else None
    return RegisterResponse(
        user_id=user_id,
        email=normalized_email,
        full_name=payload.full_name,
        email_verified=False,
        message="Account created. Please verify your email address.",
        email_delivery_status=delivery_status,
        dev_verification_token=dev_token,
    )


async def verify_email_token(
    raw_token: str, *, ip_address: str | None, user_agent: str | None
) -> None:
    """Consume a single-use email verification token and mark user email verified."""
    digest = hash_token(raw_token.strip())
    now = datetime.now(UTC)

    async with db_session() as db:
        token_row = (
            await db.execute(
                select(AuthToken).where(
                    AuthToken.token_hash == digest,
                    AuthToken.purpose == "email_verification",
                )
            )
        ).scalar_one_or_none()
        if token_row is None or token_row.used_at is not None or token_row.expires_at <= now:
            raise AppError(
                code="invalid_or_expired_token",
                title="Invalid Verification Token",
                detail="The verification token is invalid, expired, or already used.",
                status_code=400,
            )

        user = (await db.execute(select(User).where(User.id == token_row.user_id))).scalar_one()
        token_row.used_at = now
        if user.email_verified_at is None:
            user.email_verified_at = now

        await record_audit_event(
            db,
            action="auth.email_verified",
            resource_type="user",
            resource_id=str(user.id),
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )


async def resend_verification_email(
    email: str,
    *,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
) -> ResendVerificationResponse:
    """Re-issue a single-use email verification token without leaking account existence."""
    normalized_email = _normalize_email(email)
    now = datetime.now(UTC)
    dev_token: str | None = None
    pending_send: tuple[str, str, str] | None = None

    async with db_session() as db:
        user = (
            await db.execute(select(User).where(User.email == normalized_email))
        ).scalar_one_or_none()
        if user is not None and user.is_active and user.email_verified_at is None:
            await db.execute(
                update(AuthToken)
                .where(
                    AuthToken.user_id == user.id,
                    AuthToken.purpose == "email_verification",
                    AuthToken.used_at.is_(None),
                )
                .values(used_at=now)
            )
            raw_token = generate_opaque_token(32)
            db.add(
                AuthToken(
                    user_id=user.id,
                    purpose="email_verification",
                    token_hash=hash_token(raw_token),
                    expires_at=now + timedelta(minutes=60),
                )
            )
            await record_audit_event(
                db,
                action="auth.verification_resent",
                resource_type="user",
                resource_id=str(user.id),
                actor_user_id=user.id,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            pending_send = (user.full_name, raw_token, user.preferred_ui_locale)
            if settings.app_env in ("development", "test"):
                dev_token = raw_token

    delivery_status: EmailDeliveryStatus = (
        "dev_bypass" if settings.app_env in ("development", "test") else "sent"
    )
    if pending_send is not None:
        delivery_status = await send_verification_email(
            settings=settings,
            to_email=normalized_email,
            full_name=pending_send[0],
            token=pending_send[1],
            locale=pending_send[2],
        )

    return ResendVerificationResponse(
        message=(
            "If an unverified account matches this email, "
            "a fresh verification code has been issued."
        ),
        email_delivery_status=delivery_status,
        dev_verification_token=dev_token,
    )


async def login_user(
    payload: LoginRequest,
    *,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
) -> tuple[LoginResponse, str | None, str | None]:
    """Authenticate credentials + optional MFA and issue a revocable server-side session."""
    normalized_email = _normalize_email(str(payload.email))
    now = datetime.now(UTC)

    async with db_session() as db:
        user = (
            await db.execute(select(User).where(User.email == normalized_email))
        ).scalar_one_or_none()

        if user is None or not user.is_active:
            await record_audit_event(
                db,
                action="auth.login_failed",
                resource_type="session",
                status="failure",
                ip_address=ip_address,
                user_agent=user_agent,
                details={"reason": "invalid_credentials"},
            )
            auth_error: Exception | None = UnauthorizedError("Invalid email or password.")
        elif user.locked_until is not None and user.locked_until > now:
            await record_audit_event(
                db,
                action="auth.login_locked",
                resource_type="user",
                resource_id=str(user.id),
                actor_user_id=user.id,
                status="denied",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            auth_error = AppError(
                code="account_temporarily_locked",
                title="Too Many Failed Attempts",
                detail="Account temporarily locked due to repeated failed logins. Try again later.",
                status_code=429,
            )
        elif not verify_password(payload.password, user.password_hash):
            user.failed_login_count += 1
            if user.failed_login_count >= MAX_CONSECUTIVE_LOGIN_FAILURES:
                user.locked_until = now + timedelta(minutes=ACCOUNT_LOCKOUT_MINUTES)
            await record_audit_event(
                db,
                action="auth.login_failed",
                resource_type="user",
                resource_id=str(user.id),
                actor_user_id=user.id,
                status="failure",
                ip_address=ip_address,
                user_agent=user_agent,
                details={"failed_count": user.failed_login_count},
            )
            auth_error = UnauthorizedError("Invalid email or password.")
        else:
            auth_error = None
            # Enforce TOTP MFA or single-use recovery code if enabled
            if user.mfa_enabled:
                if not payload.mfa_code:
                    return LoginResponse(status="mfa_required"), None, None

                secret = decrypt_secret(
                    user.mfa_secret_encrypted or "",
                    master_secret=settings.secret_key.get_secret_value(),
                )
                code_clean = payload.mfa_code.strip()
                totp_ok = verify_totp_code(secret=secret, code=code_clean)
                recovery_ok = False
                if not totp_ok:
                    candidate_hash = hash_token(code_clean.upper())
                    if candidate_hash in user.mfa_recovery_code_hashes:
                        user.mfa_recovery_code_hashes = [
                            h for h in user.mfa_recovery_code_hashes if h != candidate_hash
                        ]
                        recovery_ok = True

                if not totp_ok and not recovery_ok:
                    await record_audit_event(
                        db,
                        action="auth.mfa_failed",
                        resource_type="user",
                        resource_id=str(user.id),
                        actor_user_id=user.id,
                        status="failure",
                        ip_address=ip_address,
                        user_agent=user_agent,
                    )
                    auth_error = UnauthorizedError("Invalid multi-factor authentication code.")

            if auth_error is None:
                user.failed_login_count = 0
                user.locked_until = None
                user.last_login_at = now

                # Resolve user's default active organization (if any) under user RLS scope
                await apply_rls_context(db, user_id=user.id)
                membership = (
                    await db.execute(
                        select(OrganizationMembership)
                        .where(
                            OrganizationMembership.user_id == user.id,
                            OrganizationMembership.status == "active",
                        )
                        .order_by(OrganizationMembership.created_at.asc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                active_org_id = membership.organization_id if membership else None

                raw_session_token = generate_opaque_token(32)
                raw_csrf_token = generate_opaque_token(24)

                session_row = Session(
                    user_id=user.id,
                    active_organization_id=active_org_id,
                    token_hash=hash_token(raw_session_token),
                    csrf_token_hash=hash_token(raw_csrf_token),
                    ip_address=ip_address,
                    user_agent=user_agent,
                    step_up_verified_at=now,
                    expires_at=now + timedelta(minutes=settings.session_ttl_minutes),
                )
                db.add(session_row)
                await db.flush()

                if active_org_id is not None:
                    await apply_rls_context(db, user_id=user.id, organization_id=active_org_id)

                await record_audit_event(
                    db,
                    action="auth.login_success",
                    resource_type="session",
                    resource_id=str(session_row.id),
                    organization_id=active_org_id,
                    actor_user_id=user.id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details={"mfa_used": user.mfa_enabled},
                )

                return (
                    LoginResponse(
                        status="authenticated",
                        csrf_token=raw_csrf_token,
                        user_id=user.id,
                        active_organization_id=active_org_id,
                    ),
                    raw_session_token,
                    raw_csrf_token,
                )

    assert auth_error is not None
    raise auth_error


async def logout_session(
    *,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    ip_address: str | None,
    user_agent: str | None,
    revoke_all: bool = False,
) -> None:
    """Revoke the current session (or all sessions for this user) immediately."""
    now = datetime.now(UTC)
    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        if revoke_all:
            await db.execute(
                update(Session)
                .where(Session.user_id == user_id, Session.revoked_at.is_(None))
                .values(revoked_at=now, revoked_reason="logout_all")
            )
            action = "auth.logout_all"
        else:
            await db.execute(
                update(Session)
                .where(Session.id == session_id, Session.revoked_at.is_(None))
                .values(revoked_at=now, revoked_reason="logout")
            )
            action = "auth.logout"

        await record_audit_event(
            db,
            action=action,
            resource_type="session",
            resource_id=str(session_id),
            organization_id=organization_id,
            actor_user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )


async def request_password_reset(
    email: str,
    *,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
) -> PasswordResetRequestResponse:
    """Issue a single-use password reset token without leaking account existence."""
    normalized = _normalize_email(email)
    dev_token: str | None = None
    pending_reset: tuple[str, str, str] | None = None
    now = datetime.now(UTC)

    async with db_session() as db:
        user = (await db.execute(select(User).where(User.email == normalized))).scalar_one_or_none()
        if user is not None and user.is_active:
            raw_token = generate_opaque_token(32)
            db.add(
                AuthToken(
                    user_id=user.id,
                    purpose="password_reset",
                    token_hash=hash_token(raw_token),
                    expires_at=now + timedelta(minutes=30),
                )
            )
            await record_audit_event(
                db,
                action="auth.password_reset_requested",
                resource_type="user",
                resource_id=str(user.id),
                actor_user_id=user.id,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            pending_reset = (user.full_name, raw_token, user.preferred_ui_locale)
            if settings.app_env in ("development", "test"):
                dev_token = raw_token

    delivery_status: EmailDeliveryStatus = (
        "dev_bypass" if settings.app_env in ("development", "test") else "sent"
    )
    if pending_reset is not None:
        delivery_status = await send_password_reset_email(
            settings=settings,
            to_email=normalized,
            full_name=pending_reset[0],
            token=pending_reset[1],
            locale=pending_reset[2],
        )

    return PasswordResetRequestResponse(
        message="If an account exists for that email, recovery instructions have been issued.",
        email_delivery_status=delivery_status,
        dev_reset_token=dev_token,
    )


async def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    *,
    ip_address: str | None,
    user_agent: str | None,
) -> None:
    """Validate single-use reset token, update Argon2id hash, and revoke ALL active sessions."""
    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise AppError(
            code="weak_password",
            title="Weak Password",
            detail=str(exc),
            status_code=422,
        ) from exc

    digest = hash_token(payload.token.strip())
    now = datetime.now(UTC)

    async with db_session() as db:
        token_row = (
            await db.execute(
                select(AuthToken).where(
                    AuthToken.token_hash == digest,
                    AuthToken.purpose == "password_reset",
                )
            )
        ).scalar_one_or_none()
        if token_row is None or token_row.used_at is not None or token_row.expires_at <= now:
            raise AppError(
                code="invalid_or_expired_token",
                title="Invalid Recovery Token",
                detail="The password recovery token is invalid, expired, or already used.",
                status_code=400,
            )

        user = (await db.execute(select(User).where(User.id == token_row.user_id))).scalar_one()
        token_row.used_at = now
        user.password_hash = hash_password(payload.new_password)
        user.failed_login_count = 0
        user.locked_until = None

        # Revoke all existing sessions immediately so stolen sessions cannot survive a reset
        await db.execute(
            update(Session)
            .where(Session.user_id == user.id, Session.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason="password_reset")
        )
        await record_audit_event(
            db,
            action="auth.password_reset_completed",
            resource_type="user",
            resource_id=str(user.id),
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )


async def setup_mfa(
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
) -> MfaSetupResponse:
    """Generate encrypted TOTP secret and single-use recovery codes (not active until confirmed)."""
    secret = generate_totp_secret()
    recovery_codes = [
        f"{secrets.token_hex(3).upper()}-{secrets.token_hex(2).upper()}" for _ in range(8)
    ]
    recovery_hashes = [hash_token(code) for code in recovery_codes]

    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
        user.mfa_secret_encrypted = encrypt_secret(
            secret, master_secret=settings.secret_key.get_secret_value()
        )
        user.mfa_recovery_code_hashes = recovery_hashes
        uri = build_totp_provisioning_uri(secret=secret, account_email=user.email)
        await record_audit_event(
            db,
            action="auth.mfa_setup_initiated",
            resource_type="user",
            resource_id=str(user.id),
            organization_id=organization_id,
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    return MfaSetupResponse(
        secret=secret,
        provisioning_uri=uri,
        recovery_codes=recovery_codes,
    )


async def confirm_mfa(
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    code: str,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
) -> None:
    """Verify first TOTP code and activate MFA on the user account."""
    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
        if not user.mfa_secret_encrypted:
            raise AppError(
                code="mfa_not_initialized",
                title="MFA Not Initialized",
                detail="Start MFA setup before confirming a verification code.",
                status_code=400,
            )
        secret = decrypt_secret(
            user.mfa_secret_encrypted,
            master_secret=settings.secret_key.get_secret_value(),
        )
        if not verify_totp_code(secret=secret, code=code):
            raise AppError(
                code="invalid_mfa_code",
                title="Invalid MFA Code",
                detail="The provided 6-digit verification code is invalid.",
                status_code=400,
            )
        user.mfa_enabled = True
        await record_audit_event(
            db,
            action="auth.mfa_enabled",
            resource_type="user",
            resource_id=str(user.id),
            organization_id=organization_id,
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )


async def disable_mfa(
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    ip_address: str | None,
    user_agent: str | None,
) -> None:
    """Disable MFA after step-up authentication verification."""
    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
        user.mfa_enabled = False
        user.mfa_secret_encrypted = None
        user.mfa_recovery_code_hashes = []
        await record_audit_event(
            db,
            action="auth.mfa_disabled",
            resource_type="user",
            resource_id=str(user.id),
            organization_id=organization_id,
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )


async def verify_step_up(
    payload: StepUpRequest,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
) -> StepUpResponse:
    """Re-verify password or TOTP MFA to unlock sensitive actions for a short window."""
    now = datetime.now(UTC)
    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
        verified = False
        if payload.password and verify_password(payload.password, user.password_hash):
            verified = True
        elif payload.mfa_code and user.mfa_enabled and user.mfa_secret_encrypted:
            secret = decrypt_secret(
                user.mfa_secret_encrypted,
                master_secret=settings.secret_key.get_secret_value(),
            )
            verified = verify_totp_code(secret=secret, code=payload.mfa_code)

        if not verified:
            await record_audit_event(
                db,
                action="auth.step_up_failed",
                resource_type="session",
                resource_id=str(session_id),
                organization_id=organization_id,
                actor_user_id=user_id,
                status="failure",
                ip_address=ip_address,
                user_agent=user_agent,
            )
        else:
            await db.execute(
                update(Session).where(Session.id == session_id).values(step_up_verified_at=now)
            )
            await record_audit_event(
                db,
                action="auth.step_up_verified",
                resource_type="session",
                resource_id=str(session_id),
                organization_id=organization_id,
                actor_user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
            )

    if not verified:
        raise UnauthorizedError("Re-authentication failed.")

    return StepUpResponse(verified=True, valid_for_minutes=settings.step_up_ttl_minutes)


async def get_auth_me(
    *,
    user_id: uuid.UUID,
    active_organization_id: uuid.UUID | None,
    active_role_slug: str | None,
    permissions: frozenset[str],
    step_up_active: bool,
) -> AuthMeResponse:
    """Load global profile and all active organization memberships for the current user."""
    async with db_session(user_id=user_id, organization_id=active_organization_id) as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
        memberships_rows = (
            (
                await db.execute(
                    select(OrganizationMembership)
                    .options(
                        selectinload(OrganizationMembership.organization),
                        selectinload(OrganizationMembership.role),
                    )
                    .where(
                        OrganizationMembership.user_id == user_id,
                        OrganizationMembership.status == "active",
                    )
                    .order_by(OrganizationMembership.created_at.asc())
                )
            )
            .scalars()
            .all()
        )

        memberships = [
            MembershipSummary(
                membership_id=m.id,
                organization_id=m.organization_id,
                organization_name=m.organization.name,
                organization_slug=m.organization.slug,
                role_slug=m.role.slug,
                role_name=m.role.name,
                all_branches=m.all_branches,
                status=m.status,
            )
            for m in memberships_rows
        ]

        return AuthMeResponse(
            user=UserProfileResponse(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                phone_number=user.phone_number,
                email_verified=user.email_verified_at is not None,
                preferred_ui_locale=user.preferred_ui_locale,
                preferred_ai_locale=user.preferred_ai_locale,
                country=user.country,
                timezone=user.timezone,
                mfa_enabled=user.mfa_enabled,
            ),
            active_organization_id=active_organization_id,
            active_role_slug=active_role_slug,
            permissions=sorted(permissions),
            step_up_active=step_up_active,
            memberships=memberships,
        )


async def switch_active_organization(
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    target_organization_id: uuid.UUID,
    ip_address: str | None,
    user_agent: str | None,
) -> uuid.UUID:
    """Switch active organization only after confirming active membership in target tenant."""
    async with db_session(user_id=user_id) as db:
        membership = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == user_id,
                    OrganizationMembership.organization_id == target_organization_id,
                    OrganizationMembership.status == "active",
                )
            )
        ).scalar_one_or_none()

        if membership is None:
            await record_audit_event(
                db,
                action="auth.org_switch_denied",
                resource_type="organization",
                resource_id=str(target_organization_id),
                actor_user_id=user_id,
                status="denied",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            switched = False
        else:
            await apply_rls_context(db, user_id=user_id, organization_id=target_organization_id)
            await db.execute(
                update(Session)
                .where(Session.id == session_id)
                .values(active_organization_id=target_organization_id)
            )
            await record_audit_event(
                db,
                action="auth.org_switched",
                resource_type="organization",
                resource_id=str(target_organization_id),
                organization_id=target_organization_id,
                actor_user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            switched = True

    if not switched:
        raise ForbiddenError("You do not hold an active membership in this organization.")
    return target_organization_id


async def update_my_profile(
    payload: ProfileUpdateRequest,
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    ip_address: str | None,
    user_agent: str | None,
) -> UserProfileResponse:
    """Update authenticated user's personal profile details."""
    updates = payload.model_dump(exclude_unset=True)
    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
        for field, value in updates.items():
            if field == "phone_number" and isinstance(value, str):
                value = value.strip() or None
            setattr(user, field, value)
        await record_audit_event(
            db,
            action="auth.profile_updated",
            resource_type="user",
            resource_id=str(user.id),
            organization_id=organization_id,
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            details={"updated_fields": sorted(updates.keys())},
        )
        await db.flush()
        return UserProfileResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone_number=user.phone_number,
            email_verified=user.email_verified_at is not None,
            preferred_ui_locale=user.preferred_ui_locale,
            preferred_ai_locale=user.preferred_ai_locale,
            country=user.country,
            timezone=user.timezone,
            mfa_enabled=user.mfa_enabled,
        )


async def change_password(
    payload: PasswordChangeRequest,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    ip_address: str | None,
    user_agent: str | None,
) -> dict[str, object]:
    """Verify current password, update Argon2id hash, and optionally revoke other sessions."""
    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise AppError(
            code="weak_password",
            title="Weak Password",
            detail=str(exc),
            status_code=422,
        ) from exc
    now = datetime.now(UTC)
    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
        if not verify_password(payload.current_password, user.password_hash):
            await record_audit_event(
                db,
                action="auth.password_change_failed",
                resource_type="user",
                resource_id=str(user.id),
                organization_id=organization_id,
                actor_user_id=user.id,
                status="failure",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise UnauthorizedError("Le mot de passe actuel est incorrect.")

        user.password_hash = hash_password(payload.new_password)
        revoked_count = 0
        if payload.revoke_other_sessions:
            other_sessions = (
                await db.execute(
                    select(Session).where(
                        Session.user_id == user.id,
                        Session.id != session_id,
                        Session.revoked_at.is_(None),
                    )
                )
            ).scalars().all()
            for sess in other_sessions:
                sess.revoked_at = now
                sess.revoked_reason = "password_changed"
                revoked_count += 1

        await record_audit_event(
            db,
            action="auth.password_changed",
            resource_type="user",
            resource_id=str(user.id),
            organization_id=organization_id,
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            details={"other_sessions_revoked": revoked_count},
        )
    return {"status": "password_changed", "other_sessions_revoked": revoked_count}


async def list_active_sessions(
    *,
    user_id: uuid.UUID,
    current_session_id: uuid.UUID,
) -> list[ActiveSessionResponse]:
    """List non-revoked, non-expired sessions for the authenticated user."""
    now = datetime.now(UTC)
    async with db_session(user_id=user_id) as db:
        rows = (
            await db.execute(
                select(Session)
                .where(
                    Session.user_id == user_id,
                    Session.revoked_at.is_(None),
                    Session.expires_at > now,
                )
                .order_by(Session.updated_at.desc())
                .limit(20)
            )
        ).scalars().all()
        return [
            ActiveSessionResponse(
                id=s.id,
                ip_address=s.ip_address,
                user_agent=s.user_agent,
                created_at=s.created_at,
                last_seen_at=s.updated_at,
                is_current=(s.id == current_session_id),
            )
            for s in rows
        ]


async def revoke_single_session(
    *,
    target_session_id: uuid.UUID,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    ip_address: str | None,
    user_agent: str | None,
) -> None:
    """Revoke one active session belonging strictly to the authenticated user."""
    now = datetime.now(UTC)
    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        sess = (
            await db.execute(
                select(Session).where(
                    Session.id == target_session_id,
                    Session.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if sess is None:
            raise AppError(
                code="session_not_found",
                title="Session Not Found",
                detail="Session does not exist for your account.",
                status_code=404,
            )
        sess.revoked_at = now
        sess.revoked_reason = "user_revoked_device"
        await record_audit_event(
            db,
            action="auth.session_revoked",
            resource_type="session",
            resource_id=str(sess.id),
            organization_id=organization_id,
            actor_user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )


async def delete_my_account(
    payload: DeleteAccountRequest,
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
) -> DeleteAccountResponse:
    """Permanently deactivate & anonymize the authenticated account (Law 09-08 / GDPR safe).

    Preserves immutable accounting/audit trails while revoking all sessions, stripping PII,
    and releasing the user's email address cleanly.
    """
    now = datetime.now(UTC)
    async with db_session(user_id=user_id, organization_id=organization_id) as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
        if not verify_password(payload.confirm_password, user.password_hash):
            await record_audit_event(
                db,
                action="auth.account_delete_failed",
                resource_type="user",
                resource_id=str(user.id),
                organization_id=organization_id,
                actor_user_id=user.id,
                status="failure",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise UnauthorizedError("Mot de passe incorrect — suppression annulée.")

        if user.mfa_enabled:
            if not payload.mfa_code or not user.mfa_secret_encrypted:
                raise UnauthorizedError(
                    "Code de double authentification (MFA) requis pour supprimer le compte."
                )
            secret = decrypt_secret(
                user.mfa_secret_encrypted,
                master_secret=settings.secret_key.get_secret_value(),
            )
            if not verify_totp_code(secret=secret, code=payload.mfa_code):
                raise UnauthorizedError("Code MFA invalide — suppression annulée.")

        # Revoke all active sessions
        active_sessions = (
            await db.execute(
                select(Session).where(
                    Session.user_id == user.id,
                    Session.revoked_at.is_(None),
                )
            )
        ).scalars().all()
        for sess in active_sessions:
            sess.revoked_at = now
            sess.revoked_reason = "account_deleted"

        # Revoke user memberships cleanly under each org's RLS scope
        memberships = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == user.id,
                    OrganizationMembership.status == "active",
                )
            )
        ).scalars().all()
        for mem in memberships:
            await apply_rls_context(db, user_id=user.id, organization_id=mem.organization_id)
            mem.status = "revoked"
            mem.revoked_at = now
            mem.token_version += 1
            await db.flush()
        if organization_id is not None:
            await apply_rls_context(db, user_id=user.id, organization_id=organization_id)

        # Anonymize user identity cleanly & disable login
        user.is_active = False
        user.email = f"deleted+{user.id.hex}@deleted.caffea.local"
        user.full_name = "Compte supprimé"
        user.phone_number = None
        user.mfa_enabled = False
        user.mfa_secret_encrypted = None
        user.mfa_recovery_code_hashes = []
        user.password_hash = hash_password(secrets.token_urlsafe(32))

        await record_audit_event(
            db,
            action="auth.account_deleted",
            resource_type="user",
            resource_id=str(user.id),
            organization_id=organization_id,
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "sessions_revoked": len(active_sessions),
                "memberships_revoked": len(memberships),
            },
        )

    return DeleteAccountResponse(
        status="deleted",
        message=(
            "Votre compte a été définitivement supprimé et toutes vos sessions ont été "
            "déconnectées."
        ),
        sessions_revoked=len(active_sessions),
    )
