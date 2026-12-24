from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.models.user import User
from backend.app.schemas.auth import Credentials, UserResponse
from backend.app.services.auth import (
    DuplicateEmailError,
    authenticate_user,
    create_access_token,
    get_user_from_token,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)
ACCESS_TOKEN_COOKIE = "access_token"


def set_auth_cookie(response: Response, user: User) -> None:
    settings = get_settings()
    response.set_cookie(
        key=ACCESS_TOKEN_COOKIE,
        value=create_access_token(user.id, settings),
        httponly=True,
        secure=settings.environment.casefold() == "production",
        samesite="lax",
        max_age=900,
        path="/",
    )


def current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    token = request.cookies.get(ACCESS_TOKEN_COOKIE)
    user = get_user_from_token(db, token, get_settings()) if token else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    return user


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("5/minute")
def register(
    request: Request,
    credentials: Credentials,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    try:
        user = register_user(db, str(credentials.email), credentials.password)
    except DuplicateEmailError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from exc
    set_auth_cookie(response, user)
    return user


@router.post("/login", response_model=UserResponse)
@limiter.limit("5/minute")
def login(
    request: Request,
    credentials: Credentials,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    user = authenticate_user(db, str(credentials.email), credentials.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    set_auth_cookie(response, user)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    response.delete_cookie(
        key=ACCESS_TOKEN_COOKIE,
        httponly=True,
        secure=get_settings().environment.casefold() == "production",
        samesite="lax",
        path="/",
    )


@router.get("/me", response_model=UserResponse)
def me(user: Annotated[User, Depends(current_user)]) -> User:
    return user
