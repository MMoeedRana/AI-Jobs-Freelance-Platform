from fastapi import APIRouter

from app.api.v1 import (
    ai,
    applications,
    auth,
    documents,
    health,
    jobs,
    messaging,
    moderation,
    organizations,
    profiles,
    projects,
)

api_router = APIRouter()
for module in (
    health,
    auth,
    profiles,
    documents,
    organizations,
    jobs,
    applications,
    projects,
    messaging,
    moderation,
    ai,
):
    api_router.include_router(module.router)
