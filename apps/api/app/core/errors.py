"""Map upstream failures to stable JSON errors: {"error": {"code", "message"}}.

The web app translates messages by `code`, so codes must not change once shipped.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.clients.tmdb import (
    TmdbError,
    TmdbNotConfiguredError,
    TmdbNotFoundError,
    TmdbUnavailableError,
)


def error_response(
    status: int, code: str, message: str, headers: dict | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message}},
        headers=headers,
    )


class ApiError(Exception):
    """An expected error with a stable code, raised from dependencies or services."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


async def _api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return error_response(exc.status, exc.code, exc.message)


async def _tmdb_error(_: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, TmdbNotFoundError):
        return error_response(404, "title_not_found", "No such movie or TV show.")
    if isinstance(exc, TmdbNotConfiguredError):
        return error_response(
            503, "provider_not_configured", "The data provider is not configured."
        )
    if isinstance(exc, TmdbUnavailableError):
        return error_response(503, "provider_unavailable", "The data provider is unavailable.")
    return error_response(502, "provider_error", "The data provider returned an error.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(TmdbError, _tmdb_error)
    app.add_exception_handler(ApiError, _api_error)
