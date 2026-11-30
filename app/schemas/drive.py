from dataclasses import dataclass
from datetime import datetime
from typing import BinaryIO

from pydantic import BaseModel, Field, field_validator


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
    trashed: bool = False


class DriveFileListResponse(BaseModel):
    files: list[DriveFileResponse] = Field(default_factory=list)
    next_page_token: str | None = Field(
        default=None,
        validation_alias="nextPageToken",
    )


class DriveFolderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: str = Field(default="root", min_length=1)

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if isinstance(v, str):
            return v.strip()

        return v


@dataclass
class DriveDownloadResult:
    file: BinaryIO
    filename: str
    mime_type: str
    size: int


class DriveRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value


class DriveMoveRequest(BaseModel):
    parent_id: str = Field(
        min_length=1,
    )

    @field_validator("parent_id", mode="before")
    @classmethod
    def validate_parent_id(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value
