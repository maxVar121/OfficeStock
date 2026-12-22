from datetime import datetime
from secrets import token_urlsafe
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from jwt.exceptions import InvalidTokenError


ALGORITHM = "HS256"
ISSUER = "officestock"
AUDIENCE = "officestock-api"

password_hasher = PasswordHasher()
_dummy_hash = password_hasher.hash(token_urlsafe(32))


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    # Несуществующая запись проходит ту же проверку Argon2id.
    try:
        valid = password_hasher.verify(password_hash or _dummy_hash, password)
    except (VerificationError, InvalidHashError):
        return False
    return valid and password_hash is not None


def encode_token(
    secret: str, user_id: int, session_id: UUID, issued_at: datetime, expires_at: datetime
) -> str:
    return jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": str(user_id),
            "jti": str(session_id),
            "iat": issued_at,
            "exp": expires_at,
        },
        secret,
        algorithm=ALGORITHM,
    )


def decode_token(secret: str, token: str) -> tuple[UUID, str] | None:
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["iss", "aud", "sub", "jti", "iat", "exp"]},
        )
        return UUID(payload["jti"]), payload["sub"]
    except (InvalidTokenError, ValueError):
        return None
