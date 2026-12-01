from datetime import datetime
from enum import Enum
from uuid import uuid4

from sqlalchemy import DateTime, Enum as SqlEnum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utc_now


class VerificationDecision(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class EvidenceScanStatus(str, Enum):
    UNSCANNED = "unscanned"


class AlumniVerificationRequest(Base):
    __tablename__ = "alumni_verification_requests"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[VerificationDecision] = mapped_column(
        SqlEnum(VerificationDecision, native_enum=False, length=20),
        default=VerificationDecision.PENDING,
        nullable=False,
        index=True,
    )
    storage_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    scan_status: Mapped[EvidenceScanStatus] = mapped_column(
        SqlEnum(EvidenceScanStatus, native_enum=False, length=20),
        default=EvidenceScanStatus.UNSCANNED,
        nullable=False,
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    reviewer_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    decision_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    evidence_deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
