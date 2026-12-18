from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.email_digest import (
    DigestPreviewData,
    EmailDigestHistoryRead,
    EmailDigestPreferenceRead,
    EmailDigestPreferenceUpdate,
    EmailHistoryData,
    UnsubscribeRequest,
)
from app.services.email_digest_service import email_digest_service

router = APIRouter(prefix="/email", tags=["Email Digest"])


@router.get("/preferences", response_model=APIResponse[EmailDigestPreferenceRead])
def get_email_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EmailDigestPreferenceRead]:
    pref = email_digest_service.get_or_create_preference(db, current_user)
    return APIResponse(
        message="Email preferences retrieved.",
        data=email_digest_service.to_preference_read(pref),
    )


@router.put("/preferences", response_model=APIResponse[EmailDigestPreferenceRead])
def update_email_preferences(
    payload: EmailDigestPreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EmailDigestPreferenceRead]:
    data = email_digest_service.update_preference(db, current_user, payload)
    return APIResponse(message="Email preferences updated.", data=data)


@router.get("/history", response_model=APIResponse[EmailHistoryData])
def get_email_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EmailHistoryData]:
    data = email_digest_service.list_history(db, current_user, page=page, page_size=page_size)
    return APIResponse(message="Email delivery history retrieved.", data=data)


@router.post("/digest/preview", response_model=APIResponse[DigestPreviewData])
def preview_email_digest(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[DigestPreviewData]:
    data = email_digest_service.preview_digest(db, current_user)
    return APIResponse(message="Digest preview generated.", data=data)


@router.post("/digest/send-test", response_model=APIResponse[EmailDigestHistoryRead])
def send_test_email_digest(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EmailDigestHistoryRead]:
    data = email_digest_service.send_test_digest(db, current_user)
    return APIResponse(message="Test digest email processed.", data=data)


@router.post("/unsubscribe", response_model=APIResponse[None])
def unsubscribe_email_digest(
    payload: UnsubscribeRequest,
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    """Public unsubscribe endpoint — requires valid unguessable token, no login needed."""
    email_digest_service.unsubscribe_by_token(db, payload.token)
    return APIResponse(
        message="You have been unsubscribed from PodMind AI digest emails.",
        data=None,
    )
