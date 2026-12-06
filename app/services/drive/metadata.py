from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import asc, desc, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.enums import SortOrder
from app.integrations.google.drive import FOLDER_MIME_TYPE
from app.models.drive_file import DriveFile
from app.schemas.drive import (
    DriveFileResponse,
    StoredFileFilters,
    StoredFileListResponse,
    StoredFileResponse,
)


def save_drive_metadata(
    db: Session,
    google_account_id: int,
    files: Iterable[DriveFileResponse],
) -> None:
    """Upsert Drive file metadata for one Google account and commit."""

    now = datetime.now(UTC)

    rows = {
        file.id: {
            "google_account_id": google_account_id,
            "google_file_id": file.id,
            "name": file.name,
            "mime_type": file.mime_type,
            "size": file.size,
            "parent_id": file.parents[0] if file.parents else None,
            "created_time": file.created_time,
            "modified_time": file.modified_time,
            "web_view_link": file.web_view_link,
            "trashed": file.trashed,
            "last_synced_at": now,
            "created_at": now,
        }
        for file in files
    }

    if not rows:
        return

    statement = insert(DriveFile).values(list(rows.values()))

    statement = statement.on_conflict_do_update(
        constraint="uq_google_account_file",
        set_={
            column: statement.excluded[column]
            for column in (
                "name",
                "mime_type",
                "size",
                "parent_id",
                "created_time",
                "modified_time",
                "web_view_link",
                "trashed",
                "last_synced_at",
            )
        },
    )

    db.execute(statement)
    db.commit()


def mark_unsynced_as_trashed(
    db: Session,
    google_account_id: int,
    synced_before: datetime,
) -> int:
    """Flag rows a full sync did not see (deleted or trashed outside the app)."""

    result = db.execute(
        update(DriveFile)
        .where(
            DriveFile.google_account_id == google_account_id,
            DriveFile.trashed.is_(False),
            (DriveFile.last_synced_at.is_(None))
            | (DriveFile.last_synced_at < synced_before),
        )
        .values(trashed=True)
    )
    db.commit()

    return result.rowcount


def query_stored_files(
    db: Session,
    google_account_id: int,
    filters: StoredFileFilters,
) -> StoredFileListResponse:

    conditions = [DriveFile.google_account_id == google_account_id]

    if not filters.include_trashed:
        conditions.append(DriveFile.trashed.is_(False))

    if filters.parent_id is not None:
        conditions.append(DriveFile.parent_id == filters.parent_id)

    if filters.name is not None:
        conditions.append(DriveFile.name.icontains(filters.name, autoescape=True))

    if filters.mime_type is not None:
        conditions.append(DriveFile.mime_type == filters.mime_type)

    if filters.folders_only:
        conditions.append(DriveFile.mime_type == FOLDER_MIME_TYPE)

    if filters.min_size is not None:
        conditions.append(DriveFile.size >= filters.min_size)

    if filters.max_size is not None:
        conditions.append(DriveFile.size <= filters.max_size)

    if filters.modified_after is not None:
        conditions.append(DriveFile.modified_time > filters.modified_after)

    if filters.modified_before is not None:
        conditions.append(DriveFile.modified_time < filters.modified_before)

    total = db.scalar(select(func.count()).select_from(DriveFile).where(*conditions))

    direction = desc if filters.sort_order == SortOrder.DESCENDING else asc
    sort_column = getattr(DriveFile, filters.sort_by.value)

    rows = db.scalars(
        select(DriveFile)
        .where(*conditions)
        .order_by(direction(sort_column).nulls_last(), DriveFile.id)
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    ).all()

    return StoredFileListResponse(
        items=[StoredFileResponse.model_validate(row) for row in rows],
        total=total or 0,
        page=filters.page,
        page_size=filters.page_size,
    )
