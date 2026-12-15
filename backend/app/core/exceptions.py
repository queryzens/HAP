"""Domain exceptions and HTTP error handlers."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Base exception for domain/business rule violations."""

    status_code: int = 400

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class NotFoundError(DomainError):
    """Raised when a requested resource does not exist."""

    status_code = 404


class ConflictError(DomainError):
    """Raised on duplicate resource or invalid state conflict."""

    status_code = 409


class ValidationError(DomainError):
    """Raised when domain validation fails."""

    status_code = 422


def register_exception_handlers(app: FastAPI) -> None:
    """Register domain exception handlers on the FastAPI app."""

    @app.exception_handler(DomainError)
    async def _handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})
