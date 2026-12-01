from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.features.auth.models import AccountStatus, AffiliationStatus, AffiliationType
from app.features.verification.models import EvidenceScanStatus, VerificationDecision


class AlumniRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: VerificationDecision
    scan_status: EvidenceScanStatus
    file_size: int
    submitted_at: datetime
    reviewer_id: str | None
    reviewed_at: datetime | None
    decision_notes: str | None
    evidence_deleted_at: datetime | None


class VerificationStatusResponse(BaseModel):
    email_verified: bool
    affiliation: AffiliationType
    affiliation_status: AffiliationStatus
    account_status: AccountStatus
    latest_request: AlumniRequestResponse | None


class AdminAlumniRequestResponse(AlumniRequestResponse):
    user_id: str
    email: str
    display_name: str
    evidence_available: bool


class AdminDecisionRequest(BaseModel):
    decision: VerificationDecision
    notes: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def require_final_decision(self) -> "AdminDecisionRequest":
        if self.decision == VerificationDecision.PENDING:
            raise ValueError("Decision must be approved or rejected")
        return self
