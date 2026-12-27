from fastapi import APIRouter

from app.api.v1.routes import auth, calls, dashboard, reviews, users

api_router = APIRouter(prefix="/api/v1")
for module in (auth, users, calls, reviews, dashboard):
    api_router.include_router(module.router)
