from collections.abc import Iterator
from typing import Annotated, BinaryIO
from urllib.parse import quote

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Cookie,
    File,
    Form,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from app.core.config import settings
from app.core.enums import OAuthPurpose
from app.core.exceptions import GoogleOAuthExchangeError, InvalidOAuthStateError
from app.core.limits import CHUNK_SIZE
from app.dependencies.authentication import CurrentUser, DBSession
from app.integrations.google.oauth import generate_authorization_url
from app.schemas.drive import (
    DriveFileFilters,
    DriveFileListResponse,
    DriveFileResponse,
    DriveFolderCreate,
    DriveMoveRequest,
    DriveRenameRequest,
    DriveSyncResponse,
    StoredFileFilters,
    StoredFileListResponse,
)
from app.schemas.google import (
    GoogleAccountResponse,
    GoogleConnectResponse,
)
from app.services.drive.background_sync import sync_in_background
from app.services.drive.files import (
    download_google_file,
    get_google_files,
    list_google_files,
    list_stored_files,
    move_google_file,
    rename_google_file,
    sync_google_drive,
    trash_google_file,
    upload_google_file,
)
from app.services.drive.folders import create_google_folder
from app.services.google_accounts.connect import connect_google_account
from app.services.google_accounts.disconnect import disconnect_google_account
from app.services.google_accounts.get_account import get_google_account
from app.services.google_accounts.list_accounts import list_google_accounts
from app.services.google_accounts.oauth_state import create_oauth_state

router = APIRouter(prefix="/google", tags=["Google OAuth"])
drive_router = APIRouter(prefix="/google", tags=["Google Drive"])


def stream_file(file: BinaryIO) -> Iterator[bytes]:
    try:
        while chunk := file.read(CHUNK_SIZE):
            yield chunk
    finally:
        file.close()


@router.post("/connect", response_model=GoogleConnectResponse)
def connect_google(
    current_user: CurrentUser,
    db: DBSession,
    response: Response,
) -> GoogleConnectResponse:

    state, code_verifier = create_oauth_state(
        db=db, purpose=OAuthPurpose.CONNECT, user_id=current_user.id
    )

    authorization_url = generate_authorization_url(
        state, code_verifier, purpose=OAuthPurpose.CONNECT
    )

    response.set_cookie(
        key="google_connect_state",
        value=state,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.OAUTH_STATE_EXPIRE_MINUTES * 60,
        path="/google/callback",
    )

    return GoogleConnectResponse(authorization_url=authorization_url)


@router.get("/callback", response_model=GoogleAccountResponse)
def google_callback(
    db: DBSession,
    response: Response,
    background_tasks: BackgroundTasks,
    code: Annotated[str | None, Query()] = None,
    state: Annotated[str | None, Query()] = None,
    oauth_state: Annotated[str | None, Cookie(alias="google_connect_state")] = None,
    error: Annotated[str | None, Query()] = None,
) -> GoogleAccountResponse:

    if error:
        raise GoogleOAuthExchangeError()

    if not state:
        raise InvalidOAuthStateError("missing callback state")

    if not oauth_state:
        raise InvalidOAuthStateError("missing oauth_state cookie")

    if not code:
        raise GoogleOAuthExchangeError()

    google_account = connect_google_account(
        db=db,
        code=code,
        state=state,
        browser_state=oauth_state,
    )

    # import the drive metadata after the response is sent
    background_tasks.add_task(
        sync_in_background, google_account.user_id, google_account.id
    )

    response.delete_cookie(
        key="google_connect_state",
        path="/google/callback",
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )

    response.headers["Cache-Control"] = "no-store"

    return GoogleAccountResponse.model_validate(google_account)


@drive_router.get(
    "/accounts/{google_account_id}/files",
    response_model=DriveFileListResponse,
)
def google_files(
    google_account_id: int,
    db: DBSession,
    current_user: CurrentUser,
    filters: Annotated[DriveFileFilters, Query()],
) -> DriveFileListResponse:
    return list_google_files(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        filters=filters,
    )


@router.get("/accounts", response_model=list[GoogleAccountResponse])
def get_google_accounts(
    db: DBSession,
    current_user: CurrentUser,
):
    return list_google_accounts(db=db, user_id=current_user.id)


@router.get("/accounts/{google_account_id}", response_model=GoogleAccountResponse)
def get_connected_google_account(
    google_account_id: int,
    db: DBSession,
    current_user: CurrentUser,
):
    return get_google_account(
        db=db, user_id=current_user.id, google_account_id=google_account_id
    )


@router.delete("/accounts/{google_account_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_connected_google_account(
    google_account_id: int,
    db: DBSession,
    current_user: CurrentUser,
) -> None:
    disconnect_google_account(
        db=db, user_id=current_user.id, google_account_id=google_account_id
    )


@drive_router.get(
    "/accounts/{google_account_id}/files/{file_id}", response_model=DriveFileResponse
)
def get_google_file_metadata(
    google_account_id: int,
    file_id: str,
    db: DBSession,
    current_user: CurrentUser,
) -> DriveFileResponse:
    return get_google_files(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        file_id=file_id,
    )


@drive_router.post(
    "/accounts/{google_account_id}/folders",
    response_model=DriveFileResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_google_drive_folder(
    google_account_id: int,
    data: DriveFolderCreate,
    db: DBSession,
    current_user: CurrentUser,
) -> DriveFileResponse:
    return create_google_folder(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        data=data,
    )


@drive_router.post(
    "/accounts/{google_account_id}/files/upload",
    response_model=DriveFileResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_google_drive_file(
    google_account_id: int,
    db: DBSession,
    current_user: CurrentUser,
    file: Annotated[UploadFile, File()],
    parent_id: Annotated[str | None, Form(min_length=1)] = "root",
) -> DriveFileResponse:
    return upload_google_file(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        file=file,
        parent_id=parent_id,
    )


@drive_router.get(
    "/accounts/{google_account_id}/files/{file_id}/download",
    response_class=StreamingResponse,
)
def download_google_drive_file(
    google_account_id: int,
    file_id: str,
    db: DBSession,
    current_user: CurrentUser,
) -> StreamingResponse:

    result = download_google_file(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        file_id=file_id,
    )

    encoded_filename = quote(result.filename, safe="")

    return StreamingResponse(
        content=stream_file(result.file),
        media_type=result.mime_type,
        headers={
            "Content-Disposition": (f"attachment; filename*=UTF-8''{encoded_filename}"),
            "Content-Length": str(result.size),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
        background=BackgroundTask(result.file.close),
    )


@drive_router.patch(
    "/accounts/{google_account_id}/files/{file_id}/rename",
    response_model=DriveFileResponse,
)
def rename_google_drive_file(
    google_account_id: int,
    file_id: str,
    data: DriveRenameRequest,
    db: DBSession,
    current_user: CurrentUser,
) -> DriveFileResponse:
    return rename_google_file(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        file_id=file_id,
        data=data,
    )


@drive_router.patch(
    "/accounts/{google_account_id}/files/{file_id}/move",
    response_model=DriveFileResponse,
)
def move_google_drive_file(
    google_account_id: int,
    file_id: str,
    data: DriveMoveRequest,
    db: DBSession,
    current_user: CurrentUser,
) -> DriveFileResponse:
    return move_google_file(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        file_id=file_id,
        data=data,
    )


@drive_router.delete(
    "/accounts/{google_account_id}/files/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def trash_google_drive_file(
    google_account_id: int,
    file_id: str,
    db: DBSession,
    current_user: CurrentUser,
) -> None:
    trash_google_file(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        file_id=file_id,
    )


@drive_router.post(
    "/accounts/{google_account_id}/sync",
    response_model=DriveSyncResponse,
)
def sync_google_drive_metadata(
    google_account_id: int,
    db: DBSession,
    current_user: CurrentUser,
) -> DriveSyncResponse:
    """Import all file metadata from Drive into the database."""
    return sync_google_drive(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
    )


@drive_router.get(
    "/accounts/{google_account_id}/metadata",
    response_model=StoredFileListResponse,
)
def list_stored_google_files(
    google_account_id: int,
    db: DBSession,
    current_user: CurrentUser,
    filters: Annotated[StoredFileFilters, Query()],
) -> StoredFileListResponse:
    """List file metadata stored in the database (no Drive API call)."""
    return list_stored_files(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        filters=filters,
    )
