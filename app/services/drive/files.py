from sqlalchemy.orm import Session

from app.integrations.google.drive import build_drive_client, list_drive_files
from app.schemas.drive import DriveFileListResponse
from app.services.google_accounts.refresh import (
    get_valid_google_credentials,
)


def list_google_files(
    db: Session,
    user_id: int,
    google_account_id: int,
    page_size: int = 100,
    page_token: str | None = None,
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
        )

    return DriveFileListResponse.model_validate(result)
