"""Check or initialize a fresh GoalMate PostgreSQL database.

Run from the repository root after setting DATABASE_URL:
    python GoalMate/init_postgres.py --check
    python GoalMate/init_postgres.py --initialize

This command never reads, writes, or deletes the local SQLite database.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.schema import UniqueConstraint


GOALMATE_DIR = Path(__file__).resolve().parent
if str(GOALMATE_DIR) not in sys.path:
    sys.path.insert(0, str(GOALMATE_DIR))


CUSTOM_INDEX_DDL = (
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_source_project_idx "
    "ON user_projects(user_id, source_project_id) WHERE source_project_id IS NOT NULL",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_project_milestone_task_title_idx "
    "ON project_tasks(project_id, milestone_id, title)",
    'CREATE UNIQUE INDEX IF NOT EXISTS uq_project_milestone_order_idx '
    'ON project_milestones(project_id, "order")',
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_learning_log_student_resource_idx "
    "ON learning_logs(user_id, resource_id) "
    "WHERE resource_id IS NOT NULL AND status != 'session'",
)
CUSTOM_INDEX_NAMES = {
    "uq_user_source_project_idx",
    "uq_project_milestone_task_title_idx",
    "uq_project_milestone_order_idx",
    "uq_learning_log_student_resource_idx",
}


def _load_database_components():
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if not raw_url:
        raise ValueError(
            "DATABASE_URL is not set. Set it to your Neon PostgreSQL connection "
            "URL before running this command."
        )
    if not raw_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        raise ValueError(
            "This initializer only accepts PostgreSQL URLs. Use a Neon URL starting "
            "with postgres:// or postgresql://."
        )

    # database.py normalizes standard PostgreSQL URLs to the synchronous psycopg 3 driver.
    from database import (  # noqa: PLC0415
        Base,
        check_database_connection,
        engine,
        normalize_database_url,
    )
    import models  # noqa: F401, PLC0415

    normalized_url = normalize_database_url(raw_url)
    if not normalized_url.startswith("postgresql+psycopg://"):
        raise ValueError("DATABASE_URL must use SQLAlchemy's postgresql+psycopg driver.")
    return Base, check_database_connection, engine


def _schema_problems(connection, metadata, schema: str) -> list[str]:
    inspector = inspect(connection)
    problems: list[str] = []

    # Validation does not need dependency ordering; iterating sorted_tables here
    # emits SQLAlchemy's warning for the intentional roadmap/recommendation FK cycle.
    for table in metadata.tables.values():
        if not inspector.has_table(table.name, schema=schema):
            problems.append(f"missing table {table.name}")
            continue

        actual_columns = {column["name"] for column in inspector.get_columns(table.name, schema=schema)}
        missing_columns = set(table.columns.keys()) - actual_columns
        if missing_columns:
            problems.append(f"{table.name} missing columns: {', '.join(sorted(missing_columns))}")

        actual_primary_key = set(
            inspector.get_pk_constraint(table.name, schema=schema).get("constrained_columns") or ()
        )
        expected_primary_key = {column.name for column in table.primary_key.columns}
        if actual_primary_key != expected_primary_key:
            problems.append(f"{table.name} has an unexpected primary key")

        actual_foreign_keys = {
            (
                tuple(fk.get("constrained_columns") or ()),
                fk.get("referred_table"),
                tuple(fk.get("referred_columns") or ()),
            )
            for fk in inspector.get_foreign_keys(table.name, schema=schema)
        }
        for fk in table.foreign_keys:
            expected_fk = (
                (fk.parent.name,),
                fk.column.table.name,
                (fk.column.name,),
            )
            if expected_fk not in actual_foreign_keys:
                problems.append(
                    f"{table.name}.{fk.parent.name} missing foreign key to "
                    f"{fk.column.table.name}.{fk.column.name}"
                )

        actual_index_names = {
            index["name"] for index in inspector.get_indexes(table.name, schema=schema)
        }
        actual_index_names.update(
            constraint["name"]
            for constraint in inspector.get_unique_constraints(table.name, schema=schema)
            if constraint.get("name")
        )
        for index in table.indexes:
            if index.name and index.name not in actual_index_names:
                problems.append(f"{table.name} missing index {index.name}")

        actual_unique_constraints = {
            tuple(constraint.get("column_names") or ())
            for constraint in inspector.get_unique_constraints(table.name, schema=schema)
        }
        for constraint in table.constraints:
            if isinstance(constraint, UniqueConstraint):
                expected_columns = tuple(column.name for column in constraint.columns)
                if expected_columns not in actual_unique_constraints:
                    problems.append(
                        f"{table.name} missing unique constraint on {', '.join(expected_columns)}"
                    )

    existing_custom_indexes = {
        index["name"]
        for table in metadata.tables.values()
        if inspector.has_table(table.name, schema=schema)
        for index in inspector.get_indexes(table.name, schema=schema)
    }
    for index_name in sorted(CUSTOM_INDEX_NAMES - existing_custom_indexes):
        problems.append(f"missing GoalMate index {index_name}")
    return problems


def _print_safe_database_target(engine) -> None:
    url = make_url(str(engine.url))
    # Show only non-secret destination details so the connection string stays private.
    host = url.host or "local"
    database = (url.database or "").rsplit("/", 1)[-1]
    print(f"PostgreSQL target: host={host}, database={database or '(default)'}")


def run(mode: str) -> int:
    try:
        Base, check_database_connection, engine = _load_database_components()
        _print_safe_database_target(engine)
        check_database_connection(engine)
        print("Connection check: passed (psycopg)")

        if mode == "check":
            return 0

        schema = inspect(engine).default_schema_name or "public"
        existing_tables = set(inspect(engine).get_table_names(schema=schema))
        expected_tables = set(Base.metadata.tables.keys())
        unexpected_tables = existing_tables - expected_tables
        if unexpected_tables:
            print(
                "Refusing initialization: the target schema contains tables outside "
                f"the GoalMate model: {', '.join(sorted(unexpected_tables))}."
            )
            return 2

        if existing_tables and existing_tables != expected_tables:
            missing = expected_tables - existing_tables
            print(
                "Refusing partial-schema initialization. Missing tables: "
                f"{', '.join(sorted(missing))}. Use a reviewed migration for an existing schema."
            )
            return 2

        if existing_tables == expected_tables:
            with engine.connect() as connection:
                problems = _schema_problems(connection, Base.metadata, schema)
            if problems:
                print("Refusing to modify an existing schema automatically:")
                for problem in problems:
                    print(f"  - {problem}")
                return 2
            print("GoalMate schema is already initialized and complete. No changes made.")
            return 0

        # For a fresh schema, create all model tables and the supplemental indexes
        # in one PostgreSQL transaction. No app/user data is inserted or changed.
        with engine.begin() as connection:
            Base.metadata.create_all(bind=connection)
            for statement in CUSTOM_INDEX_DDL:
                connection.execute(text(statement))

        with engine.connect() as connection:
            problems = _schema_problems(connection, Base.metadata, schema)
        if problems:
            print("Initialization completed but schema verification found problems:")
            for problem in problems:
                print(f"  - {problem}")
            return 3

        print(f"Initialized and verified {len(expected_tables)} GoalMate tables and required indexes.")
        return 0
    except SQLAlchemyError as exc:
        original = getattr(exc, "orig", None)
        error_type = type(exc).__name__
        detail = str(original or exc)
        print(
            "Database setup failed. No data migration was attempted. "
            f"Check DATABASE_URL, Neon network access, and PostgreSQL permissions. "
            f"({error_type}: {detail})",
            file=sys.stderr,
        )
        return 3
    except Exception as exc:
        if isinstance(exc, ValueError) or type(exc).__name__ == "DatabaseConnectionError":
            print(f"Database setup error: {exc}", file=sys.stderr)
            return 2
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Check or initialize a fresh GoalMate PostgreSQL database.")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--check", action="store_true", help="Test DATABASE_URL connectivity without schema changes.")
    actions.add_argument("--initialize", action="store_true", help="Initialize tables/indexes in an empty PostgreSQL schema.")
    args = parser.parse_args()
    raise SystemExit(run("check" if args.check else "initialize"))


if __name__ == "__main__":
    main()
