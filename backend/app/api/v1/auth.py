"""Authentication, email verification, MFA, step-up auth, and organization-switch routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.dependencies import (
    AuthPrincipal,
    extract_client_meta,
    get_current_principal,
    get_rate_limiter,
    require_step_up,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.schemas.phase2 import (
    ActiveSessionResponse,
    AuthMeResponse,
    DeleteAccountRequest,
    DeleteAccountResponse,
    LoginRequest,
    LoginResponse,
    MfaConfirmRequest,
    MfaSetupResponse,
    PasswordChangeRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequestPayload,
    PasswordResetRequestResponse,
    ProfileUpdateRequest,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResendVerificationResponse,
    StepUpRequest,
    StepUpResponse,
    SwitchOrganizationRequest,
    UserProfileResponse,
    VerifyEmailRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["authentication"])


def _set_auth_cookies(
    response: Response,
    *,
    session_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    max_age = settings.session_ttl_minutes * 60
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        max_age=max_age,
        path="/",
    )
    # Readable CSRF cookie paired with X-CSRF-Token header check on mutations
    response.set_cookie(
        key="aci_csrf",
        value=csrf_token,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response, *, settings: Settings) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key="aci_csrf", path="/")


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> RegisterResponse:
    ip, ua = extract_client_meta(request)
    allowed, _ = await get_rate_limiter().check_and_increment(
        key=f"register:{ip or 'unknown'}",
        limit=10,
        window_seconds=300,
    )
    if not allowed:
        raise AppError(
            code="rate_limit_exceeded",
            title="Too Many Requests",
            detail="Too many registration attempts. Please try again shortly.",
            status_code=429,
        )
    return await auth_service.register_owner(
        payload, settings=settings, ip_address=ip, user_agent=ua
    )


@router.post("/verify-email", status_code=status.HTTP_200_OK)
async def verify_email(payload: VerifyEmailRequest, request: Request) -> dict[str, str]:
    ip, ua = extract_client_meta(request)
    allowed, _ = await get_rate_limiter().check_and_increment(
        key=f"verify-email:{ip or 'unknown'}",
        limit=15,
        window_seconds=300,
    )
    if not allowed:
        raise AppError(
            code="rate_limit_exceeded",
            title="Too Many Attempts",
            detail="Too many verification attempts. Please wait a few minutes.",
            status_code=429,
        )
    await auth_service.verify_email_token(payload.token, ip_address=ip, user_agent=ua)
    return {"status": "verified"}


@router.post(
    "/verify-email/resend",
    response_model=ResendVerificationResponse,
    status_code=status.HTTP_200_OK,
)
async def resend_verification_email(
    payload: ResendVerificationRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> ResendVerificationResponse:
    ip, ua = extract_client_meta(request)
    allowed, _ = await get_rate_limiter().check_and_increment(
        key=f"verify-resend:{ip or 'unknown'}:{str(payload.email).lower()}",
        limit=5,
        window_seconds=300,
    )
    if not allowed:
        raise AppError(
            code="rate_limit_exceeded",
            title="Too Many Requests",
            detail="Please wait before requesting another verification code.",
            status_code=429,
        )
    return await auth_service.resend_verification_email(
        str(payload.email), settings=settings, ip_address=ip, user_agent=ua
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    ip, ua = extract_client_meta(request)
    allowed, _ = await get_rate_limiter().check_and_increment(
        key=f"login:{ip or 'unknown'}:{str(payload.email).lower()}",
        limit=12,
        window_seconds=300,
    )
    if not allowed:
        raise AppError(
            code="rate_limit_exceeded",
            title="Too Many Login Attempts",
            detail="Too many authentication attempts. Please wait before retrying.",
            status_code=429,
        )

    result, raw_session, raw_csrf = await auth_service.login_user(
        payload, settings=settings, ip_address=ip, user_agent=ua
    )
    if raw_session and raw_csrf:
        _set_auth_cookies(
            response, session_token=raw_session, csrf_token=raw_csrf, settings=settings
        )
    return result


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    response: Response,
    principal: AuthPrincipal = Depends(get_current_principal),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    await auth_service.logout_session(
        session_id=principal.session_id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
        revoke_all=False,
    )
    _clear_auth_cookies(response, settings=settings)
    return {"status": "logged_out"}


@router.post("/logout-all", status_code=status.HTTP_200_OK)
async def logout_all(
    response: Response,
    principal: AuthPrincipal = Depends(get_current_principal),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    await auth_service.logout_session(
        session_id=principal.session_id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
        revoke_all=True,
    )
    _clear_auth_cookies(response, settings=settings)
    return {"status": "all_sessions_revoked"}


@router.post("/password-reset/request", response_model=PasswordResetRequestResponse)
async def password_reset_request(
    payload: PasswordResetRequestPayload,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> PasswordResetRequestResponse:
    ip, ua = extract_client_meta(request)
    allowed, _ = await get_rate_limiter().check_and_increment(
        key=f"pwreset:{ip or 'unknown'}",
        limit=8,
        window_seconds=300,
    )
    if not allowed:
        raise AppError(
            code="rate_limit_exceeded",
            title="Too Many Requests",
            detail="Too many password reset requests. Please try again later.",
            status_code=429,
        )
    return await auth_service.request_password_reset(
        str(payload.email), settings=settings, ip_address=ip, user_agent=ua
    )


@router.post("/password-reset/confirm", status_code=status.HTTP_200_OK)
async def password_reset_confirm(
    payload: PasswordResetConfirmRequest,
    request: Request,
) -> dict[str, str]:
    ip, ua = extract_client_meta(request)
    await auth_service.confirm_password_reset(payload, ip_address=ip, user_agent=ua)
    return {"status": "password_updated_and_sessions_revoked"}


@router.post("/step-up", response_model=StepUpResponse)
async def step_up(
    payload: StepUpRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    settings: Settings = Depends(get_settings),
) -> StepUpResponse:
    return await auth_service.verify_step_up(
        payload,
        user_id=principal.user_id,
        session_id=principal.session_id,
        organization_id=principal.organization_id,
        settings=settings,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )


@router.post("/mfa/setup", response_model=MfaSetupResponse)
async def mfa_setup(
    principal: AuthPrincipal = Depends(get_current_principal),
    settings: Settings = Depends(get_settings),
) -> MfaSetupResponse:
    return await auth_service.setup_mfa(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        settings=settings,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )


@router.post("/mfa/confirm", status_code=status.HTTP_200_OK)
async def mfa_confirm(
    payload: MfaConfirmRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    await auth_service.confirm_mfa(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        code=payload.code,
        settings=settings,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )
    return {"status": "mfa_enabled"}


@router.post("/mfa/disable", status_code=status.HTTP_200_OK)
async def mfa_disable(
    principal: AuthPrincipal = Depends(require_step_up),
) -> dict[str, str]:
    await auth_service.disable_mfa(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )
    return {"status": "mfa_disabled"}


@router.get("/me", response_model=AuthMeResponse)
async def auth_me(
    principal: AuthPrincipal = Depends(get_current_principal),
) -> AuthMeResponse:
    return await auth_service.get_auth_me(
        user_id=principal.user_id,
        active_organization_id=principal.organization_id,
        active_role_slug=principal.role_slug,
        permissions=principal.permissions,
        step_up_active=principal.step_up_active,
    )


@router.post("/switch-organization", status_code=status.HTTP_200_OK)
async def switch_organization(
    payload: SwitchOrganizationRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> dict[str, str]:
    org_id = await auth_service.switch_active_organization(
        user_id=principal.user_id,
        session_id=principal.session_id,
        target_organization_id=payload.organization_id,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )
    return {"active_organization_id": str(org_id)}


@router.patch("/me", response_model=UserProfileResponse)
async def update_my_profile(
    payload: ProfileUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> UserProfileResponse:
    return await auth_service.update_my_profile(
        payload,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )


@router.post("/change-password", status_code=status.HTTP_200_OK)
async def change_password(
    payload: PasswordChangeRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> dict[str, object]:
    return await auth_service.change_password(
        payload,
        user_id=principal.user_id,
        session_id=principal.session_id,
        organization_id=principal.organization_id,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )


@router.get("/sessions", response_model=list[ActiveSessionResponse])
async def list_active_sessions(
    principal: AuthPrincipal = Depends(get_current_principal),
) -> list[ActiveSessionResponse]:
    return await auth_service.list_active_sessions(
        user_id=principal.user_id,
        current_session_id=principal.session_id,
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_200_OK)
async def revoke_session(
    session_id: uuid.UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> dict[str, str]:
    await auth_service.revoke_single_session(
        target_session_id=session_id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )
    return {"status": "revoked"}


@router.post("/delete-account", response_model=DeleteAccountResponse)
async def delete_account(
    payload: DeleteAccountRequest,
    response: Response,
    principal: AuthPrincipal = Depends(get_current_principal),
    settings: Settings = Depends(get_settings),
) -> DeleteAccountResponse:
    result = await auth_service.delete_my_account(
        payload,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        settings=settings,
        ip_address=principal.ip_address,
        user_agent=principal.user_agent,
    )
    _clear_auth_cookies(response, settings=settings)
    return result
