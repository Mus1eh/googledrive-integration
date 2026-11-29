from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.google_account import GoogleAccount


def list_google_accounts(
    db: Session,
    user_id: int,
) -> list[GoogleAccount]:

    return list(
        db.scalars(
            select(GoogleAccount)
            .where(GoogleAccount.user_id == user_id)
            .order_by(GoogleAccount.created_at.desc())
        ).all()
    )
