"""Prepare and snapshot portable business data before a database switch."""

from __future__ import annotations

import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, Table, delete, func, insert, literal, select
from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import URL
from src.infrastructure.database.business import audit_models, user_models  # noqa: F401
from src.infrastructure.database.business.base import BusinessBase
from src.infrastructure.database.providers import ConnectionSpec, SqlAlchemyProvider


class DatabaseSwitchError(RuntimeError):
    """A safe database switch could not be prepared."""


MAX_SNAPSHOT_CHUNK_BYTES = 100 * 1024 * 1024


class DatabaseSwitchService:
    """Snapshot the source, migrate an empty target, and copy all business rows."""

    def __init__(self, project_root: Path, snapshot_directory: Path) -> None:
        self.project_root = project_root
        self.snapshot_directory = snapshot_directory

    def prepare_switch(
        self,
        source: ConnectionSpec,
        target: ConnectionSpec,
    ) -> tuple[Path, Path]:
        if source.backend in {"host_api", "cloud_api"} or target.backend in {
            "host_api",
            "cloud_api",
        }:
            raise DatabaseSwitchError("Database snapshots require SQL database connections.")

        source_provider = SqlAlchemyProvider(**dict(source.options))
        target_provider = SqlAlchemyProvider(**dict(target.options))
        try:
            source_provider.check_connection()
            target_provider.check_connection()
            source_engine = source_provider.engine
            target_engine = target_provider.engine

            source_metadata = MetaData()
            source_metadata.reflect(bind=source_engine)
            source_tables = [
                source_metadata.tables[table.name]
                for table in BusinessBase.metadata.sorted_tables
                if table.name in source_metadata.tables
            ]
            unexpected_tables = (
                set(source_metadata.tables)
                - set(BusinessBase.metadata.tables)
                - {"alembic_version"}
            )
            if unexpected_tables:
                raise DatabaseSwitchError(
                    "The current database contains tables without a portable business model: "
                    + ", ".join(sorted(unexpected_tables))
                )

            source_rows = self._read_rows(source_engine, source_tables)
            for table in BusinessBase.metadata.sorted_tables:
                source_rows.setdefault(table.name, [])
            stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
            snapshot_root = self.snapshot_directory / stamp
            source_snapshot = snapshot_root / source.backend
            target_snapshot = snapshot_root / target.backend
            source_snapshot.mkdir(parents=True, exist_ok=True)
            if source.backend == "access":
                source_provider.close()
                self._copy_access_database(source, source_snapshot)
            else:
                self._write_sql_snapshot(source_engine, source_snapshot, source_rows)

            self._upgrade_target(target)
            self._assert_target_empty(target_engine)
            target_tables = [
                table for table in BusinessBase.metadata.sorted_tables if table.name in source_rows
            ]
            self._replace_seed_data_and_copy(target_engine, target_tables, source_rows)
            copied_rows = self._read_rows(target_engine, target_tables)
            if copied_rows != source_rows:
                raise DatabaseSwitchError(
                    "The target database data did not match the source snapshot after copying."
                )
            target_snapshot.mkdir(parents=True, exist_ok=True)
            if target.backend == "access":
                target_provider.close()
                self._copy_access_database(target, target_snapshot)
            else:
                self._write_sql_snapshot(target_engine, target_snapshot, copied_rows)
            return source_snapshot, target_snapshot
        except DatabaseSwitchError:
            raise
        except Exception as exc:
            raise DatabaseSwitchError(
                f"Database switch preparation failed ({type(exc).__name__})."
            ) from exc
        finally:
            source_provider.close()
            target_provider.close()

    def _upgrade_target(self, target: ConnectionSpec) -> None:
        url = target.options.get("url")
        if not isinstance(url, (str, URL)):
            raise DatabaseSwitchError("Target database URL is missing.")
        migration_config = Config(str(self.project_root / "alembic-business.ini"))
        rendered_url = url.render_as_string(hide_password=False) if isinstance(url, URL) else url
        migration_config.set_main_option("sqlalchemy.url", rendered_url.replace("%", "%%"))
        with patch.dict(os.environ, {"CONSTRUCTION_DATABASE_URL": rendered_url}):
            command.upgrade(migration_config, "head")

    @staticmethod
    def _read_rows(engine: Engine, tables: list[Table]) -> dict[str, list[dict[str, Any]]]:
        rows: dict[str, list[dict[str, Any]]] = {}
        with engine.connect() as connection:
            for table in tables:
                rows[table.name] = [
                    dict(row) for row in connection.execute(select(table)).mappings()
                ]
        return rows

    @staticmethod
    def _assert_target_empty(engine: Engine) -> None:
        with engine.connect() as connection:
            for table in BusinessBase.metadata.sorted_tables:
                if table.name not in set(connection.dialect.get_table_names(connection)):
                    continue
                count = connection.scalar(select(func.count()).select_from(table)) or 0
                if count and table.name == "actions":
                    action_table = table
                    unexpected = (
                        connection.scalar(
                            select(func.count())
                            .select_from(action_table)
                            .where(action_table.c.action_key != "login")
                        )
                        or 0
                    )
                    if not unexpected:
                        continue
                if count:
                    raise DatabaseSwitchError(
                        "The target database already contains business data. Choose an empty "
                        "database to avoid overwriting existing records."
                    )

    @staticmethod
    def _replace_seed_data_and_copy(
        engine: Engine,
        tables: list[Table],
        rows: dict[str, list[dict[str, Any]]],
    ) -> None:
        with engine.begin() as connection:
            for table in reversed(tables):
                connection.execute(delete(table))
            for table in tables:
                table_rows = rows[table.name]
                if table_rows:
                    if engine.dialect.name == "mssql":
                        quoted_table = engine.dialect.identifier_preparer.quote(table.name)
                        connection.exec_driver_sql(f"SET IDENTITY_INSERT {quoted_table} ON")
                    connection.execute(insert(table), table_rows)
                    if engine.dialect.name == "mssql":
                        connection.exec_driver_sql(f"SET IDENTITY_INSERT {quoted_table} OFF")
            if engine.dialect.name == "postgresql":
                for table in tables:
                    primary_key = next(iter(table.primary_key.columns), None)
                    if primary_key is None or not rows[table.name]:
                        continue
                    connection.execute(
                        select(
                            func.setval(
                                func.pg_get_serial_sequence(
                                    literal(table.name),
                                    literal(primary_key.name),
                                ),
                                func.coalesce(func.max(primary_key), 1),
                                func.count() > 0,
                            )
                        ).select_from(table)
                    )

    @staticmethod
    def _write_sql_snapshot(
        engine: Engine,
        backend_directory: Path,
        rows: dict[str, list[dict[str, Any]]],
    ) -> None:
        backend_directory.mkdir(parents=True, exist_ok=True)
        table_order: list[str] = []
        for table in BusinessBase.metadata.sorted_tables:
            table_directory = backend_directory / table.name
            table_directory.mkdir(parents=True, exist_ok=True)
            table_order.append(table.name)
            current_lines: list[str] = []
            current_size = 0
            chunk_number = 1
            chunk_limit = (
                MAX_SNAPSHOT_CHUNK_BYTES - 128
                if engine.dialect.name == "mssql"
                else MAX_SNAPSHOT_CHUNK_BYTES
            )
            for row in rows[table.name]:
                statement = (
                    insert(table)
                    .values(**row)
                    .compile(
                        dialect=engine.dialect,
                        compile_kwargs={"literal_binds": True},
                    )
                )
                line = f"{statement};\n"
                line_size = len(line.encode("utf-8"))
                if line_size > chunk_limit:
                    raise DatabaseSwitchError(
                        f"A row in {table.name!r} exceeds the 100 MB SQL snapshot chunk limit."
                    )
                if current_lines and current_size + line_size > chunk_limit:
                    DatabaseSwitchService._write_sql_chunk(
                        table_directory,
                        chunk_number,
                        DatabaseSwitchService._with_identity_insert(
                            engine, table.name, current_lines
                        ),
                    )
                    chunk_number += 1
                    current_lines = []
                    current_size = 0
                current_lines.append(line)
                current_size += line_size
            if current_lines:
                DatabaseSwitchService._write_sql_chunk(
                    table_directory,
                    chunk_number,
                    DatabaseSwitchService._with_identity_insert(engine, table.name, current_lines),
                )
            else:
                DatabaseSwitchService._write_sql_chunk(
                    table_directory, chunk_number, ["-- No rows in this table.\n"]
                )
        order_file = backend_directory / "RESTORE_ORDER.txt"
        order_file.write_text("\n".join(table_order) + "\n", encoding="utf-8")
        if engine.dialect.name == "postgresql":
            sequence_statements = []
            for table in BusinessBase.metadata.sorted_tables:
                primary_key = next(iter(table.primary_key.columns), None)
                if primary_key is None or not rows[table.name]:
                    continue
                statement = select(
                    func.setval(
                        func.pg_get_serial_sequence(
                            literal(table.name),
                            literal(primary_key.name),
                        ),
                        func.coalesce(func.max(primary_key), 1),
                        func.count() > 0,
                    )
                ).select_from(table)
                compiled = statement.compile(
                    dialect=engine.dialect,
                    compile_kwargs={"literal_binds": True},
                )
                sequence_statements.append(f"{compiled};\n")
            if sequence_statements:
                (backend_directory / "POST_DATA.sql").write_text(
                    "".join(sequence_statements), encoding="utf-8", newline="\n"
                )

    @staticmethod
    def _with_identity_insert(engine: Engine, table_name: str, lines: list[str]) -> list[str]:
        if engine.dialect.name != "mssql":
            return lines
        quoted_table = engine.dialect.identifier_preparer.quote(table_name)
        return [
            f"SET IDENTITY_INSERT {quoted_table} ON;\n",
            *lines,
            f"SET IDENTITY_INSERT {quoted_table} OFF;\n",
        ]

    @staticmethod
    def _write_sql_chunk(table_directory: Path, chunk_number: int, lines: list[str]) -> None:
        filename = table_directory / f"insert_{chunk_number:06d}.sql"
        content = "".join(lines)
        if len(content.encode("utf-8")) > MAX_SNAPSHOT_CHUNK_BYTES:
            raise DatabaseSwitchError("A generated SQL snapshot chunk exceeds 100 MB.")
        filename.write_text(content, encoding="utf-8", newline="\n")
        try:
            filename.chmod(0o600)
        except OSError:
            pass

    @staticmethod
    def _copy_access_database(spec: ConnectionSpec, backend_directory: Path) -> None:
        url = spec.options.get("url")
        if not isinstance(url, URL):
            raise DatabaseSwitchError("The Access database URL is unavailable for file snapshot.")
        connection_string = url.query.get("odbc_connect")
        if not isinstance(connection_string, str):
            raise DatabaseSwitchError("The Access ODBC connection string is missing.")
        match = re.search(r"(?:^|;)DBQ=(?:\{(.*?)\}|([^;]*))", connection_string, re.IGNORECASE)
        database_path = (match.group(1) or match.group(2)) if match else None
        if not database_path:
            raise DatabaseSwitchError("The Access database file path could not be read.")
        source_path = Path(database_path.replace("}}", "}"))
        if not source_path.is_file():
            raise DatabaseSwitchError("The Access database file does not exist for snapshotting.")
        snapshot_path = backend_directory / f"database{source_path.suffix.lower()}"
        shutil.copy2(source_path, snapshot_path)
