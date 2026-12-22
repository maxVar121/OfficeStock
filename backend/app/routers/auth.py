from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from ..dependencies import AuthenticatedSession, Database, get_current_user, get_signing_secret
from ..models import User
from ..schemas.auth import ChangePasswordRequest, LoginRequest, TokenResponse
from ..schemas.users import UserRead
from ..services import auth


router = APIRouter(prefix="/auth", tags=["Авторизация"])


@router.post("/login", response_model=TokenResponse, summary="Войти")
def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    db: Database,
    secret: Annotated[str, Depends(get_signing_secret)],
) -> TokenResponse:
    expires_in = request.app.state.settings.auth_access_token_minutes * 60
    token = auth.login(db, data.username, data.password.get_secret_value(), secret, expires_in)
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.post("/logout", status_code=204, summary="Завершить текущую сессию")
def logout(db: Database, current: AuthenticatedSession) -> None:
    auth.logout(db, current.session_id)


@router.get("/me", response_model=UserRead, summary="Получить текущего пользователя")
def me(user: Annotated[User, Depends(get_current_user)]) -> User:
    return user


@router.post("/change-password", status_code=204, summary="Сменить собственный пароль")
def change_password(data: ChangePasswordRequest, db: Database, current: AuthenticatedSession) -> None:
    auth.change_password(
        db, current.user.id, current.session_id,
        data.current_password.get_secret_value(), data.new_password.get_secret_value(),
    )
