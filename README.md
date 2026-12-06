# Google Drive Integration Service

A REST API built with FastAPI that lets users connect their Google Drive account,
browse files, upload, download, rename, move and trash files and folders, and keeps a copy of the
file metadata in PostgreSQL.

## Features

- Register / login with email and password, or log in with Google
- Connect one or more Google Drive accounts
- Browse Drive files with filtering, sorting and pagination
- Upload, download, rename, move, create folders, move to trash
- File metadata (id, name, size, MIME type, timestamps, ...) stored in PostgreSQL
- Sync endpoint to import all Drive metadata, and a fast database-backed search
- Google tokens are encrypted in the database and refreshed automatically
- Alembic migrations, Swagger docs, consistent error responses

## Tech stack

Python 3.12, FastAPI, PostgreSQL, SQLAlchemy, Alembic, Pydantic, Google Drive API.

## Setup

### 1. Google Cloud

1. Create a project at https://console.cloud.google.com
2. Go to **APIs & Services -> Library** and enable the **Google Drive API**.
3. Go to **OAuth consent screen**, set it up, and add your Google account as a test user.
4. Go to **Credentials -> Create credentials -> OAuth client ID** (type: *Web application*).
5. Add these **Authorized redirect URIs**:
   - `http://localhost:8000/auth/google/callback`
   - `http://localhost:8000/google/callback`
6. Copy the client ID and client secret.

### 2. Database

Create an empty PostgreSQL database:

```bash
createdb google_integration
```

### 3. Install and configure

```bash
uv sync
cp .env.example .env
```

Open `.env` and fill in the values (database URL, Google client ID/secret, JWT secret and the
token encryption key - the generate commands are in `.env.example`).

### 4. Run migrations

```bash
uv run alembic upgrade head
```

### 5. Start the server

```bash
uv run uvicorn app.main:app --reload
```

Open the docs at http://localhost:8000/docs

> Use `localhost` everywhere (not `127.0.0.1`). The OAuth state cookie is tied to the host,
> so mixing them breaks the Google callback.

## How to use it

1. `POST /auth/register`, then `POST /auth/login` to get an access token.
   In Swagger click **Authorize** and paste the token.
2. `POST /google/connect` returns an `authorization_url`. Open it in the browser,
   approve access, and Google sends you back to `/google/callback`.
   The app then syncs your Drive metadata into the database in the background.
3. `GET /google/accounts` to see your connected accounts and their ids.
4. Use the Drive endpoints with that account id.

## Demo frontend

A simple page to try the API without Swagger: http://localhost:8000/ui/

Register, login, click **Connect Google account** (the Google sign-in opens in a popup), then
browse folders, search, sort, upload, download, rename, move, trash and create folders.
Use the **Stored in database** tab to browse the saved metadata. Click **Sync metadata**
first so the stored copy (and the folder list used by *Move*) is filled.

It is a single file: `app/static/index.html`.

## Endpoints

Authentication (`/auth`): `register`, `login`, `refresh`, `logout`, `logout-all`, `me`,
`login/google`, `google/callback`.

Google accounts (`/google`):

| Method | Path | What it does |
|---|---|---|
| POST | `/connect` | Start connecting a Drive account |
| GET | `/callback` | Google redirects here after approval |
| GET | `/accounts` | List connected accounts |
| GET | `/accounts/{id}` | Get one account |
| DELETE | `/accounts/{id}` | Disconnect an account |

Drive (`/google/accounts/{id}`):

| Method | Path | What it does |
|---|---|---|
| GET | `/files` | List files from Drive (filter, sort, paginate) |
| GET | `/files/{file_id}` | Get one file's metadata |
| POST | `/files/upload` | Upload a file (max 100 MB) |
| GET | `/files/{file_id}/download` | Download a file (Google Docs/Sheets/Slides are exported) |
| PATCH | `/files/{file_id}/rename` | Rename a file or folder |
| PATCH | `/files/{file_id}/move` | Move to another folder |
| DELETE | `/files/{file_id}` | Move to trash |
| POST | `/folders` | Create a folder |
| POST | `/sync` | Import all Drive metadata into the database |
| GET | `/metadata` | Search the metadata stored in the database |

### Filtering, sorting and pagination

`GET /files` (live from Drive): `page_size` (1-100), `page_token`, `parent_id`, `name`,
`mime_type`, `modified_after`, `modified_before`, `sort_by`, `sort_order`.
Use `next_page_token` from the response to get the next page.

`GET /metadata` (from the database): `page`, `page_size` (1-200), `parent_id`, `name`,
`mime_type`, `folders_only`, `include_trashed`, `min_size`, `max_size`, `modified_after`,
`modified_before`, `sort_by`, `sort_order`. The response includes `total`.

## Tests

```bash
uv run pytest
```

## Project structure

```
app/
  main.py          FastAPI app
  core/            config, database, security, exceptions
  dependencies/    current user / DB session
  router/          API routes
  services/        business logic
  integrations/    code that talks to Google
  models/          SQLAlchemy models
  schemas/         Pydantic schemas
  static/          demo frontend (index.html)
alembic/           migrations
tests/
docs/ARCHITECTURE.md
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design decisions.
