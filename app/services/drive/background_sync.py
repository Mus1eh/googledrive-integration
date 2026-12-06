import logging

from app.core.database import SessionLocal
from app.services.drive.files import sync_google_drive

logger = logging.getLogger(__name__)


def sync_in_background(user_id: int, google_account_id: int) -> None:
    """Sync a Drive account after the response was sent.

    The request's DB session is closed by then, so this opens its own.
    Errors are only logged: the user can always run POST /sync again.
    """

    db = SessionLocal()

    try:
        result = sync_google_drive(
            db=db,
            user_id=user_id,
            google_account_id=google_account_id,
        )
        logger.info(
            "Background sync for account %s: %s files",
            google_account_id,
            result.synced,
        )
    except Exception:
        logger.exception("Background sync failed for account %s", google_account_id)
    finally:
        db.close()
