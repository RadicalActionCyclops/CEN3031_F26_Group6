from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import get_current_user, require_admin, require_csrf
from app.features.auth.models import User
from app.features.verification.models import AlumniVerificationRequest
from app.features.verification.schemas import (
    AdminAlumniRequestResponse,
    AdminDecisionRequest,
    AlumniRequestResponse,
    VerificationStatusResponse,
)
from app.features.verification.service import (
    evidence_path,
    latest_request,
    list_requests,
    review_request,
    submit_evidence,
)


router = APIRouter(prefix="/api/verification", tags=["verification"])
admin_router = APIRouter(prefix="/api/admin/alumni-verifications", tags=["admin"])
Database = Annotated[Session, Depends(get_db)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]


@router.get("/status", response_model=VerificationStatusResponse)
def verification_status(user: CurrentUser, database: Database):
    return VerificationStatusResponse(
        email_verified=user.email_verified,
        affiliation=user.affiliation,
        affiliation_status=user.affiliation_status,
        account_status=user.account_status,
        latest_request=latest_request(database, user.id),
    )


@router.post(
    "/alumni/evidence",
    response_model=AlumniRequestResponse,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
async def upload_alumni_evidence(
    user: CurrentUser,
    database: Database,
    settings: SettingsDependency,
    evidence: UploadFile = File(...),
):
    return await submit_evidence(database, user, evidence, settings)


@admin_router.get("", response_model=list[AdminAlumniRequestResponse])
def admin_requests(_admin: AdminUser, database: Database):
    return list_requests(database)


@admin_router.get("/{request_id}/evidence")
def download_evidence(
    request_id: str,
    _admin: AdminUser,
    database: Database,
    settings: SettingsDependency,
):
    request = database.get(AlumniVerificationRequest, request_id)
    if request is None:
        raise HTTPException(404, "Request not found")
    return FileResponse(
        evidence_path(request, settings),
        media_type="application/pdf",
        filename=f"alumni-evidence-{request.id}.pdf",
    )


@admin_router.post(
    "/{request_id}/decision",
    response_model=AlumniRequestResponse,
    dependencies=[Depends(require_csrf)],
)
def decide_request(
    request_id: str,
    data: AdminDecisionRequest,
    admin: AdminUser,
    database: Database,
    settings: SettingsDependency,
):
    return review_request(
        database, request_id, admin, data.decision, data.notes, settings
    )
