import hashlib
import os
import secrets
from datetime import timedelta
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.security import as_utc, utc_now
from app.features.auth.models import (
    AccountStatus,
    AffiliationStatus,
    AffiliationType,
    User,
)
from app.features.verification.models import (
    AlumniVerificationRequest,
    EvidenceScanStatus,
    VerificationDecision,
)
from app.features.verification.schemas import AdminAlumniRequestResponse


PDF_CONTENT_TYPE = "application/pdf"


def storage_root(settings: Settings) -> Path:
    root = Path(settings.alumni_evidence_directory).expanduser().resolve()
    repository_root = Path(__file__).resolve().parents[4]
    if root == repository_root or repository_root in root.parents:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Evidence storage must be outside the repository",
        )
    return root / "quarantine"


async def read_valid_pdf(upload: UploadFile, settings: Settings) -> bytes:
    supplied_name = Path(upload.filename or "").name
    if Path(supplied_name).suffix.lower() != ".pdf":
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "PDF files only")
    if upload.content_type != PDF_CONTENT_TYPE:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "PDF files only")

    chunks: list[bytes] = []
    total = 0
    while chunk := await upload.read(64 * 1024):
        total += len(chunk)
        if total > settings.alumni_evidence_max_bytes:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE,
                "Evidence must be 5 MB or smaller",
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-1024:]:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "File signature is not a valid PDF",
        )
    return content


def latest_request(database: Session, user_id: str) -> AlumniVerificationRequest | None:
    return database.scalar(
        select(AlumniVerificationRequest)
        .where(AlumniVerificationRequest.user_id == user_id)
        .order_by(AlumniVerificationRequest.submitted_at.desc())
    )


def _save_evidence_file(content: bytes, settings: Settings) -> tuple[str, Path]:
    """Synchronously persist evidence with private, exclusive filesystem access."""
    quarantine = storage_root(settings)
    destination: Path | None = None
    descriptor: int | None = None
    created = False
    try:
        quarantine.mkdir(mode=0o700, parents=True, exist_ok=True)
        quarantine.chmod(0o700)
        storage_key = f"{secrets.token_hex(24)}.pdf"
        destination = quarantine / storage_key
        descriptor = os.open(
            destination,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        created = True
        with os.fdopen(descriptor, "wb") as evidence_file:
            evidence_file.write(content)
        descriptor = None
        return storage_key, destination
    except Exception:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if created and destination is not None:
            destination.unlink(missing_ok=True)
        raise


def _delete_evidence_file(destination: Path) -> None:
    destination.unlink(missing_ok=True)


async def submit_evidence(
    database: Session,
    user: User,
    upload: UploadFile,
    settings: Settings,
) -> AlumniVerificationRequest:
    if user.affiliation != AffiliationType.ALUMNI:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Alumni account required")
    if not user.email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Verify email ownership first")

    previous = latest_request(database, user.id)
    if previous and previous.status == VerificationDecision.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "A review is already pending")
    if previous and previous.status == VerificationDecision.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Alumni status is already approved")
    if previous and previous.reviewed_at:
        retry_at = as_utc(previous.reviewed_at) + timedelta(
            hours=settings.alumni_resubmission_cooldown_hours
        )
        if utc_now() < retry_at:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Wait before resubmitting evidence",
            )

    content = await read_valid_pdf(upload, settings)
    storage_key, destination = await run_in_threadpool(
        _save_evidence_file,
        content,
        settings,
    )
    try:
        request = AlumniVerificationRequest(
            user_id=user.id,
            storage_key=storage_key,
            file_size=len(content),
            content_sha256=hashlib.sha256(content).hexdigest(),
            scan_status=EvidenceScanStatus.UNSCANNED,
        )
        database.add(request)
        user.affiliation_status = AffiliationStatus.PENDING
        database.commit()
    except Exception:
        database.rollback()
        await run_in_threadpool(_delete_evidence_file, destination)
        raise
    database.refresh(request)
    return request


def evidence_path(request: AlumniVerificationRequest, settings: Settings) -> Path:
    if not request.storage_key:
        raise HTTPException(status.HTTP_410_GONE, "Evidence has been deleted")
    path = (storage_root(settings) / request.storage_key).resolve()
    if path.parent != storage_root(settings) or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Evidence not found")
    return path


def list_requests(database: Session) -> list[AdminAlumniRequestResponse]:
    requests = database.scalars(
        select(AlumniVerificationRequest).order_by(
            AlumniVerificationRequest.submitted_at.desc()
        )
    ).all()
    users = {
        user.id: user
        for user in database.scalars(
            select(User).where(User.id.in_([request.user_id for request in requests]))
        ).all()
    }
    return [
        AdminAlumniRequestResponse(
            **request.__dict__,
            email=users[request.user_id].email,
            display_name=users[request.user_id].display_name,
            evidence_available=request.storage_key is not None,
        )
        for request in requests
    ]


def review_request(
    database: Session,
    request_id: str,
    reviewer: User,
    decision: VerificationDecision,
    notes: str,
    settings: Settings,
) -> AlumniVerificationRequest:
    if decision == VerificationDecision.PENDING:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Final decision required")
    request = database.get(AlumniVerificationRequest, request_id)
    if request is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    if request.status != VerificationDecision.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Request was already reviewed")
    if request.user_id == reviewer.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot review your own request")

    user = database.get(User, request.user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Applicant not found")

    evidence = evidence_path(request, settings)
    evidence.unlink(missing_ok=True)
    now = utc_now()
    request.status = decision
    request.reviewer_id = reviewer.id
    request.reviewed_at = now
    request.decision_notes = " ".join(notes.split()) or None
    request.storage_key = None
    request.evidence_deleted_at = now
    if decision == VerificationDecision.APPROVED:
        user.affiliation_status = AffiliationStatus.VERIFIED
        user.account_status = AccountStatus.ACTIVE
    else:
        user.affiliation_status = AffiliationStatus.REJECTED
        user.account_status = AccountStatus.PENDING
    database.commit()
    database.refresh(request)
    return request
