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
    list_drive_files,
    move_drive_file,
    rename_drive_file,
    upload_drive_file,
)
from app.schemas.drive import (
    DriveDownloadResult,
    DriveFileListResponse,
    DriveFileResponse,
    DriveMoveRequest,
    DriveRenameRequest,
)
from app.services.google_accounts.refresh import get_valid_google_credentials


def list_google_files(
    db: Session,
    user_id: int,
    google_account_id: int,
    page_size: int = 100,
    page_token: str | None = None,
    parent_id: str | None = None,
) -> DriveFileListResponse:

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    with build_drive_client(credentials) as client:
        result = list_drive_files(
            client=client,
            page_size=page_size,
            page_token=page_token,
            parent_id=parent_id,
        )

    return DriveFileListResponse.model_validate(result)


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

    return DriveFileResponse.model_validate(result)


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

    return DriveFileResponse.model_validate(result)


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

    destination = SpooledTemporaryFile(max_size=MAX_DOWNLOAD_SIZE, mode="w+b")  # NOQA : SIM115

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

    return DriveFileResponse.model_validate(result)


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
        metadata = get_drive_files(
            client=client,
            files_id=data.parent_id,
        )

        file = DriveFileResponse.model_validate(metadata)

        destination_metadata = get_drive_files(
            client=client,
            files_id=file_id,
        )

        destination = DriveFileResponse.model_validate(destination_metadata)

        if destination.mime_type != FOLDER_MIME_TYPE:
            raise InvalidDriveDestinationError()

        if file.id == destination.id:
            raise InvalidDriveDestinationError(
                "The destination folder cannot be the same as the file."
            )

        if destination in file.parents:
            return file

        result = move_drive_file(
            client=client,
            file_id=file_id,
            parent_id=data.parent_id,
            previous_parents=file.parents,
        )

        return DriveFileResponse.model_validate(result)
