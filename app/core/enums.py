from enum import StrEnum


class OAuthPurpose(StrEnum):
    LOGIN = "login"
    CONNECT = "connect"


class DriveSortBy(StrEnum):
    NAME = "name"
    NAME_NATURAL = "name_natural"
    CREATED_TIME = "createdTime"
    MODIFIED_TIME = "modifiedTime"
    FOLDER = "folder"
    SIZE = "quotaBytesUsed"


class SortOrder(StrEnum):
    DESCENDING = "desc"
    ASCENDING = "asc"


class StoredFileSortBy(StrEnum):
    NAME = "name"
    SIZE = "size"
    CREATED_TIME = "created_time"
    MODIFIED_TIME = "modified_time"
    LAST_SYNCED_AT = "last_synced_at"
