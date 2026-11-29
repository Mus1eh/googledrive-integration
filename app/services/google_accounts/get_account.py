from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import GoogleAccountNotFoundError
from app.models.google_account import GoogleAccount


def get_google_account(
    db: Session,
    user_id: int,
    google_account_id: int,
) -> GoogleAccount:

    google_account = db.scalar(
        select(GoogleAccount).where(
            GoogleAccount.id == google_account_id,
            GoogleAccount.user_id == user_id,
        )
    )

    if google_account is None:
        raise GoogleAccountNotFoundError()

    return google_account
