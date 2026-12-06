from datetime import UTC, datetime
from tempfile import SpooledTemporaryFile

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.exceptions import (
    BadRequestError,
    GoogleDriveDownloadNotSupportedError,
    GoogleDriveDownloadTooLargeError,
    InvalidDriveDestinationError,
    PayloadTooLargeError,
)
from app.core.limits import MAX_DOWNLOAD_SIZE, MAX_UPLOAD_SIZE
from app.integrations.google.drive import (
    FOLDER_MIME_TYPE,
    GOOGLE_EXPORT_FORMATS,
    build_drive_client,
    download_drive_file,
    get_drive_files,
    iter_drive_file_pages,
    list_drive_files,
    move_drive_file,
    rename_drive_file,
    trash_drive_file,
    upload_drive_file,
)
from app.schemas.drive import (
    DriveDownloadResult,
    DriveFileFilters,
    DriveFileListResponse,
    DriveFileResponse,
    DriveMoveRequest,
    DriveRenameRequest,
    DriveSyncResponse,
    StoredFileFilters,
    StoredFileListResponse,
)
from app.services.drive.metadata import (
    mark_unsynced_as_trashed,
    query_stored_files,
    save_drive_metadata,
)
from app.services.google_accounts.get_account import get_google_account
from app.services.google_accounts.refresh import get_valid_google_credentials

SPOOL_MEMORY_LIMIT = 10 * 1024 * 1024  # larger downloads spill to disk


def list_google_files(
    db: Session,
    user_id: int,
    google_account_id: int,
    filters: DriveFileFilters,
) -> DriveFileListResponse:

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    with build_drive_client(credentials) as client:
        result = list_drive_files(
            client=client,
            filters=filters,
        )

    response = DriveFileListResponse.model_validate(result)
    save_drive_metadata(db, google_account_id, response.files)

    return response


def get_google_files(
    db: Session,
    user_id: int,
    google_account_id: int,
    file_id: str,
) -> DriveFileResponse:

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    with build_drive_client(credentials) as client:
        result = get_drive_files(client=client, files_id=file_id)

    file = DriveFileResponse.model_validate(result)
    save_drive_metadata(db, google_account_id, [file])

    return file


def upload_google_file(
    db: Session,
    user_id: int,
    google_account_id: int,
    file: UploadFile,
    parent_id: str = "root",
) -> DriveFileResponse:

    filename = (file.filename or "").strip()

    if not filename:
        raise BadRequestError("File name is required.")

    if len(filename) > 255:
        raise BadRequestError("File name must be less than 255 characters.")

    if file.size is None:
        raise BadRequestError("Unable to determine file size.")

    if file.size > MAX_UPLOAD_SIZE:
        raise PayloadTooLargeError("File size exceeds the maximum allowed limit.")

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    file.file.seek(0)

    with build_drive_client(credentials) as client:
        result = upload_drive_file(
            client=client,
            file=file.file,
            filename=filename,
            mime_type=file.content_type or "application/octet-stream",
            parent_id=parent_id,
        )

    uploaded = DriveFileResponse.model_validate(result)
    save_drive_metadata(db, google_account_id, [uploaded])

    return uploaded


def download_google_file(
    db: Session,
    user_id: int,
    google_account_id: int,
    file_id: str,
) -> DriveDownloadResult:

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    destination = SpooledTemporaryFile(max_size=SPOOL_MEMORY_LIMIT, mode="w+b")  # NOQA : SIM115

    try:
        with build_drive_client(credentials) as client:
            metadata = get_drive_files(
                client=client,
                files_id=file_id,
            )

            file = DriveFileResponse.model_validate(metadata)

            filename = file.name
            mime_type = file.mime_type
            export_mime_type = None

            if mime_type == FOLDER_MIME_TYPE:
                raise GoogleDriveDownloadNotSupportedError(
                    "Folders cannot be downloaded directly."
                )

            if mime_type in GOOGLE_EXPORT_FORMATS:
                export_mime_type, extension = GOOGLE_EXPORT_FORMATS[mime_type]
                mime_type = export_mime_type

                if not filename.lower().endswith(extension):
                    filename += extension
            elif mime_type.startswith("application/vnd.google-apps."):
                raise GoogleDriveDownloadNotSupportedError()

            elif file.size is not None and file.size > MAX_DOWNLOAD_SIZE:
                raise GoogleDriveDownloadTooLargeError()

            download_drive_file(
                client=client,
                file_id=file_id,
                destination=destination,
                export_mime_type=export_mime_type,
            )
        destination.seek(0, 2)
        size = destination.tell()
        destination.seek(0)

        return DriveDownloadResult(
            file=destination,
            filename=filename,
            mime_type=mime_type,
            size=size,
        )
    except Exception:
        destination.close()
        raise


def rename_google_file(
    db: Session,
    user_id: int,
    google_account_id: int,
    file_id: str,
    data: DriveRenameRequest,
) -> DriveFileResponse:

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    with build_drive_client(credentials) as client:
        result = rename_drive_file(
            client=client,
            file_id=file_id,
            name=data.name,
        )

    renamed = DriveFileResponse.model_validate(result)
    save_drive_metadata(db, google_account_id, [renamed])

    return renamed


def move_google_file(
    db: Session,
    user_id: int,
    google_account_id: int,
    file_id: str,
    data: DriveMoveRequest,
) -> DriveFileResponse:

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    with build_drive_client(credentials) as client:
        file = DriveFileResponse.model_validate(
            get_drive_files(client=client, files_id=file_id)
        )

        destination = DriveFileResponse.model_validate(
            get_drive_files(client=client, files_id=data.parent_id)
        )

        if destination.mime_type != FOLDER_MIME_TYPE:
            raise InvalidDriveDestinationError()

        if file.id == destination.id:
            raise InvalidDriveDestinationError(
                "The destination folder cannot be the same as the file."
            )

        if file.parents == [destination.id]:
            save_drive_metadata(db, google_account_id, [file])
            return file

        result = move_drive_file(
            client=client,
            file_id=file_id,
            parent_id=destination.id,
            previous_parents=file.parents,
        )

    moved = DriveFileResponse.model_validate(result)
    save_drive_metadata(db, google_account_id, [moved])

    return moved


def trash_google_file(
    db: Session,
    user_id: int,
    google_account_id: int,
    file_id: str,
) -> None:

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    with build_drive_client(credentials) as client:
        result = trash_drive_file(client=client, file_id=file_id)

    save_drive_metadata(
        db, google_account_id, [DriveFileResponse.model_validate(result)]
    )


def sync_google_drive(
    db: Session,
    user_id: int,
    google_account_id: int,
) -> DriveSyncResponse:
    """Full sync: store every file Drive returns, then flag rows it no longer has."""

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    started_at = datetime.now(UTC)
    synced = 0

    with build_drive_client(credentials) as client:
        for page in iter_drive_file_pages(client):
            files = [DriveFileResponse.model_validate(item) for item in page]
            save_drive_metadata(db, google_account_id, files)
            synced += len(files)

    marked_trashed = mark_unsynced_as_trashed(db, google_account_id, started_at)

    return DriveSyncResponse(
        synced=synced,
        marked_trashed=marked_trashed,
        synced_at=started_at,
    )


def list_stored_files(
    db: Session,
    user_id: int,
    google_account_id: int,
    filters: StoredFileFilters,
) -> StoredFileListResponse:

    get_google_account(db=db, user_id=user_id, google_account_id=google_account_id)

    return query_stored_files(db, google_account_id, filters)
