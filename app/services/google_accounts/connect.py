from datetime import UTC, datetime

from google.oauth2.credentials import Credentials
from psycopg.errors import UniqueViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.encryption import Encryption
from app.core.enums import OAuthPurpose
from app.core.exceptions import (
    ConflictError,
    GoogleDrivePermissionError,
    GoogleOAuthExchangeError,
    GoogleRefreshTokenMissingError,
    InvalidOAuthStateError,
    UserNotFoundError,
)
from app.integrations.google.identity import verify_google_identity
from app.integrations.google.oauth import exchange_authorization_code
from app.models.google_account import GoogleAccount
from app.models.user import User
from app.schemas.google import GoogleUserInfo
from app.services.google_accounts.oauth_state import consume_oauth_state


def save_google_acoount(
    db: Session,
    user_id: int,
    google_user: GoogleUserInfo,
    credentials: Credentials,
):
    granted_scopes = credentials.granted_scopes or []

    if "https://www.googleapis.com/auth/drive" not in granted_scopes:
        raise GoogleDrivePermissionError()

    if not credentials.token:
        raise GoogleOAuthExchangeError()

    google_account = db.scalar(
        select(GoogleAccount)
        .where(
            GoogleAccount.user_id == user_id,
            GoogleAccount.google_user_id == google_user.google_user_id,
        )
        .with_for_update()
    )

    encrypted_access_token = Encryption.encrypt(credentials.token)

    if credentials.refresh_token:
        encrypted_refresh_token = Encryption.encrypt(credentials.refresh_token)

    elif google_account is not None and google_account.refresh_token:
        encrypted_refresh_token = google_account.refresh_token

    else:
        raise GoogleRefreshTokenMissingError()

    expiry = credentials.expiry

    if expiry is not None:
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=UTC)

        else:
            expiry = expiry.astimezone(UTC)

    if google_account is None:
        google_account = GoogleAccount(
            user_id=user_id,
            google_user_id=google_user.google_user_id,
            google_email=google_user.email,
            access_token=encrypted_access_token,
            refresh_token=encrypted_refresh_token,
            token_expiry=expiry,
        )

        db.add(google_account)

    else:
        google_account.google_email = google_user.email
        google_account.access_token = encrypted_access_token
        google_account.refresh_token = encrypted_refresh_token
        google_account.token_expiry = expiry
        google_account.scopes = " ".join(sorted(granted_scopes))
        google_account.updated_at = datetime.now(UTC)

    db.flush()

    return google_account


def connect_google_account(
    db: Session,
    code: str,
    state: str,
    browser_state: str,
) -> GoogleAccount:
    user_id, code_verifier = consume_oauth_state(
        db=db,
        state=state,
        browser_state=browser_state,
        expected_purpose=OAuthPurpose.CONNECT,
    )

    if user_id is None:
        raise InvalidOAuthStateError("Invalid OAuth state: user_id is None.")

    credentials = exchange_authorization_code(
        code=code,
        state=state,
        code_verifier=code_verifier,
        purpose=OAuthPurpose.CONNECT,
    )

    google_user = verify_google_identity(credentials)

    try:
        if db.get(User, user_id) is None:
            raise UserNotFoundError()

        google_account = save_google_acoount(
            db=db,
            user_id=user_id,
            google_user=google_user,
            credentials=credentials,
        )

        db.commit()

    except IntegrityError as e:
        db.rollback()

        if isinstance(e.orig, UniqueViolation):
            raise ConflictError(
                "Google account connection conflict. Please try again."
            ) from e

        raise

    except Exception:
        db.rollback()
        raise

    return google_account
