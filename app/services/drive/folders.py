from sqlalchemy.orm import Session

from app.integrations.google.drive import (
    build_drive_client,
    create_drive_folder,
)
from app.schemas.drive import (
    DriveFileResponse,
    DriveFolderCreate,
)
from app.services.drive.metadata import save_drive_metadata
from app.services.google_accounts.refresh import (
    get_valid_google_credentials,
)


def create_google_folder(
    db: Session,
    user_id: int,
    google_account_id: int,
    data: DriveFolderCreate,
) -> DriveFileResponse:

    credentials = get_valid_google_credentials(
        db=db,
        user_id=user_id,
        google_account_id=google_account_id,
    )

    with build_drive_client(credentials) as client:
        result = create_drive_folder(
            client=client,
            name=data.name,
            parent_id=data.parent_id,
        )

    folder = DriveFileResponse.model_validate(result)
    save_drive_metadata(db, google_account_id, [folder])

    return folder
