from dataclasses import dataclass
from datetime import datetime
from typing import BinaryIO

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.core.enums import DriveSortBy, SortOrder, StoredFileSortBy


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


class DriveFileFilters(BaseModel):
    page_size: int = Field(default=100, ge=1, le=100)

    page_token: str | None = None

    parent_id: str | None = Field(default=None, min_length=1)

    name: str | None = Field(default=None, min_length=1, max_length=255)

    mime_type: str | None = Field(default=None, min_length=1, max_length=255)

    modified_after: AwareDatetime | None = None
    modified_before: AwareDatetime | None = None

    sort_by: DriveSortBy = DriveSortBy.NAME_NATURAL
    sort_order: SortOrder = SortOrder.ASCENDING

    @model_validator(mode="after")
    def validate_data_range(self):
        if (
            self.modified_after is not None
            and self.modified_before is not None
            and self.modified_after > self.modified_before
        ):
            raise ValueError("modified_after must not exceed modified_before")

        return self


class StoredFileResponse(BaseModel):
    """A file's metadata as stored in the application database."""

    model_config = ConfigDict(from_attributes=True)

    id: str = Field(validation_alias="google_file_id")
    name: str
    mime_type: str
    size: int | None = None
    parent_id: str | None = None
    created_time: datetime | None = None
    modified_time: datetime | None = None
    web_view_link: str | None = None
    trashed: bool = False
    last_synced_at: datetime | None = None


class StoredFileListResponse(BaseModel):
    items: list[StoredFileResponse]
    total: int
    page: int
    page_size: int


class StoredFileFilters(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)

    parent_id: str | None = Field(default=None, min_length=1)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    mime_type: str | None = Field(default=None, min_length=1, max_length=255)
    folders_only: bool = False
    include_trashed: bool = False

    min_size: int | None = Field(default=None, ge=0)
    max_size: int | None = Field(default=None, ge=0)
    modified_after: AwareDatetime | None = None
    modified_before: AwareDatetime | None = None

    sort_by: StoredFileSortBy = StoredFileSortBy.NAME
    sort_order: SortOrder = SortOrder.ASCENDING

    @model_validator(mode="after")
    def validate_ranges(self):
        if (
            self.modified_after is not None
            and self.modified_before is not None
            and self.modified_after > self.modified_before
        ):
            raise ValueError("modified_after must not exceed modified_before")

        if (
            self.min_size is not None
            and self.max_size is not None
            and self.min_size > self.max_size
        ):
            raise ValueError("min_size must not exceed max_size")

        return self


class DriveSyncResponse(BaseModel):
    synced: int
    marked_trashed: int
    synced_at: datetime
