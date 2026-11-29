from sqlalchemy.orm import Session

from app.services.google_accounts.get_account import get_google_account


def disconnect_google_account(
    db: Session,
    user_id: int,
    google_account_id: int,
) -> None:

    try:
        google_account = get_google_account(
            db=db,
            user_id=user_id,
            google_account_id=google_account_id,
        )

        db.delete(google_account)
        db.commit()

    except Exception:
        db.rollback()
        raise
