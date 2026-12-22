from typing import TypeVar

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import Base


Record = TypeVar("Record", bound=Base)


class DirectoryError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status


def get_record(db: Session, model: type[Record], identifier: int, missing: str) -> Record:
    record = db.get(model, identifier)
    if record is None:
        raise DirectoryError(404, missing)
    return record


def commit(db: Session, *, duplicate: str | None = None, reference: tuple[int, str] | None = None) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        # Эти ограничения проверяет PostgreSQL, включая параллельные изменения.
        sqlstate = getattr(error.orig, "sqlstate", None)
        if sqlstate == "23505" and duplicate is not None:
            raise DirectoryError(409, duplicate) from error
        if sqlstate == "23503" and reference is not None:
            raise DirectoryError(*reference) from error
        raise
