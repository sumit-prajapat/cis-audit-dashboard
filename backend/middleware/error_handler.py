"""
error_handler.py - Centralized error handling and logging
"""
import logging
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError, SQLAlchemyError
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)


class APIException(Exception):
    """Custom exception for API errors"""

    def __init__(self, code: str, message: str, status_code: int = 400, details: dict = None):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


def _error_response(request: Request, status_code: int, code: str, message: str, details: dict = None) -> JSONResponse:
    error = {
        "code": code,
        "message": message,
        "request_id": getattr(request.state, "request_id", None),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if details:
        error["details"] = details
    return JSONResponse(status_code=status_code, content={"error": error})


async def api_exception_handler(request: Request, exc: APIException):
    logger.warning("%s %s -> %s: %s", request.method, request.url.path, exc.code, exc.message)
    return _error_response(request, exc.status_code, exc.code, exc.message, exc.details)


async def database_exception_handler(request: Request, exc: SQLAlchemyError):
    request_id = getattr(request.state, "request_id", None)

    if isinstance(exc, DataError):
        # PostgreSQL rejects malformed values, most often an ID in the URL that is not a UUID.
        logger.info("[%s] %s %s: invalid value", request_id, request.method, request.url.path)
        return _error_response(request, 400, "INVALID_VALUE", "The request contains an invalid ID or value")

    logger.error("[%s] Database error on %s %s", request_id, request.method, request.url.path, exc_info=exc)
    if isinstance(exc, OperationalError):
        return _error_response(
            request, 503, "DATABASE_UNAVAILABLE", "The database is unavailable right now. Try again in a minute."
        )
    return _error_response(request, 500, "DATABASE_ERROR", "Database operation failed")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Give each request an ID and turn unhandled exceptions into JSON.

    Starlette's own catch-all handler runs outside the CORS middleware, so browsers report
    a server crash as a network error. Catching here keeps the CORS headers in place.
    """

    async def dispatch(self, request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex[:12]
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error(
                "[%s] Unhandled error on %s %s",
                request.state.request_id, request.method, request.url.path, exc_info=exc,
            )
            response = _error_response(request, 500, "INTERNAL_SERVER_ERROR", "An unexpected error occurred")
        response.headers["X-Request-ID"] = request.state.request_id
        return response


def setup_error_handlers(app: FastAPI):
    """Register error handlers with FastAPI app"""
    app.add_exception_handler(APIException, api_exception_handler)
    app.add_exception_handler(SQLAlchemyError, database_exception_handler)
