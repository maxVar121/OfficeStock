from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .services.auth import InvalidCredentials
from .services.directory import DirectoryError
from .services.users import UserConflict, UserNotFound


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DirectoryError)
    async def directory_error(_request: Request, error: DirectoryError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=error.status)

    @app.exception_handler(InvalidCredentials)
    async def invalid_credentials(_request: Request, _error: InvalidCredentials) -> JSONResponse:
        return JSONResponse(
            {"detail": "Неверные учётные данные или токен"},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(UserNotFound)
    async def user_not_found(_request: Request, _error: UserNotFound) -> JSONResponse:
        return JSONResponse({"detail": "Пользователь не найден"}, status_code=404)

    @app.exception_handler(UserConflict)
    async def user_conflict(_request: Request, error: UserConflict) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:
        # Стандартные сведения о валидации сохраняются без исходного ввода, в котором может быть пароль.
        details = [
            {"loc": item["loc"], "type": item["type"], "msg": item["msg"]}
            for item in error.errors()
        ]
        return JSONResponse({"detail": details}, status_code=422)
