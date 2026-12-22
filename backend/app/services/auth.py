from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import AuthSession, User
from ..security import encode_token, hash_password, verify_password


class InvalidCredentials(Exception):
    pass


def revoke_user_sessions(db: Session, user_id: int) -> None:
    db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))


def login(db: Session, username: str, password: str, secret: str, lifetime: int) -> str:
    # Блокировка строки согласует выпуск токена с блокировкой пользователя и сменой пароля.
    user = db.scalar(select(User).where(User.username == username).with_for_update())
    if not verify_password(password, user.password_hash if user else None) or user is None or not user.is_active:
        raise InvalidCredentials

    now = datetime.now(UTC).replace(microsecond=0)
    expires_at = now + timedelta(seconds=lifetime)
    session_id = uuid4()
    token = encode_token(secret, user.id, session_id, now, expires_at)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at <= now))
    db.add(AuthSession(id=session_id, user_id=user.id, expires_at=expires_at))
    db.commit()
    return token


def logout(db: Session, session_id: UUID) -> None:
    db.execute(delete(AuthSession).where(AuthSession.id == session_id))
    db.commit()


def change_password(db: Session, user_id: int, session_id: UUID, current: str, new: str) -> None:
    user = db.scalar(
        select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True)
    )
    if user is None or not user.is_active or db.get(AuthSession, session_id) is None:
        raise InvalidCredentials
    if not verify_password(current, user.password_hash):
        raise InvalidCredentials

    user.password_hash = hash_password(new)
    revoke_user_sessions(db, user.id)
    db.commit()
