from datetime import UTC, datetime

from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from app.core.config import settings
from app.core.exceptions import (
    GoogleReconnectionRequiredError,
    GoogleTokenRefreshError,
)


def build_google_credentials(
    access_token: str,
    refresh_token: str,
    expiry: datetime | None,
    scopes: list[str],
) -> Credentials:

    if expiry is not None and expiry.tzinfo is not None:
        expiry = expiry.astimezone(UTC).replace(tzinfo=None)

    return Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        scopes=scopes,
        expiry=expiry,
    )


def refresh_google_credentials(
    credentials: Credentials,
) -> Credentials:

    try:
        credentials.refresh(Request())

    except RefreshError as exc:
        error_data = next(
            (arg for arg in exc.args if isinstance(arg, dict)),
            {},
        )

        if error_data.get("error") == "invalid_grant":
            raise GoogleReconnectionRequiredError() from exc

        raise GoogleTokenRefreshError() from exc

    except TransportError as exc:
        raise GoogleTokenRefreshError() from exc

    return credentials
