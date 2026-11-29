from datetime import datetime

from pydantic import BaseModel, Field


class DriveFileResponse(BaseModel):
    id: str
    name: str
    mime_type: str = Field(validation_alias="mimeType")
    size: int | None = None
    parents: list[str] = Field(default_factory=list)
    created_time: datetime | None = Field(
        default=None,
        validation_alias="createdTime",
    )
    modified_time: datetime | None = Field(
        default=None,
        validation_alias="modifiedTime",
    )
    web_view_link: str | None = Field(
        default=None,
        validation_alias="webViewLink",
    )


class DriveFileListResponse(BaseModel):
    files: list[DriveFileResponse] = Field(default_factory=list)
    next_page_token: str | None = Field(
        default=None,
        validation_alias="nextPageToken",
    )
