from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import AuthTokenData, LoginRequest, RegisterRequest
from app.schemas.common import APIResponse
from app.schemas.user import UserRead
from app.services.auth_service import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        path="/api/v1/auth",
    )


@router.post(
    "/register",
    response_model=APIResponse[AuthTokenData],
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> APIResponse[AuthTokenData]:
    data, refresh_token = auth_service.register_user(db, payload)
    _set_refresh_cookie(response, refresh_token)
    return APIResponse(
        message="Account created successfully.",
        data=data,
    )


@router.post("/login", response_model=APIResponse[AuthTokenData])
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> APIResponse[AuthTokenData]:
    data, refresh_token = auth_service.authenticate_user(db, payload)
    _set_refresh_cookie(response, refresh_token)
    return APIResponse(
        message="Signed in successfully.",
        data=data,
    )


@router.post("/refresh", response_model=APIResponse[AuthTokenData])
def refresh_access_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> APIResponse[AuthTokenData]:
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    try:
        data, new_refresh_token = auth_service.refresh_session(db, raw_cookie)
    except Exception:
        _clear_refresh_cookie(response)
        raise
    _set_refresh_cookie(response, new_refresh_token)
    return APIResponse(
        message="Session refreshed.",
        data=data,
    )


@router.post("/logout", response_model=APIResponse[None])
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    auth_service.revoke_refresh_token(db, raw_cookie)
    _clear_refresh_cookie(response)
    return APIResponse(
        message="Signed out successfully.",
        data=None,
    )


@router.get("/me", response_model=APIResponse[UserRead])
def read_current_user(
    current_user: User = Depends(get_current_user),
) -> APIResponse[UserRead]:
    return APIResponse(
        message="Current user retrieved.",
        data=UserRead.model_validate(current_user),
    )
