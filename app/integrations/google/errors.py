from typing import NoReturn

from googleapiclient.errors import HttpError

from app.core.exceptions import (
    GoogleDriveAccessDeniedError,
    GoogleDriveAPIError,
    GoogleDriveFileNotFoundError,
    GoogleReconnectionRequiredError,
)


def handle_drive_error(exc: HttpError) -> NoReturn:
    status_code = exc.resp.status

    if status_code == 401:
        raise GoogleReconnectionRequiredError() from exc

    if status_code == 403:
        raise GoogleDriveAccessDeniedError() from exc

    if status_code == 404:
        raise GoogleDriveFileNotFoundError() from exc

    raise GoogleDriveAPIError() from exc
