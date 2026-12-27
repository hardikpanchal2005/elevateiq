from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.orm import Session

from backend.app.core import database
from backend.app.core.config import get_settings, validate_secret_key
from backend.app.core.security import SecurityHeadersMiddleware, TrustedOriginMiddleware
from backend.app.models import User  # noqa: F401
from backend.app.models.base import Base
from backend.app.routes.auth import limiter, router as auth_router
from backend.app.routes.designs import router as designs_router
from backend.app.routes.health import router as health_router
from backend.app.routes.materials import router as materials_router
from backend.app.routes.previews import router as previews_router
from backend.app.routes.projects import router as projects_router
from backend.app.services.materials import seed_materials


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    validate_secret_key(settings)
    Base.metadata.create_all(bind=database.engine)
    with Session(database.engine) as db:
        seed_materials(db)
    yield


app = FastAPI(title=get_settings().app_name, lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    _, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {key: value for key, value in error.items() if key != "input"}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(details)},
    )


app.add_middleware(TrustedOriginMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(materials_router, prefix="/api")
app.include_router(projects_router, prefix="/api")
app.include_router(designs_router, prefix="/api")
app.include_router(previews_router, prefix="/api")
