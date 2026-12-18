from pydantic import BaseModel, Field

from app.schemas.user import UserInterestRead


class InterestCategoriesData(BaseModel):
    categories: list[str]


class UpdateUserInterestsRequest(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=50)


class UserInterestsData(BaseModel):
    interests: list[UserInterestRead]
