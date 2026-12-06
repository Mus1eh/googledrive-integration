from collections.abc import Iterator
from datetime import UTC
from typing import Any, BinaryIO

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from app.core.enums import SortOrder
from app.core.exceptions import GoogleDriveDownloadTooLargeError
from app.core.limits import CHUNK_SIZE, MAX_DOWNLOAD_SIZE
from app.integrations.google.errors import handle_drive_error
from app.schemas.drive import DriveFileFilters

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


def build_drive_query(filters: DriveFileFilters) -> str:

    conditions = ["trashed = false"]

    if filters.parent_id is not None:
        parent_id = escape_query_value(filters.parent_id)
        conditions.append(f"'{parent_id}' in parents")

    if filters.name is not None:
        name = escape_query_value(filters.name)
        conditions.append(f"name contains '{name}'")

    if filters.mime_type is not None:
        mime_type = escape_query_value(filters.mime_type)
        conditions.append(f"mimeType = '{mime_type}'")

    if filters.modified_after is not None:
        modified_after = filters.modified_after.astimezone(UTC).isoformat()
        conditions.append(f"modifiedTime > '{modified_after}'")

    if filters.modified_before is not None:
        modified_before = filters.modified_before.astimezone(UTC).isoformat()
        conditions.append(f"modifiedTime < '{modified_before}'")

    return " and ".join(conditions)


def build_drive_order_by(filters: DriveFileFilters) -> str:
    if filters.sort_order == SortOrder.DESCENDING:
        return f"{filters.sort_by.value} desc"

    return filters.sort_by.value


def list_drive_files(
    client: Resource,
    filters: DriveFileFilters,
) -> dict[str, Any]:

    try:
        return (
            client.files()
            .list(
                q=build_drive_query(filters),
                orderBy=build_drive_order_by(filters),
                pageSize=filters.page_size,
                pageToken=filters.page_token,
                fields=f"nextPageToken,files({DRIVE_FILES_FIELDS})",
            )
            .execute()
        )

    except HttpError as exc:
        handle_drive_error(exc)


def iter_drive_file_pages(
    client: Resource,
    page_size: int = 1000,
) -> Iterator[list[dict[str, Any]]]:
    """Yield every non-trashed file the account can see, one API page at a time."""

    page_token: str | None = None

    while True:
        try:
            result = (
                client.files()
                .list(
                    q="trashed = false",
                    pageSize=page_size,
                    pageToken=page_token,
                    fields=f"nextPageToken,files({DRIVE_FILES_FIELDS})",
                )
                .execute()
            )
        except HttpError as exc:
            handle_drive_error(exc)

        yield result.get("files", [])

        page_token = result.get("nextPageToken")

        if page_token is None:
            return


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
        handle_drive_error(exc)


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


def trash_drive_file(
    client: Resource,
    file_id: str,
) -> dict[str, Any]:

    try:
        return (
            client.files()
            .update(
                fileId=file_id,
                body={"trashed": True},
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
