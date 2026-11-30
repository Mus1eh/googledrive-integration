from typing import Any, BinaryIO

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from app.core.exceptions import (
    GoogleDriveAccessDeniedError,
    GoogleDriveAPIError,
    GoogleDriveDownloadTooLargeError,
    GoogleDriveFileNotFoundError,
    GoogleReconnectionRequiredError,
)
from app.core.limits import CHUNK_SIZE, MAX_DOWNLOAD_SIZE
from app.integrations.google.errors import handle_drive_error

DRIVE_FILES_FIELDS = (
    "id,name,mimeType,size,parents,createdTime,modifiedTime,webViewLink,trashed"
)
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"

GOOGLE_EXPORT_FORMATS = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
    "application/vnd.google-apps.presentation": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".pptx",
    ),
}


def escape_query_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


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
    parent_id: str | None = None,
) -> dict[str, Any]:
    query = "trashed = false"

    if parent_id is not None:
        escaped_parent_id = escape_query_value(parent_id)
        query += f"and '{escaped_parent_id}' in parents"

    try:
        return (
            client.files()
            .list(
                q=query,
                pageSize=page_size,
                pageToken=page_token,
                fields=f"nextPageToken,files({DRIVE_FILES_FIELDS})",
            )
            .execute()
        )

    except HttpError as exc:
        handle_drive_error(exc)


def get_drive_files(
    client: Resource,
    files_id: str,
) -> dict[str, Any]:
    try:
        return (
            client.files()
            .get(
                fileId=files_id,
                fields=DRIVE_FILES_FIELDS,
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


def create_drive_folder(
    client: Resource, name: str, parent_id: str = "root"
) -> dict[str, Any]:
    metadata = {
        "name": name,
        "mimeType": FOLDER_MIME_TYPE,
        "parents": [parent_id],
    }

    try:
        return (
            client.files()
            .create(
                body=metadata,
                fields=DRIVE_FILES_FIELDS,
            )
            .execute()
        )
    except HttpError as exc:
        handle_drive_error(exc)


def upload_drive_file(
    client: Resource,
    file: BinaryIO,
    filename: str,
    mime_type: str,
    parent_id: str = "root",
) -> dict[str, Any]:

    metadata = {
        "name": filename,
        "parents": [parent_id],
    }

    media = MediaIoBaseUpload(
        fd=file, mimetype=mime_type, chunksize=CHUNK_SIZE, resumable=True
    )

    try:
        return (
            client.files()
            .create(
                body=metadata,
                media_body=media,
                fields=DRIVE_FILES_FIELDS,
            )
            .execute()
        )

    except HttpError as exc:
        handle_drive_error(exc)


def download_drive_file(
    client: Resource,
    file_id: str,
    destination: BinaryIO,
    export_mime_type: str | None = None,
) -> None:
    try:
        if export_mime_type is not None:
            request = client.files().export_media(
                fileId=file_id,
                mimeType=export_mime_type,
            )
        else:
            request = client.files().get_media(
                fileId=file_id,
            )

        downloader = MediaIoBaseDownload(
            fd=destination,
            request=request,
            chunksize=CHUNK_SIZE,
        )

        done = False

        while not done:
            _, done = downloader.next_chunk()

            if destination.tell() > MAX_DOWNLOAD_SIZE:
                raise GoogleDriveDownloadTooLargeError()

    except HttpError as exc:
        handle_drive_error(exc)


def rename_drive_file(
    client: Resource,
    file_id: str,
    name: str,
) -> dict[str, Any]:

    try:
        return (
            client.files()
            .update(
                fileId=file_id,
                body={"name": name},
                fields=DRIVE_FILES_FIELDS,
            )
            .execute()
        )

    except HttpError as exc:
        handle_drive_error(exc)


def move_drive_file(
    client: Resource,
    file_id: str,
    parent_id: str,
    previous_parents: list[str],
) -> dict[str, Any]:

    try:
        return (
            client.files()
            .update(
                fileId=file_id,
                addParents=parent_id,
                removeParents=",".join(previous_parents),
                fields=DRIVE_FILES_FIELDS,
            )
            .execute()
        )

    except HttpError as exc:
        handle_drive_error(exc)
