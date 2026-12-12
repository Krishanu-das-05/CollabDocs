# CollabDocs

Backend API for a collaborative document platform: users create workspaces, invite collaborators with
role-based permissions, write versioned documents, tag them, discuss them in threaded comments, and every
change lands in an audit trail. Built with Django 5.2, Django REST Framework and PostgreSQL. API only;
Postman is the client.

**Demo video:** _add the Loom / Google Drive link here_

## Contents

- [Tech stack](#tech-stack)
- [Setup](#setup)
- [Apply migrations](#apply-migrations)
- [Run the server](#run-the-server)
- [Run the tests](#run-the-tests)
- [Postman collection](#postman-collection)
- [API endpoints](#api-endpoints)
- [Data model](#data-model)
- [Design notes](#design-notes)

## Tech stack

| Concern | Choice |
| --- | --- |
| Framework | Django 5.2 LTS, Django REST Framework 3.18 |
| Database | PostgreSQL (psycopg 3) |
| Auth | DRF token authentication, Argon2 password hashing |
| Config | Environment variables loaded from `.env` with python-dotenv |

All dependencies are pinned in `requirements.txt` (runtime) and `requirements-dev.txt` (adds the `ruff` linter).

## Setup

Prerequisites: Python 3.10+ and a running PostgreSQL server (14 or newer).

```bash
git clone https://github.com/Krishanu-das-05/CollabDocs.git
cd CollabDocs

python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt        # or requirements-dev.txt for the linter too
```

Create the database and a role for the app (in `psql` as a superuser):

```sql
CREATE ROLE collabdocs WITH LOGIN PASSWORD '<choose-a-password>' CREATEDB;  -- CREATEDB lets the test runner create its test DB
CREATE DATABASE collabdocs OWNER collabdocs;
```

Copy the example environment file and fill in real values. `.env` is git-ignored; never commit it.

```bash
cp .env.example .env
```

| Variable | Required | Description |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | yes | Long random string, e.g. `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DJANGO_DEBUG` | no | `True` for local development (default `False`) |
| `DJANGO_ALLOWED_HOSTS` | no | Comma-separated hosts (default `localhost,127.0.0.1`) |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | yes | PostgreSQL database, role and password |
| `DB_HOST`, `DB_PORT` | no | Default `localhost` / `5432` |
| `DB_CONN_MAX_AGE` | no | Persistent connection lifetime in seconds (default `60`) |
| `AUTH_THROTTLE_RATE` | no | Rate limit for registration and login (default `20/min`) |
| `REQUEST_LOG_LEVEL` | no | Level of the request-logging middleware (default `INFO`) |

## Apply migrations

All migrations are committed and apply cleanly to an empty database:

```bash
python manage.py migrate
```

Optionally create an admin user for the Django admin at `/admin/`:

```bash
python manage.py createsuperuser
```

## Run the server

```bash
python manage.py runserver
```

The API is served at `http://127.0.0.1:8000/api/`. Every request is logged to the console by the custom
middleware, for example:

```
[2026-12-12 11:27:14,456] PUT /api/documents/3c4de654-673c-4232-8eec-7ed86037653e/ 200 20.29ms
```

## Run the tests

```bash
python manage.py test           # 56 tests against PostgreSQL
ruff check . && ruff format --check .
```

## Postman collection

`CollabDocs.postman_collection.json` in the repository root covers every endpoint, with sample bodies for all
POST and PUT requests, organised into the folders **Users, Workspaces, Documents, Comments, Tags, Audit Logs**.

1. Import the file in Postman. Set the `baseUrl` collection variable if the server is not on `http://127.0.0.1:8000`.
2. Run the requests in order, or the whole collection with the Collection Runner. A pre-request script sets a
   unique `runId`, so repeated runs don't clash on usernames.
3. **Login** saves the token to the `token` variable. The collection sends `Authorization: Token {{token}}` on
   every other request. Test scripts save the IDs that later requests need (`workspaceId`, `documentId`, ...).

The collection can also run headless: `npx newman run CollabDocs.postman_collection.json`.

### Demo walkthrough

| What to show | How |
| --- | --- |
| Atomic transaction with rollback | **Workspaces → Create workspace - rollback demo (409)**. The `members` list repeats the owner, so the second membership insert violates `unique_workspace_member`. The workspace, both memberships and the audit row are all rolled back. Then **List workspaces**: the "Rollback demo" workspace does not exist. |
| Middleware logs | Watch the `runserver` console while sending any request. |
| Aggregation endpoint | **Workspaces → Workspace stats** (run it again after the Documents and Comments folders) or **Documents → Document summary**. |
| AuditLog written by the signal | **Documents → Update document**, then **Audit Logs → Audit logs for document (signal)**. It shows a `created` and an `updated` entry for the document. |

## API endpoints

All endpoints are under `/api/`. Authentication is required unless noted otherwise. List endpoints are
paginated (`?page=`, 20 items per page). Datetime filters accept ISO-8601 dates or datetimes.

### Users

| Method | Path | Description |
| --- | --- | --- |
| POST | `/users/` | Register (public, throttled) |
| POST | `/auth/token/` | Log in and get an API token (public, throttled) |
| GET | `/users/` | List users. Filters: `search` (username/name, icontains), `joined_after` (gte), `joined_before` (lte) |
| GET | `/users/{id}/` | User profile with `workspace_count`. `email` is only shown on your own profile |

### Workspaces

| Method | Path | Description |
| --- | --- | --- |
| POST | `/workspaces/` | Create a workspace. The owner is added as `admin` in the same transaction. Optional `members: [{user, role}]` |
| GET | `/workspaces/` | Your workspaces with `member_count`, `document_count`, `my_role`. Filters: `name` (icontains), `role` (in), `created_after` (gte), `created_before` (lte) |
| GET | `/workspaces/{id}/` | Workspace detail |
| PUT/PATCH | `/workspaces/{id}/` | Update (admin) |
| DELETE | `/workspaces/{id}/` | Soft delete: sets `is_active=false` (admin) |
| GET | `/workspaces/{id}/members/` | List members |
| POST | `/workspaces/{id}/members/` | Add a member `{user, role}` (admin). **409** if the user is already a member |
| GET | `/workspaces/{id}/stats/` | Aggregates: members by role, documents by status, version and comment totals, top contributors, top tags |

### Documents

| Method | Path | Description |
| --- | --- | --- |
| POST | `/documents/` | Create a document (editor or admin). Creates version 1 and an audit entry atomically. Optional `tag_names` |
| GET | `/documents/` | List. Filters: `search` (title **OR** content, `Q` objects), `status` (in), `workspace` (in), `tag`, `created_by`, `created_after` (gte), `created_before` (lte), `updated_after` (gte) |
| GET | `/documents/{id}/` | Detail with tags, `version_count`, `comment_count`, `word_count` |
| PUT/PATCH | `/documents/{id}/` | Update (editor or admin). Every save creates a new `DocumentVersion` |
| DELETE | `/documents/{id}/` | Delete (author or admin) |
| GET | `/documents/{id}/versions/` | Version history, newest first |
| GET | `/documents/{id}/summary/` | Aggregates: versions, comments (top-level, replies, participants), contributors |
| GET/POST | `/documents/{id}/tags/` | List tags, or attach `{"tags": ["python", "django"]}` (editor or admin) |

### Comments

| Method | Path | Description |
| --- | --- | --- |
| POST | `/comments/` | Comment on a document `{document, content, parent?}` (any member). `parent` must be on the same document |
| GET | `/comments/` | List with nested `replies` and `reply_count`. Filters: `document`, `author`, `parent`, `top_level`, `search` (icontains), `created_after`, `created_before` |
| GET/PUT/PATCH/DELETE | `/comments/{id}/` | Detail; only the author can edit; the author or an admin can delete |

### Tags and audit logs

| Method | Path | Description |
| --- | --- | --- |
| POST | `/tags/` | Create a tag (names are normalised to lowercase) |
| GET | `/tags/` | List with `document_count` (only counts documents you can see). Filters: `name` (icontains), `min_documents` (gte) |
| PUT/PATCH/DELETE | `/tags/{id}/` | Staff only |
| GET | `/audit-logs/` | Audit trail for your workspaces. Filters: `model_name`, `action` (in), `actor`, `object_id`, `workspace`, `since` (gte), `until` (lte) |
| GET | `/audit-logs/{id}/` | Single entry |

### Error format

Every error has the same shape and the matching HTTP status (400, 401, 403, 404, 405, 409, 429):

```json
{
  "error": {
    "status": 409,
    "code": "conflict",
    "message": "User 'bob' is already a member of this workspace.",
    "details": {"detail": "User 'bob' is already a member of this workspace."}
  }
}
```

## Data model

Every primary key is a `UUIDField(default=uuid.uuid4, editable=False)`. Every enum is a `TextChoices`.

| Model | App | Key fields and constraints |
| --- | --- | --- |
| `User` | users | Custom `AbstractUser`, email unique (case-insensitive) |
| `Workspace` | workspaces | `owner`, `is_active` (default `True`), `members` M2M through `WorkspaceMember` |
| `WorkspaceMember` | workspaces | `role` (`admin` / `editor` / `viewer`), `UniqueConstraint(workspace, user)` named `unique_workspace_member` |
| `Document` | documents | `workspace`, `status` (`draft` / `published` / `archived`), `created_by`, `last_edited_by`, `tags` M2M with `Tag` |
| `DocumentVersion` | documents | `version_number = document.versions.count() + 1`, unique per document |
| `Tag` | documents | Unique `name`. `doc.tags.add(tag)` / `tag.documents.add(doc)`, `Document.objects.filter(tags__name="python")` |
| `Comment` | comments | Self-referential `parent` FK (`SET_NULL`, `related_name="replies"`). A comment with no parent is top-level |
| `AuditLog` | audit | `actor`, `action`, `model_name`, `object_id`, `workspace`, `changes` (JSON), `timestamp` |

## Design notes

- **Layering.** Views handle HTTP. Serializers handle input validation and representation. `services.py`
  modules own every write and its transaction. `selectors.py` modules own the annotated read queries.
  `workspaces/permissions.py` holds the role checks.
- **Transactions.** Workspace creation (workspace, owner membership, initial members, audit entry), member
  addition, document create/update/delete (document, version, audit entry) and comment writes each run in one
  `transaction.atomic()` block. Document updates take a `select_for_update()` row lock so concurrent edits
  can't produce duplicate version numbers.
- **Signals.** `documents/signals.py` connects a `pre_save` receiver that records `instance._state.adding`
  (Django resets the flag before `post_save` fires) and a `post_save` receiver that writes
  `AuditLog(actor, action='created'|'updated', model_name='Document', object_id)`. Both are registered in
  `DocumentsConfig.ready()`. The receiver runs inside the caller's atomic block, so a failed save leaves no
  audit row. The actor is `created_by` on create and `last_edited_by` on update, so each edit is attributed
  to the user who made it.
- **Error handling.** `DoesNotExist` is handled explicitly (for example, comment document and parent lookups
  return 404 or 400), and `IntegrityError` on membership inserts becomes a 409. A custom exception handler
  maps any remaining `DoesNotExist` / `IntegrityError` to 404 / 409, so no stack traces or database details
  reach the client.
- **Query optimisation.** `select_related` / `prefetch_related` on every endpoint that returns nested users,
  workspaces or documents (the document list runs a fixed 3 queries regardless of size, and a test checks
  this). `Count` annotations and aggregates on the workspace list, user detail, document list, tag list,
  stats and summary. `values_list("workspace_id", flat=True)` subqueries scope every queryset to the
  requester's workspaces.
- **Access control.** Resources outside your workspaces return 404 (their existence isn't revealed). Inside
  a workspace, `viewer < editor < admin`: viewers read and comment, editors also create and edit documents,
  admins also manage the workspace and its members.
