# Architecture and Technical Decisions

## Overview

The app is a FastAPI service. Users log in, connect a Google Drive account, and manage their
files through the API. A copy of each file's metadata is saved in PostgreSQL.

## Layers

```
Router  ->  Service  ->  Integration  ->  Google Drive API
                |
                +---->  Database (SQLAlchemy models)
```

- **Router** (`app/router`): defines the URLs, reads the request and returns the response.
  No business logic here.
- **Service** (`app/services`): the actual logic. For example: check the account belongs to
  the user, get valid tokens, call Drive, save metadata.
- **Integration** (`app/integrations/google`): the only code that talks to Google. If the
  Google API changes, only this folder changes.
- **Schemas** (`app/schemas`): Pydantic models that validate input and shape the output.
- **Models** (`app/models`): the database tables.

I kept these separate so each file has one job and is easy to test.

## Authentication

- Email + password login returns a short-lived JWT access token and a refresh token.
  Passwords are hashed with Argon2.
- Users can also log in with Google OAuth2.
- Connecting a Drive account is a separate OAuth flow, so a user can connect several
  Google accounts.

## Google OAuth and tokens

- The OAuth flow uses a `state` value (stored in the database and in a cookie) and PKCE to
  protect against forged callbacks.
- Google access and refresh tokens are **encrypted with Fernet** before being saved.
- Before each Drive call the service checks if the access token is expired and refreshes it
  automatically. If Google says the refresh token is no longer valid, the user gets a
  "reconnect your account" error.
- Every Drive call first checks that the Google account belongs to the logged-in user.

## File metadata in PostgreSQL

The `drive_files` table stores: Google file id, name, size, MIME type, parent folder,
created/modified time, web link, trashed flag, `last_synced_at`, and `created_at`
(when we first saw the file).

- It has a unique constraint on `(google_account_id, google_file_id)`.
- Metadata is saved with an **upsert** (`INSERT ... ON CONFLICT DO UPDATE`). The same file
  can be listed, renamed or moved many times and always ends up as one row.
- It is saved automatically whenever a file is listed, fetched, uploaded, renamed, moved or
  trashed.
- `POST /sync` walks the whole Drive and saves everything. Rows that were not returned by
  Drive any more are marked as trashed.
- A sync also runs automatically in the background right after an account is connected
  (FastAPI background task with its own DB session). If it fails it is only logged and the
  user can run `POST /sync` again.
- `GET /metadata` searches this stored copy without calling Google, so it is fast.

**Trade-off:** the stored copy can be out of date if files change directly in Drive. Running
sync fixes that.

## Filtering, sorting and pagination

- Live listing (`/files`) sends the filters to Drive as a query, so Drive does the work.
  Drive only supports page tokens, so pagination uses `next_page_token`.
- Stored listing (`/metadata`) uses SQL filters, `ORDER BY` and page numbers with a total
  count.
- User text is escaped before being put in a Drive query.

## Uploads and downloads

- Uploads are sent to Drive in chunks (resumable upload) with a 100 MB limit.
- Downloads are read in chunks into a temporary file (memory for small files, disk for
  bigger ones) and streamed to the client. Folders cannot be downloaded.
- Google Docs, Sheets and Slides cannot be downloaded directly, so they are exported as
  `.docx`, `.xlsx` and `.pptx`.
- "Delete" moves the file to the Drive trash, so it can be recovered.

## Error handling

Errors are custom exception classes (`app/core/exceptions.py`) with a status code and a
message. One handler turns them into JSON responses. Google API errors are translated in
one place (`handle_drive_error`):

| Google | Our response |
|---|---|
| 401 | reconnect your Google account |
| 403 | access denied |
| 404 | file or folder not found |
| other | 502 Drive API error |

## Configuration and migrations

- All settings come from environment variables (`.env`), read with `pydantic-settings`.
  See `.env.example`.
- The database schema is managed only with Alembic migrations.

## Possible improvements

- Use Drive's `changes` API for incremental sync.
- Rate limiting and a frontend demo.
