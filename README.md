# Construction

Construction is a Python desktop application built with PySide6. The current
temporary window checks the local configuration SQLite database and displays
startup errors in a copyable text panel. Startup applies local Alembic
migrations and backfills the starter settings in `src/core/local_settings.py`.

## Requirements

- Python 3.13 or newer
- Git

Database drivers for MySQL, MariaDB, PostgreSQL, Access, and SQL Server are
backend-specific and may need to be installed separately. The provider layer
is present, but those business database connections are not yet configured by
the desktop application.

## Set up the development environment

From the repository root, create and activate a virtual environment.

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### macOS or Linux

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

## Run the application

Run from the repository root so Python can import the `src` package:

```bash
python -m src.main
```

After the editable install, the console command is also available:

```bash
construction
```

The temporary screen reports the local SQLite database path and connection
status. If startup fails, the complete traceback is shown in a copyable panel
and printed to the terminal.

## Local settings and database

Starter settings are defined in `src/core/local_settings.py` as a mapping of
setting keys to `(value, description)` pairs. On startup, the app inserts
missing entries and updates existing entries only when their configured value
or supplied description differs. Entries not listed there are left alone.

The application configuration database is stored in the platform user config
directory as `app.db`. `database.backend` and `database.url` are starter
settings for the future business-data connection; they do not currently
redirect the configuration database. Keep database passwords in the operating
system keyring through `CredentialService`, not in `local_settings.py`.

## Database migrations

The application runs `alembic upgrade head` programmatically at startup and
sets Alembic's URL to the app's user configuration database. Normally, no
manual migration command is needed.

The checked-in `alembic-local.ini` contains a placeholder URL for standalone
Alembic use. Running this command directly affects `placeholder.db` in the
current directory, not the app's user database:

```bash
alembic -c alembic-local.ini upgrade head
```

To create a migration after changing local SQLAlchemy models, use:

```bash
alembic -c alembic-local.ini revision --autogenerate -m "describe the schema change"
```

Review generated migrations before applying them. The direct Alembic command
uses the placeholder URL unless you explicitly override it; startup is the
supported path for migrating the application's actual local database.

## Tests and quality checks

Run the test suite:

```bash
python -m pytest
```

Run tests with coverage:

```bash
python -m pytest --cov=src --cov-report=term-missing
```

Lint and format-check the Python code:

```bash
ruff check .
ruff format --check .
```

## Project layout

- `src/core/` — startup, paths, operating modes, and starter settings
- `src/infrastructure/database/` — local database and provider adapters
- `src/repositories/` — persistence operations
- `src/services/` — configuration and application services
- `migrations/local/` — Alembic migrations for the local configuration DB
- `tests/` — automated tests
