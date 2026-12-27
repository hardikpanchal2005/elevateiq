from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from backend.app.core.config import get_settings

FRONTEND_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'; "
    "script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' blob: data:; connect-src 'self'"
)


class TrustedOriginMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if not origin or not self._is_trusted(origin, request):
                return JSONResponse(
                    {"detail": "Untrusted Origin"},
                    status_code=403,
                )
        return await call_next(request)

    @staticmethod
    def _is_trusted(origin: str, request: Request) -> bool:
        origin_parts = urlsplit(origin)
        if (
            origin_parts.scheme not in {"http", "https"}
            or not origin_parts.netloc
            or origin_parts.username
            or origin_parts.password
            or origin_parts.path not in {"", "/"}
            or origin_parts.query
            or origin_parts.fragment
        ):
            return False
        candidate = (
            f"{origin_parts.scheme}://{origin_parts.netloc}".casefold().rstrip("/")
        )
        settings = get_settings()
        trusted = {settings.vite_dev_origin.casefold().rstrip("/")}
        request_origin = (
            f"{request.url.scheme}://{request.url.netloc}".casefold().rstrip("/")
        )
        trusted.add(request_origin)
        return candidate in trusted


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )
        response.headers["Content-Security-Policy"] = (
            FRONTEND_CONTENT_SECURITY_POLICY
            if response.headers.get("content-type", "").startswith("text/html")
            else "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'none'"
        )
        if get_settings().environment.casefold() == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response
