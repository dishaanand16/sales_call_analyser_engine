from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api.health import router as health_router
from app.api.v1 import api_router
from app.core import errors
from app.core.config import get_settings
from app.core.ratelimit import limiter


async def _rate_limited(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        {
            "error": {
                "code": "RATE_LIMITED",
                "message": "Too many attempts; wait a minute and try again",
            }
        },
        429,
    )


def create_app() -> FastAPI:
    app = FastAPI(title="Sales Intel API", version="0.2.0")
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limited)
    errors.install(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(health_router)
    app.include_router(api_router)
    return app
