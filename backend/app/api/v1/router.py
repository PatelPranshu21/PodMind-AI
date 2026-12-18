from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    channels,
    chat,
    cross_podcast,
    email,
    episodes,
    feeds,
    intelligence,
    interests,
    jobs,
    monitoring,
    recommendations,
)
from app.schemas.common import APIResponse

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(interests.router)
api_router.include_router(channels.router)
api_router.include_router(feeds.router)
api_router.include_router(episodes.router)
api_router.include_router(intelligence.router)
api_router.include_router(monitoring.router)
api_router.include_router(jobs.router)
api_router.include_router(recommendations.router)
api_router.include_router(email.router)
api_router.include_router(chat.router)
api_router.include_router(cross_podcast.router)


@api_router.get("/info", response_model=APIResponse[dict[str, str]], tags=["System"])
def api_info() -> APIResponse[dict[str, str]]:
    return APIResponse(
        message="PodMind AI API v1",
        data={
            "api_version": "v1",
            "phase": "Phase 8 - Cross-Podcast Search & Comparison",
        },
    )
