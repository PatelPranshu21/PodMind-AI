from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.interest import (
    InterestCategoriesData,
    UpdateUserInterestsRequest,
    UserInterestsData,
)
from app.schemas.user import UserInterestRead
from app.services.interest_service import interest_service
from app.services.recommendation_service import recommendation_service

router = APIRouter(tags=["Interests"])


@router.get("/interests", response_model=APIResponse[InterestCategoriesData])
def list_interest_categories() -> APIResponse[InterestCategoriesData]:
    return APIResponse(
        message="Available interest categories retrieved.",
        data=InterestCategoriesData(categories=interest_service.get_categories()),
    )


@router.get("/users/me/interests", response_model=APIResponse[UserInterestsData])
def get_my_interests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[UserInterestsData]:
    rows = interest_service.get_user_interests(db, current_user)
    return APIResponse(
        message="User interests retrieved.",
        data=UserInterestsData(
            interests=[UserInterestRead.model_validate(row) for row in rows]
        ),
    )


@router.put("/users/me/interests", response_model=APIResponse[UserInterestsData])
def update_my_interests(
    payload: UpdateUserInterestsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[UserInterestsData]:
    rows = interest_service.replace_user_interests(db, current_user, payload.interests)
    from app.services.tfidf_service import tfidf_similarity_service

    tfidf_similarity_service.invalidate_cache()
    recommendation_service.invalidate_clips_cache(current_user.id)
    recommendation_service.generate_for_user(db, current_user)
    return APIResponse(
        message="User interests updated.",
        data=UserInterestsData(
            interests=[UserInterestRead.model_validate(row) for row in rows]
        ),
    )
