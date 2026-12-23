"""Turns errors into one JSON shape: {"code": "...", "message": "..."}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.services.errors import AppError, TooManyTries


def show_app_error(request: Request, error: AppError) -> JSONResponse:
    headers = {"Retry-After": str(error.retry_after)} if isinstance(error, TooManyTries) else None
    body = {"code": error.code, "message": error.message, **error.details}
    return JSONResponse(body, status_code=error.status, headers=headers)


def show_input_error(request: Request, error: RequestValidationError) -> JSONResponse:
    """Names the wrong fields only. FastAPI's own answer repeats the input, even a password."""
    fields = sorted({str(problem["loc"][-1]) for problem in error.errors()})
    message = f"Please check: {', '.join(fields).replace('_', ' ')}."
    return JSONResponse(
        {"code": "INVALID_INPUT", "message": message, "fields": fields}, status_code=422
    )


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, show_app_error)
    app.add_exception_handler(RequestValidationError, show_input_error)
