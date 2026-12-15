from fastapi import APIRouter

from app.api.v1 import (
    ai,
    applications,
    assistant,
    auth,
    data_admin,
    discovery,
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
    discovery,
    applications,
    projects,
    messaging,
    moderation,
    data_admin,
    ai,
    assistant,
):
    api_router.include_router(module.router)
