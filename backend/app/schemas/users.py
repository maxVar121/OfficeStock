from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, model_validator

from ..models.enums import UserRole
from .auth import NewPassword


Username = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$"
)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Username
    full_name: FullName
    password: NewPassword
    role: UserRole


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Username | None = None
    full_name: FullName | None = None
    role: UserRole | None = None

    @model_validator(mode="before")
    @classmethod
    def validate_changes(cls, data: Any) -> Any:
        if isinstance(data, dict) and (not data or any(value is None for value in data.values())):
            raise ValueError("Укажите хотя бы одно изменение без значений null")
        return data


class UserStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime
