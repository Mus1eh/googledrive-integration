from typing import Annotated

from fastapi import APIRouter, Cookie, Query, Request, Response

from app.core.config import settings
from app.core.enums import OAuthPurpose
from app.core.exceptions import GoogleOAuthExchangeError, InvalidOAuthStateError
from app.dependencies.authentication import CurrentUser, DBSession
from app.integrations.google.oauth import generate_authorization_url
from app.schemas.drive import DriveFileListResponse
from app.schemas.google import GoogleAccountResponse, GoogleConnectResponse
from app.services.drive.files import list_google_files
from app.services.google_accounts.connect import connect_google_account
from app.services.google_accounts.oauth_state import create_oauth_state

router = APIRouter(prefix="/google", tags=["Google OAuth"])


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
    request: Request,
    code: Annotated[str | None, Query()] = None,
    state: Annotated[str | None, Query()] = None,
    oauth_state: Annotated[str | None, Cookie(alias="google_connect_state")] = None,
    error: Annotated[str | None, Query()] = None,
) -> GoogleAccountResponse:

    print(
        "Received Cookies:", list(request.cookies.items())
    )  # Debugging line to print all cookies
    print(
        "State cookie exists:", oauth_state is not None
    )  # Debugging line to check if the state cookie exists
    print(
        "Callback host:", request.url.hostname
    )  # Debugging line to print the callback host
    print(
        "Cookie secure setting:", settings.COOKIE_SECURE
    )  # Debugging line to print the cookie secure setting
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

    response.delete_cookie(
        key="google_connect_state",
        path="/google/callback",
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )

    response.headers["Cache-Control"] = "no-store"

    return GoogleAccountResponse.model_validate(google_account)


@router.get(
    "/accounts/{google_account_id}/files",
    response_model=DriveFileListResponse,
)
def get_google_files(
    google_account_id: int,
    db: DBSession,
    current_user: CurrentUser,
    page_size: Annotated[int, Query(ge=1, le=100)] = 100,
    page_token: Annotated[str | None, Query()] = None,
) -> DriveFileListResponse:

    return list_google_files(
        db=db,
        user_id=current_user.id,
        google_account_id=google_account_id,
        page_size=page_size,
        page_token=page_token,
    )
