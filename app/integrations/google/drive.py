from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from app.core.exceptions import (
    GoogleDriveAccessDeniedError,
    GoogleDriveAPIError,
    GoogleDriveFileNotFoundError,
    GoogleReconnectionRequiredError,
)


def build_drive_client(credentials: Credentials) -> Resource:
    return build(
        serviceName="drive",
        version="v3",
        credentials=credentials,
        cache_discovery=False,
    )


def list_drive_files(
    client: Resource,
    page_size: int = 100,
    page_token: str | None = None,
) -> dict[str, Any]:
    try:
        return (
            client.files()
            .list(
                q="trashed = false",
                pageSize=page_size,
                pageToken=page_token,
                fields=(
                    "nextPageToken,"
                    "files(id,name,mimeType,size,parents,"
                    "createdTime,modifiedTime,webViewLink)"
                ),
            )
            .execute()
        )

    except HttpError as exc:
        status_code = exc.resp.status

        if status_code == 401:
            raise GoogleReconnectionRequiredError() from exc
        if status_code == 403:
            raise GoogleDriveAccessDeniedError() from exc

        if status_code == 404:
            raise GoogleDriveFileNotFoundError() from exc

        raise GoogleDriveAPIError() from exc
