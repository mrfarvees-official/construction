# Repository guidance

## Database migrations

- `alembic-local.ini` and `migrations/local/` belong only to the local SQLite
  application configuration database. Never add business schema changes there.
- Business schema migrations belong in `migrations/business/` and use
  `BusinessBase.metadata` from `src/infrastructure/database/business/base.py`.
  Import every business model module in `migrations/business/env.py` so
  autogenerate sees the full schema.
- Set `CONSTRUCTION_DATABASE_URL` to the target database URL before running
  `alembic -c alembic-business.ini ...`. Never commit credentials or real URLs.
- Prefer one shared, reversible Alembic revision when its operations and types
  work on all supported SQLAlchemy dialects. Use SQLAlchemy/Alembic operations,
  portable types, named constraints, and explicit type/default/nullability
  changes. Avoid vendor SQL, implicit database-generated behavior, and
  dialect-dependent DDL in shared revisions.
- Add dialect-specific migrations only when a schema operation cannot be
  expressed portably. Keep backend-specific code isolated and document its
  database, driver/dialect dependency, and deployment command. Do not silently
  skip required schema changes on a backend.
- Treat SQLite, PostgreSQL, MySQL, MariaDB, and SQL Server as distinct dialects
  that need migration verification. Access is supported only when its installed
  SQLAlchemy dialect and driver support the required Alembic operations; verify
  capabilities before claiming migration support. Add no-op or compatibility
  behavior only when verified against the actual dialect.
- For each migration, review generated code, ensure downgrade behavior is
  intentional, and exercise upgrade/downgrade against every backend claimed by
  that revision. If a backend cannot be exercised, record it as unverified and
  provide a manual compatibility review rather than claiming full support.
- Run Alembic autogenerate against the business configuration, not the local
  one, and confirm it produces only the intended revision before committing.
