from fastapi import status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.user import User, UserInterest

INITIAL_INTEREST_CATEGORIES: list[str] = [
    "Artificial Intelligence",
    "Machine Learning",
    "Deep Learning",
    "Data Science",
    "Programming",
    "Software Development",
    "Cybersecurity",
    "Startups",
    "Entrepreneurship",
    "Business",
    "Finance",
    "Investing",
    "Marketing",
    "Productivity",
    "Technology",
    "Science",
    "Personal Development",
]

_ALLOWED_BY_LOWER: dict[str, str] = {c.lower(): c for c in INITIAL_INTEREST_CATEGORIES}


class InterestService:
    def get_categories(self) -> list[str]:
        return list(INITIAL_INTEREST_CATEGORIES)

    def get_user_interests(self, db: Session, user: User) -> list[UserInterest]:
        stmt = (
            select(UserInterest)
            .where(UserInterest.user_id == user.id)
            .order_by(UserInterest.topic.asc())
        )
        return list(db.scalars(stmt).all())

    def replace_user_interests(
        self, db: Session, user: User, topics: list[str]
    ) -> list[UserInterest]:
        canonical_topics: list[str] = []
        seen_lower: set[str] = set()
        invalid: list[str] = []

        for raw in topics:
            cleaned = " ".join(raw.split()).strip()
            if not cleaned:
                continue
            if len(cleaned) < 2 or len(cleaned) > 60:
                invalid.append(cleaned)
                continue
            key = cleaned.lower()
            if key in seen_lower:
                continue
            seen_lower.add(key)
            # Use canonical casing for predefined categories; preserve user casing for custom interests
            canonical = _ALLOWED_BY_LOWER.get(key, cleaned)
            canonical_topics.append(canonical)

        if invalid:
            raise AppException(
                message="Each interest must be between 2 and 60 characters.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_INTEREST_LENGTH",
            )

        db.execute(delete(UserInterest).where(UserInterest.user_id == user.id))
        for topic in canonical_topics:
            db.add(UserInterest(user_id=user.id, topic=topic, priority="medium"))

        db.commit()
        return self.get_user_interests(db, user)


interest_service = InterestService()
