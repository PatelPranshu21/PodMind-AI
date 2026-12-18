from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.discovery import ProcessingJobRead, ProcessingJobsData
from app.services.monitoring_service import monitoring_service

router = APIRouter(prefix="/jobs", tags=["Processing Queue"])


@router.get("", response_model=APIResponse[ProcessingJobsData])
def list_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ProcessingJobsData]:
    data = monitoring_service.list_user_jobs(db, current_user, page=page, page_size=page_size)
    return APIResponse(message="Processing jobs retrieved.", data=data)


@router.get("/{job_id}", response_model=APIResponse[ProcessingJobRead])
def get_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ProcessingJobRead]:
    data = monitoring_service.get_user_job(db, current_user, job_id)
    return APIResponse(message="Processing job retrieved.", data=data)
