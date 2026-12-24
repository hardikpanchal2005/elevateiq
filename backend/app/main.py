from fastapi import FastAPI

from backend.app.core.config import get_settings
from backend.app.core.security import SecurityHeadersMiddleware
from backend.app.routes.health import router as health_router

app = FastAPI(title=get_settings().app_name)
app.add_middleware(SecurityHeadersMiddleware)
app.include_router(health_router, prefix="/api")
