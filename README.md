# Construction

Construction is a Python desktop application built with PySide6. It provides
account sign-up and sign-in against the configured SQL business database, then
opens a dashboard with Dashboard, Projects, Work Orders, Schedule, Team, and
Reports navigation. Settings is pinned to the sidebar footer. Startup applies
local and business Alembic migrations and backfills the starter settings in
`src/core/local_settings.py`.

## Requirements

- Python 3.13 or newer
- Git

SQLite, PostgreSQL, MySQL, MariaDB, SQL Server, and Access are recognized SQL
backend identifiers. Non-SQLite databases require their SQLAlchemy dialect and
DBAPI driver; Access also needs a compatible ODBC driver and SQLAlchemy dialect.
Host/cloud REST profiles do not support account authentication yet.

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

If startup fails, the complete traceback is shown in a copyable panel and
printed to the terminal.

## Local settings and database

Starter settings are defined in `src/core/local_settings.py` as a mapping of
setting keys to `(value, description)` pairs. On startup, the app inserts
missing entries and refreshes changed descriptions without replacing existing
user-configured values. Entries not listed there are left alone.

The application configuration database is stored in the platform user config
directory as `app.db`. `database.backend` and `database.url` are starter
settings for the business-data connection; they do not redirect the
configuration database. User accounts are stored in the business database.
Passwords are hashed with Argon2 and are never stored as plaintext. Keep
database passwords in the operating system keyring through `CredentialService`,
not in `local_settings.py`.

The Local > Database settings form takes a SQLite file path, or server
connection fields (host, port, database name, username, and password) for
PostgreSQL, MySQL, MariaDB, and SQL Server. The password is saved to the OS
credential manager; a blank password field preserves the saved secret.
SQL Server additionally requires an installed ODBC driver, selected in the
form. Microsoft Access uses an `.mdb` or `.accdb` file and an editable ODBC
driver name. Access may use optional workgroup credentials and requires a
compatible SQLAlchemy dialect, `pyodbc`, and an installed Access ODBC driver;
the driver and application must have matching 32/64-bit architecture.

The Settings view has Local, Cloud, and Appearance tabs. Switching Local and
Cloud changes only the visible settings scope, not the app's configured
operating mode. Local settings are grouped under General, Database, Host, and
Client tabs. Appearance provides system, light, and dark themes, editable color
values, font family and size, and applies saved preferences across the
application. Font-size limits adapt to the available screen and window size,
and input spacing grows with the selected font. Cloud settings currently show
an empty state until cloud configuration is implemented.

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

### Business database migrations

The application applies business migrations at startup against the configured
SQL database. To apply them manually, set the target URL explicitly:

```powershell
$env:CONSTRUCTION_DATABASE_URL = "sqlite:///C:/data/construction-business.db"
python -m alembic -c alembic-business.ini upgrade head
```

The user and audit schemas use portable SQLAlchemy types. SQLite migrations are
exercised in tests. PostgreSQL, MySQL, MariaDB, and SQL Server migration DDL
should be verified against the deployed server and driver before production
use. Access remains unverified unless its installed SQLAlchemy dialect and
ODBC driver are confirmed to support the required Alembic operations.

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
- `src/ui/` — sign-up, sign-in, and dashboard screens
- `src/repositories/` — persistence operations
- `src/services/` — configuration and application services
- `migrations/local/` — Alembic migrations for the local configuration DB
- `migrations/business/` — Alembic migrations for business data
- `tests/` — automated tests
