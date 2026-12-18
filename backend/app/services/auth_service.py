from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.security import create_access_token, hash_password, verify_password
from app.models.refresh_token import RefreshToken
from app.models.user import User, UserPreference
from app.schemas.auth import AuthTokenData, LoginRequest, RegisterRequest
from app.schemas.user import UserRead


def _hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class AuthService:
    def _issue_refresh_token(self, db: Session, user_id: UUID) -> str:
        settings = get_settings()
        raw_token = secrets.token_urlsafe(48)
        record = RefreshToken(
            user_id=user_id,
            token_hash=_hash_refresh_token(raw_token),
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
        db.add(record)
        db.commit()
        return raw_token

    def register_user(self, db: Session, payload: RegisterRequest) -> tuple[AuthTokenData, str]:
        normalized_email = payload.email.strip().lower()
        existing = db.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise AppException(
                message="An account with this email address already exists.",
                status_code=status.HTTP_409_CONFLICT,
                code="EMAIL_ALREADY_REGISTERED",
            )

        user = User(
            email=normalized_email,
            full_name=payload.full_name.strip(),
            hashed_password=hash_password(payload.password),
            is_active=True,
        )
        user.preference = UserPreference(
            digest_frequency="weekly",
            email_notifications_enabled=True,
            timezone="UTC",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        access_token = create_access_token(subject=str(user.id))
        refresh_token = self._issue_refresh_token(db, user.id)
        return (
            AuthTokenData(
                access_token=access_token,
                user=UserRead.model_validate(user),
            ),
            refresh_token,
        )

    def authenticate_user(self, db: Session, payload: LoginRequest) -> tuple[AuthTokenData, str]:
        normalized_email = payload.email.strip().lower()
        user = db.scalar(select(User).where(User.email == normalized_email))
        if user is None or not verify_password(payload.password, user.hashed_password):
            raise AppException(
                message="Invalid email address or password.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="INVALID_CREDENTIALS",
            )

        if not user.is_active:
            raise AppException(
                message="This user account is inactive.",
                status_code=status.HTTP_403_FORBIDDEN,
                code="USER_INACTIVE",
            )

        access_token = create_access_token(subject=str(user.id))
        refresh_token = self._issue_refresh_token(db, user.id)
        return (
            AuthTokenData(
                access_token=access_token,
                user=UserRead.model_validate(user),
            ),
            refresh_token,
        )

    def refresh_session(self, db: Session, raw_refresh_token: str | None) -> tuple[AuthTokenData, str]:
        if not raw_refresh_token or not raw_refresh_token.strip():
            raise AppException(
                message="Session expired. Please sign in again.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="REFRESH_TOKEN_MISSING",
            )

        token_hash = _hash_refresh_token(raw_refresh_token.strip())
        record = db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        now = datetime.now(timezone.utc)

        if record is None or record.revoked_at is not None or record.expires_at <= now:
            raise AppException(
                message="Session expired. Please sign in again.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="REFRESH_TOKEN_INVALID",
            )

        user = db.get(User, record.user_id)
        if user is None or not user.is_active:
            record.revoked_at = now
            db.commit()
            raise AppException(
                message="User account not found or inactive.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="USER_INACTIVE",
            )

        # Token rotation: revoke old token and issue a fresh pair
        record.revoked_at = now
        db.flush()

        new_raw_refresh = secrets.token_urlsafe(48)
        settings = get_settings()
        db.add(
            RefreshToken(
                user_id=user.id,
                token_hash=_hash_refresh_token(new_raw_refresh),
                expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            )
        )
        db.commit()

        new_access_token = create_access_token(subject=str(user.id))
        return (
            AuthTokenData(
                access_token=new_access_token,
                user=UserRead.model_validate(user),
            ),
            new_raw_refresh,
        )

    def revoke_refresh_token(self, db: Session, raw_refresh_token: str | None) -> None:
        if not raw_refresh_token or not raw_refresh_token.strip():
            return
        token_hash = _hash_refresh_token(raw_refresh_token.strip())
        record = db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        if record is not None and record.revoked_at is None:
            record.revoked_at = datetime.now(timezone.utc)
            db.commit()


auth_service = AuthService()
