import json
import stat
from collections.abc import Generator
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import (
    Base,
    create_database_engine,
    create_session_factory,
    get_db,
)
from app.core.security import hash_password
from app.features.auth.models import (
    AccountStatus,
    AffiliationStatus,
    AffiliationType,
    EmailVerificationCode,
    User,
    UserRole,
)
from app.features.verification.models import AlumniVerificationRequest
from app.features.verification import service as verification_service
from app.main import create_app

import os

PASSWORD = "correct horse battery staple"
PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


@dataclass
class VerificationContext:
    client: TestClient
    session_factory: sessionmaker[Session]
    settings: Settings


@pytest.fixture
def verification_context(tmp_path) -> Generator[VerificationContext, None, None]:
    settings = Settings(
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'verification.sqlite3'}",
        secret_key="test-only-secret-that-is-not-used-outside-pytest",
        email_delivery="file",
        email_outbox_path=str(tmp_path / "outbox.jsonl"),
        alumni_evidence_directory=str(tmp_path / "private-evidence"),
        verification_resend_cooldown_seconds=0,
        verification_resend_hourly_limit=3,
        alumni_resubmission_cooldown_hours=0,
    )
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    Base.metadata.create_all(engine)
    application = create_app(settings=settings, database_engine=engine)

    def override_database() -> Generator[Session, None, None]:
        with session_factory() as database:
            yield database

    application.dependency_overrides[get_db] = override_database
    application.dependency_overrides[get_settings] = lambda: settings
    with TestClient(application) as client:
        yield VerificationContext(client, session_factory, settings)
    engine.dispose()


def register(context: VerificationContext, email: str, affiliation: str):
    return context.client.post(
        "/api/auth/register",
        json={
            "email": email,
            "display_name": f"Test {affiliation.title()}",
            "password": PASSWORD,
            "affiliation": affiliation,
        },
    )


def latest_code(context: VerificationContext) -> str:
    with open(context.settings.email_outbox_path, encoding="utf-8") as outbox:
        messages = [json.loads(line) for line in outbox if line.strip()]
    return messages[-1]["verification_code"]


def verify(context: VerificationContext, email: str):
    return context.client.post(
        "/api/auth/verify-email",
        json={"email": email, "code": latest_code(context)},
    )


def login(context: VerificationContext, email: str):
    return context.client.post(
        "/api/auth/login", json={"email": email, "password": PASSWORD}
    )


def csrf(context: VerificationContext) -> dict[str, str]:
    token = context.client.cookies.get(context.settings.csrf_cookie_name)
    return {"X-CSRF-Token": token}


def create_admin(context: VerificationContext, email: str = "admin@ufl.edu") -> None:
    with context.session_factory() as database:
        database.add(
            User(
                email=email,
                display_name="Test Admin",
                password_hash=hash_password(PASSWORD),
                email_verified=True,
                account_status=AccountStatus.ACTIVE,
                role=UserRole.ADMIN,
                affiliation=AffiliationType.STUDENT,
                affiliation_status=AffiliationStatus.VERIFIED,
            )
        )
        database.commit()


def prepare_alumni(context: VerificationContext, email: str = "alumni@example.com"):
    assert register(context, email, "alumni").status_code == 201
    verified = verify(context, email)
    assert verified.status_code == 200
    assert login(context, email).status_code == 200
    return verified


def upload(context: VerificationContext, content: bytes = PDF, filename: str = "proof.pdf"):
    return context.client.post(
        "/api/verification/alumni/evidence",
        headers=csrf(context),
        files={"evidence": (filename, content, "application/pdf")},
    )


def test_evidence_write_runs_in_threadpool_with_private_permissions(
    verification_context: VerificationContext,
    monkeypatch,
) -> None:
    prepare_alumni(verification_context)
    called: list[object] = []
    real_run_in_threadpool = verification_service.run_in_threadpool

    async def tracked_run_in_threadpool(function, *args, **kwargs):
        called.append(function)
        return await real_run_in_threadpool(function, *args, **kwargs)

    monkeypatch.setattr(
        verification_service,
        "run_in_threadpool",
        tracked_run_in_threadpool,
    )

    response = upload(verification_context)

    assert response.status_code == 201
    assert verification_service._save_evidence_file in called
    with verification_context.session_factory() as database:
        request = database.scalar(select(AlumniVerificationRequest))
        assert request is not None and request.storage_key is not None
    directory = verification_service.storage_root(verification_context.settings)
    destination = directory / request.storage_key
    if os.name != "nt": # POSIX permission bits are not reliably represented on Windows.
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        assert stat.S_IMODE(destination.stat().st_mode) == 0o600


def test_partial_evidence_file_is_removed_when_write_fails(
    verification_context: VerificationContext,
    monkeypatch,
) -> None:
    class FailingFile:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def write(self, _content):
            raise OSError("simulated write failure")

    monkeypatch.setattr(
        verification_service.os,
        "fdopen",
        lambda *_args, **_kwargs: FailingFile(),
    )

    with pytest.raises(OSError, match="simulated write failure"):
        verification_service._save_evidence_file(
            PDF,
            verification_context.settings,
        )

    directory = verification_service.storage_root(verification_context.settings)
    assert list(directory.glob("*.pdf")) == []


def test_evidence_file_is_removed_when_database_commit_fails(
    verification_context: VerificationContext,
    monkeypatch,
) -> None:
    prepare_alumni(verification_context)

    def failing_commit(_session):
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(Session, "commit", failing_commit)

    with pytest.raises(RuntimeError, match="simulated commit failure"):
        upload(verification_context)

    directory = verification_service.storage_root(verification_context.settings)
    assert list(directory.glob("*.pdf")) == []


def test_alumni_can_register_with_personal_email_and_remains_restricted(
    verification_context: VerificationContext,
) -> None:
    verified = prepare_alumni(verification_context)

    user = verified.json()["user"]
    assert user["email_verified"] is True
    assert user["account_status"] == "pending"
    assert user["affiliation_status"] == "unverified"
    assert verification_context.client.get("/api/profiles/me").status_code == 403


def test_codes_are_hashed_and_limited_to_five_attempts(
    verification_context: VerificationContext,
) -> None:
    assert register(verification_context, "attempts@ufl.edu", "student").status_code == 201
    correct_code = latest_code(verification_context)
    with verification_context.session_factory() as database:
        record = database.scalar(select(EmailVerificationCode))
        assert record is not None
        assert record.code_hash != correct_code

    wrong_code = "000000" if correct_code != "000000" else "111111"
    for _ in range(5):
        response = verification_context.client.post(
            "/api/auth/verify-email",
            json={"email": "attempts@ufl.edu", "code": wrong_code},
        )
        assert response.status_code == 400
    assert verification_context.client.post(
        "/api/auth/verify-email",
        json={"email": "attempts@ufl.edu", "code": correct_code},
    ).status_code == 400


def test_resend_rate_limit(verification_context: VerificationContext) -> None:
    email = "resend@ufl.edu"
    register(verification_context, email, "student")
    for _ in range(2):
        assert verification_context.client.post(
            "/api/auth/resend-verification", json={"email": email}
        ).status_code == 200
    assert verification_context.client.post(
        "/api/auth/resend-verification", json={"email": email}
    ).status_code == 429


def test_resend_cooldown(verification_context: VerificationContext) -> None:
    email = "cooldown@ufl.edu"
    verification_context.settings.verification_resend_cooldown_seconds = 60
    register(verification_context, email, "student")
    assert verification_context.client.post(
        "/api/auth/resend-verification", json={"email": email}
    ).status_code == 429


@pytest.mark.parametrize(
    ("filename", "content", "content_type", "expected"),
    [
        ("proof.txt", PDF, "application/pdf", 415),
        ("proof.pdf", b"not a pdf", "application/pdf", 415),
        ("proof.pdf", PDF, "text/plain", 415),
    ],
)
def test_invalid_uploads_are_rejected(
    verification_context: VerificationContext,
    filename: str,
    content: bytes,
    content_type: str,
    expected: int,
) -> None:
    prepare_alumni(verification_context)
    response = verification_context.client.post(
        "/api/verification/alumni/evidence",
        headers=csrf(verification_context),
        files={"evidence": (filename, content, content_type)},
    )
    assert response.status_code == expected


def test_oversized_upload_is_rejected(verification_context: VerificationContext) -> None:
    prepare_alumni(verification_context)
    oversized = b"%PDF-" + b"0" * (5 * 1024 * 1024) + b"%%EOF"
    assert upload(verification_context, oversized).status_code == 413


def test_upload_requires_csrf(verification_context: VerificationContext) -> None:
    prepare_alumni(verification_context)
    response = verification_context.client.post(
        "/api/verification/alumni/evidence",
        files={"evidence": ("proof.pdf", PDF, "application/pdf")},
    )
    assert response.status_code == 403


def test_non_admin_cannot_access_or_approve_evidence(
    verification_context: VerificationContext,
) -> None:
    prepare_alumni(verification_context)
    request_id = upload(verification_context).json()["id"]
    assert verification_context.client.get(
        f"/api/admin/alumni-verifications/{request_id}/evidence"
    ).status_code == 403
    assert verification_context.client.post(
        f"/api/admin/alumni-verifications/{request_id}/decision",
        headers=csrf(verification_context),
        json={"decision": "approved", "notes": "not allowed"},
    ).status_code == 403


def test_admin_approval_is_audited_and_deletes_evidence(
    verification_context: VerificationContext,
) -> None:
    email = "approved@example.com"
    prepare_alumni(verification_context, email)
    submitted = upload(verification_context)
    assert submitted.status_code == 201
    request_id = submitted.json()["id"]

    create_admin(verification_context)
    login(verification_context, "admin@ufl.edu")
    listing = verification_context.client.get("/api/admin/alumni-verifications")
    assert listing.status_code == 200
    assert listing.json()[0]["id"] == request_id
    assert verification_context.client.get(
        f"/api/admin/alumni-verifications/{request_id}/evidence"
    ).status_code == 200
    decision = verification_context.client.post(
        f"/api/admin/alumni-verifications/{request_id}/decision",
        headers=csrf(verification_context),
        json={"decision": "approved", "notes": "Redacted demo evidence"},
    )

    assert decision.status_code == 200
    body = decision.json()
    assert body["reviewer_id"] is not None
    assert body["reviewed_at"] is not None
    assert body["evidence_deleted_at"] is not None
    assert verification_context.client.get(
        f"/api/admin/alumni-verifications/{request_id}/evidence"
    ).status_code == 410
    assert verification_context.client.post(
        f"/api/admin/alumni-verifications/{request_id}/decision",
        headers=csrf(verification_context),
        json={"decision": "approved", "notes": "repeat"},
    ).status_code == 409
    with verification_context.session_factory() as database:
        user = database.scalar(select(User).where(User.email == email))
        request = database.get(AlumniVerificationRequest, request_id)
        assert user is not None and request is not None
        assert user.account_status == AccountStatus.ACTIVE
        assert user.affiliation_status == AffiliationStatus.VERIFIED
        assert request.storage_key is None


def test_admin_rejection_keeps_alumni_restricted(
    verification_context: VerificationContext,
) -> None:
    email = "rejected@example.com"
    prepare_alumni(verification_context, email)
    request_id = upload(verification_context).json()["id"]
    create_admin(verification_context)
    login(verification_context, "admin@ufl.edu")

    response = verification_context.client.post(
        f"/api/admin/alumni-verifications/{request_id}/decision",
        headers=csrf(verification_context),
        json={"decision": "rejected", "notes": "Please submit a clearer redacted demo."},
    )
    assert response.status_code == 200
    with verification_context.session_factory() as database:
        user = database.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.account_status == AccountStatus.PENDING
        assert user.affiliation_status == AffiliationStatus.REJECTED
