from contextlib import nullcontext
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from app.core.enums import DriveSortBy, SortOrder
from app.core.exceptions import InvalidDriveDestinationError
from app.integrations.google.drive import (
    FOLDER_MIME_TYPE,
    build_drive_order_by,
    build_drive_query,
)
from app.schemas.drive import DriveFileFilters, DriveMoveRequest
from app.services.drive import files as files_service


def meta(file_id, mime="text/plain", parents=("root-id",)):
    return {
        "id": file_id,
        "name": file_id,
        "mimeType": mime,
        "parents": list(parents),
    }


def test_query_escapes_quotes_and_combines_filters():
    query = build_drive_query(
        DriveFileFilters(
            parent_id="p1",
            name="o'brien",
            modified_after=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )

    assert query.startswith("trashed = false and 'p1' in parents")
    assert "name contains 'o\\'brien'" in query
    assert "modifiedTime > '2026-01-01T00:00:00+00:00'" in query


def test_order_by():
    filters = DriveFileFilters(
        sort_by=DriveSortBy.MODIFIED_TIME, sort_order=SortOrder.DESCENDING
    )
    assert build_drive_order_by(filters) == "modifiedTime desc"
    assert build_drive_order_by(DriveFileFilters()) == "name_natural"


def test_invalid_date_range_rejected():
    with pytest.raises(ValidationError):
        DriveFileFilters(
            modified_after=datetime(2026, 2, 1, tzinfo=UTC),
            modified_before=datetime(2026, 1, 1, tzinfo=UTC),
        )


@pytest.fixture
def drive(monkeypatch):
    mocks = MagicMock()
    monkeypatch.setattr(
        files_service, "get_valid_google_credentials", lambda **_: object()
    )
    monkeypatch.setattr(
        files_service, "build_drive_client", lambda _: nullcontext(object())
    )
    monkeypatch.setattr(files_service, "get_drive_files", mocks.get)
    monkeypatch.setattr(files_service, "move_drive_file", mocks.move)
    monkeypatch.setattr(files_service, "save_drive_metadata", mocks.save)
    return mocks


def run_move(file_id="file", parent_id="folder"):
    return files_service.move_google_file(
        db=MagicMock(),
        user_id=1,
        google_account_id=1,
        file_id=file_id,
        data=DriveMoveRequest(parent_id=parent_id),
    )


def test_move_file_into_folder(drive):
    drive.get.side_effect = lambda client, files_id: {
        "file": meta("file"),
        "folder": meta("folder", FOLDER_MIME_TYPE),
    }[files_id]
    drive.move.return_value = meta("file", parents=("folder",))

    result = run_move()

    assert result.parents == ["folder"]
    assert drive.move.call_args.kwargs["previous_parents"] == ["root-id"]
    assert drive.move.call_args.kwargs["parent_id"] == "folder"
    drive.save.assert_called_once()


def test_move_into_non_folder_rejected(drive):
    drive.get.side_effect = lambda client, files_id: meta(files_id)

    with pytest.raises(InvalidDriveDestinationError):
        run_move()

    drive.move.assert_not_called()


def test_move_to_current_parent_is_noop(drive):
    drive.get.side_effect = lambda client, files_id: {
        "file": meta("file", parents=("folder",)),
        "folder": meta("folder", FOLDER_MIME_TYPE),
    }[files_id]

    assert run_move().id == "file"
    drive.move.assert_not_called()
