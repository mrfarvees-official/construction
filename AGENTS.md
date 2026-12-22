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

## Business database switching

- Switching the standalone business database must first write dialect-specific
  SQL snapshots for both the current and target backend under the application
  data directory's `database-snapshots/` folder. Store each table's inserts in
  its own folder and split files at 100 MB. Use a native database file snapshot
  for Access. These snapshots contain business records, so do not place them in
  the repository or log sensitive record data.
- Run pending business Alembic migrations on the target before copying data.
  Never change the saved active connection if connectivity, migration, snapshot
  creation, data copy, or copy verification fails.
- Do not overwrite a target that already contains business records. Require an
  empty target database to avoid silently losing or merging data.
- Keep a future restore UI tracked in `TODO.md` until implemented.

## Feature audit logging

- Every feature that performs a non-view action must use
  `src/services/audit_log_service.py` at the feature entry point. Log create,
  update, delete, restore, print, import, and export actions. Read-only views
  are excluded.
- Wrap the operation in `AuditLogService.track(...)` before executing it. For
  record mutations, supply the record's before snapshot and set `operation.after`
  and `operation.record_id` after success. Emit one audit log per affected
  record for imports and other bulk actions.
- Use this pattern for a record update:

  ```python
  with audit.track(resource="users", action="update", record_id=user_id, before=before) as event:
      updated = user_service.update(user_id, changes)
      event.after = updated
  ```

- Let exceptions escape the audit scope so it stores a failure outcome and the
  feature keeps its normal error behavior. Do not catch an action exception and
  report success. Treat an audit persistence failure on a successful operation
  as an error; it means the required audit record was not saved.
- Do not include credentials, secrets, access tokens, or raw exception messages
  in audit metadata. The service redacts common secret fields in snapshots;
  callers must avoid placing secrets in fields it cannot identify.
- Feature/resource and action names must use stable keys. Create any future
  action category through a reviewed migration and add it to the service's
  supported action registry. Reuse the business `Resource` and `Action` models
  for feature/resource and action catalogs. Audit tables belong to the business
  migration environment and use portable text snapshots rather than vendor JSON
  types.

## Business data verification

- Route every create, update, and delete input for business data through
  `BusinessDataVerificationService` via `DataController`. Do not apply these
  rules to local application settings or credentials.
- Evaluate all enabled verification rules for submitted business fields. An
  enforced failure must stop the operation and use the rule's configured
  failure message. A non-enforced failure must still be evaluated and reported
  as an advisory while allowing the operation to continue.
- Verification rules belong in the business migration environment. Use
  portable fields and named constraints, support regular-expression checks,
  and keep the failure message with each rule. Do not log submitted values
  when reporting verification failures.
- Administrator rule management must use the audited verification service and
  provide clear validation feedback. Invalid regular expressions must be
  rejected when a rule is saved.

## Authentication and password recovery

- Password recovery is currently local-only. Keep it on the SQL authentication
  path and do not route it through the host or cloud API until a cloud recovery
  design is implemented.
- Local password changes must verify the current password and hash the new
  password with the existing Argon2 service. Never store or write a password,
  password confirmation, or password hash into audit snapshots or metadata.
  Audit changes as a user update and keep only non-secret state in snapshots.
- Remembered sign-in credentials must use `CredentialService` and the operating
  system credential store. Never persist remembered passwords in app settings or
  the business database.
- Cloud password recovery requires verified account email and a server-side,
  single-use, expiring reset token delivered by the configured email provider.
  Keep account-existence responses generic, rate-limit requests and token
  attempts, and audit request, verification, and password update outcomes.
- Record future work in the root `TODO.md` using this structure:

  ```yaml
  todo:
    - feature: Short feature name
      dependency:
        - Required service or feature
  ```

- Update the matching TODO entry when implementation starts and remove it only
  after its dependencies and feature are complete.

## Git commits

- Do not add co-author attribution or `Co-authored-by` trailers to commit
  messages.
- Commit construction-specific business models, services, migrations, and
  feature screens on a dedicated branch for that business feature, based on
  `construction`. Integrate completed business feature branches into
  `construction`. Keep shared settings and layout changes on the appropriate
  shared branch; do not carry construction domain changes into `core`.

## Desktop UI

- Organize UI code by feature under `src/ui/features/<feature>/`. Keep each
  feature's views and supporting UI components together; put reusable UI
  components used by multiple features under `src/ui/shared/`.
- The signed-in shell uses a fixed 240-260 px sidebar and a central panel that
  switches views when navigation items are selected. Put Settings and Sign out
  in the profile button menu at the bottom of the sidebar.
- Settings has top-level Local, Cloud, and Appearance tabs. Switching Local
  and Cloud changes only the visible settings scope; it must not change the
  app's configured operating mode. Keep Cloud settings as an explicit empty
  state until implemented.
- Group Local settings into horizontally tabbed sections. Prefer clean,
  space-efficient white panels, clear labels, and consistent spacing.
- Keep settings forms inside content-sized scroll areas so long forms remain
  usable in short or narrow windows. Never allow labels, inputs, or buttons to
  overlap; align fields consistently and give paired fields equal-width
  columns. Let vertical and horizontal scrollbars appear only when content
  exceeds the available viewport.
- Tables must expand to the parent container. Size columns to show their
  headers and cell contents, then distribute spare viewport width across all
  columns. Keep full cell values visible; show a horizontal scrollbar when
  content cannot fit in the available width instead of clipping text.
- Keep table cells read-only by default. Do not enable direct in-cell editing
  unless the user explicitly requests it for a specific table or field.
- Use theme-aware selection background and contrasting text colors for table
  rows and cells. Remove rounded focus outlines from individual table cells;
  selection must not draw an inner border inside the table.
- Keep application-wide theme and palette behavior in the shared UI layer.
  Settings' Appearance tab must apply saved theme and color values across all
  existing and newly opened panels; avoid hard-coded foreground/background
  colors in feature views.
- Define user-facing spacing, sizing, typography, and component color defaults
  in local UI settings and apply them through the shared theme manager. Give
  components separate controls when their spacing or size needs differ; do not
  reuse one broad margin or spacing value for unrelated layouts. Keep border
  colors theme-specific and provide an Appearance reset that restores defaults
  while showing both default and current values.
- Arrange Appearance controls in paired left/right setting columns, and keep
  dropdown and numeric stepper indicators visible in every theme.
- Scale input padding with the selected font, and derive font-size limits from
  the current window and available display dimensions.
- Make every new popup window follow the shared polished dialog styling in
  `src/ui/shared/theme_manager.py`. Use a clear title and short description,
  grouped and consistently aligned fields, comfortable spacing, and a clear
  primary action with a secondary cancel action. Keep long dialog forms inside
  a content-sized scroll area, size dialogs for their content and current
  screen, and verify that controls do not overlap at smaller window sizes.
  Avoid feature-specific hard-coded colors; popup windows must follow the
  selected application theme like the rest of the UI.
- Size create and edit dialogs to fit their content vertically, up to the
  available screen height; keep excess content scrollable on short displays.
  Dropdown popups must be at least as wide as their input control.
- Make popup dropdowns searchable with case-insensitive, contains-style matching
  so long option lists can be filtered by typing. Keep selection constrained to
  listed options unless the field explicitly supports custom values, and reject
  unmatched text before saving.
- Give each resource list a search or filter control that searches its useful
  displayed fields. Keep filtering responsive for large lists and preserve
  read-only table cells.

## Business tenant isolation

- Every company signup creates one tenant using a globally unique, normalized company registration number. User email addresses are globally unique across tenants.
- Every business table except the root `tenants` registry must carry a non-null `tenant_id`. Keep catalogs, users, roles, policies, conditions, verification rules, company profiles, and audit records inside the owning tenant.
- Scope every business read, update, and delete through the signed-in tenant. Derive `tenant_id` on create from the active session; never trust a tenant identifier supplied by a UI or API payload.
- Resolve sign-in by globally unique email, then switch to that user's tenant before loading roles or writing tenant audit records. Keep unknown sign-in attempts under the system tenant.
- A newly registered tenant receives its own `admin` and `system_developer` roles and wildcard policies; assign the registering user only the `admin` role.
- Keep tenant schema changes in reversible business migrations. Preserve existing data under a legacy tenant and do not put tenant business data in local settings storage.
