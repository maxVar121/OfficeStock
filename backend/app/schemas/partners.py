from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, StringConstraints, field_validator

from .catalog import Description, InputModel, ItemName, Patch, label


def validate_inn(inn: str) -> str:
    # ИНН из 10 цифр имеет одну контрольную цифру, из 12 — две.
    coefficients = {
        10: ((2, 4, 10, 3, 5, 9, 4, 6, 8),),
        12: ((7, 2, 4, 10, 3, 5, 9, 4, 6, 8), (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)),
    }
    for weights in coefficients[len(inn)]:
        check = sum(int(digit) * weight for digit, weight in zip(inn, weights)) % 11 % 10
        if check != int(inn[len(weights)]):
            raise ValueError("Некорректная контрольная цифра ИНН")
    return inn


Inn = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^([0-9]{10}|[0-9]{12})$"),
                AfterValidator(validate_inn)]


class ContactInput(InputModel):
    contact_person: ItemName | None = None
    phone: Annotated[str, label(40)] | None = None
    email: EmailStr | None = None
    address: Description | None = None
    comment: Description | None = None

    @field_validator("email")
    @classmethod
    def check_email_length(cls, email: str | None) -> str | None:
        if email is not None and len(email) > 254:
            raise ValueError("Email должен содержать не более 254 символов")
        return email


class CustomerCreate(ContactInput):
    company_name: ItemName
    inn: Inn | None = None


class CustomerUpdate(Patch, ContactInput):
    non_nullable = frozenset({"company_name"})
    company_name: ItemName | None = None
    inn: Inn | None = None


class SupplierCreate(ContactInput):
    name: ItemName


class SupplierUpdate(Patch, ContactInput):
    non_nullable = frozenset({"name"})
    name: ItemName | None = None


class ContactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contact_person: str | None
    phone: str | None
    email: str | None
    address: str | None
    comment: str | None


class CustomerRead(ContactRead):
    company_name: str
    inn: str | None


class SupplierRead(ContactRead):
    name: str
