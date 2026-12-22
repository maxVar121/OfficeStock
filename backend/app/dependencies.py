from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import AuthSession, User
from .permissions import ROLE_PERMISSIONS, Permission
from .security import decode_token
from .services.auth import InvalidCredentials


bearer = HTTPBearer(auto_error=False, bearerFormat="JWT")


@dataclass(frozen=True)
class CurrentSession:
    user: User
    session_id: UUID


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.database_engine) as db:
        yield db


Database = Annotated[Session, Depends(get_db)]


def get_signing_secret(request: Request) -> str:
    secret = request.app.state.settings.auth_jwt_secret
    if secret is None:
        raise HTTPException(503, "Авторизация не настроена")
    return secret.get_secret_value()


def get_current_session(
    request: Request,
    db: Database,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentSession:
    if credentials is None:
        raise InvalidCredentials
    claims = decode_token(get_signing_secret(request), credentials.credentials)
    if claims is None:
        raise InvalidCredentials
    session_id, subject = claims
    user = db.scalar(
        select(User).join(AuthSession, AuthSession.user_id == User.id).where(
            AuthSession.id == session_id, AuthSession.expires_at > func.now(), User.is_active.is_(True)
        )
    )
    if user is None or str(user.id) != subject:
        raise InvalidCredentials
    return CurrentSession(user, session_id)


AuthenticatedSession = Annotated[CurrentSession, Depends(get_current_session)]


def get_current_user(current: AuthenticatedSession) -> User:
    return current.user


def require_permission(permission: Permission) -> Callable[[User], User]:
    def check(user: Annotated[User, Depends(get_current_user)]) -> User:
        if permission not in ROLE_PERMISSIONS[user.role]:
            raise HTTPException(403, "Недостаточно прав")
        return user

    return check
