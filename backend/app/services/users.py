from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import User
from ..models.enums import UserRole
from ..schemas.users import UserCreate, UserUpdate
from ..security import hash_password
from .auth import revoke_user_sessions


class UserNotFound(Exception):
    pass


class UserConflict(Exception):
    pass


def list_users(db: Session, offset: int, limit: int) -> list[User]:
    return list(db.scalars(select(User).order_by(User.id).offset(offset).limit(limit)))


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise UserNotFound
    return user


def insert_user(db: Session, data: UserCreate) -> User | None:
    return db.scalar(
        insert(User)
        .values(
            username=data.username,
            full_name=data.full_name,
            role=data.role,
            password_hash=hash_password(data.password.get_secret_value()),
        )
        .on_conflict_do_nothing(index_elements=[User.username])
        .returning(User)
    )


def create_user(db: Session, data: UserCreate) -> User:
    user = insert_user(db, data)
    if user is None:
        raise UserConflict("Логин уже занят")
    db.commit()
    return user


def _lock_user_for_update(db: Session, user_id: int) -> User:
    # Оба изменения прав используют один ключ. Это защищает последнего
    # администратора, когда две транзакции меняют разные учётные записи.
    db.execute(text("SELECT pg_advisory_xact_lock(53471, 3)"))
    user = db.scalar(
        select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True)
    )
    if user is None:
        raise UserNotFound
    return user


def _ensure_another_admin(db: Session, user: User) -> None:
    if user.role != UserRole.ADMIN or not user.is_active:
        return
    others = db.scalar(select(func.count()).select_from(User).where(
        User.role == UserRole.ADMIN, User.is_active.is_(True), User.id != user.id
    ))
    if not others:
        raise UserConflict("Должен остаться хотя бы один активный администратор")


def update_user(db: Session, user_id: int, data: UserUpdate) -> User:
    user = _lock_user_for_update(db, user_id)
    if data.role is not None and data.role != UserRole.ADMIN:
        _ensure_another_admin(db, user)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(getattr(error.orig, "diag", None), "constraint_name", None) == "users_username_key":
            raise UserConflict("Логин уже занят") from error
        raise
    return user


def set_user_status(db: Session, user_id: int, active: bool) -> User:
    user = _lock_user_for_update(db, user_id)
    if not active:
        _ensure_another_admin(db, user)
        revoke_user_sessions(db, user.id)
    user.is_active = active
    db.commit()
    return user
