"""RFC 9457 Problem Details error types and FastAPI exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_JSON_MEDIA_TYPE = "application/problem+json"
PROBLEM_BASE_URI = "https://shiftpulse.io/problems"


class ProblemDetail(BaseModel):
    """RFC 9457 Problem Details response body."""

    model_config = ConfigDict(extra="allow")

    type: str
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    errors: list[dict[str, Any]] | None = None


class AppError(Exception):
    """Base application exception mapped directly to RFC 9457 Problem Details."""

    status_code: int = 500
    title: str = "Internal Server Error"
    problem_type: str = f"{PROBLEM_BASE_URI}/internal-error"

    def __init__(
        self,
        detail: str,
        *,
        instance: str | None = None,
        errors: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.instance = instance
        self.errors = errors
        self.headers = headers


class BadRequestError(AppError):
    status_code = 400
    title = "Bad Request"
    problem_type = f"{PROBLEM_BASE_URI}/bad-request"


class UnauthorizedError(AppError):
    status_code = 401
    title = "Unauthorized"
    problem_type = f"{PROBLEM_BASE_URI}/unauthorized"


class ForbiddenError(AppError):
    status_code = 403
    title = "Forbidden"
    problem_type = f"{PROBLEM_BASE_URI}/forbidden"


class NotFoundError(AppError):
    status_code = 404
    title = "Not Found"
    problem_type = f"{PROBLEM_BASE_URI}/not-found"


class ConflictError(AppError):
    status_code = 409
    title = "Conflict"
    problem_type = f"{PROBLEM_BASE_URI}/conflict"


class UnprocessableEntityError(AppError):
    status_code = 422
    title = "Validation Error"
    problem_type = f"{PROBLEM_BASE_URI}/validation-error"


def _problem_response(
    problem: ProblemDetail, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=problem.status,
        content=problem.model_dump(exclude_none=True),
        media_type=PROBLEM_JSON_MEDIA_TYPE,
        headers=headers,
    )


def register_problem_handlers(app: FastAPI) -> None:
    """Register RFC 9457 Problem Details handlers on a FastAPI application."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        problem = ProblemDetail(
            type=exc.problem_type,
            title=exc.title,
            status=exc.status_code,
            detail=exc.detail,
            instance=exc.instance or str(request.url.path),
            errors=exc.errors,
        )
        return _problem_response(problem, headers=exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        problem = ProblemDetail(
            type=f"{PROBLEM_BASE_URI}/http-{exc.status_code}",
            title=str(exc.detail) if exc.status_code < 500 else "Internal Server Error",
            status=exc.status_code,
            detail=str(exc.detail) if exc.detail else None,
            instance=str(request.url.path),
        )
        return _problem_response(problem, headers=dict(exc.headers) if exc.headers else None)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        normalized_errors = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "msg": str(err.get("msg", "")),
                "type": str(err.get("type", "")),
            }
            for err in exc.errors()
        ]
        problem = ProblemDetail(
            type=f"{PROBLEM_BASE_URI}/validation-error",
            title="Validation Error",
            status=422,
            detail="Request validation failed.",
            instance=str(request.url.path),
            errors=normalized_errors,
        )
        return _problem_response(problem)
