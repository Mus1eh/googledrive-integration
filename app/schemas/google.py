from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr


class GoogleConnectResponse(BaseModel):
    authorization_url: str


class GoogleLoginResponse(BaseModel):
    authorization_url: str


class GoogleUserInfo(BaseModel):
    google_user_id: str
    email: EmailStr
    email_verified: bool


class GoogleAccountResponse(BaseModel):
    id: int
    google_email: EmailStr
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
