from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.models.user import User

password_hasher = PasswordHash((Argon2Hasher(),))
_DUMMY_PASSWORD_HASH = password_hasher.hash("not-a-real-user-password")
ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)


class DuplicateEmailError(Exception):
    pass


def normalize_email(email: str) -> str:
    return email.strip().casefold()


def register_user(db: Session, email: str, password: str) -> User:
    normalized_email = normalize_email(email)
    user = User(email=normalized_email, password_hash=password_hasher.hash(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateEmailError from exc
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(
        select(User).where(User.email == normalize_email(email))
    )
    stored_hash = user.password_hash if user else _DUMMY_PASSWORD_HASH
    password_matches = password_hasher.verify(password, stored_hash)
    return user if user and password_matches else None


def create_access_token(user_id: UUID, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": now,
            "exp": now + ACCESS_TOKEN_LIFETIME,
        },
        settings.secret_key.get_secret_value(),
        algorithm="HS256",
    )


def get_user_from_token(db: Session, token: str, settings: Settings) -> User | None:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=["HS256"],
        )
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        return None
    return db.get(User, user_id)
