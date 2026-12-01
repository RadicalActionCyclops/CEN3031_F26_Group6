import json
import logging
import secrets
import smtplib
import ssl
from dataclasses import dataclass
from datetime import timedelta
from email.message import EmailMessage
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    as_utc,
    generate_token,
    hash_password,
    hash_token,
    utc_now,
    verify_password,
)
from app.features.auth.models import (
    AccountStatus,
    AuthSession,
    AffiliationStatus,
    AffiliationType,
    EmailVerificationCode,
    User,
)
from app.features.auth.schemas import LoginRequest, UserRegistration


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RegistrationResult:
    user: User
    verification_code: str


@dataclass(frozen=True)
class SessionResult:
    user: User
    session_token: str
    csrf_token: str


def ensure_development_auth_available(settings: Settings) -> None:
    if not settings.development_auth_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Local development authentication is unavailable",
        )


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _verified_smtp_tls_context() -> ssl.SSLContext:
    """Return a TLS client context with CA and hostname verification enabled."""
    context = ssl.create_default_context(purpose=ssl.Purpose.SERVER_AUTH)
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def register_user(
    database: Session,
    registration: UserRegistration,
    settings: Settings,
) -> RegistrationResult:
    ensure_development_auth_available(settings)
    email = normalize_email(str(registration.email))

    existing_user = database.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=email,
        display_name=registration.display_name,
        password_hash=hash_password(registration.password),
        affiliation=registration.affiliation,
    )
    database.add(user)
    try:
        database.flush()
    except IntegrityError as exc:
        database.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc

    code = issue_verification_code(database, user, settings, enforce_limits=False)
    database.refresh(user)
    return RegistrationResult(user=user, verification_code=code)


def generate_verification_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def deliver_verification_email(email: str, code: str, settings: Settings) -> None:
    message = {
        "to": email,
        "subject": "Verify your SwampSpace email",
        "verification_code": code,
        "verification_path": "/api/auth/verify-email",
    }

    if settings.email_delivery == "file":
        outbox = Path(settings.email_outbox_path)
        outbox.parent.mkdir(parents=True, exist_ok=True)
        with outbox.open("a", encoding="utf-8") as outbox_file:
            outbox_file.write(json.dumps(message) + "\n")
        return

    if settings.email_delivery == "smtp":
        if not settings.smtp_host or not settings.smtp_from_address:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMTP email delivery is not configured",
            )
        has_username = bool(settings.smtp_username)
        has_password = bool(
            settings.smtp_password
            and settings.smtp_password.get_secret_value()
        )
        if has_username != has_password:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMTP authentication is incompletely configured",
            )
        if has_username and not settings.smtp_use_tls:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authenticated SMTP requires TLS",
            )
        email_message = EmailMessage()
        email_message["Subject"] = "Your SwampSpace verification code"
        email_message["From"] = settings.smtp_from_address
        email_message["To"] = email
        email_message.set_content(
            "Your SwampSpace verification code is "
            f"{code}. It expires in {settings.verification_code_lifetime_minutes} "
            "minutes. This class-project verification is not official UF "
            "enrollment verification."
        )
        try:
            with smtplib.SMTP(
                settings.smtp_host, settings.smtp_port, timeout=15
            ) as smtp:
                if settings.smtp_use_tls:
                    smtp.ehlo()
                    smtp.starttls(context=_verified_smtp_tls_context())
                    smtp.ehlo()
                if has_username and settings.smtp_password:
                    smtp.login(
                        settings.smtp_username,
                        settings.smtp_password.get_secret_value(),
                    )
                smtp.send_message(email_message)
        except (OSError, smtplib.SMTPException) as exc:
            logger.exception("Verification email delivery failed")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Verification email could not be delivered",
            ) from exc
        return

    if settings.environment == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Console email delivery is disabled in production",
        )
    logger.warning("Development verification message: %s", json.dumps(message))


def issue_verification_code(
    database: Session,
    user: User,
    settings: Settings,
    *,
    enforce_limits: bool = True,
) -> str:
    now = utc_now()
    existing_codes = database.scalars(
        select(EmailVerificationCode)
        .where(EmailVerificationCode.user_id == user.id)
        .order_by(EmailVerificationCode.created_at.desc())
    ).all()

    if enforce_limits and existing_codes:
        latest = existing_codes[0]
        seconds_since_latest = (now - as_utc(latest.created_at)).total_seconds()
        if seconds_since_latest < settings.verification_resend_cooldown_seconds:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Wait before requesting another verification code",
            )
        sent_last_hour = sum(
            1
            for record in existing_codes
            if as_utc(record.created_at) >= now - timedelta(hours=1)
        )
        if sent_last_hour >= settings.verification_resend_hourly_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Verification code request limit reached",
            )

    for record in existing_codes:
        if record.used_at is None and record.invalidated_at is None:
            record.invalidated_at = now

    code = generate_verification_code()
    database.add(
        EmailVerificationCode(
            user_id=user.id,
            code_hash=hash_token(code, settings),
            expires_at=now
            + timedelta(minutes=settings.verification_code_lifetime_minutes),
        )
    )
    try:
        database.flush()
        deliver_verification_email(user.email, code, settings)
        database.commit()
    except Exception:
        database.rollback()
        raise
    return code


def resend_verification_code(
    database: Session,
    email: str,
    settings: Settings,
) -> None:
    ensure_development_auth_available(settings)
    user = database.scalar(
        select(User).where(User.email == normalize_email(email))
    )
    if user is None or user.email_verified:
        return
    issue_verification_code(database, user, settings)


def authenticate_user(
    database: Session,
    login: LoginRequest,
    settings: Settings,
) -> User:
    ensure_development_auth_available(settings)
    email = normalize_email(str(login.email))
    user = database.scalar(select(User).where(User.email == email))

    if user is None or not verify_password(login.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if user.account_status == AccountStatus.DISABLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is disabled",
        )
    return user


def create_session(
    database: Session,
    user: User,
    settings: Settings,
) -> SessionResult:
    session_token = generate_token()
    csrf_token = generate_token()
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_token(session_token, settings),
        csrf_token_hash=hash_token(csrf_token, settings),
        expires_at=utc_now() + timedelta(minutes=settings.session_lifetime_minutes),
    )
    database.add(session)
    database.commit()
    return SessionResult(
        user=user,
        session_token=session_token,
        csrf_token=csrf_token,
    )


def login_user(
    database: Session,
    login: LoginRequest,
    settings: Settings,
) -> SessionResult:
    user = authenticate_user(database, login, settings)
    return create_session(database, user, settings)


def invalidate_session(
    database: Session,
    raw_session_token: str | None,
    settings: Settings,
) -> None:
    if not raw_session_token:
        return
    session = database.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(raw_session_token, settings)
        )
    )
    if session is not None and session.invalidated_at is None:
        session.invalidated_at = utc_now()
        database.commit()


def verify_email_code(
    database: Session,
    email: str,
    code: str,
    settings: Settings,
) -> User:
    ensure_development_auth_available(settings)
    user = database.scalar(
        select(User).where(User.email == normalize_email(email))
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code is invalid or expired",
        )
    verification = database.scalar(
        select(EmailVerificationCode)
        .where(EmailVerificationCode.user_id == user.id)
        .order_by(EmailVerificationCode.created_at.desc())
    )
    if (
        verification is None
        or verification.used_at is not None
        or verification.invalidated_at is not None
        or verification.failed_attempts >= settings.verification_code_max_attempts
        or as_utc(verification.expires_at) <= utc_now()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code is invalid or expired",
        )

    if not secrets.compare_digest(
        verification.code_hash, hash_token(code, settings)
    ):
        verification.failed_attempts += 1
        if verification.failed_attempts >= settings.verification_code_max_attempts:
            verification.invalidated_at = utc_now()
        database.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code is invalid or expired",
        )

    now = utc_now()
    verification.used_at = now
    user.email_verified = True
    user.email_verified_at = now
    if user.affiliation == AffiliationType.STUDENT:
        user.account_status = AccountStatus.ACTIVE
        user.affiliation_status = AffiliationStatus.VERIFIED
    else:
        user.account_status = AccountStatus.PENDING
        user.affiliation_status = AffiliationStatus.UNVERIFIED
    database.commit()
    database.refresh(user)
    return user
