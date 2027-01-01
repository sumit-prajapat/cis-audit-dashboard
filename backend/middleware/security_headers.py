"""Security headers middleware."""
from starlette.middleware.base import BaseHTTPMiddleware

from config_env import IS_PRODUCTION

# This service returns JSON and file downloads, so a browser never needs to load anything from it.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"

# Swagger UI and ReDoc load their assets from a CDN.
DOCS_CSP = (
    "default-src 'self'; frame-ancestors 'none'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; worker-src blob:; "
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        headers = response.headers
        is_docs = request.url.path in {"/api/docs", "/api/redoc"}
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        headers.setdefault("Content-Security-Policy", DOCS_CSP if is_docs else API_CSP)
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        headers.setdefault("Cross-Origin-Resource-Policy", "same-site")
        if request.url.path.startswith(("/auth", "/orgs", "/billing", "/api/")):
            headers.setdefault("Cache-Control", "no-store")
        if IS_PRODUCTION:
            headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response
