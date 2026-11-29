import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.encryption import Encryption
from app.core.enums import OAuthPurpose
from app.core.exceptions import InvalidOAuthStateError
from app.models.oauth_state import OAuthState


def create_oauth_state(
    db: Session, purpose: OAuthPurpose, user_id: int | None = None
) -> tuple[str, str]:

    if purpose == OAuthPurpose.LOGIN and user_id is not None:
        raise InvalidOAuthStateError("Login purpose should not have a user_id.")

    if purpose == OAuthPurpose.CONNECT and user_id is None:
        raise InvalidOAuthStateError("CONNECT purpose should have a user_id.")

    state = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)

    state_hash = hashlib.sha256(state.encode()).hexdigest()

    encrypted_verifier = Encryption.encrypt(code_verifier)

    expires_at = datetime.now(UTC) + timedelta(
        minutes=settings.OAUTH_STATE_EXPIRE_MINUTES
    )

    oauth_state = OAuthState(
        user_id=user_id,
        purpose=purpose,
        state_hash=state_hash,
        code_verifier=encrypted_verifier,
        expires_at=expires_at,
    )

    try:
        db.add(oauth_state)
        db.commit()

    except Exception:
        db.rollback()
        raise

    return state, code_verifier


def consume_oauth_state(
    db: Session, state: str, browser_state: str, expected_purpose: OAuthPurpose
) -> tuple[int | None, str]:

    if not state or not browser_state:
        raise InvalidOAuthStateError("Missing state or browser state.")

    if not secrets.compare_digest(state.encode(), browser_state.encode()):
        raise InvalidOAuthStateError("State and cookie mismatch.")

    state_hash = hashlib.sha256(state.encode()).hexdigest()

    try:
        oauth_state = db.scalar(
            select(OAuthState)
            .where(OAuthState.state_hash == state_hash)
            .with_for_update()
        )

        now = datetime.now(UTC)

        if not state or not browser_state:
            raise InvalidOAuthStateError("Missing state or browser state.")

        if not secrets.compare_digest(state.encode(), browser_state.encode()):
            raise InvalidOAuthStateError("State and cookie mismatch.")

        user_id = oauth_state.user_id

        code_verifier = Encryption.decrypt(oauth_state.code_verifier)

        oauth_state.used_at = now

        db.commit()

    except Exception:
        db.rollback()
        raise

    return user_id, code_verifier
