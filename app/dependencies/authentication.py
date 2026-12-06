from typing import Annotated

from fastapi import Depends
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
    OAuth2PasswordBearer,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import InvalidCredentialsError
from app.core.security import Token
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

bearer_scheme = HTTPBearer(auto_error=False, bearerFormat="JWT")

OAuth2Token = Annotated[str | None, Depends(oauth2_scheme)]

BearerToken = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]

DBSession = Annotated[Session, Depends(get_db)]


def get_access_token(
    oauth2_token: OAuth2Token,
    bearer_token: BearerToken,
) -> str:
    if oauth2_token:
        return oauth2_token

    if bearer_token:
        return bearer_token.credentials

    raise InvalidCredentialsError()


AccessToken = Annotated[str, Depends(get_access_token)]


def get_current_user(
    token: AccessToken,
    db: DBSession,
) -> User:
    try:
        decoded_token = Token.decode_access_token(token)
        user_id = int(decoded_token["sub"])

    except (ValueError, TypeError, KeyError) as exc:
        raise InvalidCredentialsError() from exc

    user = db.get(User, user_id)

    if user is None:
        raise InvalidCredentialsError()

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
