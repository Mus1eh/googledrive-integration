from datetime import UTC, datetime

from google.auth.credentials import TokenState
from google.oauth2.credentials import Credentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.encryption import Encryption
from app.core.exceptions import (
    GoogleAccountNotFoundError,
    GoogleReconnectionRequiredError,
    GoogleTokenRefreshError,
)
from app.integrations.google.credentials import (
    build_google_credentials,
    refresh_google_credentials,
)
from app.models.google_account import GoogleAccount


def get_valid_google_credentials(
    db: Session,
    user_id: int,
    google_account_id: int,
) -> Credentials:

    try:
        google_account = db.scalar(
            select(GoogleAccount)
            .where(
                GoogleAccount.id == google_account_id,
                GoogleAccount.user_id == user_id,
            )
            .with_for_update()
        )

        if google_account is None:
            raise GoogleAccountNotFoundError()

        if not google_account.refresh_token:
            raise GoogleReconnectionRequiredError()

        access_token = Encryption.decrypt(google_account.access_token)
        refresh_token = Encryption.decrypt(google_account.refresh_token)

        credentials = build_google_credentials(
            access_token=access_token,
            refresh_token=refresh_token,
            expiry=google_account.token_expiry,
            scopes=(google_account.scopes or "").split(),
        )

        if credentials.expiry is None or credentials.token_state != TokenState.FRESH:
            credentials = refresh_google_credentials(credentials)

            if not credentials.token or credentials.expiry is None:
                raise GoogleTokenRefreshError()

            google_account.access_token = Encryption.encrypt(credentials.token)

            if credentials.refresh_token:
                google_account.refresh_token = Encryption.encrypt(
                    credentials.refresh_token
                )

            expiry = credentials.expiry

            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=UTC)
            else:
                expiry = expiry.astimezone(UTC)

            google_account.token_expiry = expiry
            google_account.updated_at = datetime.now(UTC)

        db.commit()

    except Exception:
        db.rollback()
        raise

    return credentials
