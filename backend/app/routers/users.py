from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..dependencies import Database, require_permission
from ..models import User
from ..permissions import Permission
from ..schemas.users import UserCreate, UserRead, UserStatusUpdate, UserUpdate
from ..services import users


UserId = Annotated[int, Path(gt=0, le=2147483647)]
router = APIRouter(
    prefix="/users",
    tags=["Пользователи"],
    dependencies=[Depends(require_permission(Permission.USERS_MANAGE))],
)


@router.get("", response_model=list[UserRead], summary="Получить список пользователей")
def list_users(
    db: Database,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[User]:
    return users.list_users(db, offset, limit)


@router.get("/{id}", response_model=UserRead, summary="Получить пользователя")
def get_user(id: UserId, db: Database) -> User:
    return users.get_user(db, id)


@router.post("", response_model=UserRead, status_code=201, summary="Создать пользователя")
def create_user(data: UserCreate, db: Database) -> User:
    return users.create_user(db, data)


@router.patch("/{id}", response_model=UserRead, summary="Изменить профиль или роль пользователя")
def update_user(id: UserId, data: UserUpdate, db: Database) -> User:
    return users.update_user(db, id, data)


@router.patch("/{id}/status", response_model=UserRead, summary="Заблокировать или разблокировать пользователя")
def set_user_status(id: UserId, data: UserStatusUpdate, db: Database) -> User:
    return users.set_user_status(db, id, data.is_active)
